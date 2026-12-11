"""Exercise a paid-call adapter with synthetic receipts and independent user checks."""

import hashlib
import json
import os
import sqlite3
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from factory.browser_box import isolated_checks
from factory.dispatch import tick
from factory.engine import Engine
from factory.exercise import Assets, exercise
from factory.workers import (
    ACCEPTANCE,
    DEFAULT_MODEL,
    CallContext,
    Responses,
    WorkerError,
    compact,
    model_grant,
    project_brief,
    safe_assets,
    validate_changes,
)

EXAMPLE = {
    "given": "The corrected source records 350.",
    "when": "The tester downloads the CSV.",
    "then": "The download contains the corrected amount.",
    "reference": "The founder supplied 350.",
    "setup": [],
    "trigger": "click",
    "control": "Download CSV",
    "observe": "download",
    "target": "",
    "expected": "amount\n350",
}
SCOPE = {
    "user": "a tester",
    "outcome": "Download the corrected amount",
    "conditions": "Synthetic data",
    "exclusions": "Tax filing is outside this pilot",
    "example": EXAMPLE,
    "open_choice": "",
}
PAGE = '<h1>Export</h1><a href="amount.csv" download>Download CSV</a>'


class Repo:
    def __init__(self):
        self.head = "a" * 40
        self.files = {
            self.head: {
                "AGENTS.md": "See [requirements](docs/AGENTS.md).",
                "roles/developer.md": "Develop the agreed feature.",
                "roles/pm.md": "Record scope and accept.",
                "roles/reviewer.md": "Check independently.",
                "docs/AGENTS.md": "# Contract",
                "public/index.html": "<h1>Prototype</h1>",
            }
        }
        self.accepted = []
        self.served = None
        self.history = []
        self.building = 0

    def snapshot(self, c, p, rev=None):
        rev = rev or self.head
        return {"revision": rev, "files": self.files[rev]}

    def submit(self, c, p, run, base, files, message):
        contents = {**self.files[base], **files}
        rev = hashlib.sha1(compact(contents).encode()).hexdigest()
        self.files[rev] = contents
        self.history.append(message)
        return {"revision": rev, "pr_url": "https://github.com/fixture/project/pull/1"}

    def preview(self, c, p, rev):
        dep = self.verify(c, p, rev)
        if self.building > 0:
            self.building -= 1
            dep["status"] = "building"
        return dep

    def verify(self, c, p, rev):
        return {
            "status": "ready",
            "revision": rev,
            "url": "https://fixture-project.vercel.app",
            "deployment_id": "dep1",
        }

    def accept(self, c, p, rev):
        self.accepted.append(rev)
        self.head = rev
        return self.verify(c, p, rev)


class Model:
    def __init__(self, db, ledger):
        self.requests = []
        self.bad_developer = False
        self.backend = Responses(db, ledger, sender=self.send, api_key="dummy")

    def ask(self, *args):
        return self.backend.ask(*args)

    def send(self, body, key, operation):
        payload = json.loads(body)
        task = payload["text"]["format"]["name"]
        self.requests.append(task)
        answer = {
            "scope": SCOPE,
            "develop": {
                "summary": "Export corrected CSV",
                "limitations": "Synthetic example only",
                "files": [
                    {"path": "public/index.html", "content": PAGE},
                    {
                        "path": "public/amount.csv",
                        "content": "amount\n" + ("300" if self.bad_developer else "350"),
                    },
                ],
            },
            "review": {
                "approved": True,
                "evidence": "Compared the source amount and exact downloaded contents.",
                "new_check": "",
            },
            "accept": {
                "accepted": True,
                "observed": "Downloaded amount CSV with 350.",
                "limitations": "Synthetic fixture only",
            },
        }[task]
        return {
            "id": "resp-" + operation,
            "model": DEFAULT_MODEL,
            "status": "completed",
            "usage": {"input_tokens": 50, "input_tokens_details": {"cached_tokens": 10}, "output_tokens": 50},
            "output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(answer)}]}],
        }


class TestWorkers(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.engine = Engine(self.db)
        self.run = self.engine.start(
            "company", "project", "founder", "start", "Please export the corrected amount.", "1"
        )
        self.cp = ("company", "project", self.run["id"])
        self.model = Model(self.db, self.engine.ledger)
        self.repo = Repo()
        self.probes = []

    def tearDown(self):
        self.db.close()

    def tick(self):
        def check(scope, snapshot, deployment=None):
            self.probes.append((snapshot["revision"], deployment))
            if deployment and self.repo.served:
                snapshot = {**snapshot, "files": self.repo.served}
            # Fixture transport serves the selected revision, or a deliberate mismatch.
            return exercise(scope, snapshot)

        return tick(self.db, *self.cp, provisioner=self.repo, model_client=self.model, exercise=check)

    def approve(self):
        first = self.tick()
        self.assertEqual(first["status"], "awaiting_decision")
        self.assertEqual(self.model.requests, ["scope"])
        self.assertEqual(self.tick()["status"], "awaiting_decision")
        self.assertEqual(self.model.requests, ["scope"])
        card = first["decisions"][0]
        self.engine.answer(*self.cp, card["id"], "founder", "approve", "response-1")

    def test_manual_scope_to_product_acceptance(self):
        self.approve()
        candidate = self.tick()["candidate"]
        self.assertFalse(candidate["baseline"]["passed"])
        self.assertTrue(candidate["developer_check"]["passed"])
        self.assertIn("Record agreed scope", self.repo.history[0])
        self.assertNotEqual(candidate["revision"], candidate["contract_revision"])
        self.assertEqual(self.tick()["stage"], "acceptance")
        done = self.tick()
        self.assertEqual(done["status"], "completed")
        self.assertEqual(self.model.requests, ["scope", "develop", "review", "accept"])
        self.assertEqual(len(self.probes), 4)
        self.assertEqual(self.probes[-1][1]["url"], done["result"]["preview_url"])
        self.assertEqual(self.repo.accepted, [candidate["revision"]])
        self.assertEqual(len(done["calls"]), 4)
        self.assertEqual(done["budget"]["reserved_usd"], "0.000000")
        self.assertEqual(self.tick()["result"], done["result"])

    def test_failed_deployed_journey_is_partial(self):
        self.approve()
        self.tick()
        self.tick()
        self.repo.served = {"public/index.html": PAGE, "public/amount.csv": "amount\n300"}
        done = self.tick()
        self.assertEqual(done["status"], "partial")
        self.assertIn("300", done["result"]["observation"]["actual"])
        self.assertEqual(self.repo.accepted, [])
        self.assertNotIn("accept", self.model.requests)

    def test_missing_role_stops_before_charge(self):
        del self.repo.files[self.repo.head]["roles/pm.md"]
        state = self.tick()
        self.assertEqual(state["status"], "partial")
        self.assertIn("roles/pm.md", state["result"]["reason"])
        self.assertEqual(self.model.requests, [])

    def test_prevent_false_technical_approval(self):
        self.approve()
        self.model.bad_developer = True
        self.tick()
        run = self.tick()
        self.assertEqual(run["stage"], "development")
        self.assertFalse(run["review"]["approved"])
        self.assertNotIn("review", self.model.requests)
        self.assertIn("300", run["review"]["new_check"])

    def test_receipt_replay_and_ambiguous_response(self):
        # Claim a real queued run so the ledger checks the actual run-level cap.
        self.engine.claim(*self.cp, "worker")
        ctx = CallContext(*self.cp, "event1", "PM", "project-pm")
        first = self.model.ask(ctx, "accept", "instruction", {}, ACCEPTANCE)
        self.assertEqual(self.model.ask(ctx, "accept", "instruction", {}, ACCEPTANCE), first)
        self.assertEqual(len(self.model.requests), 1)

        def uncertain(*args):
            raise WorkerError("Lost provider reply", "uncertain")

        api = Responses(self.db, self.engine.ledger, sender=uncertain, api_key="dummy")
        with self.assertRaisesRegex(WorkerError, "Lost provider reply"):
            api.ask(ctx, "accept", "different", {}, ACCEPTANCE)
        with self.assertRaisesRegex(WorkerError, "already has a reservation"):
            api.ask(ctx, "accept", "different", {}, ACCEPTANCE)
        self.assertGreater(float(self.engine.get(*self.cp)["budget"]["reserved_usd"]), 0)

    def test_budget_blocks_without_sending(self):
        self.engine.ledger.set_company_cap("company", "founder", "0.000001", "test spend boundary")
        run = self.tick()
        self.assertEqual(run["status"], "blocked")
        self.assertEqual(self.model.requests, [])

    def test_no_setup_uses_observed_start_condition(self):
        def generated(*args):
            return {**SCOPE, "example": {**EXAMPLE, "given": ""}}

        self.model.ask = generated
        proposed = self.tick()
        self.assertEqual(proposed["status"], "awaiting_decision")
        self.assertIn("clean session", proposed["proposal"]["example"]["given"])

    def test_bad_recipe_gets_one_repair_before_sending_owner_card(self):
        requests = []

        def generated(ctx, task, instructions, data, schema):
            requests.append(data)
            return SCOPE if data["validation_feedback"] else {**SCOPE, "example": {**EXAMPLE, "expected": ""}}

        self.model.ask = generated
        proposed = self.tick()
        self.assertEqual(proposed["status"], "awaiting_decision")
        self.assertEqual(len(requests), 2)
        self.assertIn("correction_needed", requests[-1]["validation_feedback"])
        self.assertEqual(len(proposed["decisions"]), 1)

    def test_static_file_checks_exact_name_and_bytes(self):
        files = {"public/index.html": PAGE, "public/amount.csv": "amount\n350\n"}
        s = {**SCOPE, "example": {**EXAMPLE, "target": "amount.csv"}}
        self.assertFalse(exercise(s, {"revision": "revision", "files": files})["passed"])
        s["example"].update(expected="amount\n350\n", target="other.csv")
        self.assertFalse(exercise(s, {"revision": "revision", "files": files})["passed"])

    def test_capability_boundary_keeps_control_plane_and_auth_files_out_of_context(self):
        files = {
            **self.repo.files[self.repo.head],
            "public/index.html": "Hello",
            "public/account/account.js": "SYNTHETIC_AUTH",
            "public/.well-known/darkroom-product.json": "SYNTHETIC_CONFIG",
            ".env": "SYNTHETIC_SECRET",
            "knowledge/private/raw.txt": "SYNTHETIC_SOURCE",
        }
        snap = {"revision": self.repo.head, "files": files}
        combined = compact([safe_assets(snap), project_brief(snap, "Developer", "SYNTHETIC")])
        self.assertNotIn("SYNTHETIC", combined)
        for name in (
            "account/account.js",
            "account/index.html",
            "api/function.js",
            "proxy.js",
            "vercel.json",
        ):
            with self.subTest(name=name), self.assertRaises(WorkerError):
                validate_changes([{"path": "public/" + name, "content": "ignored"}])

    def test_isolated_browser_receives_only_public_product_data_and_no_grants(self):
        snap = {
            "revision": "sha",
            "files": {
                "public/index.html": "<main>test</main>",
                "roles/pm.md": "PRIVATE",
                "public/account/account.js": "PRIVATE",
                "public/.well-known/darkroom-product.json": "PRIVATE",
            },
        }
        image = "sha256:" + "a" * 64
        with self.assertRaises(WorkerError):
            isolated_checks(EXAMPLE, Assets(snap), "requester/image:latest")
        with (
            patch.dict(
                "os.environ", {"OPENAI_API_KEY": "SYNTHETIC_KEY", "DARKROOM_GITHUB_TOKEN": "SYNTHETIC_KEY"}
            ),
            patch("factory.browser_box.subprocess.run") as docker,
        ):
            docker.return_value = SimpleNamespace(
                returncode=0,
                stdout=json.dumps(
                    {"passed": True, "expected": "ok", "actual": "ok", "method": "isolated-browser"}
                ).encode(),
            )
            seen = isolated_checks(EXAMPLE, Assets(snap), image)
            self.assertEqual(seen["method"], "gvisor-chromium")
            args = docker.call_args.args[0]
            self.assertIn("--runtime=runsc", args)
            self.assertIn("--network=none", args)
            self.assertIn("--read-only", args)
            self.assertNotIn("OPENAI_API_KEY", docker.call_args.kwargs["env"])
            self.assertNotIn("DARKROOM_GITHUB_TOKEN", docker.call_args.kwargs["env"])
            self.assertNotIn("PRIVATE", docker.call_args.kwargs["input"].decode())
            self.assertNotIn("--volume", args)

    def test_explicit_provider_grants_are_project_scoped_and_fail_closed(self):
        ctx = CallContext(*self.cp, "event1", "PM", "project-pm")
        with tempfile.NamedTemporaryFile(mode="w+") as config:
            json.dump(
                {
                    "company/project": {
                        "key_env": "DARKROOM_PROJECT_OPENAI_KEY_ALPHA",
                        "provider_project": "proj_alpha",
                        "models": [DEFAULT_MODEL],
                    }
                },
                config,
            )
            config.flush()
            with patch.dict(
                os.environ,
                {
                    "DARKROOM_MODEL_GRANTS_FILE": config.name,
                    "DARKROOM_PROJECT_OPENAI_KEY_ALPHA": "synthetic-key",
                },
            ):
                self.assertEqual(
                    model_grant(ctx, "global-key", "global-project"), ("synthetic-key", "proj_alpha")
                )
                denied = CallContext("another-company", "another-project", self.run["id"], "e", "PM", "a")
                with self.assertRaisesRegex(WorkerError, "no valid grant"):
                    model_grant(denied, "global-key", "global-project")
                os.chmod(config.name, 0o644)
                with self.assertRaisesRegex(WorkerError, "no valid grant"):
                    model_grant(ctx, "global-key", "global-project")

    def test_rejects_scope_escape(self):
        for path in (
            "public/../.github/workflows/x",
            "roles/pm.md",
            "public/.well-known/x.js",
            "public/auth.js",
        ):
            with self.subTest(path=path), self.assertRaises(WorkerError):
                validate_changes([{"path": path, "content": "x"}])
        for url in (
            "https://evilvercel.app",
            "https://a.vercel.app@localhost",
            "http://a.vercel.app",
            "https://a.vercel.app:8443",
            "https://a.vercel.app/path",
        ):
            with self.subTest(url=url), self.assertRaises(WorkerError):
                Assets({"files": {}, "revision": "s"}, url)


if __name__ == "__main__":
    unittest.main()
