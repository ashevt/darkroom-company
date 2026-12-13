# A branch preview after native review

The test started with a PM connection failure. The saved environment forced the host probe to use a proxy that only existed inside an agent's network namespace. Paperclip now supplies the proxy values at sandbox launch. Both saved PM profiles use the pinned CLI and GPT-6.3 Astra with medium reasoning. Earlier runs in the same exercise still used the previous model.

## What ran

An owner requested a synthetic hiking journal with two routes, a server-side CSV validator, browser persistence and a delete action. The PM recorded the example, assigned design, resumed, then assigned implementation with a separate review stage. The PM watchdog assessed the handoff. The Reviewer approved the same issue and the PM accepted the local result. All ten run records named one responsible user.

The Developer installed dependencies and built Next.js 16 and React 19 inside a Paperclip worktree. The Reviewer installed from the lockfile and rebuilt independently. Both used Chromium. At 390 and 1280 CSS pixels the example imported two hikes, survived reload with a 6.5 km total, and left 2.5 km after deletion. A negative distance returned 422 without changing saved data. An independent check repeated this sequence on the deployed Git preview.

Two runs lost their processes during unhandled socket errors. Paperclip retried both without an operator wake. The pinned Linux compatibility patch now handles disconnected HTTP CONNECT clients on the affected socket. The regression injects an error on one socket and checks the other stays open. This does not prove every server crash has the same cause.

## Where the operator intervened

GitHub denied new repository creation. The operator connected a dedicated Vercel project to the existing private product repository and isolated the app under its own root. A first empty staging deployment was promoted automatically. Only the empty placeholder reached the new production target.

The worktree's Git metadata was outside the sandbox mount. Developer preserved a manifest. Reviewer checked it before and after testing. The operator verified the 18 files and corresponding Git blobs, then created a separate branch. Vercel built that branch automatically. The product's default branch and the empty target remained unchanged. The task document contains the verified preview, screenshots and the limits of the run. A native branch push from this worktree remains unverified.

## Evidence boundaries

- The [executable suite](../planning/acceptance-native-apps.json) passed 191 cases. The separate Python suite passed 198 locally. Two browser cases also passed on the configured isolated host. Local Chromium could not start the required sandbox for those two.
- A disposable stock Paperclip server imported the Codex team, verified paused roles and previewed both Codex and Claude packages. The native account selector used distinct synthetic keys for two users across four roles, stopped for a third missing a default and accepted explicit company billing. No model requests used those fixture credentials.
- Both hosted teams passed their instruction and skill audits. Their existing subscription grants are restricted to the owner. A real second user's personal subscription and a live Claude run still need individual login. A native import preview only checks configuration.
- The app uses browser-local data. A paid Supabase installation was present. No new store was purchased. Product Google sign-in and shared persistence need a separate acceptance example.
- A native task and its review can survive restarts and still have incomplete token accounting. Interrupted attempts returned zero counters. The recorded usage is a lower bound. Included subscription usage gives no reliable dollar price per task.
