# Private Paperclip runtime

- [Application setup, personal connections and browser checks](../../docs/applications.md)

For the connected reference team, use the [private project and publication procedure](../../docs/native_preview.md). The disposable VM commands below are for the earlier offline profile.

The base installation projects records into [Paperclip v2026.1207.0](https://github.com/paperclipai/paperclip/releases/tag/v2026.1207.0). The [hosted overlay](../host/native-install.sh) uses native assignments, personal sessions and organization membership. Follow the [host instructions](../host/README.md) and [board guide](../../docs/paperclip.md) for that mode. The following bootstrap notes describe the base service before the overlay.

See the [native operations guide](../../docs/native_operations.md) for the optional Studio 1.1 migration and hiring approvals.

## Install on a dedicated host

The Linux host needs systemd, Python 3, curl, xz, glibc, an available loopback port 3100 and sufficient disk for Node, the locked server dependencies and PostgreSQL. With this directory present, run `sudo ./install.sh`. It installs the pinned Node release after checking its distribution checksum, installs the locked Paperclip npm release, starts persistent embedded PostgreSQL under a dedicated system user, and enables the private native service across reboots.

On a new instance the installer creates a local operator identity, uses Paperclip's authenticated first-admin claim on loopback, obtains and checks the supervisor's Board credential, and closes native sign-up. It can resume a partially completed setup using the same private state directory. An existing claimed instance requires its operator credential.

The supervisor systemd unit can load `EnvironmentFile=/etc/darkroom/paperclip/supervisor.env`. The API URL and Board token belong only to the server. The token and native operator password stay in the root-owned directory. Persist and back up both `/etc/darkroom/paperclip` and `/var/lib/darkroom-paperclip`. End users authenticate with Google at the Darkroom portal. Paperclip listens on loopback. To expose a native link, set `PAPERCLIP_UI_URL` only when an operator-accessible HTTPS origin has been provisioned for the same instance.

## Verify

`systemctl is-active darkroom-paperclip` checks service state. Re-running `sudo python3 bootstrap.py authorize --state /etc/darkroom/paperclip` verifies the saved credential against the private instance. Development smoke tests create actual synthetic records on a **disposable** instance and do not call a model. From the repository root run:

```sh
python deploy/paperclip/smoke.py --state /path/to/private-test-state
python deploy/paperclip/mirror_smoke.py --state /path/to/private-test-state
```

For a tenant isolation check, seed two disposable teams using different `--smoke-key` values with `smoke.py`. On that same instance run `access_smoke.py --state <directory> --team-a-key <first> --team-b-key <second>`. It issues a short-lived test key for each synthetic PM, checks both read boundaries, revokes both keys and verifies revocation. The scripts never use a product customer's identity.

Each Darkroom role has a project-scoped native trust boundary. A review mirror lists the native reviewer and the supervisor as a relay. After the independent Darkroom verdict and PM acceptance, the supervisor records the result under its own service identity. A partial delivery closes as cancelled with the reason preserved. A human choice is addressed in Darkroom and its native issue shows the blocking action. Native references are stored by local project and stable run or task ID.

## Darkroom

Darkroom Engineering is the private project of the reference organization. Use the native sidebar preference to put Darkroom first for the owner. Keep Studio independent. A blank organization from the UI stays blank until explicitly configured or [imported](../../docs/releases.md). Use the Git package for new teams.

On an existing installation start with a read-only check. The legacy flag `--lab` is an alias for `--primary`. For a saved Pocket Tip trial on the operator machine, load the browser image and board profile and pass the existing UUIDs. The second command rechecks saved scope, design, implementation, verdicts and receipts. It runs Chromium in the network-disabled sandbox. It never starts a model or publishes a preview. A historical publication receipt does not establish current availability.

```sh
python -m deploy.paperclip.audit --primary
python -m deploy.paperclip.trial --primary "$COMPANY_UUID" --project "$PROJECT_UUID" --verify-only
```

For an upgrade, compare the existing IDs, previous guide hashes, active runs and grants before writing. Stop on local edits. Preserve IDs by editing the existing organization and project in Paperclip. Require board approval for hires. Grant task assignment to PM only within the private project. Update each managed entry against its current revision. Repeat the read-only audit. Never import a replacement team over a live installation.

### First installation

Use the [pilot plan](../../planning/native-codex.md) and [configuration](pilot.json) on the pinned release. The [staging command](pilot.py) is a manual installer for the instance operator. It uses Paperclip for secrets, lifecycle holds, environments, skill assignments and company records. It has no scheduler or task executor. Run one installer at a time on the dedicated host. Before staging, the instance operator must enable isolated workspaces in Paperclip. The installer reads that switch and refuses to change it. Deploy the [engineering image](image/README.md), all four managed [role guides](../../roles/AGENTS.md) and their [development](lab.md), [design](design-lab.md) and [PM and review](review-lab.md) supplements. The previous [Node bootstrap](sandbox-setup.sh) is available for explicit rollback with `--stock`.

```sh
sudo bash -c 'cd /opt/darkroom/current && set -a && . /etc/darkroom/paperclip/supervisor.env && .venv/bin/python -m deploy.paperclip.pilot --stage'
```

1. The first pass installs the official provider if absent, creates Darkroom and a private project and imports the two Vercel skills. It stops with `awaiting_credentials` until both entries exist. A plugin reporting healthy only confirms registration. Check the installed package release separately from the manifest version.
2. Switch to **Darkroom → Company settings → Secrets**. Create company secrets named exactly `EXE_SANDBOX_API_KEY` and `EXE_SANDBOX_SSH_KEY`. Use a [short-lived token](https://exe.dev/docs/https-api) restricted to the sandbox tag and dedicated SSH access registered for those machines. The token grants only VM lifecycle commands. SSH is a separate trust boundary. A token tag cannot restrict an account-wide SSH key. Use an isolated sandbox account if necessary. Keep both credentials out of shell history, project settings and chats.
3. Run the same command again. Paperclip stores references and a disposable environment. The installer verifies secret ownership, project access, all four role guides, one concurrent run per role, a 300-second deadline and disabled timers. A held Developer receives React Best Practices. Product Designer receives Web Design Guidelines and a separate managed entry. Every new role starts on hold. PM gets Interview and PRD. All four receive the interface skill. After staging, complete the PM hire first, then choose PM as manager for each of the other three roles. Keep their project permissions unchanged. Follow the [release checks](../../docs/releases.md). No job is submitted. The operator can approve a synthetic lab exercise after confirming VM cleanup, connected subscription and project isolation. Require the [remaining checks](../../planning/native-codex.md#first-assignment-and-exit-conditions) before moving any product work. The 50-cent monthly lab budget is a second guard. It cannot enforce a per-task reservation or cap subscription or hosting consumption.
4. A probe in Instance Settings → Environments creates a real VM. Verify inventory before and after, including failure cleanup. Test independent company isolation and outbound access before granting a checkout. Require a new decision for cost beyond the authorized ceiling. Keep production assignments unchanged for rollback.
5. In the operator-only lab, bind the connected OpenAI subscription explicitly to each role through Paperclip. After approval, enable demand wakes on the approved lab roles in Paperclip to receive follow-up comments and assignments. Keep periodic heartbeats disabled and routines empty. The installer reports both switches and leaves them unchanged. A comment skipped before enabling demand wakes needs an explicit retry. After approval, rerun staging to verify the exact project grant, subscription and guide. Expect `installed` and `qualified: false`. A shared lab connection is available to authorized lab members. Never invite a team to that lab or copy the grant into product companies.
6. For offline tasks use a self-contained prompt. Verify the comment and rerun its tests after VM deletion before closing the issue. Watch the run list after a reply. Paperclip can schedule up to two additional attempts when an offline agent leaves an assigned task open. Confirm the result, close the task, and cancel any obsolete scheduled repair. Network-dependent handoffs require separate qualification. See the [rehearsal](../../journal/2026-12-11-exe-pilot.md#one-native-developer-task-after-credential-installation).

An exe.dev operator can issue the lifecycle token privately with the following command. Its output is sensitive.

```sh
ssh exe.dev ssh-key generate-api-key --label=darkroom-sandbox --tag=darkroom-sandbox --cmds=new,ls,rm --exp=30d
```

## Usage inspection

Run this as the operator with the Paperclip company UUID. The report opens the Darkroom ledger read-only. It returns all settled OpenAI API receipts for mapped projects grouped by actual model, and the requesting account's available OpenAI quota windows from Paperclip. Missing access is visible. No rate is derived from a subscription percentage. Two accounts can have overlapping windows. Never sum them or attribute a change to a single run.

```sh
sudo bash -c 'cd /opt/darkroom/current && set -a && . /etc/darkroom/paperclip/supervisor.env && DARKROOM_DATA=/var/lib/darkroom .venv/bin/python -m deploy.paperclip.pilot --usage "$1"' _ COMPANY_UUID
```

Consult the connection details of the owning user in Paperclip for personal accounts. The supervisor cannot measure an unconnected login. Native calls outside the Darkroom ledger belong in the Paperclip cost views. Compare matching provider periods and receipt identities before reconciliation. The two views can overlap.

## Result publishing

The existing worker can publish native Darkroom receipts. Set `DARKROOM_LAB_RESULTS=COMPANY_UUID/PROJECT_UUID` in a worker service drop-in using the two IDs verified by the pilot installer. Reload systemd and restart the idle worker. Removing this setting and restarting stops the publisher. It reads the latest 100 company run headers every 20 seconds and checks finished runs for the two lab identities in the designated private project. It writes one native document per task. It never starts an agent. Locked or user-edited documents are left alone. A restart rescans the window and retries missing previews. A task outside this window can be reconciled explicitly using the same project-bound publisher.

Legacy process installations use the existing native delivery supervisor and the project ledger. Provisioning or rechecking a managed Studio project adds its designer. Deploy the role guide and browser service code together with the worker. The browser socket must be available to the worker. Browser isolation, the pinned image and company access checks remain required. The container's preview command uses the Playwright Python image with a Python executable on PATH. A custom slim image without that entry point needs an equivalent Python alias.

## A bounded native delivery check

Use [the operator trial](trial.py) for the approved Pocket Tip exercises in an idle Darkroom Engineering project. The CLI defaults to the TIP-2 selector patch. The environment must provide the same supervisor, browser and Vercel configuration as the worker. Use the host operator account with access to the pinned gVisor browser. No agent receives these service credentials.

```sh
python -m deploy.paperclip.audit --primary
python -m deploy.paperclip.trial --primary "$COMPANY_UUID" --project "$PROJECT_UUID"
```

Check the IDs first. This command can spend subscription quota and publish the allowed sample on a public staging URL. It expects a dedicated, already configured Vercel project with a matching scope marker, no Git trigger and no access changes. On a fresh project Vercel can promote the first upload even with a staging request. On an empty, scoped Darkroom project, the deployment client sends only an empty 404 page first. It waits for the provider to confirm the target. A promoted marker establishes a harmless production baseline. An uncertain result stops the release before product upload. For an existing, identical preview it verifies the bytes again. For a new preview it checks that the production binding stays unchanged. The check does not provision new hosting.

Paperclip owns each issue, Codex run, assigned skill, VM lease and saved answer. The command locks this exercise on the host, temporarily suppresses interactive wakes and runs one stage at a time. The offline sandbox cannot call Paperclip to request the next stage. A trusted operator command validates the saved evidence and dispatches the next issue. The reviewer gives a verdict in a separate native task. No one impersonates that agent in Paperclip's execution policy. This is a fixture-specific check, without a general scheduler or automatic Studio rollout.

A rejected or duplicate run stops the command. Inspect the task tree before retrying. A normal exit restores the original interactive settings. After a host interruption inspect open runs and restore disabled demand switches on idle roles. Keep timers off. The five results must match the saved descriptions, agent IDs, issue IDs and revision. Missing evidence requires investigation. Never delete history to repeat a paid step.

### Pause and resume the breakdown example

TIP-3 starts with the reviewed TIP-2 page. The Developer returns a complete page. The normal first stop is a request to review the SHA-256 after the independent browser check and Reviewer approval. The orchestration command keeps the root in backlog, closes successful stages and restores interactive demand on exit. If a reviewer rejects the page, the review stays in backlog and publication remains unavailable. Look for the reason on that task.

```sh
python -m deploy.paperclip.trial --primary "$COMPANY_UUID" --project "$PROJECT_UUID" --example breakdown
```

Review the exact HTML from the Developer assignment, the checks and the verdict. Confirm that the content is synthetic and safe for public staging. Set `REVIEWED_SHA256` to the digest of those approved bytes. Never feed the command's output into its approval flag automatically. A different revision requires fresh review.

```sh
python -m deploy.paperclip.trial --primary "$COMPANY_UUID" --project "$PROJECT_UUID" --example breakdown --approve-preview-sha "$REVIEWED_SHA256"
python -m deploy.paperclip.trial --primary "$COMPANY_UUID" --project "$PROJECT_UUID" --example breakdown --verify-only
```

A completed root always uses the read-only path. The check requires a saved preview receipt by the operator account. It reconstructs the page, reruns isolated browser checks and compares the two verdicts. It makes no hosting calls. Linked child events and known completed system recoveries cannot provide an assignment result. Each stage needs exactly one successful assignment. Use the individual **Result and usage** documents to count recoveries separately. [What happened on the first run](../../journal/2026-12-12-breakdown.md).

## Product migration check

Run the [installation audit](../../docs/releases.md) in the trusted operator environment. Keep the original role IDs and save their active configuration revision IDs for recovery. Confirm there is no pending work. Schedule a maintenance window for staging.

1. In the private project, register a credential-free checkout under `/var/lib/darkroom-paperclip/projects/<Paperclip project UUID>` as the primary workspace. Remove remotes containing credentials. Set shared workspace concurrency to serialize, disable per-issue overrides and restrict membership to the team. Keep Darkroom Engineering separate.
2. Use Paperclip's OpenAI connection flow in the target company. Grant only its four agents. ChatGPT sign-in is independent in each company. A saved API key may be ineligible for Codex. A successful provider request is required to prove access.
3. In Paperclip set an active company budget in billed cents per UTC calendar month. Studio uses $50, warning at 80%, hard stop, blocked unpriced calls and a $0.50 reservation per run. A reservation is an estimate. A task can have several runs and a run can exceed the estimate. Included subscription usage can display $0. Watch tokens and the provider's quota separately.
4. Run `python -m deploy.paperclip.cutover --project "$LOCAL_PROJECT_UUID" --connection "$CONNECTION_UUID"`. This reads the checkout's role and skill pins, agent settings and grants. Exit 2 reports configuration gaps. Check the latest PM status separately. An empty list of settings gaps alone cannot certify delivery.
5. For an idle, approved migration only, add `--stage`. It applies the built-in Codex CLI profile with timers and demand off. The Paperclip host needs Bubblewrap. The pinned installer includes [upstream mount ordering fix #23018](https://github.com/paperclipai/paperclip/commit/716610cabbf6566a0176a2e9e3a042fcd6bb029c). The [compatibility patch](compat.py) also backports the [upstream read-only skill mounts](https://github.com/paperclipai/paperclip/blob/aafa46bd5bea80e75f0188c51890b34a55f41436/packages/adapters/codex-local/src/server/execute.ts#L1134-L1141). One local change makes the current grant’s temporary subscription file available read-only inside the sandbox. Its source must be a Paperclip-managed temporary directory for this company and grant. A writable agent symlink never selects the source. Recheck these fixes on upgrade. Monitor subscription renewal because the temporary file is read-only. No custom launcher or billing proxy runs in the request path.
6. Test a read-only task on the selected account. Confirm an actual answer, workspace revision and usage in Runs. Verify project delivery on the intended preview before advertising automatic publication. Restore on-demand wakes for approved roles only. If blocked, stop retries and use Paperclip's configuration history to restore the saved revisions before returning to the previous service. After a partial update check all four roles individually.

Set the local agent API origin to the authenticated loopback server as in [native-install.sh](../host/native-install.sh). Keep the public OAuth base URL intact. The pinned adapter uses a private /tmp and an allowlist proxy on sandbox loopback port 31337. The profile declares its proxy names so Codex passes them to child commands. Paperclip masks plain environment values during inspection, so verify a real task can read its project and update its status.

The host's trusted Vercel client owns the preview preflight. A Codex workspace has no Git push or deployment credentials by default. Staging the adapter alone does not publish local commits or enable the legacy worker's chat commands.
