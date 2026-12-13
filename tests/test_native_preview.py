"""Boundary checks for private Paperclip handoffs and the public preview sink."""

import json
import os
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from factory import lab_results, native_preview
from factory.product_providers import Vercel
from specs.steps.preview_fixture import PreviewBoard


class NativePreview(unittest.TestCase):
    def setUp(self):
        b = self.board = PreviewBoard()
        b.finish()
        self.root = b.data["issues/" + b.root]
        self.dev = b.data["issues/" + b.dev]
        self.approval = b.data["issues/" + b.dev + "/comments"][1]

    def refused(self):
        self.board.sync()
        self.assertEqual(self.board.uploads, [])
        self.assertIsNone(self.board.receipt)

    def test_private_root_and_created_title(self):
        b = self.board
        for key, invalid in dict(
            title="[Preview] Added later",
            companyId=str(uuid4()),
            projectId=str(uuid4()),
            scope="agent",
            archivedAt="now",
            createdByUserId="visitor",
            status="blocked",
            parentId=b.dev,
        ).items():
            with self.subTest(key=key), patch.dict(self.root, {key: invalid}):
                self.refused()
        event = b.data["issues/" + b.root + "/activity"][0]
        with patch.dict(event, actorType="agent"):
            self.refused()

    def test_no_foreign_or_incomplete_child(self):
        for key, invalid in dict(
            parentId=str(uuid4()),
            companyId=str(uuid4()),
            projectId=str(uuid4()),
            status="cancelled",
            createdByAgentId=str(uuid4()),
            scope="board",
        ).items():
            with self.subTest(key=key), patch.dict(self.dev, {key: invalid}):
                self.refused()

    def test_independent_latest_run_bound_to_revision(self):
        b = self.board
        for key, invalid in dict(
            authorAgentId=b.agents["developer"],
            createdByRunId=str(uuid4()),
            createdAt="2020",
            body="APPROVE another page",
            deletedAt="now",
        ).items():
            with self.subTest(key=key), patch.dict(self.approval, {key: invalid}):
                self.refused()
        runs = b.data["issues/" + b.dev + "/runs"]
        for key, invalid in dict(
            contextIssueId=b.root, status="failed", adapterType="process"
        ).items():
            with self.subTest(key=key), patch.dict(runs[-1], {key: invalid}):
                self.refused()
        runs.append(
            dict(runs[-1], runId=str(uuid4()), createdAt="2027", status="running")
        )
        self.refused()

    def test_only_the_native_transfer_to_our_reviewer_counts_as_a_handoff(self):
        b = self.board
        run = b.data["issues/" + b.dev + "/runs"][0]
        run.update(status="cancelled", errorCode="issue_reassigned")
        event = dict(
            companyId=b.cid,
            entityId=b.dev,
            actorType="agent",
            actorId=b.agents["developer"],
            runId=run["runId"],
            action="issue.updated",
            details=dict(
                status="in_review",
                assigneeAgentId=b.agents["reviewer"],
                executionState=dict(status="pending", currentStageType="review"),
            ),
        )
        b.data["issues/" + b.dev + "/activity"] = [event]
        with patch.dict(event, runId=str(uuid4())):
            self.refused()
        with patch.dict(event["details"], assigneeAgentId=b.agents["pm"]):
            self.refused()
        with patch.dict(run, errorCode="cancelled"):
            self.refused()
        b.sync()
        self.assertEqual(b.uploads, [b.source.encode()])

    def test_approval_comment_alone_is_insufficient(self):
        stage = self.dev["executionPolicy"]["stages"][0]
        state = self.dev["executionState"]
        with patch.dict(state, lastDecisionOutcome="changes_requested"):
            self.refused()
        with patch.dict(state, completedStageIds=[]):
            self.refused()
        with patch.dict(state["returnAssignee"], agentId=self.board.agents["pm"]):
            self.refused()
        with patch.dict(
            stage["participants"][0], agentId=self.board.agents["developer"]
        ):
            self.refused()

    def test_revision_changed_while_rendering(self):
        b = self.board
        deploy = Mock()
        native_preview.publish(
            b,
            b.cid,
            b.pid,
            b.root,
            deploy=deploy,
            render=lambda *_: b.invalidate("source"),
        )
        deploy.assert_not_called()

    def test_receipt_reserved_by_person(self):
        b = self.board
        b.receipt = {"body": "manual notes"}
        b.sync()
        self.assertFalse(b.uploads)
        self.assertEqual(b.receipt["body"], "manual notes")

    def test_publisher_needs_explicit_scope_and_retries_without_agent_wakes(self):
        b = self.board
        c = Mock()
        project = b.data["projects/" + b.pid]
        runs = [
            dict(
                companyId=b.cid,
                agentId=b.agents["pm"],
                issueId=b.root,
                status="succeeded",
                id=str(uuid4()),
            )
        ]
        c._request.side_effect = lambda m, p: (
            project if p.startswith("projects/") else runs
        )
        with (
            patch.object(lab_results, "publish", return_value=True),
            patch.object(
                lab_results, "publish_preview", side_effect=[False, True]
            ) as send,
            patch.dict(os.environ, DARKROOM_PUBLIC_PREVIEWS="other/project"),
        ):
            lab_results.sync(c, b.cid, b.pid, {})
            send.assert_not_called()
            os.environ["DARKROOM_PUBLIC_PREVIEWS"] = f"{b.cid}/{b.pid}"
            seen = {}
            for _ in range(3):
                lab_results.sync(c, b.cid, b.pid, seen)
            self.assertEqual(send.call_count, 2)
            self.assertTrue(
                all(call.args[0] == "GET" for call in c._request.call_args_list)
            )

    def test_provider_receives_only_static_files_and_a_fixed_policy(self):
        v = Vercel()
        with patch.object(v, "_upload_preview") as upload:
            v.create(
                {"id": "id", "name": "demo"},
                {"public/index.html": "page"},
                "abc",
                "prototype-abc",
            )
        payload = upload.call_args.args[1]
        self.assertEqual(payload["target"], "staging")
        self.assertEqual(payload["projectSettings"]["buildCommand"], "")
        assets = {a["file"]: a["data"] for a in payload["files"]}
        self.assertEqual(
            set(assets),
            {"index.html", ".well-known/darkroom-revision.json", "vercel.json"},
        )
        policy = json.loads(assets["vercel.json"])["headers"][0]["headers"][0]["value"]
        self.assertIn("connect-src 'none'", policy)
        self.assertIn("form-action 'none'", policy)


class PreviewSetup(unittest.TestCase):
    def test_connected_pm_uses_astra_63_without_changing_studio_or_peers(self):
        from deploy.paperclip.autonomy import connected_profile
        from factory.paperclip_codex import profile

        pid = str(uuid4())
        studio = profile(pid, "pm", "subscription")
        self.assertEqual(studio["model"], "gpt-6.2-astra")
        pm = connected_profile(pid, "pm")
        self.assertEqual(pm["modelReasoningEffort"], "medium")
        self.assertEqual(
            pm,
            dict(
                studio,
                model="gpt-6.3-astra",
                command="/usr/local/lib/codex/releases/darkroom-0.177.4/bin/codex",
            ),
        )
        for role in ("designer", "developer", "reviewer"):
            self.assertEqual(connected_profile(pid, role), profile(pid, role, "subscription"))


    def test_pm_payloads_defer_implementation_and_preserve_review(self):
        from deploy.paperclip.autonomy import guide
        from factory.paperclip import reference_agent_ids

        cid, pid = str(uuid4()), str(uuid4())
        ids = reference_agent_ids(cid)
        text = guide("pm", cid, pid)
        design, work = json.loads(text[text.rindex("\n[") :])
        self.assertEqual(design["assigneeAgentId"], ids["designer"])
        self.assertEqual(work["assigneeAgentId"], ids["developer"])
        self.assertNotIn("blockedByIssueIds", work)
        self.assertEqual(work["watchdog"]["agentId"], ids["pm"])
        (stage,) = work["executionPolicy"]["stages"]
        self.assertEqual(stage["type"], "review")
        self.assertEqual(
            stage["participants"], [{"type": "agent", "agentId": ids["reviewer"]}]
        )
        for role in ids:
            instructions = guide(role, cid, pid)
            self.assertIn("/usr/local/bin/chromium", instructions)
            self.assertIn("offline: true", instructions)
            self.assertNotIn("designId", instructions)

    def test_no_writes_to_foreign_or_public_projects(self):
        from deploy.paperclip.autonomy import configure

        b = PreviewBoard()
        for key, value in (("companyId", str(uuid4())), ("visibility", "public")):
            with (
                patch.dict(b.data["projects/" + b.pid], {key: value}),
                self.assertRaisesRegex(RuntimeError, "Check project"),
            ):
                configure(b, b.cid, b.pid)

    def test_publication_rechecks_project_after_render(self):
        b = PreviewBoard()
        b.finish()
        with (
            patch.dict(b.data["projects/" + b.pid], visibility="public"),
            self.assertRaisesRegex(RuntimeError, "scope changed"),
        ):
            b.sync()
        self.assertFalse(b.uploads)

    def test_new_revision_needs_new_verdict(self):
        b = PreviewBoard()
        b.finish()
        dev = "issues/" + b.dev
        old = b.data[dev + "/runs"][0]
        run = dict(old, runId=str(uuid4()), createdAt="2026-01-01T00:12:00.000Z")
        b.data[dev + "/runs"].append(run)
        old_submission = b.data[dev + "/comments"][0]
        b.data[dev + "/comments"].append(
            dict(
                old_submission, createdByRunId=run["runId"], createdAt=run["createdAt"]
            )
        )
        b.sync()
        self.assertFalse(b.uploads)


class PreviewReadback(unittest.TestCase):
    def setUp(self):
        import hashlib

        self.host = Mock()
        self.data = PreviewBoard.source.encode()
        self.digest = hashlib.sha256(self.data).hexdigest()
        self.team = {"company": str(uuid4()), "project": str(uuid4())}
        self.host.project.return_value = {"id": "preview-project"}
        self.host.live_production.return_value = {"deployment_id": "original"}
        self.host.find_deployment.return_value = {"id": "prior-upload"}
        self.host.deployment.return_value = {
            "readyState": "READY",
            "projectId": "preview-project",
            "meta": {
                "darkroomOperation": "prototype-" + self.digest,
                "darkroomRevision": self.digest,
            },
            "target": "staging",
            "url": "existing.vercel.app",
        }
        self.host.probe.return_value = "ready"
        self.conn = self.enterContext(
            patch("factory.static_deploy.http.client.HTTPSConnection")
        ).return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = self.data

    def test_resume_after_provider_accepted_upload_before_receipt_was_saved(self):
        from factory.static_deploy import preview

        url = preview(self.team, self.data, provider=self.host)
        self.assertEqual(url, "https://existing.vercel.app")
        self.host.find_deployment.assert_called_once_with(
            {"id": "preview-project"}, "prototype-" + self.digest, "preview"
        )
        self.host.deployment.assert_called_once_with("prior-upload")
        self.host.create.assert_not_called()
        self.conn.request.assert_called_once_with("GET", "/")
        self.conn.close.assert_called_once()

    def test_wrong_public_page_is_not_a_receipt(self):
        from factory.static_deploy import preview

        self.response.read.return_value = b"Access required"
        with self.assertRaisesRegex(RuntimeError, "bytes changed"):
            preview(self.team, self.data, provider=self.host)
        self.host.create.assert_not_called()

    def test_do_not_visit_foreign_target_or_production(self):
        from factory.static_deploy import preview

        for key, value in [
            ("projectId", "foreign"),
            ("target", "production"),
            ("url", "other.example"),
        ]:
            with (
                patch.dict(self.host.deployment.return_value, {key: value}),
                self.assertRaisesRegex(RuntimeError, "staging target"),
            ):
                preview(self.team, self.data, provider=self.host)
        self.host.probe.assert_not_called()
        self.conn.request.assert_not_called()
