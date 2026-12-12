"""Read-only migration report for a product project. Never import the lab payer."""

import argparse
import json
import sqlite3
from uuid import UUID

from factory import native_sync
from factory.db import root
from factory.paperclip import PaperclipClient

from .audit import studio
from .company import NAMES
from .pilot import PLAN, role_template


def scoped_sandbox(env, refs, cid, pid):
    cfg = env.get("config") or {}
    expected = PLAN["environment"]["config"]
    return (
        env.get("driver") == "sandbox"
        and env.get("status") == "active"
        and not env.get("envVars")
        and cfg.get("tags") == ["dr-" + pid]
        and all(
            cfg.get(k) == expected[k]
            for k in ("provider", "image", "reuseLease", "setupScript")
        )
        and not any(
            cfg.get(k)
            for k in (
                "env",
                "sourceVm",
                "integrations",
                "command",
                "prompt",
                "sshIdentityFile",
            )
        )
        and len(refs) == 2
        and {r["configPath"] for r in refs} == {"apiKey", "sshPrivateKey"}
        and all(r["companyId"] == cid and r["status"] == "active" for r in refs)
    )


def plan(team, project, connections, environments, *, drift, task_cap, preview):
    """Describe the required native profile, without secret references or write authority."""
    cid, pid = team["company_id"], team["project_id"]
    gaps = []
    if (
        project.get("id") != pid
        or project.get("companyId") != cid
        or project.get("visibility") != "private"
        or project.get("executionWorkspacePolicy")
        != PLAN["project"]["executionWorkspacePolicy"]
    ):
        gaps.append("private isolated project policy")
    if (
        drift
        or set(team["agents"]) != set(NAMES)
        or len(set(team["agents"].values())) != 4
    ):
        gaps.append("role or skill drift")
    if not any(
        c.get("companyId") == cid
        and c.get("provider") == "openai"
        and c.get("method") == "api_key"
        and c.get("ownership") == "shared"
        and c.get("status") == "connected"
        and c.get("id")
        and c.get("grantId")
        for c in connections
    ):
        gaps.append("missing company API grant")
    if not any(scoped_sandbox(e, refs, cid, pid) for e, refs in environments):
        gaps.append(
            "foreign project credentials"
            if any(r.get("companyId") != cid for _, refs in environments for r in refs)
            else "missing project sandbox"
        )
    if task_cap is not True:
        gaps.append("no task spending limit")
    if preview is not True:
        gaps.append("missing browser evidence")
    return {
        "action": "keep current team",
        "project": pid,
        "sandboxTag": "dr-" + pid,
        "target": {role: role_template(role)["adapterType"] for role in NAMES},
        "gaps": gaps,
    }


def inspect(client, db, local_project):
    changes = studio(client, db, local_project)
    team = native_sync.cached_team(native_sync.mapping(db, local_project))
    base = "companies/" + team["company_id"] + "/"

    def read(path):
        return client._request("GET", path)

    environments = []
    for e in read(base + "environments"):
        if e["driver"] == "sandbox":
            refs = read("environments/" + e["id"] + "/secret-refs")["refs"]
            environments.append((e, refs))
    # The pinned adapter has no task reservation hook. A Lab check cannot
    # qualify another company's repository, preview or cost enforcement.
    return plan(
        team,
        read("projects/" + team["project_id"]),
        read(base + "ai-connections")["connections"],
        environments,
        drift=changes,
        task_cap=False,
        preview=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=UUID)
    args = parser.parse_args()
    with sqlite3.connect(
        (root() / "factory.sqlite3").as_uri() + "?mode=ro", uri=True
    ) as db:
        db.row_factory = sqlite3.Row
        report = inspect(PaperclipClient.from_env(), db, str(args.project))
    print(json.dumps(report))
    if report["gaps"]:
        raise SystemExit(2)
