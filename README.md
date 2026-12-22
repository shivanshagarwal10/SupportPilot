# SupportPilot

SupportPilot turns a support inbox export into a local review queue with a routing decision for every message and draft clarifications when appropriate.

Kelvin Home Appliances wants its three-person team to spend less time on repetitive inbox work. The sample can support routing and case preparation. A reference alone cannot verify a customer or confirm a current appointment, so customer-specific replies stay with staff.

## Run locally

Run from the repository root. The project was tested with Python 3.9.6 and uses the standard library. Setup requires a Python 3 interpreter and a copy of the repository.

```sh
python3 -m src.main
```

The command reads [client-inbox.json](client-inbox.json), writes [outputs/processed_inbox.json](outputs/processed_inbox.json), and prints the summary. To choose different paths, use `--input PATH` and `--output PATH`. The run replaces the output file atomically. Keep any approved edits outside the generated file.

```sh
python3 -m unittest discover -s tests -v
```

## What the queue shows

| Decision | Rows | Staff action |
|---|---:|---|
| `ESCALATE` | 13 | Review in the indicated team queue. Examples include dispatch, privacy, product safety, refunds, and complaints. |
| `NEEDS_INFORMATION` | 10 | Verify context in the live service system or review a clarification draft. |
| `NO_REPLY` | 1 | The sample sales solicitation stays visible outside the support reply queue. |

The sample run produced 24 unique rows from 24 emails, two clarification drafts, and zero sends. Both safety tests passed. The [evaluation](docs/evaluation.md) describes the 24-row source-based review and the [manual reference checklist](docs/reference.md) records the expectations written before the first run.

- `m11` leads the queue because it reports a burning smell. The repeated same-day dispatch contacts follow at urgent priority. The supplier invoice is low priority.
- `m01` is an urgent dispatch case. Staff can see the claimed ticket reference and the 07:00 status, date, and slot, marked unverified. The export supplies no current ETA.
- `m14` gives an incomplete reference and a booking weekday. `m21` asks for a visit date using a reference absent from the export. Both get simple clarification drafts. `m12` stays in routine service review because the customer only adds that they need to take leave from work.
- `m08` goes to privacy review. The original identity number stays in the source inbox, and there is no suggested reply.

## Review the queue

After generating the queue, open the terminal reviewer console.

```sh
python3 -m src.review
```

Use `queue` to list all messages by priority, or `queue dispatch` to filter by team. Open `m01` to see the original email, exact reference, staff-only snapshot, and reason for escalation. Use `open m14` to see a draft, then `approve m14` to edit or keep it and record your reason. Use `reject m14` to discard the suggestion or `escalate m11` to record a staff handoff. `history m14` shows prior actions, and `quit` closes the console.

The console checks that the generated queue matches the selected inbox and export. It keeps an append-only history for that snapshot in `.supportpilot/reviews.sqlite3` by default. Use `--log PATH` for a separate review session. Approval records the final text locally and the original queue remains available for comparison. Keep real inboxes, queue exports, and review logs in staff-only storage. The default log directory is excluded from Git. The published sample data is invented.

The [rollout and cost estimate](docs/rollout.md) covers reviewer time at 1,800 emails per week, controlled access, retries, and the criteria for expanding beyond a staff-reviewed pilot.

Download the [63-second MP4](https://raw.githubusercontent.com/shivanshagarwal10/SupportPilot/main/docs/demo.mp4) or open the [animated GIF directly](https://raw.githubusercontent.com/shivanshagarwal10/SupportPilot/main/docs/demo.gif). Both replay the same terminal session and show the sample run, an edited approval, a safety escalation, saved review history, and both safety tests.

## How it works

The input bundles an `inbox` array and `open_tickets_export.tickets`. Each inbox row has an `id`, `received` timestamp, `subject`, and `body`. Fixed rules prioritize known safety signals. A sales no-reply recommendation requires an explicit offer and leaves messages with product or problem cues for staff. A clarification draft requires a simple status question. Common sign-offs, a booking weekday, or a short note about taking leave from work can accompany it. Other service wording goes to urgent staff review even when the ticket uniquely matches. For a unique exact ticket reference, a separate `staff_ticket` object shows only status, visit date, and slot with the export time and an unverified label. Customer drafts never interpolate ticket fields.

[`src/rules.py`](src/rules.py) holds the routing phrases and text checks in plain Python. It removes recognized context at the edges of a status request, then checks the remaining question. Extra text still takes the message out of the draft path. [`src/main.py`](src/main.py) reads the inbox and generates the queue, and [`src/review.py`](src/review.py) displays it and records decisions. The regexes are limited to recognizing and validating ticket references.

Rows include a priority, decision, evidence, optional draft, and an `automation_candidate` flag that is always false. The queue is ordered critical, urgent, normal, then low, with original `source_row` order kept within each tier. Evidence cites the original subject or body. `prior_same_reference` lists earlier messages with the same complete reference. Reviewers should verify ownership and thread history before grouping messages or sharing details from the snapshot.

An invalid message still gets a review row. Missing or duplicate IDs get an `@row-N` identifier based on their source position, prefixed with additional `@` characters if it would collide with an original ID. Invalid JSON, missing top-level arrays, or invalid ticket identifiers stop the run with a nonzero exit and leave any existing output intact.

This is an offline, rule-based prototype. It uses no model, network service, or credentials. It has no email-sending, ticket-update, or payment integration. Rules were tailored to this sample and can miss unfamiliar phrasing, mixed requests, and languages. Staff should still read every email. The export is a static view, and there are no verified sender, ownership, or thread fields.

## How I worked

I first opened the sample at 15:23 IST and made the initial public commit at 15:56 IST. That is about 33 minutes of elapsed time including pauses. I did not track active time across the later revisions. I used Codex to inspect the inbox, implement the queue, and test it against a reference checklist and synthetic cases. Review exposed mixed requests that could get a draft or be mistaken for a sales pitch, so I tightened those paths. I stopped at an offline queue with staff review and an unverified ticket snapshot.

**Next improvement** — Ask the support team to label a fresh batch, including urgent reports with unfamiliar wording and messages covering more than one issue. Use it to check missed escalations and measure sorting and lookup time before expanding the pilot.
