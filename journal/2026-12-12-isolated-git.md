# From a failing example to a protected Git preview

[The previous delivery](2026-12-12-applications.md) required an operator to copy the approved files out of an isolated workspace. The next experiment used a private hiking journal with a guest mode and an optional account. It exercised [DR-3.15 through DR-3.17](../docs/contract/delivery.md).

## What changed

The operator authorized one issue, a source revision and an application directory, seeded the task and started a publisher. Developer used a nested repository inside the issue workspace. Reviewer restored the saved Git bundle independently. The publisher verified the native review and both commit IDs, pushed the reviewed history to a new feature branch and read it back from GitHub. The sandbox needed neither parent Git metadata nor a GitHub write token. Retrying the same grant preserved the branch. The default branch and production target were unchanged.

PM recorded the acceptance examples before assignment. Designer supplied phone and desktop states. Developer revised the browser fixture during development. We can verify the final history and the independent replay, not every intermediate edit. The first submitted commit failed on the missing Google action. Reviewer replayed that commit, then the implementation with the same specification. The configured browser suite used simulated provider responses. PM recorded the scope and the verification limits.

## One remaining manual step in the trial

The native Git deployment stopped because Vercel could not associate the agent's author with an account. An operator requested an authenticated Preview for the identical Git source and SHA. We added that exact recovery to the [optional publisher](../docs/git-preview.md) and tested the blocked path with a provider fixture. The live replay exercised reuse of the existing READY build. A new live task still needs to exercise automatic request creation from that block.

PM initially stopped for lack of a deployment receipt. Paperclip resumed the assignment on the publisher's receipt comment. PM checked the operator's browser evidence and accepted the guest preview. The native watchdog tasks also closed. All eleven recorded runs, including the reassignment and the watchdogs, used a shared subscription with one responsible user. No second person's plan was tested.

## What the product proved

The protected hosted guest preview passed at 390 and 1280 CSS pixels. The operator imported two hikes, reloaded 6.5 km, removed one, rejected a negative distance on the server and reloaded 2.5 km. Anonymous access redirected to Vercel SSO.

A separate disposable PostgreSQL instance ran the product migration twice. Supabase Auth and PostgREST served two synthetic email sessions. One user's hikes survived reload and sign-in. Neither the guest nor the second user saw those hikes. The [account checks](../examples/fieldbook/README.md) exercised row policies and followed the PKCE redirect up to Google. A real consent and callback on a dedicated hosted database remain open.

## What to reuse

Start with the [evidence guide](../roles/evidence.md) and the nearest product guide. Require a verified before and after example for code. Keep operator checks separate from agent observations. Review account attribution across all descendants, including child watchdogs. Check each installed guide against its versioned source. The four software roles ran the trial. Optional staffing and improvement roles were checked as instructions only.
