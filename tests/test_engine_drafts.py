"""Signed-in transport checks for private drafting and explicit routine policy."""

import unittest

from factory import access
from specs.steps.world import World


class DraftAndRoutineTests(unittest.TestCase):
    def setUp(self):
        self.w = self.enterContext(World())

    def test_draft_is_private_and_launch_can_be_retried(self):
        w = self.w
        access.invite(w.db, w.x, "owner", "lena@example.invalid")
        data = {
            "request_key": "first",
            "request": "Develop a private prototype.",
            "run_limit_usd": "0.9",
        }
        draft = w.endpoint("POST", "drafts", data=data)
        path = "drafts/" + draft["id"] + "/launch"
        self.assertEqual(w.endpoint("GET", "drafts", person="lena"), [])
        self.assertEqual(w.endpoint("GET", "workspace", person="lena")["drafts"], [])
        w.endpoint("POST", path, person="lena", status=404)
        w.endpoint("POST", path, project=w.y, status=404)
        w.endpoint("POST", "drafts", data={**data, "request": "A different private request"}, status=409)
        self.assertFalse(w.eng.runnable())
        first = w.endpoint("POST", path)
        second = w.endpoint("POST", path)
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(w.endpoint("GET", "drafts"), [])
        self.assertEqual(w.endpoint("GET", "initiatives/" + first["id"])["request"], data["request"])
        self.assertEqual(len(w.eng.runnable()), 1)
        self.assertEqual(w.eng.runnable()[0]["id"], first["id"])

    def test_unset_falls_back_only_during_manual_launch(self):
        w = self.w
        reviewer = next(
            a["id"] for a in w.endpoint("GET", "workspace")["agents"] if a["role"] == "Reviewer"
        )
        routine = w.endpoint(
            "POST",
            "routines",
            data={"name": "Manual", "request_key": "cfg", "request": "Run this example"},
        )
        self.assertEqual(routine["reviewer_id"], reviewer)
        path = "routines/" + routine["id"]
        for replacement in ("", None):
            cleared = w.endpoint("PATCH", path, data={"reviewer_id": replacement})
            self.assertFalse(cleared["reviewer_id"])
            setting = w.endpoint("GET", "workspace")["routines"][0]
            self.assertEqual((setting["reviewer_id"], setting["request"]), ("", "Run this example"))
        w.endpoint("PATCH", path, data={}, status=422)
        w.endpoint("PATCH", path, data={"reviewer_id": False}, status=422)
        self.assertFalse(w.eng.runnable())
        started = w.endpoint("POST", path + "/run", data={"request_key": "manual-only"})
        self.assertEqual(started["reviewer"], reviewer)
        self.assertEqual(len(w.eng.runnable()), 1)
