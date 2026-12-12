"""Turn an explicit request into work and keep unrelated projects and paused runs idle."""

import contextlib
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from factory import access, db, runtime
from factory.engine import Engine
from factory.identity import invited_person


class SupervisorTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.env = self.enterContext(
            patch.dict(os.environ, {"DARKROOM_DATA": temp.name})
        )
        db.initialize()
        self.db = self.enterContext(contextlib.closing(db.connect()))
        with db.write(self.db):
            self.owner = invited_person(self.db, "owner@example.org", owner=True)["id"]
        self.cid = access.add_company(self.db, self.owner, "Studio", "studio")["id"]
        self.pid = access.add_project(
            self.db, self.cid, self.owner, "Prototype", "prototype"
        )["id"]
        self.steps = []
        self.mirrored = []
        self.ready = True
        self.engine = Engine(self.db)

    def cycle(self):
        def provision(cid, pid):
            return {"setup_status": "ready" if self.ready else "pending"}

        class Adapter:
            pass

        provider = Adapter()
        provider.provision = provision

        def dispatch(db, cid, pid, rid, **kwargs):
            self.steps.append((cid, pid, rid))
            self.engine.stop(cid, pid, rid, self.owner)

        return runtime.cycle(
            self.db,
            lambda db: provider,
            lambda *a: None,
            lambda db, cid, pid, rid: self.mirrored.append(rid),
            dispatch,
        )

    def test_idle_projects_do_not_generate_work(self):
        self.assertTrue(self.cycle())
        for _ in range(2):
            self.assertFalse(self.cycle())
        self.assertEqual(self.steps, [])
        self.assertEqual(self.engine.runs(self.cid, self.pid), [])

    def test_manual_run_advances_and_does_not_repeat(self):
        rid = self.engine.start(
            self.cid, self.pid, self.owner, "run-1", "Build a prototype"
        )["id"]
        self.assertTrue(self.cycle())
        self.assertFalse(self.cycle())
        self.assertEqual(self.steps, [(self.cid, self.pid, rid)])
        self.assertIn(rid, self.mirrored)

    def test_setup_without_usable_resources_cannot_dispatch(self):
        self.ready = False
        self.engine.start(self.cid, self.pid, self.owner, "run-1", "Build a prototype")
        self.assertTrue(self.cycle())
        self.assertFalse(self.cycle())
        self.assertEqual(self.steps, [])
        self.assertEqual(
            self.db.execute("SELECT status FROM setup_jobs").fetchone()[0], "attention"
        )

    def test_restored_scope_and_revocation_precede_paid_work(self):
        member = access.invite(self.db, self.pid, self.owner, "member@example.org")[
            "id"
        ]
        rid = self.engine.start(
            self.cid, self.pid, member, "run-1", "Build a prototype"
        )["id"]
        with db.write(self.db):
            self.db.execute("DELETE FROM project_members WHERE user_id=?", (member,))
        self.cycle()
        self.assertEqual(self.steps, [])
        self.assertEqual(self.engine.get(self.cid, self.pid, rid)["status"], "stopped")

    def test_two_supervisors_cannot_recover_each_others_claims(self):
        with runtime.exclusive(db.root()):
            with self.assertRaises(RuntimeError), runtime.exclusive(db.root()):
                pass

    def test_company_member_can_be_excluded_from_one_project(self):
        sibling = access.add_project(
            self.db, self.cid, self.owner, "Notebook", "notebook"
        )["id"]
        with db.write(self.db):
            person = invited_person(self.db, "colleague@example.org")["id"]
            self.db.execute(
                "INSERT INTO company_members VALUES(?,?,'member')", (self.cid, person)
            )
            self.db.execute(
                "INSERT INTO project_exclusions VALUES(?,?)", (self.pid, person)
            )
        self.assertEqual(
            [p["id"] for p in access.projects(self.db, self.cid, person)], [sibling]
        )
        self.assertNotIn(person, [r["id"] for r in access.roster(self.db, self.pid)])
        with self.assertRaises(HTTPException):
            access.project(self.db, self.pid, person)
        access.invite(self.db, self.pid, self.owner, "colleague@example.org")
        self.assertEqual(access.project(self.db, self.pid, person)["role"], "member")
