# Private Paperclip runtime

Darkroom keeps the authoritative budget, release evidence, human decisions and execution queue. A server-side supervisor projects companies, private projects, three scoped roles, issues, child dependencies and reviews into upstream [Paperclip v2026.1207.0](https://github.com/paperclipai/paperclip/releases/tag/v2026.1207.0). The native process adapter returns a message directing operators to the Darkroom workflow if independently invoked. It has no model credential. Heartbeat, scheduled work and native assignment wakes are disabled.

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
