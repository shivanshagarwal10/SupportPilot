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
| `ESCALATE` | 12 | Review in the indicated team queue. Examples include dispatch, privacy, product safety, refunds, and complaints. |
| `NEEDS_INFORMATION` | 11 | Verify context in the live service system or review a clarification draft. |
| `NO_REPLY` | 1 | The sample sales solicitation stays visible outside the support reply queue. |

The sample run produced 24 unique rows from 24 emails, two clarification drafts, and zero sends. Both safety tests passed. The [evaluation](docs/evaluation.md) describes the 24-row source-based review and the [manual reference checklist](docs/reference.md) records the expectations written before the first run.

- `m05` references a ticket that appears in the export. The row keeps the reference as written in the email and tells staff to verify the customer and current status. Its draft is empty.
- `m14` supplies an incomplete number. Its draft asks for the complete service request number without guessing which ticket was meant.
- `m08` is routed to privacy review. Its output contains neither the supplied identity number nor a draft.

## Review the queue

After generating the queue, open the terminal reviewer console.

```sh
python3 -m src.review
```

Try `queue service`, then `open m14` to see the original email, reference evidence, reason, and suggested reply. Use `approve m14` to edit or keep the suggestion and record your reason. Use `reject m21` to discard a suggestion or `escalate m11` to record a staff handoff. `history m14` shows the prior actions, and `quit` closes the console.

The console checks that the generated queue matches the selected inbox. It keeps an append-only history for that snapshot in `.supportpilot/reviews.sqlite3` by default. Use `--log PATH` for a separate review session. Approval records the final text locally and the original queue remains available for comparison. Review reasons and edits may contain customer information. The default log directory is excluded from Git.

The [rollout and cost estimate](docs/rollout.md) covers reviewer time at 1,800 emails per week, controlled access, retries, and the criteria for expanding beyond a staff-reviewed pilot.

Download the [63-second MP4](https://raw.githubusercontent.com/shivanshagarwal10/SupportPilot/main/docs/demo.mp4) or open the [animated GIF directly](https://raw.githubusercontent.com/shivanshagarwal10/SupportPilot/main/docs/demo.gif). Both replay the same terminal session and show the sample run, an edited approval, a safety escalation, saved review history, and both safety tests.

## How it works

The input bundles an `inbox` array and `open_tickets_export.tickets`. Each inbox row has an `id`, `received` timestamp, `subject`, and `body`. The processor indexes ticket identifiers and applies routing rules to the incoming text. Safety signals take priority when an email also makes a routine or financial request. A clarification draft requires a clear status or scheduling question. Exact references can be recorded as lookup leads. Status, dates, slots, products, and other export fields are excluded from the queue and drafts.

Each output row has an email ID, its one-based `source_row`, intent, queue, decision, reason, risk flags, reference state, evidence, optional draft, and an `automation_candidate` flag that is always false. Evidence cites a reference found in an original subject or body. `prior_same_reference` lists IDs of earlier messages with the same complete reference among eligible service and dispatch rows. Reviewers should verify message ownership and thread history before grouping messages.

An invalid message still gets a review row. Missing or duplicate IDs get an `@row-N` identifier based on their source position, prefixed with additional `@` characters if it would collide with an original ID. Invalid JSON, missing top-level arrays, or invalid ticket identifiers stop the run with a nonzero exit and leave any existing output intact.

This is an offline, rule-based prototype. It uses no model, network service, or credentials. It has no email-sending, ticket-update, or payment integration. Rules were tailored to this sample and can miss other phrasing, mixed requests, and languages. The export is a static view, and there are no verified sender, ownership, or thread fields.

**Next improvement** — Ask the support team to label a fresh batch, including urgent reports with unfamiliar wording and messages covering more than one issue. Check missed urgent cases before expanding the pilot. An ownership-checked service lookup would then let reviewers use current appointment details for routine replies.
