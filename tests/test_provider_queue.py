import os
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

from factory import db as factory_db
from factory.product_providers import ProvisionError
from factory.provider_queue import (
    _claim,
    advance_provider_operation,
    enqueue,
    released_operations,
)


class QueueTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.env = patch.dict(os.environ, {"DARKROOM_DATA": temp.name})
        self.env.start()
        self.addCleanup(self.env.stop)
        factory_db.initialize()
        self.db = factory_db.connect()
        self.addCleanup(self.db.close)
        self.db.execute("INSERT INTO people(id,email,name) VALUES('u','user@example.invalid','owner')")
        self.db.execute("INSERT INTO companies VALUES('c','Company','u','create',0)")
        self.db.execute("INSERT INTO company_members VALUES('c','u','owner')")
        self.db.execute(
            "INSERT INTO projects(id,company,name,request_key,created) VALUES('p','c','Demo','create',0)"
        )
        self.db.commit()
        self.adapter = MagicMock()
        self.now = time.time() + 5

    def request(self, key="key", actor="u"):
        return enqueue(self.db, "c", "p", actor, "product-data", key, "Set up this product.")

    def tick(self, seconds=0):
        return advance_provider_operation(self.db, provisioner=self.adapter, now=self.now + seconds)

    def test_owner_queue_is_local_duplicate_safe_and_scoped(self):
        self.assertEqual(self.request(), self.request())
        self.assertEqual(released_operations(self.db, "c", "p")[0]["status"], "queued")
        self.assertEqual(released_operations(self.db, "other", "p"), [])
        self.adapter.assert_not_called()
        with self.assertRaises(ProvisionError):
            self.request(actor="other")
        with self.assertRaises(ProvisionError):
            enqueue(self.db, "c", "p", "u", "product-data", "key", "Different reason")
        self.adapter.configure_product_data.return_value = {"status": "ready"}
        self.assertTrue(self.tick())
        self.assertFalse(self.tick(1))
        self.assertEqual(self.request()["status"], "complete")

    def test_lost_worker_reclaims_same_request_without_overlapping_project_jobs(self):
        one = self.request()
        self.request("second")
        job, lease = _claim(self.db, self.now)
        self.assertEqual(job["id"], one["id"])
        self.assertFalse(self.tick(3))
        self.adapter.configure_product_data.side_effect = [
            {"status": "building"},
            {"status": "ready"},
        ]
        self.assertTrue(self.tick(601))
        self.assertFalse(self.tick(602))
        self.assertTrue(self.tick(620))
        one = self.request()
        self.assertEqual(one["status"], "complete")
        self.assertEqual(one["attempts"], 3)

    def test_retired_or_revoked_owner_stops_before_any_provider_call(self):
        self.request()
        self.db.execute("DELETE FROM company_members WHERE user_id='u'")
        self.db.commit()
        self.tick()
        self.assertEqual(released_operations(self.db, "c", "p")[0]["status"], "canceled")
        self.adapter.configure_product_data.assert_not_called()

    def test_unsafe_program_exception_is_redacted(self):
        self.request()
        self.adapter.configure_product_data.side_effect = RuntimeError("test-secret-23")
        self.tick()
        self.assertNotIn("test-secret-23", str(released_operations(self.db, "c", "p")))
        self.assertEqual(self.request()["status"], "attention")

    def test_restore_and_current_acceptance_are_bound_to_the_owner_decision(self):
        rev = "a" * 40
        with self.assertRaisesRegex(ProvisionError, "acceptance"):
            enqueue(self.db, "c", "p", "u", "release", rev, "Ship", rev)
        first = enqueue(self.db, "c", "p", "u", "restore-release", "return-1", "Restore", rev)
        self.assertEqual(first["revision"], rev)
        with self.assertRaises(ProvisionError):
            enqueue(
                self.db,
                "c",
                "p",
                "u",
                "restore-release",
                "return-1",
                "Restore",
                "b" * 40,
            )
        self.adapter.restore_release.return_value = {"status": "ready", "revision": rev}
        self.tick()
        self.adapter.restore_release.assert_called_once_with(
            "c",
            "p",
            rev,
            authorized_revision=rev,
            release_owner="u",
            request_id="return-1",
        )
