import unittest
from unittest.mock import Mock, patch

from deploy.paperclip import operations as ops
from factory import native_sync
from factory import organization as org
from factory.paperclip import PaperclipError
from factory.paperclip_codex import (
    matches_config,
    profile,
    validate,
    workspace,
    worktrees,
)


class Organization(unittest.TestCase):
    def test_skill_or_employee_before_new_authority(self):
        api = Mock()
        for expected, kw in (
            ("teach", {"skills": ["citations"]}),
            ("reuse", {"employees": ["citations"]}),
        ):
            self.assertEqual(
                ops.propose(
                    api,
                    {"company_id": "c", "project_id": "p"},
                    "hr",
                    {},
                    None,
                    capability="citations",
                    **kw,
                ),
                {"action": expected},
            )
        api.assert_not_called()

    def test_promotion_requires_reference_and_holdout(self):
        cases = {"reference/review": True, "holdout/foreign": True}
        for bad in (
            {},
            {"reference/review": True},
            {**cases, "holdout/foreign": 1},
            {**cases, "holdout/foreign": False},
        ):
            self.assertEqual(org.compare(cases, bad)["decision"], "retain")
        self.assertEqual(org.compare(cases, cases)["decision"], "owner_review")

    def test_foreign_dependency_is_rejected(self):
        team = {
            "company_id": "c",
            "project_id": "p",
            "agents": {"pm": "p", "developer": "d", "reviewer": "r"},
        }
        child = {"id": "a", "companyId": "c", "projectId": "p", "parentId": "parent"}
        for other in (
            child,
            dict(child, id="b", companyId="other"),
            dict(child, id="b", parentId="other"),
        ):
            with self.assertRaises(ValueError):
                org.integration(team, "parent", [child, other])

    def test_native_staff_and_budget_validation(self):
        pid = "55bc4a48-007e-458a-9001-7f9022257231"
        team = native_sync.cached_team(
            {
                "company": "c",
                "project": pid,
                "agent/pm": "p",
                "agent/developer": "d",
                "agent/reviewer": "r",
                "staff/hr": "h",
            }
        )
        data = {}

        def get(method, path):
            self.assertEqual(method, "GET")
            return data[path]

        client = Mock(_request=get)
        project = data["projects/" + pid] = {
            "id": pid,
            "companyId": "c",
            "visibility": "private",
            "primaryWorkspace": {"id": "w", "cwd": workspace(pid)},
            "executionWorkspacePolicy": worktrees("w"),
        }
        members = data["projects/" + pid + "/access-members"] = []
        data["companies/c/budgets/overview"] = {
            "policies": [
                {
                    "companyId": "c",
                    "scopeType": "company",
                    "scopeId": "c",
                    "metric": "billed_cents",
                    "windowKind": "calendar_month_utc",
                    "isActive": True,
                    "amount": 5000,
                    "hardStopEnabled": True,
                    "unpricedUsagePolicy": "block",
                    "reservationCents": 50,
                }
            ]
        }
        data["companies/c/ai-connections"] = {
            "connections": [
                {
                    "id": "conn",
                    "grantId": "g",
                    "provider": "openai",
                    "ownership": "shared",
                    "companyId": "c",
                    "status": "connected",
                    "method": "subscription",
                }
            ]
        }
        for role, aid in {**team["agents"], **team["staff"]}.items():
            members.append({"subjectId": aid, "subjectType": "agent"})
            data["agents/" + aid + "/project-access"] = {"projectIds": []}
            data["agents/" + aid] = {
                "id": aid,
                "name": org.STAFF["hr"][0] if role == "hr" else role,
                "status": "idle",
                "companyId": "c",
                "metadata": {
                    "darkroomProjectId": pid,
                    "darkroomRoleId": aid,
                    "staffRole": role,
                },
                "reportsTo": None if role == "pm" else "p",
                "adapterType": "codex_local",
                "adapterConfig": dict(
                    profile(pid, role, "subscription"),
                    instructionsBundleMode="managed",
                    instructionsFilePath="AGENTS.md",
                ),
                "runtimeConfig": {
                    "heartbeat": ops.heartbeat(role, parallel=True),
                    "aiConnection": {
                        "mode": "shared",
                        "provider": "openai",
                        "method": "subscription",
                        "connectionId": "conn",
                        "grantId": "g",
                    },
                },
                "permissions": ops.permissions(role),
            }
        with patch.dict("os.environ", DARKROOM_NATIVE_DELIVERY="1"):
            self.assertEqual(native_sync.verify_team(client, team), team)
            members.append({"subjectId": "extra", "subjectType": "agent"})
            with self.assertRaises(PaperclipError):
                native_sync.verify_team(client, team)
        cfg = data["agents/h"]["adapterConfig"]
        self.assertFalse(
            matches_config(
                dict(cfg, command="/other"), profile(pid, "hr", "subscription")
            )
        )
        cfg["timeoutSec"] = 300
        with self.assertRaises(PaperclipError):
            validate(client, team, project, migration=True)
