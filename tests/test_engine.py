import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from factory.engine import Engine, WorkflowError

SCOPE = {
    "user": "founder",
    "outcome": "Export a corrected amount",
    "conditions": "signed in",
    "exclusions": "live tax filings",
    "example": {"given": "saved 300", "when": "set 350", "then": "download contains 350"},
}
CANDIDATE = {
    "revision": "a12b",
    "preview_url": "https://fixture.example/v1",
    "pr_url": "https://github.com/example/demo/pull/1",
    "summary": "Exports CSV",
}


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "factory.db"
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.e = Engine(self.db)
        self.scope = ("fund", "app")
        self.run = self.e.start(*self.scope, "founder", "launch", "build a product", "10.00")
        self.key = (*self.scope, self.run["id"])

    def advance(self, role, event, action, payload):
        return self.e.transition(*self.key, role, event, action, payload)

    def approve_scope(self):
        state = self.advance("PM", "draft", "propose", SCOPE)
        card = state["decisions"][0]
        return self.e.answer(*self.key, card["id"], "founder", "approve", "answer"), card

    def test_one_launch_one_handoff_one_result(self):
        self.assertEqual(
            self.e.start(*self.scope, "founder", "launch", "build a product", "10.00")["id"], self.run["id"]
        )
        state, card = self.approve_scope()
        self.assertEqual(state["stage"], "development")
        repeated = self.e.answer(*self.key, card["id"], "founder", "approve", "answer")
        self.assertEqual(len(repeated["events"]), len(state["events"]))
        self.advance("Developer", "commit", "submit", CANDIDATE)
        self.advance(
            "Reviewer",
            "review",
            "review",
            {"approved": True, "revision": "a12b", "evidence": "Downloaded and reopened saved CSV"},
        )
        accepted = self.advance(
            "PM",
            "accept",
            "accept",
            {
                "revision": "a12b",
                "preview_url": CANDIDATE["preview_url"],
                "observed": "CSV contains 350",
                "limitations": "fixture only",
            },
        )
        self.assertEqual(accepted["status"], "completed")
        self.assertEqual(accepted["result"]["revision"], "a12b")
        self.assertIsNone(self.e.claim(*self.key, "idle"))
        with self.assertRaises(WorkflowError):
            self.e.get("tax", "app", self.run["id"])

    def test_stage_claim_and_stop_race(self):
        first = self.e.claim(*self.key, "w1")
        self.assertIsNone(self.e.claim(*self.key, "w2"))
        self.assertEqual(first["role"], "PM")
        self.e.stop(*self.key, "founder")
        with self.assertRaises(WorkflowError):
            self.e.finish(*self.key, first["token"], "propose", SCOPE)
        self.assertEqual(self.e.get(*self.key)["status"], "stopped")

    def test_unauthorized_answer(self):
        card = self.advance("PM", "draft", "propose", SCOPE)["decisions"][0]
        with self.assertRaises(WorkflowError):
            self.e.answer(*self.key, card["id"], "stranger", "approve", "answer")
        self.assertEqual(len(self.e.decisions(*self.scope, "founder")), 1)

    def test_stop_repeat_work(self):
        self.approve_scope()
        self.advance("Developer", "submit", "submit", CANDIDATE)
        state = self.advance(
            "Reviewer",
            "reject",
            "review",
            {
                "revision": "a12b",
                "approved": False,
                "evidence": "Refresh drops corrected amount",
                "new_check": "",
            },
        )
        self.assertEqual(state["status"], "partial")
        self.assertEqual(state["result"]["preview_url"], CANDIDATE["preview_url"])

    def test_reserved_until_reconciled(self):
        ledger = self.e.ledger
        args = (*self.key, "Developer", "call01", "openai", "fixture", "7.00")
        self.assertTrue(ledger.reserve(*args))
        self.assertFalse(ledger.reserve(*args))
        self.e.stop(*self.key, "founder")
        self.assertEqual(self.e.budget(*self.key)["reserved_usd"], "7.000000")
        ledger.settle(*self.key, "call01", "receipt01", "fixture", 1000, 400, 200, "4.00")
        ledger.settle(*self.key, "call01", "receipt01", "fixture", 1000, 400, 200, "4.00")
        budget = self.e.budget(*self.key)
        self.assertEqual((budget["estimated_usd"], budget["reserved_usd"]), ("4.000000", "0.000000"))

    def test_concurrent_budget_reservation(self):
        gate = Barrier(2)

        def attempt(key):
            conn = sqlite3.connect(self.path)
            try:
                e = Engine(conn)
                gate.wait(timeout=5)
                try:
                    return e.ledger.reserve(*self.key, "PM", key, "openai", "fixture", "7")
                except WorkflowError:
                    return False
            finally:
                conn.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(attempt, ["c1", "c2"])), [False, True])
