"""Build a local support review queue from an inbox and ticket snapshot."""

import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re
import tempfile

from .rules import (
    CUSTOMER_WORDS, REFERENCE, SALES_PHRASES, SERVICE_WORDS, contains_phrase,
    has_sales_intro, matching_review_rule, simple_status_request, words,
)


TICKET_ID = re.compile(r"SR-[0-9]{5}")

PRIORITY_BY_QUEUE = {
    "product_safety": "critical",
    "complaints": "urgent",
    "privacy": "urgent",
    "service_changes": "urgent",
    "dispatch": "urgent",
    "general_review": "urgent",
    "accounts_payable": "low",
    "outside_support": "low",
}
PRIORITY_ORDER = {"critical": 0, "urgent": 1, "normal": 2, "low": 3}

def read_source(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("inbox"), list):
        raise ValueError("Expected an object containing an inbox array.")
    export = data.get("open_tickets_export")
    if not isinstance(export, dict) or not isinstance(export.get("tickets"), list):
        raise ValueError("Expected open_tickets_export.tickets to be an array.")
    tickets = {}
    for index, ticket in enumerate(export["tickets"], 1):
        identifier = ticket.get("ticket") if isinstance(ticket, dict) else None
        if not isinstance(identifier, str) or not TICKET_ID.fullmatch(identifier):
            raise ValueError(f"Export ticket row {index} has an invalid ticket identifier.")
        tickets.setdefault(identifier, []).append(ticket)
    exported_at = export.get("exported_at")
    try:
        as_of = datetime.fromisoformat(exported_at) if isinstance(exported_at, str) else None
    except ValueError:
        as_of = None
    return data["inbox"], tickets, as_of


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


def result(email_id, index, intent, queue, decision, reason, risk_flags=(), *, draft=None):
    return {
        "email_id": email_id,
        "source_row": index,
        "intent": intent,
        "queue": queue,
        "priority": PRIORITY_BY_QUEUE.get(queue, "normal"),
        "decision": decision,
        "reason": reason,
        "risk_flags": list(risk_flags),
        "reference_state": "not_checked",
        "evidence": [],
        "staff_ticket": None,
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


def resolve_reference(email_id, references, tickets, as_of):
    if len(references) > 1:
        return "multiple", [], None
    if not references:
        return "absent", [], None

    digits, (field, raw_reference) = next(iter(references.items()))
    if len(digits) > 5:
        return "invalid", [], None
    evidence = [{"source": "inbox", "email_id": email_id, "field": field, "value": raw_reference}]
    if len(digits) < 5:
        return "incomplete", evidence, None

    identifier = f"SR-{digits}"
    matches = tickets.get(identifier, [])
    if not matches:
        return "not_in_export", evidence, None
    if len(matches) > 1:
        return "duplicate_in_export", evidence, None

    ticket = matches[0]
    preview = {
        "ticket": identifier,
        "label": f"unverified, as of {as_of:%H:%M}" if as_of is not None else "unverified, export time unavailable",
        "as_of": as_of.isoformat() if as_of is not None else None,
    }
    for field in ("status", "visit_date", "slot"):
        value = ticket.get(field)
        preview[field] = value if isinstance(value, str) else None
    return "present_unverified", evidence, preview


def service_review(email, email_id, index, state):
    base = (email_id, index, "service_status", "service")
    if state == "multiple":
        return result(*base, "ESCALATE", "Review the different service references in the email.",
                      ("ambiguous_reference",))
    if not simple_status_request(email):
        return result(email_id, index, "other", "general_review", "ESCALATE",
                      "Read the full message before deciding how to reply. Its wording goes beyond the routine status rules.",
                      ("extra_or_unclear_request",))
    if state == "absent":
        return result(*base, "NEEDS_INFORMATION", "The email has no recognizable service reference.",
                      ("missing_reference",))
    if state == "invalid":
        return result(*base, "ESCALATE", "Review the unusual service reference in the email.",
                      ("invalid_reference",))
    if state == "duplicate_in_export":
        return result(*base, "ESCALATE", "Multiple export records use this reference.",
                      ("duplicate_ticket_reference",))
    if state == "present_unverified":
        return result(*base, "NEEDS_INFORMATION",
                      "The reference appears in the export. Verify the customer and current status before replying.",
                      ("ownership_unverified", "snapshot_only"))
    if state == "incomplete":
        return result(*base, "NEEDS_INFORMATION", "The service reference is incomplete.",
                      ("incomplete_reference",),
                      draft="Could you share the complete service request number so we can check your request?")
    return result(*base, "NEEDS_INFORMATION",
                  "The reference is absent from this export. Verify it in the live system.",
                  ("reference_not_in_export",),
                  draft="Could you double-check your service request number? "
                        "If it’s correct, please let us know which appliance the visit is for.")


def process_email(email, email_id, index, state):
    text = email["subject"] + "\n" + email["body"]
    text_words = words(text)
    rule = matching_review_rule(text, text_words)
    if rule:
        return result(email_id, index, rule["intent"], rule["queue"], "ESCALATE", rule["reason"], (rule["flag"],))

    service_language = contains_phrase(text_words, SERVICE_WORDS)
    body_words = words(email["body"])
    if email["subject"].strip().casefold() == "partnership" and has_sales_intro(body_words):
        if contains_phrase(text_words, CUSTOMER_WORDS):
            return result(email_id, index, "possible_customer_issue", "general_review", "ESCALATE",
                          "Review the product or problem mentioned alongside the sales language.",
                          ("possible_customer_issue",))
        if state == "absent" and not service_language and contains_phrase(body_words, SALES_PHRASES):
            return result(email_id, index, "sales_solicitation", "outside_support", "NO_REPLY",
                          "The email pitches a vendor product and has no customer service request.")
    if state != "absent" or service_language:
        return service_review(email, email_id, index, state)
    return result(email_id, index, "other", "general_review", "ESCALATE",
                  "Staff should assess the request and decide the next step.", ("manual_classification",))


def process_inbox(inbox, tickets, as_of):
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
            row = result(email_id, index, "invalid_message", "general_review", "ESCALATE",
                         "The source ID is missing or duplicated. Review the cited source row.",
                         ("invalid_message_id",))
        elif not valid_message(email):
            row = result(email_id, index, "invalid_message", "general_review", "ESCALATE",
                         "The message content or timestamp is invalid. Review the cited source row.",
                         ("invalid_message_fields",))
        else:
            references = find_references(email)
            state, evidence, preview = resolve_reference(email_id, references, tickets, as_of)
            row = process_email(email, email_id, index, state)
            row.update(reference_state=state, evidence=evidence, staff_ticket=preview)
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
        "messages": sorted(results, key=lambda row: PRIORITY_ORDER[row["priority"]]),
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
        inbox, tickets, as_of = read_source(args.input)
        report = process_inbox(inbox, tickets, as_of)
        write_output(args.output, report)
    except (OSError, ValueError) as error:
        parser.exit(1, f"SupportPilot: {error}\n")
    print(json.dumps(report["summary"], sort_keys=True))


if __name__ == "__main__":
    main()
