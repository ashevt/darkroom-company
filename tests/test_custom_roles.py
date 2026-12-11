"""Installed roles produce internal, source-linked work using their own grant and revision."""

import json
import sqlite3
import unittest

from test_workers import SCOPE, Repo

from factory.custom_roles import execute, resolve
from factory.engine import Engine
from factory.growth import Catalog
from factory.task_dispatch import tick
from factory.workers import CallContext, Responses, WorkerError


class DraftingModel:
    def __init__(self, reference="docs/user-guide.md"):
        self.reference = reference
        self.seen = []

    def ask(self, ctx, task, instructions, data, schema):
        self.seen.append((ctx, task, instructions, data))
        return {
            "completed": True,
            "title": "CSV export",
            "summary": "Draft announcement for internal review.",
            "markdown": "The demo now exports the amount as a CSV.",
            "references": [self.reference],
            "limitations": "Only the public synthetic flow was exercised.",
        }


class InstalledRoleTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.addCleanup(self.db.close)
        self.catalog = Catalog(self.db, "company", "project")
        dept = self.catalog.install("marketing", "install-1", "owner", "Reviewer", cap_usd="0.30")
        self.row = next(r for r in dept["roles"] if r["name"] == "Release Writer")
        self.role = resolve(self.db, "company", "project", self.row["id"])
        self.ctx = CallContext(
            "company",
            "project",
            "run-one",
            "assignment:task-1:execute:1",
            self.role["name"],
            self.role["id"],
            self.role["model"],
        )
        self.snap = {
            "revision": "abcde",
            "files": {
                "README.md": "A receipt demo",
                "docs/user-guide.md": "Download a CSV.",
                "knowledge/private/source.txt": "SYNTHETIC_RESTRICTED",
            },
        }
        self.model = DraftingModel()

    def deliver(self, role=None, ctx=None):
        return execute(
            self.model,
            ctx or self.ctx,
            role or self.role,
            self.snap,
            "Draft release notes",
            {"outcome": "Download CSV"},
            {},
            [],
        )

    def test_marketing_writer_delivers_pinned_internal_artifact(self):
        draft = self.deliver()
        self.assertTrue(draft["completed"])
        self.assertTrue(draft["artifact"]["path"].startswith("docs/drafts/"))
        self.assertIn("(../../docs/user-guide.md)", draft["artifact"]["content"])
        self.assertEqual(draft["source_revision"], self.snap["revision"])
        self.assertEqual(draft["role_version"], self.row["instruction_version"])
        _, _, instructions, data = self.model.seen[0]
        self.assertIn(self.role["instructions"], instructions)
        self.assertNotIn("SYNTHETIC_RESTRICTED", str(data))

    def test_draft_file_requires_write_grant_and_project_receipt(self):
        read_only = {**self.role, "tools": ["read_project"]}
        self.assertNotIn("artifact", self.deliver(read_only))
        with self.assertRaises(WorkerError):
            self.deliver({**self.role, "tools": ["write_draft"]})
        self.model = DraftingModel("../other-project/README.md")
        with self.assertRaisesRegex(WorkerError, "cite paths"):
            self.deliver()
        self.assertIsNone(resolve(self.db, "company", "another-project", self.role["id"]))
        with self.assertRaisesRegex(WorkerError, "different assignments"):
            self.deliver({**self.role, "project": "another-project"})

    def test_owner_launches_funded_writer_and_reviewer_accepts_its_pinned_project_file(self):
        engine = Engine(self.db)
        repo = Repo()
        repo.files[repo.head]["docs/user-guide.md"] = "Click the CSV export link."
        run = engine.start(
            "company", "project", "owner", "create", "Deliver a feature and a short announcement."
        )
        cp = ("company", "project", run["id"])
        card = engine.transition(*cp, "PM", "propose", "propose", {**SCOPE, "base_revision": repo.head})[
            "decisions"
        ][0]
        engine.answer(*cp, card["id"], "owner", "approve", "approve")
        child = engine.add_subtask(
            *cp, "owner", "release-note", "Draft public release notes for founder review.", self.role["id"]
        )
        engine.run_subtasks(*cp, "owner")
        review_inputs = []

        def send(body, key, op):
            envelope = json.loads(body)
            task = envelope["text"]["format"]["name"]
            if task == "assignment":
                answer = self.model.ask(None, None, "", {}, None)
            else:
                audit = json.loads(envelope["input"])
                review_inputs.append(audit)
                self.assertIn(audit["submission"]["artifact_path"], audit["cited_project_files"])
                answer = {
                    "approved": True,
                    "evidence": "Compared the cited guide and draft at the same revision.",
                    "new_check": "",
                }
            return {
                "model": self.role["model"],
                "id": "resp-" + op,
                "usage": {"input_tokens": 30, "output_tokens": 20},
                "output": [
                    {"type": "message", "content": [{"type": "output_text", "text": json.dumps(answer)}]}
                ],
                "status": "completed",
            }

        client = Responses(self.db, engine.ledger, api_key="synthetic", sender=send)
        self.assertTrue(tick(self.db, *cp, model_client=client, provisioner=repo))
        self.assertTrue(tick(self.db, *cp, model_client=client, provisioner=repo))
        state = engine.get(*cp)
        assignment = next(t for t in state["subtasks"] if t["id"] == child["id"])
        self.assertEqual(assignment["status"], "completed", state.get("result"))
        self.assertTrue(review_inputs)
        submitted = review_inputs[0]["submission"]
        self.assertEqual(state["subtask_base_revision"], submitted["revision"])
        self.assertEqual(state["calls"][0]["agent"], self.role["id"])
        self.assertNotEqual(state["calls"][0]["agent"], state["calls"][1]["agent"])
        self.assertIn(
            "# CSV export",
            repo.snapshot(*cp[:2], submitted["revision"])["files"][submitted["artifact_path"]],
        )

    def test_saved_version_stays_pinned_and_budgets_require_explicit_owner_input(self):
        original = self.role["version"]
        changed = self.catalog.revise(
            self.role["id"], "New workflow. Cite visible project sources.", "owner"
        )
        self.assertNotEqual(original, changed)
        with self.assertRaises(WorkerError):
            resolve(self.db, "company", "project", self.role["id"], "missing")
        pinned = resolve(self.db, "company", "project", self.role["id"], original)
        self.assertEqual(pinned["budget_usd"], "0.300000")
        self.assertEqual(self.catalog.role_budget(self.role["id"], "owner", "0")["budget_micros"], 0)
        self.assertEqual(resolve(self.db, "company", "project", self.role["id"])["budget_usd"], "0.000000")
        self.assertEqual(
            tuple(self.db.execute("SELECT old_cap,new_cap,actor FROM growth_role_budgets").fetchone()),
            (300000, 0, "owner"),
        )


if __name__ == "__main__":
    unittest.main()
