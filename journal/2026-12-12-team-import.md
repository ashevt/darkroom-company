# A portable team and a readable decision

December 12, 2026 · [DR-7.5 and DR-7.6](../docs/contract/growth.md) · [Examples](../specs/growth.feature)

## Which parts should travel?

Creating a company from the switcher starts Paperclip's regular setup. It did not load our team. We chose the native import screen so the owner sees the destination, contents, adapters and collision policy before creating anything. Darkroom names the product and the original sandbox organization. The sandbox kept its existing issue prefix. Studio is still separate.

The first import produced the right names with the Process adapter. Adding a Codex type fixed the preview. A clean installation then exposed another difference. The UI showed Codex, while the stored adapter could be Paperclip Runner. The v1.2 extension selects the direct Codex adapter explicitly and limits concurrent runs. Workspaces, connections and spending authority remain local.

We tested the ZIP on an isolated instance of Paperclip 2026.1207.0 and repeated import through the CLI with a disposable board credential. Four agents were paused. PM had three reports. The UI import assigned the three packaged skills and required approval for hires. No runs started. We did not grant a production repository or subscription.

## Two different layout problems

On an unmodified board a long name extended past the panel edge. The note field touched the action buttons. We kept the [native components](https://github.com/paperclipai/paperclip/blob/89c6e38ad182962d6deb99f58580b822131316f2/ui/src/components/coordinator/CoordinatorReviewPanel.tsx) and scoped the CSS to board approvals and their review panel. The [browser test](../tests/company_smoke.py) uses a real pending hire at 320, 390, 820, 1024, 1200 and 1440 CSS pixels. It checks the saved approval state after opening the panel. The host adds the stylesheet at the proxy. Recheck these selectors on upgrades.

## What the live team still needed

In a separate Studio rehearsal PM split the check of two downloads into independent worktrees. A missing browser and inaccessible Git metadata stalled one branch. The operator verified the revision and used Chromium on separate local copies from three worktrees. Both links saved the correct bytes in all three. The native reviewer checked filenames, hashes and content independently, identified the operator evidence and approved the revision. PM then completed the parent.

This run demonstrated recovery with operator help. It does not demonstrate an autonomous browser check inside Studio. Keep that distinction in the acceptance report. A useful improvement proposal would test browser and revision access before the first design handoff.
