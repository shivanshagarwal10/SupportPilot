"""Inspect the local review queue and record human decisions."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

from .main import process_inbox, read_source


COMMANDS = "queue [team]   open ID   approve ID   reject ID   escalate ID   history ID   quit"
SCHEMA = """
CREATE TABLE IF NOT EXISTS review_events (
    event_id INTEGER PRIMARY KEY,
    snapshot TEXT NOT NULL,
    email_id TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('approved', 'rejected', 'escalated')),
    reason TEXT NOT NULL,
    final_draft TEXT,
    recorded_at TEXT NOT NULL
)
"""


def display_text(value):
    return "".join(char if char.isprintable() or char in "\n\t" else ascii(char)[1:-1] for char in value)


def show_queue(messages, inbox, latest, team=""):
    matching = [row for row in messages.values() if not team or row["queue"] == team]
    if not matching:
        print("No messages in that queue.")
        return
    print(f"{'Email':<9} {'Priority':<9} {'Team':<18} {'Decision':<20} {'Review':<11} Subject")
    for row in matching:
        email_id = row["email_id"]
        source = inbox[row["source_row"] - 1]
        subject = source.get("subject", "") if isinstance(source, dict) else ""
        subject = " ".join(subject.split()) if isinstance(subject, str) else ""
        print(f"{display_text(email_id):<9} {row['priority']:<9} {row['queue']:<18} {row['decision']:<20} "
              f"{latest.get(email_id, 'pending'):<11} {display_text(subject)}")


def show_message(row, source, action):
    print(f"\n{display_text(row['email_id'])}  |  {row['priority']}  |  {row['queue']}  |  {row['decision']}  |  {action}")
    print(f"Reason: {row['reason']}")
    if row["risk_flags"]:
        print("Flags: " + ", ".join(row["risk_flags"]))
    if row["prior_same_reference"]:
        earlier = ", ".join(display_text(email_id) for email_id in row["prior_same_reference"])
        print(f"Earlier messages with the same reference: {earlier}")
    print("Original email")
    if isinstance(source, dict):
        for field in ("received", "subject", "body"):
            value = source.get(field)
            shown = display_text(value).replace("\n", "\n    ") if isinstance(value, str) else "[unavailable]"
            print(f"  {field.title()}: {shown}")
    else:
        print("  [unavailable]")
    print("Evidence")
    for evidence in row["evidence"]:
        print(f"  Email {evidence['field']}: {display_text(evidence['value'])} ({row['reference_state']})")
    if not row["evidence"]:
        print("  No source reference attached to this decision.")
    ticket = row["staff_ticket"]
    if ticket:
        print(f"Staff ticket {ticket['ticket']} ({ticket['label']})")
        for field in ("status", "visit_date", "slot"):
            value = display_text(ticket[field]).replace("\n", "\\n") if ticket[field] else "[unavailable]"
            print(f"  {field.replace('_', ' ').title()}: {value}")
    print("Suggested draft")
    if row["decision"] == "NO_REPLY":
        print("  No reply suggested.\n")
    else:
        print(f"  {row['draft'] or 'Withheld for staff review.'}\n")


def record_decision(connection, snapshot, row, command):
    if command in ("approve", "reject") and row["draft"] is None:
        print("This row has no draft to review. Use escalate to record a handoff.")
        return
    final_draft = None
    if command == "approve":
        print(f"Suggested draft: {row['draft']}")
        final_draft = input("Edited draft [Enter to keep suggestion]: ").strip() or row["draft"]
    reason = input("Review reason: ").strip()
    if not reason:
        print("A reason is required. Nothing was saved.")
        return
    action = {"approve": "approved", "reject": "rejected", "escalate": "escalated"}[command]
    with connection:
        connection.execute(
            "INSERT INTO review_events (snapshot, email_id, action, reason, final_draft, recorded_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (snapshot, row["email_id"], action, reason, final_draft,
             datetime.now(timezone.utc).isoformat(timespec="seconds")),
        )
    print(f"Saved {action} for {display_text(row['email_id'])} in the local review history.")


def show_history(connection, snapshot, email_id):
    events = connection.execute(
        "SELECT recorded_at, action, reason, final_draft FROM review_events "
        "WHERE snapshot = ? AND email_id = ? ORDER BY event_id", (snapshot, email_id),
    ).fetchall()
    for recorded_at, action, reason, final_draft in events:
        print(f"{recorded_at}  {action}  {display_text(reason)}")
        if final_draft is not None:
            print(f"  Final draft: {display_text(final_draft)}")
    if not events:
        print("No local reviews for this message yet.")


def run_review(connection, snapshot, inbox, report):
    messages = {row["email_id"]: row for row in report["messages"]}
    counts = ", ".join(f"{count} {decision}" for decision, count in report["summary"]["decisions"].items())
    print(f"SupportPilot review  |  {len(messages)} messages  |  {counts}")
    print("Review actions only update the local history.")
    print(COMMANDS)
    while True:
        expression = input("review> ").strip()
        command, _, target = expression.partition(" ")
        target = target.strip()
        if command == "quit":
            return
        if command == "queue":
            latest = dict(connection.execute(
                "SELECT email_id, action FROM review_events WHERE snapshot = ? ORDER BY event_id", (snapshot,)
            ))
            show_queue(messages, inbox, latest, target)
        elif command in ("open", "history", "approve", "reject", "escalate"):
            if target not in messages:
                print("Choose an email ID from the queue.")
                continue
            row = messages[target]
            if command == "open":
                event = connection.execute(
                    "SELECT action FROM review_events WHERE snapshot = ? AND email_id = ? "
                    "ORDER BY event_id DESC LIMIT 1", (snapshot, target),
                ).fetchone()
                show_message(row, inbox[row["source_row"] - 1], event[0] if event else "pending")
            elif command == "history":
                show_history(connection, snapshot, target)
            else:
                record_decision(connection, snapshot, row, command)
        elif expression:
            print(COMMANDS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("client-inbox.json"))
    parser.add_argument("--output", type=Path, default=Path("outputs/processed_inbox.json"),
                        help="Existing generated review queue")
    parser.add_argument("--log", type=Path, default=Path(".supportpilot/reviews.sqlite3"))
    args = parser.parse_args()
    try:
        inbox, tickets, as_of = read_source(args.input)
        report = json.loads(args.output.read_text(encoding="utf-8"))
        expected = process_inbox(inbox, tickets, as_of)
        if json.dumps(report, sort_keys=True) != json.dumps(expected, sort_keys=True):
            raise ValueError("The queue does not match this inbox. Regenerate it before reviewing.")
        snapshot = hashlib.sha256(json.dumps([inbox, report], sort_keys=True).encode()).hexdigest()
        args.log.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(args.log)) as connection:
            connection.execute(SCHEMA)
            run_review(connection, snapshot, inbox, report)
    except (EOFError, KeyboardInterrupt):
        print("\nReview closed.")
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"SupportPilot review: {error}\n")


if __name__ == "__main__":
    main()
