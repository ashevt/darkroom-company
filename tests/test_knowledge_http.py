"""Source receipts and decision citations through the normal project API."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

from factory import access
from factory.app import app
from factory.db import connect, initialize
from factory.identity import actor
from factory.local_product_git import LocalProductGit
from factory.provision import Provisioner


class KnowledgeHTTPTests(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.root = Path(area.name)
        cfg = patch.dict(os.environ, {"DARKROOM_DATA": area.name})
        cfg.start()
        self.addCleanup(cfg.stop)
        initialize()
        self.db = connect()
        self.addCleanup(self.db.close)
        with self.db:
            for name in ("owner", "friend", "other"):
                self.db.execute(
                    "INSERT INTO people(id,email,name) VALUES(?,?,?)",
                    (name, name + "@example.invalid", name),
                )
        self.company = access.add_company(self.db, "owner", "Company", "unique")["id"]
        self.project = access.add_project(self.db, self.company, "owner", "Product", "unique")["id"]
        with self.db:
            self.db.execute("INSERT INTO project_members VALUES(?,?,'member')", (self.project, "friend"))
        self.url = f"/api/projects/{self.project}/knowledge"
        self.active = "owner"
        app.dependency_overrides[actor] = lambda: {"id": self.active, "operator": self.active == "owner"}
        self.addCleanup(app.dependency_overrides.pop, actor)
        self.http = TestClient(app)
        self.addCleanup(self.http.close)

    def test_source_acl_error_status_and_scope_lookup(self):
        data = {
            "title": "Private minute",
            "text": "Internal scope for two products.",
            "source_id": "meeting",
            "readers": ["owner"],
            "approved_summary": "An estimate is pending.",
        }
        first = self.http.post(self.url + "/meetings", json=data).json()
        self.assertEqual("stored_locally", first["status"])
        bad = {
            **data,
            "title": "Cite",
            "source_id": "other",
            "conclusions": [
                {"text": "Approved scope", "kind": "decision", "decision_id": "missing", "paragraph": 1}
            ],
        }
        self.assertEqual(404, self.http.post(self.url + "/meetings", json=bad).status_code)
        self.active = "friend"
        self.assertEqual(404, self.http.get(first["source_url"]).status_code)
        self.assertEqual(
            "Meeting summary", self.http.get(self.url + "/meetings/meeting").json()["title"]
        )
        self.assertEqual(1, len(self.http.get(self.url + "/context", params={"q": "estimate"}).json()))
        self.active = "other"
        self.assertEqual(404, self.http.get(self.url + "/meetings/meeting").status_code)
        self.assertTrue(
            (self.root / "knowledge" / self.company / self.project / "receipts.sqlite3").is_file()
        )

    def test_binding_waits_for_the_project_base_then_confirms_at_specific_revision(self):
        repo_root = self.root / "products"
        provider = Provisioner(self.db)
        product = LocalProductGit(repo_root, (self.company, self.project))
        binding = product.repository(self.company, self.project)
        provider._bind(self.company, self.project, "repository", {**binding, "status": "ready"})
        with patch.dict(
            os.environ,
            {
                "DARKROOM_LOCAL_GIT_PILOT": f"{self.company}/{self.project}",
                "DARKROOM_PRODUCT_REPO_ROOT": str(repo_root),
            },
        ):
            first = self.http.post(
                self.url + "/meetings",
                json={"title": "Kickoff", "text": "Agreed to start with CSV.", "source_id": "kickoff"},
            ).json()
            self.assertEqual("awaiting_merge", first["status"])
            branch = "refs/heads/darkroom/meeting/kickoff/" + first["revision"][:16]
            sha = product.git("rev-parse", branch).stdout.decode().strip()
            product.git("update-ref", "refs/heads/main", sha)
            latest = self.http.post(self.url + "/meetings/kickoff/refresh").json()
            self.assertEqual("published", latest["status"])
            self.assertEqual(sha, latest["published_commit"])
            self.assertEqual("Agreed to start with CSV.", self.http.get(latest["source_url"]).text)
            self.assertIn("Kickoff", self.http.get(latest["card_url"]).text)
