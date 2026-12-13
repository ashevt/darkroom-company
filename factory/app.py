"""Darkroom's operator and project APIs. Each operation resolves membership server-side."""

import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import access, activity, recovery
from .browser_preflight import status as browser_status
from .db import audit, initialize, root, uid, write
from .draft_routes import drafts, register_drafts
from .engine import Engine, WorkflowError
from .growth import Catalog
from .growth_routes import register_growth
from .identity import actor, db_dependency, email_address, invited_person, routes
from .knowledge import KnowledgeError, accepted_clause, project_store
from .product_providers import ProvisionError
from .project_routes import routes as project_routes
from .provider_queue import released_operations
from .provision import Provisioner


@asynccontextmanager
async def lifespan(app):
    with recovery.running(root()):
        initialize()
        yield


app = FastAPI(
    title="Darkroom Factory",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.include_router(routes)
static = Path(__file__).parent / "static"


@app.middleware("http")
async def response_policy(req: Request, call_next):
    # An older service override may still carry BOARD_OWNER during upgrades.
    if (os.getenv("DARKROOM_NATIVE_BOARD") == "1" or os.getenv("DARKROOM_BOARD_OWNER")) and req.url.path != "/api/health":
        return JSONResponse({"detail": "Not found"}, status_code=404)
    if req.headers.get("content-length", "").isdigit() and int(req.headers["content-length"]) > 2_000_000:
        return JSONResponse({"detail": "Request exceeds the two megabyte limit."}, status_code=413)
    result = await call_next(req)
    result.headers["X-Content-Type-Options"] = "nosniff"
    result.headers["Referrer-Policy"] = "same-origin"
    result.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"
    )
    if req.url.path.startswith(("/api/", "/auth/")):
        result.headers["Cache-Control"] = "no-store"
    return result


@app.exception_handler(WorkflowError)
async def workflow_error(req, err):
    return JSONResponse({"detail": str(err)[:400]}, status_code=409)


@app.exception_handler(ProvisionError)
async def provider_error(req, err):
    return JSONResponse({"detail": str(err)[:400], "provider": err.provider}, status_code=409)


@app.exception_handler(ValueError)
async def invalid(req, err):
    return JSONResponse({"detail": "Invalid input for this operation."}, status_code=400)


@app.exception_handler(PermissionError)
async def denied(req, err):
    return JSONResponse({"detail": "Access to this item is restricted."}, status_code=403)


@app.exception_handler(FileNotFoundError)
async def missing(req, err):
    return JSONResponse({"detail": "Item not found in this project."}, status_code=404)


class Named(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    request_key: Optional[str] = Field(default=None, min_length=1, max_length=160)


class Initiative(BaseModel):
    previous_run: str | None = Field(default=None, min_length=1, max_length=100)
    title: str = Field(default="", max_length=180)
    request: str = Field(min_length=1, max_length=24000)
    request_key: Optional[str] = Field(default=None, min_length=1, max_length=160)
    run_limit_usd: str = Field(default="1.00", max_length=16)


class Routine(Named):
    reviewer_id: str | None = "Reviewer"
    request: str = Field(default="", max_length=24000)


class RoutineReviewer(BaseModel):
    reviewer_id: str | None


class Invite(BaseModel):
    email: str = Field(max_length=254)


class Answer(BaseModel):
    option: str = Field(min_length=1, max_length=120)
    revision: str | int | None = None
    answer_key: str | None = Field(default=None, max_length=160)
    comment: str = Field(default="", max_length=5000)


def title(value):
    name = value.strip()
    if not name:
        raise HTTPException(422, "A name is required.")
    return name


def scoped(pid, db, user, owner=False):
    return access.project(db, pid, user["id"], owner)


def live_project(p):
    if p["retired"]:
        raise HTTPException(409, "This project has been retired.")


@app.get("/api/health")
def health(db=Depends(db_dependency)):
    db.execute("SELECT id FROM projects LIMIT 1").fetchone()
    return {
        "status": "ok",
        "dynamic_browser": browser_status()["status"] == "verified",
    }


@app.get("/api/companies")
def companies(db=Depends(db_dependency), user=Depends(actor)):
    return {"companies": access.accessible_companies(db, user["id"])}


@app.post("/api/companies")
def add_company(body: Named, db=Depends(db_dependency), user=Depends(actor)):
    if not user["operator"]:
        raise HTTPException(403, "Factory owner access is required.")
    return access.add_company(db, user["id"], title(body.name), body.request_key or uid())


@app.get("/api/companies/{cid}/projects")
def projects(cid: str, db=Depends(db_dependency), user=Depends(actor)):
    return {"projects": access.projects(db, cid, user["id"])}


@app.post("/api/companies/{cid}/projects")
def add_project(cid: str, body: Named, db=Depends(db_dependency), user=Depends(actor)):
    return access.add_project(db, cid, user["id"], title(body.name), body.request_key or uid())


@app.post("/api/companies/{cid}/invitations")
def invite_company(cid: str, body: Invite, db=Depends(db_dependency), user=Depends(actor)):
    with write(db):
        if access.company(db, cid, user["id"])["role"] != "owner":
            raise HTTPException(403, "Company owner access is required.")
        person = invited_person(db, email_address(body.email))
        db.execute(
            "INSERT OR IGNORE INTO company_members VALUES(?,?,'member')",
            (cid, person["id"]),
        )
        audit(db, cid, None, user["id"], "company.membership.granted", person["id"])
    return {"id": person["id"], "email": person["email"], "role": "company member"}


@app.delete("/api/companies/{cid}/members/{person}")
def revoke_company(cid: str, person: str, db=Depends(db_dependency), user=Depends(actor)):
    with write(db):
        if access.company(db, cid, user["id"])["role"] != "owner":
            raise HTTPException(403, "Company owner access is required.")
        removed = db.execute(
            "DELETE FROM company_members WHERE company=? AND user_id=? AND role='member'",
            (cid, person),
        )
        if not removed.rowcount:
            raise HTTPException(404, "No revocable company membership found.")
        db.execute("""DELETE FROM project_members WHERE user_id=? AND project IN
                      (SELECT id FROM projects WHERE company=?)""",(person,cid))
        audit(db, cid, None, user["id"], "company.membership.revoked", person)
    return {"revoked": True}


@app.post("/api/projects/{pid}/invitations")
def invite(pid: str, body: Invite, db=Depends(db_dependency), user=Depends(actor)):
    return access.invite(db, pid, user["id"], body.email)


@app.delete("/api/projects/{pid}/members/{person}")
def revoke(pid: str, person: str, db=Depends(db_dependency), user=Depends(actor)):
    with write(db):
        p = scoped(pid, db, user, True)
        current = access.project(db, pid, person)
        if current["role"] == "owner":
            raise HTTPException(403, "A company owner retains ownership of its projects.")
        db.execute("DELETE FROM project_members WHERE project=? AND user_id=?", (pid, person))
        db.execute("INSERT OR IGNORE INTO project_exclusions VALUES(?,?)", (pid, person))
        audit(db, p["company"], pid, user["id"], "membership.revoked", person)
    return {"revoked": True}


def resource_status(db, p):
    provider = Provisioner(db).status(p["company"], p["id"])
    rows = provider.get("resources", {})
    resources = (
        [
            dict(info if isinstance(info, dict) else {"items": info}, key=k, name=k)
            for k, info in rows.items()
        ]
        if isinstance(rows, dict)
        else rows
    )
    setup = db.execute("SELECT status,detail FROM setup_jobs WHERE project=?", (p["id"],)).fetchone()
    return resources, dict(setup) if setup else {"status": "pending", "detail": ""}


def kb(db, p, user):
    return project_store(
        root(),
        db,
        p["company"],
        p["id"],
        user["id"],
        member_ids=[r["id"] for r in access.roster(db, p["id"])],
    )


@app.exception_handler(KnowledgeError)
async def invalid_knowledge(req, err):
    return JSONResponse({"detail": str(err)}, status_code=err.status)


def list_runs(db, p):
    eng = Engine(db)
    runs = eng.runs(p["company"], p["id"])
    extra = {
        r["id"]: dict(r)
        for r in db.execute(
            "SELECT id,title,routine,reviewer FROM run_index WHERE project=?",
            (p["id"],),
        )
    }
    return [dict(r, **{k: v for k, v in extra.get(r["id"], {}).items() if k != "id"}) for r in runs]


@app.get("/api/projects/{pid}/workspace")
def workspace(pid: str, db=Depends(db_dependency), user=Depends(actor)):
    p = scoped(pid, db, user)
    cid = p["company"]
    eng = Engine(db)
    resources, setup = resource_status(db, p)
    catalog = Catalog(db, cid, pid)
    routines = [
        dict(r)
        for r in db.execute(
            "SELECT id,name,reviewer AS reviewer_id,prompt AS request FROM routine_config WHERE project=? ORDER BY name",
            (pid,),
        )
    ]
    runs = list_runs(db, p)
    knowledge = kb(db, p, user)
    decisions = knowledge.with_citations(eng.decisions(cid, pid, user["id"], pending_only=False))
    notes = knowledge.meetings()
    return {
        "activity": activity.activity(db, p, user["id"], runs, decisions, notes),
        "company": access.company(db, cid, user["id"]),
        "project": p,
        "agents": access.agent_roster(db, pid) + catalog.roster(),
        "departments": catalog.departments(),
        "role_proposals": catalog.proposals(),
        "initiatives": runs,
        "decisions": decisions,
        "resources": resources,
        "provider_operations": released_operations(db, cid, pid),
        "setup": setup,
        "budget": eng.budget(cid, pid),
        "members": access.roster(db, pid),
        "company_members": [dict(row) for row in db.execute(
            """SELECT p.id,p.email FROM people p JOIN company_members m ON p.id=m.user_id
               WHERE m.company=? AND m.role='member' ORDER BY p.email""",(cid,)
        )] if p["role"]=="owner" else [],
        "routines": routines,
        "drafts": drafts(db, pid, user["id"]),
        "knowledge": notes,
    }


@app.post("/api/projects/{pid}/provision")
def retry_setup(pid: str, db=Depends(db_dependency), user=Depends(actor)):
    with write(db):
        p = scoped(pid, db, user, True)
        live_project(p)
        db.execute(
            """INSERT INTO setup_jobs(project,updated) VALUES(?,?) ON CONFLICT(project) DO UPDATE SET
                     status='queued',detail='',updated=excluded.updated WHERE setup_jobs.status!='running'""",
            (pid, time.time()),
        )
    return {"status": "queued"}


def start_run(db, p, user, body, routine=None):
    live_project(p)
    eng = Engine(db)
    key = body.request_key or uid()
    with write(db):
        live_project(scoped(p["id"], db, user))
        detail = eng.start(
            p["company"],
            p["id"],
            user["id"],
            key,
            title(body.request),
            run_limit_usd=body.run_limit_usd,
            previous_run=body.previous_run,
        )
        reviewer = (routine["reviewer"] if routine else "") or project_reviewer(db, p["id"], "Reviewer")
        db.execute(
            "INSERT OR IGNORE INTO run_index VALUES(?,?,?,?,?,?,?)",
            (
                detail["id"],
                p["company"],
                p["id"],
                body.title.strip() or body.request[:90],
                routine["id"] if routine else None,
                reviewer,
                time.time(),
            ),
        )
    return dict(detail, title=body.title or body.request[:90], reviewer=reviewer)


@app.post("/api/projects/{pid}/initiatives")
def create_run(pid: str, body: Initiative, db=Depends(db_dependency), user=Depends(actor)):
    return start_run(db, scoped(pid, db, user), user, body)


@app.get("/api/projects/{pid}/initiatives/{rid}")
def initiative(pid: str, rid: str, db=Depends(db_dependency), user=Depends(actor)):
    p = scoped(pid, db, user)
    result = Engine(db).get(p["company"], pid, rid)
    row = db.execute(
        "SELECT title,reviewer,routine FROM run_index WHERE id=? AND project=?",
        (rid, pid),
    ).fetchone()
    knowledge = kb(db, p, user)
    return {
        **result,
        **(dict(row) if row else {}),
        "decisions": knowledge.with_citations(result["decisions"]),
        "knowledge": knowledge.for_initiative(rid),
    }


@app.post("/api/projects/{pid}/initiatives/{rid}/stop")
def stop(pid: str, rid: str, db=Depends(db_dependency), user=Depends(actor)):
    p = scoped(pid, db, user)
    return Engine(db).stop(p["company"], pid, rid, user["id"])


def decide(db, p, user, rid, did, body):
    eng = Engine(db)
    current = eng.get(p["company"], p["id"], rid)
    decision = next((d for d in current["decisions"] if d["id"] == did), None)
    if decision is None:
        raise HTTPException(404, "Decision not found.")
    if (
        body.revision is not None
        and "revision" in decision
        and str(body.revision) != str(decision["revision"])
    ):
        raise HTTPException(409, "This decision has been revised. Reload the current choice.")
    return eng.answer(
        p["company"],
        p["id"],
        rid,
        did,
        user["id"],
        body.option,
        body.answer_key or did + ":" + body.option,
        body.comment,
    )


@app.post("/api/projects/{pid}/initiatives/{rid}/decisions/{did}/answer")
def answer(
    pid: str,
    rid: str,
    did: str,
    body: Answer,
    db=Depends(db_dependency),
    user=Depends(actor),
):
    return decide(db, scoped(pid, db, user), user, rid, did, body)


@app.post("/api/projects/{pid}/decisions/{did}/answer")
def answer_in_project(pid: str, did: str, body: Answer, db=Depends(db_dependency), user=Depends(actor)):
    p = scoped(pid, db, user)
    eng = Engine(db)
    for r in eng.runs(p["company"], pid):
        detail = eng.get(p["company"], pid, r["id"])
        if any(d["id"] == did for d in detail["decisions"]):
            return decide(db, p, user, r["id"], did, body)
    raise HTTPException(404, "Decision not found.")


def project_reviewer(db, pid, rid):
    for agent in access.agent_roster(db, pid):
        if agent["role"] == "Reviewer" and rid in (agent["id"], "Reviewer", ""):
            return agent["id"]
    raise HTTPException(422, "Choose a reviewer installed in this project.")


@app.post("/api/projects/{pid}/routines")
def add_routine(pid: str, body: Routine, db=Depends(db_dependency), user=Depends(actor)):
    p = scoped(pid, db, user, True)
    live_project(p)
    reviewer = project_reviewer(db, pid, body.reviewer_id) if body.reviewer_id else ""
    key = body.request_key or uid()
    with write(db):
        db.execute(
            "INSERT OR IGNORE INTO routine_config(id,project,name,reviewer,request_key,prompt) VALUES(?,?,?,?,?,?)",
            (uid(), pid, title(body.name), reviewer, key, body.request.strip()),
        )
        row = db.execute(
            "SELECT id,name,reviewer AS reviewer_id,prompt AS request FROM routine_config WHERE project=? AND request_key=?",
            (pid, key),
        ).fetchone()
    return dict(row)


@app.patch("/api/projects/{pid}/routines/{routine_id}")
def edit_routine(
    pid: str,
    routine_id: str,
    body: RoutineReviewer,
    db=Depends(db_dependency),
    user=Depends(actor),
):
    with write(db):
        scoped(pid, db, user, True)
        reviewer = project_reviewer(db, pid, body.reviewer_id) if body.reviewer_id else ""
        if not db.execute(
            "UPDATE routine_config SET reviewer=? WHERE id=? AND project=?",
            (reviewer, routine_id, pid),
        ).rowcount:
            raise HTTPException(404, "Routine not found.")
    return {"id": routine_id, "reviewer_id": reviewer}


@app.post("/api/projects/{pid}/routines/{routine_id}/run")
def run_routine(
    pid: str,
    routine_id: str,
    body: dict,
    db=Depends(db_dependency),
    user=Depends(actor),
):
    p = scoped(pid, db, user)
    row = db.execute("SELECT * FROM routine_config WHERE project=? AND id=?", (pid, routine_id)).fetchone()
    if row is None:
        raise HTTPException(404, "Routine not found.")
    data = Initiative(
        title=row["name"],
        request=body.get("request") or row["prompt"] or row["name"],
        request_key=body.get("request_key"),
    )
    return start_run(db, p, user, data, row)


@app.post("/api/knowledge/meetings")
def unscoped_meeting(user=Depends(actor)):
    raise HTTPException(409, "Choose the destination company and project before saving the transcript.")


@app.post("/api/projects/{pid}/initiatives/{rid}/decisions/{did}/sources")
def cite_source(pid: str, rid: str, did: str, body: dict, db=Depends(db_dependency), user=Depends(actor)):
    project = scoped(pid, db, user)
    live_project(project)
    run = Engine(db).get(project["company"], pid, rid)
    if not any(d["id"] == did for d in run["decisions"]):
        raise HTTPException(404, "Decision not found.")
    return kb(db, project, user).cite(did, body.get("source_id"), body.get("revision"))


@app.get(
    "/api/projects/{pid}/knowledge/clauses/{did}/{revision}/{clause}", response_class=PlainTextResponse
)
def cited_clause(
    pid: str, did: str, revision: str, clause: str, db=Depends(db_dependency), user=Depends(actor)
):
    project = scoped(pid, db, user)
    return accepted_clause(db, project["company"], pid, did, revision, clause)


@app.get("/api/projects/{pid}/knowledge/meetings")
def meetings(pid: str, db=Depends(db_dependency), user=Depends(actor)):
    return kb(db, scoped(pid, db, user), user).meetings()


@app.post("/api/projects/{pid}/knowledge/meetings")
def intake(pid: str, body: dict, db=Depends(db_dependency), user=Depends(actor)):
    p = scoped(pid, db, user)
    live_project(p)
    if body.get("initiative_id") is not None:
        Engine(db)
        rid = body["initiative_id"]
        if (
            not isinstance(rid, str)
            or not db.execute(
                "SELECT 1 FROM dr_runs WHERE company=? AND project=? AND id=?",
                (p["company"], pid, rid),
            ).fetchone()
        ):
            raise HTTPException(404, "Initiative not found in this project.")
    allowed = {
        "initiative_id",
        "title",
        "text",
        "source_id",
        "version",
        "previous",
        "provenance",
        "meeting_date",
        "readers",
        "approved_summary",
        "conclusions",
    }
    if not all(isinstance(body.get(k), str) and body[k].strip() for k in ("title", "text")):
        raise HTTPException(422, "Provide a meeting title and transcript.")
    return kb(db, p, user).capture(**{k: v for k, v in body.items() if k in allowed})


@app.get("/api/projects/{pid}/knowledge/meetings/{source_id}")
def meeting_card(pid: str, source_id: str, db=Depends(db_dependency), user=Depends(actor)):
    return kb(db, scoped(pid, db, user), user).meeting(source_id)


@app.post("/api/projects/{pid}/knowledge/meetings/{source_id}/refresh")
def refresh_meeting(pid: str, source_id: str, db=Depends(db_dependency), user=Depends(actor)):
    project = scoped(pid, db, user)
    live_project(project)
    return kb(db, project, user).refresh(source_id)


@app.get("/api/projects/{pid}/knowledge/context")
def knowledge_context(pid: str, q: str, limit: int = 4, db=Depends(db_dependency), user=Depends(actor)):
    return kb(db, scoped(pid, db, user), user).context(q, limit)


@app.get(
    "/api/projects/{pid}/knowledge/files/{commit}/{path:path}",
    response_class=PlainTextResponse,
)
def read_knowledge(pid: str, commit: str, path: str, db=Depends(db_dependency), user=Depends(actor)):
    return kb(db, scoped(pid, db, user), user).read_file(commit, path)


@app.get(
    "/api/projects/{pid}/knowledge/sources/{sid}/{revision}",
    response_class=PlainTextResponse,
)
def read_source(pid: str, sid: str, revision: str, db=Depends(db_dependency), user=Depends(actor)):
    return kb(db, scoped(pid, db, user), user).source(sid, revision)


@app.get("/")
def index():
    return FileResponse(static / "index.html")


activity.register(app, kb, list_runs)
app.include_router(project_routes)
register_drafts(app, start_run)
register_growth(app, db_dependency, actor, scoped)

app.mount("/static", StaticFiles(directory=static), name="static")
