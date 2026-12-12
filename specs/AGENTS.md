# Specification guide

| Question | Feature |
| --- | --- |
| Accounts, membership and isolation | [Access](access.feature) |
| Resource preparation, demo identity and production grants | [Workspace](workspace.feature) |
| Founder intent, scope, examples and change control | [Discovery](discovery.feature) |
| Manual execution, reviews, Decisions and product acceptance | [Delivery](delivery.feature) |
| Costs, retries, recovery and evidence | [Operations](operations.feature) |
| File-based memory, retrieval and transfer | [Knowledge](knowledge.feature) |
| Native supervision, worktrees, improvement and HR | [Organization](organization.feature) |
| Departments and role creation | [Growth](growth.feature) |
| A founder uses the whole factory | [Pilot acceptance](pilot.feature) |

Give each independently meaningful outcome a fresh fixture. Use Given for reachable state, one When for the business action, and Then for an observable HTTP, UI or domain effect. Assert relevant fields and forbidden side effects. Allow unrelated events unless the promise covers the whole journal. Use `@covers_DR-X.Y` tags with the primary clause first. An outline produces a case per example row. Use the project's public entry point when binding steps to the application.

## Check the design locally

From the repository root, use Python 3.11+, Git and Node.js in your environment. The browser examples use system Chromium or the Chromium version installed by Playwright.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m playwright install chromium
.venv/bin/python specs/check.py
.venv/bin/python specs/check.py --coverage
.venv/bin/python specs/acceptance.py --strict --details
```

The checker validates the inventory and clause tags. The [behavior runner](acceptance.py) executes each fully bound English case and reports the remaining step gaps. Use the [binding guide](steps/AGENTS.md) when implementing an example. The [acceptance report](../planning/acceptance.md) records which scenarios use deterministic provider responses and which need live or human evidence. The [Git exercise](../examples/meeting_revision.md) separately demonstrates a historical citation.

Native project grant and wake-policy checks run in [native.feature](native.feature). The [integration evidence](../journal/2026-12-11-paperclip-evidence.md) records the separate real-server verification.
