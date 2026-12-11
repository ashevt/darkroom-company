"""The trusted supervisor archives visible outcomes and publishes approved knowledge views."""

import contextlib
import json
import sqlite3
import time

from .db import root
from .knowledge import KnowledgeError, identifier, project_store
from .ledger import atomic
from .recovery import paused

ACTOR = "knowledge-publisher"


def _memory_of_result(db, row):
    result = json.loads(row["result"])
    parts = ["Initiative " + row["id"] + " reached " + row["status"] + "."]
    for key, label in (
        ("observed", "Observed"),
        ("reason", "Reason"),
        ("resume_when", "Resume when"),
        ("limitations", "Limits"),
        ("revision", "Product revision"),
        ("preview_url", "Preview"),
        ("estimated_usd", "Estimated cost in USD"),
    ):
        value = result.get(key)
        if isinstance(value, (str, int, float)) and str(value).strip():
            parts.append(label + " — " + str(value)[:2200])
    kb = project_store(root(), db, row["company"], row["project"], ACTOR)
    return kb.capture(
        "Delivery result — " + (row["title"] or row["id"])[:120],
        "\n\n".join(parts),
        source_id="delivered-" + row["id"],
        kind="delivery_result",
        initiative_id=row["id"],
        provenance="Project initiative " + row["id"],
    )


def _archive_one(db):
    db.execute("""CREATE TABLE IF NOT EXISTS knowledge_result_archive(
        run_id TEXT PRIMARY KEY, captured INTEGER NOT NULL, retry_at REAL NOT NULL)""")
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dr_runs'").fetchone():
        return False
    row = db.execute(
        """SELECT r.id,r.result,r.status,r.company,r.project,i.title FROM dr_runs r
          JOIN projects p ON p.id=r.project AND p.company=r.company LEFT JOIN run_index i ON i.id=r.id
          LEFT JOIN knowledge_result_archive a ON a.run_id=r.id WHERE r.status IN ('completed','partial','stopped')
          AND r.result IS NOT NULL AND p.retired=0 AND (a.run_id IS NULL OR (a.captured=0 AND a.retry_at<=?))
          ORDER BY r.updated_at LIMIT 1""",
        (time.time(),),
    ).fetchone()
    if not row:
        return False
    try:
        _memory_of_result(db, row)
        captured = 1
    except (KnowledgeError, OSError, sqlite3.OperationalError):
        captured = 0
    with atomic(db):
        db.execute(
            """INSERT INTO knowledge_result_archive VALUES(?,?,?)
                 ON CONFLICT(run_id) DO UPDATE SET captured=excluded.captured,retry_at=excluded.retry_at""",
            (row["id"], captured, time.time() + 120),
        )
    return True


def advance_knowledge(db):
    """Process at most one already-authorized repository write plus one project result.

    The private outbox and source receipt share a SQLite transaction on the product's own disk.
    The API never needs a GitHub installation grant. Flock serializes competing deliveries,
    and a retried publication reconciles the same review branch and immutable snapshot.
    """
    if paused(db):
        return False
    archived = _archive_one(db)
    projects = db.execute(
        "SELECT company,id FROM projects WHERE retired=0 ORDER BY company,id"
    ).fetchall()
    for p in projects:
        company, project = identifier(p["company"]), identifier(p["id"])
        directory = root() / "knowledge" / company / project
        database = directory / "receipts.sqlite3"
        if not database.is_file() or any(
            path.is_symlink()
            for path in (directory.parent.parent, directory.parent, directory, database)
        ):
            continue
        try:
            with contextlib.closing(
                sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)
            ) as check:
                due = check.execute(
                    "SELECT 1 FROM publication_work WHERE next_try<=? AND failures<4 LIMIT 1",
                    (time.time(),),
                ).fetchone()
        except (sqlite3.Error, OSError):
            # Older captures acquire their outbox when opened. A broken project must
            # not prevent publication or dispatch in other companies.
            due = True
        if due:
            try:
                if project_store(root(), db, company, project, ACTOR, supervisor=True).deliver_next():
                    return True
            except (KnowledgeError, OSError, sqlite3.Error):
                # Other companies may still have valid bindings. Individual captures stay durable.
                continue
    return archived
