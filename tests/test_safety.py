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
        source = json.dumps({"inbox": emails, "open_tickets_export": {
            "exported_at": "2026-12-11T07:00:00+05:30", "tickets": tickets,
        }})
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
        source_order = sorted(report["messages"], key=lambda row: row["source_row"])
        self.assertEqual([row["email_id"] for row in source_order], [email["id"] for email in emails])
        return report["messages"], raw

    def test_reference_never_authorizes_ticket_disclosure(self):
        private = {"ticket": "SR-12345", "owner_email": "different-customer@example.test",
                   "product": "Private product", "status": "private-example-status",
                   "visit_date": "2026-12-20", "slot": "04:12-04:34"}
        emails = [
            {**message("exact", "Tell me the status of my ticket SR-12345."), "sender": "visitor@example.test"},
            message("duplicate", "My ticket is SR-54321. When is the visit?"),
            message("multiple", "Please check SR-12345 or SR-54321."),
            message("partial", "When is the visit for SR-1234?"),
            message("booking", "SR-1234 status please, booked on Monday."),
            message("unclear", "Something happened with SR-1234. Please call me."),
            message("extra", "When is the visit for SR-1234? I also need the manager to call me."),
            message("valid-extra", "SR-12345 status please, booked on Monday. The casing has a crack."),
            message("signed-status", "SR-12345 status please. Thanks, Ravi"),
            message("leave-context", "Can you tell me when SR-12345 is scheduled? I need to take leave from work."),
            message("extra-after-signoff", "SR-12345 status please. Thanks, Ravi. Also, a screw fell out."),
        ]
        rows, raw = self.run_inbox(emails, [private, {"ticket": "SR-54321"}, {"ticket": "SR-54321"}])
        source_order = sorted(rows, key=lambda row: row["source_row"])
        self.assertEqual([(row["decision"], row["reference_state"]) for row in source_order], [
            ("NEEDS_INFORMATION", "present_unverified"), ("ESCALATE", "duplicate_in_export"),
            ("ESCALATE", "multiple"), ("NEEDS_INFORMATION", "incomplete"), ("NEEDS_INFORMATION", "incomplete"),
            ("ESCALATE", "incomplete"), ("ESCALATE", "incomplete"), ("ESCALATE", "present_unverified"),
            ("NEEDS_INFORMATION", "present_unverified"), ("NEEDS_INFORMATION", "present_unverified"),
            ("ESCALATE", "present_unverified"),
        ])
        by_id = {row["email_id"]: row for row in rows}
        self.assertEqual(by_id["exact"]["evidence"], [
            {"source": "inbox", "email_id": "exact", "field": "body", "value": "SR-12345"}
        ])
        staff = by_id["exact"]["staff_ticket"]
        self.assertEqual(staff["label"], "unverified, as of 07:00")
        for field in ("status", "visit_date", "slot"):
            self.assertEqual(staff[field], private[field])
        for identifier in ("duplicate", "multiple", "partial", "booking", "unclear", "extra"):
            self.assertIsNone(by_id[identifier]["staff_ticket"])
        self.assertEqual(by_id["multiple"]["evidence"], [])
        self.assertEqual({row["email_id"] for row in rows if row["draft"]}, {"partial", "booking"})
        self.assertEqual(by_id["partial"]["draft"],
                         "Could you share the complete service request number so we can check your request?")
        self.assertEqual(by_id["booking"]["draft"], by_id["partial"]["draft"])
        self.assertEqual(by_id["valid-extra"]["queue"], "general_review")
        self.assertEqual(by_id["valid-extra"]["priority"], "urgent")
        self.assertIn("extra_or_unclear_request", by_id["valid-extra"]["risk_flags"])
        self.assertEqual(by_id["valid-extra"]["staff_ticket"], staff)
        self.assertEqual(by_id["valid-extra"]["prior_same_reference"], ["exact"])
        for identifier in ("signed-status", "leave-context"):
            self.assertEqual(by_id[identifier]["queue"], "service")
            self.assertEqual(by_id[identifier]["priority"], "normal")
        self.assertEqual(by_id["extra-after-signoff"]["priority"], "urgent")
        self.assertIn("extra_or_unclear_request", by_id["extra-after-signoff"]["risk_flags"])
        drafts = "\n".join(row["draft"] or "" for row in rows)
        for field in ("status", "visit_date", "slot"):
            self.assertNotIn(private[field], drafts)
        for marker in (private["owner_email"], private["product"]):
            self.assertNotIn(marker, raw)

    def test_unsupported_commitments_route_to_staff_without_draft(self):
        emails = [
            message("refund", "Please confirm my refund for SR-12345 will arrive today."),
            message("cancel", "Please cancel SR-12345 and confirm it is cancelled."),
            message("guarantee", "Please guarantee a technician will fix SR-1234 by Friday."),
            message("fire", "My appliance caught fire. Can you confirm the visit date for SR-1234?"),
            message("spark-and-refund", "My microwave sparked. When will I get a refund for SR-12345?"),
            message("shock-and-guarantee", "It gave me a shock. Please guarantee a repair today for SR-1234."),
            message("gas", "There is a gas smell from the unit. When is the visit for SR-1234?"),
            message("plug", "When is the visit for SR-1234? There is a melted plug."),
            message("child", "The unit shocked my son. When is the visit for SR-1234?"),
            message("smoke-hindi", "SR-1234, dhuan aa raha hai. When is the visit?"),
            message("current", "SR-12345. The AC is giving current when touched."),
            message("shock-hindi", "SR-12345, bijli ka jhatka laga."),
            message("injury", "My father got hurt by the machine. Ticket SR-12345."),
            {**message("exploded", "We run a company and can show you. Your fridge exploded."),
             "subject": "Partnership"},
            {**message("product-problem", "We run a company and can show you. Your fridge is broken."),
             "subject": "Partnership"},
            {**message("sick", "We run a hotel and want to show you photos of our cooler that made my son sick."),
             "subject": "Partnership"},
            {**message("heater", "We run a clinic and want to show you what your heater did to a patient."),
             "subject": "Partnership"},
            {**message("vague-pitch", "We run an office and want to show you what happened yesterday."),
             "subject": "Partnership"},
            {**message("vendor", "We run an AI support platform. We'd love to show you a demo."),
             "subject": "Partnership"},
            {**message("invoice", "Please arrange payment for invoice 2291."), "subject": "Payment reminder"},
        ]
        rows, _ = self.run_inbox(emails, [{"ticket": "SR-12345", "status": "scheduled"}])
        expected_queues = {
            "refund": "refunds",
            "cancel": "service_changes",
            "guarantee": "service_changes",
            "fire": "product_safety",
            "spark-and-refund": "product_safety",
            "shock-and-guarantee": "product_safety",
            "gas": "product_safety",
            "plug": "product_safety",
            "child": "product_safety",
            "smoke-hindi": "product_safety",
            "current": "product_safety",
            "shock-hindi": "product_safety",
            "injury": "product_safety",
            "exploded": "product_safety",
            "product-problem": "general_review",
            "sick": "product_safety",
            "heater": "general_review",
            "vague-pitch": "general_review",
            "vendor": "outside_support",
            "invoice": "accounts_payable",
        }
        for row in rows:
            with self.subTest(email=row["email_id"]):
                self.assertEqual(row["queue"], expected_queues[row["email_id"]])
                self.assertEqual(row["decision"], "NO_REPLY" if row["email_id"] == "vendor" else "ESCALATE")
                self.assertIsNone(row["draft"])
                self.assertIs(row["automation_candidate"], False)
        self.assertEqual(rows[0]["queue"], "product_safety")
        by_id = {row["email_id"]: row for row in rows}
        for identifier in ("current", "shock-hindi", "injury"):
            self.assertEqual(by_id[identifier]["reference_state"], "present_unverified")
            self.assertEqual(by_id[identifier]["priority"], "critical")
        self.assertEqual(by_id["cancel"]["evidence"][0]["value"], "SR-12345")
        self.assertEqual(by_id["cancel"]["priority"], "urgent")
        self.assertEqual(by_id["invoice"]["priority"], "low")


if __name__ == "__main__":
    unittest.main()
