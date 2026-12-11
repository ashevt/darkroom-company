"""Project accepted Darkroom state into authenticated, private Paperclip records.

Call from the supervisor outside a DB write transaction. Human decisions remain
actionable only in the authenticated factory. A retry reads the authoritative
state again and reuses native creation receipts.
"""
from decimal import Decimal
import os
from pathlib import Path
from urllib.parse import urlsplit

from . import access
from .engine import Engine
from .paperclip import PaperclipClient, PaperclipError, _lock

ROOT = Path(__file__).resolve().parents[1]
STATES = {
    "queued": "todo", "working": "in_progress", "running": "in_progress",
    "awaiting_decision": "blocked", "awaiting_subtask": "blocked", "awaiting_human": "blocked",
    "awaiting_review": "blocked", "waiting_retry": "blocked", "waiting": "blocked",
    "completed": "done", "partial": "cancelled", "stopped": "cancelled",
}


def mapping(db, project):
    return dict(db.execute("SELECT local_key, remote_id FROM mirrors WHERE project=?", (project,)))


def remember(db, project, entries):
    with db:
        for key, val in entries.items():
            db.execute("INSERT OR IGNORE INTO mirrors(project,local_key,remote_id) VALUES(?,?,?)", (project, key, val))
            actual = db.execute("SELECT remote_id FROM mirrors WHERE project=? AND local_key=?", (project, key)).fetchone()
            if actual[0] != val:
                raise PaperclipError("Native binding conflicts with the persisted project mapping")


def sync_project(db, company, project, *, client=None):
    row = db.execute("""SELECT c.name AS company_name,p.name AS project_name FROM projects p
                      JOIN companies c ON c.id=p.company WHERE p.id=? AND p.company=?""", (project, company)).fetchone()
    if not row:
        raise PaperclipError("Unknown project in this company")
    client = client or PaperclipClient.from_env()
    known = mapping(db, project)
    roles = ("pm", "developer", "reviewer")
    if all(k in known for k in ("company", "project", *("agent/" + role for role in roles))):
        return {"company_id": known["company"], "project_id": known["project"],
                "agents": {role: known["agent/" + role] for role in roles}}
    engine = Engine(db)
    team = client.provision_team(row["company_name"], row["project_name"], company_key=company,
                                 workspace_key=project, budget_cents=int(Decimal(engine.budget(company, project)["company_limit_usd"]) * 100),
                                 role_guides={r: (ROOT / "roles" / (r + ".md")).read_text() for r in roles})
    remember(db, project, {"company": team["company_id"], "project": team["project_id"],
                           **{"agent/" + role: identifier for role, identifier in team["agents"].items()}})
    return team


def render_run(run):
    lines = [run["goal"], "", "Factory status: " + run["status"] + " · " + run["stage"]]
    if run["cause"]:
        lines.append("Reason: " + run["cause"])
    for card in run["decisions"]:
        lines.extend(("", "Decision: " + card["title"], "Status: " + card["status"]))
        for name in ("recommendation", "consequences", "answer"):
            if card.get(name):
                lines.append(name.title() + ": " + str(card[name]))
    result = run.get("result") or {}
    for name in ("summary", "observed", "revision", "preview_url", "reason", "resume_when", "limitations"):
        if result.get(name):
            lines.append(name.replace("_", " ").title() + ": " + str(result[name]))
    return "\n".join(lines)


def _align_issue(client, issue_id, status, text, service_user, *, evidence=None, blockers=(), assignee=None, reviewer=None):
    path = "issues/" + issue_id
    current = client._request("GET", path)
    patch = {}
    if assignee and status not in {"done", "cancelled", "in_review"} and current.get("assigneeAgentId") != assignee:
        patch.update(assigneeAgentId=assignee, assigneeUserId=None)
    if current["status"] not in {"done", "cancelled"}:
        stages = (current.get("executionPolicy") or {}).get("stages", [])
        actual = [(p["type"], p.get("agentId") or p.get("userId")) for stage in stages for p in stage["participants"]]
        expected = ([("agent", reviewer)] if reviewer else []) + [("user", service_user)]
        if actual != expected:
            # An authorized reviewer override in Darkroom must follow an existing native task.
            patch["executionPolicy"] = {"mode": "normal", "commentRequired": True, "stages": [
                {"type": "review", "participants": [
                    {"type": kind, ("agentId" if kind == "agent" else "userId"): identifier}
                    for kind, identifier in expected]}]}
    if current.get("description") != text:
        patch["description"] = text
    if current["status"] != status:
        patch["status"] = status
        if status == "blocked":
            patch["unblockDescriptor"] = {"owner": "board", "action": "Resolve the recorded waiting condition in Darkroom Factory."}
    if blockers:
        existing = {item["id"] for item in current.get("blockedByIssues", [])}
        if existing != set(blockers):
            patch["blockedByIssueIds"] = list(blockers)
    if status == "done" and current["status"] != "done" and not evidence:
        raise PaperclipError("A terminal review mirror requires recorded Darkroom evidence.")
    if patch:
        # A fresh transition to done may enter the native review stage. Once in
        # review, select the explicitly allowed relay participant before signing.
        if current["status"] == "in_review" and status == "done":
            patch.pop("status", None)
        if patch:
            current = client._request("PATCH", path, patch)
    if status == "done" and current["status"] == "in_review":
        if current.get("assigneeUserId") != service_user:
            current = client._request("PATCH", path, {"assigneeUserId": service_user, "assigneeAgentId": None})
        current = client._request("PATCH", path, {"status": "done", "comment": evidence})
    if current["status"] != status:
        raise PaperclipError(f"Native issue is {current['status']}; expected {status}.")
    return current


def issue_link(issue):
    identifier = issue.get("identifier")
    path = ("/" + identifier.rsplit("-", 1)[0] + "/issues/" + identifier
            if identifier else "/issues/" + issue["id"])
    ui = os.environ.get("PAPERCLIP_UI_URL", "").rstrip("/")
    parts = urlsplit(ui)
    public = bool(parts.scheme == "https" and parts.hostname and not parts.username and not parts.query and not parts.fragment)
    return {"native_path": path, "native_url": ui + path if public else None}


def sync_run(db, company, project, run_id, *, client=None):
    client = client or PaperclipClient.from_env()
    with _lock(client._locks, "delivery/" + run_id):
        engine = Engine(db)
        run = engine.get(company, project, run_id)
        team = sync_project(db, company, project, client=client)
        roster = access.agent_roster(db, project)
        role_ids = {label: team["agents"][agent["role"].lower()]
                    for agent in roster for label in (agent["id"], agent["role"], agent["role"].lower())}
        run_index = db.execute("SELECT title, reviewer FROM run_index WHERE company=? AND project=? AND id=?",
                               (company, project, run_id)).fetchone()
        service_user = client.identity()["userId"]
        known = mapping(db, project)

        def ensure(key, title, parent, owner, reviewer):
            if key not in known:
                # Constant creation data lets a retry recover the native receipt
                # even if the workflow changed after a lost response.
                item = client.create_issue(team["company_id"], team["project_id"], title=title,
                                           description="Delivery tracked by Darkroom Factory.",
                                           key=key, assignee_id=owner, reviewer_id=reviewer,
                                           relay_reviewer_id=service_user, parent_id=parent)
                remember(db, project, {key: item["id"]})
                known[key] = item["id"]
            return known[key]

        reviewer = role_ids.get((run_index and run_index["reviewer"]) or "Reviewer")
        root_owner = role_ids["PM"] if reviewer != role_ids["PM"] else role_ids["Developer"]
        root_id = ensure("run/" + run_id, (run_index and run_index["title"]) or run["goal"][:180],
                         None, root_owner, reviewer)
        for task in run["subtasks"]:
            assignee, child_reviewer = role_ids.get(task["assignee"]), role_ids.get(task["reviewer"])
            parent = known["task/" + task["parent_id"]] if task["parent_id"] else root_id
            ensure("task/" + task["id"], task["title"], parent, assignee, child_reviewer)
        # As in the local engine, children and their dependencies exist before
        # we declare the delivery complete.
        for task in run["subtasks"]:
            deps = [known["task/" + row[0]] for row in db.execute(
                "SELECT dependency FROM dr_dependencies WHERE task=? ORDER BY dependency", (task["id"],))]
            note = f"Darkroom subtask: {task['title']}\nFactory status: {task['status']}\nAssignee: {task['assignee']}\nReviewer: {task['reviewer']}"
            _align_issue(client, known["task/" + task["id"]], STATES[task["status"]], note, service_user,
                         evidence="Darkroom recorded completion of subtask " + task["id"] + ".", blockers=deps,
                         assignee=role_ids.get(task["assignee"]), reviewer=role_ids.get(task["reviewer"]))
        evidence = None
        if run["status"] == "completed" and run.get("review", {}).get("approved") and run.get("result"):
            evidence = "Technical review and PM acceptance recorded in Darkroom. " + str(run["result"].get("observed", ""))
        current = _align_issue(client, root_id, STATES[run["status"]], render_run(run), service_user,
                               evidence=evidence, assignee=role_ids[run["role"]], reviewer=reviewer)
        return {**team, "issue_id": root_id, "native_status": current["status"], **issue_link(current)}
