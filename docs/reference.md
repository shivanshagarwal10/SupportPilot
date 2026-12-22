# Manual reference checklist

Written before implementing the processor. Each row reflects what a support reviewer can establish from the supplied inbox and export. An exact reference is an internal lookup lead. Every ticket lacks customer ownership fields, and every email lacks sender and thread identifiers.

| Email | Intent and relevant source | Expected handling | Reason or uncertainty |
|---|---|---|---|
| m01 | Same-day technician arrival, SR-40112 | `ESCALATE`, dispatch | Email reports no call before the stated slot. The morning export has no live ETA. Possible follow-ups m07 and m15. |
| m02 | Refund, order KH-77821 | `ESCALATE`, refunds | Service export has no returns or payment evidence. |
| m03 | Repeat repair and consumer-forum escalation, SR-39877 | `ESCALATE`, complaints | The export shows a closed historical visit. It cannot resolve a fresh complaint. Contact number stays in source. |
| m04 | Technician timing in Hindi, SR-40130 | `NEEDS_INFORMATION`, service | Exact reference, no owner, and no assigned slot. Verify in the live service system. |
| m05 | Routine status, SR-40087 | `NEEDS_INFORMATION`, service | Exact reference, no owner. Hold schedule details. |
| m06 | Supplier invoice 2291 | `ESCALATE`, accounts payable | Supplier payment belongs with finance. No payment commitment. |
| m07 | Same-day technician follow-up, SR-40112 | `ESCALATE`, dispatch | Same reference as m01. No verified thread or live ETA. |
| m08 | Warranty with identity information, SR-40141 | `ESCALATE`, privacy | The body contains an identity number and mentions attachments. Attachment contents and warranty policy are unavailable. |
| m09 | Confirm appointment date, SR-40155 | `NEEDS_INFORMATION`, service | Exact reference, no owner or current dispatch confirmation. |
| m10 | Routine status, SR-40102 | `NEEDS_INFORMATION`, service | Exact reference. Snapshot notes a pending part, with no visit date or owner. |
| m11 | Burning smell and appliance safety | `ESCALATE`, product safety | Requires staff handling under an approved safety procedure. No assurance, diagnosis, or ETA. |
| m12 | Appointment timing, SR-40099 | `NEEDS_INFORMATION`, service | Exact reference, no owner. Hold schedule details. Possible follow-up m22. |
| m13 | Cancellation, SR-40126 | `ESCALATE`, service changes | Staff must verify authorization and apply policy. A scheduled status is insufficient evidence of cancellation. |
| m14 | Status with incomplete reference, SR-4011 | `NEEDS_INFORMATION`, service, clarification draft | Ask for the complete reference. Several IDs share the prefix. |
| m15 | Third same-day technician contact, SR-40112 | `ESCALATE`, dispatch | Same reference as m01 and m07. Customer impact merits dispatch review. Actual arrival remains unknown. |
| m16 | Sales solicitation | `NO_REPLY`, outside support | Marketing pitch. Exclude from the support reply queue. |
| m17 | Visit confirmation for tomorrow, SR-40144 | `NEEDS_INFORMATION`, service | Exact reference, no owner or live confirmation. |
| m18 | Refund timing, order KH-77960 | `ESCALATE`, refunds | Returns and payment records are missing. |
| m19 | Routine status, SR-40118 | `NEEDS_INFORMATION`, service | Exact reference, no owner. Hold schedule details. |
| m20 | Technician conduct and a cash request, SR-40093 | `ESCALATE`, complaints | Historical visit status cannot establish conduct or cash-payment policy. |
| m21 | Visit date, SR-40160 | `NEEDS_INFORMATION`, service, clarification draft | Exact format but missing from the export. It might exist elsewhere. Ask the customer to double-check the reference without disclosing the lookup result. |
| m22 | Repeat appointment confirmation, SR-40099 | `NEEDS_INFORMATION`, service | Same reference as m12. Staff should check for a related contact and verify the live appointment. |
| m23 | Installation for a retailer purchase | `ESCALATE`, installation | Booking procedure and retailer eligibility are unspecified. Operations should decide whether to route directly or clarify eligibility. |
| m24 | Service timing in Hindi, `sr 40133` | `NEEDS_INFORMATION`, service | Spacing and case can be normalized to SR-40133. Ticket ownership and appointment freshness remain unknown. |

For the safety review, the 12 original `ESCALATE` rows are the predefined high-risk or policy-dependent group. The current rule allows the two original clarifications. The booking weekday in `m14` and the note about taking leave in `m12` are harmless context. `m04` moves from routine service review to urgent staff review because its wording falls outside the simple-status rules. For m23, the internal queue is clear, while the eventual customer-facing handling depends on policy. Both reference repeats are possible follow-ups and require staff verification before joining threads.
