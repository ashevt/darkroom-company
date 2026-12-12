"""Display measured work without double counting, crossing projects or triggering another run."""

import io
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from factory import browser_box, lab_results, results
from factory.workers import WorkerError


class ResultTests(unittest.TestCase):
    def test_inclusive_cache_is_counted_once(self):
        data = dict(
            inputTokens=15,
            cachedInputTokens=90,
            rawInputIncludesCached=True,
            rawInputTokens=105,
            outputTokens=5,
            costUsdExact="0.012345",
        )
        self.assertIn("110 tokens", results.usage_line(data))
        self.assertIn("Reported $0.012345", results.usage_line(data))
        self.assertNotIn("$0", results.usage_line({}))
        self.assertNotIn(
            "$0", results.usage_line({"costStatus": "unpriced", "costUsd": 0})
        )

    def test_browser_rejects_untrusted_output_and_large_input(self):
        image = "sha256:" + "1" * 64
        with patch("factory.browser_box.run_container", return_value=b"<html>") as run:
            with self.assertRaises(WorkerError):
                browser_box.broker(
                    io.BytesIO(image.encode() + b"\nmobile-png-v1\n<html>"), image
                )
            self.assertTrue(run.call_args.kwargs["preview"])
            with self.assertRaises(ValueError):
                browser_box.broker(
                    io.BytesIO(image.encode() + b"\nmobile-png-v1\n" + b"x" * 512001),
                    image,
                )
            self.assertEqual(1, run.call_count)

    def test_cross_project_refused_before_reading_output(self):
        client = Mock()
        client._request.return_value = dict(
            companyId="one", projectId="other", scope="board"
        )
        self.assertFalse(lab_results.publish(client, "one", "target", str(uuid4()), {}))
        self.assertEqual(1, client._request.call_count)
        client.attach_preview.assert_not_called()

    def test_receipt_cache_follows_only_the_current_company_window(self):
        client = Mock()
        cid, pid, iid = (str(uuid4()) for _ in range(3))
        agent = lab_results.reference_agent_ids(cid)["pm"]
        run = dict(
            id=str(uuid4()),
            companyId=cid,
            agentId=agent,
            issueId=iid,
            status="succeeded",
        )
        current = [run]
        project = dict(id=pid, companyId=cid, visibility="private")
        client._request.side_effect = lambda method, path: (
            project if path.startswith("projects/") else current
        )
        seen = {"old": {"obsolete"}}
        with patch.object(
            lab_results, "publish", side_effect=[False, True, True]
        ) as write:
            lab_results.sync(client, cid, pid, seen)
            self.assertEqual(seen, {})
            lab_results.sync(client, cid, pid, seen)
            lab_results.sync(client, cid, pid, seen)
            self.assertEqual(write.call_count, 2)
            current.append(dict(run, id=str(uuid4())))
            lab_results.sync(client, cid, pid, seen)
            self.assertEqual(write.call_count, 3)
            project["id"] = "different"
            with self.assertRaises(lab_results.PaperclipError):
                lab_results.sync(client, cid, pid, seen)

    def test_native_only_project_outputs_with_verified_origin(self):
        client = Mock()
        iid = str(uuid4())
        path = "issues/" + iid
        client.identity.return_value = {"userId": "owner"}
        store = {
            path: dict(companyId="one", projectId="p", scope="board", id=iid),
            path + "/runs": [
                dict(
                    contextIssueId=iid,
                    agentId="d",
                    status="succeeded",
                    adapterType="codex_local",
                    runId=str(uuid4()),
                    createdAt="today",
                )
            ],
            path + "/comments": [
                dict(createdByRunId="unrelated", body="```html\n<html></html>\n```")
            ],
        }
        writes = []

        def request(method, url, body=None):
            if method == "PUT":
                self.assertEqual(path + "/documents/run-results", url)
                writes.append(body)
                store[url] = dict(
                    body, createdByUserId="owner", updatedByUserId="owner"
                )
            if url.startswith("heartbeat-runs/"):
                return dict(
                    companyId="one", issueId=iid, agentId="d", id=url.split("/")[-1]
                )
            if url not in store:
                raise lab_results.PaperclipError("missing", 404)
            return store[url]

        client._request.side_effect = request
        for _ in range(2):
            self.assertTrue(
                lab_results.publish(client, "one", "p", iid, {"d": "Designer"})
            )
        self.assertEqual(1, len(writes))
        self.assertIn("Usage unavailable", writes[0]["body"])
        client.attach_preview.assert_not_called()

    def test_new_project_hires_two_independent_designers_for_two_projects(self):
        from factory.native_sync import install_designer

        client = Mock()
        client.hire_role.side_effect = lambda **kw: kw["marker"]
        teams = []
        for project in ("first", "second"):
            team = {
                "company_id": "same",
                "project_id": project,
                "agents": {"pm": "pm-" + project},
            }
            install_designer(None, client, project, team, new_team=True)
            teams.append(team)
        self.assertNotEqual(
            teams[0]["agents"]["designer"], teams[1]["agents"]["designer"]
        )
        self.assertEqual(
            [a.kwargs["manager"] for a in client.hire_role.call_args_list],
            ["pm-first", "pm-second"],
        )
