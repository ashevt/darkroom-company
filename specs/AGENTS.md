# Specification guide

| Question | Feature |
| --- | --- |
| Accounts, membership and isolation | [Access](access.feature) |
| Resource preparation, demo identity and production grants | [Workspace](workspace.feature) |
| Founder intent, scope, examples and change control | [Discovery](discovery.feature) |
| Manual execution, reviews, Decisions and product acceptance | [Delivery](delivery.feature) |
| Costs, retries, recovery and evidence | [Operations](operations.feature) |
| File-based memory, retrieval and transfer | [Knowledge](knowledge.feature) |
| Proposed next milestone for departments and role creation | [Growth](growth.feature) |
| A founder uses the whole factory | [Pilot acceptance](pilot.feature) |

Give each independently meaningful outcome a fresh fixture. Use Given for reachable state, one When for the business action, and Then for an observable HTTP, UI or domain effect. Assert relevant fields and forbidden side effects. Allow unrelated events unless the promise covers the whole journal. Use `@covers_DR-X.Y` tags with the primary clause first. An outline produces a case per example row. Use the project's public entry point when binding steps to the application.

## Check the design locally

From the repository root, with Python 3.11+ and Git installed, use an isolated Python environment.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install gherkin-official==43.1.0
.venv/bin/python specs/check.py
.venv/bin/python specs/check.py --coverage
```

The checker parses Gherkin, expands examples and verifies the clause-to-case mapping. The [Git exercise](../examples/meeting_revision.md) checks a real local behavior. Platform step implementations and a running factory are still needed for behavioral acceptance. For a feature change, save an expected failure against the original version, then repeat the same example against the corrected revision with a run ID and commit. [Evidence still needed](../planning/coverage.md)
