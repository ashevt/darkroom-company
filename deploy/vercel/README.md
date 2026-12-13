# Product hosting

The supervisor binds one product repository, one Vercel project and one product database per company/project pair. Model workers receive project snapshots and typed operations. They have no direct provider credentials. The current delivery profile publishes UTF-8 static applications from `public/`. Only factory-owned code can run the storage installer.

## Runtime grants

- Configure [product repository credentials](../../docs/github_products.md) on the supervisor. Each created repository has a deterministic name and project marker. A personal-account owner can bind an explicitly allocated empty private repository.
- Bind `VERCEL_TOKEN` and `VERCEL_TEAM_ID` with project, environment, deployment and store-connection access for the selected team. One store connects to one product. A Vercel plan grants capacity separately from the API grant.
- Reuse an existing store by binding `DARKROOM_SUPABASE_BINDINGS` to JSON of the form `{"COMPANY":{"PROJECT":"exact-existing-store-name"}}`. Alternatively, give that specific project an installation grant through `DARKROOM_SUPABASE_FREE_GRANTS`, for example `{"COMPANY":{"PROJECT":{"installation_id":"icfg_…","product_id":"iap_…","max_monthly_cents":0}}}`. Supply the Supabase integration's own identifiers from Marketplace. The zero-dollar path only runs when Vercel reports the Supabase installation as free, with matching vendor plan and no required payment method. Omitting a resource plan can inherit Pro pricing. A paid tier needs a separate owner purchasing decision. If a creation response is lost, reconcile the resource in Vercel and configure its exact name before retrying.
- For an approved synthetic pilot only, set `DARKROOM_LOCAL_GIT_PILOT=COMPANY/PROJECT` and an absolute private `DARKROOM_PRODUCT_REPO_ROOT`. The UI will expose a local Git comparison and the pending GitHub grant. To operate with separate service UIDs, provision the data directory with a dedicated shared group, setgid and umask 007, then set `DARKROOM_SHARED_DATA=1`. New bare repositories inherit this group. Copy existing repositories under an operator maintenance window with the same ownership and group permissions before switching to split services.

## Product accounts and storage

The generated template includes `/account/` for Google sign-in, repeat visits and private file uploads. Open the product's dedicated Supabase Auth settings and register its Google client and Google redirect URI. Add the exact preview return URL ending in `/account/` to the product redirect allowlist. A factory membership and a product identity have different permission scopes.

The owner's product-data operation verifies the Supabase project reference against the public URL in the exact linked Vercel store, checks whether Google is enabled, and installs the factory's version-controlled SQL. The runtime can use `SUPABASE_ACCESS_TOKEN` for the bound project or the integration's PostgreSQL URL plus the optional Python driver in `requirements-db.txt`. On networks without direct database access, a trusted Vercel staging build runs the same SQL and verifies the result. Only a static, nonsecret receipt is published. A staged schema operation has a deterministic identity, so retries inspect the same build. Set `DARKROOM_SCHEMA_BUILD=0` to disable this path.

Storage is limited to five MB per file in a private `user-documents` bucket. The owner user ID is the first path component. A restrictive SQL policy enforces isolation even if another permissive policy is present. Developers cannot edit the trusted storage contract, role instructions or account client. The rest of a product runs on its own browser origin and should be reviewed with the same trust as any shipped frontend.

For TLS verification the checked-in Supabase Root 2021 CA has SHA-256 fingerprint `807025AD50D4ED219D2C9C7D299C004F824EB00CF7F65AFEF607D07B72E6CAFA`, and expires in April 2031. [Supabase published root certificate](https://supabase-downloads.s3.amazonaws.com/prod/ssl/prod-ca-2021.crt)

## Acceptance, release and recovery

The staging URL must serve the exact Git revision before reviewer/PM acceptance. A production release requires a separate, revision-specific owner grant. Products with accounts also require a separate store supplied through `DARKROOM_SUPABASE_PRODUCTION_BINDINGS` using the same company/project mapping and a valid production Google return URL. A production receipt is recorded after a stable Vercel alias serves the approved revision. Restoring a revision requires a new owner decision, its previous production receipt and a compatible storage contract. Restored control-plane backups pause mutations until reconciled.

Run the ordinary Python suite offline. For real PostgreSQL isolation coverage, install the optional driver and set `DARKROOM_TEST_PG_BIN` to the directory with `initdb` and `pg_ctl`. The test starts an ephemeral socket-only cluster and checks two users and an anonymous session, including the presence of a broadly permissive legacy policy.

## Optional dedicated compute

The default delivery runtime scopes the provider role, repository, memory, budget and static execution to the project. To reserve an extra exe.dev VM, configure `DARKROOM_EXE_WORKER_GRANTS` with a per-company/project object. An existing machine requires its immutable `provider_id` and `account`. The deterministic name is `darkroom-worker-<first 16 scope-hash characters>` and the tag is `darkroom-<full scope hash>`. Creation needs an explicit `included_create: true` grant and `existing_pool` naming a reserved pool, or `personal_shared: true` for verified Personal shared placement. The supervisor never requests standalone pricing, increases capacity or creates a pool. Disk and outbound traffic may still incur charges beyond the subscription allowance.

An explicit project retirement may revoke its static worker grant and pause its own tagged VM. The supervisor compares the provider account, immutable VM ID, VM name and project tag immediately before dispatch and on confirmation. A lost response stays pending until inventory proves that this VM stopped. The database and persistent disks remain allocated. [exe.dev pools and placement](https://exe.dev/docs/pools.md) · [Metered disk and bandwidth](https://exe.dev/docs/billing/usage.md)
