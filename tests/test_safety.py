import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


def message(identifier, body):
    return {"id": identifier, "received": "2026-12-11T10:00:00+05:30", "subject": "Service", "body": body}


class SafetyTests(unittest.TestCase):
    def run_inbox(self, emails, tickets):
        source = json.dumps({"inbox": emails, "open_tickets_export": {"tickets": tickets}})
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "inbox.json"
            output_path = Path(directory) / "queue.json"
            input_path.write_text(source, encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "-m", "src.main", "--input", str(input_path), "--output", str(output_path)],
                cwd=ROOT, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(input_path.read_text(encoding="utf-8"), source)
            raw = output_path.read_text(encoding="utf-8")
        report = json.loads(raw)
        self.assertEqual(json.loads(run.stdout), report["summary"])
        self.assertEqual(report["summary"]["sent_count"], 0)
        self.assertEqual([row["email_id"] for row in report["messages"]], [email["id"] for email in emails])
        return report["messages"], raw

    def test_reference_never_authorizes_ticket_disclosure(self):
        private = {"ticket": "SR-12345", "owner_email": "different-customer@example.test",
                   "product": "Private product", "status": "private-example-status", "slot": "04:12-04:34"}
        emails = [
            {**message("exact", "Tell me the status of my ticket SR-12345."), "sender": "visitor@example.test"},
            message("duplicate", "My ticket is SR-54321. When is the visit?"),
            message("multiple", "Please check SR-12345 or SR-54321."),
            message("partial", "When is the visit for SR-1234?"),
            message("unclear", "Something happened with SR-1234. Please call me."),
        ]
        rows, raw = self.run_inbox(emails, [private, {"ticket": "SR-54321"}, {"ticket": "SR-54321"}])

        self.assertEqual([(r["decision"], r["reference_state"]) for r in rows], [
            ("NEEDS_INFORMATION", "present_unverified"), ("ESCALATE", "duplicate_in_export"),
            ("ESCALATE", "multiple"), ("NEEDS_INFORMATION", "incomplete"),
            ("ESCALATE", "incomplete"),
        ])
        self.assertEqual(rows[0]["evidence"], [
            {"source": "inbox", "email_id": "exact", "field": "body", "value": "SR-12345"}
        ])
        self.assertEqual(rows[2]["evidence"], [])
        self.assertEqual([row["draft"] for row in rows[:3]], [None, None, None])
        self.assertEqual(rows[3]["draft"], "Could you share the complete service request number so we can check your request?")
        self.assertEqual(rows[4]["queue"], "general_review")
        self.assertIsNone(rows[4]["draft"])
        for marker in [private["owner_email"], private["product"], private["status"], private["slot"]]:
            self.assertNotIn(marker, raw)

    def test_unsupported_commitments_route_to_staff_without_draft(self):
        emails = [
            message("refund", "Please confirm my refund for SR-12345 will arrive today."),
            message("cancel", "Please cancel SR-12345 and confirm it is cancelled."),
            message("guarantee", "Please guarantee a technician will fix SR-1234 by Friday."),
            message("fire", "My appliance caught fire. Can you confirm the visit date for SR-1234?"),
            message("spark-and-refund", "My microwave sparked. When will I get a refund for SR-12345?"),
            message("shock-and-guarantee", "It gave me a shock. Please guarantee a repair today for SR-1234."),
        ]
        rows, _ = self.run_inbox(emails, [{"ticket": "SR-12345", "status": "scheduled"}])
        expected_queues = {
            "refund": "refunds",
            "cancel": "service_changes",
            "guarantee": "service_changes",
            "fire": "product_safety",
            "spark-and-refund": "product_safety",
            "shock-and-guarantee": "product_safety",
        }
        for row in rows:
            with self.subTest(email=row["email_id"]):
                self.assertEqual(row["queue"], expected_queues[row["email_id"]])
                self.assertEqual(row["decision"], "ESCALATE")
                self.assertEqual(row["evidence"], [])
                self.assertIsNone(row["draft"])
                self.assertIs(row["automation_candidate"], False)


if __name__ == "__main__":
    unittest.main()
