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
SERVICE_LANGUAGE = re.compile(r"\b(?:service|technician|appointment|status|repair|support request)\b", re.I)
CUSTOMER_PROBLEM = re.compile(
    r"\b(?:product|appliance|fridge|refrigerator|air conditioner|air fryer|microwave|oven|"
    r"washing machine|washer|dryer|dishwasher|geyser|mixer|water purifier|stove|plug|socket|coolers?|heaters?|"
    r"problem|issue|fault|defect|broken|damaged|leaks?|complaint|injur(?:y|ed)|sick|"
    r"(?:doesn['’]t|didn['’]t|stopped) work(?:ing)?)\b", re.I,
)
SALES_PHRASES = ["show you a demo"] + [
    f"show you how we {modal} {action}"
    for modal in ("can", "could")
    for action in ("cut", "reduce", "improve", "automate")
]
# Match complete phrases so, for example, "a demolition" cannot count as "a demo".
SALES_OFFER = re.compile(r"\b(?:" + "|".join(map(re.escape, SALES_PHRASES)) + r")\b", re.I)

STATUS_HEADINGS = {
    "service", "service request", "service date", "visit date", "appointment date", "technician visit",
    "status", "status update", "status update needed", "status please", "status of my service request",
    "service request status", "service request status update", "service request status update needed",
    "service request status please", "service request status of my service request",
}
STATUS_QUESTIONS = {
    "status", "status please", "any update", "kab hoga", "kab hoga please batao",
    "is it today", "is it tomorrow", "is it today or not", "is it tomorrow or not",
    "is it confirmed for today", "is it confirmed for tomorrow",
    "is it confirmed for today or not", "is it confirmed for tomorrow or not",
}
SERVICE_TOPICS = {"service", "visit", "appointment", "technician"}
STATUS_DETAILS = {"status", "date", "visit date", "service date", "appointment date"}

# Ticket placement and optional context are checked separately from the question.
TICKET_PHRASE = r"(?:(?:my )?(?:ticket|service(?: request)?) )?<ref>"
BOOKING_DAY = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|today|tomorrow|yesterday)"
SUBJECT_TICKET = re.compile(rf" (?:for )?{TICKET_PHRASE}$", re.I)
LEADING_TICKET = re.compile(rf"^{TICKET_PHRASE}(?: again)?\s*[-,.:]?\s+", re.I)
TRAILING_TICKET = re.compile(rf" (?:for|of) {TICKET_PHRASE}$", re.I)
SCHEDULE_QUESTION = re.compile(rf"(?:can|could) you tell me when {TICKET_PHRASE} is scheduled", re.I)
GREETING = re.compile(r"^(?:hi|hello)[,!.]? ", re.I)
SIGN_OFF = re.compile(r" (?:thanks|thank you)(?:, (?-i:[A-Z][a-z]+(?: [A-Z][a-z]+)?))?[!.]?$", re.I)
WORK_CONTEXT = re.compile(r" I need to (?:take leave|take time off) from work[.]?$", re.I)
BOOKING_CONTEXT = re.compile(rf"[,.]? (?:it was )?booked on {BOOKING_DAY}[.]?$", re.I)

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

REVIEW_RULES = (
    (r"\b(?:burning|smoke|smoking|spark(?:s|ed|ing)?|flames?|overheat(?:s|ed|ing)?|electric(?:al)? shocks?)\b"
     r"|\b(?:caught fire|catching fire|on fire|explod(?:e[ds]?|ing)|explosion|"
     r"gas (?:smell|leak)|smell(?:ed|s|ing)? (?:of |like )?gas|melt(?:ed|ing) (?:power )?(?:plug|socket)|"
     r"(?:plug|socket) melt(?:ed|ing)|gave (?:me|us) a shock|shocked (?:me|us|my \w+)|"
     r"(?:giv(?:es|ing)|gave) (?:an? )?(?:electric(?:al)? )?current|bijli ka jhatka(?: laga)?|"
     r"(?:got|was|were) (?:hurt|injured)|made (?:me|us|my \w+) sick|"
     r"dhu(?:a|aa)n? aa raha hai|is (?:it|this) safe to use)\b",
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
        **{field: ticket[field] if isinstance(ticket.get(field), str) else None
           for field in ("status", "visit_date", "slot")},
    }
    return "present_unverified", evidence, preview


def is_status_question(question):
    if question in STATUS_QUESTIONS:
        return True

    if question.startswith(("when is ", "when will ")):
        detail = question.split(" ", 2)[2]
        if detail.startswith(("my ", "the ")):
            detail = detail.split(" ", 1)[1]
        topic, _, action = detail.partition(" ")
        return topic in SERVICE_TOPICS and action in {"", "happen", "arrive", "come"}

    for opening in ("please ", "could you ", "can you "):
        if question.startswith(opening):
            question = question.removeprefix(opening)
            break
    for request in ("confirm ", "share ", "check ", "tell me "):
        if question.startswith(request):
            detail = question.removeprefix(request).removeprefix("the ")
            return detail in STATUS_DETAILS
    return False


def without_question_punctuation(text):
    return text[:-1] if text.endswith(("?", ".")) else text


def simple_status_request(email):
    subject = " ".join(REFERENCE.sub("<ref>", email["subject"]).split())
    if subject:
        heading = SUBJECT_TICKET.sub("", without_question_punctuation(subject)).lower()
        if heading not in STATUS_HEADINGS and not is_status_question(heading):
            return False

    body = " ".join(REFERENCE.sub("<ref>", email["body"]).split())
    body = GREETING.sub("", body)
    for context in (SIGN_OFF, WORK_CONTEXT, BOOKING_CONTEXT):
        body = context.sub("", body)
    body = without_question_punctuation(body)
    if SCHEDULE_QUESTION.fullmatch(body):
        return True

    question, used_leading_ticket = LEADING_TICKET.subn("", body)
    if not used_leading_ticket:
        question = TRAILING_TICKET.sub("", question)
    return is_status_question(question.lower())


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
    for pattern, intent, queue, flag, reason in REVIEW_RULES:
        if re.search(pattern, text, re.I):
            return result(email_id, index, intent, queue, "ESCALATE", reason, (flag,))
    if (email["subject"].strip().casefold() == "partnership"
            and re.search(r"\bwe run\b.*\bshow you\b", email["body"], re.I | re.S)):
        if CUSTOMER_PROBLEM.search(text):
            return result(email_id, index, "possible_customer_issue", "general_review", "ESCALATE",
                          "Review the product or problem mentioned alongside the sales language.",
                          ("possible_customer_issue",))
        if state == "absent" and not SERVICE_LANGUAGE.search(text) and SALES_OFFER.search(email["body"]):
            return result(email_id, index, "sales_solicitation", "outside_support", "NO_REPLY",
                          "The email pitches a vendor product and has no customer service request.")
    if state != "absent" or SERVICE_LANGUAGE.search(text):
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
            results.append(result(email_id, index, "invalid_message", "general_review", "ESCALATE",
                                  "The source ID is missing or duplicated. Review the cited source row.",
                                  ("invalid_message_id",)))
        elif not valid_message(email):
            results.append(result(email_id, index, "invalid_message", "general_review", "ESCALATE",
                                  "The message content or timestamp is invalid. Review the cited source row.",
                                  ("invalid_message_fields",)))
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
