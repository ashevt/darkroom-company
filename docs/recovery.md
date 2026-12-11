# Operator access and offline recovery

The host operator can grant an account factory administration access and issue its first link. Set `DARKROOM_DATA` to the live state directory and `DARKROOM_ORIGIN` to the public HTTPS origin. Use a private destination filename that does not exist. The link expires after 15 minutes and works once. A later ticket replaces the earlier one.

```sh
python -m factory.operator setup-ticket founder@example.org --output /private/owner-link
```

`login-ticket` accepts existing members and operators. Use the deployment's private delivery channel for the file. A tester who signs into a product preview has a separate product identity.

## Checkpoint

The service and every worker holding the factory state must use `recovery.running(data_root)` for their lifespans or start under the maintenance lock. For example, a deployment can launch `python -m factory.operator serve-lock -- <service command>`. Stop all writers and finish in-flight service shutdown before taking a checkpoint. The backup command rejects a live maintenance lock. The checkpoint parent directory must already exist and be private.

```sh
python -m factory.operator backup /private/checkpoints/factory-01
python -m factory.operator verify /private/checkpoints/factory-01
```

The checkpoint covers `factory.sqlite3`, Git-backed project knowledge, its receipt databases, and the product repositories in `DARKROOM_PRODUCT_REPO_ROOT` when configured. SQLite's backup API includes committed WAL data. Checksums, SQLite integrity checks and Git object verification run before publication. The checkpoint excludes active login sessions, OAuth flows and one-time links. Keep the checkpoint in operator-only storage. Its membership data and project records remain confidential. Protect archived copies with encryption and retention controls appropriate for the deployment.

GitHub, Paperclip, Supabase, model-provider and Vercel records remain with their providers. Back up provider-owned stores separately. Preserve the host's runtime environment in your secret manager. It is required to recover the same provider bindings.

## Restore drill

Restore to a new, private directory. A restore leaves live data and existing deployments untouched. The restored database starts with provider dispatch paused. Keep the recovery environment isolated from production provider credentials while testing.

```sh
python -m factory.operator restore /private/checkpoints/factory-01 /private/recovery/drill-01
DARKROOM_DATA=/private/recovery/drill-01 python -m factory.operator recovery-status
```

For the local Git pilot, point `DARKROOM_PRODUCT_REPO_ROOT` at the restored `product-git` directory. The restore report lists uncertain calls, deployments and provider operations. Verify membership from two projects, accepted decisions, receipts, project knowledge, commit links and a cross-project access rejection. Use a fresh sign-in.

A drill normally ends with dispatch paused. To promote a recovery copy, retire the original writer, check external activity from checkpoint time through the present, reconcile outstanding operations against provider receipts and update the corresponding bindings using trusted provider results. A lost receipt remains outstanding until its outcome is known. An operator can run `python -m factory.operator reconcile-deployments` against the paused directory with read access to Vercel. It looks up each uncertain operation, verifies its project, revision and environment, and binds matching receipts. Missing records remain pending. After verification, record an incident or reconciliation reference. Promotion rejects any remaining unconfirmed records.

```sh
DARKROOM_DATA=/private/recovery/drill-01 python -m factory.operator recovery-resume --source-retired --evidence incident-123/provider-reconciliation
```

The automated restore exercise uses synthetic company data and real SQLite and Git storage. See `tests/test_engine_recovery.py` for clauses DR-5.9 and DR-4.2.
