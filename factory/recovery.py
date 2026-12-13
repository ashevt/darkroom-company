"""Offline, verified, private snapshots of the local factory control plane."""

import contextlib
import fcntl
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path


class RecoveryError(ValueError):
    pass


def _table(db, name):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def paused(db):
    return _table(db, "dr_restore") and bool(
        db.execute("SELECT 1 FROM dr_restore WHERE resumed IS NULL LIMIT 1").fetchone()
    )


@contextlib.contextmanager
def _lock(root, mode):
    with (Path(root) / ".factory-maintenance.lock").open("a+b") as handle:
        try:
            fcntl.flock(handle, mode | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RecoveryError("Stop the application and its workers before offline maintenance.") from exc
        yield


def running(root):
    """Application and worker lifespans hold a shared lock while serving this directory."""
    return _lock(root, fcntl.LOCK_SH)


def _hex_digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def _copy_db(source, target, *, remove_sessions=False):
    with (
        contextlib.closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src,
        contextlib.closing(sqlite3.connect(target)) as dst,
    ):
        src.backup(dst)
        dst.execute("PRAGMA journal_mode=DELETE")
        if remove_sessions:
            dst.execute("PRAGMA secure_delete=ON")
            with dst:
                for tab in ("sessions", "oauth_states", "board_routes", "board_joins", "tickets"):
                    if _table(dst, tab):
                        dst.execute(f"DELETE FROM {tab}")
            dst.execute("VACUUM")
        if dst.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise RecoveryError("SQLite integrity check failed.")
    target.chmod(0o600)


def _copy_tree(source, target):
    """Only our local knowledge and bare Git trees belong in the checkpoint."""
    if source.is_symlink() or not source.is_dir():
        raise RecoveryError("Expected a local data directory without symlinks.")
    target.mkdir(mode=0o700)
    for child in source.iterdir():
        dest = target / child.name
        if child.is_symlink():
            raise RecoveryError(f"Symlink in checkpoint inputs: {child.name}")
        if child.is_dir():
            _copy_tree(child, dest)
        elif not child.is_file():
            raise RecoveryError("Special files cannot be included in a checkpoint.")
        elif child.name.endswith(("-wal", "-shm", "-journal", ".lock")):
            continue
        elif child.suffix == ".sqlite3":
            _copy_db(child, dest)
        else:
            shutil.copyfile(child, dest)
            dest.chmod(0o600)


def _files(root):
    results = {}
    for child in root.rglob("*"):
        if child.is_symlink():
            raise RecoveryError("Checkpoint contains a symlink.")
        if child.is_file():
            rel = child.relative_to(root).as_posix()
            if rel != "manifest.json":
                results[rel] = _hex_digest(child)
        elif not child.is_dir():
            raise RecoveryError("Checkpoint includes a special file.")
    return results


def _verify_git(root):
    for directory in root.rglob("*.git"):
        if not directory.is_dir():
            continue
        checked = subprocess.run(
            [
                "git",
                "-c",
                "core.hooksPath=/dev/null",
                "--git-dir",
                str(directory),
                "fsck",
                "--strict",
                "--no-reflogs",
            ],
            check=False,
            capture_output=True,
            timeout=90,
        )
        if checked.returncode:
            raise RecoveryError(
                "Git history failed verification in " + directory.relative_to(root).as_posix()
            )


def verify(snapshot):
    root = Path(snapshot).resolve(strict=True)
    if (root / "manifest.json").is_symlink():
        raise RecoveryError("Manifest must be a regular file.")
    manifest = json.loads((root / "manifest.json").read_text())
    if manifest.get("format") != 1 or not isinstance(manifest.get("files"), dict):
        raise RecoveryError("Unknown checkpoint format.")
    if _files(root) != manifest["files"] or "factory.sqlite3" not in manifest["files"]:
        raise RecoveryError("Checkpoint files do not match their recorded digests.")
    for name in manifest["files"]:
        if name != "factory.sqlite3" and not name.startswith(("knowledge/", "product-git/")):
            raise RecoveryError("Unexpected checkpoint content.")
    for database in root.rglob("*.sqlite3"):
        with contextlib.closing(
            sqlite3.connect(database.as_uri() + "?mode=ro&immutable=1", uri=True)
        ) as db:
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise RecoveryError("Checkpoint SQLite verification failed.")
    _verify_git(root)
    return manifest


def _separate(source, target):
    if target == source or source in target.parents or target in source.parents:
        raise RecoveryError(
            "The checkpoint, live state and restore destination must be separate directories."
        )


@contextlib.contextmanager
def _new_directory(destination):
    if destination.exists() or destination.is_symlink():
        raise RecoveryError("Choose a new destination directory.")
    temp = Path(tempfile.mkdtemp(prefix=".darkroom-checkpoint-", dir=destination.parent))
    try:
        yield temp
        if destination.exists() or destination.is_symlink():
            raise RecoveryError("Destination appeared during checkpoint creation.")
        os.rename(temp, destination)
    finally:
        if temp.exists():
            shutil.rmtree(temp)


def backup(data_root, destination, product_git=None):
    source, dest = Path(data_root).resolve(strict=True), Path(destination).absolute()
    _separate(source, dest.resolve())
    database = source / "factory.sqlite3"
    if database.is_symlink() or not database.is_file():
        raise RecoveryError("Factory database not found.")
    with _lock(source, fcntl.LOCK_EX), _new_directory(dest) as temp:
        _copy_db(database, temp / "factory.sqlite3", remove_sessions=True)
        if (source / "knowledge").exists():
            _copy_tree(source / "knowledge", temp / "knowledge")
        if product_git:
            repo = Path(product_git)
            if not repo.is_absolute() or repo.is_symlink() or not repo.is_dir():
                raise RecoveryError("Expected the absolute local product Git directory.")
            _separate(repo.resolve(), dest.resolve())
            if repo.resolve() == source or repo.resolve() in source.parents:
                raise RecoveryError("Local Git root must contain only factory product repositories.")
            git_target = temp / "product-git"
            git_target.mkdir(mode=0o700)
            for entry in repo.iterdir():
                if entry.name.endswith(".git.lock") and entry.is_file() and not entry.is_symlink():
                    continue
                if not entry.name.endswith(".git") or not (entry / "darkroom-project-id").is_file():
                    raise RecoveryError("Unrecognized content in the local product Git root.")
                _copy_tree(entry, git_target / entry.name)
        manifest = {"format": 1, "created_at": int(time.time()), "files": _files(temp)}
        (temp / "manifest.json").write_text(json.dumps(manifest, sort_keys=True))
        (temp / "manifest.json").chmod(0o600)
        verify(temp)
    return manifest


def restore(snapshot, destination):
    snapshot = Path(snapshot).resolve(strict=True)
    dest = Path(destination).absolute()
    _separate(snapshot, dest.resolve())
    manifest = verify(snapshot)
    with _new_directory(dest) as temp:
        for name in manifest["files"]:
            source, target = snapshot / name, temp / name
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            shutil.copyfile(source, target)
            target.chmod(0o600)
            if _hex_digest(target) != manifest["files"][name]:
                raise RecoveryError("A checkpoint file changed during restore.")
        with contextlib.closing(sqlite3.connect(temp / "factory.sqlite3")) as db:
            with db:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS dr_restore (id INTEGER PRIMARY KEY, snapshot TEXT, captured INTEGER, restored INTEGER, resumed INTEGER, evidence TEXT)"
                )
                db.execute(
                    "INSERT INTO dr_restore(snapshot,captured,restored) VALUES(?,?,?)",
                    (_hex_digest(snapshot / "manifest.json"), manifest["created_at"], int(time.time())),
                )
            return status(db)


def status(db):
    """No provider calls. IDs are for offline comparison with provider receipts."""
    checks = {
        "model_calls": (
            "dr_calls",
            "SELECT company,project,run_id,request_key FROM dr_calls WHERE state='reserved'",
        ),
        "deployments": (
            "provision_releases",
            "SELECT company,project,revision,target FROM provision_releases WHERE attempted=1 AND deployment IS NULL",
        ),
        "provider_operations": (
            "provision_jobs",
            "SELECT company,project,op FROM provision_jobs WHERE result IS NULL",
        ),
    }
    pending = {}
    for key, (table, query) in checks.items():
        pending[key] = []
        if _table(db, table):
            rows = db.execute(query)
            fields = [col[0] for col in rows.description]
            pending[key] = [dict(zip(fields, row, strict=True)) for row in rows]
    restored = None
    if _table(db, "dr_restore"):
        row = db.execute(
            "SELECT snapshot,captured,restored,resumed,evidence FROM dr_restore ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if row:
            restored = dict(
                zip(("snapshot_sha256", "captured_at", "restored_at", "resumed_at", "reconciliation"), row, strict=True)
            )
    return {"paused": paused(db), "checkpoint": restored, "unconfirmed": pending}


def resume(data_root, evidence, source_retired):
    """Explicit operator promotion after retiring the previous writer and reconciling through now."""
    root = Path(data_root).resolve(strict=True)
    if not source_retired or not isinstance(evidence, str) or not evidence.strip():
        raise RecoveryError(
            "Confirm the old writer is retired and record the provider reconciliation reference."
        )
    with (
        _lock(root, fcntl.LOCK_EX),
        contextlib.closing(
            sqlite3.connect((root / "factory.sqlite3").as_uri() + "?mode=rw", uri=True)
        ) as db,
    ):
        db.execute("BEGIN IMMEDIATE")
        record = status(db)
        if not record["paused"]:
            raise RecoveryError("This database is not awaiting restore reconciliation.")
        if any(record["unconfirmed"].values()):
            raise RecoveryError(
                "Provider effects still lack receipts; keep this restore isolated and paused."
            )
        db.execute(
            "UPDATE dr_restore SET resumed=?,evidence=? WHERE resumed IS NULL",
            (int(time.time()), evidence.strip()),
        )
        db.commit()
        return status(db)


def reconcile_deployments(data_root, vercel=None):
    """Bind proven provider deployments in a paused copy. Never create or promote a release."""
    from .provision import Provisioner, _digest

    root = Path(data_root).resolve(strict=True)
    with (
        _lock(root, fcntl.LOCK_EX),
        contextlib.closing(
            sqlite3.connect((root / "factory.sqlite3").as_uri() + "?mode=rw", uri=True)
        ) as db,
    ):
        if not paused(db):
            raise RecoveryError("Inspect a paused recovery copy before reconciling deployments.")
        provider = Provisioner(db, vercel=vercel)
        for item in status(db)["unconfirmed"]["deployments"]:
            company, project, revision, target = (
                item[k] for k in ("company", "project", "revision", "target")
            )
            op = _digest([company, project, revision, target])
            host = provider._resource(company, project, "hosting")
            discovered = provider.vercel.find_deployment(host, op, target)
            if not discovered:
                continue
            identity = discovered["id"]
            # The verifier binds project, operation, revision and environment to the provider's record.
            receipt = provider._observe(host, revision, target, op, identity)
            if receipt["deployment_id"] != identity:
                raise RecoveryError("Provider returned a conflicting deployment identity.")
            with db:
                db.execute(
                    "UPDATE provision_releases SET deployment=? WHERE company=? AND project=? AND revision=? AND target=? AND deployment IS NULL",
                    (identity, company, project, revision, target),
                )
                db.execute(
                    "UPDATE provision_jobs SET result=?,until_at=0 WHERE company=? AND project=? AND op=? AND result IS NULL",
                    (json.dumps({"deployment_id": identity}), company, project, "deploy-" + op),
                )
        return status(db)
