"""Exercise a real Paperclip projection against a private synthetic Darkroom database."""

import argparse
import contextlib
import os
import sys
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from factory import db as control
from factory.engine import Engine
from factory.native_sync import sync_run
from factory.paperclip import PaperclipClient


def run(state, key):
    env = dict(line.split("=", 1) for line in (state / "supervisor.env").read_text().splitlines())
    client = PaperclipClient(env["PAPERCLIP_API_URL"], env["PAPERCLIP_BOARD_TOKEN"], state / "locks")
    os.environ["DARKROOM_DATA"] = str(state / "synthetic-darkroom")
    control.initialize()
    company, project = [
        str(uuid5(NAMESPACE_URL, f"darkroom/smoke/{key}/{kind}")) for kind in ("company", "project")
    ]
    founder = "synthetic-operator"
    with contextlib.closing(control.connect()) as db:
        with db:
            db.execute(
                "INSERT OR IGNORE INTO people(id,email,name) VALUES(?,?,?)",
                (founder, "smoke@darkroom.invalid", founder),
            )
            db.execute(
                "INSERT OR IGNORE INTO companies VALUES(?,?,?,?,?)",
                (company, "Mirror verification", founder, key, 0),
            )
            db.execute(
                "INSERT OR IGNORE INTO projects(id,company,name,request_key,created) VALUES(?,?,?,?,?)",
                (project, company, "Prototype verification", key, 0),
            )
        engine = Engine(db)
        run = engine.start(company, project, founder, key, "Show a corrected total", "0")
        args = (company, project, run["id"])

        def sync():
            result = sync_run(db, *args, client=client)
            remote = client._request("GET", "issues/" + result["issue_id"])
            assert remote["projectId"] == result["project_id"], "wrong native project"
            return result

        first = sync()
        if run["status"] != "completed":
            proposal = {
                "user": "the founder",
                "outcome": "See the corrected total",
                "conditions": "using a fixture",
                "exclusions": "live submissions",
                "example": {"given": "300", "when": "set 350", "then": "display 350"},
            }
            proposed = engine.transition(*args, "PM", "scope", "propose", proposal)
            assert sync()["native_status"] == "blocked"
            engine.answer(
                *args,
                proposed["decisions"][0]["id"],
                founder,
                "approve",
                "scope-answer",
            )
            assert sync()["native_status"] == "todo"
            child = engine.add_subtask(*args, "PM", "dev", "Create the view", "Developer")
            nested = engine.add_subtask(
                *args,
                "PM",
                "check",
                "Check the view",
                "Developer",
                parent_id=child["id"],
                depends_on=[child["id"]],
            )
            sync()
            for item in (child, nested):
                engine.complete_subtask(*args, item["id"], "Developer")
            sync()
            preview = "https://fixture.example/test"
            engine.transition(
                *args,
                "Developer",
                "revision",
                "submit",
                {
                    "revision": "123a",
                    "preview_url": preview,
                    "pr_url": "https://github.com/example/example/pull/1",
                    "summary": "Added total",
                },
            )
            engine.transition(
                *args,
                "Reviewer",
                "approval",
                "review",
                {
                    "approved": True,
                    "revision": "123a",
                    "evidence": "Read the updated display",
                },
            )
            engine.transition(
                *args,
                "PM",
                "acceptance",
                "accept",
                {
                    "revision": "123a",
                    "preview_url": preview,
                    "observed": "Display reads 350",
                    "limitations": "Fixture only",
                },
            )
        assert sync()["native_status"] == "done"
        assert first["issue_id"] == sync()["issue_id"], "duplicate native delivery"
    print("Native decision, dependency, terminal review and replay verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--smoke-key", default="factory-mirror-v1")
    args = parser.parse_args()
    run(args.state.resolve(), args.smoke_key)
