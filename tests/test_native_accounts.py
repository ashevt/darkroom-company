"""Connection changes leave selection and credential storage in Paperclip."""

import unittest
from copy import deepcopy
from uuid import uuid4

from deploy.paperclip.accounts import apply, plan
from deploy.paperclip.company import files
from factory.paperclip import PaperclipError
from factory.paperclip_accounts import checked_choice


class Connections(unittest.TestCase):
    def setUp(self):
        self.company, self.agent = str(uuid4()), str(uuid4())
        self.connection = dict(
            companyId=self.company,
            ownership="personal",
            isDefault=True,
            status="connected",
            provider="anthropic",
            method="subscription",
        )
        self.role = dict(
            companyId=self.company,
            id=self.agent,
            status="idle",
            adapterType="claude_local",
            runtimeConfig=dict(
                aiConnection=dict(
                    mode="shared",
                    provider="anthropic",
                    method="subscription",
                    grantId="g",
                    connectionId="c",
                ),
                heartbeat=dict(enabled=False, wakeOnDemand=True),
            ),
        )
        self.writes = 0

    def api(self, method, path, body=None):
        if path == f"companies/{self.company}/ai-connections":
            return {"connections": [self.connection]}
        self.assertEqual(path, "agents/" + self.agent)
        if method == "PATCH":
            self.writes += 1
            self.role.update(body)
        return deepcopy(self.role)

    def migrate(self):
        return plan(self.api, self.company, [self.agent, self.agent])

    def test_idempotent_personal_mode_preserves_harness_and_wakes(self):
        updates = self.migrate()
        self.assertEqual(self.writes, 0)
        apply(self.api, updates)
        self.assertFalse(self.migrate())
        self.assertEqual(self.writes, 1)
        self.assertEqual(self.role["adapterType"], "claude_local")
        runtime = self.role["runtimeConfig"]
        self.assertTrue(runtime["heartbeat"]["wakeOnDemand"])
        self.assertEqual(
            checked_choice(self.company, runtime["aiConnection"], []),
            "responsible_user",
        )

    def test_drift_and_missing_or_foreign_personal_defaults(self):
        updates = self.migrate()
        self.role["runtimeConfig"]["heartbeat"]["enabled"] = True
        with self.assertRaises(PaperclipError):
            apply(self.api, updates)
        original = self.connection
        for attrs in (
            dict(isDefault=False),
            dict(ownership="shared"),
            dict(companyId="other"),
            dict(provider="openai"),
            dict(method="api_key"),
            dict(status="expired"),
        ):
            self.connection = dict(original, **attrs)
            with self.assertRaises(PaperclipError):
                self.migrate()
        self.assertEqual(self.writes, 0)

    def test_no_provider_specific_credentials_in_portable_files(self):
        claude = files(adapter="claude_local")
        self.assertEqual(claude.pop(".paperclip.yaml").count("type: claude_local"), 4)
        default = files()
        default.pop(".paperclip.yaml")
        self.assertEqual(default, claude)
        with self.assertRaises(ValueError):
            files(adapter="test\n  runner: process")


class RunReceipts(unittest.TestCase):
    def setUp(self):
        self.data = {}
        for request in ("a", "b"):
            root = dict(
                id=request,
                companyId="team",
                projectId="project",
                status="done",
                createdByUserId=request,
            )
            self.data["issues/" + request] = root
            child = dict(root, id=request + "-child", parentId=request)
            self.data[f"companies/team/issues?parentId={request}"] = [child]
            self.data[f"companies/team/issues?parentId={child['id']}"] = []
            for task, roles in ((root, "p"), (child, "der")):
                runs = []
                self.data["issues/" + task["id"] + "/runs"] = runs
                for role in roles:
                    rid = request + role
                    runs.append(
                        dict(runId=rid, agentId=role, contextIssueId=task["id"])
                    )
                    auth = dict(
                        mode="responsible_user",
                        method="subscription",
                        provider="openai",
                        responsibleUserId=request,
                        grantId=request,
                        connectionId=request,
                    )
                    self.data["heartbeat-runs/" + rid] = dict(
                        id=rid,
                        issueId=task["id"],
                        agentId=role,
                        companyId="team",
                        responsibleUserId=request,
                        status="succeeded",
                        contextSnapshot=dict(aiConnection=auth),
                    )

    def verify(self):
        from deploy.paperclip.check_subscriptions import verify

        def read(method, path):
            self.assertEqual(method, "GET")
            return self.data[path]

        return verify(read, "team", ["a", "b"], list("pder"))

    def test_requires_all_receipts_including_the_reviewer(self):
        self.assertEqual(self.verify(), 8)
        auth = self.data["heartbeat-runs/br"]["contextSnapshot"]["aiConnection"]
        for field, value in dict(
            mode="shared",
            method="api_key",
            responsibleUserId="a",
            grantId="a",
            connectionId=None,
        ).items():
            old = auth[field]
            auth[field] = value
            with self.assertRaises(PaperclipError):
                self.verify()
            auth[field] = old

    def test_child_watchdog_cannot_charge_another_owner_or_lack_a_receipt(self):
        data = self.data
        data["companies/team/issues?parentId=b-child"] = [
            dict(
                id="watch",
                companyId="team",
                projectId="project",
                parentId="b-child",
                status="done",
            )
        ]
        data["companies/team/issues?parentId=watch"] = []
        runs = data["issues/watch/runs"] = []
        with self.assertRaises(PaperclipError):
            self.verify()
        runs.append(dict(runId="wp", agentId="p", contextIssueId="watch"))
        data["heartbeat-runs/wp"] = dict(
            data["heartbeat-runs/ap"], id="wp", issueId="watch"
        )
        with self.assertRaises(PaperclipError):
            self.verify()
        data["heartbeat-runs/wp"] = dict(
            data["heartbeat-runs/bp"], id="wp", issueId="watch"
        )
        self.assertEqual(self.verify(), 9)
