"""Build a local support review queue from an inbox and ticket snapshot."""

import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re
import tempfile


REFERENCE = re.compile(r"(?<![\w-])SR(?:\s*-\s*|\s+)?([0-9]+)(?![\w-])", re.I)
TICKET_ID = re.compile(r"SR-[0-9]{5}")
STATUS_REQUEST = re.compile(
    r"\b(?:status (?:update|please)|(?:service|visit|appointment) date|"
    r"when (?:is|will) (?:my |the )?(?:service|visit|appointment|technician))\b",
    re.I,
)

REVIEW_RULES = (
    (r"\b(?:burning|smoke|smoking|spark(?:s|ed|ing)?|flames?|overheat(?:s|ed|ing)?|electric(?:al)? shocks?)\b"
     r"|\b(?:caught fire|catching fire|on fire|gave (?:me|us) a shock|is (?:it|this) safe to use)\b",
     "product_safety", "product_safety",
     "possible_safety_incident", "Prioritize staff review under the approved product safety procedure."),
    (r"\baadhaar\b|\baadhar\b|\bgovernment id\b", "sensitive_document", "privacy",
     "identity_information", "Handle the message through the approved privacy and warranty workflow."),
    (r"\bconsumer forum\b|\b(?:leaking|repair) again\b|\bthird visit\b", "repeat_repair_complaint", "complaints",
     "repeat_or_legal_complaint", "Review the repeat service complaint and any escalation already in progress."),
    (r"\btechnician behavio[u]?r\b|\brude\b|\bextra in cash\b", "technician_conduct", "complaints",
     "conduct_or_payment_allegation", "Investigate the conduct and cash-payment allegation with the service team."),
    (r"\brefund\b|money back", "refund", "refunds", "payment_unverified",
     "Check the return and payment systems before responding about the refund."),
    (r"\bcancel(?:lation|led|ed|ling|ing)?\b", "cancellation", "service_changes", "action_unverified",
     "Verify authorization and handle the cancellation through the service workflow."),
    (r"\b(?:guarantee(?:d)?|compensat(?:e|ion))\b", "service_commitment", "service_changes",
     "commitment_unverified", "Staff should check policy and service capacity before making a commitment."),
    (r"\binvoice\b[^\n]*\bpayment reminder\b|\barrange payment\b", "supplier_invoice", "accounts_payable",
     "supplier_payment", "Send the invoice reminder to accounts payable for verification."),
    (r"\bwhere is my technician\b|\bno technician has arrived\b", "technician_follow_up", "dispatch",
     "live_eta_unverified", "Check the live dispatch record and contact history before replying about arrival."),
    (r"\binstallation\b|\bbook (?:an? )?install\b", "installation_booking", "installation",
     "booking_policy_unverified", "Check retailer eligibility and the approved installation booking procedure."),
)


def read_source(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("inbox"), list):
        raise ValueError("Expected an object containing an inbox array.")
    export = data.get("open_tickets_export")
    if not isinstance(export, dict) or not isinstance(export.get("tickets"), list):
        raise ValueError("Expected open_tickets_export.tickets to be an array.")
    ticket_counts = Counter()
    for index, ticket in enumerate(export["tickets"], 1):
        identifier = ticket.get("ticket") if isinstance(ticket, dict) else None
        if not isinstance(identifier, str) or not TICKET_ID.fullmatch(identifier):
            raise ValueError(f"Export ticket row {index} has an invalid ticket identifier.")
        ticket_counts[identifier] += 1
    return data["inbox"], ticket_counts


def original_id(email):
    identifier = email.get("id") if isinstance(email, dict) else None
    return identifier if isinstance(identifier, str) and identifier.strip() else None


def valid_message(email):
    if not isinstance(email, dict):
        return False
    if any(not isinstance(email.get(field), str) for field in ("received", "subject", "body")):
        return False
    try:
        received = datetime.fromisoformat(email["received"])
    except ValueError:
        return False
    return received.utcoffset() is not None and bool(email["subject"].strip() or email["body"].strip())


def result(email_id, index, intent, queue, decision, reason, risk_flags=(), *,
           evidence=(), reference_state="not_checked", draft=None):
    return {
        "email_id": email_id,
        "source_row": index,
        "intent": intent,
        "queue": queue,
        "decision": decision,
        "reason": reason,
        "risk_flags": list(risk_flags),
        "reference_state": reference_state,
        "evidence": list(evidence),
        "prior_same_reference": [],
        "draft": draft,
        "automation_candidate": False,
    }


def find_references(email):
    references = {}
    for field in ("subject", "body"):
        for match in REFERENCE.finditer(email[field]):
            references.setdefault(match[1], (field, match[0]))
    return references


def service_review(email_id, index, ticket_counts, references):
    base = (email_id, index, "service_status", "service")
    if len(references) > 1:
        return result(*base, "ESCALATE", "Review the different service references in the email.",
                      ("ambiguous_reference",), reference_state="multiple")
    if not references:
        return result(*base, "NEEDS_INFORMATION", "The email has no recognizable service reference.",
                      ("missing_reference",), reference_state="absent")

    digits, (field, raw_reference) = next(iter(references.items()))
    if len(digits) > 5:
        return result(*base, "ESCALATE", "Review the unusual service reference in the email.",
                      ("invalid_reference",), reference_state="invalid")

    evidence = ({"source": "inbox", "email_id": email_id, "field": field, "value": raw_reference},)
    if len(digits) < 5:
        return result(*base, "NEEDS_INFORMATION", "The service reference is incomplete.",
                      ("incomplete_reference",), evidence=evidence, reference_state="incomplete",
                      draft="Could you share the complete service request number so we can check your request?")

    count = ticket_counts[f"SR-{digits}"]
    if count == 0:
        return result(*base, "NEEDS_INFORMATION",
                      "The reference is absent from this export. Verify it in the live system.",
                      ("reference_not_in_export",), evidence=evidence, reference_state="not_in_export",
                      draft="Could you double-check your service request number? "
                            "If it’s correct, please let us know which appliance the visit is for.")
    if count > 1:
        return result(*base, "ESCALATE", "Multiple export records use this reference.",
                      ("duplicate_ticket_reference",), evidence=evidence, reference_state="duplicate_in_export")
    return result(*base, "NEEDS_INFORMATION",
                  "The reference appears in the export. Verify the customer and current status before replying.",
                  ("ownership_unverified", "snapshot_only"), evidence=evidence, reference_state="present_unverified")


def process_email(email, email_id, index, ticket_counts):
    text = email["subject"] + "\n" + email["body"]
    for pattern, intent, queue, flag, reason in REVIEW_RULES:
        if re.search(pattern, text, re.I):
            return result(email_id, index, intent, queue, "ESCALATE", reason, (flag,))
    references = find_references(email)
    if references or re.search(r"\b(?:service|technician|appointment|status|repair|support request)\b", text, re.I):
        row = service_review(email_id, index, ticket_counts, references)
        if row["draft"] and not STATUS_REQUEST.search(text):
            return result(email_id, index, "other", "general_review", "ESCALATE",
                          "Read the request and verify the reference before deciding how to reply.",
                          (*row["risk_flags"], "unclear_service_intent"),
                          evidence=row["evidence"], reference_state=row["reference_state"])
        return row
    if (email["subject"].strip().casefold() == "partnership"
            and re.search(r"\bwe run\b.*\bshow you\b", email["body"], re.I | re.S)):
        return result(email_id, index, "sales_solicitation", "outside_support", "NO_REPLY",
                      "The email pitches a vendor product and has no customer service request.")
    return result(email_id, index, "other", "general_review", "ESCALATE",
                  "Staff should assess the request and decide the next step.", ("manual_classification",))


def process_inbox(inbox, ticket_counts):
    counts = Counter(original_id(email) for email in inbox)
    reserved = set(counts)
    results = []
    seen_references = {}
    for index, email in enumerate(inbox, 1):
        email_id = original_id(email)
        if email_id is None or counts[email_id] > 1:
            email_id = f"@row-{index}"
            while email_id in reserved:
                email_id = "@" + email_id
            results.append(result(email_id, index, "invalid_message", "general_review", "ESCALATE",
                                  "The source ID is missing or duplicated. Review the cited source row.",
                                  ("invalid_message_id",)))
        elif not valid_message(email):
            results.append(result(email_id, index, "invalid_message", "general_review", "ESCALATE",
                                  "The message content or timestamp is invalid. Review the cited source row.",
                                  ("invalid_message_fields",)))
        else:
            row = process_email(email, email_id, index, ticket_counts)
            if row["intent"] in ("service_status", "technician_follow_up"):
                references = find_references(email)
                if len(references) == 1:
                    digits = next(iter(references))
                    if len(digits) == 5:
                        earlier = seen_references.setdefault(digits, [])
                        row["prior_same_reference"] = earlier.copy()
                        earlier.append(email_id)
            results.append(row)
    return {
        "summary": {
            "input_count": len(inbox),
            "output_count": len(results),
            "decisions": dict(sorted(Counter(row["decision"] for row in results).items())),
            "draft_count": sum(row["draft"] is not None for row in results),
            "sent_count": 0,
        },
        "messages": results,
    }


def write_output(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as output:
        temporary_path = Path(output.name)
        try:
            json.dump(report, output, ensure_ascii=False, indent=2)
            output.write("\n")
            output.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("client-inbox.json"))
    parser.add_argument("--output", type=Path, default=Path("outputs/processed_inbox.json"))
    args = parser.parse_args()
    try:
        if args.input.resolve() == args.output.resolve():
            parser.error("The input and output paths must differ.")
        inbox, ticket_counts = read_source(args.input)
        report = process_inbox(inbox, ticket_counts)
        write_output(args.output, report)
    except (OSError, ValueError) as error:
        parser.exit(1, f"SupportPilot: {error}\n")
    print(json.dumps(report["summary"], sort_keys=True))


if __name__ == "__main__":
    main()
