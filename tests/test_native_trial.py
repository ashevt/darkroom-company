"""Exercise operator control without launching Codex, Docker or Vercel."""

import unittest
from unittest.mock import patch
from uuid import uuid4

from deploy.paperclip import rehearsal, trial
from deploy.paperclip.company import NAMES
from deploy.paperclip.trial import preview as verify_preview

PATCH = """```html
<label class="chip"><input id="tip18" type="radio" name="tip" value="18">
<span><b aria-hidden="true">✓</b>18%</span></label>
```
```css
.choices { grid-template-columns: repeat(2, minmax(0, 1fr)); }
```"""


class Board:
    def __init__(self):
        self.rows = {}
        self.team = dict(company="lab", project="project", roles=NAMES, **NAMES)
        self.runs = []
        self.issues = []
        self.comments = {}
        self.verdict = "APPROVE"
        self.rows["companies/lab/issues"] = self.issues
        self.rows["companies/lab/heartbeat-runs"] = self.runs
        for role in NAMES.values():
            self.rows["agents/" + role] = {
                "status": "idle",
                "runtimeConfig": {"heartbeat": {"wakeOnDemand": True}},
            }

    def _request(self, method, path, body=None):
        if method == "GET":
            return self.rows[path]
        if method == "PATCH":
            self.rows[path].update(body)
            return self.rows[path]
        assert method == "POST" and path.endswith("/wakeup")
        aid = path.split("/")[1]
        iid = body["payload"]["issueId"]
        rid = str(uuid4())
        answers = [
            "TIP-2 Given When Then",
            "Design",
            PATCH,
            self.verdict + " " + self.digest,
            "ACCEPT " + self.digest,
        ]
        answer = answers[len(self.runs)]
        row = {
            "id": rid,
            "runId": rid,
            "agentId": aid,
            "status": "succeeded",
            "adapterType": "codex_local",
            "contextIssueId": iid,
            "usageJson": {
                "billingType": "subscription_included",
                "inputTokens": 100,
                "cachedInputTokens": 0,
                "outputTokens": 50,
            },
        }
        self.runs.append(row)
        self.rows["heartbeat-runs/" + rid] = row
        self.rows["issues/" + iid + "/runs"].append(row)
        self.rows["issues/" + iid + "/comments"].append(
            {"createdByRunId": rid, "authorAgentId": aid, "body": answer}
        )
        return row

    def create_issue(
        self, cid, pid, *, title, description, key, assignee_id, parent_id
    ):
        iid = str(uuid4())
        issue = {
            "id": iid,
            "identifier": key,
            "companyId": cid,
            "projectId": pid,
            "title": title,
            "description": description,
            "parentId": parent_id,
            "assigneeAgentId": assignee_id,
            "status": "in_progress",
        }
        self.issues.append(dict(issue, description=description[:1200]))
        self.rows["issues/" + iid] = issue
        self.rows["issues/" + iid + "/runs"] = []
        self.rows["issues/" + iid + "/comments"] = []
        return issue

    def add_comment(self, iid, *, body, key):
        self.comments[iid, key] = body

    def update_issue(self, iid, *, status):
        self.rows["issues/" + iid]["status"] = status


class Trial(unittest.TestCase):
    def setUp(self):
        self.board = b = Board()
        b.digest = trial.sha(trial.build(PATCH).encode())
        self.publish = self.enterContext(
            patch.object(trial, "preview", return_value="https://test.invalid")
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
