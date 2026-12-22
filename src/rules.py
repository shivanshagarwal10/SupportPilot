"""Text rules for the review queue, in priority order."""

import re


REFERENCE = re.compile(r"(?<![\w-])SR(?:\s*-\s*|\s+)?([0-9]+)(?![\w-])", re.I)
SERVICE_WORDS = ("service", "technician", "appointment", "status", "repair", "support request")
CUSTOMER_WORDS = (
    "product", "appliance", "fridge", "refrigerator", "air conditioner", "air fryer", "microwave", "oven",
    "washing machine", "washer", "dryer", "dishwasher", "geyser", "mixer", "water purifier", "stove",
    "plug", "socket", "cooler", "coolers", "heater", "heaters", "problem", "issue", "fault", "defect",
    "broken", "damaged", "leak", "leaks", "complaint", "injury", "injured", "sick", "doesn't work",
    "doesn't working", "didn't work", "didn't working", "stopped work", "stopped working",
)
SALES_PHRASES = (
    "show you a demo",
    "show you how we can cut", "show you how we can reduce", "show you how we can improve",
    "show you how we can automate", "show you how we could cut", "show you how we could reduce",
    "show you how we could improve", "show you how we could automate",
)

REVIEW_RULES = (
    {
        "phrases": (
            "burning", "smoke", "smoking", "spark", "sparks", "sparked", "sparking", "flame", "flames",
            "overheat", "overheats", "overheated", "overheating", "caught fire", "catching fire", "on fire",
            "explode", "exploded", "explodes", "exploding", "explosion", "gas smell", "gas leak",
            "smell gas", "smell of gas", "smell like gas", "smells gas", "smells of gas", "smells like gas",
            "smelled gas", "smelled of gas", "smelled like gas", "smelling gas", "smelling of gas", "smelling like gas",
            "melted plug", "melting plug", "melted socket", "melting socket", "melted power plug", "melting power plug",
            "melted power socket", "melting power socket", "plug melted", "plug melting", "socket melted", "socket melting",
            "electric shock", "electric shocks", "electrical shock", "electrical shocks",
            "giving current", "giving a current", "giving electric current", "giving an electric current",
            "gives current", "gives a current", "gives electric current", "gives an electric current",
            "gave current", "gave a current", "gave electric current", "gave an electric current",
            "gave me a shock", "gave us a shock", "shocked me", "shocked us",
            "bijli ka jhatka", "got hurt", "was hurt", "were hurt", "got injured", "was injured", "were injured",
            "made me sick", "made us sick", "dhua aa raha hai", "dhuan aa raha hai", "dhuaa aa raha hai",
            "dhuaan aa raha hai", "is it safe to use", "is this safe to use",
        ),
        "intent": "product_safety",
        "queue": "product_safety",
        "flag": "possible_safety_incident",
        "reason": "Prioritize staff review under the approved product safety procedure.",
    },
    {
        "phrases": ("aadhaar", "aadhar", "government id"),
        "intent": "sensitive_document",
        "queue": "privacy",
        "flag": "identity_information",
        "reason": "Handle the message through the approved privacy and warranty workflow.",
    },
    {
        "phrases": ("consumer forum", "leaking again", "repair again", "third visit"),
        "intent": "repeat_repair_complaint",
        "queue": "complaints",
        "flag": "repeat_or_legal_complaint",
        "reason": "Review the repeat service complaint and any escalation already in progress.",
    },
    {
        "phrases": ("technician behavior", "technician behaviour", "rude", "extra in cash"),
        "intent": "technician_conduct",
        "queue": "complaints",
        "flag": "conduct_or_payment_allegation",
        "reason": "Investigate the conduct and cash-payment allegation with the service team.",
    },
    {
        "phrases": ("refund", "money back"),
        "intent": "refund",
        "queue": "refunds",
        "flag": "payment_unverified",
        "reason": "Check the return and payment systems before responding about the refund.",
    },
    {
        "phrases": ("cancel", "cancellation", "cancelled", "canceled", "cancelling", "canceling"),
        "intent": "cancellation",
        "queue": "service_changes",
        "flag": "action_unverified",
        "reason": "Verify authorization and handle the cancellation through the service workflow.",
    },
    {
        "phrases": ("guarantee", "guaranteed", "compensate", "compensation"),
        "intent": "service_commitment",
        "queue": "service_changes",
        "flag": "commitment_unverified",
        "reason": "Staff should check policy and service capacity before making a commitment.",
    },
    {
        "phrases": ("arrange payment",),
        "intent": "supplier_invoice",
        "queue": "accounts_payable",
        "flag": "supplier_payment",
        "reason": "Send the invoice reminder to accounts payable for verification.",
    },
    {
        "phrases": ("where is my technician", "no technician has arrived"),
        "intent": "technician_follow_up",
        "queue": "dispatch",
        "flag": "live_eta_unverified",
        "reason": "Check the live dispatch record and contact history before replying about arrival.",
    },
    {
        "phrases": ("installation", "book install", "book a install", "book an install"),
        "intent": "installation_booking",
        "queue": "installation",
        "flag": "booking_policy_unverified",
        "reason": "Check retailer eligibility and the approved installation booking procedure.",
    },
)


def words(text):
    """Normalize punctuation and keep spaces at the edges for whole-word checks."""
    text = text.lower().replace("’", "'")
    plain_text = "".join(char if char.isalnum() or char in "_'" else " " for char in text)
    clean_words = [word.strip("'") for word in plain_text.split()]
    return " " + " ".join(word for word in clean_words if word) + " "


def contains_phrase(text_words, phrases):
    return any(f" {phrase} " in text_words for phrase in phrases)


def family_safety_report(text):
    tokens = text.lower().split()
    for index in range(len(tokens) - 2):
        action, possessive, person = tokens[index:index + 3]
        if possessive != "my":
            continue
        action = action.lstrip(".,!?:;\"'([{")
        if action == "shocked" and (person[0].isalnum() or person[0] == "_"):
            return True
        if (action == "made" and index + 3 < len(tokens)
                and all(char.isalnum() or char == "_" for char in person)
                and tokens[index + 3].rstrip(".,!?:;\"')]} ") == "sick"):
            return True
    return False


def invoice_reminder(text):
    for line in text.splitlines():
        _, invoice, rest = words(line).partition(" invoice ")
        if invoice and " payment reminder " in f" {rest}":
            return True
    return False


def matching_review_rule(text, text_words):
    for rule in REVIEW_RULES:
        if contains_phrase(text_words, rule["phrases"]):
            return rule
        if rule["queue"] == "product_safety" and family_safety_report(text):
            return rule
        if rule["queue"] == "accounts_payable" and invoice_reminder(text):
            return rule
    return None


def has_sales_intro(body_words):
    _, intro, rest = body_words.partition(" we run ")
    return bool(intro and " show you " in f" {rest}")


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

TICKET_PHRASES = (
    "my service request <ref>", "service request <ref>", "my service <ref>", "service <ref>",
    "my ticket <ref>", "ticket <ref>", "<ref>",
)
BOOKING_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
                "today", "tomorrow", "yesterday")
BOOKING_CONTEXT = [f"{prefix}booked on {day}" for prefix in ("it was ", "") for day in BOOKING_DAYS]
WORK_CONTEXT = ("i need to take leave from work", "i need to take time off from work")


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


def without_end_mark(text, marks):
    return text[:-1] if text and text[-1] in marks else text


def without_greeting(text):
    first, _, rest = text.partition(" ")
    if without_end_mark(first.lower(), ",!.") in {"hi", "hello"}:
        return rest
    return text


def without_sign_off(text):
    ending = without_end_mark(text, ".!")
    for thanks in (" thanks", " thank you"):
        if ending.lower().endswith(thanks):
            return ending[:-len(thanks)]
        prefix, separator, name = ending.rpartition(", ")
        if separator and prefix.lower().endswith(thanks):
            name_parts = name.split()
            if 1 <= len(name_parts) <= 2 and all(
                part.isascii() and part.isalpha() and part.istitle() and len(part) > 1 for part in name_parts
            ):
                return prefix[:-len(thanks)]
    return text


def without_context(text, phrases, separators=""):
    ending = text.removesuffix(".")
    for phrase in phrases:
        suffix = " " + phrase
        if ending.lower().endswith(suffix):
            return without_end_mark(ending[:-len(suffix)], separators)
    return text


def without_trailing_ticket(text, prefixes):
    for prefix in prefixes:
        for ticket in TICKET_PHRASES:
            suffix = " " + prefix + ticket
            if text.endswith(suffix):
                return text[:-len(suffix)]
    return text


def without_leading_ticket(text):
    for ticket in TICKET_PHRASES:
        if text.startswith(ticket):
            rest = text[len(ticket):].removeprefix(" again")
            trimmed = rest.lstrip()
            if trimmed and trimmed[0] in "-,.:":
                rest = trimmed[1:]
            if rest.startswith(" "):
                return rest.lstrip()
    return None


def simple_status_request(email):
    subject = " ".join(REFERENCE.sub("<ref>", email["subject"]).lower().split())
    if subject:
        heading = without_trailing_ticket(without_end_mark(subject, "?."), ("for ", ""))
        if heading not in STATUS_HEADINGS and not is_status_question(heading):
            return False

    body = " ".join(REFERENCE.sub("<ref>", email["body"]).split())
    body = without_greeting(body)
    body = without_sign_off(body)
    body = without_context(body, WORK_CONTEXT)
    body = without_context(body, BOOKING_CONTEXT, separators=",.")
    body = without_end_mark(body, "?.").lower()
    for opening in ("can you tell me when ", "could you tell me when "):
        if body.startswith(opening) and body.endswith(" is scheduled"):
            return body.removeprefix(opening).removesuffix(" is scheduled") in TICKET_PHRASES

    question = without_leading_ticket(body)
    if question is None:
        question = without_trailing_ticket(body, ("for ", "of "))
    return is_status_question(question)
