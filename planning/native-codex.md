# Native Codex pilot

[Install, fork or check the four-role Paperclip company package](../docs/releases.md).

**Approved pilot.** Keep one Paperclip queue. Use its Codex adapter, per-user or company AI connections, assigned skill directories and an isolated execution environment. Use Vercel for durable product previews. Keep current production assignments until the pilot meets the checks below.

**December 11 verification.** One native lab Developer completed an offline task on a disposable exe.dev VM with the lab's shared subscription. Paperclip preserved the source and tests in a comment. The operator independently verified and closed the task. The production team has not migrated. See [the run evidence](../journal/2026-12-11-exe-pilot.md#one-native-developer-task-after-credential-installation).

**December 12 verification.** Product Designer and Developer use the same [pinned tool image](../deploy/paperclip/image/README.md) on separate disposable VMs. See the [mobile rehearsal](../journal/2026-12-12-mobile-design.md). The operator assigns design work explicitly on UI changes.

**Interactive lab.** The operator enabled native on-demand wakes for all four approved lab roles. The timer remains off. A comment produced a response and an additional disposition repair run. Keep operator supervision until the [follow-up gate](../journal/2026-12-11-exe-pilot.md#follow-up-comments-and-recovery) passes.

The [installation log](../journal/2026-12-11-exe-pilot.md) records what ran on the host and in the local rehearsal. The operator [staging procedure](../deploy/paperclip/README.md#codex-lab) stops before qualification.

## Credentials and cost

[OpenAI's authentication guide](https://developers.openai.com/codex/auth/) recommends API keys for automation. Reserve a ChatGPT connection for a human's own supported Codex sessions. The PM's direct Responses calls still require API billing. Never share a personal login across companies. Avoid sequencing accounts on quota exhaustion. A user who loses access must lose the ability to start or resume work with that connection.

The [Paperclip capability table](https://github.com/paperclipai/paperclip/blob/89c6e38ad182962d6deb99f58580b822131316f2/packages/shared/src/ai-connections.ts) maps OpenAI subscriptions to codex_local. [Paperclip budgets](https://github.com/paperclipai/paperclip/blob/89c6e38ad182962d6deb99f58580b822131316f2/docs/guides/board-operator/costs-and-budgets.md) count billed cents. Included subscription usage contributes zero. Record tokens and elapsed time separately. Set a run deadline, concurrency and retry bounds. Stop on quota exhaustion without changing the payer. API runs retain the existing task reservation across attempts. Infrastructure spend has its own limit.

## Execution environment

Use [Paperclip's exe.dev plugin](https://github.com/paperclipai/paperclip/tree/89c6e38ad182962d6deb99f58580b822131316f2/packages/plugins/sandbox-providers/exe-dev) first. Pin `@paperclipai/plugin-exe-dev@2026.1207.0` for this server. Configure it under Instance Settings → Environments. The provider needs lifecycle API authorization and a separately registered SSH identity. The probe creates and removes a real VM. Start with one disposable VM, reuse disabled. Verify cleanup in the provider inventory even on failure. Do not clone the factory host. A future source VM can contain only publicly reproducible tools and caches. Never put production credentials or another tenant's checkout there.

For faster startup, the lab uses an [exe.dev custom image](https://exe.dev/docs/customization) with a pinned Node version, Codex and public tool dependencies. Keep the sandbox tag, one VM per run and the existing ephemeral SSH access. Compare time from comment to adapter invocation against the current setup. Never bake a login, an SSH key, a private checkout or a user's cache into the image. The current plugin also accepts `sourceVm`, but its copy command requires `cp` and rejects the configured tags and setup script. The lifecycle key grants only `new,ls,rm`. Do not broaden the key or remove the isolation tag for this optimization. A retained lease keeps the VM running and carries state between runs.

Check that the Codex executable is resolvable in the selected target. The factory service includes /usr/local/bin at the end of PATH for its installed CLI. The image supplies Codex and Node. Only the stock fallback bootstraps Node during startup. For device login, verify the actual login host and effective command path separately. A VM protects the host from project code. It does not prevent that code from reading credentials accessible to its own user. Keep long-lived Git, provider and deployment credentials outside untrusted build scripts. Require the same metering and isolation guarantees as the existing worker before cutover.

[Daytona](https://github.com/paperclipai/paperclip/tree/89c6e38ad182962d6deb99f58580b822131316f2/packages/plugins/sandbox-providers/daytona) is an alternative Paperclip environment if capacity or VM lifetime is a problem. [Vercel's coding agent template](https://github.com/vercel-labs/coding-agent-template) demonstrates [sandbox creation](https://github.com/vercel-labs/coding-agent-template/blob/main/lib/sandbox/creation.ts) and [Codex execution](https://github.com/vercel-labs/coding-agent-template/blob/main/lib/sandbox/agents/codex.ts). Adopting its task UI and scheduler would duplicate Paperclip. [Vercel Sandbox](https://vercel.com/docs/sandbox) is a fallback if managed outbound controls justify a separate integration.

## First assignment and exit conditions

1. Create an isolated pilot project. Start with the native Developer and add Product Designer for the mobile exercise. Start one manual task with a fixed input and an HTTP result. In a second company, confirm the first project, connection, skills and checkout are inaccessible.
2. Start from the [Next server profile](../templates/next/AGENTS.md). Install dependencies in a bounded workspace. Exercise an actual server route with a valid and invalid input. Preserve the agreed clause, executable example, revision and result.
3. Assign [React Best Practices](https://github.com/vercel-labs/agent-skills/tree/18e8440f8e9eebe072fe1617bf19af957e942a97/skills/react-best-practices) to Developer and [Web Design Guidelines](https://github.com/vercel-labs/agent-skills/tree/18e8440f8e9eebe072fe1617bf19af957e942a97/skills/web-design-guidelines) to Reviewer. Check that each skill directory includes its rules or references. Verify revocation in a fresh session. Keep desktop and mobile checks against the running product.
4. Run independent review on the same commit. A server-enabled Vercel preview needs a dedicated project binding, an approved build, preview-only secrets and an allowed callback. Test the preview after stopping the VM. The PM reports a verified link, limitations and spend. Production and main stay unchanged.
5. Simulate a duplicate wake, revoked access, quota exhaustion and an exhausted task reservation. Require one handoff, no extra charge and no automatic fallback. Keep the existing team if any gate fails.

Evidence and current gaps are in the [pilot log](../journal/2026-12-11-native-codex.md).

The [native mobile trial](../journal/2026-12-12-native-trial.md) records the staged handoffs and remaining product migration checks. See the [operator guide](../deploy/paperclip/README.md#product-migration-check).
