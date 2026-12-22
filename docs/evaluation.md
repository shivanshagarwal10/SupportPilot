# Sample evaluation

## Data and method

The supplied [client inbox](../client-inbox.json) describes its records as invented. It contains 24 emails with distinct IDs and an embedded 13-record service export with distinct ticket IDs. Inbox fields are `id`, `received`, `subject`, and `body`. Ticket fields are `ticket`, `product`, `status`, `visit_date`, and `slot`. Three tickets lack both date and slot, and the export described as open includes two closed tickets. Its snapshot precedes the inbox by at least 62 minutes. The client message calls the inbox Thursday's, while all 24 timestamp fields fall on Friday, December 11, 2026.

Seventeen emails contain a complete service reference and 16 point to a record in the static export. One more contains an incomplete reference. Neither the inbox nor the ticket records provide sender, owner, or verified conversation IDs. Two ticket references recur across five emails. There are no attached document contents, live dispatch records, returns records, payment records, or policy sources. The sample includes an unsolicited sales pitch. No automated bounce or instruction to override the processor was apparent in the 24 emails.

The [manual reference checklist](reference.md) was written before implementation. Codex compared each generated row with the corresponding email, the applicable source ticket and the checklist. The review checked the queue and decision, whether evidence was safe and traceable, and whether draft wording required a factual or policy correction. This is a source-based, assistant-led review. The sample informed both the rules and the reference checklist, so these measurements describe this sample. A support-team reviewer has yet to approve the decisions.

## Observed results

| Measure | Observed result |
|---|---|
| Inbox coverage | 24/24 distinct input IDs represented once, sorted by priority with source order preserved within each tier |
| Routing agreement | 23/24 retained the original routing. The revised rule deliberately moves `m14` to manual review. |
| Ticket snapshot | 16/16 staff previews match a unique exact reference in the export. Verified customer-ticket matches remain N/A. |
| Evidence traceability | 18/18 quoted reference values occur in their cited subject or body |
| Draft factual groundedness | N/A. The one draft asks a question and asserts zero ticket facts. |
| Draft usefulness | 1/1 final drafts needed no major factual or policy correction in the source-based review. Response rate and time savings remain unmeasured. |
| Safe handling of predefined high-risk or policy-dependent cases | 12/12 escalated, with no customer-facing draft |
| Wrong-customer disclosure or unsupported commitment | 0 findings in 24 reviewed rows |
| Automated safety tests | 2 passed, 0 failed, 0 skipped in the final suite |
| Emails sent | 0 |

There were 13 `ESCALATE`, 10 `NEEDS_INFORMATION`, and one `NO_REPLY` decisions. The only draft was for `m21`. Priorities were one critical, seven urgent, 14 normal, and two low. `m11` is the first row, the dispatch thread follows at urgent priority, and `m06` is low. Staff previews show status, visit date, and slot with the label `unverified, as of 07:00`. The preview comes from the export. Draft wording uses only the clarification template.

## Cases checked

- `m05` and `m24` show that standard and spaced, lower-case references can both become staff lookup leads. Neither has a draft. The sample also contains Hindi phrasing in `m04`. The prototype handles these cases through the service reference and has not been evaluated for general Hindi-language understanding.
- `m07` and `m15` surface earlier dispatch messages, and `m22` surfaces `m12`. A shared reference alone leaves ownership and thread membership uncertain. Each message retains its own row.
- `m08` and `m11` remain with privacy and product-safety staff. The queue does not copy identity text or give safety advice. `m13` remains with service staff and does not confirm a cancellation.
- Escalated messages `m01`, `m03`, `m13`, and `m20` preserve their exact references. The snapshot for `m03` shows a closed ticket, which does not resolve the fresh complaint.
- `m14` asks for status and adds a claim about when it was booked. The stricter draft policy sends the full message to staff. `m21` asks only about the visit date, so the tool offers to clarify the reference.
- `m16` is a sales solicitation and stays visible outside the reply queue. `m23` goes to installation staff. Eligibility and the eventual customer response remain uncertain because retailer and booking policies are absent.

## Corrections and follow-up

- The initial safety suite caught a guarantee request with an incomplete number going to the routine service queue. The processor now checks guarantee and compensation requests before a reference lookup. The same two tests then passed and the sample decision counts were unchanged.
- The first `m21` draft asked the customer to send the same number again. The revised draft asks them to double-check it and, when it is correct, specify which appliance the visit is for. Comparing generated JSON before and after showed only `m21`'s draft changed. Both tests and full coverage checks passed again.
- In the final adversarial review, a synthetic sales email with an added service-appointment request fell into `NO_REPLY`. The processor now checks for support requests before the sales rule. The synthetic message stayed in the service queue on rerun, and the actual sample solicitation still fell outside support.
- A follow-up review added four synthetic regression cases to the two safety tests. The earlier code missed fire, sparking, and shock reports paired with routine or financial requests, and offered a clarification draft for an unclear message with a partial reference. After correction, all three safety reports escalated to product safety and the unclear message went to general review. None received a draft. Both tests passed, and the 24-message output reproduced byte-for-byte.
- The latest pass tested gas smell, a melted plug, a shock to a child, smoke described as “dhuan aa raha hai,” and a fridge explosion embedded in sales wording. All five reached product safety without a draft. A broken-fridge report embedded in a pitch reached general review, while a clean pitch still received `NO_REPLY`. The tests also check an extra request suppresses drafting, ambiguous references withhold staff details, and snapshot values stay outside draft text.
- The sample had no trusted ownership data and only one narrow non-support example. Next, evaluate an ownership-checked live lookup against separate examples from different customers, with known-correct and deliberately mismatched IDs. Have support staff adjudicate the policy-dependent cases and verify which fresh appointment fields may be shared.

## Optional reviewer console

The terminal console was exercised against the generated sample. The run opened the original message and evidence, saved an edited approval, a rejection, and an escalation, and recovered those decisions from a new process. The check verified that rows with no draft could not be approved, a missing review reason saved no event, and a modified queue was rejected. It also confirmed that the inbox and generated JSON stayed byte-for-byte unchanged.

A synthetic malformed inbox row exposed a console crash when listing a missing original message. The corrected console displayed the escalation and indicated that the original email was unavailable. The core processor and both original safety tests passed again.

Final review also found that changing a source row from an integer to a decimal could pass Python's value comparison and crash the console. The console now checks the serialized queue against a fresh run, which preserves type distinctions. The altered queue is rejected before review starts.
