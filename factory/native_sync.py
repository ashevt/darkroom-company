"""Project accepted Darkroom state into authenticated, private Paperclip records.

Call from the supervisor outside a DB write transaction. Native scope answers are consumed by the worker. A retry reads the authoritative
state again and reuses native creation receipts.
"""

import os
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from . import access
from .engine import Engine
from .paperclip import PaperclipClient, PaperclipError, _lock, role_adapter

ROOT = Path(__file__).resolve().parents[1]
STATES = {
    "queued": "todo",
    "working": "in_progress",
    "running": "in_progress",
    "awaiting_decision": "blocked",
    "awaiting_subtask": "blocked",
    "awaiting_human": "blocked",
    "awaiting_review": "blocked",
    "waiting_retry": "blocked",
    "waiting": "blocked",
    "completed": "done",
    "partial": "cancelled",
    "stopped": "cancelled",
}


def mapping(db, project):
    return dict(
        db.execute(
            "SELECT local_key, remote_id FROM mirrors WHERE project=?", (project,)
        )
    )


def remember(db, project, entries):
    with db:
        if "company" in entries:
            # Obtain a write lock before checking the cross-project invariant.
            if not db.in_transaction:
                db.execute("BEGIN IMMEDIATE")
            if db.execute(
                """SELECT 1 FROM mirrors m JOIN projects p ON p.id=m.project
                    JOIN projects dest ON dest.id=? WHERE m.local_key='company'
                    AND ((p.company!=dest.company AND m.remote_id=?) OR
                         (p.company=dest.company AND m.remote_id!=?))""",
                (project, entries["company"], entries["company"]),
            ).fetchone():
                raise PaperclipError(
                    "Native company mapping conflicts with another tenant."
                )
        for key, val in entries.items():
            db.execute(
                "INSERT OR IGNORE INTO mirrors(project,local_key,remote_id) VALUES(?,?,?)",
                (project, key, val),
            )
            actual = db.execute(
                "SELECT remote_id FROM mirrors WHERE project=? AND local_key=?",
                (project, key),
            ).fetchone()
            if actual[0] != val:
                raise PaperclipError(
                    "Native binding conflicts with the persisted project mapping"
                )


def cached_team(known):
    roles = ("pm", "developer", "reviewer")
    if "agent/designer" in known:
        roles += ("designer",)
    if not all(
        k in known for k in ("company", "project", *("agent/" + role for role in roles))
    ):
        return None
    staff = {key[6:]:value for key,value in known.items() if key.startswith("staff/")}
    return {
        **({"staff": staff} if staff else {}),
        "company_id": known["company"],
        "project_id": known["project"],
        "agents": {role: known["agent/" + role] for role in roles},
    }


def verify_team(client, team):
    remote_project = client._request("GET", "projects/" + team["project_id"])
    if (
        remote_project.get("companyId") != team["company_id"]
        or remote_project.get("visibility") != "private"
    ):
        raise PaperclipError("Native private project differs from its company binding.")
    if os.getenv("DARKROOM_NATIVE_DELIVERY") == "1":
        from .organization import STAFF
        staff = team.get("staff", {})
        members = client._request(
            "GET", "projects/" + team["project_id"] + "/access-members"
        )
        allowed = {m["subjectId"] for m in members if m["subjectType"] == "agent"}
        if (
            set(team["agents"])
            not in (
                {"pm", "developer", "reviewer"},
                {"pm", "developer", "reviewer", "designer"},
            )
            or not set(staff) <= set(STAFF)
            or len(allowed) != len(team["agents"]) + len(staff)
            or set(team["agents"].values()) | set(staff.values()) != allowed
        ):
            raise PaperclipError("Unexpected native project membership.")
        if (
            client._request("GET", "agents/" + team["agents"]["pm"]).get("adapterType")
            == "codex_local"
        ):
            from .paperclip_codex import validate

            return validate(client, team, remote_project)
        if staff:
            raise PaperclipError("Staff require the native Codex team.")
    for role, agent in team["agents"].items():
        detail = client._request("GET", "agents/" + agent)
        grant = client._request("GET", "agents/" + agent + "/project-access")
        native = os.getenv("DARKROOM_NATIVE_DELIVERY") == "1"
        if native:
            config = detail.get("adapterConfig") or {}
            expected = role_adapter()["adapterConfig"]
            bundle = client._request("GET", f"agents/{agent}/instructions-bundle")
            folder = bundle["managedRootPath"]
            has_entry = any(
                entry.get("isEntryFile")
                and entry["path"] == "AGENTS.md"
                and entry["size"] > 0
                for entry in bundle["files"]
            )
            if not folder or not has_entry or bundle["mode"] != "managed":
                raise PaperclipError("Missing managed role instructions.")
            expected.update(
                instructionsBundleMode="managed",
                instructionsRootPath=folder,
                instructionsEntryFile="AGENTS.md",
                instructionsFilePath=folder + "/AGENTS.md",
            )
            if (
                (detail.get("metadata") or {}).get("darkroomProjectId")
                != team["project_id"]
                or detail.get("adapterType") != "process"
                or {k: v for k, v in config.items() if k != "paperclipSkillSync"}
                != expected
                or detail.get("reportsTo")
                != (None if role == "pm" else team["agents"]["pm"])
                or (detail.get("metadata") or {}).get("darkroomRoleId") != agent
                or detail.get("runtimeConfig", {})
                .get("heartbeat", {})
                .get("maxConcurrentRuns")
                != 1
                or detail.get("permissions", {}).get("canCreateAgents")
                or detail.get("permissions", {}).get("canAssignTasks")
                or detail.get("permissions", {}).get("canCreateSkills")
            ):
                raise PaperclipError("Unexpected project adapter or role permissions.")
        heartbeat = detail.get("runtimeConfig", {}).get("heartbeat", {})
        if (
            detail.get("companyId") != team["company_id"]
            or grant.get("projectIds") != ([] if native else [team["project_id"]])
            or detail.get("permissions", {}).get("trustPreset")
            != role_adapter()["permissions"]["trustPreset"]
            or heartbeat.get("enabled") is not False
            or heartbeat.get("wakeOnDemand")
            is not (os.getenv("DARKROOM_NATIVE_DELIVERY") == "1")
        ):
            raise PaperclipError(
                "Native role grants or wake policy differ from the registered installation."
            )
    return team


def install_designer(db, client, project, team, *, new_team=False):
    """Called by the provisioner for a verified team. Stable per-project native identity."""
    from .paperclip import _marker

    if "designer" in team["agents"]:
        return
    cid, pid = team["company_id"], team["project_id"]
    aid = client.hire_role(
        cid=cid,
        pid=pid,
        role="designer",
        manager=team["agents"]["pm"],
        marker=_marker("studio-designer", cid + "/" + pid),
        guide=(ROOT / "roles/designer.md").read_text(),
    )
    team["agents"]["designer"] = aid
    if new_team:
        return  # Whole-team skill sync and atomic mapping follow verification.
    if os.getenv("DARKROOM_STUDIO_SKILLS") == "1":
        from .skill_pack import provision_skills

        provision_skills(
            client._request, {"company_id": cid, "agents": {"designer": aid}}
        )
    remember(db, project, {"agent/designer": aid})


def sync_project(db, company, project, *, client=None):
    row = db.execute(
        """SELECT c.name AS company_name,p.name AS project_name FROM projects p
                      JOIN companies c ON c.id=p.company WHERE p.id=? AND p.company=?""",
        (project, company),
    ).fetchone()
    if not row:
        raise PaperclipError("Unknown project in this company")
    client = client or PaperclipClient.from_env()
    known = mapping(db, project)
    roles = ("pm", "developer", "reviewer")
    installed = cached_team(known)
    with_design = (
        os.getenv("DARKROOM_NATIVE_DELIVERY") == "1"
        and os.getenv("DARKROOM_STUDIO") == "1"
    )
    if installed:
        verify_team(client, installed)
        if with_design and "designer" not in installed["agents"]:
            install_designer(db, client, project, installed)
            verify_team(client, installed)
        return installed
    engine = Engine(db)
    team = client.provision_team(
        row["company_name"],
        row["project_name"],
        company_key=company,
        workspace_key=project,
        budget_cents=int(
            Decimal(engine.budget(company, project)["company_limit_usd"]) * 100
        ),
        role_guides={r: (ROOT / "roles" / (r + ".md")).read_text() for r in roles},
    )
    if with_design:
        install_designer(db, client, project, team, new_team=True)
    verify_team(client, team)
    if os.getenv("DARKROOM_STUDIO_SKILLS") == "1":
        from .skill_pack import provision_skills

        provision_skills(client._request, team)
        verify_team(client, team)
    remember(
        db,
        project,
        {
            "company": team["company_id"],
            "project": team["project_id"],
            **{
                "agent/" + role: identifier
                for role, identifier in team["agents"].items()
            },
        },
    )
    return team


def render_run(run):
    lines = [run["goal"], "", "Factory status: " + run["status"] + " · " + run["stage"]]
    if run["cause"]:
        lines.append("Reason: " + run["cause"])
    for card in run["decisions"]:
        lines.extend(("", "Decision: " + card["title"], "Status: " + card["status"]))
        if card.get("options"):
            lines.append(
                "Options: " + ", ".join(str(option) for option in card["options"])
            )
        for name in ("recommendation", "consequences", "answer"):
            if card.get(name):
                lines.append(name.title() + ": " + str(card[name]))
    result = run.get("result") or {}
    for name in (
        "summary",
        "observed",
        "revision",
        "preview_url",
        "reason",
        "resume_when",
        "limitations",
    ):
        if result.get(name):
            lines.append(name.replace("_", " ").title() + ": " + str(result[name]))
    return "\n".join(lines)


def _align_issue(
    client,
    issue_id,
    status,
    text,
    service_user,
    *,
    team,
    evidence=None,
    blockers=(),
    assignee=None,
    reviewer=None,
):
    path = "issues/" + issue_id
    current = client._request("GET", path)
    if (
        current.get("companyId") != team["company_id"]
        or current.get("projectId") != team["project_id"]
    ):
        raise PaperclipError("Native issue is outside the recorded project boundary.")
    patch = {}
    if (
        assignee
        and status not in {"done", "cancelled", "in_review"}
        and current.get("assigneeAgentId") != assignee
    ):
        patch.update(assigneeAgentId=assignee, assigneeUserId=None)
    if current["status"] not in {"done", "cancelled"}:
        stages = (current.get("executionPolicy") or {}).get("stages", [])
        actual = [
            (p["type"], p.get("agentId") or p.get("userId"))
            for stage in stages
            for p in stage["participants"]
        ]
        expected = ([("agent", reviewer)] if reviewer else []) + [
            ("user", service_user)
        ]
        if actual != expected:
            # An authorized reviewer override in Darkroom must follow an existing native task.
            patch["executionPolicy"] = {
                "mode": "normal",
                "commentRequired": True,
                "stages": [
                    {
                        "type": "review",
                        "participants": [
                            {
                                "type": kind,
                                (
                                    "agentId" if kind == "agent" else "userId"
                                ): identifier,
                            }
                            for kind, identifier in expected
                        ],
                    }
                ],
            }
    if current.get("description") != text:
        patch["description"] = text
    if current["status"] != status:
        patch["status"] = status
        if status == "blocked":
            patch["unblockDescriptor"] = {
                "owner": "board",
                "action": "Resolve the recorded waiting condition in Darkroom Factory.",
            }
    if blockers:
        existing = {item["id"] for item in current.get("blockedByIssues", [])}
        if existing != set(blockers):
            patch["blockedByIssueIds"] = list(blockers)
    if status == "done" and current["status"] != "done" and not evidence:
        raise PaperclipError(
            "A terminal review mirror requires recorded Darkroom evidence."
        )
    if patch:
        # A fresh transition to done may enter the native review stage. Once in
        # review, select the explicitly allowed relay participant before signing.
        if current["status"] == "in_review" and status == "done":
            patch.pop("status", None)
        if patch:
            current = client._request("PATCH", path, patch)
    if status == "done" and current["status"] == "in_review":
        if current.get("assigneeUserId") != service_user:
            current = client._request(
                "PATCH", path, {"assigneeUserId": service_user, "assigneeAgentId": None}
            )
        current = client._request(
            "PATCH", path, {"status": "done", "comment": evidence}
        )
    if current["status"] != status:
        raise PaperclipError(f"Native issue is {current['status']}; expected {status}.")
    return current


def issue_link(issue):
    identifier = issue.get("identifier")
    path = (
        "/" + identifier.rsplit("-", 1)[0] + "/issues/" + identifier
        if identifier
        else "/issues/" + issue["id"]
    )
    ui = os.environ.get("PAPERCLIP_UI_URL", "").rstrip("/")
    parts = urlsplit(ui)
    public = bool(
        parts.scheme == "https"
        and parts.hostname
        and not parts.username
        and not parts.query
        and not parts.fragment
    )
    return {"native_path": path, "native_url": ui + path if public else None}


def sync_run(db, company, project, run_id, *, client=None):
    client = client or PaperclipClient.from_env()
    with _lock(client._locks, "delivery/" + run_id):
        engine = Engine(db)
        run = engine.get(company, project, run_id)
        # A board administrator can change native visibility or actor grants after
        # setup. Re-read the trust boundary before publishing new project history.
        team = sync_project(db, company, project, client=client)
        roster = access.agent_roster(db, project)
        role_ids = {
            label: team["agents"][agent["role"].lower()]
            for agent in roster
            for label in (agent["id"], agent["role"], agent["role"].lower())
        }
        run_index = db.execute(
            "SELECT title, reviewer FROM run_index WHERE company=? AND project=? AND id=?",
            (company, project, run_id),
        ).fetchone()
        service_user = client.identity()["userId"]
        known = mapping(db, project)

        def ensure(key, title, parent, owner, reviewer):
            if key not in known:
                # Constant creation data lets a retry recover the native receipt
                # even if the workflow changed after a lost response.
                item = client.create_issue(
                    team["company_id"],
                    team["project_id"],
                    title=title,
                    description="Delivery tracked by Darkroom Factory.",
                    key=key,
                    assignee_id=owner,
                    reviewer_id=reviewer,
                    relay_reviewer_id=service_user,
                    parent_id=parent,
                )
                remember(db, project, {key: item["id"]})
                known[key] = item["id"]
            return known[key]

        reviewer = role_ids.get((run_index and run_index["reviewer"]) or "Reviewer")
        root_owner = (
            role_ids["PM"] if reviewer != role_ids["PM"] else role_ids["Developer"]
        )
        root_id = ensure(
            "run/" + run_id,
            (run_index and run_index["title"]) or run["goal"][:180],
            None,
            root_owner,
            reviewer,
        )
        for task in run["subtasks"]:
            assignee, child_reviewer = (
                role_ids.get(task["assignee"]),
                role_ids.get(task["reviewer"]),
            )
            parent = (
                known["task/" + task["parent_id"]] if task["parent_id"] else root_id
            )
            ensure(
                "task/" + task["id"], task["title"], parent, assignee, child_reviewer
            )
        # As in the local engine, children and their dependencies exist before
        # we declare the delivery complete.
        for task in run["subtasks"]:
            deps = [
                known["task/" + row[0]]
                for row in db.execute(
                    "SELECT dependency FROM dr_dependencies WHERE task=? ORDER BY dependency",
                    (task["id"],),
                )
            ]
            note = f"Darkroom subtask: {task['title']}\nFactory status: {task['status']}\nAssignee: {task['assignee']}\nReviewer: {task['reviewer']}"
            _align_issue(
                client,
                known["task/" + task["id"]],
                STATES[task["status"]],
                note,
                service_user,
                team=team,
                evidence="Darkroom recorded completion of subtask " + task["id"] + ".",
                blockers=deps,
                assignee=role_ids.get(task["assignee"]),
                reviewer=role_ids.get(task["reviewer"]),
            )
        evidence = None
        if (
            run["status"] == "completed"
            and run.get("review", {}).get("approved")
            and run.get("result")
        ):
            evidence = (
                "Technical review and PM acceptance recorded in Darkroom. "
                + str(run["result"].get("observed", ""))
            )
        if evidence and os.getenv("DARKROOM_NATIVE_DELIVERY") == "1":
            from .native_documents import demo_link, report

            issue = client._request("GET", "issues/" + root_id)
            if (
                issue["companyId"] != team["company_id"]
                or issue["projectId"] != team["project_id"]
            ):
                raise PaperclipError("Issue moved outside its registered project.")
            video = demo_link(db, client, issue, run, company, project)
            from .results import delivery_image

            screenshot = delivery_image(db, client, issue, run, company, project)
            evidence = report(client, issue, run, video=video) + "\n\n" + evidence
            if screenshot:
                evidence = screenshot + "\n\n" + evidence
        if evidence and os.getenv("DARKROOM_NATIVE_DELIVERY") == "1":
            from .results import ledger_line

            usage = ledger_line(db, company, project, run_id)
            if usage:
                evidence += "\n\n" + usage
        current = _align_issue(
            client,
            root_id,
            STATES[run["status"]],
            render_run(run),
            service_user,
            team=team,
            evidence=evidence,
            assignee=role_ids[run["role"]],
            reviewer=reviewer,
        )
        if (
            os.getenv("DARKROOM_NATIVE_DELIVERY") == "1"
            and run["status"] == "awaiting_decision"
        ):
            from .native_delivery import scope_card

            scope_card(client, root_id, run)
        return {
            **team,
            "issue_id": root_id,
            "native_status": current["status"],
            **issue_link(current),
        }


def sync_retired_project(db, company, project, *, client=None):
    """Settle native history before recording that this project's roles stopped."""
    client = client or PaperclipClient.from_env()
    with _lock(client._locks, "retirement/" + project):
        row = db.execute(
            "SELECT retired FROM projects WHERE id=? AND company=?", (project, company)
        ).fetchone()
        if not row or not row["retired"]:
            raise PaperclipError(
                "Only a locally retired project can stop its native roles."
            )
        known = mapping(db, project)
        team = cached_team(known)
        if not team:
            raise PaperclipError(
                "No native team binding exists for this retired project."
            )
        if known.get("retired/project") == team["project_id"]:
            return team
        verify_team(client, team)
        for run in Engine(db).runs(company, project):
            if run["status"] not in {"stopped", "partial", "completed"}:
                raise PaperclipError("A retired project has unsettled local work.")
            sync_run(db, company, project, run["id"], client=client)
        for aid in (*team["agents"].values(), *team.get("staff", {}).values()):
            current = client._request("GET", "agents/" + aid)
            if (
                "manual_pause" not in current.get("lifecycleHolds", [])
                and current["status"] != "paused"
            ):
                client._request("POST", f"agents/{aid}/pause", {})
            if client._request("GET", "agents/" + aid)["status"] != "paused":
                raise PaperclipError(
                    "Paperclip has not confirmed that this role is paused."
                )
        native = client._request(
            "PATCH", "projects/" + team["project_id"], {"status": "cancelled"}
        )
        if native["status"] != "cancelled":
            raise PaperclipError("Paperclip has not confirmed project retirement.")
        remember(db, project, {"retired/project": team["project_id"]})
        return team
