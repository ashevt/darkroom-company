"""Preflight, release identity and secret boundaries without allocating a VM."""

import argparse
import hashlib
import io
import os
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from deploy.host import rollout


class FakeExe:
    def __init__(self, rows):
        self.rows = rows
        self.commands = []

    def inventory(self):
        return self.rows

    def post(self, *args):
        raise AssertionError("No VM allocation was authorized.")

    def ssh(self, vm, cmd):
        self.commands.append(cmd)
        if "mktemp -d" in cmd:
            return b"/var/tmp/darkroom-rollout-1234567890"
        if "cat cert.pem" in cmd:
            return b"test-certificate"
        if cmd.startswith("if "):
            return b"ready"
        return b""


class HostRolloutTests(unittest.TestCase):
    def test_requires_selected_tag_and_existing_allocation(self):
        for rows in (
            [],
            [{"name": "darkroom-factory"}],
            [{"name": "darkroom-factory", "tags": ["fund"]}],
        ):
            with self.subTest(rows=rows), self.assertRaises(RuntimeError):
                rollout.get_target(FakeExe(rows), "darkroom-factory", False)
        rollout.get_target(
            FakeExe([{"name": "darkroom-factory", "tags": ["darkroom"]}]),
            "darkroom-factory",
            False,
        )

    def test_portal_and_supervisor_receive_separate_sealed_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            key = Path(tmp) / "key.pem"
            cert = Path(tmp) / "cert.pem"
            subprocess.run(
                [
                    "openssl",
                    "req",
                    "-new",
                    "-x509",
                    "-days",
                    "1",
                    "-newkey",
                    "rsa:2048",
                    "-nodes",
                    "-subj",
                    "/CN=test",
                    "-keyout",
                    str(key),
                    "-out",
                    str(cert),
                ],
                check=True,
                capture_output=True,
            )
            env = {
                "EXE_TOKEN": "test-operator-secret",
                "DARKROOM_GOOGLE_CLIENT_SECRET": "test-google-secret",
                "VERCEL_TOKEN": "test-vercel-secret",
                "SUPABASE_ACCESS_TOKEN": "test-supabase-secret",
                "DARKROOM_EXE_WORKER_TOKEN": "test-project-worker-secret",
            }
            with patch.dict(os.environ, env, clear=True):
                sealed = rollout.envelope("darkroom-factory", cert.read_bytes(), "HEAD")
            self.assertFalse(any(v.encode() in sealed for v in env.values()))
            opened = subprocess.run(
                [
                    "openssl",
                    "cms",
                    "-decrypt",
                    "-binary",
                    "-inform",
                    "DER",
                    "-inkey",
                    str(key),
                    "-recip",
                    str(cert),
                ],
                input=sealed,
                capture_output=True,
                check=True,
            )
            with tarfile.open(fileobj=io.BytesIO(opened.stdout)) as archive:
                web = archive.extractfile("api.env").read()
                worker = archive.extractfile("worker.env").read()
            self.assertIn(b"test-google-secret", web)
            self.assertNotIn(b"test-google-secret", worker)
            self.assertNotIn(b"test-operator-secret", web + worker)
            for value in (
                "test-vercel-secret",
                "test-supabase-secret",
                "test-project-worker-secret",
            ):
                self.assertIn(value.encode(), worker)
                self.assertNotIn(value.encode(), web)

    def test_readiness_requires_receipt_for_this_exact_upload(self):
        exe = FakeExe([{"name": "darkroom-factory", "tags": ["darkroom"]}])
        args = argparse.Namespace(
            vm="darkroom-factory",
            origin=None,
            revision="HEAD",
            create_with_verified_included_quota=False,
            with_isolated_browser=False,
        )
        creds = {k: "synthetic-test" for k in rollout.WEB_KEYS | {"VERCEL_TOKEN", "OPENAI_API_KEY"}}
        payload = b"distinct-sealed-release"
        with (
            patch.dict(os.environ, creds, clear=True),
            patch.object(rollout, "Exe", return_value=exe),
            patch.object(rollout, "envelope", return_value=payload),
            patch("builtins.print"),
        ):
            rollout.rollout(args)
        identifier = hashlib.sha256(payload).hexdigest()
        self.assertTrue(any("systemd-run" in c and identifier[:24] in c for c in exe.commands))
        probe = next(cmd for cmd in exe.commands if cmd.startswith("if "))
        self.assertIn("/var/lib/darkroom-host/rollouts/" + identifier, probe)
