"""Run an isolated stock server. The synthetic CLI exercises actual task API calls."""

import argparse
import json
import os
import shutil
import socket
import subprocess as sp
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from deploy.paperclip import bootstrap
from deploy.paperclip import operations as ops
from factory import organization as org
from factory.paperclip import PaperclipClient, PaperclipError
from factory.paperclip_codex import heartbeat


def wait(fetch):
    for _ in range(160):
        value = fetch()
        if value:
            return value
        time.sleep(0.4)
    raise AssertionError("No automatic continuation within 64 seconds")


def check_staging_pause(root, client, team):
    """Exercise the real wake switches, issue statuses, recovery and saved answers."""
    from deploy.paperclip import rehearsal, trial

    cid, pid = team["company_id"], team["project_id"]
    agents = team["agents"]
    info = dict(company=cid, project=pid, roles=list(agents), **agents)
    spec = trial.example("breakdown")
    html = "<!doctype html><html>Fixture</html>"
    digest = trial.sha(html.encode())
    answers = [
        "TIP-3 Given a bill When valid Then show tip",
        "Design",
        "```html\n" + html + "\n```",
        "APPROVE " + digest,
        "ACCEPT " + digest,
    ]
    (root / "trial-answers.json").write_text(
        json.dumps(
            {
                f"{spec.title} · {i} · {label}": answer
                for i, ((_, label, _), answer) in enumerate(
                    zip(spec.stages, answers, strict=True), 1
                )
            }
        )
    )
    api = client._request

    def fixture(method, path, *args, **kwargs):
        row = api(method, path, *args, **kwargs)
        if (
            method == "GET"
            and path.startswith("heartbeat-runs/")
            and row["status"] == "succeeded"
        ):
            row["usageJson"] = {"billingType": "subscription_included"}
        return row

    def states():
        return sorted(
            (item["title"], item["status"])
            for item in api("GET", f"companies/{cid}/issues")
            if item["title"].startswith(spec.title)
        )

    with (
        patch.object(client, "_request", fixture),
        patch.object(trial, "audit", return_value=info),
        patch.object(rehearsal, "audit", return_value=info),
        patch.object(trial, "check_team", return_value=[]),
        patch.object(trial, "image", return_value="image"),
        patch.object(
            trial,
            "check",
            return_value=dict(passed=True, sha256=digest, summary="fixture"),
        ),
        patch.object(
            trial, "preview", return_value="https://fixture.vercel.app"
        ) as publish,
    ):
        try:
            trial.run(client, cid, pid, name="breakdown")
        except RuntimeError as exc:
            assert str(exc).endswith("before staging " + digest), exc
        else:
            raise AssertionError("Unapproved preview")
        publish.assert_not_called()
        assert [s for _, s in states()] == ["backlog", "done", "done", "done"], states()
        result = trial.run(client, cid, pid, name="breakdown", authorized_sha=digest)
        assert trial.run(client, cid, pid, name="breakdown") == result
        publish.assert_called_once()
    assert [s for _, s in states()] == ["done"] * 5
    assert len(api("GET", f"companies/{cid}/heartbeat-runs")) == 5
    print("Staging pause and replay passed on five native assignments", flush=True)


def exercise(root, url, count):
    cfg = dict(
        line.split("=", 1)
        for line in (root / "supervisor.env").read_text().splitlines()
    )
    client = PaperclipClient(url, cfg["PAPERCLIP_BOARD_TOKEN"])
    api = client._request

    def get(path):
        return api("GET", path)

    def post(path, **values):
        return api("POST", path, values)

    api("PATCH", "instance/settings/experimental", {"enableIsolatedWorkspaces": True})
    c = post("companies", name="Rehearsal", requireBoardApprovalForNewAgents=False)[
        "id"
    ]
    b = f"companies/{c}/"
    repo = root / "repo"
    sp.run(["git", "init", "-q", "-b", "main", repo], check=True)
    sp.run(
        [
            "git",
            "-C",
            repo,
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.org",
            "commit",
            "--allow-empty",
            "-qm",
            "base",
        ],
        check=True,
    )
    project = post(
        b + "projects",
        name="Rehearsal",
        visibility="private",
        status="in_progress",
        workspace={"name": "repo", "cwd": str(repo)},
    )
    pid = project["id"]
    pr = "projects/" + pid

    secret = post(b + "secrets", name="OFFLINE_FIXTURE", value="fixture-only")["id"]

    def fixture(*args):
        return {
            "command": str(root / "codex"),
            "cwd": str(repo),
            "engine": "cli",
            "timeoutSec": 1200,
            "dangerouslyBypassApprovalsAndSandbox": False,
            "env": {
                "OPENAI_API_KEY": {
                    "type": "secret_ref",
                    "secretId": secret,
                    "version": "latest",
                }
            },
        }

    ids = {}
    team = {"company_id": c, "project_id": pid, "agents": ids}

    def ready(ident):
        return get("agents/" + ident)["status"] == "idle"

    for role, kind in (
        ("pm", "pm"),
        ("developer", "engineer"),
        ("designer", "designer"),
        ("reviewer", "qa"),
    ):
        a = post(
            b + "agents",
            name=role,
            role=kind,
            runner="legacy",
            reportsTo=ids.get("pm"),
            adapterType="codex_local",
            adapterConfig=fixture(),
            permissions=ops.permissions("pending"),
            instructionsBundle={
                "entryFile": "AGENTS.md",
                "files": {"AGENTS.md": "Prior " + role},
            },
            runtimeConfig={"heartbeat": heartbeat(role)},
        )
        ids[role] = a["id"]
        post(pr + "/access-members", subjectType="agent", subjectId=a["id"])
    wait(lambda: all(ready(i) for i in ids.values()))
    check_staging_pause(root, client, team)
    from hashlib import sha256

    previous = {role: sha256(("Prior " + role).encode()).hexdigest() for role in ids}
    # Synthetic grants, no live budget or owner connection. Exercise all native writes.
    with (
        patch.object(ops, "validate"),
        patch.object(ops.native_sync, "verify_team"),
        patch.object(ops, "PREVIOUS", previous),
    ):
        assert ops.configure(client, team)["changes"]
        assert not get("companies/" + c)["requireBoardApprovalForNewAgents"]
        ops.configure(client, team, True)
        assert not ops.configure(client, team)["changes"]
    print("Reconfigured idle team once", flush=True)

    def reviewed(issue):
        route = "issues/" + issue["id"]
        wait(lambda: get(route)["status"] == "done")
        assert get(route)["executionState"]["lastDecisionOutcome"] == "approved"
        runs = get(route + "/runs")
        assert sum(r["agentId"] == ids["reviewer"] for r in runs) == 1
        return sum(r["agentId"] == ids["pm"] for r in runs)

    for i in range(count):
        (root / "handoff").write_text(
            json.dumps(org.review_issue(team, f"Handoff {i}"))
        )
        ticketfile = root / f"ticket-{i}"
        delegation = post(
            b + "issues",
            title=f"Delegate {i}",
            projectId=pid,
            status="todo",
            assigneeAgentId=ids["pm"],
        )
        wait(ticketfile.exists)
        ticket = json.loads(ticketfile.read_text())
        visits = reviewed(ticket)
        wait(lambda ident=delegation["id"]: get("issues/" + ident)["status"] == "done")
        assert visits > 0
        print("Automatic review", i + 1, "PM runs", visits, flush=True)
    parent = post(b + "issues", title="Deliver", projectId=pid, status="backlog")["id"]
    children = [
        api("POST", b + "issues", row)
        for row in org.changes(team, parent, ["Worktree A", "Worktree B"])
    ]
    for label, x in zip("AB", children, strict=True):
        (root / (label + ".txt.expected")).write_text(x["id"])
    join = api("POST", b + "issues", org.integration(team, parent, children))
    assert join["status"] == "blocked"
    reviewed(join)
    lines = [line.split() for line in (root / "executions").read_text().splitlines()]
    events = [r for r in lines if r[1] in {x["id"] for x in children}]
    assert len({r[2] for r in events}) == 2
    assert max(float(r[0]) for r in events if r[3] == "START") < min(
        float(r[0]) for r in events if r[3] == "END"
    )
    proofs = [r for r in lines if r[3] == "verified"]
    assert [r[4] for r in proofs] == ["in_progress", "in_review"] and proofs[0][
        5
    ] == proofs[1][5]
    print(
        "Parallel changes integrated and independently read at",
        proofs[0][5],
        flush=True,
    )
    assert get("companies/" + c)["requireBoardApprovalForNewAgents"]
    # Only the connection binding is substituted. No subscription or provider call.
    auth = {"method": "subscription"}

    def board(method, path, data=None):
        if (
            method == "POST"
            and path.endswith("/agent-hires")
            or method == "PATCH"
            and "runtimeConfig" in data
        ):
            data["runtimeConfig"].pop("aiConnection", None)
        value = api(method, path, data)
        if method == "GET" and path.startswith("agents/") and path.count("/") == 1:
            value["runtimeConfig"]["aiConnection"] = auth
            # The offline stand-in uses a reference instead of an actual managed subscription.
            cfg = value["adapterConfig"]
            assert cfg["env"]["OPENAI_API_KEY"]["secretId"] == secret
            assert set(cfg["env"]) <= {"CODEX_HOME", "OPENAI_API_KEY"}
            cfg["env"] = fixture()["env"]
        return value

    with patch.object(ops, "profile", fixture):
        for role in ("sia", "hr", "research", "writer"):
            manager = ids["research"] if role == "writer" else ids["pm"]
            x = ops.propose(board, team, role, auth, manager)
            aid = x["agent"]
            assert (
                x["status"] == "pending_approval"
                and ops.propose(board, team, role, auth, manager)["agent"] == aid
            )
            assert not any(m["subjectId"] == aid for m in get(pr + "/access-members"))
            try:
                ops.activate(board, team, role, aid, auth, manager)
            except PaperclipError:
                pass
            else:
                raise AssertionError("Unapproved hire received access")
            post(
                "approvals/" + x["approval"] + "/approve",
                decisionNote="Local synthetic board only",
            )
            wait(lambda ident=aid: ready(ident))
            installed = ops.activate(board, team, role, aid, auth, manager)
            assert installed == ops.activate(board, team, role, aid, auth, manager)
            ids[role] = aid
            print("Approved once", role, flush=True)
    (routine,) = get(b + "routines")
    assert routine["triggers"][0]["nextRunAt"]
    run = post("routines/" + routine["id"] + "/run")
    wait(lambda: get("issues/" + run["linkedIssueId"])["status"] == "done")
    assert get("issues/" + run["linkedIssueId"])["assigneeAgentId"] == ids["sia"]
    print("Weekly routine dispatched", flush=True)


def main(exercise_fn=exercise):
    parser = argparse.ArgumentParser()
    parser.add_argument("server", type=Path)
    parser.add_argument("--reviews", type=int, default=1)
    args = parser.parse_args()
    if not __debug__ or args.reviews < 1:
        parser.error("Enable assertions and request at least one review")
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        bootstrap.initialize(root, url)
        (root / "fixture").write_text("synthetic")
        (root / "url").write_text(url)
        shutil.copyfile(
            Path(__file__).with_name("fixtures") / "organization_codex.py",
            root / "codex",
        )
        (root / "codex").chmod(0o700)
        env = dict(
            line.split("=", 1)
            for line in (root / "paperclip.env").read_text().splitlines()
        )
        env.update(
            HOME=folder,
            PAPERCLIP_HOME=folder,
            PATH=os.environ["PATH"],
            NODE_ENV="production",
        )
        with (root / "server.log").open("w") as log:
            server = sp.Popen(
                ["node", "--preserve-symlinks-main", args.server.resolve()],
                env=env,
                cwd=root,
                stdout=log,
                stderr=log,
            )
            try:
                bootstrap.authorize(root, url)
                exercise_fn(root, url, args.reviews)
            finally:
                server.terminate()
                server.wait(timeout=90)


if __name__ == "__main__":
    main()
