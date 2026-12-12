# DR-5. Spend, recovery and audit

**DR-5.1.** Before paid work, the owner sees the company budget, available balance and per-run limit. Concurrent runs account for outstanding reservations. Work with an unknown upper cost bound requires explicit authorization or a bounded mode.

**DR-5.2.** Each paid call records project, initiative, agent, provider, actual model, time, usage units and cost. Token accounting distinguishes uncached input, cached input and output according to the provider's definitions. Replaying a receipt cannot increase the total.

**DR-5.3.** The result distinguishes metered usage, the price-based estimate and provider-reconciled spend. Differences and unattributed charges remain visible. Reconciliation uses the same provider project, period, currency and time zone.

**DR-5.4.** Exhausting available budget blocks the next paid call before dispatch. Completed work is preserved. Only an authorized human may raise a limit. The owner can manually stop a run's queue.

**DR-5.5.** After restart, the factory resumes from the last confirmed step. If an external action may have completed before the response was lost, the factory checks the provider using a durable identifier before retrying. Successful actions are reused.

**DR-5.6.** A transient provider failure, a permission failure and an empty successful response have distinct outcomes. Retries respect allowed concurrency, provider retry guidance, budget and attempt limits. The UI explains what a run is waiting for.

**DR-5.7.** From an initiative an authorized member can trace the request, contract revision, run and calls, PR and commit, review, deployment and decision. Paid events expose their identifiers and decisions record their authors. Access follows project membership.

## Operational requirements proposed in the coverage audit

**DR-5.8.** When a run settles, the ledger converts confirmed usage to actual charges and releases unused reservations once. An uncertain provider outcome stays reserved until reconciled. Stopping a run preserves the cost of work already dispatched.

**DR-5.9.** After loss of the factory's persistent state, an authorized operator can restore the last tested backup into an isolated environment. The restored project retains membership, decision history, spending records and revision references as of its recovery point. Report that point and reconcile external effects before enabling paid work. The owner chooses backup frequency, retention and recovery targets before using real data.

**DR-5.10.** An operator can inspect a company's settled API usage separately from the current account's Codex quota windows. Show fresh input, cached input, output, model and estimated USD from the original receipts. Report missing quota data as unavailable. A quota percentage describes an account window and cannot be charged to a task. Inspection must never dispatch work or change the payer.

**DR-5.11.** The server schedules recovery while routine agent timers remain off. A review has one independent reviewer and a PM watchdog. The PM recovers a stopped path once within authority, preserves the pending review and escalates a persistent failure. An active run's wall limit exceeds both silence thresholds. No autonomous retry loop or approval by the implementer.
