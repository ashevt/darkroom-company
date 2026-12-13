# Behavior bindings

[The runner](../acceptance.py) compiles the English examples. Bind the complete sentence with its Given, When or Then type. Use a parameter for a value that changes the example. The [world](world.py) creates isolated authenticated users, projects, storage and checks. It disables network access for the offline run.

| Concern | Bindings |
| --- | --- |
| PM supervision, worktrees and optional staff | [Organization](organization_steps.py) |
| Isolated developer commits and preview branches | [Git delivery](git_steps.py) |
| Membership and project boundaries | [Access](access_steps.py), [Google identities](identity_steps.py), [browser and repository isolation](portal_access_steps.py) |
| Discovery, decisions, delivery, task trees | [Delivery](delivery_steps.py), [drafts, spending and PM handoffs](delivery_control_steps.py) |
| Metering, reserves and reconciliation | [Money](money_steps.py), [recovery and failure handling](recovery_steps.py) |
| Sources and verified practice adoption | [Knowledge](knowledge_steps.py) |
| Departments and delegated roles | [Growth](growth_steps.py) |
| Provider response handling | [Provider fixtures](provider_steps.py) |
| Founder approval through a real Git revision and worker handoff | [Pilot](pilot_steps.py) |

Seed a reachable Given through the normal interface where possible. Keep one business action in When. Assert an independent observable outcome in Then. Preserve a negative check where a regression could leak data, duplicate charges or restart a finished task. Keep the evidence level and [coverage report](../../planning/acceptance.md) current.

Native grants and private project visibility use [native provider fixtures](native_steps.py). The [worker checks](worker_steps.py) exercise reference examples and context at a pinned revision. Use [Google identity](identity_steps.py) for authenticated entry and [delivery control](delivery_control_steps.py) for drafts, review and bounded PM choices.
