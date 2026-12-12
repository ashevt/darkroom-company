"""One ephemeral factory per example; only fixture identities and products are created."""

import os
import socket
import time
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from factory import access, db
from factory.app import app
from factory.engine import Engine
from factory.identity import digest, session_cookie


class World:
    def __enter__(self):
        self.stack = ExitStack()
        try:
            self.area = Path(self.stack.enter_context(TemporaryDirectory()))
            self.stack.enter_context(
                patch.dict(
                    os.environ,
                    {
                        "DARKROOM_DATA": str(self.area),
                        "DARKROOM_ORIGIN": "",
                        "OPENAI_API_KEY": "",
                        "DARKROOM_GITHUB_TOKEN": "",
                        "GH_TOKEN": "",
                        "GITHUB_TOKEN": "",
                        "VERCEL_TOKEN": "",
                        "SUPABASE_ACCESS_TOKEN": "",
                        "DARKROOM_PRODUCT_REPO_ROOT": "",
                        "DARKROOM_LOCAL_GIT_PILOT": "",
                    },
                )
            )
            self.stack.enter_context(
                patch.object(
                    socket.socket,
                    "connect",
                    side_effect=AssertionError("Offline scenario attempted a network connection"),
                )
            )
            db.initialize()
            self.db = db.connect()
            self.stack.callback(self.db.close)
            self.client = TestClient(app, base_url="https://factory.invalid")
            self.stack.callback(self.client.close)
            with self.db:
                for person in ("owner", "lena", "ira", "partner"):
                    self.db.execute(
                        "INSERT INTO people(id,email,name,operator) VALUES(?,?,?,?)",
                        (person, person + "@example.invalid", person, person in ("owner", "partner")),
                    )
                    self.db.execute(
                        "INSERT INTO sessions VALUES(?,?,?,?)",
                        (digest("ses-" + person), person, "csrf-" + person, time.time() + 1200),
                    )
            self.a = access.add_company(self.db, "owner", "Company A", "a")["id"]
            self.b = access.add_company(self.db, "partner", "Company B", "b")["id"]
            self.x = access.add_project(self.db, self.a, "owner", "Project X", "x")["id"]
            self.y = access.add_project(self.db, self.a, "owner", "Project Y", "y")["id"]
            self.z = access.add_project(self.db, self.b, "partner", "Private project Z", "z")["id"]
            self.eng = Engine(self.db)
            return self
        except BaseException:
            self.stack.close()
            raise

    def __exit__(self, *args):
        self.stack.close()

    def request(self, method, path, *, person="owner", data=None, status=200):
        result = self.client.request(
            method,
            path,
            headers={"Cookie": session_cookie + "=ses-" + person, "X-CSRF-Token": "csrf-" + person},
            json=data,
        )
        if result.status_code != status:
            raise AssertionError(
                f"{method} {path} responded {result.status_code}, expected {status}: {result.text[:350]}"
            )
        return (
            result.json()
            if result.headers.get("content-type", "").startswith("application/json")
            else result.text
        )

    def endpoint(self, method, suffix, *, project=None, **kw):
        return self.request(method, "/api/projects/" + (project or self.x) + "/" + suffix, **kw)

    def start(self, goal="Prepare a complete final document", limit="10", person="owner", project=None):
        self.run = self.endpoint(
            "POST",
            "initiatives",
            project=project,
            person=person,
            data={"request": goal, "request_key": "request-1", "run_limit_usd": limit},
        )
        self.key = (self.a if project != self.z else self.b, project or self.x, self.run["id"])
        self.ledger = self.eng.ledger
        return self.run

    def scope(self, outcome="Export a corrected CSV"):
        return {
            "user": "co-founder",
            "outcome": outcome,
            "conditions": "for the agreed test inputs",
            "exclusions": "production filing",
            "example": {
                "given": "the saved amount is 300",
                "when": "the founder corrects it to 350 and exports",
                "then": "CSV contains 350",
                "reference": "founder independently supplied 350",
            },
        }

    def stage(self, role, key, action, body):
        return self.eng.transition(*self.key, role, key, action, body)

    def proposal(self):
        self.card = self.stage("PM", "propose", "propose", self.scope())["decisions"][-1]
        return self.card

    def answer(self, option):
        return self.endpoint(
            "POST",
            f"initiatives/{self.run['id']}/decisions/{self.card['id']}/answer",
            data={"option": option, "answer_key": "answer-" + self.card["id"] + "-" + option},
        )

    def detail(self):
        return self.endpoint("GET", "initiatives/" + self.run["id"])

    def local_product(self):
        """A private Git repository for project X; no deployment or external provider."""
        from factory.local_product_git import LocalProductGit
        from factory.provision import Provisioner

        location = self.area / "products"
        self.stack.enter_context(
            patch.dict(
                os.environ,
                {
                    "DARKROOM_LOCAL_GIT_PILOT": self.a + "/" + self.x,
                    "DARKROOM_PRODUCT_REPO_ROOT": str(location),
                },
            )
        )
        self.product = LocalProductGit(location, (self.a, self.x))
        self.repo = self.product.repository(self.a, self.x)
        self.provision = Provisioner(self.db)
        self.provision._bind(self.a, self.x, "repository", {**self.repo, "status": "ready"})
        return self.product

    def git_merge_meeting(self, record):
        branch = "darkroom/meeting/" + record["source_id"] + "/" + record["revision"][:16]
        sha = self.product.git("rev-parse", branch).stdout.decode().strip()
        old = self.product.head(self.repo, "main")
        self.product.git("update-ref", "refs/heads/main", sha, old)
        return self.endpoint("POST", "knowledge/meetings/" + record["source_id"] + "/refresh")
