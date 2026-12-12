# Private Paperclip runtime

The base installation projects records into [Paperclip v2026.1207.0](https://github.com/paperclipai/paperclip/releases/tag/v2026.1207.0). The [hosted overlay](../host/native-install.sh) uses native assignments, personal sessions and organization membership. Follow the [host instructions](../host/README.md) and [board guide](../../docs/paperclip.md) for that mode. The following bootstrap notes describe the base service before the overlay.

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

## Codex Lab

Use the [pilot plan](../../planning/native-codex.md) and [configuration](pilot.json) on the pinned release. The [staging command](pilot.py) is a manual installer for the instance operator. It uses Paperclip for secrets, lifecycle holds, environments, skill assignments and company records. It has no scheduler or task executor. Run one installer at a time on the dedicated host. Before staging, the instance operator must enable isolated workspaces in Paperclip. The installer reads that switch and refuses to change it. Deploy the [engineering image](image/README.md), all four managed [role guides](../../roles/AGENTS.md) and their [development](lab.md), [design](design-lab.md) and [PM and review](review-lab.md) supplements. The previous [Node bootstrap](sandbox-setup.sh) is available for explicit rollback with `--stock`.

```sh
sudo bash -c 'cd /opt/darkroom/current && set -a && . /etc/darkroom/paperclip/supervisor.env && .venv/bin/python -m deploy.paperclip.pilot --stage'
```

1. The first pass installs the official provider if absent, creates Codex Lab and a private project and imports the two Vercel skills. It stops with `awaiting_credentials` until both entries exist. A plugin reporting healthy only confirms registration. Check the installed package release separately from the manifest version.
2. Switch to **Codex Lab → Company settings → Secrets**. Create company secrets named exactly `EXE_SANDBOX_API_KEY` and `EXE_SANDBOX_SSH_KEY`. Use a [short-lived token](https://exe.dev/docs/https-api) restricted to the sandbox tag and dedicated SSH access registered for those machines. The token grants only VM lifecycle commands. SSH is a separate trust boundary. A token tag cannot restrict an account-wide SSH key. Use an isolated sandbox account if necessary. Keep both credentials out of shell history, project settings and chats.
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

The existing worker can publish native Codex Lab receipts. Set `DARKROOM_LAB_RESULTS=COMPANY_UUID/PROJECT_UUID` in a worker service drop-in using the two IDs verified by the pilot installer. Reload systemd and restart the idle worker. Removing this setting and restarting stops the publisher. It reads the latest 100 company run headers every 20 seconds and checks finished runs for the two lab identities in the designated private project. It writes one native document per task. It never starts an agent. Locked or user-edited documents are left alone. A restart rescans the window and retries missing previews. A task outside this window can be reconciled explicitly using the same project-bound publisher.

Studio uses the existing native delivery supervisor and the project ledger. Provisioning or rechecking a managed Studio project adds its designer. Deploy the role guide and browser service code together with the worker. The browser socket must be available to the worker. Browser isolation, the pinned image and company access checks remain required. The container's preview command uses the Playwright Python image with a Python executable on PATH. A custom slim image without that entry point needs an equivalent Python alias.

## A bounded native delivery check

Use [the operator trial](trial.py) only for the approved TIP-2 synthetic example in an idle private lab. The environment must provide the same supervisor, browser and Vercel configuration as the worker. Use the host operator account with access to the pinned gVisor browser. No agent receives these service credentials.

```sh
python -m deploy.paperclip.audit --lab
python -m deploy.paperclip.trial --lab "$LAB_COMPANY_UUID" --project "$LAB_PROJECT_UUID"
```

Check the IDs first. This command can spend subscription quota and publish the allowed sample on a public staging URL. It expects a dedicated, already configured Vercel project with a matching scope marker, no Git trigger and no access changes. On a fresh project Vercel can promote the first upload even with a staging request. The trial now refuses to create the first deployment. For an existing, identical preview it verifies the bytes again. For a new preview it requires an established production target, then checks that it stayed unchanged. The check does not provision new hosting.

Paperclip owns each issue, Codex run, assigned skill, VM lease and saved answer. The command locks this exercise on the host, temporarily suppresses interactive wakes and runs one stage at a time. The offline sandbox cannot call Paperclip to request the next stage. A trusted operator command validates the saved evidence and dispatches the next issue. The reviewer gives a verdict in a separate native task. No one impersonates that agent in Paperclip's execution policy. This is a fixture-specific check, without a general scheduler or automatic Studio rollout.

A rejected or duplicate run stops the command. Inspect the task tree before retrying. A normal exit restores the original interactive settings. After a host interruption inspect open runs and restore disabled demand switches on idle roles. Keep timers off. The five results must match the saved descriptions, agent IDs, issue IDs and revision. Missing evidence requires investigation. Never delete history to repeat a paid step.

## Product migration check

In the trusted Studio operator environment run `python -m deploy.paperclip.cutover --project "$LOCAL_PROJECT_UUID"` after the [installation audit](../../docs/releases.md). It reads the existing product binding, Git role files, native assignments, policy, OpenAI grants and sandbox credential ownership. Exit 2 lists unmet migration conditions. It performs no activation. The current adapter lacks a per-task reservation hook and the lab trial cannot prove a product deployment. Those two gaps are always reported in this release. A monthly Paperclip budget alone cannot enforce the worker's per-task ceiling.

An isolated workspace needs a company-owned lifecycle token and SSH identity limited to the indicated project tag. An environment appearing in the instance list does not confer permission to use its secrets. Keep the current product adapter until the controls and the end-to-end product check are available.
