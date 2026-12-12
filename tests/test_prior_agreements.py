import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from factory.agreements import prior_agreements
from factory.engine import Engine


class AgreementRetrieval(unittest.TestCase):
    def test_followup_scope_supersedes_a_matching_but_outdated_scope(self):
        with TemporaryDirectory() as folder:
            db = sqlite3.connect(Path(folder) / "db", isolation_level=None)
            self.addCleanup(db.close)
            db.row_factory = sqlite3.Row
            engine = Engine(db)

            def agree(key, outcome, previous=None):
                run = engine.start(
                    "company", "project", "owner", key, "Plan CSV export", previous_run=previous
                )
                scope = {
                    "user": "owner",
                    "outcome": outcome,
                    "conditions": "CSV",
                    "exclusions": "production",
                    "example": {"then": "CSV is present"},
                }
                current = engine.transition(
                    "company", "project", run["id"], "PM", "propose", "propose", scope
                )
                card = current["decisions"][0]
                engine.answer("company", "project", run["id"], card["id"], "owner", "approve", "answer")
                return run["id"], card["id"]

            first, _ = agree("initial", "CSV via email.")
            engine.stop("company", "project", first, "owner")
            _, second_card = agree("correction", "CSV via download.", first)
            matches = prior_agreements(db, "company", "project", "new", "CSV via email or download?")
            self.assertEqual([second_card], [m["id"] for m in matches])
            self.assertFalse(prior_agreements(db, "company", "another-project", "other", "CSV"))
