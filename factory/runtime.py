"""Single supervisor for setup requests and explicitly started project deliveries."""

import argparse
import contextlib
import fcntl
import logging
import os
import signal
import threading
import time
import uuid

from fastapi import HTTPException

from . import access
from .db import connect, initialize, root, write
from .dispatch import tick
from .engine import Engine
from .knowledge import project_store
from .knowledge_delivery import advance_knowledge
from .provision import Provisioner
from .provider_queue import advance_provider_operation
from .recovery import paused, running

logger = logging.getLogger("darkroom.supervisor")


@contextlib.contextmanager
def exclusive(directory):
    with (directory / "supervisor.lock").open("a+b") as fd:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("A supervisor already owns this factory.") from exc
        yield


def claim_setup(db):
    with write(db):
        row = db.execute("""SELECT j.project,p.company FROM setup_jobs j JOIN projects p ON p.id=j.project
                            WHERE p.retired=0 AND j.status='queued' ORDER BY j.updated LIMIT 1""").fetchone()
        if row is None:
            return None
        token = uuid.uuid4().hex
        db.execute(
            "UPDATE setup_jobs SET status='running',lease=?,updated=? WHERE project=?",
            (token, time.time(), row["project"]),
        )
        return row["company"], row["project"], token


def setup_one(db, job, provision, native):
    company, project, token = job
    status, detail = (
        "attention",
        "Setup interrupted. Check the project resources and retry.",
    )
    try:
        bound = provision(db).provision(company, project)
        native(db, company, project)
        if bound["setup_status"] == "ready":
            status, detail = (
                "ready",
                "Project resources and native agent assignments verified.",
            )
        else:
            detail = "Check the resource marked for attention and retry setup."
    except Exception as exc:
        # Exceptions can include a private provider response. Only its class goes to logs.
        logger.warning(
            "Setup for %s requires attention (%s)", project, type(exc).__name__
        )
        detail = "Setup needs operator attention. Check the resource list and Paperclip service grant."
    with write(db):
        db.execute(
            "UPDATE setup_jobs SET status=?,detail=?,lease=NULL,updated=? WHERE project=? AND lease=?",
            (status, detail, time.time(), project, token),
        )
    return status


def mirror_due(db, native):
    """Deliver only changed histories. A native outage never repeats paid work."""
    db.execute("""CREATE TABLE IF NOT EXISTS native_progress(
               run TEXT PRIMARY KEY, event INTEGER NOT NULL DEFAULT 0, next_try REAL NOT NULL DEFAULT 0)""")
    rows = db.execute(
        """SELECT r.id,r.company,r.project,MAX(e.id) latest FROM dr_runs r
            JOIN dr_events e ON e.run_id=r.id JOIN setup_jobs s ON s.project=r.project
            LEFT JOIN native_progress n ON n.run=r.id WHERE s.status='ready' AND COALESCE(n.next_try,0)<=?
            GROUP BY r.id HAVING MAX(e.id)>COALESCE(n.event,0) ORDER BY latest LIMIT 10""",
        (time.time(),),
    ).fetchall()
    for row in rows:
        event, next_try = row["latest"], 0
        try:
            native(db, row["company"], row["project"], row["id"])
        except Exception as exc:
            logger.warning(
                "Native delivery pending for %s (%s)", row["id"], type(exc).__name__
            )
            event, next_try = 0, time.time() + 120
        with write(db):
            db.execute(
                """INSERT INTO native_progress VALUES(?,?,?) ON CONFLICT(run) DO UPDATE
                          SET event=MAX(native_progress.event,excluded.event),next_try=excluded.next_try""",
                (row["id"], event, next_try),
            )


def retire_native_due(db, retire=None):
    db.execute("""CREATE TABLE IF NOT EXISTS native_retirement_retry(
               project TEXT PRIMARY KEY, next_try REAL NOT NULL)""")
    row = db.execute(
        """SELECT p.company,p.id FROM projects p
              JOIN mirrors installed ON installed.project=p.id AND installed.local_key='project'
              LEFT JOIN mirrors archived ON archived.project=p.id AND archived.local_key='retired/project'
              LEFT JOIN native_retirement_retry retries ON retries.project=p.id
              WHERE p.retired=1 AND archived.remote_id IS NULL AND COALESCE(retries.next_try,0)<=?
              ORDER BY p.created LIMIT 1""",
        (time.time(),),
    ).fetchone()
    if row is None:
        return False
    if retire is None:
        from .native_sync import sync_retired_project as retire
    try:
        retire(db, row["company"], row["id"])
    except Exception as exc:
        logger.warning(
            "Native retirement pending for %s (%s)", row["id"], type(exc).__name__
        )
        with write(db):
            db.execute(
                """INSERT INTO native_retirement_retry VALUES(?,?) ON CONFLICT(project)
                          DO UPDATE SET next_try=excluded.next_try""",
                (row["id"], time.time() + 120),
            )
    return True


def cycle(db, provision=None, native_project=None, native_run=None, dispatch=None):
    if paused(db):
        return False
    if native_project is None or native_run is None:
        from .native_sync import sync_project, sync_run

        native_project, native_run = sync_project, sync_run
    eng = Engine(db)
    provider_work = advance_provider_operation(db)
    knowledge_work = advance_knowledge(db)
    job = claim_setup(db)
    if job:
        setup_one(db, job, provision or Provisioner, native_project)
    mirror_due(db, native_run)
    retirement = retire_native_due(db)
    # Apply readiness before the LIMIT, so a blocked project cannot starve a ready one.
    task = db.execute(
        """SELECT r.company,r.project,r.id,r.owner FROM dr_runs r
            JOIN projects p ON p.id=r.project AND p.company=r.company
            JOIN setup_jobs s ON s.project=p.id WHERE p.retired=0 AND s.status='ready'
              AND r.request_key NOT LIKE 'paperclip/%' AND (r.status='queued' OR (r.status='waiting_retry' AND r.retry_at<=?))
            ORDER BY r.updated_at,r.rowid LIMIT 1""",
        (int(time.time()),),
    ).fetchone()
    if task:
        cid, pid, rid, owner = task
        try:
            access.project(db, pid, owner)
        except HTTPException:
            eng.stop(
                cid,
                pid,
                rid,
                owner,
                "The originating member no longer has project access.",
            )
        else:

            def memory(ctx, query):
                # A role reads the shared project context under its own identity.
                return project_store(root(), db, cid, pid, ctx.agent).context(query)

            from .task_dispatch import tick as advance_subtask

            if not advance_subtask(db, cid, pid, rid):
                (dispatch or tick)(db, cid, pid, rid, knowledge=memory)
        mirror_due(db, native_run)
    return bool(job or task or provider_work or knowledge_work or retirement)


def supervise(once=False):
    halt = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: halt.set())
    with running(root()), exclusive(root()), contextlib.closing(connect()) as db:
        initialize()
        engine = Engine(db)
        if not paused(db):
            with write(db):
                db.execute(
                    "UPDATE setup_jobs SET status='queued',lease=NULL WHERE status='running'"
                )
            for prior in engine.interrupted():
                engine.recover_interrupted(
                    prior["company"],
                    prior["project"],
                    prior["id"],
                    "supervisor-recovery",
                )
        server = None
        if os.getenv("DARKROOM_NATIVE_DELIVERY") == "1":
            from .native_delivery import (
                listener,
                receive,
                reconcile_decisions,
                prepare,
                reconcile_costs,
                handoffs,
                PaperclipClient,
            )

            prepare(db)
            next_read = 0
            server = listener()
            if os.getenv("DARKROOM_LAB_RESULTS"):
                from .lab_results import follow
                threading.Thread(target=follow, args=(halt,), name="native-results", daemon=True).start()
        while not halt.is_set():
            if server and receive(server, db):
                continue
            if server and not paused(db) and time.monotonic() >= next_read:
                try:
                    client = PaperclipClient.from_env()
                    reconcile_costs(db, client)
                    reconcile_decisions(db)
                    handoffs(db, client)
                except Exception as exc:
                    logger.warning(
                        "Paperclip reconciliation pending (%s)", type(exc).__name__
                    )
                next_read = time.monotonic() + 5
            worked = cycle(db)
            if once:
                return
            halt.wait(0.15 if worked else 3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    logging.basicConfig(level=logging.INFO)
    supervise(parser.parse_args().once)
