# Native operations in Darkroom 1.1

Start with the [four examples](../specs/organization.feature) and the [rehearsal](../journal/2026-12-12-organization.md). These instructions apply to the separate Studio deployment on Paperclip 2026.1207.0. For the primary organization use the [Darkroom guide](paperclip.md#choose-a-company). Check the installed settings separately. Installing the portable company alone does not change server settings.

## Tasks and execution

Open **Tasks** in the selected company and use the parent task to follow the promise. Inspect its subtasks, blockers, review stage and watchdog. **Agents → Runs** shows individual attempts. A successful run can leave its task unfinished. The [PM guide](../roles/pm.md) owns product acceptance.

1. Give PM an example and an observable outcome. PM links the agreed clause and scenario and assigns a specific deliverable. If Developer needs help while writing code, delegate an independent question to an available specialist. If permissions prevent assignment, ask PM to assign it. A mention supplies context only.
2. Configure the PM watchdog and independent review stage explicitly for the delivery task. For an issue created by hand, check those fields yourself. Role instructions cannot force every client to send them. When a subtree stops, PM checks the remaining stage, avoids a duplicate dispatch, and completes a bounded assessment. The parent can then resume review. One recovery attempt is a role instruction. Paperclip's own recovery may take additional technical steps.
3. For independent changes agree on interfaces first. One Developer identity has two execution slots. Create two sibling tasks and an integration task blocked by both. Keep each commit and its check result. Merge in the integration checkout and have Reviewer verify its exact revision. A cancelled child is terminal. It does not prove that its deliverable exists. PM checks the result against the accepted example before closing.
4. A genuine owner choice goes to Decisions. Keep a short workbench note on the parent when handing off. Record intent, attempt, observed result, exact revision, next check and remaining uncertainty. Keep accepted behavior in the repository's clause and scenario. The [Control Center](../control_center/AGENTS.md) stores reusable engineering practice with provenance. No separate project status file is required.

### Which native signal to use

| Need | Paperclip mechanism |
| --- | --- |
| Ask another agent now | Explicit assignment or bounded delegation per the [bundled skill](https://github.com/paperclipai/paperclip/blob/89c6e38ad182962d6deb99f58580b822131316f2/skills/paperclip/SKILL.md) |
| Resume after prerequisites | [Dependency wakes](https://github.com/paperclipai/paperclip/blob/89c6e38ad182962d6deb99f58580b822131316f2/server/src/services/issue-dependency-wakeups.ts) distinguish all blockers done from all children terminal |
| Diagnose an active run that stopped producing output | [Recovery service](https://github.com/paperclipai/paperclip/blob/89c6e38ad182962d6deb99f58580b822131316f2/server/src/services/recovery/service.ts) has suspicion and critical thresholds of 5 and 15 minutes. These measure silence. They do not promise a restart at those times. |
| Review a stopped task tree | [Task watchdog](https://github.com/paperclipai/paperclip/blob/89c6e38ad182962d6deb99f58580b822131316f2/server/src/services/task-watchdogs.ts) with PM as supervisor |
| Wait on a specific external service | Bounded Monitor with an end time and attempt limit |
| Run a recurring audit | Native Routine with coalescing and missed runs skipped |
| Trigger a future custom integration | [Plugin example](https://github.com/paperclipai/paperclip/blob/89c6e38ad182962d6deb99f58580b822131316f2/packages/plugins/examples/plugin-kitchen-sink-example/src/worker.ts) demonstrates event subscriptions and agent invocation. A plugin needs explicit permissions and deduplication. No blanket update hook is installed. |

### Execution choices

Use one strategy per checkout. Keep the company boundary independent of Git.

| Strategy | Use |
| --- | --- |
| project_primary | Studio and the [connected Darkroom project](native_preview.md) use a shared directory per project. Keep writes serialized and separate request directories. |
| git_worktree | Target for a local private Git project with an actual main branch. Isolated workspaces are experimental in the pinned server. Worktrees share Git objects and host trust. |
| cloud_sandbox | The earlier [offline rehearsal](../journal/2026-12-12-mobile-design.md) used disposable exe.dev VMs. Preserve artifacts before teardown. |
| adapter_managed | Reserve for an adapter that provisions its own checkout. No additional runtime is needed for the Studio CLI. |

## Evidence and staffing

The [System Improvement Agent](../roles/sia.md) checks changed evidence on Friday at 13:00 UTC. It should report missing data, cite one recurring failure, and compare the old and proposed behavior using the same examples. The [comparison helper](../factory/organization.py) requires paired boolean checks and separate reference and holdout results. A passing candidate is eligible for owner review. No automatic prompt replacement, GEPA optimizer or new telemetry service runs.

[HR](../roles/hr.md) asks for a sample task and checks the roster and skills. The operator installer handles explicitly selected roles after that assessment. It does not infer skills from text. PM manages HR, System Improvement Agent and Research Editor. Release Writer reports to Research Editor. Reporting lines organize work. Project membership, permissions and budgets determine access. Both marketing roles draft only. HR receives Paperclip's hiring skill after approval. Keep board approval mandatory.

## Operator rollout

Use the existing native supervisor environment and its local project UUID. Pause new submissions and capture the current project policy, roles and server configuration. Verify the Git base, project membership, subscription and remaining quota. Check all companies for existing schedules, held work, retries and agent timers before enabling the server scheduler. New installations set `HEARTBEAT_SCHEDULER_ENABLED=true`. Existing configuration is preserved. On an existing instance, update the service environment in a maintenance window and restart Paperclip after the checks. Interval heartbeats remain off. Demand wakes stay on. Wall limits are 20 minutes for PM and HR, 60 for Developer and 30 for the other configured roles. Included usage can consume quota at zero billed cents.

```sh
python -m deploy.paperclip.operations --project "$LOCAL_PROJECT"
python -m deploy.paperclip.operations --project "$LOCAL_PROJECT" --apply
python -m deploy.paperclip.operations --project "$LOCAL_PROJECT" --apply --hire sia
```

The first command previews core changes. The second updates the idle native team and enables mandatory board approval company-wide. Reconcile any locally edited guide before proceeding. Keep the product repository's role copies aligned in a reviewed revision. The third submits one hire. Inspect the request in Paperclip, decide as the owner, then repeat the same command after approval to verify and activate. SIA activation creates the weekly routine. Repeat for hr, research and writer in that order if wanted. The operator records the approved identities in the existing project mapping. A pending request must never gain project access.

Run an inexpensive synthetic handoff. Confirm actual Codex access to the worktree, assigned skills, native API, both commits, independent review, parent acceptance, isolated project access and usage receipts. Observe a scheduled audit separately. To back out, pause the routine and new roles, drain runs, set Developer concurrency to one before restoring the serialized policy, restore the prior role revisions and reconcile the saved configuration. Keep approval and membership checks in place.
