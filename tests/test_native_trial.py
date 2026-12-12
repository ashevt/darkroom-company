"""Exercise operator control without launching Codex, Docker or Vercel."""

import unittest
from unittest.mock import patch
from uuid import uuid4

from deploy.paperclip import rehearsal, trial
from deploy.paperclip.company import NAMES
from deploy.paperclip.trial import preview as verify_preview
from specs.steps.trial_fixture import PATCH, Board


class Trial(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial, "print"))
        self.board = b = Board()
        b.digest = trial.sha(trial.build(PATCH).encode())
        self.publish = self.enterContext(
            patch.object(trial, "preview", return_value="https://demo.vercel.app")
        )
        self.enterContext(patch.object(trial, "image", return_value="preview"))
        self.enterContext(patch.object(trial, "check_team", return_value=[]))
        self.enterContext(
            patch.object(
                trial,
                "check",
                return_value={"passed": True, "sha256": b.digest, "summary": "checked"},
            )
        )
        for module in (trial, rehearsal):
            self.enterContext(patch.object(module, "audit", return_value=b.team))

    def tearDown(self):
        for role in NAMES.values():
            self.assertTrue(
                self.board.rows["agents/" + role]["runtimeConfig"]["heartbeat"][
                    "wakeOnDemand"
                ]
            )

    def test_replay_has_no_extra_wake(self):
        b = self.board
        result = trial.run(b, "lab", "project")
        self.assertEqual(trial.run(b, "lab", "project"), result)
        self.assertEqual(
            [r["agentId"] for r in b.runs],
            ["PM", "Product Designer", "Developer", "Reviewer", "PM"],
        )
        self.assertEqual(len(b.comments), 1)
        self.assertTrue(
            all(b.rows["issues/" + i["id"]]["status"] == "done" for i in b.issues)
        )

    def test_read_only_replay_never_republishes_or_dispatches(self):
        b = self.board
        trial.run(b, "lab", "project")
        self.publish.reset_mock()
        path = "issues/" + b.issues[0]["id"] + "/comments"
        receipt = b.rows[path][-1]
        with patch.object(b, "_request", wraps=b._request) as requests:
            result = trial.run(b, "lab", "project", verify_only=True)
            self.assertEqual(result[2], b.digest)
            receipt["body"] = receipt["body"].replace(b.digest, "other")
            with self.assertRaisesRegex(RuntimeError, "Missing saved preview"):
                trial.run(b, "lab", "project", verify_only=True)
            self.assertTrue(
                all(call.args[0] == "GET" for call in requests.call_args_list)
            )
        self.publish.assert_not_called()
        self.assertEqual(len(b.runs), 5)

    def test_standalone_step_preserves_demand_after_success_and_failure(self):
        with patch.object(
            self.board, "create_issue", side_effect=RuntimeError("offline")
        ):
            with self.assertRaisesRegex(RuntimeError, "offline"):
                rehearsal.step(self.board, 0)

        def heartbeat():
            return self.board.rows["agents/PM"]["runtimeConfig"]["heartbeat"]

        self.assertTrue(heartbeat()["wakeOnDemand"])
        rehearsal.step(self.board, 0)
        self.assertTrue(heartbeat()["wakeOnDemand"])

    def test_approve_exact_source_then_resume_after_review(self):
        b = self.board
        html = "<!doctype html><html><title>Private candidate</title></html>"
        b.patch = "```html\n" + html + "\n```"
        b.digest = trial.sha(html.encode())
        with patch.object(
            trial,
            "check",
            return_value=dict(passed=True, sha256=b.digest, summary="checked"),
        ):
            for consent in (None, "b" * 64):
                with self.assertRaisesRegex(RuntimeError, "before staging"):
                    trial.run(
                        b, "lab", "project", name="breakdown", authorized_sha=consent
                    )
                self.assertEqual(len(b.runs), 4)
                self.assertEqual(
                    [i["status"] for i in b.issues], ["backlog", "done", "done", "done"]
                )
                self.publish.assert_not_called()
            result = trial.run(
                b, "lab", "project", name="breakdown", authorized_sha=b.digest
            )
            with patch.object(b, "_request", wraps=b._request) as requests:
                self.assertEqual(
                    trial.run(b, "lab", "project", name="breakdown"), result
                )
                self.assertTrue(
                    all(c.args[0] == "GET" for c in requests.call_args_list)
                )
            self.publish.assert_called_once_with(b.team, html.encode())
            self.assertEqual(len(b.runs), 5)

    def test_recovery_and_child_links_never_supply_the_deliverable(self):
        b = self.board
        result = trial.run(b, "lab", "project")
        root, child = b.runs[:2]
        path = "issues/" + root["issueId"]
        rid = str(uuid4())
        repair = dict(
            root,
            runId=rid,
            id=rid,
            invocationSource="automation",
            triggerDetail="system",
            contextSnapshot={"wakeReason": "issue_disposition_repair"},
        )
        b.rows["heartbeat-runs/" + rid] = repair
        b.rows[path + "/runs"].extend([repair, child])
        b.rows[path + "/comments"].append(
            dict(b.rows[path + "/comments"][0], createdByRunId=rid, body="retry")
        )
        self.assertEqual(trial.run(b, "lab", "project"), result)
        repair["contextSnapshot"]["wakeReason"] = "another_request"
        with self.assertRaisesRegex(RuntimeError, "automation"):
            trial.run(b, "lab", "project")
        repair["contextSnapshot"]["wakeReason"] = "issue_disposition_repair"
        b.rows[path + "/runs"].remove(root)
        with self.assertRaisesRegex(RuntimeError, "assignment"):
            trial.run(b, "lab", "project")
        self.assertEqual(len(b.runs), 5)

    def test_rejection_keeps_preview_private(self):
        self.board.verdict = "REJECT"
        with self.assertRaisesRegex(RuntimeError, "Review stopped"):
            trial.run(self.board, "lab", "project")
        self.publish.assert_not_called()
        self.assertEqual(len(self.board.runs), 4)

    def test_no_cross_company_execution(self):
        with self.assertRaisesRegex(RuntimeError, "binding"):
            trial.run(self.board, "studio", "project")
        self.assertFalse(self.board.runs)

    def test_failed_browser_stops_before_review(self):
        with (
            patch.object(trial, "check", side_effect=RuntimeError("browser")),
            self.assertRaisesRegex(RuntimeError, "browser"),
        ):
            trial.run(self.board, "lab", "project")
        self.assertEqual(len(self.board.runs), 3)
        self.publish.assert_not_called()

    def test_never_upload_first_preview_to_empty_project(self):
        with patch.object(trial, "Vercel") as provider:
            v = provider.return_value
            v.live_production.return_value = {"deployment_id": None}
            v.prepare_preview.side_effect = RuntimeError("first upload")
            v.find_deployment.return_value = None
            with self.assertRaisesRegex(RuntimeError, "first upload"):
                verify_preview(self.board.team, b"synthetic")
            v.create.assert_not_called()
            v.project.assert_called_once_with("lab", "project", existing_only=True)

    def test_duplicate_run_and_quota_failure_cannot_advance(self):
        for state in ("duplicate", "quota"):
            with self.subTest(state):
                b = self.board = Board()
                b.digest = trial.sha(trial.build(PATCH).encode())
                original = b._request

                def request(
                    method, path, body=None, *, original=original, state=state, b=b
                ):
                    row = original(method, path, body)
                    if method == "POST":
                        if state == "duplicate":
                            b.rows["issues/" + row["contextIssueId"] + "/runs"].append(
                                row.copy()
                            )
                        else:
                            row.update(status="failed", errorCode="quota_exhausted")
                    return row

                b._request = request
                with self.assertRaises((ValueError, RuntimeError)):
                    trial.run(b, "lab", "project")
                self.assertEqual(len(b.runs), 1)
                self.publish.assert_not_called()

    def test_standalone_requires_exactly_one_full_html_document(self):
        block = "```html\n<!doctype html><html></html>\n```"
        for answer in ["", block + "\n" + block, block.replace("</html>", "")]:
            with self.assertRaises(ValueError):
                trial.standalone(answer)

    def test_foreign_run_cannot_advance_to_design(self):
        b = self.board
        original = b._request

        def request(method, path, data=None):
            row = original(method, path, data)
            if path.startswith("heartbeat-runs/"):
                return dict(row, companyId="studio")
            return row

        with patch.object(b, "_request", side_effect=request):
            with self.assertRaisesRegex(RuntimeError, "Inspect native run"):
                trial.run(b, "lab", "project")
        self.assertEqual(len(b.runs), 1)
        self.publish.assert_not_called()

    def test_archive_between_attempts_does_not_authorize_new_work(self):
        b = self.board
        rehearsal.step(b, 0)
        b.rows["issues/" + b.issues[0]["id"]]["archivedAt"] = "now"
        with self.assertRaisesRegex(RuntimeError, "Task changed"):
            rehearsal.step(b, 1)
        self.assertEqual(len(b.runs), 1)
        self.publish.assert_not_called()
