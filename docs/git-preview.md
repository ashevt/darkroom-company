# Publish a reviewed application from a private worktree

Paperclip owns the task, its private workspace, the assignees and the review. Git carries the application history. The optional [publisher](../deploy/paperclip/git_delivery.py) holds a narrowly scoped GitHub credential outside the agent process. It waits for one request and exits. A portable team import alone cannot write to GitHub.

## When to use it

Use a normal project Git connection if it already provides a writable checkout and protected branch permissions. This alternative handles a worktree whose outer `.git` file points outside the sandbox. Leave that file alone. The agent works in a nested repository and submits a Git bundle through a Paperclip document. A clean bare repository checks the history and pushes the **same commit IDs**. The host never checks out or builds the application.

For the small exercise, both the shallow repository snapshot and change bundle must each fit in 390,000 bytes before base64. The seed contains the whole selected revision. The team must have access to that entire private repository. Keep credentials, personal data, database exports and generated files out. Only use a GitHub repository whose branch automation is safe for untrusted builds. Use a secret-free Vercel Preview environment and a different production branch. Do not enable privileged workflows on preview pushes.

## Authorize one request

1. Create a backlog issue in a private project, assign PM and agree on the example. State the permitted preview, pinned base SHA, app directory and the two-commit workflow below. Record the UUIDs of the issue, company, project, owner and agents. Reserve one implementation child for the native review. Disable other publication paths for this task.
2. Put the following operator configuration outside the checkout. Confirm the repository, full source branch name without `refs/heads/`, full base SHA and identities independently of task comments. Grant a GitHub token with contents access to that repository only. Keep the file, board credentials and Git token outside the workspace.
3. Run this on a trusted host as an unprivileged user with Git, a memory and time limit, HTTPS access to GitHub, and `PAPERCLIP_API_URL`, `PAPERCLIP_BOARD_TOKEN` and `DARKROOM_GITHUB_TOKEN` supplied by the operator environment.

```json
{
  "company": "<company UUID>",
  "project": "<project UUID>",
  "issue": "<parent UUID>",
  "owner": "<Paperclip user ID>",
  "agents": {
    "pm": "<PM UUID>",
    "developer": "<Developer UUID>",
    "reviewer": "<Reviewer UUID>"
  },
  "repository": "example/product",
  "source": "main",
  "base": "<40 lowercase hex characters>",
  "directory": "apps/example"
}
```

```sh
python -m deploy.paperclip.git_delivery /secure/request.json --start --wait 5400
```

The start option writes the `git-seed` and `git-workflow` documents, then sets the parent to Todo. To resume a started task omit `--start`. If interrupted before Todo, confirm the pinned seed before moving it to Todo in Paperclip. A timeout leaves all work on the board. Reuse the same grant for a retry. Revoke the grant by stopping its job before publication. A different task requires a fresh authorization.

## Handoff inside Paperclip

PM sends the approved example and seed location to Developer. Read the parent's `git-seed` via the native API. Decode its raw base64 body to a temporary file. Use the independently pinned base. Start in an empty subdirectory of the issue workspace.

```sh
git init
git bundle unbundle /tmp/seed.bundle
printf '%s\n' "$BASE" > .git/shallow
git checkout -b candidate "$BASE"
```

Commit the failing executable example in the app's `specs/` first. Capture the expected and observed result. Implement, update the guides, then commit a second time. Use ordinary files inside the authorized directory. Leave the example unchanged. Stop if the work requires a change to the promise. Run the same check again and include regressions.

```sh
git bundle create /tmp/result.bundle "$BASE"..HEAD
git rev-parse HEAD^ HEAD
```

Save the raw base64 in the implementation issue's `git-candidate` document. Include a plain line `CANDIDATE <example SHA> <tip SHA>` in the final handoff comment. The independent Reviewer restores the seed to a fresh checkout, runs `git bundle unbundle /tmp/result.bundle` and checks out each exact revision. Verify the actual failure and fix and inspect the changed files. Use `VERIFIED <example SHA> <tip SHA>` in the native approval comment. A failed review returns the work for correction. Recreate the two commits and refresh both handoffs after changes.

A successful push creates only `paperclip/<parent UUID>` and records a `git-receipt` document on the parent. A conflicting branch stops the attempt. Compare the reported SHA with the preview deployment and test its actual URL before accepting. Vendor build authorization, Google login, production promotion and billing approval are independent checks.

## Optional protected Vercel Preview

Add `"vercelProject": "prj_…"` to the same grant. Supply `VERCEL_TOKEN` and `VERCEL_TEAM_ID` only to the trusted publisher. Use the task initiator's Paperclip board session. The automation writes a labeled receipt comment that can wake PM under that identity. Run one publisher per task.

Use a dedicated Git-linked project with deployment protection, the application directory as its root, a separate production branch and no project environment variables. Check inherited settings, share exceptions and access manually. The program checks the project settings and environment list before pushing. A project with cloud credentials needs a separately reviewed deployment policy.

The [Vercel check](../factory/vercel_preview.py) matches the project, Git repository ID, branch and revision. It waits for the Git integration. If Vercel explicitly reports an unmapped Git author, the authorized publisher requests a Preview via Vercel's deployments API with the same Git source and SHA. It keeps the commit author intact. Any other block requires inspection. Repeating a completed grant reuses the ready deployment. A timeout or build failure leaves the Git receipt available.

A READY response saves `preview-receipt` on the parent. An idempotent Paperclip comment gives the assigned PM a chance to resume through normal issue handling. The publisher never changes a verdict or closes the issue. Use a clean browser to confirm anonymous protection and test the authorized URL. Include screenshots and state which features were actually configured. Keep share links out of the repository.
