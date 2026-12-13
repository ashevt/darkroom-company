"""Explicitly configure the reference project for native, on-demand delivery."""

import argparse
import json
from pathlib import Path
from uuid import UUID

from factory.organization import review_issue
from factory.paperclip import PaperclipClient, reference_agent_ids
from factory.paperclip_accounts import checked_choice
from factory.paperclip_codex import (
    ASTRA_CODEX,
    check_project,
    heartbeat,
    matches_config,
    profile,
    workspace,
)

from .operations import permissions
from .pilot import PLAN, lab_guide, require, role_template

HERE = Path(__file__).parent


def connected_profile(pid, role):
    return profile(pid, role, "subscription")


def guide(role, cid, pid):
    text = (HERE.parents[1] / "roles" / (role + ".md")).read_text().strip()
    text += "\n\n" + (HERE.parents[1] / "roles/evidence.md").read_text().strip()
    text += "\n\n" + (HERE.parents[1] / "roles/application.md").read_text().strip()
    text += "\n\n" + (HERE / "preview-team.md").read_text().strip()
    if role == "pm":
        ids = reference_agent_ids(cid)
        design = dict(
            projectId=pid,
            parentId="rootId",
            status="todo",
            title="Design",
            assigneeAgentId=ids["designer"],
            description="Design criteria for the example",
        )
        dev = review_issue(
            {"agents": ids, "project_id": pid}, "Implementation", "developer"
        )
        dev.update(
            parentId="rootId",
            description="Implement the example using the approved design",
        )
        text += "\n\n" + json.dumps([design, dev], indent=2)
    return text + "\n"


def policy(wid):
    return dict(
        enabled=True,
        allowIssueOverride=False,
        defaultMode="shared_workspace",
        sharedWorkspaceConcurrency="serialize",
        defaultProjectWorkspaceId=wid,
        workspaceStrategy={"type": "project_primary"},
    )


def inspect(api, cid, pid):
    ids = reference_agent_ids(cid)
    base = f"companies/{cid}/"
    project = api("GET", "projects/" + pid)
    require(
        project["companyId"] == cid and project["visibility"] == "private",
        "Check project",
    )
    require(
        api("GET", "companies/" + cid)["requireBoardApprovalForNewAgents"],
        "Check hiring policy",
    )
    require(
        {a["id"] for a in api("GET", base + "agents")} == set(ids.values()),
        "Check reference team",
    )
    require(
        any(
            p["companyId"] == cid
            and p["scopeId"] == cid
            and p["scopeType"] == "company"
            and p["metric"] == "billed_cents"
            and p["isActive"]
            and p["amount"] > 0
            and p["hardStopEnabled"]
            and p["unpricedUsagePolicy"] == "block"
            for p in api("GET", base + "budgets/overview")["policies"]
        ),
        "Check company budget",
    )
    members = api("GET", "projects/" + pid + "/access-members")
    require(
        {m["subjectId"] for m in members if m["subjectType"] == "agent"}
        == set(ids.values()),
        "Check project roster",
    )
    grants = api("GET", base + "ai-connections")["connections"]
    rows = {}
    payers = set()
    for role, ident in ids.items():
        path = "agents/" + ident
        agent = api("GET", path)
        runtime = agent["runtimeConfig"]
        auth = runtime["aiConnection"]
        payers.add((checked_choice(cid, auth, grants), auth.get("grantId")))
        require(
            agent["companyId"] == cid
            and agent["adapterType"] == "codex_local"
            and agent["name"] == role_template(role)["name"]
            and agent.get("reportsTo") == (None if role == "pm" else ids["pm"])
            and api("GET", path + "/project-access")["projectIds"] in ([], [pid])
            and auth["method"] == "subscription"
            and auth.get("provider") == "openai"
            and not runtime.get("env")
            and not runtime["heartbeat"]["enabled"]
            and not agent["permissions"].get("canCreateAgents")
            and not agent["permissions"].get("canCreateSkills"),
            "Check " + role,
        )
        entry = api("GET", path + "/instructions-bundle/file?path=AGENTS.md")
        require(
            entry["isEntryFile"] and entry["revision"]["agentId"] == ident,
            "Check guide",
        )
        rows[role] = (path, agent, entry)
    require(len(payers) == 1, "Check payer consistency across roles")
    return project, rows


def audit(api, cid, pid, *, demand=True):
    project, rows = inspect(api, cid, pid)
    check_project({"company_id": cid, "project_id": pid}, project)
    require(
        project["executionWorkspacePolicy"]
        == policy(project["primaryWorkspace"]["id"]),
        "Check serialization",
    )
    for role, (_, agent, entry) in rows.items():
        require(
            matches_config(agent["adapterConfig"], connected_profile(pid, role))
            and not agent.get("defaultEnvironmentId")
            and agent["permissions"] == dict(permissions(role), authorizationPolicy={})
            and agent["runtimeConfig"]["heartbeat"]
            == dict(heartbeat(role), wakeOnDemand=demand)
            and entry["content"].strip() == guide(role, cid, pid).strip(),
            "Check connected " + role,
        )
    return dict(company=cid, project=pid, **reference_agent_ids(cid))


def configure(client, cid, pid):
    from .audit import check_team
    from .rehearsal import audit as offline

    api = client._request
    project, rows = inspect(api, cid, pid)
    require(
        not check_team(
            client, dict(company_id=cid, agents=reference_agent_ids(cid)), lab=True
        ),
        "Check skills",
    )
    require(
        all(a["status"] == "idle" for _, a, _ in rows.values()), "Wait for idle roles"
    )
    if (
        project["executionWorkspacePolicy"]
        == PLAN["project"]["executionWorkspacePolicy"]
    ):
        old = offline(client)
        require(
            (old["company"], old["project"]) == (cid, pid), "Check offline reference"
        )
    else:
        check_project({"company_id": cid, "project_id": pid}, project)
    for role, (_, _agent, entry) in rows.items():
        require(
            entry["content"].strip()
            in (lab_guide(role).strip(), guide(role, cid, pid).strip()),
            "Review existing " + role + " instructions",
        )
    # Disable demand until all four profiles and the shared workspace agree.
    for path, agent, _ in rows.values():
        api(
            "PATCH",
            path,
            {
                "runtimeConfig": dict(
                    agent["runtimeConfig"],
                    heartbeat=dict(heartbeat("pm"), wakeOnDemand=False),
                )
            },
        )
    path = "projects/" + pid
    workspaces = api("GET", path + "/workspaces")
    if not workspaces:
        workspaces = [
            api(
                "POST",
                path + "/workspaces",
                dict(name="Prototype workspace", cwd=workspace(pid), isPrimary=True),
            )
        ]
    (ws,) = workspaces
    require(
        ws["cwd"] == workspace(pid) and not ws.get("repoUrl"), "Check local workspace"
    )
    api("PATCH", path, {"executionWorkspacePolicy": policy(ws["id"])})
    for role, (path, _agent, entry) in rows.items():
        api(
            "PATCH",
            path + "/permissions",
            dict(permissions(role), authorizationPolicy={}),
        )
        api(
            "PATCH",
            path,
            {
                "adapterConfig": connected_profile(pid, role),
                "defaultEnvironmentId": None,
            },
        )
        content = guide(role, cid, pid)
        if entry["content"].strip() != content.strip():
            api(
                "PUT",
                path + "/instructions-bundle/file",
                dict(
                    path="AGENTS.md",
                    content=content,
                    baseRevisionId=entry["revision"]["id"],
                ),
            )
    audit(api, cid, pid, demand=False)
    for role, (path, agent, _) in rows.items():
        api(
            "PATCH",
            path,
            {"runtimeConfig": dict(agent["runtimeConfig"], heartbeat=heartbeat(role))},
        )
    return audit(api, cid, pid)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("company", type=UUID)
    parser.add_argument("project", type=UUID)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    client = PaperclipClient.from_env()
    cid, pid = str(args.company), str(args.project)
    if args.apply:
        # Check existence only. Never run a checkout's Git commands as the supervisor.
        folder = Path(workspace(pid))
        require(
            not folder.is_symlink() and (folder / ".git" / "HEAD").is_file(),
            "Run prepare-workspace first",
        )
        require(ASTRA_CODEX.is_file(), "Run prepare-pm first")
        configure(client, cid, pid)
    else:
        audit(client._request, cid, pid)
    print("Native prototype team verified.")
