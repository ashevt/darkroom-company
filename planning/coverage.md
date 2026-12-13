# Platform specification audit

Reviewed December 11, 2026 against the founder's platform scope, the previous contract, Rinat Abdullin's course examples and the founder-to-preview journey. The design is detailed enough to begin implementation of the first release. The first real customer product, its domain rules and its reference data are separate decisions.

## What is covered

| Boundary | Acceptance question | Cases or remaining proof |
| --- | --- | --- |
| Access and tenancy | Can an invited collaborator use one project, switch companies and lose access during an existing session? Can an outside tester see only their product data? | [Membership and isolation](../specs/access.feature). Exercise with real distinct identities and direct links |
| Provisioning and release | Does one setup request produce one usable resource set? Can the actual roles use it? Does the right commit reach the intended environment? | [Workspace](../specs/workspace.feature). Includes interrupted creation, unsupported role settings, missing runtime grants, stale or unreachable previews and authorized promotion |
| Requirements | Can the PM preserve the broad goal, agree a slice, trace a change to its owner and produce an independent reference? | [Discovery](../specs/discovery.feature). Rejected proposals and answers to superseded clauses have distinct outcomes |
| Execution and human authority | Does an on-demand assignment continue through descendants, technical review and PM acceptance, with one human choice where needed? | [Delivery](../specs/delivery.feature). Includes duplicate answers, reviewer inheritance, authorized overrides, stale revisions and partial outcomes |
| Money and continuity | Do reservations survive uncertainty? Are paid calls attributed and costs reconciled? Can an operator recover state? | [Operations](../specs/operations.feature). A provider bill, recovery drill and restored access boundaries need live evidence |
| Knowledge and documentation | Can a fresh agent find a current clause and historical evidence? Can a meeting proposal be preserved without starting work? | [Knowledge](../specs/knowledge.feature). Includes provenance, restricted sources, repeat intake, pending merges and failed writes |
| Whole delivery | Can the founder commission a change and open one accepted result, while a tester can use the product? | [Pilot acceptance](../specs/pilot.feature). Use two synthetic companies, independent identities, actual deployed revisions and billing evidence |
| Organization growth | Can an owner install a department, delegate bounded role creation and evaluate a new role version? | [Growth scenarios](../specs/growth.feature). Proposed later milestone with separate activation authority |

## What changed in this audit

The baseline had 46 clauses and 70 compiled examples. Every original clause had at least one tagged example. Reading the stories as a founder, operator and tester exposed outcomes that the presence of a tag alone could miss.

- Added acceptance examples under existing clauses for successful production promotion, a preview serving the wrong revision, run-level versus company-level limits, unauthorized spend approval, reviewer overrides, source write failure and other alternate outcomes.
- Proposed four operational promises: restoring a compatible deployment, retiring a project with explicit resource disposition, settling reservations and restoring persistent state. Their IDs are DR-2.10, DR-2.11, DR-5.8 and DR-5.9. They are review proposals for first-release operations. They do not authorize infrastructure changes.
- Recorded three separate proposed clauses for later company growth, DR-7.1 through DR-7.3. Installing departments and creating agents are outside the initial fixed-role pilot.
- Added a cross-component pilot journey and a second-company acceptance example. They identify integration failures that isolated features might miss.
- Added four founder-facing checks in the final review. Switching companies changes the agent roster and visible workspace. An outstanding provider receipt stays with its original run after a switch. Accepting a PM proposal hands the agreed clause and example to the project's engineering team. Saving a routine's reviewer persists the selection without starting work.

The original design audit counted **53 clauses and 106 compiled cases** across nine feature files. See [current evidence](acceptance.md) for the later suite. The inventory includes the proposals. An outline contributes one case per example row. Recalculate after edits and inspect the clause-to-case listing using the [specification checker](../specs/AGENTS.md).

## Alignment with the course

| Course practice | Where it is observable here |
| --- | --- |
| Start with a short guide and load one branch of context | [Root guide](../AGENTS.md), directory guides and the [fresh-session lookup](../specs/knowledge.feature) |
| Keep source evidence, interpretation and adopted practice distinct | [Control Center](../control_center/AGENTS.md), immutable source references and [meeting intake](../docs/meetings.md) |
| Connect product intent to stable clauses and concrete examples | [Product](../docs/product.md), [contract index](../docs/behavior.md) and direct Covers tags |
| Isolate state, exercise one action and check observable outcomes | Each business case has Given, one When and Then. Provider state and fixtures are specified explicitly. The [checker](../specs/check.py) enforces the structural part |
| Change the example before implementation and retain red/green proof | [Developer instructions](../roles/developer.md), [independent review](../roles/reviewer.md) and the [runnable Git exercise](../examples/meeting_revision.md) |

The teaching project uses its own Go runner and SQLite fixtures. Darkroom adopts its treatment of observable behavior and direct clause coverage. The planning repository uses Gherkin and leaves each product's implementation stack to its team. [Course source notes](../control_center/01_capture/course_sources.md)

## Remaining release decisions and proof

1. The [board pilot](../journal/2026-12-11-architecture-audit.md) uses Paperclip 2026.1207.0. Verify hosted invitation handling with a second real Paperclip account, routine descendants, review transitions and Decisions through real sessions. Verify project credentials survive service restart. [Required authorizations](access.md)
2. Run the [strict behavior suite](acceptance.md) against each change and collect the production or human evidence listed in that report. Keep each fixture independent and capture the failing baseline and passing change at their respective revisions.
3. Choose actual spend ceilings, rates, provider plans and a billing reconciliation window. Confirm the limits separately for model calls and hosted resources that accrue charges while idle.
4. Before real customer data, agree retention by data type, backup interval, recovery time, recovery point and who may release/restore production. Test restoration against a real backup. The new scenarios specify outcomes without inventing those operating targets.
5. Run the [pilot](../specs/pilot.feature) and verify membership, data visibility, deployment version and cost outside the agent's own report. For later growth, approve the delegation model and evaluate the role builder separately.

The checker establishes that every declared promise has a well-formed example. Only an observed result against an implemented revision can establish that the platform keeps that promise.
