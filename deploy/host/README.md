# Dedicated exe.dev host

The private hosted pilot serves Paperclip on port 8000 through nginx. The board on 3100 and the deployment health check on 8100 listen on loopback. Paperclip owns email and password registration, sessions and company roles. The worker holds provider and board credentials.

## Native board overlay

The base rollout below installs standalone mode on a fresh VM. For the hosted pilot, [native-install.sh](native-install.sh) assumes a bootstrapped operator, a private HTTPS host and nginx. Review the hostname before installing. Apply the overlay as root from the installed release. Keep direct access to both upstream ports closed. Only grant host access to trusted collaborators. With native sign-up enabled anyone admitted to the private host can create an account. An account alone has no company membership. Verify the [access procedure](../../docs/paperclip.md) after each upgrade.

Back up the bootstrap credentials and both databases securely. Confirm the original operator can log in before switching a previously bridged board. If additional users have bridge-generated passwords, arrange native password recovery for them before cutover. Do not recreate users, reuse the operator password or assume a new account owns earlier work.

Deploy [the host configuration](paperclip.nginx) with the release. Its version-specific invitation rule waits for native invitation data in Paperclip 2026.1207.0. The [disposable browser test](../../tests/invitation_smoke.py) covers registration, sign-out, returning members and a delayed invitation. Remove the rule when the upstream UI handles that case correctly.

## Before rollout

Use the dedicated `darkroom`-tagged exe.dev token with VM list and SSH permissions and an explicitly allocated, dedicated **linux/amd64** shared VM. The optional creation path needs the `new` permission as well. A token that can list VMs does not prove that a new disk or network transfer is included. If allocating a VM, first verify the remaining subscription pool, storage and egress allowance. The installer does not change an existing VM's visibility or billing plan.

Export the deployment credentials into the calling process from the operator's secret store. Only the standalone reference portal uses `DARKROOM_GOOGLE_CLIENT_ID` and `DARKROOM_GOOGLE_CLIENT_SECRET` for Google login. An initial private deployment may omit both and use a one-time operator ticket. The supervisor uses `OPENAI_API_KEY`, `VERCEL_TOKEN`, `DARKROOM_VERCEL_TEAM_ID`, `DARKROOM_GITHUB_TOKEN` and `DARKROOM_GITHUB_OWNER` as applicable. To allocate a database, supply the documented grant/binding for that team. Scope provider tokens to the selected account and projects. For that standalone login register the Google redirect URI `https://<portal-origin>/auth/callback`. Use `--origin` if the portal has a custom HTTPS origin. The SSH API credential stays on the operator's machine. If a product genuinely needs its own exe.dev worker, use a separate project-scoped `DARKROOM_EXE_WORKER_TOKEN` and matching `DARKROOM_EXE_WORKER_GRANTS`. The broadly privileged host rollout token cannot be reused for this purpose. The optional production Supabase binding and per-role model/reasoning settings travel only in the supervisor's encrypted configuration. To use project-specific OpenAI keys, install the `DARKROOM_MODEL_GRANTS_FILE` and referenced environment fields as a worker-only systemd drop-in. Keep that configuration in the operator backup.

## Roll out a committed release

From the repository root, run:

```sh
python3 deploy/host/rollout.py --vm darkroom-factory --revision HEAD
```

To allocate a default shared VM after confirming included capacity, add `--create-with-verified-included-quota`. Any existing VM must be dedicated to this control plane. The default release installs the portal, the supervisor, Paperclip and static verification. Dynamic browser journeys report unavailable. With separately verified disk and compute headroom, add `--with-isolated-browser` to install Docker and gVisor, build the pinned image, and verify the isolated runtime. It checks port ownership and never resizes the VM. An operator changes external sharing in exe.dev if invited users also need access to a private VM.

The client checks the immutable revision, obtains a short-lived public encryption certificate from the selected host, and seals the source archive and allowlisted environment fields using CMS with RSA-OAEP and AES‑256‑GCM. exe.dev command payloads contain encrypted chunks. The private decryption key lives only in a root-private temporary directory on the VM. The installer verifies the archive digest and starts a release-specific systemd job. Readiness checks cover the API, the private Paperclip credential and the delivery supervisor. The activation step verifies the actual worker lock, records a receipt for the exact encrypted upload, and restores the prior application, Python environment and service permissions if readiness fails. The host journal and persistent state remain available for diagnosis.

Keep `/etc/darkroom`, `/var/lib/darkroom`, `/var/lib/darkroom-worker` and `/var/lib/darkroom-paperclip` across upgrades. A new host starts with an empty factory. Use the factory's verified backup/restore procedure for a migration, and grant the initial operator via `factory.operator`. To operate the CLI on the host, use the deployed Python environment as the worker with the same data directory and shared-data mode as the system service.

In isolated mode the worker requires darkroom-browser.socket. Only the worker can connect. The per-request service holds the Docker grant and uses the installed image digest, fixed flags and a bounded input. Keep the worker out of the Docker group. After a rollout verify that /api/health on the Factory service returns dynamic_browser true. Use --with-isolated-browser on subsequent upgrades to retain this capability.
