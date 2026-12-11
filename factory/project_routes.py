"""Owner and collaborator operations on already authorized projects."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import access
from .db import audit, write
from .engine import Engine, TERMINAL
from .identity import actor, db_dependency
from .ledger import atomic
from .product_providers import ProvisionError
from .provision import Provisioner

routes = APIRouter(prefix="/api/projects/{pid}")


class Reason(BaseModel):
    reason: str = Field(min_length=1, max_length=3000)


class Subtask(BaseModel):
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


class Release(Reason):
    revision: str = Field(pattern=r"^[0-9a-f]{40}$")


class RestoreRelease(Release):
    request_key: str = Field(min_length=1, max_length=160)


def scope(db, user, pid, owner=False, writable=True):
    project = access.project(db, pid, user["id"], owner)
    if writable and project["retired"]:
        raise HTTPException(409, "This project has been retired.")
    return project["company"]


@routes.post("/initiatives/{rid}/resume")
def resume(
    pid: str, rid: str, body: Reason, db=Depends(db_dependency), user=Depends(actor)
):
    return Engine(db).resume(scope(db, user, pid), pid, rid, user["id"], body.reason)


@routes.post("/initiatives/{rid}/subtasks")
def subtask(
    pid: str, rid: str, body: Subtask, db=Depends(db_dependency), user=Depends(actor)
):
    cid = scope(db, user, pid)
    eligible = {r["id"] for r in access.agent_roster(db, pid) + access.roster(db, pid)}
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
    )


@routes.post("/initiatives/{rid}/run-with-subtasks")
def launch_tree(pid: str, rid: str, db=Depends(db_dependency), user=Depends(actor)):
    return Engine(db).run_subtasks(scope(db, user, pid), pid, rid, user["id"])


@routes.post("/initiatives/{rid}/subtasks/{task_id}/complete")
def complete_task(
    pid: str, rid: str, task_id: str, db=Depends(db_dependency), user=Depends(actor)
):
    return Engine(db).complete_subtask(
        scope(db, user, pid), pid, rid, task_id, user["id"]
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
    eligible.update(
        r["id"] for r in access.agent_roster(db, pid) if r["role"] == "Reviewer"
    )
    if body.reviewer_id not in eligible:
        raise HTTPException(422, "Choose a reviewer in this project.")
    return Engine(db).override_reviewer(
        cid, pid, rid, task_id, user["id"], body.reviewer_id, body.reason
    )


@routes.get("/budget")
def budget(pid: str, db=Depends(db_dependency), user=Depends(actor)):
    cid = scope(db, user, pid, writable=False)
    engine = Engine(db)
    return engine.budget(cid, pid)


@routes.post("/product-data")
def configure_product_data(pid: str, db=Depends(db_dependency), user=Depends(actor)):
    cid = scope(db, user, pid, owner=True)
    return Provisioner(db).configure_product_data(cid, pid)


@routes.put("/company-budget")
def company_budget(
    pid: str, body: CompanyLimit, db=Depends(db_dependency), user=Depends(actor)
):
    cid = scope(db, user, pid, owner=True)
    ledger = Engine(db).ledger
    with atomic(db):
        ledger.register_owner(cid, user["id"])
        return {
            "company_limit_usd": ledger.set_company_cap(
                cid, user["id"], body.amount_usd, body.reason
            )
        }


@routes.post("/billing/reconcile")
def statement(
    pid: str, body: Statement, db=Depends(db_dependency), user=Depends(actor)
):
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


@routes.post("/release")
def release(pid: str, body: Release, db=Depends(db_dependency), user=Depends(actor)):
    cid = scope(db, user, pid, owner=True)
    provider = Provisioner(db)
    accepted = provider.status(cid, pid)["resources"].get("accepted", {})
    if accepted.get("revision") != body.revision:
        raise HTTPException(409, "This revision has no current product acceptance.")
    with write(db):
        audit(db, cid, pid, user["id"], "release.authorized", body.revision)
        db.execute(
            """INSERT OR IGNORE INTO release_grants(project,revision,actor,reason)
                      VALUES(?,?,?,?)""",
            (pid, body.revision, user["id"], body.reason),
        )
    grant = db.execute(
        "SELECT revision,actor FROM release_grants WHERE project=? AND revision=?",
        (pid, body.revision),
    ).fetchone()
    return provider.release(
        cid,
        pid,
        body.revision,
        authorized_revision=grant["revision"],
        release_owner=grant["actor"],
    )


@routes.post("/restore-release")
def restore_release(
    pid: str, body: RestoreRelease, db=Depends(db_dependency), user=Depends(actor)
):
    cid = scope(db, user, pid, owner=True)
    with write(db):
        db.execute(
            "INSERT OR IGNORE INTO restore_grants VALUES(?,?,?,?,?)",
            (pid, body.request_key, body.revision, user["id"], body.reason),
        )
        granted = db.execute(
            "SELECT revision,actor,reason FROM restore_grants WHERE project=? AND request_key=?",
            (pid, body.request_key),
        ).fetchone()
        if tuple(granted) != (body.revision, user["id"], body.reason):
            raise HTTPException(
                409, "This request key already identifies another restoration."
            )
        audit(db, cid, pid, user["id"], "release.restore_authorized", body.revision)
    return Provisioner(db).restore_release(
        cid,
        pid,
        body.revision,
        authorized_revision=granted["revision"],
        release_owner=granted["actor"],
        request_id=body.request_key,
    )


@routes.post("/retire")
def retire(pid: str, body: Reason, db=Depends(db_dependency), user=Depends(actor)):
    cid = scope(db, user, pid, owner=True, writable=False)
    engine = Engine(db)
    with write(db):
        changed = db.execute(
            "UPDATE projects SET retired=1 WHERE id=? AND retired=0", (pid,)
        ).rowcount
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
    return {
        "retired": True,
        "resources": "retained",
        "detail": "Provider resources are retained and may continue to incur charges.",
    }
