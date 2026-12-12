# Legacy Studio process worker

For the native Codex profile see [Studio migration](../paperclip/README.md#product-migration-check). This page describes the earlier worker and its per-turn accounting.

Start with the [owner workflow](../../docs/paperclip.md). The founder is the human commissioning the work. Only the installation owner can start paid work in this pilot. An invited collaborator is not a billing owner by default.

| Stage | Execution | Evidence and limits |
| --- | --- | --- |
| Discovery and acceptance | GPT-6.3 Astra, medium, via the Responses API | Reads the product role and a guided starting selection. Can request two additional batches of exact snapshot paths. A single slice still needs a human scope decision. The PM checks an independent observation of the pinned preview. |
| Implementation | GPT-6.2 Sol, medium, via Codex CLI | Shell, Playwright, Chromium and screenshots in disposable gVisor. Only validated public assets and the user guide leave as proposed edits. |
| Reviewer including QA | GPT-6.2 Sol, medium, separate Codex session | Starts from the proposed revision with independent acceptance evidence. The worker discards workspace edits. Check both layouts for interface work. |
| Design | GPT-6.2 Sol, medium, via Responses | Owner chat or a standalone design task uses the project snapshot, role guidance, assigned interface skill and the existing $0.50 turn cap. Rendering happens in the offline browser service. |
| Chat | The corresponding role model with scoped file reads | The last ten turns inform discussion. Explicit public search and saving a backlog draft are separate commands. |

The hosted process adapter retains the original claim, budget, review, Git and release boundaries. [Studio](../../factory/studio.py) passes requests to the [metered provider client](../../factory/workers.py). Codex runs inside a networkless, unprivileged container. It receives no host mounts or provider keys. The fixed socket service selects the image. Input counting, API calls and credentials remain on the host. A session has 235 seconds of CLI time and the available balance of the same task. The native delivery ceiling is $0.50. A new Studio chat turn also has a $0.50 ceiling within the shared budget. Receipts give rate-card estimates, including $0.01 per public search and input costs. Billing statements remain authoritative. No ChatGPT login is mounted.

The [interface skill](../paperclip/skills/darkroom-interface-review/SKILL.md) supplies a conditional design practice. The dedicated Product Designer also receives this skill. The factory creates the role per project and verifies membership before execution. [Interview](../paperclip/skills/interview-script/SKILL.md) and [PRD](../paperclip/skills/create-prd/SKILL.md) are reviewed snapshots from [pm-skills](https://github.com/phuryn/pm-skills/tree/9af7bfd0bc47fdad43c2eaa7a43cd13918e7aaef) with the upstream license. Newly provisioned teams receive company-scoped entries. Paperclip stores assignments. The process adapter needs our bridge to materialize them. Only the reviewed Markdown hashes are eligible. Re-review edits before changing pins. Script bundles and arbitrary catalog imports are outside this grant.

## Operating the pilot

1. On a worker with the existing verified browser image, gVisor, Docker and Codex CLI (tested with 0.175.0 and its matching code-mode host), run `bash deploy/studio/build.sh`. Review dependencies and pin the resulting image ID as `DARKROOM_STUDIO_IMAGE=sha256:…` in `/etc/darkroom/studio.env`.
2. Install the two systemd units here in `/etc/systemd/system`. Reload systemd and enable only `darkroom-studio.socket` for on-demand sessions. The worker user has access to this fixed service, never to the Docker socket. Do not run the image entrypoint on a host. The outer gVisor runtime provides isolation.
3. Verify the company mapping and model grants. For an existing team, an operator can run `factory.skill_pack.provision_skills(client._request, verified_team)` once using the authenticated Paperclip client and verified team. Check the returned assignments in Paperclip. Future assignment removals are respected.
4. When idle, install [the worker drop-in](96-studio.conf) in `/etc/systemd/system/darkroom-worker.service.d/`, reload systemd and restart only the worker. Verify role profiles and run an isolated example. To roll back, remove this drop-in, reload systemd and restart the idle worker. Reconcile pending charges first.

Only packages in the [image](package.json) and offline cache are available. React, esbuild and Tailwind can produce static assets subject to the file limits. A general Next.js runtime, arbitrary downloads and backend deployment require another delivery target. The optional WebM replays simple click or open examples without setup on the reviewed files. A recording never replaces live preview acceptance. Missing recordings leave no link.

When an integration is missing, the PM should specify the provider, purpose, environment and minimal grant. The owner enters values at the provider or through the existing operator connection utility. Use separate sandbox and production grants. Never paste secrets into a task, skill, chat, or commit. There is no self-service issuer for arbitrary third-party keys.

## Alternatives evaluated

- [Codex](https://github.com/openai/codex) supplies the tool loop. [Symphony](https://github.com/openai/symphony) is a useful workspace and workflow design reference. We retain the native Paperclip queue.
- [OpenAI plugins](https://github.com/openai/plugins), [gstack](https://github.com/garrytan/gstack) and [pm-skills](https://github.com/phuryn/pm-skills) provide role practices. Prefer a small reviewed subset with available dependencies.
- [Playwright CLI](https://github.com/microsoft/playwright-cli) and [agent-browser](https://github.com/vercel-labs/agent-browser) are alternatives to the existing Playwright Python installation. The existing browser already supports screenshots, keyboard input and video.
