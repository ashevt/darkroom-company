"""Private founder drafts have no scheduler entry until explicitly launched."""

import sqlite3
import time
from types import SimpleNamespace
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import access
from .db import uid
from .engine import Engine
from .identity import actor, db_dependency
from .ledger import PILOT_CAP, atomic, dollars, units

Database = Annotated[sqlite3.Connection, Depends(db_dependency)]
Member = Annotated[dict, Depends(actor)]


def _schema(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS dr_drafts(
       id TEXT PRIMARY KEY, company TEXT NOT NULL, project TEXT NOT NULL, owner TEXT NOT NULL,
       request_key TEXT NOT NULL, request TEXT NOT NULL, title TEXT NOT NULL, cap INTEGER NOT NULL,
       created INTEGER NOT NULL, UNIQUE(company,project,owner,request_key))""")


def _view(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "request": row["request"],
        "created_at": row["created"],
        "run_limit_usd": dollars(row["cap"]),
    }


def drafts(conn, project, owner):
    _schema(conn)
    Engine(conn)
    return [
        _view(row)
        for row in conn.execute(
            """SELECT d.* FROM dr_drafts d WHERE d.project=? AND d.owner=?
        AND NOT EXISTS(SELECT 1 FROM dr_runs r WHERE r.project=d.project AND r.company=d.company AND r.owner=d.owner AND r.request_key='draft-'||d.id)
        ORDER BY d.created DESC,d.rowid DESC""",
            (project, owner),
        )
    ]


class Draft(BaseModel):
    request_key: str = Field(min_length=1, max_length=160)
    request: str = Field(min_length=1, max_length=24000)
    title: str = Field(default="", max_length=180)
    run_limit_usd: str = Field(default="1.00", max_length=16)


def register_drafts(app, start_run):
    routes = APIRouter(prefix="/api/projects/{pid}/drafts")

    @routes.get("")
    def list_drafts(pid: str, conn: Database, user: Member):
        access.project(conn, pid, user["id"])
        return drafts(conn, pid, user["id"])

    @routes.post("")
    def save(pid: str, body: Draft, conn: Database, user: Member):
        with atomic(conn):
            p = access.project(conn, pid, user["id"])
            if p["retired"]:
                raise HTTPException(409, "This project was retired.")
            cap = units(body.run_limit_usd)
            request = body.request.strip()
            title = body.title.strip() or request[:90]
            if not request or cap > PILOT_CAP:
                raise HTTPException(422, "Enter a request within the factory budget.")
            _schema(conn)
            conn.execute(
                "INSERT OR IGNORE INTO dr_drafts VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    uid(),
                    p["company"],
                    pid,
                    user["id"],
                    body.request_key,
                    request,
                    title,
                    cap,
                    int(time.time()),
                ),
            )
            row = conn.execute(
                "SELECT * FROM dr_drafts WHERE company=? AND project=? AND owner=? AND request_key=?",
                (p["company"], pid, user["id"], body.request_key),
            ).fetchone()
            if (row["request"], row["title"], row["cap"]) != (request, title, cap):
                raise HTTPException(409, "This request key already names another draft.")
            return _view(row)

    @routes.post("/{did}/launch")
    def launch(pid: str, did: str, conn: Database, user: Member):
        p = access.project(conn, pid, user["id"])
        _schema(conn)
        row = conn.execute(
            "SELECT * FROM dr_drafts WHERE id=? AND company=? AND project=? AND owner=?",
            (did, p["company"], pid, user["id"]),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Draft not found.")
        # The ordinary manual launch owns its transaction and durable idempotency key.
        return start_run(
            conn,
            p,
            user,
            SimpleNamespace(
                request_key="draft-" + did,
                request=row["request"],
                title=row["title"],
                run_limit_usd=dollars(row["cap"]),
                previous_run=None,
            ),
        )

    app.include_router(routes)
