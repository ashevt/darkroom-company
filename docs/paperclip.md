# Start in Paperclip

[Install, fork or check the four-role Paperclip company package](releases.md).

Open the private host and sign in with your Paperclip email and password. For first access, open the invitation from your teammate. Select the organization name at the upper left to switch companies. The installation owner can use **Create organization** in the same menu for a blank setup. For a preconfigured team use [native import](releases.md#try-before-installing). In a provisioned Studio project Developer, Reviewer and Product Designer report to PM. The old Factory URL returns to Paperclip.

## Choose a company

**Darkroom → Darkroom Engineering** is the hosted reference workspace. The existing COD issue links still work. The owner's company list puts Darkroom first. A remembered selection or a direct link can still open another company. Check the name before starting a task.

**Studio** is a separate company with its own people, work and access. A rename leaves its IDs and history intact. Invite collaborators only there if that is their team. Review existing tasks, memberships, repository grants and the payer before inviting them. Company access can expose earlier work.

**Git** is the source of the portable role guides and skill pins. The four reference agents use native Codex in a private project workspace. In this profile only PM has assignment permission. All hires require board approval. The agent must still have a reachable Paperclip connection to make the handoff. A delegated task and a run in its history are evidence that a handoff actually happened.

Darkroom's [staging procedure](../deploy/paperclip/README.md#darkroom) creates no tasks. Use the existing project for ongoing work. [Usage inspection](../deploy/paperclip/README.md#usage-inspection) explains why a zero-dollar display can occur while tokens or subscription quota are consumed.

For a public prototype, [give PM one marked task](native_preview.md).

For an earlier supervised example, open the **Pocket Tip breakdown** scope task in Darkroom Engineering. Its closing comment contains the staging link, screenshot, checks and five assignment receipts. Each task's **Result and usage** document also covers recovery runs. The [handoff record](../journal/2026-12-12-breakdown.md) explains where the operator intervened. A fresh import has no example tasks.

For the 1.1 rollout, see [Tasks and execution](native_operations.md#tasks-and-execution). Check the installed version before assuming these settings.

## Installation owner

For installations created with the pilot bootstrap, the original Paperclip login is `supervisor@darkroom.invalid`. This local alias cannot receive email. The operator can retrieve the initial password in a private SSH terminal with `sudo cat /etc/darkroom/paperclip/operator-password`. Keep it in a private password manager. Never give the owner password to teammates. Registering a new address creates a different identity without the owner's existing permissions.

## Whose subscription does a task use?

The two hosted teams currently use company-specific OpenAI connections restricted to the owner. An active member who can start the agent and use that connection consumes its quota. An organization grant with no audience restriction permits all active members. Signing into Google, adding a personal subscription or changing the model in chat leaves the agent's shared payer in place. Two distinct company connections can point to the same underlying OpenAI account.

Before inviting collaborators, review the grant audience, permissions to start work, scheduled runs and every role in the handoff. Subscription use may appear as zero billed dollars. A dollar budget cannot enforce a quota in included tokens.

Paperclip also offers **Responsible user’s default**. A run in this mode uses the personal default of the user Paperclip resolves for it. Missing or incompatible credentials can block the run. A child task, a manual action and a routine can resolve different responsible users. The hosted audit accepts a consistent personal binding across delivery roles. Follow the [workspace and account instructions](applications.md) and verify the whole chain with two separate accounts before inviting users.

## Which adapter is running?

Check **Agents → PM → Harness / Runtime** in the selected company. With **Codex**, Paperclip runs the CLI, supplies assigned skills and records usage under **Runs**, **Costs** and **Budgets**. The Studio company reserve is $0.50 per run. Included ChatGPT subscription use can consume quota while billed cost is $0. The reserve cannot guarantee a maximum cost for a task. See the [operator checks](../deploy/paperclip/README.md#product-migration-check).

The [connected Darkroom PM](native_preview.md) uses GPT-6.3 Astra at medium reasoning through a pinned Codex CLI 0.177.4. The other three agents use GPT-6.2 Sol at medium reasoning. [Model verification](../journal/2026-12-12-preview.md#pm-runtime-check).

The [earlier Studio rehearsal](../journal/2026-12-12-studio-native.md) used GPT-6.2 Astra. The renamed organization now uses the same GPT-6.3 Astra PM as Darkroom. All use medium reasoning. If reassignment leaves a pending review with no queued or active run, check the latest wake and wait for workspace release. Use the native review action once after cleanup. Never rerun an already approved stage.

The workflow below describes installations still using **Process**. Its special commands, worker-generated reports, API ledger and automatic publication require that worker.

## Request a design and read the result

In Studio choose **New task**, select the managed project, assign **Product Designer** and set **Todo**. Request a standalone mobile HTML mock. The owner can also ask in Chat. Open the image in the completion comment or the **Product design and usage** document. The source stays in the document. The default screenshot captures the opening screen. It cannot demonstrate interaction or certify a native build.

Use PM for implementation. The PM, Developer and Reviewer retain their approval and release roles. The design assignment alone never changes a repository. New managed projects get project-specific identities. A project created only in Paperclip still needs factory provisioning. Paid starts remain owner-only.

A Studio response displays measured tokens and the estimated model spend for that turn. Completed delivery reports cover the delivery run. In Darkroom open **Result and usage** under task documents for the latest available image and individual run receipts, including retries. The results worker updates this document in the background. The model's original comment can still show source code. Included subscription usage is labeled with the additional charge and an estimated API equivalent where rates are known. Estimates exclude hosting, the subscription fee and unrelated calls.

## Try a mobile design in Darkroom

Choose **Darkroom → New task → Darkroom Engineering** and assign **Product Designer**. Use synthetic data. For example, ask for one self-contained mobile HTML screen that splits a receipt, preserves bad input, and shows who gets the odd cent. Request the source, one Given/When/Then example and the checks run. Read the final task comment and the saved image. See [Half & Half](../examples/mobile/README.md) for the result.

The [offline rehearsal](../journal/2026-12-12-mobile-design.md) used a disposable VM and manual handoff. For an end-to-end request on the connected project, assign [one task to PM](native_preview.md). PM delegates through Paperclip and the native review stage checks the implementation. The publisher verifies the final revision and attaches a public preview only for marked tasks. Keep the exercise in its private project.

## Legacy Studio worker commands and chat

These instructions apply only to the earlier Process adapter. Open **Chat** and choose PM, Product Designer, Developer or Reviewer. In that configuration the installation owner can discuss an idea, ask for implementation advice or request a critique without selecting a project. A reply uses up to ten messages from the current conversation, with up to 2,000 characters per message. The Studio worker opens the same product role guide used in delivery. It can request paths from the current project snapshot. A delivery branch may differ from the default branch. Chat does not grant project access or authorize delivery. Paid model access remains limited to the installation owner.

An agent reply must appear under the agent's name after reload. A saved message or a running indicator alone is insufficient. If a previous attempt is held for recovery, inspect the run, the worker log and the accounting receipt before retrying. Never clear an unknown charge on the strength of a process exit alone. See the [incident record](../journal/2026-12-11-chat.md).

### Explicit chat commands in Studio

- Send `/research Playwright recording documentation` for a public search with citations. Only the topic goes to search. Keep private material out of this command. The normal chat may use its response on following turns.
- Send `/task Show note` to PM with the intended brief on the following lines of the **same message**. It creates one unassigned project backlog item. Only include information that project members may see. Open the returned link, choose Todo and assign PM when ready. This command neither copies the whole private conversation nor approves the scope.

The [Studio guide](../deploy/studio/README.md) explains tools, billing and isolation.

## Run one delivery

1. Use New Task in a provisioned private project. Choose PM, set Todo and describe a concrete browser action and expected result. Leave the review policy empty. The adapter installs the delivery policy. An arbitrary project created solely in Paperclip has no product credentials.
2. Read the scope confirmation in the issue. Approval continues the same task. Declining stops it. The worker looks up the resolved interaction and checks its author and decision key. It also checks blocked issues because those may suppress assignment wakes.
3. Developer works on a branch. Reviewer exercises the agreed behavior at that revision. PM checks the preview. Open the completed issue for the revision, observed outcome and URL. A partial delivery must explain the gap. Acceptance leaves the product pull request open. Review and merge it explicitly before starting dependent work from the default branch. A production release needs separate authorization.
4. Verify costs in Paperclip. The process adapter initially reports an unknown price. The worker applies an idempotent rate-card adjustment after matching the system event, agent and heartbeat. The budget may briefly pause until reconciliation finishes. Never allow unpriced usage to work around this. An unresolved reservation needs operator review.

The native entry point in this pilot accepts a single owner-created root issue. Its model allowance is $0.50 per delivery within the existing company cap. A timer cannot initiate it. The worker can request one recovery wake per queued transition or due retry of an authorized run. Periodic agent heartbeats stay off.

## Find the reviewed version

Open Approved in the task history to read the reviewed requirements. The saved document includes the scope, exclusions and acceptance example when supplied. The worker compares its issue, document, key and revision against the approval. An older receipt without a target can open a matching first revision through the [compatibility script](../factory/static/board.js). This cannot approve work. Open Delivery and review in Artifacts for the accepted commit, technical review, PM observation, limitations and available preview and pull request links.

## Share a workspace

1. Give the person HTTPS access to the private host through exe.dev. They do not need shell access.
2. Select the intended organization. Open **Settings → Members → Invites** or use **Invite people** in the organization menu. Choose Viewer for reading or Operator for editing and invitations. Reserve Admin and Owner for trusted administrators.
3. Generate one link per person and send it privately. A link is single-use and transferable. It is not bound to the intended email. Check the role before sharing. Paperclip can accept a human invitation immediately when a signed-in visitor opens it. If the role is wrong, revoke the unused invitation and issue a replacement.
4. Check **Members** and private project access separately. Repeat for each additional organization. Remove the member in the organization that should lose access. Membership elsewhere survives. To revoke access to the whole VM, also remove host access.

**First visit.** Once exe.dev allows access, open the full Paperclip invitation in the same browser. If the host opens the home page, reopen the original link. Choose **Create account**, enter a name, email and new password and select **Create account and continue**. Returning members can sign in with an existing Paperclip account. The host's email and the product's Google login do not create board accounts. This installation does not verify email ownership. Treat invitations as private, transferable credentials.

A request for host access appears at the hosting provider. Paperclip sees no join until the visitor opens the company invitation. Check **Members** before looking for a pending request. [What we verified](../journal/2026-12-12-native-passwords.md).

An organization invitation alone does not provision a project or allow paid delivery. A product preview has its own visibility policy.

Each provisioned company maps to a distinct Paperclip organization. Each private project admits its registered agents. Their managed AGENTS.md entries describe the roles. The process worker passes the product revision's roles/pm.md, roles/developer.md or roles/reviewer.md to the model. Update the corresponding file in the product repository to change behavior. Setup fills an empty native bundle and preserves existing edits.

## Boundaries

Paperclip owns the board, organization, assignments, confirmations, run log and budget enforcement. Darkroom retains its SQLite workflow, reservations, Git-based knowledge, acceptance checks and provider integrations. The worker relays terminal review evidence through the Board identity. See [adapter](../factory/native_delivery.py), [team provisioning](../factory/paperclip.py) and [native scenarios](../specs/native.feature).

The pinned process adapter uses the standard trust preset. The pilot lacks isolated Paperclip workspaces required by the low-trust preset. Each process sends only its run UUID to the worker. The worker checks company, private project, role, adapter and assignment before execution. This is application-level enforcement on a shared host. Keep the installation private and restrict agent administration to trusted people. See the [membership test and remaining limits](../journal/2026-12-11-architecture-audit.md).

The host overlay in [native-install.sh](../deploy/host/native-install.sh) assumes the existing private pilot hostname, nginx, an authenticated loopback Paperclip installation, its Board credential, one operator and the base Factory systemd services. Existing mirror-only agents require explicit migration and verification before switching. Fresh project setup selects the active mode. Do not enable both executors on the same run.
