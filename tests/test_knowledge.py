import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from factory.knowledge import KnowledgeError, KnowledgeStore, clause_files


class ProjectKnowledgeTests(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.root = Path(area.name)
        self.members = ["lena", "jo", "ira"]
        self.store = self.as_actor("lena")

    def as_actor(self, actor, project="tax", company="factory"):
        return KnowledgeStore(self.root, company, project, actor, member_ids=self.members)

    def test_capture_replay_and_correct_source_with_durable_links(self):
        initial = self.store.capture(
            "Amount review", "CSV remains agreed.\n\nThe budget was 300.", source_id="cost"
        )
        replay = self.store.capture(
            "Amount review", "CSV remains agreed.\n\nThe budget was 300.", source_id="cost"
        )
        self.assertEqual(initial["commit"], replay["commit"])
        updated = self.store.capture(
            "Amount review",
            "CSV remains agreed.\n\nThe budget was 350.",
            source_id="cost",
            previous=initial["revision"],
        )
        self.assertNotEqual(updated["commit"], initial["commit"])
        self.assertIn("300", self.as_actor("jo").source("cost", initial["revision"]))
        self.assertIn("350", self.store.source("cost", updated["revision"]))
        self.assertIn("300", self.store.read_file(initial["commit"], initial["card_path"]))
        self.assertEqual([updated["revision"]], [m["revision"] for m in self.store.meetings()])
        self.assertIn("350", self.store.context("budget")[0]["summary"])
        self.assertEqual(updated["revision"], self.store.meeting("cost")["revision"])

    def test_replay_old_revision_does_not_regress_current_pointer(self):
        first = self.store.capture("A", "Old.", source_id="call", version="v1")
        second = self.store.capture(
            "A", "New.", source_id="call", version="v2", previous=first["revision"]
        )
        self.store.capture("A", "Old.", source_id="call", version="v1")
        self.assertEqual(second["revision"], self.store.meeting("call")["revision"])
        with self.assertRaises(KnowledgeError):
            self.store.capture("A", "Conflicting.", source_id="call", version="v1")

    def test_restricted_original_and_metadata_stay_out_of_git(self):
        result = self.store.capture(
            "Sensitive title",
            "PRIVATE-CONTRACT-42\n\nInternal claim",
            source_id="call",
            readers=["lena", "ira"],
            approved_summary="Timeline discussed.",
        )
        jo = self.as_actor("jo")
        shared = jo.meeting("call")
        self.assertIsNone(shared["source_url"])
        self.assertEqual("Timeline discussed.", shared["summary"])
        card = jo.read_file(result["commit"], result["card_path"])
        self.assertNotIn("Sensitive title", card)
        self.assertNotIn("PRIVATE-CONTRACT", card)
        self.assertNotIn("Sensitive title", str(shared))
        self.assertNotIn("PRIVATE-CONTRACT", str(jo.context("private")))
        with self.assertRaises(KnowledgeError):
            jo.source("call", result["revision"])
        self.assertIn("PRIVATE-CONTRACT-42", self.as_actor("ira").source("call", result["revision"]))
        self.assertIsNone(self.as_actor("jo", company="other").context("Timeline")[:1] or None)
        with self.assertRaises(KnowledgeError):
            self.as_actor("jo", project="different").read_file(result["commit"], result["card_path"])

    def test_owner_does_not_accidentally_publish_restricted_correction(self):
        first = self.store.capture("private", "123", source_id="private", readers=["lena"])
        self.assertEqual([], self.as_actor("jo").meetings())
        with self.assertRaises(KnowledgeError):
            self.store.capture("private", "123 revised", source_id="private", previous=first["revision"])

    def test_proposal_is_not_an_agreement(self):
        result = self.store.capture(
            "Export",
            "Next time we could try PDF.\n\nWho owns this?",
            source_id="export",
            conclusions=[{"kind": "proposal", "paragraph": 1, "text": "Consider PDF."}],
        )
        card = self.store.read_file(result["commit"], result["card_path"])
        self.assertIn("Proposals", card)
        self.assertIn("#p1", card)
        with self.assertRaises(KnowledgeError):
            self.store.capture(
                "More",
                "New claim.",
                source_id="false",
                conclusions=[{"kind": "decision", "paragraph": 1, "text": "PDF accepted"}],
            )

    def test_repository_card_links_back_to_the_configured_factory_origin(self):
        store = KnowledgeStore(
            self.root,
            "factory",
            "tax",
            "lena",
            factory_origin="https://factory.example.invalid",
            decision_lookup=lambda _: {"status": "open", "run_id": "export"},
        )
        receipt = store.capture(
            "Export",
            "We could share the PDF.",
            conclusions=[
                {"kind": "proposal", "text": "Share the PDF.", "paragraph": 1, "decision_id": "format"}
            ],
        )
        card = store.read_file(receipt["commit"], receipt["card_path"])
        self.assertIn(
            "[Decision format](https://factory.example.invalid/#/factory/tax/initiative/export)", card
        )
        with self.assertRaisesRegex(KnowledgeError, "UTF-8"):
            store.capture("Invalid", "Bad text " + chr(0xD800))

    def test_source_read_requires_known_commit_and_safe_path(self):
        one = self.store.capture("Intro", "A real first paragraph.")
        for bad in ("../secrets", ".git/config", "knowledge/../../docs/AGENTS.md"):
            with self.subTest(bad=bad), self.assertRaises(KnowledgeError):
                self.store.read_file(one["commit"], bad)
        with self.assertRaises(KnowledgeError):
            self.as_actor("jo", project="../other")
        with self.assertRaises(KnowledgeError):
            self.store.read_file("HEAD", one["card_path"])

    def test_interrupted_capture_is_retryable(self):
        with patch.object(self.store, "_commit_files", side_effect=OSError("disk full")):
            failed = self.store.capture("retry", "original", source_id="retry", version="one")
        self.assertEqual("failed", failed["status"])
        self.assertIsNone(failed["card_url"])
        retried = self.store.capture("retry", "original", source_id="retry", version="one")
        self.assertIn("original", self.store.source("retry", retried["revision"]))
        self.assertEqual(1, len(self.store.meetings()))

    def test_clause_has_actor_decision_and_independent_observation(self):
        files = clause_files(
            "TAX-1.1",
            "Exports the agreed total.",
            "scope-1",
            {
                "given": "the corrected total is 350",
                "when": "the user exports",
                "then": "the CSV contains 350",
            },
        )
        self.assertIn("scope-1", files["docs/clauses/TAX-1.1.md"])
        self.assertIn("@covers_TAX-1.1", files["specs/TAX-1.1.feature"])
        with self.assertRaises(KnowledgeError):
            clause_files("TAX-1.2", "Goal", "scope-1", {"given": "state", "when": "event"})


class GitReviewTests(unittest.TestCase):
    def test_remote_revision_must_land_on_base_before_any_receipt_calls_it_published(self):
        import subprocess

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            remote = root / "authoritative"
            remote.mkdir()

            def git(*args):
                return subprocess.run(
                    [
                        "git",
                        "-c",
                        "user.name=Fixture",
                        "-c",
                        "user.email=fixture@example.invalid",
                        "-C",
                        str(remote),
                        *args,
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                ).stdout.strip()

            git("init", "-b", "main", "--quiet")
            (remote / "AGENTS.md").write_text("# Keep original local instructions.\n")
            git("add", "AGENTS.md")
            git("commit", "--quiet", "-m", "Seed product")
            store = KnowledgeStore(root / "data", "A", "X", "founder", repository=remote)
            receipt = store.capture("Minutes", "Owners discussed CSV.", source_id="kickoff")
            self.assertEqual("awaiting_merge", receipt["status"])
            self.assertNotIn("knowledge", git("ls-tree", "--name-only", "main"))
            self.assertEqual(
                receipt, store.capture("Minutes", "Owners discussed CSV.", source_id="kickoff")
            )
            git("merge", "--ff-only", "darkroom/meeting/kickoff/" + receipt["revision"][:16])
            initial_commit = git("rev-parse", "HEAD")
            original_file = next((remote / "knowledge/01_capture").rglob("*.txt"))
            original_file.write_text("Different text inserted in the target repository.")
            git("add", "knowledge")
            git("commit", "-qm", "Alter source after merge")
            rejected = store.refresh("kickoff")
            self.assertEqual("failed", rejected["status"])
            self.assertIsNone(rejected["published_commit"])
            git("revert", "--no-edit", "HEAD")
            accepted = store.refresh("kickoff")
            self.assertEqual("published", accepted["status"])
            self.assertEqual(git("rev-parse", "main"), accepted["published_commit"])
            self.assertNotEqual(initial_commit, accepted["published_commit"])
            self.assertIn("/files/" + accepted["published_commit"] + "/", accepted["card_url"])
            self.assertIn("Keep original local instructions", git("show", "main:AGENTS.md"))
            self.assertIn("Owners discussed CSV", git("show", "main:" + accepted["card_path"]))

    def test_older_source_resolves_through_newer_card_and_unbound_decisions_stay_pending(self):
        with tempfile.TemporaryDirectory() as root:
            store = KnowledgeStore(
                root,
                "A",
                "X",
                "founder",
                decision_lookup=lambda i: {"status": "open"} if i == "D" else None,
            )
            r = store.capture("Review", "First amount 300.", source_id="record")
            new = store.capture("Review", "Revised to 350.", source_id="record", previous=r["revision"])
            history = f"knowledge/01_capture/meetings/record/{r['revision']}.md"
            self.assertIn("300", store.read_file(new["commit"], history))
            self.assertIn("knowledge/AGENTS.md", store.read_file(new["commit"], "AGENTS.md"))
            with self.assertRaises(KnowledgeError):
                store.capture(
                    "Another",
                    "We thought this was accepted.",
                    conclusions=[
                        {
                            "kind": "decision",
                            "decision_id": "D",
                            "paragraph": 1,
                            "text": "Scope accepted.",
                        }
                    ],
                )


class SharedStorageTests(unittest.TestCase):
    def test_dual_service_mode_grants_only_group_and_initializes_shared_git(self):
        import os
        import stat

        with (
            tempfile.TemporaryDirectory() as area,
            patch.dict(os.environ, {"DARKROOM_SHARED_DATA": "1"}),
        ):
            parent = Path(area)
            parent.chmod(0o2770)
            old_mask = os.umask(0o007)
            try:
                kb = KnowledgeStore(parent, "company", "project", "founder")
                receipt = kb.capture("Call", "Review the estimate.")
            finally:
                os.umask(old_mask)
            self.assertEqual("stored_locally", receipt["status"])
            self.assertEqual(0o660, stat.S_IMODE(kb.database.stat().st_mode))
            self.assertEqual(0o660, stat.S_IMODE((kb.path / "capture.lock").stat().st_mode))
            self.assertEqual(0o2770, stat.S_IMODE(kb.path.stat().st_mode))
            self.assertIn(kb._git("config", "--get", "core.sharedrepository").strip(), ("group", "1"))
