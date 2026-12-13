import unittest
from unittest.mock import MagicMock, patch

from factory import skill_pack, studio
from factory.native_documents import report
from factory.workers import TEAM, WorkerError


class StudioTest(unittest.TestCase):
    def test_only_local_tools(self):
        for case in (
            {
                "input": [
                    {"type": "additional_tools", "tools": [{"type": "web_search"}]}
                ]
            },
            {
                "input": [
                    {
                        "type": "message",
                        "content": [
                            {"type": "input_image", "image_url": "https://host/photo"}
                        ],
                    }
                ]
            },
            {"input": [], "tools": [{"type": "namespace", "tools": [{"type": "mcp"}]}]},
        ):
            with self.assertRaises(WorkerError):
                studio.build_request(case, TEAM["Developer"])
        got = studio.build_request(
            {
                "model": "other",
                "store": True,
                "previous_response_id": "other",
                "input": [],
            },
            TEAM["Developer"],
        )
        self.assertEqual(got["model"], TEAM["Developer"])
        self.assertNotIn("previous_response_id", got)
        self.assertFalse(got["store"])

    def test_video_link_requires_known_attachment(self):
        issue = {"id": "A", "identifier": "DAR-1"}
        run = {
            "id": "B",
            "candidate": {"revision": "r"},
            "decisions": [],
            "review": {"revision": "r", "approved": True},
            "budget": {"estimated_usd": "0.11"},
            "result": {"revision": "r", "preview_url": "https://product.example"},
        }
        with patch(
            "factory.native_documents.document",
            return_value={"key": "test", "revisionId": "2"},
        ):
            self.assertNotIn("Watch demo", report(None, issue, run))
            self.assertIn(
                "Watch demo",
                report(None, issue, run, video="/api/attachments/123/content"),
            )

    def test_search_uses_only_public_prompt(self):
        model = MagicMock()
        model.meter.return_value = {
            "output": [
                {"type": "web_search_call"},
                {
                    "type": "message",
                    "content": [
                        {
                            "text": "Sample",
                            "annotations": [
                                {
                                    "type": "url_citation",
                                    "url": "https://example.org/page",
                                }
                            ],
                        }
                    ],
                },
            ]
        }
        ctx = MagicMock(model=TEAM["PM"], role="PM")
        evidence = studio.research(model, ctx, "Test browser libraries")
        self.assertIn("https://example.org/page", str(evidence))
        body = model.meter.call_args.args[2]
        self.assertEqual(body["input"], "Test browser libraries")
        self.assertEqual(body["max_tool_calls"], 1)
        with self.assertRaises(WorkerError):
            studio.research(model, ctx, "OPENAI_API_KEY=sk-test")

    def test_provisioning_only_adds_pinned_company_skills(self):
        calls = []

        def api(method, path, data=None):
            if method == "GET":
                return []
            if method == "PATCH":
                self.assertEqual(path, "companies/c/skills/frontend-design/files")
                self.assertEqual(data["path"], "LICENSE.txt")
                self.assertIn("Apache License", data["content"])
                self.assertFalse(data["executable"])
                self.assertEqual(data["expectedVersionId"], "v1")
                return {}
            calls.append((path, data))
            slug = data.get("name", "")
            return {"key": "company/c/" + slug, "id": slug, "currentVersionId": "v1"}

        skill_pack.provision_skills(
            api,
            {
                "company_id": "c",
                "agents": {"pm": "p", "designer": "ui", "developer": "d", "reviewer": "r"},
            },
        )
        installs = len(skill_pack.PINS)
        self.assertEqual(len(calls), installs + 4)
        for _, payload in calls[:installs]:
            self.assertEqual(payload["sharingScope"], "company")
        expected = {
            "p": ["create-prd", "interview-script", "darkroom-interface-review"],
            "ui": [
                "frontend-design", "darkroom-interface-review", "darkroom-mobile-design",
                "darkroom-art-direction", "darkroom-visual-references",
            ],
            "d": ["darkroom-interface-review"],
            "r": ["darkroom-interface-review"],
        }
        for path, payload in calls[installs:]:
            self.assertEqual(payload["mode"], "add")
            self.assertEqual(
                payload["desiredSkills"],
                ["company/c/" + slug for slug in expected.pop(path.split("/")[1])],
            )
        self.assertFalse(expected)
