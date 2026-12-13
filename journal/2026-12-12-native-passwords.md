# Let Paperclip own the board session

The hosted pilot originally required a verified Google identity in addition to a Paperclip session. After a hosting login dropped an invitation path, we added a [temporary way to resume](2026-12-12-invitations.md). Switching the board to email and password meant we could remove that entire step.

## What changed

The private host still controls HTTPS access. The proxy now sends the authentication routes and all invitations directly to Paperclip. The initial operator keeps the original identity, memberships, credentials and history. Paperclip sets its own cookies. The team download checks the native profile. The internal factory listener only responds to health checks. The standalone reference portal and Google login for separate products are independent.

Before switching, we checked that the original operator could sign in and see both existing organizations. There were no other mapped accounts that would need password recovery. We retained previous database records and rollback material. The live cutover used a proxy reload and restarted only the internal health service. No company, role, invitation or running agent needed to change.

The decision to accept native registration depends on keeping the host private. Registration does not verify ownership of the email address. Company access comes from the native invitation. Review the role before sharing a link, since the board may accept it as soon as an authenticated visitor opens it.

## How we verified it

- The [offline cases](../specs/native.feature) prove the internal listener cannot start a login, exchange a ticket or serve company data in hosted mode.
- The [native Chromium test](../tests/invitation_smoke.py) starts with a clean profile and a disposable Paperclip instance. It submits the invitation form, checks the Viewer role, signs out and signs in with the same account. A different account cannot reuse the consumed invitation, even though a summary of the invitation may remain visible. A human cannot claim an agent-only invitation. A second invitation exercises the slow-response fix.
- The deployed proxy returned the native sign-in form at mobile and desktop widths from fresh browser contexts inside the host. An independent session against the deployed proxy verified the operator's existing memberships, authenticated team download and sign-out. The host's external access gate still rejected an unauthenticated request.
- The production exercise did not consume a collaborator's invitation. That person's first successful login through the external host is separate evidence.

For operating instructions see [the board guide](../docs/paperclip.md#share-a-workspace).
