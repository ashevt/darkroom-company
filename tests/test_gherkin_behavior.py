"""Verify step binding and the independence of the acceptance oracle."""

import importlib.util
import io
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

    def test_report_preserves_contract_id_and_primary_order(self):
        feature, case = next(
            (f, c) for f, c in self.runner.examples()
            if c["name"] == "Confirm a native team's project grants"
        )
        record = self.runner.evaluate(feature, case)
        self.assertEqual(["DR-2.3", "DR-4.2"], record["clauses"])

    def test_evidence_digest_changes_when_the_contract_changes(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        with TemporaryDirectory() as folder, patch.object(self.runner, "ROOT", Path(folder)):
            contract = Path(folder) / "docs" / "contract" / "access.md"
            contract.parent.mkdir(parents=True)
            contract.write_text("First promise")
            before = self.runner.input_digest()
            contract.write_text("Different promise")
            self.assertNotEqual(before, self.runner.input_digest())

    def test_evidence_includes_the_lab_toolchain_and_instructions(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        with TemporaryDirectory() as folder, patch.object(self.runner, "ROOT", Path(folder)):
            pilot = Path(folder) / "deploy" / "paperclip"
            (pilot / "image").mkdir(parents=True)
            for filename in ("pilot.json", "design-lab.md", "image/Dockerfile", "image/check.sh"):
                with self.subTest(filename=filename):
                    path = pilot / filename
                    path.write_text("first")
                    before = self.runner.input_digest()
                    path.write_text("updated")
                    self.assertNotEqual(before, self.runner.input_digest())
                    path.unlink()
                    self.assertNotEqual(before, self.runner.input_digest())

    def test_strict_run_rejects_changed_inputs_even_if_behavior_passed(self):
        from unittest.mock import patch

        case = ("example.feature", {"name": "example"})
        with (
            patch.object(sys, "stdout", io.StringIO()),
            patch.object(sys, "stderr", io.StringIO()) as errors,
            patch.object(sys, "argv", ["acceptance", "--strict"]),
            patch.object(self.runner, "examples", return_value=[case]),
            patch.object(self.runner, "evaluate", return_value={
                "feature": case[0], "case": "example", "status": "passed",
                "evidence": "local_behavior",
            }),
            patch.object(self.runner, "input_digest", side_effect=["original", "changed"]),
        ):
            self.assertNotEqual(self.runner.main(), 0)
            self.assertIn("Inputs changed", errors.getvalue())
