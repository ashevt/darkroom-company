"""Behavior checks for discovery, execution, reviewer inheritance and costs."""

import sqlite3
import time
import unittest

from factory.engine import Engine, WorkflowError
from factory.ledger import BudgetError, usage_estimate


def example():
    return {
        "user": "accountant",
        "outcome": "export the corrected amount",
        "conditions": "after sign-in",
        "exclusions": "production filings",
        "example": {
            "given": "a saved amount of 300",
            "when": "correct and export",
            "then": "the export shows 350",
            "reference": "founder's example",
        },
    }


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.engine = Engine(self.db)
        self.closed = self.engine.start(
            "fund", "app", "founder", "start", "Prepare complete filing", "10"
        )
        self.key = ("fund", "app", self.closed["id"])

    def change(self, role, key, action, payload):
        return self.engine.transition(*self.key, role, key, action, payload)

    def propose(self):
        return self.change("PM", "scope", "propose", example())["decisions"][0]

    def accept_scope(self):
        card = self.propose()
        return self.engine.answer(*self.key, card["id"], "founder", "approve", "approval")

    def submit(self, revision):
        return self.change(
            "Developer",
            "change-" + revision,
            "submit",
            {
                "revision": revision,
                "summary": "Code and independent executable example",
                "pr_url": "https://github.com/example/app/pull/1",
                "preview_url": "https://fixture.example/" + revision,
            },
        )

    def review(self, revision, approve=True, new_check=""):
        return self.change(
            "Reviewer",
            "verdict-" + revision,
            "review",
            {
                "revision": revision,
                "approved": approve,
                "evidence": "Observed export on " + revision,
                "new_check": new_check,
            },
        )

    def test_pm_choice_is_scoped_and_never_enlarges_spending_authority(self):
        approved = self.accept_scope()
        ref = {
            "authority": "implementation",
            "contract_ref": approved["decision_id"],
            "question": "Where should the two controls appear?",
            "options": ["Above", "Below"],
        }
        for invalid in (
            {**ref, "authority": "budget"},
            {**ref, "contract_ref": "unrelated"},
            {**ref, "options": ["Left", "Left"]},
        ):
            with self.assertRaises(WorkflowError):
                self.change("Developer", "invalid-ref", "refer", invalid)
        forwarded = self.change("Developer", "ref", "refer", ref)
        self.assertEqual(forwarded["pm_referral"], ref)
        with self.assertRaises(WorkflowError):
            self.change(
                "PM",
                "wrong-choice",
                "choose",
                {"option": "Distribute credentials", "reason": "Extra authority"},
            )
        picked = self.change(
            "PM",
            "choice",
            "choose",
            {"option": "Above", "reason": "The existing toolbar already groups these controls."},
        )
        self.assertEqual(picked["pm_choices"][0]["contract_ref"], approved["decision_id"])
        self.assertEqual(picked["budget"], approved["budget"])
        self.assertEqual(picked["scope"], approved["scope"])
        self.assertEqual(len(picked["decisions"]), 1)
        duplicate = self.change("Developer", "ref-again", "refer", ref)
        self.assertEqual(duplicate["status"], "partial")
        self.assertEqual(duplicate["result"]["pm_choice"]["option"], "Above")
        self.assertFalse(self.engine.runnable())

    def test_original_goal_and_scope_stay_visible_before_agreement(self):
        card = self.propose()
        run = self.engine.get(*self.key)
        self.assertEqual(run["goal"], "Prepare complete filing")
        self.assertEqual(run["proposal"], example())
        self.assertEqual(
            (card["data"]["outcome"], card["recipient"]), ("export the corrected amount", "founder")
        )
        self.assertEqual(self.engine.runnable(), [])

    def test_decline_returns_partial_and_closes_queue(self):
        card = self.propose()
        run = self.engine.answer(
            *self.key, card["id"], "founder", "decline", "no", "Keep the proposal for later"
        )
        self.assertEqual(run["status"], "partial")
        self.assertIsNone(run["scope"])
        self.assertEqual(self.engine.runnable(), [])

    def test_clarification_groups_followup_in_same_initiative(self):
        card = self.propose()
        run = self.engine.answer(
            *self.key, card["id"], "founder", "clarify", "question", "Only CSV this month"
        )
        self.assertEqual((run["id"], run["stage"], run["status"]), (self.key[2], "discovery", "queued"))
        revised = self.change("PM", "scope-2", "propose", {**example(), "exclusions": "PDF"})
        self.assertEqual(len(self.engine.decisions("fund", "app", "founder")), 1)
        self.assertEqual(len(revised["decisions"]), 2)
        with self.assertRaises(WorkflowError):
            self.engine.answer(*self.key, card["id"], "founder", "approve", "stale")

    def test_owner_changes_scope_or_declines_without_losing_previous_version(self):
        self.accept_scope()
        new_scope = {**example(), "outcome": "export JSON"}
        choices = {
            "kind": "scope_change",
            "title": "Switch output?",
            "options": ["approve", "decline", "clarify"],
            "recommendation": "decline",
            "consequences": "Replaces CSV acceptance example",
            "proposal": new_scope,
            "affected_checks": ["DR-1.2"],
        }
        pending = self.change("Developer", "change-scope", "ask", choices)
        run = self.engine.answer(
            *self.key, pending["decisions"][-1]["id"], "founder", "decline", "refuse"
        )
        self.assertEqual(run["scope"], example())
        pending = self.change("Developer", "change-scope-2", "ask", choices)
        run = self.engine.answer(*self.key, pending["decisions"][-1]["id"], "founder", "approve", "new")
        self.assertEqual(run["scope"], new_scope)
        self.assertEqual(run["decisions"][0]["data"], example())
        self.assertEqual(run["stage"], "development")

    def test_candidate_requires_correct_stage_and_current_verdict(self):
        self.accept_scope()
        self.submit("C1")
        with self.assertRaises(WorkflowError):
            self.change(
                "Developer",
                "self-review",
                "review",
                {"approved": True, "evidence": "looks good", "revision": "C1"},
            )
        self.review("C1")
        run = self.change(
            "PM",
            "accept",
            "accept",
            {
                "revision": "C2",
                "preview_url": "https://fixture.example/C2",
                "observed": "new live revision",
            },
        )
        self.assertEqual(
            (run["status"], run["stage"], run["candidate"]["revision"]), ("queued", "review", "C2")
        )
        self.assertIsNone(run["result"])
        self.assertTrue(any(e["type"] == "review_stale" for e in run["events"]))

    def test_third_review_failure_preserves_partial(self):
        self.accept_scope()
        for i in range(1, 4):
            rev = f"C{i}"
            self.submit(rev)
            run = self.review(rev, False, "Distinguishing check " + str(i))
        self.assertEqual(run["result"]["attempts"], 3)
        self.assertEqual(run["status"], "partial")
        self.assertEqual(run["result"]["revision"], "C3")
        self.assertIsNone(self.engine.claim(*self.key, "another"))

    def test_repeated_same_check_stops_before_limit(self):
        self.accept_scope()
        self.submit("C1")
        self.review("C1", False, "Reload CSV")
        self.submit("C2")
        run = self.review("C2", False, "Reload CSV")
        self.assertEqual((run["result"]["attempts"], run["status"]), (2, "partial"))

    def test_unlaunched_pending_child_blocks_final_acceptance_before_provider_dispatch(self):
        self.accept_scope()
        self.submit("r1")
        self.review("r1")
        self.engine.add_subtask(*self.key, "founder", "late", "One final check", "Reviewer")
        self.assertIsNone(self.engine.claim(*self.key, "pm"))
        self.assertEqual(self.engine.get(*self.key)["status"], "awaiting_subtask")
        launched = self.engine.run_subtasks(*self.key, "founder")
        self.assertEqual(launched["status"], "queued")
        self.assertIsNone(self.engine.claim(*self.key, "pm"))
        self.assertIsNotNone(self.engine.claim(*self.key, "child", subtask=True))

    def test_partial_root_stops_unfinished_children_and_keeps_prior_evidence(self):
        child = self.engine.add_subtask(*self.key, "founder", "future", "Review draft", "Reviewer")
        self.engine.run_subtasks(*self.key, "founder")
        result = self.change(
            "PM",
            "halt",
            "partial",
            {"reason": "Missing fixture", "resume_when": "Receive synthetic source"},
        )
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["subtasks"][0]["status"], "stopped")
        self.assertTrue(
            any(
                e["type"] == "subtask_queued" and e["payload"]["id"] == child["id"]
                for e in result["events"]
            )
        )

    def test_correction_reuses_initiative_preserving_prior_result(self):
        self.change(
            "PM",
            "partial",
            "partial",
            {"reason": "Unresolved assumption", "resume_when": "Agreed example"},
        )
        follow = self.engine.start(
            "fund", "app", "founder", "fix", "Correct assumption", "1", self.key[2]
        )
        self.assertEqual(follow["initiative_id"], self.key[2])
        self.assertEqual(follow["previous_run"], self.key[2])
        self.assertEqual(self.engine.get(*self.key)["status"], "partial")
        self.assertNotEqual(follow["id"], self.key[2])

    def test_one_run_budget_grant_does_not_change_another(self):
        other = self.engine.start("fund", "app", "founder", "second", "Independent task", "2")
        claim = self.engine.claim(*self.key, "pm")
        with self.assertRaises(BudgetError) as failure:
            self.engine.ledger.reserve(*self.key, "PM", "too-large", "openai", "sample", "13")
        pending = self.engine.require_budget(*self.key, claim["token"], failure.exception)
        self.assertEqual(pending["decisions"][0]["data"]["extra_usd"], "3.000000")
        accepted = self.engine.answer(
            *self.key, pending["decisions"][0]["id"], "founder", "approve", "extra"
        )
        self.assertEqual(accepted["budget"]["limit_usd"], "13.000000")
        self.assertEqual(self.engine.get("fund", "app", other["id"])["budget"]["limit_usd"], "2.000000")

    def test_global_authorization_cannot_be_evaded_with_additional_companies(self):
        a = self.engine.start("first", "project", "owner", "k", "Build A", "50")
        b = self.engine.start("second", "project", "owner", "k", "Build B", "50")
        self.engine.ledger.reserve("first", "project", a["id"], "PM", "call", "openai", "test", "37")
        with self.assertRaises(BudgetError) as failure:
            self.engine.ledger.reserve(
                "second", "project", b["id"], "PM", "call", "openai", "test", "14"
            )
        self.assertEqual(failure.exception.scope, "pilot")

    def test_cached_token_units_and_provider_statement(self):
        ledger = self.engine.ledger
        estimate = usage_estimate(1_000_000, 400_000, 200_000, 2, "0.5", 4)
        self.assertEqual(estimate, "2.200000")
        ledger.reserve(
            *self.key, "Developer", "call", "openai", "quoted", "4", provider_project="external-p1"
        )
        ledger.settle(*self.key, "call", "receipt", "actual", 1_000_000, 400_000, 200_000, estimate)
        call = ledger.calls(*self.key)[0]
        self.assertEqual((call["uncached_input_tokens"], call["actual_model"]), (600_000, "actual"))
        start, end = int(time.time()) - 2, int(time.time()) + 2
        result = ledger.reconcile("fund", "app", "openai", "external-p1", start, end, "3.20", "founder")
        self.assertEqual(result["difference_usd"], "1.000000")
        different = ledger.reconcile(
            "fund", "app", "openai", "other-project", start, end, "1", "founder"
        )
        self.assertEqual(different["estimated_usd"], "0.000000")

    def test_unattributed_billed_difference_reserves_headroom_and_is_visible(self):
        ledger = self.engine.ledger
        ledger.set_company_cap("fund", "founder", "10", "Initial allocation")
        ledger.reserve(*self.key, "PM", "a", "OpenAI", "demo", "1", provider_project="provider-id")
        ledger.settle(*self.key, "a", "receipt", "demo", 2, 1, 1, "1")
        now = int(time.time())
        ledger.reconcile("fund", "app", "OpenAI", "provider-id", now - 90, now + 60, "8", "founder")
        budget = ledger.budget("fund", "app")
        self.assertEqual(budget["estimated_usd"], "1.000000")
        self.assertEqual(budget["reconciled_usd"], "8.000000")
        self.assertEqual(budget["unattributed_usd"], "7.000000")
        self.assertEqual(budget["available_usd"], "2.000000")
        self.assertEqual(budget["receipts"][0]["actual_model"], "demo")
        with self.assertRaisesRegex(BudgetError, "company"):
            ledger.reserve(*self.key, "PM", "b", "OpenAI", "demo", "3")

    def test_receipt_conflict_rolls_back_and_preserves_reservation(self):
        ledger = self.engine.ledger
        for key in ("A", "B"):
            ledger.reserve(*self.key, "PM", key, "openai", "sample", "2")
        ledger.settle(*self.key, "A", "receipt", "actual", 1, 0, 1, "1")
        with self.assertRaises(WorkflowError):
            ledger.settle(*self.key, "B", "receipt", "actual", 1, 0, 1, "1")
        self.assertEqual(self.engine.budget(*self.key)["reserved_usd"], "2.000000")

    def test_recover_interrupted_unknown_call_never_redispatches(self):
        self.engine.claim(*self.key, "worker0")
        self.engine.ledger.reserve(*self.key, "PM", "op", "openai", "sample", "2")
        restored = self.engine.recover_interrupted(*self.key, "worker1")
        self.assertEqual(restored["status"], "blocked")
        self.assertEqual(restored["budget"]["reserved_usd"], "2.000000")
        self.assertEqual(self.engine.runnable(), [])

    def test_recover_stage_after_restart_reuses_external_identity(self):
        claim = self.engine.claim(*self.key, "worker0")
        self.assertEqual(len(self.engine.interrupted()), 1)
        self.engine.recover_interrupted(*self.key, "worker1")
        new = self.engine.claim(*self.key, "worker1")
        self.assertEqual(claim["event_id"], new["event_id"])
        self.assertNotEqual(claim["token"], new["token"])
        with self.assertRaises(WorkflowError):
            self.engine.finish(*self.key, claim["token"], "propose", example())

    def test_honor_retry_after_and_known_uncharged_release(self):
        claim = self.engine.claim(*self.key, "w1")
        ledger = self.engine.ledger
        ledger.reserve(*self.key, "PM", "op", "openai", "sample", "2")
        ledger.release(*self.key, "op")
        run = self.engine.fail(*self.key, claim["token"], "Provider returned 429", "retryable", 60)
        self.assertEqual(run["status"], "waiting_retry")
        self.assertGreaterEqual(run["retry_at"], int(time.time()) + 59)
        self.assertIsNone(self.engine.claim(*self.key, "early"))
        with self.assertRaises(BudgetError):
            ledger.reserve(*self.key, "PM", "op", "openai", "sample", "2")
        with self.db:
            self.db.execute("UPDATE dr_runs SET retry_at=0 WHERE id=?", (self.key[2],))
        self.engine.claim(*self.key, "ready")
        self.assertTrue(ledger.reserve(*self.key, "PM", "op", "openai", "sample", "2"))

    def test_late_subtasks_dependencies_reviewer_inheritance_and_override(self):
        with self.db:
            self.db.execute("CREATE TABLE run_index (id text,company text,project text,reviewer text)")
            self.db.execute("INSERT INTO run_index VALUES(?,?,?,?)", (self.key[2], "fund", "app", "R"))

        def task(key, **kw):
            return self.engine.add_subtask(*self.key, "founder", key, key, "Developer", **kw)

        done, a = task("done"), task("ready")
        self.engine.complete_subtask(*self.key, done["id"], "Developer")
        self.engine.run_subtasks(*self.key, "founder")
        later = task("dependent", parent_id=a["id"], depends_on=[a["id"]])
        self.assertEqual((later["status"], later["reviewer"]), ("waiting", "R"))
        self.engine.override_reviewer(
            *self.key, later["id"], "founder", "S", "Requires independent specialist"
        )
        nested = task("nested", parent_id=later["id"], depends_on=[later["id"]])
        self.assertEqual(nested["reviewer"], "S")
        self.engine.complete_subtask(*self.key, a["id"], "Developer")
        run = self.engine.run_subtasks(*self.key, "founder")
        by_id = {t["id"]: t for t in run["subtasks"]}
        self.assertEqual(by_id[later["id"]]["status"], "queued")
        self.assertEqual(by_id[a["id"]]["reviewer"], "R")
        self.assertEqual(sum(e["type"] == "subtask_queued" for e in run["events"]), 2)
