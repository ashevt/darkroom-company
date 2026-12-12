#!/usr/bin/env python3
"""Offline CLI double. Only runs inside a new, disposable loopback instance."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib import error, request

if "--version" in sys.argv:
    print("codex-cli 0.177.1")
    sys.exit()
if "exec" not in sys.argv:
    sys.exit(1)
root = Path(__file__).resolve().parent
assert (root / "fixture").read_text() == "synthetic"


def log(*s):
    with open(root / "executions", "a") as f:
        print(
            round(time.time(), 2),
            os.getenv("PAPERCLIP_TASK_ID"),
            os.getcwd(),
            *s,
            file=f,
        )


log("START")
prompt = sys.stdin.read()
print(
    json.dumps(
        {"type": "item.completed", "item": {"type": "agent_message", "text": "hello"}}
    ),
    flush=True,
)
if "Respond with hello" in prompt:
    sys.exit()
env = os.environ
task = env.get("PAPERCLIP_TASK_ID")


def call(method, route, body=None):
    req = request.Request(
        env["PAPERCLIP_API_URL"] + "/api/" + route,
        method=method,
        headers={
            "Authorization": "Bearer " + env["PAPERCLIP_API_KEY"],
            "Content-Type": "application/json",
            "X-Paperclip-Run-Id": env["PAPERCLIP_RUN_ID"],
        },
        data=json.dumps(body).encode() if body else None,
    )
    try:
        return json.load(request.urlopen(req, timeout=8))
    except error.HTTPError as e:
        log("error", e.code, e.read()[:160])
        raise


if task:
    assert env["PAPERCLIP_API_URL"] == (root / "url").read_text()
    path = "issues/" + task
    issue = call("GET", path)
    # Offline agents return their work without mutating a Paperclip task.
    fixture_answers = root / "trial-answers.json"
    if fixture_answers.exists():
        answer = json.loads(fixture_answers.read_text()).get(issue["title"])
        if answer:
            print(
                json.dumps(
                    {
                        "type": "item.completed",
                        "item": {"type": "agent_message", "text": answer},
                    }
                )
            )
            print(
                json.dumps(
                    {
                        "type": "turn.completed",
                        "usage": {
                            "input_tokens": 5,
                            "cached_input_tokens": 0,
                            "output_tokens": 2,
                        },
                    }
                )
            )
            sys.exit()
    log("role", env.get("PAPERCLIP_WAKE_REASON"), issue["status"])
    if (
        issue["title"].startswith("Delegate ")
        and not (root / ("ticket-" + issue["title"].split()[1])).exists()
    ):
        data = json.loads((root / "handoff").read_text())
        child = call(
            "POST",
            "companies/" + issue["companyId"] + "/issues",
            dict(data, parentId=task),
        )
        (root / ("ticket-" + issue["title"].split()[1])).write_text(json.dumps(child))
        sys.exit(0)
    if issue["title"].startswith("Worktree"):
        time.sleep(4)
        name = issue["title"].split()[1] + ".txt"
        assert name in ("A.txt", "B.txt")
        Path(name).write_text(task)
        subprocess.run(["git", "add", name], check=True)
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=test@example.org",
                "commit",
                "-qm",
                task,
            ],
            check=True,
        )
        (root / (name + ".ref")).write_text(
            subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        )
    if issue["title"] == "Verify the combined revision":
        for name in ("A.txt", "B.txt"):
            ref = (root / (name + ".ref")).read_text()
            if issue["status"] != "in_review":
                subprocess.run(
                    [
                        "git",
                        "-c",
                        "user.name=Fixture",
                        "-c",
                        "user.email=test@example.org",
                        "merge",
                        "--no-edit",
                        ref,
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                )
            assert Path(name).read_text() == (root / (name + ".expected")).read_text()
        log(
            "verified",
            issue["status"],
            subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        )
    call(
        "PATCH",
        path,
        {"status": "done", "comment": "Reviewed independently. Verified artifact."},
    )
log("END")
print(
    json.dumps(
        {
            "type": "turn.completed",
            "usage": {"input_tokens": 5, "cached_input_tokens": 0, "output_tokens": 2},
        }
    )
)
