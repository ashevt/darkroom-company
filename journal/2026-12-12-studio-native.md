# Studio budgets, scoped Codex access and first previews

We considered an API gateway to enforce a fixed ceiling on each task. The owner chose Paperclip's native company budget with a reservation for each run. It keeps model execution and accounting in one place. A reservation estimates demand against the budget. A task can span several runs. Subscription quota can decrease while billed spend remains zero. See [the contract](../docs/contract/workspace.md).

The migration retains the four Paperclip identities and managed assignments. The CLI runs in a serialized project checkout with the workspace filesystem scope, restricted network destinations and no Git remote or deploy keys. A dispatch test checks that the earlier worker refuses these native runs. Lab keeps its separate environment.

The API connection was marked connected. The real provider request failed because the organization’s Monthly API Credits benefit excludes Codex API use. The owner selected a separate ChatGPT sign-in for Studio. During testing, the managed skills and login file existed on the server but their symlink targets were missing inside Bubblewrap. The resulting request lacked authentication and Paperclip required a new login. We backported upstream mount ordering and selected-skill mounts. The remaining local adjustment exposes only the selected grant's temporary login file read-only. A synthetic host check read the two intended fixtures, could not write either, and could not see a neighboring file or another workspace. Keep this check when upgrading the pinned distribution.

On a separate empty Vercel project, Vercel promoted the first staging upload. Sending a harmless 404 page first kept product bytes off the production URL. We checked a 404 at the root, a 200 at the preview, a byte match and three mobile widths. A retry reused the preview. This exercises the trusted deployment client. A sandbox with no deployment credentials cannot publish arbitrary changes on its own.

## What the live check caught

The selected ChatGPT account rejected the previous PM model. Its catalog and a real run supported GPT-6.2 Astra. Studio uses that model for PM and GPT-6.2 Sol for the other roles, all at medium reasoning. Lab keeps its prior model settings. We disabled the trial API connection. No billing benefit was cancelled.

A model answer can still mask a failed task. The host's temporary directory did not exist in the workspace. The proxy settings arrived too late for Codex's shell environment filter. The agents also tried to call Paperclip through the private external login URL. The installed profile uses the private sandbox tmpfs, passes through Paperclip's own local proxy and uses the internal API while preserving the public browser login URL.

The PM read an exact CSV row and Git revision. Developer calculated the total from the checkout. Both closed their own tasks. A matching historical preview served the same three files byte for byte and both downloads passed isolated Chromium checks. A newer staging URL contained a different revision. Check artifacts against the intended revision before sharing any link.

Designer proposed clearer labels. The native review stage reassigned the task, cancelling the outgoing run. Paperclip skipped the first Reviewer wake with `execution_reconciliation_required` while releasing the execution lease. After cleanup the operator requested one native wake. Reviewer independently approved the proposal and the issue reached done. This proves a real assisted handoff. Fully unattended review remains open. A cancelled run can also lack a complete token receipt, so sums from recorded usage are lower bounds.

The subscription route showed a Paperclip reservation and zero billed cents. No custom provider gateway, budget hook or replacement review scheduler was installed. Two local MCP startup warnings appeared during the trial. Only the authenticated task API and assigned skills were exercised successfully.
