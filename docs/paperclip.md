# Start in Paperclip

The private pilot serves the upstream Paperclip board at the site root. Sign in as the installation owner first. Open the organization chart under Org. Developer and Reviewer report to PM. The separate Factory area at `/factory/` handles installation, provider bindings, knowledge and exceptional recovery. Only the registered operator receives an administrator session. Invited project members stay in the scoped Factory workspace.

## Run one delivery

1. Use New Task in a provisioned private project. Choose PM, set Todo and describe a concrete browser action and expected result. Leave the review policy empty. The adapter installs the delivery policy. An arbitrary project created solely in Paperclip has no product credentials.
2. Read the scope confirmation in the issue. Approval continues the same task. Declining stops it. The worker looks up the resolved interaction and checks its author and decision key. It also checks blocked issues because those may suppress assignment wakes.
3. Developer works on a branch. Reviewer exercises the agreed behavior at that revision. PM checks the preview. Open the completed issue for the revision, observed outcome and URL. A partial delivery must explain the gap. A successful preview does not authorize a production release.
4. Verify costs in Paperclip. The process adapter initially reports an unknown price. The worker applies an idempotent rate-card adjustment after matching the system event, agent and heartbeat. The budget may briefly pause until reconciliation finishes. Never allow unpriced usage to work around this. An unresolved reservation needs operator review.

The native entry point in this pilot accepts a single owner-created root issue. Its model allowance is $0.50 per delivery within the existing company cap. A timer cannot initiate it. The worker can request one recovery wake per queued transition or due retry of an authorized run. Periodic agent heartbeats stay off.

## Find the reviewed version

Open Approved in the task history to read the reviewed requirements. The saved document includes the scope, exclusions and acceptance example when supplied. The worker compares its issue, document, key and revision against the approval. An older receipt without a target can open a matching first revision through the [compatibility script](../factory/static/board.js). This cannot approve work. Open Delivery and review in Artifacts for the accepted commit, technical review, PM observation, limitations and available preview and pull request links.

## Share a workspace

In Factory, select the company and project, then open Team. Invite a collaborator grants access to that project. Invite to company includes current and future projects except explicit exclusions. Remove from company also revokes direct grants there. Use project removal for a project-only guest. Each request checks current membership. Share the private Factory URL separately and allow access at the exe.dev layer. The guest signs in with the invited Google address. The board and native API require the current operator session. A product preview has its own visibility policy.

Each provisioned company maps to a distinct Paperclip organization. Each private project admits the three registered agents. Their managed AGENTS.md entries describe the roles. The process worker passes the product revision's roles/pm.md, roles/developer.md or roles/reviewer.md to the model. Update the corresponding file in the product repository to change behavior. Setup fills an empty native bundle and preserves existing edits.

## Boundaries

Paperclip owns the board, organization, assignments, confirmations, run log and budget enforcement. Darkroom retains its SQLite workflow, reservations, Git-based knowledge, acceptance checks and provider integrations. The worker relays terminal review evidence through the Board identity. See [adapter](../factory/native_delivery.py), [team provisioning](../factory/paperclip.py) and [native scenarios](../specs/native.feature).

The pinned process adapter uses the standard trust preset. The pilot lacks isolated Paperclip workspaces required by the low-trust preset. Each process sends only its run UUID to the worker. The worker checks company, private project, role, adapter and assignment before execution. This is application-level enforcement. Keep the host private pending independent workspace isolation and separate native user mappings. The earlier projection-mode isolation exercise does not certify this mode.

The host overlay in [native-install.sh](../deploy/host/native-install.sh) assumes the existing private pilot hostname, nginx, an authenticated loopback Paperclip installation, its Board credential, one operator and the base Factory systemd services. Existing mirror-only agents require explicit migration and verification before switching. Fresh project setup selects the active mode. Do not enable both executors on the same run.
