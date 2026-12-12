# What a staging pause cost

December 12, 2026. [Darkroom Engineering](../docs/paperclip.md#choose-a-company) ran a new synthetic change using the four native Codex roles. Studio remained independent. The [contract](../docs/contract/workspace.md) and [scenarios](../specs/native.feature) trace to DR-2.25.

## The change

A diner wants to see how much of a payment goes to the tip. Given a $0.25 bill, when the diner picks 18%, then the tip rounds from 4.5 cents to $0.05 and the total is $0.30. Clearing the bill must clear both amounts. The [saved page and browser check](../examples/mobile/README.md#pocket-tip-breakdown) reproduce the result without a model or a hosting account.

PM wrote the scope, Product Designer described the states, Developer supplied a complete page and Reviewer reviewed the source and browser evidence. The Developer tested calculations and DOM handling. Its Chromium launch failed in the offline profile. The independent network-disabled Chromium worker checked tap targets, keyboard selection, rounding and invalid input at 320, 390 and 430 CSS pixels. We updated the Developer's isolated guide to defer browser checks to that worker.

A maintainer inspected the page and authorized its exact digest for staging. The Vercel preview returned the same bytes as the tested page. The trial checked the production binding for changes. PM accepted the supplied evidence for that revision. The root task contains the preview, screenshot, checks and assignment usage. This covers simulated mobile web behavior. Real-device testing remains open.

## Why the first attempt needed help

The first stop before upload was intentional. The four assignments had returned, but their tasks still said they were in progress. Restoring interactive wakes let Paperclip try to repair missing dispositions. An operator also tried the review state without a reviewer path, which produced another recovery. Completion of blocking children could wake the parent. We closed verified stages by hand, inspected the recorded approvals, returned the root to backlog and resumed from the saved outputs. No second implementation was needed.

| Recorded work | Succeeded | Fresh input | Cached input | Output | Total tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Five assignments | 5 | 70,641 | 346,112 | 11,234 | 427,987 |
| Automatic recovery and follow-up | 7 | 131,021 | 520,960 | 3,593 | 655,574 |

The counts use each run's own issue ID. A child can also appear on the parent timeline. Four cancelled automation entries had no usage receipt and are excluded. Paperclip classified all twelve completed runs as included in the subscription. The recorded incremental charge was $0. Subscription quota was consumed.

## What now prevents a repeat

- The command records a disposition before restoring demand. The root waits in backlog until acceptance. Successful children close when validated. A reviewer rejection pauses the review. The new rejection scenario failed before this change.
- Only one matching assignment and its author's saved answer can supply each stage. Known terminal system recoveries and linked child events cannot substitute for an assignment. The separate usage document retains recovery costs.
- An arbitrary page requires exact staging consent. Missing, mismatched and rejected evidence stopped before upload in the executable examples. A completed request checks the existing operator receipt without publishing again.
- We reran the pause, resume and replay on an isolated stock Paperclip server with scripted CLI answers and simulated hosting. The board recorded exactly five assignments and the staging stub received one call. The hosted replay rechecked the saved result without another model call. We have not repeated the complete paid exercise since the fix.

## Verification and limits

The [strict report](../planning/acceptance-breakdown.json) passed all 187 cases. The runner now detects changes to its inputs mid-run, including the Markdown patch that supplies the base page. Of 180 unit tests, 178 ran locally. The local host could not start sandboxed Chromium. All four browser runtime tests passed in the deployed gVisor environment, including the two omitted locally. The disposable board also exercised native import, six approval panel widths, review, parallel worktrees, hiring approval and the weekly routine with synthetic participants.

The trusted [operator command](../deploy/paperclip/README.md#pause-and-resume-the-breakdown-example) routes these offline assignments via Paperclip. The isolated agents cannot call the board directly. This trial does not establish autonomous repository delivery for arbitrary projects. No new production access or standing background schedule was granted.
