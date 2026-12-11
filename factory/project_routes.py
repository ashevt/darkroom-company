"""Owner and collaborator operations on already authorized projects."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import access
from .db import audit, write
from .engine import TERMINAL, Engine
from .growth import Catalog
from .identity import actor, db_dependency
from .ledger import atomic
from .provider_queue import enqueue, request_worker_retirement

routes = APIRouter(prefix="/api/projects/{pid}")


class Reason(BaseModel):
    reason: str = Field(min_length=1, max_length=3000)


class HumanEvidence(BaseModel):
    evidence: str = Field(default="", max_length=5000)
    approved: bool = True


class Subtask(BaseModel):
    budget_usd: str | None = Field(default=None, max_length=16)
    request_key: str = Field(min_length=1, max_length=160)
    title: str = Field(min_length=1, max_length=200)
    assignee: str
    parent_id: str | None = None
    depends_on: list[str] = Field(default_factory=list, max_length=100)


class Override(Reason):
    reviewer_id: str


class CompanyLimit(Reason):
    amount_usd: str


class Statement(BaseModel):
    provider: str
    provider_project: str
    start_utc: int
    end_utc: int
    billed_usd: str


class ProviderRequest(BaseModel):
    request_key: str | None = Field(default=None, min_length=1, max_length=160)


class Release(Reason):
    request_key: str | None = Field(default=None, min_length=1, max_length=160)
    revision: str = Field(pattern=r"^[0-9a-f]{40}$")


class RetireProject(Reason):
    release_worker: bool = False
    request_key: str | None = Field(default=None, min_length=1, max_length=160)


class RestoreRelease(Release):
    request_key: str = Field(min_length=1, max_length=160)


def scope(db, user, pid, owner=False, writable=True):
    project = access.project(db, pid, user["id"], owner)
    if writable and project["retired"]:
        raise HTTPException(409, "This project has been retired.")
    return project["company"]


@routes.post("/initiatives/{rid}/resume")
def resume(pid: str, rid: str, body: Reason, db=Depends(db_dependency), user=Depends(actor)):
    return Engine(db).resume(scope(db, user, pid), pid, rid, user["id"], body.reason)


@routes.post("/initiatives/{rid}/subtasks")
def subtask(pid: str, rid: str, body: Subtask, db=Depends(db_dependency), user=Depends(actor)):
    cid = scope(db, user, pid)
    eligible = {
        r["id"]
        for r in access.agent_roster(db, pid) + access.roster(db, pid) + Catalog(db, cid, pid).roster()
    }
    if body.assignee not in eligible:
        raise HTTPException(422, "Choose an assignee from this project.")
    return Engine(db).add_subtask(
        cid,
        pid,
        rid,
        user["id"],
        body.request_key,
        body.title,
        body.assignee,
        body.parent_id,
        body.depends_on,
        budget_usd=body.budget_usd,
    )


@routes.post("/initiatives/{rid}/run-with-subtasks")
def launch_tree(pid: str, rid: str, db=Depends(db_dependency), user=Depends(actor)):
    return Engine(db).run_subtasks(scope(db, user, pid), pid, rid, user["id"])


@routes.post("/initiatives/{rid}/subtasks/{task_id}/complete")
def complete_task(
    pid: str,
    rid: str,
    task_id: str,
    body: HumanEvidence | None = None,
    db=Depends(db_dependency),
    user=Depends(actor),
):
    return Engine(db).complete_subtask(
        scope(db, user, pid),
        pid,
        rid,
        task_id,
        user["id"],
        evidence=body.evidence if body else "",
        approved=body.approved if body else True,
    )


@routes.patch("/initiatives/{rid}/subtasks/{task_id}/reviewer")
def reviewer(
    pid: str,
    rid: str,
    task_id: str,
    body: Override,
    db=Depends(db_dependency),
    user=Depends(actor),
):
    cid = scope(db, user, pid)
    eligible = {r["id"] for r in access.roster(db, pid)}
    eligible.update(r["id"] for r in access.agent_roster(db, pid) if r["role"] == "Reviewer")
    if body.reviewer_id not in eligible:
        raise HTTPException(422, "Choose a reviewer in this project.")
    return Engine(db).override_reviewer(cid, pid, rid, task_id, user["id"], body.reviewer_id, body.reason)


@routes.get("/budget")
def budget(pid: str, db=Depends(db_dependency), user=Depends(actor)):
    cid = scope(db, user, pid, writable=False)
    engine = Engine(db)
    return engine.budget(cid, pid)


@routes.post("/product-data", status_code=202)
def configure_product_data(
    pid: str,
    body: ProviderRequest | None = None,
    db=Depends(db_dependency),
    user=Depends(actor),
):
    cid = scope(db, user, pid, owner=True)
    key = body.request_key if body and body.request_key else "product-data-schema-v1"
    return enqueue(
        db,
        cid,
        pid,
        user["id"],
        "product-data",
        key,
        "Initialize or verify the private product store.",
    )


@routes.put("/company-budget")
def company_budget(pid: str, body: CompanyLimit, db=Depends(db_dependency), user=Depends(actor)):
    cid = scope(db, user, pid, owner=True)
    ledger = Engine(db).ledger
    with atomic(db):
        ledger.register_owner(cid, user["id"])
        return {"company_limit_usd": ledger.set_company_cap(cid, user["id"], body.amount_usd, body.reason)}


@routes.post("/billing/reconcile")
def statement(pid: str, body: Statement, db=Depends(db_dependency), user=Depends(actor)):
    cid = scope(db, user, pid, owner=True)
    ledger = Engine(db).ledger
    with atomic(db):
        ledger.register_owner(cid, user["id"])
        return ledger.reconcile(
            cid,
            pid,
            body.provider,
            body.provider_project,
            body.start_utc,
            body.end_utc,
            body.billed_usd,
            user["id"],
        )


@routes.post("/release", status_code=202)
def release(pid: str, body: Release, db=Depends(db_dependency), user=Depends(actor)):
    cid = scope(db, user, pid, owner=True)
    return enqueue(
        db,
        cid,
        pid,
        user["id"],
        "release",
        body.request_key or body.revision,
        body.reason,
        body.revision,
    )


@routes.post("/restore-release", status_code=202)
def restore_release(pid: str, body: RestoreRelease, db=Depends(db_dependency), user=Depends(actor)):
    cid = scope(db, user, pid, owner=True)
    return enqueue(
        db,
        cid,
        pid,
        user["id"],
        "restore-release",
        body.request_key,
        body.reason,
        body.revision,
    )


@routes.post("/retire")
def retire(pid: str, body: RetireProject, db=Depends(db_dependency), user=Depends(actor)):
    cid = scope(db, user, pid, owner=True, writable=False)
    engine = Engine(db)
    with write(db):
        changed = db.execute("UPDATE projects SET retired=1 WHERE id=? AND retired=0", (pid,)).rowcount
        if changed:
            for run in engine.runs(cid, pid):
                if run["status"] not in TERMINAL:
                    engine.stop(
                        cid,
                        pid,
                        run["id"],
                        run["owner"],
                        "Project retired: " + body.reason,
                    )
            db.execute(
                "UPDATE setup_jobs SET status='retired',lease=NULL,expires=NULL WHERE project=?",
                (pid,),
            )
            audit(db, cid, pid, user["id"], "project.retired", body.reason)
        job = (
            request_worker_retirement(
                db,
                cid,
                pid,
                user["id"],
                body.request_key or "retire-worker",
                body.reason,
            )
            if body.release_worker
            else None
        )
    return {
        "retired": True,
        "worker_operation": job,
        "resources": "retained",
        "detail": "Provider resources are retained and may continue to incur charges.",
    }
