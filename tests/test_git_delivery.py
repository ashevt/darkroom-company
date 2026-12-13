"""No repository access before project, native review and document authorship agree."""

import base64
import unittest
from unittest.mock import patch

from deploy.paperclip.git_delivery import collect, deliver
from factory.git_preview import DeliveryError
from specs.steps.preview_fixture import PreviewBoard


class GitDeliveryTest(unittest.TestCase):
    def setUp(self):
        b = self.board = PreviewBoard()
        b.finish()
        self.cfg = dict(
            company=b.cid,
            project=b.pid,
            issue=b.root,
            owner="owner",
            repository="one/demo",
            source="main",
            directory="apps/demo",
            base="c" * 40,
            agents={role: b.agents[role] for role in ("developer", "reviewer", "pm")},
        )
        self.path = path = "issues/" + b.dev
        self.doc = b.data[path + "/documents/git-candidate"] = dict(
            companyId=b.cid,
            issueId=b.dev,
            createdByAgentId=b.agents["developer"],
            updatedByAgentId=b.agents["developer"],
            body=base64.b64encode(b"bundle").decode(),
            updatedAt="2025-10-01T00:00:00.000Z",
        )
        self.dev, self.reviewer = b.data[path + "/comments"]
        self.pair = "a" * 40 + " " + "b" * 40
        self.dev["body"] = "Testing\nCANDIDATE " + self.pair
        self.reviewer["body"] = "VERIFIED " + self.pair + "\nBrowser passed"

    def test_pinned_branch_and_reviewed_bytes(self):
        with patch(
            "deploy.paperclip.git_delivery.git.publish", return_value="b" * 40
        ) as send:
            docs = {}
            path = "issues/" + self.board.root + "/documents"

            def api(method, key, payload=None):
                if key == path:
                    return [{"key": k.split("/")[-1]} for k in docs]
                if key.startswith(path + "/"):
                    if method == "PUT":
                        self.assertNotIn(key, docs)
                        docs[key] = dict(
                            payload, createdByUserId="owner", updatedByUserId="owner"
                        )
                    return docs[key]
                return self.board._request(method, key, payload)

            receipt = deliver(api, self.cfg, "fake")
            self.assertEqual(receipt, deliver(api, self.cfg, "fake"))
            self.assertIn(receipt["commit"], docs[path + "/git-receipt"]["body"])
        self.assertEqual(receipt["branch"], "paperclip/" + self.board.root)
        self.assertEqual(
            send.call_args.args[5:],
            (b"bundle", ("a" * 40, "b" * 40), ("a" * 40, "b" * 40)),
        )

    def test_refuse_before_accessing_git(self):
        b = self.board
        for record, change in [
            (self.cfg, dict(owner="another")),
            (b.data["projects/" + b.pid], dict(visibility="company")),
            (b.data["issues/" + b.root], dict(status="cancelled")),
            (b.data[self.path], dict(projectId="sibling")),
            (b.data[self.path], dict(executionState={})),
            (self.doc, dict(updatedByAgentId=b.agents["pm"])),
            (self.doc, dict(updatedAt="2027")),
            (self.dev, dict(editedAt="2027")),
            (self.reviewer, dict(body="VERIFIED " + self.pair[::-1])),
            (
                self.reviewer,
                dict(body=self.reviewer["body"] + "\nVERIFIED " + self.pair),
            ),
        ]:
            with (
                self.subTest(change=change),
                patch.dict(record, change),
                patch("deploy.paperclip.git_delivery.git.publish") as send,
            ):
                with self.assertRaises(DeliveryError):
                    deliver(b._request, self.cfg, "fake")
                send.assert_not_called()

    def test_wait_for_reviewer_run_to_finish(self):
        self.board.data[self.path + "/runs"][-1]["status"] = "running"
        self.assertIsNone(collect(self.board._request, self.cfg))

    def test_start_records_seed_before_first_wake_and_allows_partial_retry(self):
        path = "issues/" + self.board.root
        task = self.board.data[path]
        task["status"] = "backlog"
        docs = {}
        attempts = []
        self.board.data[
            f"companies/{self.board.cid}/issues?parentId={self.board.root}"
        ] = []

        def api(method, key, payload=None):
            if key == path + "/documents":
                return [{"key": k.rsplit("/", 1)[-1]} for k in docs]
            if key.startswith(path + "/documents/"):
                if method == "PUT":
                    self.assertEqual(task["status"], "backlog")
                    self.assertNotIn(key, docs)
                    docs[key] = dict(
                        payload, createdByUserId="owner", updatedByUserId="owner"
                    )
                return docs[key]
            if method == "PATCH":
                self.assertEqual(key, path)
                self.assertEqual(len(docs), 2)
                attempts.append(payload["status"])
                if len(attempts) == 1:
                    raise TimeoutError
                task.update(payload)
                return task
            return self.board._request(method, key, payload)

        with (
            patch("deploy.paperclip.git_delivery.git.seed", return_value=b"base"),
            patch("deploy.paperclip.git_delivery.git.publish") as send,
        ):
            with self.assertRaises(TimeoutError):
                deliver(api, self.cfg, "fake", start=True)
            with self.assertRaisesRegex(DeliveryError, "Waiting for"):
                deliver(api, self.cfg, "fake", start=True)
            self.assertEqual(task["status"], "todo")
            with self.assertRaisesRegex(DeliveryError, "backlog"):
                deliver(api, self.cfg, "fake", start=True)
            send.assert_not_called()

    def test_protected_preview_handoff_uses_one_native_comment_key(self):
        from uuid import UUID

        self.cfg["vercelProject"] = "prj_A"
        path = "issues/" + self.board.root
        comments = {}
        docs = {}
        url = "https://site.vercel.app"

        def api(method, key, body=None):
            if key == path + "/comments":
                self.assertEqual(method, "POST")
                self.assertIn(url, body["body"])
                self.assertIn("b" * 40, body["body"])
                comments[UUID(body["clientRequestId"])] = body
                return body
            if key == path + "/documents":
                return [{"key": k.rsplit("/", 1)[-1]} for k in docs]
            if key.startswith(path + "/documents/"):
                if method == "PUT":
                    self.assertNotIn(key, docs)
                    docs[key] = dict(
                        body, createdByUserId="owner", updatedByUserId="owner"
                    )
                return docs[key]
            return self.board._request(method, key, body)

        with (
            patch("deploy.paperclip.git_delivery.git.publish", return_value="b" * 40),
            patch("deploy.paperclip.git_delivery.project_for"),
            patch("deploy.paperclip.git_delivery.protected_preview", return_value=url),
        ):
            self.board.data[path]["status"] = "blocked"
            for _ in range(2):
                self.assertEqual(deliver(api, self.cfg, "fake")["preview"], url)
            self.assertEqual(len(comments), 1)
            self.assertEqual(len(docs), 2)
            comments.clear()
            self.board.data[path]["status"] = "done"
            deliver(api, self.cfg, "fake")
            self.assertEqual(comments, {})


class PreviewSafetyTest(unittest.TestCase):
    def test_refuse_a_wrong_target_or_failed_build_without_posting(self):
        from factory.vercel_preview import protected_preview

        cfg = dict(repository="one/demo", directory="apps/demo", vercelProject="prj_A")
        project = dict(
            id="prj_A",
            name="demo",
            accountId="team",
            rootDirectory="apps/demo",
            ssoProtection=dict(deploymentType="all_except_custom_domains"),
            link=dict(
                type="github", repoId=1, org="one", repo="demo", productionBranch="main"
            ),
        )
        receipt = dict(branch="paperclip/example", commit="a" * 40)
        row = dict(
            uid="dpl_X",
            id="dpl_X",
            target=None,
            projectId="prj_A",
            readyState="READY",
            meta=dict(
                githubRepoId="1",
                githubCommitRef=receipt["branch"],
                githubCommitSha=receipt["commit"],
            ),
            url="site.vercel.app",
        )
        detail = dict(row)
        env = {"envs": []}

        class Provider:
            team = "team"

            def api(self, path, method="GET", body=None, **query):
                assert method == "GET"
                return {
                    "/v9/projects/prj_A": project,
                    "/v9/projects/prj_A/env": env,
                    "/v6/deployments": {"deployments": [row]},
                    "/v13/deployments/dpl_X": detail,
                }[path]

        for obj, change in [
            (project, dict(ssoProtection=None)),
            (project, dict(rootDirectory="apps/other")),
            (project["link"], dict(productionBranch=receipt["branch"])),
            (env, dict(envs=[{"key": "private"}])),
            (detail, dict(target="production")),
            (detail, dict(readyState="ERROR")),
            (detail, dict(readyState="BLOCKED", readyStateReason="review required")),
            (detail, dict(meta={})),
            (detail, dict(projectId="prj_B")),
            (detail, dict(url="site.vercel.app.example.org")),
        ]:
            with (
                self.subTest(change=change),
                patch.dict(obj, change),
                self.assertRaises(DeliveryError),
            ):
                protected_preview(Provider(), cfg, receipt, timeout=0)
