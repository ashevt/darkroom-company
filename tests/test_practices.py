import json
import sqlite3
import unittest

from factory.knowledge import KnowledgeError
from factory.practices import Practices


class PracticeTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.addCleanup(self.db.close)
        self.a = Practices(self.db, "team-a", "tax")
        self.b = Practices(self.db, "team-b", "budget")
        self.c = Practices(self.db, "team-c", "sports")

    def test_explicit_transfer_does_not_copy_origin_records_or_private_evidence(self):
        key = "immutable"
        p = self.a.share(
            "team-b", "stable scope", "Pair each accepted clause with a check.", key, "private-owner-id"
        )
        self.assertEqual(
            p,
            self.a.share(
                "team-b",
                "stable scope",
                "Pair each accepted clause with a check.",
                key,
                "private-owner-id",
            ),
        )
        self.assertEqual("stable scope", self.b.shared()[0]["title"])
        self.assertEqual([], self.c.shared())
        self.assertNotIn("private-owner-id", json.dumps(self.b.shared()))
        self.assertNotIn("team-a", json.dumps(self.b.shared()))
        with self.assertRaises(KnowledgeError):
            self.a.share(
                "team-b",
                "credentials",
                "Token sk-proj-1234567890123456789",
                key + "2",
                "private-owner-id",
            )
        with self.assertRaises(KnowledgeError):
            self.b.revoke(p["id"], "member")
        self.a.revoke(p["id"], "private-owner-id")
        self.assertEqual([], self.b.shared())

    def test_adoption_is_separate_idempotent_and_cites_verified_project_files(self):
        sha = "a" * 40
        source = {
            "source_id": "meeting",
            "revision": "d" * 64,
            "card_url": "/api/projects/tax/knowledge/files/" + sha + "/knowledge/card",
            "audience": "project",
        }
        files = {
            "docs/policy.md": "Use synthetic data.",
            "specs/ingest.feature": "Then test data passes.",
        }

        def lookup(rev):
            return {"revision": sha, "files": files}

        fields = {
            "source_id": "meeting",
            "source_revision": "d" * 64,
            "revision": sha,
            "changed_path": "docs/policy.md",
            "verification_path": "specs/ingest.feature",
            "result": "Reviewed synthetic example; passed.",
            "request_key": "r1",
        }

        def accept(*args):
            return source

        a = self.a.adopt(fields, "operator", accept, lookup)
        self.assertEqual(a, self.a.adopt(fields, "operator", accept, lookup))
        self.assertEqual(sha, a["revision"])
        self.assertEqual(1, len(self.a.adoptions()))
        self.assertFalse(self.b.adoptions())
        with self.assertRaises(KnowledgeError):
            self.a.adopt(
                {**fields, "changed_path": "docs/missing.md", "request_key": "other"},
                "operator",
                accept,
                lookup,
            )
