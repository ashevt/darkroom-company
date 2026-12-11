"""Durable, owner-authorized provider work. Only the supervisor performs network I/O."""

import contextlib
import json
import re
import time
import uuid

from . import recovery
from .db import audit, write
from .product_providers import ProvisionError
from .provision import Provisioner

KINDS = {"product-data", "release", "restore-release", "release-worker"}
OPEN = "'queued','running','reconciling'"


def _table(db):
    db.execute("""CREATE TABLE IF NOT EXISTS provider_operations (
        id TEXT PRIMARY KEY, company TEXT NOT NULL, project TEXT NOT NULL, kind TEXT NOT NULL,
        request_key TEXT NOT NULL, actor TEXT NOT NULL, revision TEXT NOT NULL, reason TEXT NOT NULL,
        status TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL, next_attempt REAL NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0, lease TEXT, expires REAL NOT NULL DEFAULT 0, result TEXT,
        UNIQUE(company,project,kind,request_key))""")


def _summary(row):
    if not row:
        return None
    data = {
        key: row[key]
        for key in (
            "id",
            "kind",
            "request_key",
            "actor",
            "revision",
            "reason",
            "status",
            "created",
            "updated",
            "next_attempt",
            "attempts",
        )
    }
    data["result"] = json.loads(row["result"]) if row["result"] else None
    return data


def released_operations(db, cid, pid):
    _table(db)
    rows = db.execute(
        "SELECT * FROM provider_operations WHERE company=? AND project=? ORDER BY created DESC,rowid DESC LIMIT 50",
        (cid, pid),
    )
    return [_summary(row) for row in rows]


def _owner(db, cid, pid, actor, *, retired=False):
    return bool(
        db.execute(
            """SELECT 1 FROM projects p JOIN company_members m ON m.company=p.company
        WHERE p.company=? AND p.id=? AND p.retired=? AND m.user_id=? AND m.role='owner'""",
            (cid, pid, int(retired), actor),
        ).fetchone()
    )


def _resource(db, cid, pid, kind):
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='provision_bindings'"
    ).fetchone():
        return {}
    row = db.execute(
        "SELECT data FROM provision_bindings WHERE company=? AND project=? AND kind=?",
        (cid, pid, kind),
    ).fetchone()
    return json.loads(row[0]) if row else {}


def enqueue(db, cid, pid, actor, kind, request_key, reason, revision=""):
    if kind not in KINDS or not isinstance(request_key, str) or not 1 <= len(request_key.strip()) <= 160:
        raise ProvisionError("Invalid provider operation or request key.", code=422)
    if kind in ("release", "restore-release") and not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ProvisionError("A complete product revision is required.", code=422)
    if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 3000:
        raise ProvisionError("Supply the reason for the operation.", code=422)
    _table(db)
    with contextlib.nullcontext() if db.in_transaction else write(db):
        if recovery.paused(db):
            raise ProvisionError("Provider operations are paused during recovery.", code=409)
        if not _owner(db, cid, pid, actor, retired=kind == "release-worker"):
            raise ProvisionError("Active project ownership is required.", code=403)
        key = (cid, pid, kind, request_key)
        previous = db.execute(
            "SELECT * FROM provider_operations WHERE company=? AND project=? AND kind=? AND request_key=?",
            key,
        ).fetchone()
        if previous:
            if (actor, revision, reason) != (
                previous["actor"],
                previous["revision"],
                previous["reason"],
            ):
                raise ProvisionError("This request key identifies a different action.", code=409)
            return _summary(previous)
        if kind == "release" and _resource(db, cid, pid, "accepted").get("revision") != revision:
            raise ProvisionError("This revision has no current product acceptance.", code=409)
        if kind == "restore-release":
            db.execute(
                "INSERT OR IGNORE INTO restore_grants VALUES(?,?,?,?,?)",
                (pid, request_key, revision, actor, reason),
            )
            grant = db.execute(
                "SELECT revision,actor,reason FROM restore_grants WHERE project=? AND request_key=?",
                (pid, request_key),
            ).fetchone()
            if tuple(grant) != (revision, actor, reason):
                raise ProvisionError("The restoration authority does not match.", code=409)
        if kind == "release":
            db.execute(
                "INSERT OR IGNORE INTO release_grants(project,revision,actor,reason) VALUES(?,?,?,?)",
                (pid, revision, actor, reason),
            )
        operation = uuid.uuid4().hex
        now = time.time()
        db.execute(
            """INSERT INTO provider_operations(id,company,project,kind,request_key,actor,revision,reason,status,created,updated,next_attempt)
                      VALUES(?,?,?,?,?,?,?,?,'queued',?,?,?)""",
            (
                operation,
                cid,
                pid,
                kind,
                request_key,
                actor,
                revision,
                reason,
                now,
                now,
                now,
            ),
        )
        audit(db, cid, pid, actor, "provider." + kind + ".authorized", operation)
        return _summary(db.execute("SELECT * FROM provider_operations WHERE id=?", (operation,)).fetchone())


def request_worker_retirement(db, cid, pid, actor, request_key, reason):
    """Run inside the same transaction as native retirement and stopping project jobs."""
    job = enqueue(db, cid, pid, actor, "release-worker", request_key, reason)
    if job["status"] != "queued":
        return job
    vm = _resource(db, cid, pid, "worker_vm")
    storage = _resource(db, cid, pid, "supabase")
    if vm or storage or _resource(db, cid, pid, "worker_runtime"):
        evidence = {
            "status": "pending",
            "worker": {
                "provider": "exe.dev" if vm else "factory",
                "id": vm.get("id"),
                "status": "awaiting_confirmation",
                "may_incur_charges": bool(vm),
            },
            "database": {
                "status": "retained",
                "id": storage.get("id"),
                "may_incur_charges": bool(storage.get("id")),
            },
            "detail": "Awaiting confirmation of the authorized worker release. Persistent resources are retained.",
        }
        db.execute(
            """INSERT INTO provision_bindings VALUES(?,?,?,?) ON CONFLICT(company,project,kind) DO UPDATE SET data=excluded.data""",
            (cid, pid, "retirement", json.dumps(evidence)),
        )
    return job


def _claim(db, now):
    token = uuid.uuid4().hex
    with write(db):
        if recovery.paused(db):
            return None
        job = db.execute(
            f"""SELECT q.* FROM provider_operations q WHERE (
            (q.status IN ('queued','reconciling') AND q.next_attempt<=?)
            OR (q.status='running' AND q.expires<=?))
            AND NOT EXISTS (SELECT 1 FROM provider_operations prior WHERE prior.company=q.company
              AND prior.project=q.project AND prior.rowid<q.rowid AND prior.status IN ({OPEN}))
            ORDER BY q.next_attempt,q.rowid LIMIT 1""",
            (now, now),
        ).fetchone()
        if not job:
            return None
        db.execute(
            """UPDATE provider_operations SET status='running',updated=?,lease=?,expires=?,attempts=attempts+1 WHERE id=?""",
            (now, token, now + 600, job["id"]),
        )
        return dict(job), token


def _finish(db, job, token, status, result, now, delay=0):
    # Lease fencing prevents a superseded supervisor from replacing a newer observation.
    with write(db):
        claimed = db.execute(
            """UPDATE provider_operations SET status=?,updated=?,next_attempt=?,lease=NULL,expires=0,result=?
                  WHERE id=? AND lease=?""",
            (status, now, now + delay, json.dumps(result), job["id"], token),
        ).rowcount
        if claimed and status not in ("queued", "running", "reconciling"):
            audit(
                db,
                job["company"],
                job["project"],
                job["actor"],
                "provider." + job["kind"] + "." + status,
                job["id"],
            )


def advance_provider_operation(db, *, provisioner=None, now=None):
    """Advance one queued operation. Expired leases reuse the original provider operation."""
    now = time.time() if now is None else now
    _table(db)
    claimed = _claim(db, now)
    if not claimed:
        return False
    job, token = claimed
    cid, pid = job["company"], job["project"]
    if not _owner(db, cid, pid, job["actor"], retired=job["kind"] == "release-worker"):
        _finish(
            db,
            job,
            token,
            "canceled",
            {"detail": "Authorization was removed or the project was retired."},
            now,
        )
        return True
    try:
        service = provisioner or Provisioner(db)
        revision = job["revision"]
        if job["kind"] == "product-data":
            result = service.configure_product_data(cid, pid)
        elif job["kind"] == "release-worker":
            result = service.release_worker(cid, pid)
        elif job["kind"] == "release":
            result = service.release(
                cid,
                pid,
                revision,
                authorized_revision=revision,
                release_owner=job["actor"],
            )
        else:
            result = service.restore_release(
                cid,
                pid,
                revision,
                authorized_revision=revision,
                release_owner=job["actor"],
                request_id=job["request_key"],
            )
        state = result.get("status")
        if state == "ready":
            status, delay = "complete", 0
        elif state in ("building", "unreachable", "queued", "pending") and job["attempts"] < 40:
            status, delay = "reconciling", 15
        else:
            status, delay = "attention", 0
    except ProvisionError as exc:
        retryable = exc.code in (408, 429, 502, 503, 504)
        status, delay = (
            ("reconciling", min(180, 15 * (job["attempts"] + 1)))
            if retryable and job["attempts"] < 5
            else ("attention", 0)
        )
        result = {"detail": str(exc), "provider": exc.provider, "http": exc.code}
    except Exception:
        # Provider/runtime exceptions may contain credentials. Never persist or render them.
        status, delay = "attention", 0
        result = {
            "detail": "Supervisor could not confirm the operation. Inspect its scoped provider receipt."
        }
    _finish(db, job, token, status, result, now, delay)
    return True
