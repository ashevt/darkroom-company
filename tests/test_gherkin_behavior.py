"""Verify step binding and the independence of the acceptance oracle."""

import importlib.util
import sys
import unittest
from pathlib import Path


@unittest.skipUnless(
    importlib.util.find_spec("gherkin"), "Install requirements-dev.txt for the Gherkin runner."
)
class GherkinBehaviorTests(unittest.TestCase):
    def setUp(self):
        path = str(Path(__file__).resolve().parents[1] / "specs")
        sys.path.insert(0, path)
        self.addCleanup(sys.path.remove, path)
        import acceptance

        self.runner = acceptance

    def test_changing_an_expected_amount_makes_the_real_workflow_red(self):
        feat, case = next(
            (f, c) for f, c in self.runner.examples() if c["name"] == "Account for cached input"
        )
        original = case["steps"][-1]["text"]
        self.assertEqual("passed", self.runner.evaluate(feat, case)["status"])
        case["steps"][-1]["text"] = original.replace("2.20", "3.20")
        mismatch = self.runner.evaluate(feat, case)
        self.assertEqual(("failed", case["steps"][-1]["text"]), (mismatch["status"], mismatch["step"]))

    def test_one_missing_assertion_means_the_whole_case_is_unbound(self):
        feat, case = next(
            (f, c) for f, c in self.runner.examples() if c["name"] == "Direct link to another company"
        )
        case["steps"][-1]["text"] = "A new promise without an implementation binding"
        result = self.runner.evaluate(feat, case)
        self.assertEqual("unbound", result["status"])
        self.assertEqual([case["steps"][-1]["text"]], result["unbound_steps"])
