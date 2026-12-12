"""Authorization is evaluated against current membership on every project request."""

import time
import uuid

from fastapi import HTTPException

from .db import audit, uid, write
from .identity import email_address, invited_person


def company(db, cid, actor):
    row = db.execute(
        """SELECT c.*,m.role FROM companies c
      JOIN company_members m ON c.id=m.company WHERE c.id=? AND m.user_id=?""",
        (cid, actor),
    ).fetchone()
    if row:
        return dict(row)
    row = db.execute(
        """SELECT c.*, 'collaborator' role FROM companies c JOIN projects p ON c.id=p.company
       JOIN project_members m ON p.id=m.project WHERE c.id=? AND m.user_id=? LIMIT 1""",
        (cid, actor),
    ).fetchone()
    if row:
        return dict(row)
    raise HTTPException(404, "Company not found.")


def projects(db, cid, actor):
    info = company(db, cid, actor)
    if info["role"] in ("owner", "member"):
        return [
            dict(r)
            for r in db.execute(
                """SELECT p.*, ? role FROM projects p WHERE company=? AND NOT EXISTS (
                        SELECT 1 FROM project_exclusions x WHERE x.project=p.id AND x.user_id=?) ORDER BY created""",
                (info["role"], cid, actor),
            )
        ]
    return [
        dict(r)
        for r in db.execute(
            """SELECT p.*,m.role FROM projects p JOIN project_members m ON p.id=m.project
                                        WHERE p.company=? AND m.user_id=? ORDER BY p.created""",
            (cid, actor),
        )
    ]


def project(db, pid, actor, owner=False):
    row = db.execute(
        """SELECT p.*,COALESCE(cm.role, pm.role) role
           FROM projects p LEFT JOIN company_members cm ON cm.company=p.company AND cm.user_id=?
           LEFT JOIN project_members pm ON pm.project=p.id AND pm.user_id=?
           WHERE p.id=? AND (cm.user_id IS NOT NULL OR pm.user_id IS NOT NULL)
             AND NOT EXISTS (SELECT 1 FROM project_exclusions x WHERE x.project=p.id AND x.user_id=?)""",
        (actor, actor, pid, actor),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Project not found.")
    if owner and row["role"] != "owner":
        raise HTTPException(403, "Project owner access is required.")
    return dict(row)


def roster(db, pid):
    return [
        dict(r)
        for r in db.execute(
            """SELECT p.id,p.email,p.name,pm.role FROM people p
       JOIN project_members pm ON p.id=pm.user_id WHERE pm.project=?
       UNION SELECT p.id,p.email,p.name,cm.role FROM people p JOIN company_members cm ON p.id=cm.user_id
       JOIN projects q ON q.company=cm.company WHERE q.id=? AND NOT EXISTS (SELECT 1 FROM project_exclusions x WHERE x.project=q.id AND x.user_id=p.id) ORDER BY name""",
            (pid, pid),
        )
    ]


def accessible_companies(db, actor):
    return [
        company(db, r[0], actor)
        for r in db.execute(
            """SELECT company FROM company_members WHERE user_id=?
            UNION SELECT p.company FROM project_members m JOIN projects p ON p.id=m.project WHERE m.user_id=?""",
            (actor, actor),
        )
    ]


def add_company(db, actor, name, key):
    with write(db):
        row = db.execute(
            "SELECT * FROM companies WHERE creator=? AND request_key=?", (actor, key)
        ).fetchone()
        if row:
            if row["name"] != name:
                raise HTTPException(
                    409, "Request key already belongs to another company."
                )
            return dict(row)
        cid = uid()
        db.execute(
            "INSERT INTO companies VALUES(?,?,?,?,?)",
            (cid, name, actor, key, time.time()),
        )
        db.execute("INSERT INTO company_members VALUES(?,?,'owner')", (cid, actor))
        audit(db, cid, None, actor, "company.created", cid)
    return company(db, cid, actor)


def add_project(db, cid, actor, name, key):
    with write(db):
        if company(db, cid, actor)["role"] != "owner":
            raise HTTPException(403, "Company owner access is required.")
        row = db.execute(
            "SELECT * FROM projects WHERE company=? AND request_key=?", (cid, key)
        ).fetchone()
        if row:
            if row["name"] != name:
                raise HTTPException(
                    409, "Request key already belongs to another project."
                )
            return dict(row)
        pid = uid()
        db.execute(
            "INSERT INTO projects(id,company,name,request_key,created) VALUES(?,?,?,?,?)",
            (pid, cid, name, key, time.time()),
        )
        db.execute(
            "INSERT INTO setup_jobs(project,updated) VALUES(?,?)", (pid, time.time())
        )
        audit(db, cid, pid, actor, "project.created", pid)
    return project(db, pid, actor)


def invite(db, pid, actor, address):
    with write(db):
        p = project(db, pid, actor, True)
        person = invited_person(db, email_address(address))
        db.execute(
            "DELETE FROM project_exclusions WHERE project=? AND user_id=?",
            (pid, person["id"]),
        )
        if db.execute(
            "SELECT 1 FROM company_members WHERE company=? AND user_id=? AND role='owner'",
            (p["company"], person["id"]),
        ).fetchone():
            return dict(id=person["id"], email=person["email"], role="owner")
        db.execute(
            "INSERT OR IGNORE INTO project_members VALUES(?,?,'member')",
            (pid, person["id"]),
        )
        audit(db, p["company"], pid, actor, "membership.granted", person["id"])
    return dict(id=person["id"], email=person["email"], role="member")


def project_agent_id(project, role):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "darkroom/" + project + "/" + role))


def agent_roster(db, pid):
    roles = [
        ("PM", "Product Manager"),
        ("Developer", "Developer"),
        ("Reviewer", "Reviewer"),
    ]
    mirrors = {
        r[0]: r[1]
        for r in db.execute(
            "SELECT local_key,remote_id FROM mirrors WHERE project=?", (pid,)
        )
    }
    return [
        {
            "id": project_agent_id(pid, role),
            "name": label,
            "role": role,
            "instructions": "roles/" + role.lower() + ".md",
            "paperclip_id": mirrors.get("agent/" + role.lower()),
        }
        for role, label in roles
    ]
