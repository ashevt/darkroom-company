# Recovering a handoff with native Paperclip

[Studio needed a manual Reviewer wake](2026-12-12-studio-native.md). Starting a second scheduler could race Paperclip during lease release. We kept its scheduler, added a PM task watchdog and used the native review stage. The previous five-minute process limit could stop work before the critical silence threshold. We separated wall limits, demand wakes and scheduled audits.

We kept the course's workbench note for interrupted work. An extra daily project status file could disagree with the task. The useful idea from the second-brain example was a weekly review of changes. We limited that to one private project. See [operations](../docs/native_operations.md) and [executable examples](../specs/organization.feature).

## Evidence on a disposable server

Run as an ordinary Linux user with Git, Python and the pinned Node runtime. Use an isolated dependency installation. The test creates a new local instance, embedded PostgreSQL, synthetic board identity, task history, role files, Git repository and worktrees in a temporary directory.

```sh
npm ci --prefix deploy/paperclip
PYTHONPATH=. python tests/organization_smoke.py deploy/paperclip/node_modules/@paperclipai/server/dist/index.js --reviews 2
```

- Ten consecutive board-created design issues reached approval with one Reviewer run each. The final harness also exercised two PM-created design assignments with PM's own token, independent review and return to a completed parent. No operator wake was sent. These checks did not force the exact hosted lease race.
- Two executions of one Developer overlapped in different worktrees. Each committed a distinct file. The integration task started blocked. Its assignee merged both commits. The independent Reviewer read both expected files at the same commit.
- A second configuration pass found no changes. Four hires stayed pending without project membership until the synthetic board approved each one. Repeating activation preserved the role and schedule. The weekly trigger had a future execution time. An explicit native routine run dispatched to System Improvement Agent. We did not wait for Friday.
- The real server dispatched a [scripted CLI](../tests/fixtures/organization_codex.py). Provider binding and migration preflight used fixtures. [Local tests](../tests/test_organization.py) check the project boundary, staffing alternatives and candidate regression gate. These runs establish routing and configuration behavior. Real model judgment, hosted isolation, subscription access, native deployment and audit quality require separate evidence.
