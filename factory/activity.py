"""Project chat, delivery artifacts and an inbox derived from real assignments."""

import time

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from . import access
from .db import audit, uid, write
from .engine import Engine
from .identity import actor, db_dependency


class ChatMessage(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
    request_key: str = Field(min_length=1, max_length=160)


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS project_messages(
      id TEXT PRIMARY KEY,project TEXT NOT NULL REFERENCES projects(id),author TEXT NOT NULL REFERENCES people(id),
      request_key TEXT NOT NULL,body TEXT NOT NULL,created REAL NOT NULL,UNIQUE(project,author,request_key))""")
    db.execute("CREATE INDEX IF NOT EXISTS project_message_time ON project_messages(project,created)")


def activity(db, project, actor_id, runs, decisions, meetings):
    pid = project["id"]
    initialize(db)
    chats = [
        dict(r)
        for r in db.execute(
            """SELECT m.id,m.body AS text,p.name AS author,m.created AS created_at FROM project_messages m
        JOIN people p ON p.id=m.author WHERE m.project=? ORDER BY m.created DESC,m.id DESC LIMIT 100""",
            (pid,),
        )
    ]
    artifacts = [
        {
            "id": m["source_id"],
            "title": m["title"],
            "category": "Meeting",
            "url": m["card_url"] or m["source_url"],
            "status": m["status"],
        }
        for m in meetings
        if m.get("card_url") or m.get("source_url")
    ]
    for r in runs:
        evidence = r.get("result") or r.get("candidate") or {}
        for kind, key in (("Preview", "preview_url"), ("Pull request", "pr_url")):
            if evidence.get(key):
                artifacts.append(
                    {
                        "id": r["id"] + "/" + key,
                        "title": r.get("title") or r["request"],
                        "run_id": r["id"],
                        "category": kind,
                        "url": evidence[key],
                        "status": r["status"],
                    }
                )
    inbox = [
        {
            "id": d["id"],
            "title": d["title"],
            "run_id": d["run_id"],
            "category": "Decision",
            "status": d["status"],
        }
        for d in decisions
        if d["status"] == "open"
    ]
    inbox.extend(
        dict(r)
        for r in db.execute(
            """SELECT t.id,t.title,t.run_id,'Subtask' AS category,t.status FROM dr_tasks t JOIN dr_runs r ON r.id=t.run_id WHERE r.project=? AND r.company=? AND
      ((t.assignee=? AND t.status IN ('queued','awaiting_human')) OR (t.reviewer=? AND t.status='awaiting_review'))
      AND r.status NOT IN ('completed','partial','stopped') ORDER BY t.rowid DESC""",
            (pid, project["company"], actor_id, actor_id),
        )
    )
    return {"chats": chats, "artifacts": artifacts, "inbox": inbox}


def register(app, kb, list_runs):
    routes = APIRouter(prefix="/api/projects/{pid}")
    store, session = Depends(db_dependency), Depends(actor)

    @routes.post("/chat")
    def post(pid: str, body: ChatMessage, db=store, user=session):
        text = body.text.strip()
        if not text:
            raise HTTPException(422, "Enter a message.")
        with write(db):
            project = access.project(db, pid, user["id"])
            initialize(db)
            if project["retired"]:
                raise HTTPException(409, "This project has been retired.")
            existing = db.execute(
                "SELECT id,body FROM project_messages WHERE project=? AND author=? AND request_key=?",
                (pid, user["id"], body.request_key),
            ).fetchone()
            if existing:
                if existing["body"] != text:
                    raise HTTPException(409, "Message key already identifies different content.")
                return {"id": existing["id"]}
            mid = uid()
            db.execute(
                "INSERT INTO project_messages VALUES(?,?,?,?,?,?)",
                (mid, pid, user["id"], body.request_key, text, time.time()),
            )
            audit(db, project["company"], pid, user["id"], "chat.posted", mid)
        return {"id": mid}

    @routes.get("/search")
    def search(
        pid: str,
        q: str = Query(min_length=1, max_length=250),
        db=store,
        user=session,
    ):
        project = access.project(db, pid, user["id"])
        query = q.strip().casefold()
        if not query:
            raise HTTPException(422, "Enter a search term.")
        runs = list_runs(db, project)
        decisions = Engine(db).decisions(project["company"], pid, user["id"], pending_only=False)
        data = activity(db, project, user["id"], runs, decisions, kb(db, project, user).meetings())
        rows = [
            {
                "id": r["id"],
                "title": r.get("title") or r["request"],
                "category": "Initiative",
                "run_id": r["id"],
            }
            for r in runs
            if query in ((r.get("title") or "") + " " + r["request"]).casefold()
        ]
        rows.extend(
            {
                "id": d["id"],
                "title": d["title"],
                "category": "Decision",
                "run_id": d["run_id"],
            }
            for d in decisions
            if query in d["title"].casefold()
        )
        rows.extend(
            {"id": m["id"], "title": m["text"][:200], "category": "Chat"}
            for m in db.execute(
                "SELECT id,body AS text FROM project_messages WHERE project=? ORDER BY created DESC,id DESC",
                (pid,),
            )
            if query in m["text"].casefold()
        )
        rows.extend(a for a in data["artifacts"] if query in a["title"].casefold())
        return {"count": len(rows), "results": rows[:50]}

    app.include_router(routes)
