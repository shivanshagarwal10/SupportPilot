# Pilot and cost at 1,800 emails a week

## Workload and cost

At 1,800 emails a week, the team sees an average of about 360 emails per five-day workday. Measure hourly peaks and the mix of requests during the pilot before setting queue capacity or a response target. The 24-email exercise cannot estimate those figures reliably.

| Average review time assumption | Total review time at 1,800 emails | Illustrative weekly labor at ₹600/hour |
|---|---:|---:|
| 1 minute per email | 30 hours | ₹18,000 |
| 2 minutes per email | 60 hours | ₹36,000 |

The time and hourly rate are scenario inputs. Use the team's measured time and loaded rate to replace them. The calculation covers review labor, including checks conducted within the assumed per-message time. Longer investigations, integration, hosting, and monitoring need separate estimates. The current rules run offline and incur ₹0 in paid model calls. Record the existing median handling time before comparing net savings.

## Rollout

1. **Start with draft review.** Have one reviewer on duty own the queue and route privacy, product safety, and refund items to their existing teams. Have staff label a fresh batch that includes urgent cases, unfamiliar wording, and mixed requests. Compare queue age, time per message, major draft revisions, and missed escalations with the team's existing process.
2. **Connect inbox and service systems.** Persist the provider's immutable message ID once per inbox and make processing idempotent across duplicate notifications and retries. Check authenticated customer ownership and fetch only current, approved fields for service lookups. Keep message bodies and review records access-controlled with a retention policy.
3. **Make failures visible.** Retry transient failures with capped backoff. Send exhausted retries and policy gaps to a staffed review queue. Monitor backlog age, retry rates, and decisions by team. Store reviewer overrides and the source state used for each draft.
4. **Expand one clearly defined case at a time.** Pause expansion for any missed urgent case or wrong-customer disclosure in the pilot and investigate the cause. One candidate for later automation is an ownership-verified service status with a current record and no safety, financial, or escalation flags. Require an audit trail, delivery deduplication, and a switch that sends every case back to manual review before enabling any sending.
