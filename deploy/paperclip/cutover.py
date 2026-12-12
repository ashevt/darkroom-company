"""One-time settings migration. Paperclip runs the resulting agents directly."""

import argparse
import json
import sqlite3
from uuid import UUID

from factory import native_sync
from factory.db import root
from factory.paperclip import PaperclipClient, PaperclipError
from factory.paperclip_codex import binding, check_project, profile, reserved

from .audit import studio
from .company import NAMES


def plan(team, project, connections, policies, *, drift, preview):
    cid = team["company_id"]
    gaps = []
    try:
        check_project(team, project)
    except PaperclipError:
        gaps.append("private isolated project policy")
    if (
        drift
        or set(team["agents"]) != set(NAMES)
        or len(set(team["agents"].values())) != 4
    ):
        gaps.append("role or skill drift")
    if len(connections) != 1:
        gaps.append("select one company connection")
    else:
        try:
            binding(cid, connections[0])
        except PaperclipError:
            gaps.append("foreign project credentials")
    if not reserved(cid, policies):
        gaps.append("missing run reservation")
    if preview is False:
        gaps.append("missing browser evidence")
    return {"action": "keep current team", "project": team["project_id"], "gaps": gaps}


def stage(client, team, connection):
    """Configure idle identities with wakes off. Keep the native configuration history."""
    api = client._request
    cid, pid = team["company_id"], team["project_id"]
    auth = binding(cid, connection)
    base = f"companies/{cid}/"
    check_project(team, api("GET", "projects/" + pid))
    if not reserved(cid, api("GET", base + "budgets/overview")["policies"]):
        raise PaperclipError("Missing run reservation")
    if api("GET", base + "routines") or any(
        r["status"] in ("running", "queued", "scheduled_retry")
        for r in api("GET", base + "heartbeat-runs")
    ):
        raise PaperclipError("Requires an idle company without routines")
    if {a["id"] for a in api("GET", base + "agents")} != set(team["agents"].values()):
        raise PaperclipError("Inspect the company roster")
    changes = {}
    for role, aid in team["agents"].items():
        path = "agents/" + aid
        a = api("GET", path)
        if (
            a["companyId"] != cid
            or a["metadata"]["darkroomProjectId"] != pid
            or a["status"] not in ("idle", "error")
        ):
            raise PaperclipError("Check assignment")
        cfg = profile(pid, role, auth["method"])
        for k in (
            "instructionsFilePath",
            "instructionsRootPath",
            "instructionsEntryFile",
            "instructionsBundleMode",
            "paperclipSkillSync",
        ):
            cfg[k] = a["adapterConfig"][k]
        runtime = {
            "aiConnection": auth,
            "heartbeat": {
                "enabled": False,
                "wakeOnDemand": False,
                "maxConcurrentRuns": 1,
            },
        }
        changes[path] = {
            "adapterType": "codex_local",
            "runner": "legacy",
            "replaceAdapterConfig": True,
            "adapterConfig": cfg,
            "runtimeConfig": runtime,
        }
    for path, body in changes.items():
        api("PATCH", path, body)
    native_sync.verify_team(client, team)


def inspect(client, db, local_project, selected=None, apply=False):
    changes = studio(client, db, local_project)
    team = native_sync.cached_team(native_sync.mapping(db, local_project))
    base = "companies/" + team["company_id"] + "/"

    def read(path):
        return client._request("GET", path)

    connections = read(base + "ai-connections")["connections"]
    pm = read("agents/" + team["agents"]["pm"])
    selected = selected or (pm["runtimeConfig"].get("aiConnection") or {}).get(
        "connectionId"
    )
    if selected:
        connections = [c for c in connections if c["id"] == selected]
    project = read("projects/" + team["project_id"])
    report = plan(
        team,
        project,
        connections,
        read(base + "budgets/overview")["policies"],
        drift=changes,
        preview=None,  # Operator review is separate from the settings audit.
    )
    # A credential being saved does not prove a real run or deployed product.
    if apply:
        if report["gaps"] or pm["adapterType"] != "process":
            raise PaperclipError("Review migration gaps before staging")
        stage(client, team, connections[0])
        report["action"] = "staged with demand disabled"
    report["adapters"] = {
        r: read("agents/" + a)["adapterType"] for r, a in team["agents"].items()
    }
    report["manualChecks"] = [
        "successful native request",
        "browser evidence on product preview",
    ]
    # Never infer provider eligibility from a saved connection or print provider errors.
    for run in read(base + "heartbeat-runs"):
        if run["companyId"] != team["company_id"] or run["agentId"] != pm["id"]:
            continue
        issue = run.get("issueId")
        if issue and read("issues/" + issue).get("projectId") == team["project_id"]:
            report["latestProjectPmRun"] = {
                "id": run["id"],
                "status": run["status"],
                "errorCode": run.get("errorCode"),
            }
            break
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=UUID)
    parser.add_argument("--connection", type=UUID)
    parser.add_argument("--stage", action="store_true")
    args = parser.parse_args()
    with sqlite3.connect(
        (root() / "factory.sqlite3").as_uri() + "?mode=ro", uri=True
    ) as db:
        db.row_factory = sqlite3.Row
        report = inspect(
            PaperclipClient.from_env(),
            db,
            str(args.project),
            str(args.connection) if args.connection else None,
            args.stage,
        )
    print(json.dumps(report))
    if report["gaps"] and not args.stage:
        raise SystemExit(2)
