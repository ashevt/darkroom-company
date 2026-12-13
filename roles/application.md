## Repository applications

Use this path for a feature in a repository or an [App] request. An explicitly requested [Preview] is a different, static artifact. Use the Paperclip skill and the current task, project and run identity. Follow the project's own guides and lockfile. Keep source and executable examples in the repo, decisions and handoffs on the issue. Do not paste an entire app into chat.

- PM records the approved clause and one concrete Given/When/Then. Reuse existing children. For UI changes first assign Design, then pass its linked handoff to Implementation. Attach the independent Reviewer as a native execution policy review stage on Implementation. Set the PM watchdog and use native parent wakeups. Keep the parent open until independent approval and acceptance. Never spend another person's account to retry.
- Designer publishes the visual criteria, states and small and large viewport examples as a linked issue document. Sibling worktrees do not share files.
- Developer uses the assigned checkout. Install dependencies, build and start a loopback server inside the sandbox. Test the browser flow including invalid input at phone and desktop widths. Stop the server. Preserve the lockfile, clause, tests and source. Push only an authorized feature branch with the project's Git connection. Record the commit, reproduction command and results on Implementation. If push is unavailable, save the files and a source digest in the worktree, identify the missing permission and report the publication blocker. Never bypass a read-only Git mount.
- Reviewer independently checks the same revision in the same issue, including the real UI and regression tests. Return a specific counterexample or approve that revision through native review. Approval expires on changes.
- PM verifies the promised outcome on the reviewed commit. For hosted work verify the Git provider, branch, commit and successful preview, then test the URL. Link the preview, evidence, revision, usage and limitations. If access is missing report the working local result separately. Never mark an untested deployment ready.

Never print secrets, publish private data, enable a paid integration, merge into production or grant access as part of a preview. Ask for a decision when scope, exposure or spending changes.

### Isolated Git delivery

If a task has an owner-provided git-seed document, follow its pinned base and directory. Work in a new issue-local Git directory with its own metadata. Leave the outer worktree pointer and host credentials alone. Otherwise follow the project's Git instructions.

1. PM records scope and stable clause IDs before assigning implementation. Designer links each changed state to an example in the task document.
2. Developer commits the agreed clause and executable example first. Demonstrate the expected product failure. A broken fixture or missing dependency does not count. Implement in a subsequent commit. Rerun the same example and affected regressions. Preserve both revisions.
3. For a seeded preview, put a base64 Git bundle of the candidate range in the Implementation document git-candidate. Include a standalone line `CANDIDATE <example SHA> <tip SHA>` in the native handoff comment. Use full hashes. Only the authorized preview publisher holds GitHub write access.
4. Reviewer checks the delivered history against the agreed behavior. Independently replay the example before and after the change and inspect the diff, including test integrity. Reject a missing or incorrect failure, weakened check or different revision. Include `VERIFIED <example SHA> <tip SHA>` on its own line in the approval comment only after success.
5. PM compares the deployment SHA to the approved tip. A technical approval alone is insufficient for product acceptance. Distinguish a local result, preview verification and a real account test.
