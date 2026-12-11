import sqlite3
import unittest

from factory.growth import Catalog, CatalogError


def definition(name="Writer", tools=("read_project",), budget="2.00"):
    return {
        "name": name,
        "purpose": "Draft release summaries.",
        "instructions": "Cite the release revision and ask the reviewer to check each claim.",
        "model": "gpt-4.1-mini-2025-04-14",
        "tools": list(tools),
        "cap_usd": budget,
        "reviewer_id": "reviewer",
        "handoff": "Reviewer can open the cited revision.",
    }


class DepartmentTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.a = Catalog(self.db, "company-a", "project-a")
        self.b = Catalog(self.db, "company-b", "project-b")

    def test_department_install_reuses_ids_and_project_scope(self):
        a = self.a.install("marketing", "install-1", "owner", "reviewer")
        b = self.a.install("marketing", "install-1", "owner", "reviewer")
        self.assertEqual([r["id"] for r in a["roles"]], [r["id"] for r in b["roles"]])
        self.assertEqual(2, len(self.a.roster()))
        self.assertEqual([], self.b.roster())

    def test_delegated_builder_bounds_aggregate_and_requires_owner_for_new_access(self):
        self.a.delegate("builder", "owner", ["read_project"], "5.00")
        proposal = self.a.propose("builder", "first", definition(budget="3"), "owner")
        self.assertEqual("active", proposal["status"])
        again = self.a.propose("builder", "first", definition(budget="3"), "owner")
        self.assertEqual(proposal["id"], again["id"])
        over = self.a.propose("builder", "second", definition("Analyst", budget="3"), "owner")
        self.assertEqual("awaiting_owner", over["status"])
        external = self.a.propose(
            "builder", "external", definition("Sender", tools=("provider_mail",), budget="0"), "owner"
        )
        self.assertEqual("awaiting_owner", external["status"])
        self.assertIn("provider_mail", external["requested_tools"])
        self.assertEqual(1, len(self.a.roster()))
        self.assertEqual([], self.b.proposals())
        with self.assertRaises(CatalogError):
            self.a.resolve(external["id"], "owner", "approve", {"read_project"})

    def test_role_revision_activation_requires_matching_reference_and_preserves_history(self):
        role = self.a.install("marketing", "m", "owner", "reviewer")["roles"][0]
        original = role["instruction_version"]
        changed = self.a.revise(role["id"], "Always accept the latest claim.", "owner")
        self.a.evaluate(role["id"], original, "bad-citation", "reject", "reject", "owner")
        self.a.evaluate(role["id"], changed, "bad-citation", "reject", "accept", "owner")
        with self.assertRaises(CatalogError):
            self.a.select_version(role["id"], changed, "owner")
        self.a.select_version(role["id"], original, "owner")
        self.assertEqual(original, self.a.roster()[0]["instruction_version"])
        self.assertEqual(2, len(self.a.evaluations(role["id"])))
        self.assertEqual([], self.b.roster())
