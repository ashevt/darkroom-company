import unittest
from unittest.mock import patch

from factory.dedicated_worker import DedicatedWorker, scope_info
from factory.product_providers import ProvisionError


class DedicatedWorkerTest(unittest.TestCase):
    def setUp(self):
        self.scope = ("c", "p")
        self.name, self.tag = scope_info(*self.scope)
        self.grant = {"provider_id": "vm-123", "account": "ci@example.invalid"}
        self.row = dict(vm_name=self.name, tags=[self.tag], vm_id="vm-123", status="running")
        self.api = DedicatedWorker("test")
        self.calls = []

        def command(cmd):
            self.calls.append(cmd)
            if cmd == "whoami":
                return {"email": "ci@example.invalid"}
            if cmd == "ls":
                return {"vms": [self.row]}
            if cmd == "pause " + self.name:
                self.row["status"] = "stopped"
                return {}
            raise AssertionError(cmd)

        self.api.command = command

    def test_multiple_independent_identity_checks_protect_shared_hosts(self):
        bound = self.api.inventory(*self.scope, self.grant)
        for field, value in (
            ("vm_id", "vm-other"),
            ("tags", []),
            ("vm_name", "darkroom-factory-host"),
        ):
            with patch.dict(self.row, {field: value}):
                with self.assertRaises(ProvisionError):
                    self.api.pause(*self.scope, bound, self.grant)
        with self.assertRaises(ProvisionError):
            self.api.pause(*self.scope, bound, {**self.grant, "account": "other@example.invalid"})
        self.assertFalse(any(c.startswith("pause ") for c in self.calls))
        self.api.pause(*self.scope, bound, self.grant)
        self.api.pause(*self.scope, bound, self.grant)
        self.assertEqual(self.calls.count("pause " + self.name), 1)
        self.assertEqual(self.api.inventory(*self.scope, self.grant)["power"], "stopped")

    def test_no_creation_without_included_grant(self):
        with self.assertRaises(ProvisionError):
            self.api.create(*self.scope, self.grant)
        self.assertEqual(self.calls, [])
