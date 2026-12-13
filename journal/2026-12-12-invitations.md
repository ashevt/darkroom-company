# When host access loses a company invitation

The [later switch to native email and password](2026-12-12-native-passwords.md) retired this recovery page. The delayed invitation check remains in the hosted proxy.

A visitor reached the host, signed in with Google and saw an instruction to open a Paperclip invitation as raw JSON. The company had an active invitation and no join request. The host access email points to the home page. Only a native link carries the token that identifies the company and the role. The callback had a verified person but no usable destination. An absent request in Paperclip is expected at that point.

## Reproduce the missing path

The new [example](../specs/native.feature) first failed when the callback returned 403. It now opens a narrow recovery page. A verified visitor can paste the original invitation for ten minutes. An opaque browser cookie refers to a one-use record on the server. Until Paperclip validates a human invitation, there is no new account or board session. The stored continuation expires, is consumed atomically and is excluded from backups. A retry after a typing error is allowed.

The existing path still goes directly to Paperclip. We kept the stock invitation, roles and membership logic. A link can be accepted as soon as it opens. Never infer a company from an email address, the last active organization or a single outstanding invite.

## Test the order of responses

A second defect surfaced with a disposable authenticated Paperclip 2026.1207.0 installation. An already loaded session could start acceptance while the invitation data was still undefined. The UI displayed “Invite not found” alongside a valid invitation. The [host rule](../deploy/host/paperclip.nginx) adds the missing data check for one specific upstream asset. It leaves the packaged server and database unchanged. Remove the rule when the upstream release guards its effect.

The [Chromium rehearsal](../tests/invitation_smoke.py) holds back the invitation response until the session loads. It exercises real native registration and verifies zero companies before acceptance, one Viewer membership afterwards and rejection of the consumed link. The Google identity in this rehearsal is synthetic. Run it on the disposable server with the [acceptance checks](../planning/acceptance.md). A deployed health check should never spend a teammate’s invitation.

## Product accounts are independent

The [Fieldbook experiment](2026-12-12-isolated-git.md) now has a dedicated hosted Supabase database. We applied the reviewed migration, then used temporary email sessions to check the policies through PostgREST and a protected build in Chromium. The first account imported 6.5 km and signed out. A guest and the second account saw no private hikes. The original account signed back in, deleted one hike and saw 2.5 km after reload. All test accounts were removed. A real Google consent and return to this preview still require a configured OAuth client.
