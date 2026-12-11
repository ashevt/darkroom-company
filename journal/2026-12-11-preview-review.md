# When a passing receipt example hid a constant

Two live owner-created Paperclip tasks exercised a synthetic receipt on December 11, 2026. The operator approved the proposed scope revision once per task through the Board API. Paperclip assigned work, and the process adapter orchestrated model calls and recorded the outcome. No operator transferred work between roles or supplied the product patch.

## The first result

The first branch contained a clause and example before any product edits. The baseline lacked the control. A click on the candidate produced the expected share of a two-item receipt. Reviewer and PM accepted it. Three things were wrong.

- The handler returned 625 cents regardless of the displayed total. A second click after changing the displayed amount in an isolated browser proved this. The developer also omitted instructions.
- The PM wake that resolved approval ran the first development step. Although the model used Developer context, Paperclip attributed the spend to PM.
- Accepting a preview advanced the default branch. The repository recorded a merge. The Vercel project had no automatic Git deployment and the production deployment stayed unchanged.

## Correcting the process

The three new [executable cases](../specs/native.feature) failed against the earlier implementation before the [worker change](https://github.com/ashevt/darkroom-company/commit/6d1e6c5). They cover role ownership after a decision, guide coverage for a new clickable path and the branch boundary. The worker now rechecks the assignee, verifies that a newly passing click is documented and leaves native preview integration to the owner. Standalone acceptance retains its existing behavior. Developer and Reviewer instructions explicitly require tracing calculations to their inputs. That instruction still needs a distinguishing example.

## Repeat run

The correction used a separate issue referencing the original. The PM included the counterexample in its requirements. The new clause and executable example preceded the implementation and guide. Git showed two commits ahead of the unchanged base. Reviewer exercised the candidate in isolated Chromium. PM exercised the same revision through the pinned preview. The Board showed the delivery report, costs, PR and preview. Clicking the approval receipt and following the report's requirements link both opened the approved revision. The knowledge index was proposed separately and still required integration.

The four settled model calls belonged to PM, Developer, Reviewer and PM in that order. Two extra Paperclip wakes were cancelled during a temporary unpriced-usage pause. Receipts reconciled and work resumed without an operator retry. No additional model call was recorded for those cancellations.

## What the example proved

The corrected task's original amount already passed on the baseline. Its structured browser recipe alone could not detect a constant. The product's Gherkin scenario compiled and matched the three steps in the JSON recipe. The worker executes the structured recipe. The alternate amount appeared in the clause and was exercised separately by the operator.

For a repeat check, open a fresh preview at both 390 and 1280 pixels. Verify the result is hidden. Click **Split equally** twice and check for one visible **USD 6.25 each** from the independent item prices of 400 and 850 cents. Check both download names and bytes. Change the displayed total in that browser tab only to **USD 14.00**, then click again. The original revision still returned **USD 6.25 each**. The corrected preview returned **USD 7.00 each** at both widths. This checks use of the displayed total without introducing a price editor.

The open engineering question is how to make multiple independent fixtures part of the ordinary product runner, including a useful red baseline for a correction whose primary example already passes.
