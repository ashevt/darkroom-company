# Fieldbook account acceptance

Run these checks against an isolated local instance of the sample product. They create throwaway users with random passwords. No access to a company database, personal subscription or Google account is needed. The private product and its SQL stay in their own repository.

1. Start an empty local Supabase development stack with email signups, auto-confirmation, PostgREST and a Google provider configured for a redirect test. Disable email delivery. Test-only OAuth settings are enough for the redirect boundary. The browser stops before visiting Google. Use the product origin `http://127.0.0.1:3180/` and its exact local callback settings.
2. Inspect and apply the product's `apps/fieldbook/database/001-fieldbook-journals.sql` twice to this disposable database. Refresh the PostgREST schema cache if necessary. The table is keyed by `user_id` and stores hikes as JSONB. There should be three own-row policies. Authenticated users can read, insert and update their own row. They cannot delete the row or change ownership.
3. Export `NEXT_PUBLIC_SUPABASE_URL` (for example `http://127.0.0.1:54321`) and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` from the local stack. Never substitute an administrative key. Build the sample with the same values and start the production build on port 3180.
4. From the factory checkout with development dependencies and Chromium installed, run the commands below. Destroy the disposable stack when finished.

```sh
python examples/fieldbook/probe.py
python examples/fieldbook/browser.py
```

**FB-03.** The browser checks the provider, same-origin redirect, PKCE method and Supabase's Google redirect response. A real Google consent, provider callback and session recovery still require a configured live product and human account.

**FB-04.** The API probe checks anonymous denial, owner reads and writes, foreign inserts, hidden reads, foreign updates and attempted ownership changes. The browser loads real local Supabase email sessions for A and B. A imports two hikes and reloads, B sees an empty journal, and A signs in again and deletes one hike. No hike data should be copied to the guest journal.

Paperclip personal subscription selection is a separate [billing exercise](../../docs/applications.md). Passing this product test supplies no evidence about which connection paid for development.
