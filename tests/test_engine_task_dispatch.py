"""Execute DR-3.5/3.6 through the same child dispatcher used by the supervisor."""

import json
import sqlite3
import unittest

from test_workers import DEFAULT_MODEL, PAGE, SCOPE, Repo

from factory.access import project_agent_id
from factory.engine import Engine, WorkflowError
from factory.task_dispatch import tick
from factory.workers import Responses


class AssignmentTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.eng = Engine(self.db)
        run = self.eng.start("c", "p", "founder", "root", "Export the corrected CSV")
        self.cp = ("c", "p", run["id"])
        self.repo = Repo()
        card = self.eng.transition(
            *self.cp, "PM", "scope", "propose", {**SCOPE, "base_revision": self.repo.head}
        )["decisions"][0]
        self.eng.answer(*self.cp, card["id"], "founder", "approve", "a")
        self.requests = []
        self.rejection = ""
        self.model = Responses(self.db, self.eng.ledger, sender=self.send, api_key="fixture")

    def send(self, body, key, op):
        request = json.loads(body)
        task = request["text"]["format"]["name"]
        self.requests.append(task)
        answer = {
            "develop": {
                "summary": "Add the corrected CSV",
                "limitations": "Fixture only",
                "files": [
                    {"path": "public/index.html", "content": PAGE},
                    {"path": "public/amount.csv", "content": "amount\n350"},
                ],
            },
            "assignment_review": {
                "approved": not self.rejection,
                "evidence": "Inspected the artifacts and the visible amount.",
                "new_check": self.rejection,
            },
            "assignment": {
                "completed": True,
                "summary": "The agreed export is documented.",
                "references": ["docs/AGENTS.md"],
                "limitations": "Applies to the current project only.",
            },
        }[task]
        return {
            "id": "receipt-" + op,
            "model": DEFAULT_MODEL,
            "status": "completed",
            "usage": {"input_tokens": 50, "output_tokens": 45},
            "output": [
                {"type": "message", "content": [{"type": "output_text", "text": json.dumps(answer)}]}
            ],
        }

    def add(self, key, role, **kw):
        return self.eng.add_subtask(*self.cp, "founder", key, key, project_agent_id("p", role), **kw)

    def next(self):
        return tick(self.db, *self.cp, model_client=self.model, provisioner=self.repo)

    def test_real_child_work_evidence_dependencies_charged_once(self):
        dev = self.add("Implement CSV download", "Developer")
        pm = self.add("Document the result", "PM", depends_on=[dev["id"]])
        self.assertFalse(self.next())
        self.eng.run_subtasks(*self.cp, "founder")
        self.assertTrue(self.next())
        self.assertEqual(self.eng.get(*self.cp)["subtasks"][1]["status"], "waiting")
        self.assertIsNone(self.eng.claim(*self.cp, "parent-stage"))
        for _ in range(3):
            self.assertTrue(self.next())
        self.assertFalse(self.next())
        run = self.eng.get(*self.cp)
        self.assertEqual([t["status"] for t in run["subtasks"]], ["completed", "completed"])
        self.assertTrue(run["subtasks"][0]["review"]["observed"]["passed"])
        self.assertEqual(run["subtask_base_revision"], run["subtasks"][1]["evidence"]["revision"])
        self.assertEqual(len(self.repo.history), 2)
        self.assertEqual(len(run["calls"]), 4)
        self.assertEqual(
            {row[0] for row in self.db.execute("SELECT task FROM dr_task_calls")}, {dev["id"], pm["id"]}
        )
        self.assertIsNotNone(self.eng.claim(*self.cp, "parent-stage"))
        self.assertEqual(len(self.requests), 4)

    def test_reviewer_cannot_approve_own_inspection(self):
        self.add("Inspect agreed outcome", "Reviewer")
        self.eng.run_subtasks(*self.cp, "founder")
        self.next()
        self.next()
        run = self.eng.get(*self.cp)
        self.assertEqual(
            [c["agent"] for c in run["calls"]],
            [project_agent_id("p", "Reviewer"), project_agent_id("p", "PM")],
        )
        self.assertEqual(run["subtasks"][0]["status"], "completed")

    def test_unknown_role_cannot_generate_pseudo_success(self):
        self.add("Transfer corporate money", "Treasurer")
        self.eng.run_subtasks(*self.cp, "founder")
        self.next()
        self.assertEqual(self.eng.get(*self.cp)["status"], "partial")
        self.assertEqual(self.requests, [])

    def test_explicit_child_cap_cannot_be_exceeded(self):
        self.add("Do work", "Developer", budget_usd="0.000001")
        self.eng.run_subtasks(*self.cp, "founder")
        self.next()
        run = self.eng.get(*self.cp)
        self.assertEqual(run["status"], "partial")
        self.assertEqual(run["subtasks"][0]["status"], "partial")
        self.assertEqual(self.requests, [])
        self.assertEqual(run["budget"]["estimated_usd"], "0.000000")

    def test_human_reviewer_and_duplicate_reply(self):
        self.db.executescript("""CREATE TABLE people(id TEXT); INSERT INTO people VALUES('review-human');
            CREATE TABLE projects(id TEXT,company TEXT); INSERT INTO projects VALUES('p','c');
            CREATE TABLE project_exclusions(project TEXT,user_id TEXT); CREATE TABLE project_members(project TEXT,user_id TEXT,role TEXT); INSERT INTO project_members VALUES('p','review-human','member');
            CREATE TABLE company_members(company TEXT,user_id TEXT,role TEXT)""")
        task = self.add("Inspect source", "PM")
        self.eng.override_reviewer(
            *self.cp, task["id"], "founder", "review-human", "Independent human requested"
        )
        self.eng.run_subtasks(*self.cp, "founder")
        self.next()
        self.next()
        self.next()
        self.assertEqual(self.eng.get(*self.cp)["status"], "awaiting_subtask")
        with self.assertRaises(WorkflowError):
            self.eng.complete_subtask(*self.cp, task["id"], "founder", "looks fine")
        for _ in range(2):
            result = self.eng.complete_subtask(
                *self.cp, task["id"], "review-human", "I checked the cited file."
            )
        self.assertEqual(result["status"], "queued")
        self.assertEqual(result["subtasks"][0]["status"], "completed")
        self.assertEqual(len(self.requests), 1)

    def test_reviewer_correction_repeated_check_stops_without_loop(self):
        self.add("Write a memo", "PM")
        self.eng.run_subtasks(*self.cp, "founder")
        self.rejection = "Check date in original report."
        for _ in range(4):
            self.next()
        run = self.eng.get(*self.cp)
        self.assertEqual(run["status"], "partial")
        self.assertEqual(len(self.requests), 4)
        self.assertEqual(run["subtasks"][0]["attempt"], 2)
