# Paperclip integration evidence · 11 December 2026

The checks used the published Paperclip server `2026.1207.0`, upstream commit `89c6e38ad182962d6deb99f58580b822131316f2`, on loopback with authenticated private mode and embedded PostgreSQL. The operator session completed first-admin claim, approved a CLI Board challenge and verified the resulting Board identity. The native process had no model-provider credentials. These observations concern this running instance. exe.dev host rollout and public Google sign-in have their own acceptance checks.

| Check | Observed |
| --- | --- |
| Install and replay | One private project, a PM, Developer and Reviewer. All three had low-trust, single-project access. Native heartbeats and assignment wakes were disabled. Rerunning setup, issue creation and comment creation returned the original IDs. |
| Identity A | A fresh project-scoped PM credential read its own identity and assigned issue (HTTP 200). The exact issue URL in synthetic company B returned 404. B's agent key registry returned 403. |
| Identity B | Reversing the two companies gave 200 for B's own issue, 404 for A's issue and 403 for A's key registry. The service issued distinct test keys, revoked them after the check, and verified both no longer authorized the original reads. |
| Human decision and delivery | A synthetic initiative appeared under its own native project. Its scope choice blocked the issue with an unblock owner. Accepting the choice resumed it. A nested task kept its parent and dependency. The relay recorded the independent technical verdict and PM acceptance under its own identity. Native status reached done and replay kept the same issue. |
| Existing pilot | Read back the two actual pilot initiatives from the native project. `DARAA-1` showed cancelled. `DARAA-2` showed done for the accepted initiative ending in `ad51`. Both project IDs matched the registered binding. Synchronization made no model calls. |
| Retirement | Retiring synthetic project A stopped its open initiative and two nested assignments. The supervisor projected all three as cancelled, paused A's three roles and recorded native project retirement. Sibling project B retained three idle roles. A repeat found no pending retirement. No external product resource was deleted. |

The release, delivery and access smoke scripts use the intended authenticated APIs. The separate offline Gherkin cases exercise how the factory handles an additional project grant, a foreign tenant on a role, native wakes enabled, and an open project. Their output is classified as provider-fixture evidence. [Smoke instructions](../deploy/paperclip/README.md) · [Executable contract](../specs/native.feature)

The exe.dev service token could list its assigned VMs. The list was empty, and billing usage returned HTTP 403. The deployment tests checked refusal to operate on an untagged host, receipt matching for a repeat deployment of the same revision, and decryption of synthetic web and worker credentials into separate files. A dedicated host with confirmed subscription capacity remains necessary for the systemd and public-origin checks. [Host deployment](../deploy/host/README.md)


## Recovery from the pilot checkpoint

A PostgreSQL 18 dump captured the native database in one exported read-only snapshot. Restoring it to an independent local instance reproduced all 354 tables and 1,673 rows, including the cancelled first issue and the completed second issue. The comparison used fingerprints of every row, independent of storage order. The original native service remained available throughout the drill. Native signing material and the database checkpoint stay in operator-only storage outside the repository.

## Assignment-driven pilot

The founder expected the native org chart and controls. A separate home page hid them, and the original projection roles could not execute assigned work. We kept upstream Paperclip intact and moved the landing page to its board. The [pilot guide](../docs/paperclip.md) describes the revised trust boundary and remaining Factory responsibilities.

DAR-3 exercised a real owner-created task. The PM proposed the scope and the operator accepted the test interaction via the Board API. The first unpriced process event paused the company. We reconciled that first event through the adjustment API, then automated subsequent corrections and missed assignment wakes. Developer produced a GitHub change and Vercel preview, Reviewer checked it and PM accepted it. The issue reached Done. The downloaded CSV matched the agreed bytes and the original receipt still read USD 12.50. The five successful process runs summed to 0.6234 cents in rate-card estimates with no unpriced events left. This was an assisted pilot, not a clean-room installation test. The proxy test used a one-time owner ticket. The interactive Google account selection remains a separate check.

## Receipt and workspace audit

The founder clicked Approved and saw a flash. The original confirmation linked back to its own interaction. We recovered the DAR-3 scope and review from the saved run and changed future confirmations to reference a versioned issue document. A temporary unassigned issue exercised duplicate submission, approval, reload and reopening the reviewed version. We cancelled and hid the test issue. The checks used an owner ticket through the host proxy without a new paid model run.

Chromium opened 13 native sections and the task form, nine Factory views, 16 dialogs and six knowledge links. Opening a dialog only proves that the control works up to that point. We did not confirm destructive or chargeable actions on the pilot. Two test sessions against disposable storage showed that removing access in one company blocked the next request and preserved the other company's grant. This exercise did not include two live Google logins.

All three Paperclip process hires had empty instruction bundles. The corresponding files in the accepted product commit matched the templates. We installed and read back the managed entries, and added an explicit write and read after hiring when the bundle is empty. Runtime prompts continue to use the product repository.

The host initially advertised static checks only. Running a broken and a working calculator through the worker socket demonstrated a failing observation and a passing one. Only the short-lived broker has Docker access. Chromium runs in a networkless gVisor container with the supplied public snapshot. A browser sandbox does not provide full per-company host isolation.
