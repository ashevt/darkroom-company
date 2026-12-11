"""Project owner approvals and scoped practice indexes."""

from fastapi import Depends, HTTPException

from .db import root
from .knowledge import project_store
from .practices import Practices
from .provision import Provisioner


def add_practice_routes(routes, db_dependency, actor, scoped):
    store = Depends(db_dependency)
    session = Depends(actor)

    def directory(pid, db, user, *, write=False):
        p = scoped(pid, db, user, write)
        if write and p["retired"]:
            raise HTTPException(409, "This project is retired.")
        return Practices(db, p["company"], pid), p

    @routes.get("/knowledge/practices")
    def index(pid: str, db=store, user=session):
        directory_, project = directory(pid, db, user)
        return {
            "received": directory_.shared(),
            "adoptions": directory_.adoptions(),
            "outgoing": directory_.outgoing() if project["role"] == "owner" else [],
        }

    @routes.get("/knowledge/practices/shared/{share_id}")
    def read_method(pid: str, share_id: str, db=store, user=session):
        directory_, _ = directory(pid, db, user)
        return directory_.shared_card(share_id)

    @routes.post("/knowledge/practices/share")
    def authorize(pid: str, body: dict, db=store, user=session):
        directory_, _ = directory(pid, db, user, write=True)
        if body.get("approve_for_destination") is not True:
            raise HTTPException(
                422, "The owner must approve this exact description for the receiving company."
            )
        recipient = body.get("recipient_company")
        if (
            not isinstance(recipient, str)
            or not db.execute("SELECT 1 FROM companies WHERE id=?", (recipient,)).fetchone()
        ):
            raise HTTPException(422, "Choose a valid receiving company.")
        return directory_.share(
            recipient, body.get("title"), body.get("method"), body.get("request_key"), user["id"]
        )

    @routes.delete("/knowledge/practices/shared/{share_id}")
    def revoke_method(pid: str, share_id: str, db=store, user=session):
        directory_, _ = directory(pid, db, user, write=True)
        return directory_.revoke(share_id, user["id"])

    @routes.post("/knowledge/practices/adoptions")
    def adopt(pid: str, body: dict, db=store, user=session):
        directory_, project = directory(pid, db, user, write=True)
        kb = project_store(root(), db, project["company"], pid, user["id"])
        provider = Provisioner(db)

        def snapshot(revision):
            return provider.snapshot(project["company"], pid, revision)

        return directory_.adopt(body, user["id"], kb.meeting, snapshot)
