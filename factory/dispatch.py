"""Advance one manually authorized run through one claimed stage."""

from __future__ import annotations

import json
import os

from .access import project_agent_id
from .agreements import prior_agreements
from .context_guides import guided_context
from .db import root
from .engine import Engine
from .exercise import exercise as run_example
from .exercise import recipe
from .knowledge import KnowledgeError, clause_files, guide, project_store
from .ledger import BudgetError, WorkflowError, atomic
from .product_providers import ProvisionError
from .provision import Provisioner
from .workers import (
    DEFAULT_MODEL,
    ROLE_PATHS,
    CallContext,
    Responses,
    WorkerError,
    Workers,
    compact,
    digest,
)


class Checkpoints:
    """Persist provider receipts and evidence at named points within one stage."""

    def __init__(self, db, company, project, run_id, event_id, token):
        self.db = db
        self.scope = (company, project, run_id, event_id)
        self.token = token
        db.execute("""CREATE TABLE IF NOT EXISTS wr_checkpoints (
            company TEXT NOT NULL, project TEXT NOT NULL, run_id TEXT NOT NULL, event_id TEXT NOT NULL,
            step TEXT NOT NULL, result TEXT NOT NULL, PRIMARY KEY(company,project,run_id,event_id,step))""")

    def bind_source(self, ctx, snapshot, template_revision=None, *, query=""):
        self.source = self.do(
            "role-source",
            lambda: {
                "role": ctx.role,
                "agent": ctx.agent,
                "company": ctx.company,
                "project": ctx.project,
                "revision": snapshot["revision"],
                "template_revision": template_revision or snapshot["revision"],
                "root_guide": "AGENTS.md",
                "context_paths": list(guided_context(snapshot["files"], query)),
                "instructions": ROLE_PATHS[ctx.role],
            },
        )

    def active(self):
        row = self.db.execute(
            "SELECT status, claim FROM dr_runs WHERE company=? AND project=? AND id=?",
            self.scope[:3],
        ).fetchone()
        if not row or tuple(row) != ("working", self.token):
            raise WorkflowError("Stage claim is stale")

    def do(self, key, operation):
        self.active()
        args = (*self.scope, key)
        row = self.db.execute(
            "SELECT result FROM wr_checkpoints WHERE company=? AND project=? AND run_id=? AND event_id=? AND step=?",
            args,
        ).fetchone()
        if row:
            return json.loads(row[0])
        result = operation()
        with atomic(self.db):
            self.db.execute(
                "INSERT INTO wr_checkpoints VALUES (?,?,?,?,?,?)",
                (*args, compact(result)),
            )
        return result


def _require_preview(deployment, revision):
    if deployment.get("revision") != revision:
        raise WorkerError("Deployment receipt belongs to a different Git revision.")
    if deployment.get("status") in ("building", "queued", "pending"):
        raise WorkerError(
            "The candidate is building at Vercel. Its existing deployment will be checked again.",
            "waiting",
            8,
        )
    if deployment.get("status") != "ready":
        raise WorkerError(
            "The preview is unavailable or serves a different revision. Status: "
            + str(deployment.get("status", "unknown"))
        )
    return deployment


def _clause_change(snapshot, run, clause_id):
    scope = run["scope"]
    ex = recipe(scope)
    promise = (
        scope["outcome"]
        + "\n\nApplies to "
        + scope["user"]
        + ". "
        + scope["conditions"]
        + "\n\nScope boundary: "
        + scope["exclusions"]
    )
    files = clause_files(clause_id, promise, run["decision_id"], ex)
    files["docs/AGENTS.md"] = guide(
        snapshot["files"].get("docs/AGENTS.md", ""),
        "clauses/" + clause_id + ".md",
        clause_id,
        "Product contract",
    )
    files["specs/AGENTS.md"] = guide(
        snapshot["files"].get("specs/AGENTS.md", ""),
        clause_id + ".feature",
        clause_id,
        "Acceptance checks",
    )
    files["specs/" + clause_id + ".json"] = json.dumps(ex, ensure_ascii=False, indent=2) + "\n"
    return {p: v for p, v in files.items() if snapshot["files"].get(p) != v}


def _perform(ctx, run, claim, check, provision, workers, exercise, knowledge):
    cp = (ctx.company, ctx.project)
    stage = claim["stage"]
    if stage == "discovery":
        base = check.do("discovery-head", lambda: provision.snapshot(*cp)["revision"])
        snapshot = provision.snapshot(*cp, base)
        check.bind_source(ctx, snapshot, query=run["request"])
        history = [
            {
                "answer": d.get("answer"),
                "comment": d.get("comment"),
                "proposal": d.get("data", {}).get("outcome"),
            }
            for d in run["decisions"]
            if d.get("status") == "answered"
        ]
        agreements = prior_agreements(check.db, ctx.company, ctx.project, ctx.run_id, run["request"])
        if agreements:
            history.append({"accepted_project_decisions": agreements})
        if knowledge:
            history.append({"project_memory": knowledge(ctx, run["request"])})
        proposal = check.do("proposal", lambda: workers.scope(ctx, snapshot, run["request"], history))

        def checked_proposal(value):
            example = value.get("example", {})
            if (
                not example.get("given")
                and example.get("setup") == []
                and example.get("trigger") in ("open", "click")
            ):
                # This is an actual invariant of the exercise runner, not an inferred product fact.
                example = {
                    **example,
                    "given": "A visitor opens the product home page in a clean session.",
                }
                value = {**value, "example": example}
            recipe(value)
            return value

        try:
            proposal = checked_proposal(proposal)
        except WorkerError as invalid:
            feedback = {"proposal": proposal, "correction_needed": str(invalid)}
            revised = check.do(
                "repaired-proposal",
                lambda: workers.scope(ctx, snapshot, run["request"], history, feedback),
            )
            proposal = checked_proposal(revised)
        return "propose", {
            **proposal,
            "base_revision": base,
            "prior_agreements": agreements,
        }

    scope = run["scope"]
    current = run.get("candidate") or {}
    choices = [item for item in run.get("pm_choices", []) if item.get("contract_ref") == run["decision_id"]]
    if stage == "pm_choice":
        base = run.get("subtask_base_revision") or current.get("revision") or scope.get("base_revision")
        snapshot = provision.snapshot(*cp, base)
        check.bind_source(ctx, snapshot, scope.get("base_revision"))
        referral = run["pm_referral"]
        decision = check.do(
            "implementation-choice", lambda: workers.choose(ctx, snapshot, scope, referral, choices)
        )
        return "choose", decision
    if stage == "development":
        base = run.get("subtask_base_revision") or current.get("revision") or scope.get("base_revision")
        if not base:
            raise WorkerError("The accepted proposal has no pinned starting revision.")
        snapshot = provision.snapshot(*cp, base)
        clause_id = "FEAT-" + digest(run["initiative_id"])[:12].upper()
        docs = _clause_change(snapshot, run, clause_id)

        def publish_scope():
            if not docs:
                return {"revision": base}
            return provision.submit(*cp, ctx.run_id, base, docs, "Record agreed scope " + clause_id)

        contract = check.do("contract", publish_scope)
        agreement = provision.snapshot(*cp, contract["revision"])
        check.bind_source(ctx, agreement, scope.get("base_revision"), query=run["request"])
        previous_baseline = current.get("baseline")
        # A return may refine a solution while keeping the original reproducible baseline.
        baseline = previous_baseline or check.do("baseline", lambda: exercise(scope, snapshot))
        feedback = {
            "review": run.get("review") or {},
            "decision_id": run.get("decision_id"),
            "prior_pm_choices": choices,
            "accepted_subtasks": (run.get("subtask_evidence") or [])[:16],
        }
        edits = check.do(
            "patch",
            lambda: workers.develop(ctx, agreement, run["request"], scope, baseline, feedback),
        )
        if edits.get("referral"):
            return "refer", edits["referral"]
        edits["files"] = {p: v for p, v in edits["files"].items() if agreement["files"].get(p) != v}
        if not edits["files"]:
            if not baseline.get("passed"):
                raise WorkerError("Developer supplied no change for the failing example.")
            if not any(
                record.get(key) for record in (contract, current) for key in ("pr_url", "review_ref")
            ):
                raise WorkerError(
                    "The example already passes at the initial revision; there is no new product change to review."
                )
            candidate = {**current, **contract}
        else:
            candidate = check.do(
                "commit",
                lambda: provision.submit(
                    *cp,
                    ctx.run_id,
                    contract["revision"],
                    edits["files"],
                    edits["summary"],
                ),
            )
        rev = candidate["revision"]
        candidate_files = provision.snapshot(*cp, rev)
        green = check.do("candidate-test", lambda: exercise(scope, candidate_files))
        # A working preview is useful evidence even if a check exposed a defect. Reviewer
        # decides whether a reproducible fix is possible, and can never approve a red run.
        deployment = _require_preview(provision.preview(*cp, rev), rev)
        return "submit", {
            "revision": rev,
            "preview_url": deployment["url"],
            "pr_url": candidate.get("pr_url"),
            "review_ref": candidate.get("review_ref"),
            "summary": edits["summary"],
            "limitations": edits.get("limitations", ""),
            "baseline": baseline,
            "developer_check": green,
            "contract_revision": contract["revision"],
            "clause_id": clause_id,
            "deployment_id": deployment["deployment_id"],
        }

    rev = current.get("revision")
    if not rev:
        raise WorkerError("The stage has no candidate Git revision.")
    snapshot = provision.snapshot(*cp, rev)
    check.bind_source(ctx, snapshot, scope.get("base_revision"), query=scope.get("outcome", ""))
    deployment = _require_preview(provision.verify(*cp, rev), rev)
    if current["preview_url"] != deployment["url"]:
        raise WorkerError("The preview URL changed since the candidate handoff.")
    test = check.do(
        "independent-test" if stage == "review" else "deployed-user-test",
        lambda: exercise(scope, snapshot, deployment if stage == "acceptance" else None),
    )
    if stage == "review":
        if not test["passed"]:
            return "review", {
                "revision": rev,
                "approved": False,
                "evidence": compact(test),
                "new_check": "Reproduce the agreed action. Expected "
                + str(test["expected"])[:240]
                + "; observed "
                + str(test["actual"])[:240]
                + ".",
                "observation": test,
            }
        # A passing click alone cannot establish that a user can find the feature.
        example = recipe(scope)
        if claim["native_preview"] and example["trigger"] == "click" and not current["baseline"]["passed"]:
            control = example["control"]
            guide_text = snapshot["files"].get("docs/user-guide.md", "")
            if control.casefold() not in guide_text.casefold():
                return "review", {
                    "revision": rev,
                    "approved": False,
                    "evidence": "The acceptance action passed but the product guide omits the control.",
                    "new_check": f"Document how to use '{control}' in docs/user-guide.md for {current['clause_id']}.",
                    "observation": test,
                }
        verdict = check.do(
            "verdict",
            lambda: workers.review(ctx, snapshot, scope, current["baseline"], test),
        )
        return "review", {**verdict, "revision": rev, "observation": test}
    if stage == "acceptance":
        if not test["passed"]:
            return "partial", {
                "reason": "The promised user action failed on the pinned preview.",
                "resume_when": "Correct the observed discrepancy and submit a fresh candidate.",
                "preview_url": deployment["url"],
                "observation": test,
            }
        decision = check.do(
            "product-verdict",
            lambda: workers.accept(ctx, snapshot, scope, deployment, test),
        )
        if decision.get("accepted") is not True:
            return "partial", {
                "reason": decision["observed"],
                "resume_when": decision["limitations"]
                or "Agree a distinguishing acceptance example with the PM.",
                "observation": test,
            }
        # Hosted acceptance certifies the pinned preview. Git integration is separate.
        if not claim["native_preview"]:
            check.do("accepted-base", lambda: provision.accept(*cp, rev))
        return "accept", {
            "revision": rev,
            "preview_url": deployment["url"],
            "observed": decision["observed"],
            "limitations": decision["limitations"],
            "observation": test,
        }
    raise WorkerError("This stage has no assigned worker.")


def tick(
    db,
    company,
    project,
    run_id,
    *,
    provisioner=None,
    worker_id="darkroom-worker",
    model_client=None,
    exercise=None,
    knowledge=None,
):
    """One bounded step. Callers select existing eligible runs, never create runs on a timer.

    model_client implements Responses.ask; exercise(scope, snapshot, deployment=None) returns
    independent observation data. Live default calls require an authorized run budget.
    """
    eng = Engine(db)
    claim = eng.claim(company, project, run_id, worker_id)
    if not claim:
        return eng.get(company, project, run_id)
    cp = (company, project, run_id)
    role = claim["role"]
    ctx = CallContext(
        *cp,
        claim["event_id"],
        role,
        project_agent_id(project, role),
        os.environ.get("DARKROOM_MODEL_" + role.upper(), DEFAULT_MODEL),
    )
    check = Checkpoints(db, *cp, ctx.event_id, claim["token"])
    try:
        provision = provisioner if provisioner is not None else Provisioner(db)
        if knowledge is None and isinstance(provision, Provisioner):

            def project_context(context, query):
                store = project_store(root(), db, context.company, context.project, context.agent)
                return [
                    {
                        key: card[key]
                        for key in (
                            "source_id",
                            "title",
                            "summary",
                            "revision",
                            "card_url",
                        )
                        if key in card
                    }
                    for card in store.context(query[:5000], limit=4)
                ]

            knowledge = project_context
        workers = Workers(model_client if model_client is not None else Responses(db, eng.ledger))
        action, payload = _perform(
            ctx,
            claim["run"],
            claim,
            check,
            provision,
            workers,
            exercise if exercise is not None else run_example,
            knowledge,
        )
        return eng.finish(*cp, claim["token"], action, {**payload, "role_context": check.source})
    except (
        WorkerError,
        ProvisionError,
        BudgetError,
        KnowledgeError,
        WorkflowError,
    ) as exc:
        current = eng.get(*cp)
        if current["status"] != "working":
            return current
        reason = str(exc)
        if isinstance(exc, WorkerError) and exc.kind == "waiting":
            import time

            return eng.wait(*cp, claim["token"], int(time.time()) + max(1, exc.retry_after), reason)
        if isinstance(exc, BudgetError):
            return eng.require_budget(*cp, claim["token"], exc)
        elif isinstance(exc, WorkerError):
            kind = {
                "waiting": "transient",
                "retryable": "transient",
                "uncertain": "uncertain",
                "permission": "permission",
            }.get(exc.kind, "permanent")
        elif isinstance(exc, ProvisionError):
            kind = (
                "permission"
                if exc.code in (401, 403)
                else "transient"
                if exc.code == 429 or (exc.code or 0) >= 500
                else "permanent"
            )
        else:
            kind = "permanent"
        return eng.fail(*cp, claim["token"], reason, kind, getattr(exc, "retry_after", 0))
