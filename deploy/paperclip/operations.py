"""Configure existing Paperclip services. Never start agents or approve a hire."""

import argparse
import json
import os
import subprocess
from hashlib import sha256
from uuid import UUID

from factory import native_sync
from factory.db import connect
from factory.growth import MARKETING
from factory.organization import STAFF, staffing
from factory.paperclip import (
    PaperclipClient,
    PaperclipError,
    _lock,
    legacy_guide,
    studio_guide,
)
from factory.paperclip_codex import (
    TIMEOUTS,
    heartbeat,
    matches_config,
    profile,
    validate,
    worktrees,
)

from .company import NAMES, ROOT, VERSION

WEEKLY = "Weekly evidence review"
AUDIT = (
    "Audit only this project's changes since the last weekly review. Follow the SIA guide. "
    "Publish one cited report, indicate missing evidence and leave changes for owner review."
)
SCHEDULE = {
    "kind": "schedule",
    "cronExpression": "0 13 * * 5",
    "timezone": "UTC",
    "enabled": True,
}


def require(condition, message):
    if not condition:
        raise PaperclipError(message)


def instructions(role):
    if role in ("research", "writer"):
        name, goal, task, check = MARKETING[0 if role == "research" else 1]
        text = f"# {name}\n\n{goal}\n\n{task}\n\n{check}\n\nOnly draft in this private project. Never publish or contact anyone. Submit to Reviewer."
    else:
        text = (ROOT / "roles" / f"{role}.md").read_text()
    if role in NAMES:
        return text  # studio_guide adds the shared evidence and application guides.
    return text.rstrip() + "\n\n" + (ROOT / "roles/evidence.md").read_text()


def schedule(api, team, agent):
    company, pid = team["company_id"], team["project_id"]
    path = f"companies/{company}/routines"
    expected = {
        "title": WEEKLY,
        "description": AUDIT,
        "projectId": pid,
        "assigneeAgentId": agent,
        "status": "active",
        "concurrencyPolicy": "coalesce_if_active",
        "catchUpPolicy": "skip_missed",
    }
    matches = [
        r for r in api("GET", path) if r["title"] == WEEKLY and r["projectId"] == pid
    ]
    require(len(matches) <= 1, "Duplicate weekly routine")
    row = matches[0] if matches else api("POST", path, expected)
    route = "routines/" + row["id"]
    current = api("GET", route)
    require(
        current["companyId"] == company and expected.items() <= current.items(),
        "Review routine drift",
    )
    if not current["triggers"]:
        api("POST", route + "/triggers", SCHEDULE)
    triggers = api("GET", route)["triggers"]
    require(
        len(triggers) == 1 and SCHEDULE.items() <= triggers[0].items(),
        "Review schedule drift",
    )
    return row["id"]


def permissions(role):
    return {
        "trustPreset": "standard",
        "canCreateAgents": role == "hr",
        "canAssignTasks": role == "pm",
        "canCreateSkills": False,
    }


def propose(
    api, team, role, auth, manager, *, capability=None, employees=(), skills=()
):
    cid, pid = team["company_id"], team["project_id"]
    name, kind = STAFF[role]
    recommendation = staffing(capability or name, employees, skills)
    if recommendation != "propose":
        return {"action": recommendation}
    base = f"companies/{cid}/"
    require(
        api("GET", "companies/" + cid)["requireBoardApprovalForNewAgents"],
        "Enable board approval first",
    )
    guide = instructions(role)
    marker = {
        "darkroomProjectId": pid,
        "staffRole": role,
        "guideSha256": sha256(guide.encode()).hexdigest(),
    }
    matches = [
        a
        for a in api("GET", base + "agents")
        if a["name"].casefold() == name.casefold()
        or (
            (a.get("metadata") or {}).get("staffRole") == role
            and (a.get("metadata") or {}).get("darkroomProjectId") == pid
        )
    ]
    require(len(matches) <= 1, "Duplicate employee")
    if matches:
        a = matches[0]
        require(
            a["companyId"] == cid
            and a["reportsTo"] == manager
            and a["metadata"] == marker
            and a["name"] == name,
            "Existing role needs review",
        )
        return {"agent": a["id"], "status": a["status"]}
    # No project membership, tool grants, wake or hire authority until approval.
    result = api(
        "POST",
        base + "agent-hires",
        {
            "name": name,
            "role": kind,
            "reportsTo": manager,
            "metadata": marker,
            "runner": "legacy",
            "adapterType": "codex_local",
            "adapterConfig": profile(pid, role, auth["method"]),
            "permissions": permissions("pending"),
            "instructionsBundle": {
                "entryFile": "AGENTS.md",
                "files": {"AGENTS.md": guide},
            },
            "runtimeConfig": {
                "aiConnection": auth,
                "heartbeat": dict(heartbeat(role), wakeOnDemand=False),
            },
        },
    )
    a = result["agent"]
    require(
        a["status"] == "pending_approval"
        and result.get("approval")
        and not a["permissions"].get("canCreateAgents"),
        "Hire did not remain pending",
    )
    return {
        "agent": a["id"],
        "status": a["status"],
        "approval": result["approval"]["id"],
    }


def activate(api, team, role, aid, auth, manager):
    cid, pid = team["company_id"], team["project_id"]
    path = "agents/" + aid
    a = api("GET", path)
    require(
        api("GET", "companies/" + cid)["requireBoardApprovalForNewAgents"]
        and a["status"] == "idle"
        and a["companyId"] == cid
        and a["reportsTo"] == manager
        and a["name"] == STAFF[role][0]
        and a["metadata"]["darkroomProjectId"] == pid
        and a["metadata"]["staffRole"] == role
        and a["role"] == STAFF[role][1]
        and a["adapterType"] == "codex_local"
        and a["runtimeConfig"]["aiConnection"] == auth,
        "Wait for approval and configuration verification",
    )
    require(
        any(
            x["type"] == "hire_agent"
            and x["status"] == "approved"
            and x["companyId"] == cid
            and x["payload"].get("agentId") == aid
            for x in api("GET", f"companies/{cid}/approvals")
        ),
        "Missing board approval",
    )
    require(
        matches_config(a["adapterConfig"], profile(pid, role, auth["method"]))
        and not a.get("defaultEnvironmentId")
        and not a["runtimeConfig"].get("env"),
        "Unsafe staff runtime",
    )
    entry = api("GET", path + "/instructions-bundle/file?path=AGENTS.md")
    require(
        entry["content"].strip() == instructions(role).strip(),
        "Review changed instructions",
    )
    members = api("GET", "projects/" + pid + "/access-members")
    grant = {"subjectType": "agent", "subjectId": aid}
    if not any(grant.items() <= m.items() for m in members):
        require(
            not api("GET", path + "/project-access")["projectIds"], "Unexpected project"
        )
        api("POST", "projects/" + pid + "/access-members", grant)
    require(
        api("GET", path + "/project-access")["projectIds"] in ([], [pid])
        and any(
            grant.items() <= m.items()
            for m in api("GET", "projects/" + pid + "/access-members")
        ),
        "Review project access",
    )
    if role == "hr":
        key = "paperclipai/paperclip/paperclip-create-agent"
        if key not in api("GET", path + "/skills")["desiredSkills"]:
            api("POST", path + "/skills/sync", {"mode": "add", "desiredSkills": [key]})
        require(
            key in api("GET", path + "/skills")["desiredSkills"], "Hire skill missing"
        )
    if not permissions(role).items() <= a["permissions"].items():
        api("PATCH", path + "/permissions", permissions(role))
    if a["runtimeConfig"]["heartbeat"] != heartbeat(role):
        api(
            "PATCH",
            path,
            {"runtimeConfig": {**a["runtimeConfig"], "heartbeat": heartbeat(role)}},
        )
    updated = api("GET", path)
    require(
        permissions(role).items() <= updated["permissions"].items()
        and updated["runtimeConfig"]["heartbeat"] == heartbeat(role),
        "Check activated role",
    )
    return {
        "agent": aid,
        "routine": schedule(api, team, aid) if role == "sia" else None,
    }


# Checksums of managed Studio guides from v1.0.0. Preserve any local edits.
PREVIOUS = {
    "pm": "c7f9eda549c4c78fa03c30b0385fa89680e67b1d5e5d8e5abb98966a612f6a2b",
    "developer": "5e1e7b1bfa78be76caa890da43c265647ca0e74e66298fc4bb79a7b63694064c",
    "reviewer": "a96432e1ba81b6b5cb0109e724362a765874b20e7f6b88e5240b5878e98d4d06",
    "designer": "158314b8e4ba8dc4359bd2691a11729cada1f12ee943df38c8f79cbe4e3c37ec",
}


def configure(client, team, apply=False, *, approved_retry=None):
    api = client._request
    cid, pid = team["company_id"], team["project_id"]
    project = api("GET", "projects/" + pid)
    base = "companies/" + cid
    require(set(team["agents"]) == set(NAMES), "Expected installed Studio team")
    validate(client, team, project, migration=True)
    require(
        api("GET", "instance/settings/experimental")["enableIsolatedWorkspaces"],
        "Workspace isolation disabled",
    )
    require(
        not any(
            r["status"] in ("running", "queued", "scheduled_retry")
            for r in api("GET", base + "/heartbeat-runs")
        ),
        "Wait for idle company",
    )
    expected = set(team["agents"].values()) | set(team.get("staff", {}).values())
    members = api("GET", f"projects/{pid}/access-members")
    actual = {m["subjectId"] for m in members if m["subjectType"] == "agent"}
    require(
        actual == expected
        or (approved_retry and actual == expected | {approved_retry}),
        "Review private membership",
    )
    primary = project["primaryWorkspace"]
    require(
        subprocess.run(
            [
                "git",
                "-C",
                primary["cwd"],
                "rev-parse",
                "--verify",
                "--quiet",
                "refs/heads/main^{commit}",
            ],
            stdout=subprocess.DEVNULL,
            check=False,
        ).returncode
        == 0,
        "Missing local main branch",
    )
    policy = worktrees(primary["id"])
    updates = []
    if not api("GET", base)["requireBoardApprovalForNewAgents"]:
        updates.append(("PATCH", base, {"requireBoardApprovalForNewAgents": True}))
    if project["executionWorkspacePolicy"] != policy:
        updates.append(
            ("PATCH", "projects/" + pid, {"executionWorkspacePolicy": policy})
        )
    for role, aid in team["agents"].items():
        path = "agents/" + aid
        agent = api("GET", path)
        require(agent["status"] == "idle", "Wait for idle agents")
        file = path + "/instructions-bundle/file"
        entry = api("GET", file + "?path=AGENTS.md")
        guide = studio_guide(role, instructions(role))
        current = entry["content"].strip()
        if current != guide.strip():
            require(
                sha256(current.encode()).hexdigest() == PREVIOUS[role]
                or current == legacy_guide(role, instructions(role)).strip(),
                "Review local edits to " + role,
            )
            updates.append(
                (
                    "PUT",
                    file,
                    {
                        "path": "AGENTS.md",
                        "content": guide,
                        "baseRevisionId": entry["revision"]["id"],
                    },
                )
            )
        runtime = agent["runtimeConfig"]
        desired = heartbeat(role, parallel=True)
        require(
            runtime["heartbeat"].get("wakeOnDemand") is True, "Review disabled role"
        )
        if (
            agent["adapterConfig"]["timeoutSec"] != TIMEOUTS[role]
            or runtime["heartbeat"] != desired
        ):
            updates.append(
                (
                    "PATCH",
                    path,
                    {
                        "adapterConfig": {"timeoutSec": TIMEOUTS[role]},
                        "runtimeConfig": dict(runtime, heartbeat=desired),
                    },
                )
            )
        if role == "pm" and not agent["permissions"].get("canAssignTasks"):
            updates.append(("PATCH", path + "/permissions", permissions(role)))
    if apply and updates:
        require(actual == expected, "Finish the interrupted hire before a migration")
        for method, path, data in updates:
            api(method, path, data)
        require(not configure(client, team)["changes"], "Settings drift after update")
        native_sync.verify_team(client, team)
    return {
        "version": VERSION,
        "changes": [path for _, path, _ in updates],
        "apply": apply,
    }


def install(client, db, project, apply, hire):
    require(
        os.getenv("DARKROOM_NATIVE_DELIVERY") == "1", "Load the native Studio profile"
    )
    require(
        db.execute(
            "SELECT 1 FROM projects WHERE id=? AND retired=0", (project,)
        ).fetchone(),
        "Unknown active project",
    )
    known = native_sync.mapping(db, project)
    team = native_sync.cached_team(known)
    require(team, "Load the existing Studio mapping")
    retry = known.get("staff-request/" + hire) if hire else None
    report = configure(client, team, apply, approved_retry=retry)
    if not (apply and hire):
        return report
    staff = team.get("staff", {})
    manager = staff.get("research") if hire == "writer" else team["agents"]["pm"]
    require(manager, "Approve the Research Editor first")
    api = client._request
    auth = api("GET", "agents/" + team["agents"]["pm"])["runtimeConfig"]["aiConnection"]
    hire_result = propose(api, team, hire, auth, manager)
    native_sync.remember(db, project, {"staff-request/" + hire: hire_result["agent"]})
    report["hire"] = hire_result
    if hire_result["status"] == "idle":
        aid = hire_result["agent"]
        require(staff.get(hire, aid) == aid, "Conflicting staff receipt")
        report["installed"] = activate(api, team, hire, aid, auth, manager)
        native_sync.remember(db, project, {"staff/" + hire: aid})
        team = native_sync.cached_team(native_sync.mapping(db, project))
        native_sync.verify_team(client, team)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=UUID)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--hire", choices=STAFF)
    args = parser.parse_args()
    client = PaperclipClient.from_env()
    project = str(args.project)
    with _lock(client._locks, "operations/" + project), connect() as db:
        print(json.dumps(install(client, db, project, args.apply, args.hire)))
