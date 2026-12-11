"""HTTP interface for company-owned role templates and approvals."""

from fastapi import APIRouter, Depends, HTTPException

from . import access
from .growth import BUILTIN_TOOLS, Catalog
from .practice_routes import add_practice_routes


def register_growth(app, db_dependency, actor, scoped):
    routes = APIRouter(prefix="/api/projects/{pid}")

    store, session = Depends(db_dependency), Depends(actor)

    def context(pid, db, user, owner=False, write=False):
        project = scoped(pid, db, user, owner)
        if write and project["retired"]:
            raise HTTPException(409, "This project is retired.")
        return Catalog(db, project["company"], pid), project

    def reviewers(db, pid):
        return {p["id"] for p in access.agent_roster(db, pid) if p["role"] == "Reviewer"}

    @routes.get("/departments")
    def departments(pid: str, db=store, user=session):
        catalog, _ = context(pid, db, user)
        return catalog.departments()

    @routes.post("/departments")
    def install(pid: str, body: dict, db=store, user=session):
        catalog, _ = context(pid, db, user, True, True)
        ids = reviewers(db, pid)
        reviewer = body.get("reviewer_id") or next(iter(ids))
        if reviewer not in ids:
            raise HTTPException(400, "Choose the project's independent Reviewer.")
        return catalog.install(
            body.get("template"), body.get("request_key"), user["id"], reviewer, body.get("cap_usd", 0)
        )

    @routes.patch("/roles/{role}/budget")
    def role_budget(pid: str, role: str, body: dict, db=store, user=session):
        catalog, _ = context(pid, db, user, True, True)
        return catalog.role_budget(role, user["id"], body.get("cap_usd"))

    @routes.post("/role-delegations")
    def delegate(pid: str, body: dict, db=store, user=session):
        catalog, _ = context(pid, db, user, True, True)
        builder = body.get("builder")
        participants = {
            p["id"] for p in access.roster(db, pid) + access.agent_roster(db, pid) + catalog.roster()
        }
        if builder not in participants:
            raise HTTPException(400, "Choose a builder in this project.")
        return catalog.delegate(builder, user["id"], body.get("tools", []), body.get("cap_usd"))

    @routes.get("/role-proposals")
    def proposals(pid: str, db=store, user=session):
        catalog, _ = context(pid, db, user)
        return catalog.proposals()

    @routes.post("/role-proposals")
    def propose(pid: str, body: dict, db=store, user=session):
        catalog, project = context(pid, db, user, write=True)
        fields = body.get("role", {})
        if not isinstance(fields, dict) or fields.get("reviewer_id") not in reviewers(db, pid):
            raise HTTPException(400, "Choose the project's independent Reviewer.")
        company = access.company(db, project["company"], user["id"])
        owner = db.execute("SELECT creator FROM companies WHERE id=?", (company["id"],)).fetchone()[0]
        return catalog.propose(user["id"], body.get("request_key"), fields, owner)

    @routes.post("/role-proposals/{proposal}/answer")
    def resolve(pid: str, proposal: str, body: dict, db=store, user=session):
        catalog, _ = context(pid, db, user, True, True)
        return catalog.resolve(proposal, user["id"], body.get("answer"), BUILTIN_TOOLS)

    @routes.get("/roles/{role}/versions/{version}")
    def version(pid: str, role: str, version: str, db=store, user=session):
        catalog, _ = context(pid, db, user)
        return catalog.version(role, version)

    @routes.post("/roles/{role}/versions")
    def revise(pid: str, role: str, body: dict, db=store, user=session):
        catalog, _ = context(pid, db, user, True, True)
        return {"version": catalog.revise(role, body.get("instructions"), user["id"], body.get("model"))}

    @routes.post("/roles/{role}/evaluations")
    def evaluate(pid: str, role: str, body: dict, db=store, user=session):
        catalog, _ = context(pid, db, user, True, True)
        return catalog.evaluate(
            role,
            body.get("version"),
            body.get("fixture"),
            body.get("expected"),
            body.get("observed"),
            user["id"],
        )

    @routes.get("/roles/{role}/evaluations")
    def results(pid: str, role: str, db=store, user=session):
        catalog, _ = context(pid, db, user)
        return catalog.evaluations(role)

    @routes.post("/roles/{role}/selected-version")
    def select(pid: str, role: str, body: dict, db=store, user=session):
        catalog, _ = context(pid, db, user, True, True)
        return catalog.select_version(role, body.get("version"), user["id"])

    add_practice_routes(routes, db_dependency, actor, scoped)
    app.include_router(routes)
