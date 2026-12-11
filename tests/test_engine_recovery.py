"""DR-5.9 and DR-4.2 use actual SQLite backup, authorization, and Git objects."""

import contextlib
import io
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi import HTTPException

from factory import access, db, recovery
from factory.engine import Engine, WorkflowError
from factory.identity import digest, invited_person
from factory.ledger import BudgetError
from factory.local_product_git import LocalProductGit
from factory.operator import main
from factory.provision import Provisioner


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.live = self.base / "live"
        self.snapshot = self.base / "snapshot"
        self.restore = self.base / "restore"
        env = patch.dict(
            os.environ, {"DARKROOM_DATA": str(self.live), "DARKROOM_ORIGIN": "https://factory.example"}
        )
        env.start()
        self.addCleanup(env.stop)
        db.initialize()
        self.conn = db.connect()
        self.addCleanup(self.conn.close)
        with db.write(self.conn):
            self.a = invited_person(self.conn, "a@example.test", owner=True)["id"]
            self.b = invited_person(self.conn, "b@example.test", owner=True)["id"]
        self.company = access.add_company(self.conn, self.a, "A", "a")["id"]
        self.project = access.add_project(self.conn, self.company, self.a, "Project A", "a")["id"]
        other = access.add_company(self.conn, self.b, "B", "b")["id"]
        access.add_project(self.conn, other, self.b, "Project B", "b")
        self.eng = Engine(self.conn)
        run = self.eng.start(self.company, self.project, self.a, "run", "Export a tax form")
        self.scope = (self.company, self.project, run["id"])

    def seed_history(self):
        self.eng.ledger.reserve(*self.scope, "PM", "bounded", "OpenAI", "demo", "0.2")
        self.eng.ledger.settle(*self.scope, "bounded", "receipt", "demo", 12, 2, 3, "0.10")
        proposal = {
            "user": "founder",
            "conditions": "test filing",
            "outcome": "export",
            "exclusions": "filing with IRS",
            "example": {"given": "form", "when": "save", "then": "CSV", "reference": "founder"},
        }
        scope = self.eng.transition(*self.scope, "PM", "scope", "propose", proposal)["decisions"][0]["id"]
        self.eng.answer(*self.scope, scope, self.a, "approve", "yes")
        Provisioner(self.conn)
        with self.conn:
            self.conn.execute(
                "INSERT INTO provision_releases VALUES(?,?,?,?,NULL,1)", (*self.scope[:2], "abc", "preview")
            )
            self.conn.execute(
                "INSERT INTO tickets VALUES(?,?,?)", (digest("expired-writer-ticket"), self.a, 9999999999)
            )
        # Real per-project private bare Git objects and a knowledge receipts database.
        product_root = self.base / "product"
        git = LocalProductGit(str(product_root), self.scope[:2])
        git.repository(*self.scope[:2])
        k = self.live / "knowledge" / "a" / "p"
        k.mkdir(parents=True)
        with contextlib.closing(sqlite3.connect(k / "receipts.sqlite3")) as knowledge, knowledge:
            knowledge.execute("CREATE TABLE receipts(id TEXT)")
            knowledge.execute("INSERT INTO receipts VALUES('meeting-1')")
        return product_root, git.directory.name

    def test_restore_preserves_project_permissions_and_history_but_blocks_paid_effects(self):
        product, directory = self.seed_history()
        recovery.backup(self.live, self.snapshot, product)
        report = recovery.restore(self.snapshot, self.restore)
        self.assertTrue(report["paused"])
        self.assertEqual(report["unconfirmed"]["deployments"][0]["revision"], "abc")
        self.assertTrue((self.restore / "product-git" / directory / "HEAD").is_file())
        with contextlib.closing(sqlite3.connect(self.restore / "knowledge/a/p/receipts.sqlite3")) as kb:
            self.assertEqual(kb.execute("SELECT id FROM receipts").fetchone()[0], "meeting-1")
        with contextlib.closing(sqlite3.connect(self.restore / "factory.sqlite3")) as copied:
            eng = Engine(copied)
            self.assertEqual(access.project(copied, self.project, self.a)["id"], self.project)
            with self.assertRaises(HTTPException) as rejected:
                access.project(copied, self.project, self.b)
            self.assertEqual(rejected.exception.status_code, 404)
            run = eng.get(*self.scope)
            self.assertEqual(run["calls"][0]["receipt_id"], "receipt")
            self.assertEqual(run["decisions"][0]["answer"], "approve")
            self.assertEqual(copied.execute("SELECT count(*) FROM tickets").fetchone()[0], 0)
            self.assertEqual(eng.runnable(), [])
            self.assertIsNone(eng.claim(*self.scope, "worker"))
            with self.assertRaises(BudgetError):
                eng.ledger.reserve(*self.scope, "Developer", "next", "OpenAI", "demo", 0.2)
            with self.assertRaises(WorkflowError):
                eng.start(self.company, self.project, self.a, "next", "More work")
        with self.assertRaisesRegex(recovery.RecoveryError, "lack receipts"):
            recovery.resume(self.restore, "provider export", True)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM tickets").fetchone()[0], 1)

    def test_restore_only_reuses_an_existing_matching_deployment(self):
        from factory.provision import _digest

        git, _ = self.seed_history()
        key = _digest([self.company, self.project, "abc", "preview"])
        with self.conn:
            self.conn.execute(
                "INSERT INTO provision_bindings VALUES(?,?,?,?)",
                (self.company, self.project, "hosting", '{"id":"host","status":"ready"}'),
            )
            self.conn.execute(
                "INSERT INTO provision_jobs VALUES(?,?,?,?,?,NULL)",
                (self.company, self.project, "deploy-" + key, "old", 1),
            )
        recovery.backup(self.live, self.snapshot, git)
        recovery.restore(self.snapshot, self.restore)
        provider = Mock()
        provider.find_deployment.return_value = None
        self.assertTrue(
            recovery.reconcile_deployments(self.restore, provider)["unconfirmed"]["deployments"]
        )
        provider.find_deployment.return_value = {"id": "dep1"}
        provider.deployment.return_value = {
            "id": "dep1",
            "projectId": "host",
            "meta": {"darkroomOperation": key, "darkroomRevision": "abc"},
            "url": "fixture.vercel.app",
            "readyState": "READY",
        }
        provider.probe.return_value = "ready"
        result = recovery.reconcile_deployments(self.restore, provider)
        self.assertTrue(result["paused"])
        self.assertEqual(result["unconfirmed"]["deployments"], [])
        self.assertEqual(result["unconfirmed"]["provider_operations"], [])
        self.assertGreater(result["checkpoint"]["captured_at"], 0)
        provider.create.assert_not_called()
        self.assertFalse(
            recovery.resume(self.restore, "Reconciliation across providers verified", True)["paused"]
        )

    def test_source_remains_untouched_and_restore_only_promoted_with_reference(self):
        recovery.backup(self.live, self.snapshot)
        recovery.restore(self.snapshot, self.restore)
        with self.assertRaises(recovery.RecoveryError):
            recovery.resume(self.restore, "", True)
        with self.assertRaises(recovery.RecoveryError):
            recovery.resume(self.restore, "verified through now", False)
        self.assertFalse(
            recovery.resume(self.restore, "Paperclip, Vercel and OpenAI checked at 14:00 UTC", True)[
                "paused"
            ]
        )
        with self.assertRaises(recovery.RecoveryError):
            recovery.restore(self.snapshot, self.live)
        self.assertFalse(recovery.paused(self.conn))

    def test_checksum_symlinks_and_offline_writer_lock(self):
        with recovery.running(self.live), self.assertRaises(recovery.RecoveryError):
            recovery.backup(self.live, self.snapshot)
        k = self.live / "knowledge"
        k.mkdir()
        (k / "unexpected").symlink_to(self.live / "factory.sqlite3")
        with self.assertRaises(recovery.RecoveryError):
            recovery.backup(self.live, self.snapshot)
        self.assertFalse(self.snapshot.exists())
        (k / "unexpected").unlink()
        recovery.backup(self.live, self.snapshot)
        with (self.snapshot / "factory.sqlite3").open("ab") as f:
            f.write(b"corrupt checkpoint")
        with self.assertRaises(recovery.RecoveryError):
            recovery.restore(self.snapshot, self.restore)
        self.assertFalse(self.restore.exists())

    def test_setup_ticket_written_to_new_private_file_only(self):
        path = self.base / "owner-link"
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["setup-ticket", "operator@example.test", "--output", str(path)]), 0)
        link = path.read_text().strip()
        self.assertTrue(link.startswith("https://factory.example/#ticket="))
        self.assertNotIn(link, output.getvalue())
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        ticket = link.split("=", 1)[1]
        self.assertIsNotNone(
            self.conn.execute("SELECT 1 FROM tickets WHERE digest=?", (digest(ticket),)).fetchone()
        )
