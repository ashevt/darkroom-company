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

    def test_remote_publication_is_supervised_and_attached_to_one_initiative(self):
        from factory.knowledge import KnowledgeStore
        from factory.knowledge_delivery import advance_knowledge

        run = self.http.post(
            f"/api/projects/{self.project}/initiatives", json={"request": "Use the kickoff agreement."}
        ).json()
        provider = Provisioner(self.db)
        provider._bind(
            self.company,
            self.project,
            "repository",
            {
                "url": "https://github.com/example/project",
                "full_name": "example/project",
                "id": "123",
                "default_branch": "main",
                "status": "ready",
            },
        )
        calls = []

        def publish(kb, row):
            self.assertEqual("knowledge-publisher", kb.actor)
            calls.append(kb._files(row))
            return (
                ("awaiting_merge", "https://github.com/example/project/pull/1", None)
                if len(calls) == 1
                else ("published", "https://github.com/example/project/pull/1", "e" * 40)
            )

        with patch.object(KnowledgeStore, "_publish", publish):
            data = {
                "title": "Private investor conversation",
                "text": "Private fund ticket.",
                "readers": ["owner"],
                "approved_summary": "Use the agreed estimate.",
                "source_id": "kickoff",
                "initiative_id": run["id"],
            }
            first = self.http.post(self.url + "/meetings", json=data).json()
            self.assertEqual("pending_publication", first["status"])
            self.assertFalse(calls)
            self.assertEqual(
                first["commit"], self.http.post(self.url + "/meetings", json=data).json()["commit"]
            )
            self.assertTrue(advance_knowledge(self.db))
            self.assertEqual(1, len(calls))
            self.assertNotIn("Private fund ticket.", str(calls))
            self.assertFalse(advance_knowledge(self.db))
            waiting = self.http.post(self.url + "/meetings/" + first["source_id"] + "/refresh").json()
            self.assertEqual("awaiting_merge", waiting["status"])
            self.assertEqual(1, len(calls))
            self.assertTrue(advance_knowledge(self.db))
            self.active = "friend"
            cards = self.http.get(f"/api/projects/{self.project}/initiatives/{run['id']}").json()[
                "knowledge"
            ]
            self.assertEqual(1, len(cards))
            self.assertEqual("published", cards[0]["status"])
            self.assertEqual("e" * 40, cards[0]["published_commit"])
            self.assertIsNone(cards[0]["source_url"])
            self.assertFalse(advance_knowledge(self.db))

    def test_terminal_summary_once_and_private_only_source_has_no_job(self):
        from factory.engine import Engine
        from factory.knowledge_delivery import advance_knowledge

        run = self.http.post(
            f"/api/projects/{self.project}/initiatives", json={"request": "Calculate test estimate."}
        ).json()
        data = {
            "title": "Private",
            "text": "Secret original.",
            "readers": ["owner"],
            "source_id": "secret",
            "initiative_id": run["id"],
        }
        private = self.http.post(self.url + "/meetings", json=data).json()
        self.assertEqual("restricted", private["status"])
        self.assertFalse(advance_knowledge(self.db))
        Engine(self.db).transition(
            self.company,
            self.project,
            run["id"],
            "PM",
            "partial",
            "partial",
            {"reason": "No rates supplied.", "resume_when": "Owner supplies the agreed rate."},
        )
        self.assertTrue(advance_knowledge(self.db))
        self.assertFalse(advance_knowledge(self.db))
        self.active = "friend"
        scope = self.http.get(f"/api/projects/{self.project}/initiatives/{run['id']}").json()
        self.assertEqual(1, len(scope["knowledge"]))
        self.assertEqual("delivery_result", scope["knowledge"][0]["kind"])
        self.assertIn("No rates supplied.", self.http.get(scope["knowledge"][0]["source_url"]).text)
        self.assertNotIn("Secret original.", str(scope["knowledge"]))

    def test_lost_remote_ack_reuses_one_git_branch_and_confirmed_source_never_downgrades(self):
        from factory.knowledge import KnowledgeError, KnowledgeStore
        from factory.knowledge_delivery import advance_knowledge

        product = LocalProductGit(self.root / "actual-product", (self.company, self.project))
        product.repository(self.company, self.project)
        Provisioner(self.db)._bind(
            self.company,
            self.project,
            "repository",
            {
                "url": "https://github.com/example/product",
                "full_name": "example/product",
                "id": "123",
                "default_branch": "main",
                "status": "ready",
            },
        )
        original_publish = KnowledgeStore._publish
        responses = []

        def remote_git(kb, row):
            self.assertEqual("knowledge-publisher", kb.actor)
            with patch.object(kb, "remote", str(product.directory)), patch.object(kb, "github", None):
                status, ref, rev = original_publish(kb, row)
            responses.append(status)
            if len(responses) == 1:
                raise KnowledgeError("Provider response lost.", 503)
            return status, ("https://github.com/example/product/pull/1" if ref is None else ref), rev

        with patch.object(KnowledgeStore, "_publish", remote_git):
            payload = {
                "source_id": "private-secret-acquirer-name",
                "title": "Private M&A call",
                "text": "Confidential source.",
                "approved_summary": "One approved method.",
                "readers": ["owner"],
            }
            first = self.http.post(self.url + "/meetings", json=payload).json()
            self.assertNotIn("private-secret-acquirer-name", first["card_path"])
            self.assertTrue(advance_knowledge(self.db))
            self.assertEqual(
                "failed", self.http.get(self.url + "/meetings/" + first["source_id"]).json()["status"]
            )
            self.assertFalse(advance_knowledge(self.db))
            self.http.post(self.url + "/meetings/" + first["source_id"] + "/refresh")
            self.assertTrue(advance_knowledge(self.db))
            branches = (
                product.git("for-each-ref", "--format=%(refname)", "refs/heads/darkroom/meeting")
                .stdout.decode()
                .splitlines()
            )
            self.assertEqual(1, len(branches))
            self.assertNotIn("private-secret-acquirer-name", branches[0])
            revision = product.git("rev-parse", branches[0]).stdout.decode().strip()
            product.git("update-ref", "refs/heads/main", revision)
            self.http.post(self.url + "/meetings/" + first["source_id"] + "/refresh")
            self.assertTrue(advance_knowledge(self.db))
            confirmed = self.http.post(self.url + "/meetings/" + first["source_id"] + "/refresh").json()
            self.assertEqual("published", confirmed["status"])
            self.assertEqual(revision, confirmed["published_commit"])
            self.assertFalse(advance_knowledge(self.db))
