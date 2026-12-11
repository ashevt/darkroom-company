"""Run one explicitly requested child assignment under its parent's budget and lease."""

import json
import os

from .access import project_agent_id
from .dispatch import Checkpoints
from .engine import Engine
from .exercise import exercise as exercise_example
from .ledger import BudgetError, WorkflowError, atomic, units
from .product_providers import ProvisionError
from .provision import Provisioner
from .workers import (
    DEFAULT_MODEL,
    TEXT,
    TEXTS,
    VERDICT,
    CallContext,
    Responses,
    WorkerError,
    Workers,
    compact,
    obj,
    project_brief,
    safe_assets,
)

MEMO = obj(summary=TEXT, references=TEXTS, limitations=TEXT, completed={"type": "boolean"})
ROLES = ("PM", "Developer", "Reviewer")


def _role(project, identity):
    return next((role for role in ROLES if identity in (role, project_agent_id(project, role))), None)


def _reviewer(run, task):
    selected = task["reviewer"]
    assigned = _role(run["project"], task["assignee"])
    if selected == task["assignee"] or (assigned and _role(run["project"], selected) == assigned):
        # A Reviewer can author an inspection. Route that inspection to PM for independent review.
        return task["pm"] if assigned != "PM" and task["pm"] != task["assignee"] else "Reviewer"
    return selected


class _TaskLedger:
    def __init__(self, engine, task):
        self.ledger = engine.ledger
        self.db = engine.db
        self.task = task["id"]

    def reserve(self, company, project, run, agent, key, provider, model, amount, provider_project=None):
        with atomic(self.db):
            cap = self.db.execute("SELECT cap FROM dr_task_work WHERE task=?", (self.task,)).fetchone()[0]
            if cap is not None:
                used = self.db.execute(
                    """SELECT COALESCE(SUM(CASE WHEN c.state='reserved' THEN c.maximum
                       WHEN c.state='settled' THEN c.estimate ELSE 0 END),0) FROM dr_calls c
                       JOIN dr_task_calls t ON t.request_key=c.request_key AND t.run_id=c.run_id
                       WHERE t.task=? AND c.request_key!=?""",
                    (self.task, key),
                ).fetchone()[0]
                if used + units(amount) > cap:
                    raise BudgetError(
                        "The assigned subtask has exhausted its own cost authorization.", "subtask"
                    )
            role_cap = self.db.execute(
                "SELECT budget FROM dr_task_roles WHERE task=? AND role=?", (self.task, agent)
            ).fetchone()
            if role_cap is not None:
                authorized = self.db.execute(
                    "SELECT definition FROM growth_roles WHERE id=? AND company=? AND project=?",
                    (agent, company, project),
                ).fetchone()
                if not authorized:
                    raise BudgetError("The project revoked the installed role.", "subtask")
                effective_cap = min(role_cap["budget"], json.loads(authorized[0])["budget_micros"])
                consumed = self.db.execute(
                    """SELECT COALESCE(SUM(CASE WHEN state='reserved' THEN maximum
                    WHEN state='settled' THEN estimate ELSE 0 END),0) FROM dr_calls WHERE company=? AND project=?
                    AND agent=? AND NOT(run_id=? AND request_key=?)""",
                    (company, project, agent, run, key),
                ).fetchone()[0]
                if consumed + units(amount) > effective_cap:
                    raise BudgetError(
                        "The installed role has exhausted its authorized project budget.", "subtask"
                    )
            fresh = self.ledger.reserve(
                company, project, run, agent, key, provider, model, amount, provider_project
            )
            self.db.execute("INSERT OR IGNORE INTO dr_task_calls VALUES(?,?,?)", (self.task, run, key))
            return fresh

    def release(self, *args):
        return self.ledger.release(*args)

    def settle(self, *args):
        return self.ledger.settle(*args)


def _advance(engine, run, task, work, payload, actor, reviewing):
    db = engine.db
    task_id = task["id"]
    attempt = work["attempt"]
    kind = "review" if reviewing else "evidence"
    event_key = f"subtask:{task_id}:{attempt}:{kind}"
    engine._event(run["id"], event_key, actor, "subtask_" + kind, {"task_id": task_id, **payload})
    if not reviewing:
        db.execute(
            "UPDATE dr_task_work SET draft=?,phase='review' WHERE task=?", (compact(payload), task_id)
        )
        db.execute("UPDATE dr_tasks SET status='queued' WHERE id=?", (task_id,))
    else:
        if type(payload.get("approved")) is not bool or not str(payload.get("evidence", "")).strip():
            raise WorkflowError("The independent reviewer must record a verdict and evidence.")
        db.execute("UPDATE dr_task_work SET verdict=? WHERE task=?", (compact(payload), task_id))
        if payload["approved"]:
            event = db.execute(
                "SELECT id FROM dr_events WHERE run_id=? AND event_key=?", (run["id"], event_key)
            ).fetchone()[0]
            db.execute(
                "UPDATE dr_task_work SET phase='done',accepted_event=? WHERE task=?", (event, task_id)
            )
            db.execute("UPDATE dr_tasks SET status='completed' WHERE id=?", (task_id,))
            engine._release_ready(run)
        else:
            check = str(payload.get("new_check") or "").strip()
            prior = db.execute(
                "SELECT payload FROM dr_events WHERE run_id=? AND type='subtask_review' AND event_key!=?",
                (run["id"], event_key),
            )
            repeated = any(
                p.get("task_id") == task_id
                and str(p.get("new_check", "")).strip().casefold() == check.casefold()
                for p in (json.loads(row[0]) for row in prior)
            )
            if not check or repeated or attempt >= 3:
                db.execute("UPDATE dr_tasks SET status='partial' WHERE id=?", (task_id,))
                engine._partial(
                    run,
                    payload["evidence"],
                    check or "Provide a distinguishing check for the assignment.",
                    {"subtask_id": task_id},
                )
                return
            db.execute("UPDATE dr_task_work SET phase='execute',attempt=attempt+1 WHERE task=?", (task_id,))
            db.execute("UPDATE dr_tasks SET status='queued' WHERE id=?", (task_id,))
    # A late edit invalidates the previous parent verdict and reenters normal delivery.
    if (
        reviewing
        and payload["approved"]
        and any(json.loads(work["draft"] or "{}").get(k) for k in ("changed_code", "changed_repository"))
        and run["stage"] != "development"
    ):
        engine._advance(
            run, "development", review=None, cause="Integrate the independently reviewed child revision."
        )
    else:
        engine._change(run, status="queued", claim=None, worker=None, retry_at=None, cause=None, failures=0)


def human_answer(engine, run, task, work, actor, evidence, approved):
    reviewing = work["phase"] == "review" or work["phase"] == "done"
    assigned = _reviewer(run, task) if reviewing else task["assignee"]
    if assigned != actor or _role(run["project"], assigned):
        raise WorkflowError("This human handoff belongs to its assigned project member.")
    if (
        type(approved) is not bool
        or not isinstance(evidence, str)
        or not evidence.strip()
        or len(evidence) > 5000
    ):
        raise WorkflowError("Record a short observation supporting the handoff.")
    if reviewing:
        payload = {"approved": approved, "evidence": evidence, "new_check": "" if approved else evidence}
    else:
        if not approved:
            raise WorkflowError("Record the assigned work before submitting it for independent review.")
        payload = {"summary": evidence, "references": [], "author": actor}
    if work["phase"] == "done" and compact(payload) == work["verdict"]:
        return engine.get(run["company"], run["project"], run["id"])
    if run["status"] not in ("queued", "awaiting_subtask") or work["phase"] == "done":
        raise WorkflowError("The handoff is stale or another worker holds the active claim.")
    _advance(engine, run, task, work, payload, actor, reviewing)
    return engine.get(run["company"], run["project"], run["id"])


def _perform(check, ctx, role, task, work, run, provider, model, exercise, custom=None):
    cp = (ctx.company, ctx.project)
    reviewing = work["phase"] == "review"
    draft = json.loads(work["draft"] or "{}")
    previous = json.loads(work["verdict"] or "{}")
    base = (
        (draft.get("revision") if reviewing or work["attempt"] > 1 else None)
        or run.get("subtask_base_revision")
        or (run.get("candidate") or {}).get("revision")
        or run["scope"].get("base_revision")
    )
    if not base:
        raise WorkerError("The parent has no approved starting revision for its assignment.")
    snapshot = provider.snapshot(*cp, base)
    scope = run["scope"]
    assignment = task["title"]
    dependencies = check.db.execute(
        "SELECT t.title,w.draft FROM dr_dependencies d JOIN dr_tasks t ON t.id=d.dependency LEFT JOIN dr_task_work w ON w.task=t.id WHERE d.task=?",
        (task["id"],),
    )
    prior_tasks = [
        {"task": row[0], "summary": json.loads(row[1] or "{}").get("summary")} for row in dependencies
    ]
    if custom:
        from .custom_roles import execute

        result = check.do(
            "custom-memo",
            lambda: execute(model, ctx, custom, snapshot, assignment, scope, previous, prior_tasks),
        )
        if result.get("completed") is not True:
            raise WorkerError(
                result.get("limitations") or "The installed role could not complete this assignment."
            )
        artifact = result.get("artifact")
        if artifact:
            path = artifact["path"]
            if snapshot["files"].get(path) != artifact["content"]:
                receipt = check.do(
                    "draft-commit",
                    lambda: provider.submit(
                        *cp, ctx.run_id, base, {path: artifact["content"]}, result["summary"]
                    ),
                )
            else:
                receipt = {"revision": base}
            return {
                **result,
                **receipt,
                "artifact_path": path,
                "artifact_markdown": artifact["content"],
                "changed_repository": True,
            }
        return result
    instructions, guides = project_brief(snapshot, role, assignment)
    context = {
        "assignment": assignment,
        "approved_scope": scope,
        "revision": base,
        "project": guides,
        "dependencies": prior_tasks,
        "source": safe_assets(snapshot),
        "previous_review": previous,
    }
    if reviewing:
        observed = (
            check.do("independent-observation", lambda: exercise(scope, snapshot))
            if draft.get("changed_code")
            else None
        )
        paths = [*draft.get("references", []), *draft.get("source_paths", []), draft.get("artifact_path")]
        cited = {
            p: snapshot["files"][p][:2400] for p in paths if isinstance(p, str) and p in snapshot["files"]
        }
        audit = {**context, "submission": draft, "observed": observed, "cited_project_files": cited}
        verdict = check.do(
            "verdict",
            lambda: model.ask(
                ctx,
                "assignment_review",
                instructions
                + "\nIndependently verify the assigned work at this revision. Verify each file citation and actual observation. A child may address part of the approved outcome. Return a concrete new check only when useful.",
                audit,
                VERDICT,
            ),
        )
        return {**verdict, "revision": base, "observed": observed}
    if role == "Developer":
        baseline = check.do("baseline", lambda: exercise(scope, snapshot))
        worker = Workers(model)
        patch = check.do(
            "patch", lambda: worker.develop(ctx, snapshot, assignment, scope, baseline, previous)
        )
        changes = {p: v for p, v in patch["files"].items() if snapshot["files"].get(p) != v}
        if not changes:
            if not baseline.get("passed"):
                raise WorkerError("Developer supplied no change for a failing assignment.")
            return {
                "summary": patch["summary"],
                "revision": base,
                "changed_code": bool(draft.get("changed_code")),
                "observed": baseline,
                "references": draft.get("references", []),
                "limitations": patch["limitations"],
            }
        receipt = check.do(
            "commit", lambda: provider.submit(*cp, ctx.run_id, base, changes, patch["summary"])
        )
        candidate = provider.snapshot(*cp, receipt["revision"])
        observed = check.do("candidate-test", lambda: exercise(scope, candidate))
        return {
            **receipt,
            "summary": patch["summary"],
            "limitations": patch["limitations"],
            "references": list(changes),
            "changed_code": True,
            "observed": observed,
            "baseline": baseline,
        }
    if role == "Reviewer":
        context["observed"] = check.do("inspection", lambda: exercise(scope, snapshot))
    memo = check.do(
        "memo",
        lambda: model.ask(
            ctx,
            "assignment",
            instructions
            + "\nComplete the assigned project analysis or documentation as a concise memo. Cite exact paths in this checkout. Use observed results when provided. Set completed=false and explain any missing capability or evidence. You cannot modify files or make external service requests during this assignment.",
            context,
            MEMO,
        ),
    )
    if memo.get("completed") is not True or not memo.get("summary"):
        raise WorkerError(str(memo.get("limitations") or "The assigned role could not complete this work."))
    refs = memo.get("references")
    if (
        not isinstance(refs, list)
        or not refs
        or not all(isinstance(p, str) and p in snapshot["files"] for p in refs)
    ):
        raise WorkerError("The assignment memo lacks a verifiable reference in this project revision.")
    result = {**memo, "revision": base, "observed": context.get("observed")}
    if role == "PM":
        path = "docs/drafts/" + task["id"] + ".md"
        content = (
            "# "
            + assignment
            + "\n\n"
            + str(memo["summary"])
            + "\n\n"
            + str(memo.get("limitations", ""))
            + "\n\n## Sources\n\n"
            + "".join("- [" + p + "](../../" + p + ")\n" for p in refs)
        )
        if snapshot["files"].get(path) != content:
            receipt = check.do(
                "memo-commit",
                lambda: provider.submit(*cp, ctx.run_id, base, {path: content}, "Document " + assignment),
            )
            result.update(receipt)
        result.update({"changed_repository": True, "artifact_path": path})
    return result


def tick(
    db,
    company,
    project,
    run_id,
    *,
    provisioner=None,
    model_client=None,
    exercise=None,
    worker_id="darkroom-child",
):
    """True when this call handles child work. The caller already checked the project's readiness and owner grant."""
    engine = Engine(db)
    cp = (company, project, run_id)
    with atomic(db):
        run = engine._run(*cp)
        if (
            not run["scope"]
            or not db.execute(
                "SELECT 1 FROM dr_events WHERE run_id=? AND event_key='tree:launch'", (run_id,)
            ).fetchone()
        ):
            return False
        barrier = db.execute(
            """SELECT t.title FROM dr_tasks t JOIN dr_task_work w ON w.task=t.id
            WHERE t.run_id=? AND t.status='awaiting_review' AND (json_extract(w.draft,'$.changed_code') OR json_extract(w.draft,'$.changed_repository')) LIMIT 1""",
            (run_id,),
        ).fetchone()
        if barrier:
            if run["status"] == "queued":
                engine._change(
                    run, status="awaiting_subtask", cause="Awaiting the assigned reviewer of " + barrier[0]
                )
            return True
        task = db.execute(
            "SELECT * FROM dr_tasks WHERE run_id=? AND status IN ('queued','running') ORDER BY (status='running') DESC,rowid LIMIT 1",
            (run_id,),
        ).fetchone()
        if not task:
            hold = db.execute(
                "SELECT id,title FROM dr_tasks WHERE run_id=? AND status IN ('awaiting_human','awaiting_review') LIMIT 1",
                (run_id,),
            ).fetchone()
            if hold and run["status"] == "queued":
                engine._change(
                    run,
                    status="awaiting_subtask",
                    cause="Awaiting assigned human evidence for " + hold["title"],
                )
            return bool(hold)
        claim = engine.claim(*cp, worker_id, subtask=True)
        if not claim:
            return True
        db.execute("INSERT OR IGNORE INTO dr_task_work(task) VALUES(?)", (task["id"],))
        work = db.execute("SELECT * FROM dr_task_work WHERE task=?", (task["id"],)).fetchone()
        reviewing = work["phase"] == "review"
        who = _reviewer(run, task) if reviewing else task["assignee"]
        role = _role(project, who)
        custom = None
        pin = db.execute(
            "SELECT * FROM dr_task_roles WHERE task=? AND role=?", (task["id"], who)
        ).fetchone()
        if pin and not reviewing:
            from .custom_roles import resolve

            try:
                custom = resolve(db, company, project, who, pin["version"])
            except WorkerError as exc:
                engine._partial(
                    run,
                    str(exc),
                    "Restore the authorized version of this project role.",
                    {"subtask_id": task["id"]},
                )
                db.execute("UPDATE dr_tasks SET status='partial' WHERE id=?", (task["id"],))
                return True
            if custom:
                role = custom["name"]
        if not role:
            # A custom installed role can have an id as well; only actual project
            # members may be left a human assignment. Unknown roles return partial.
            human = (
                db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='people'").fetchone()
                and db.execute("SELECT 1 FROM people WHERE id=?", (who,)).fetchone()
            )
            if human:
                from fastapi import HTTPException

                from .access import project as project_access

                try:
                    project_access(db, project, who)
                except HTTPException:
                    human = False
            if not human:
                db.execute("UPDATE dr_tasks SET status='partial' WHERE id=?", (task["id"],))
                engine._partial(
                    run,
                    "The assigned role has no authorized execution adapter in this project.",
                    "Choose a supported project role or member.",
                    {"subtask_id": task["id"]},
                )
                return True
            status = "awaiting_review" if reviewing else "awaiting_human"
            db.execute("UPDATE dr_tasks SET status=? WHERE id=?", (status, task["id"]))
            engine._event(
                run_id,
                f"human:{task['id']}:{claim['token']}",
                "factory",
                "subtask_handoff",
                {"task_id": task["id"], "assignee": who},
            )
            engine._change(
                run, status="queued", claim=None, worker=None, cause="The assignment awaits human evidence."
            )
            return True
        db.execute("UPDATE dr_tasks SET status='running' WHERE id=?", (task["id"],))
    event = f"assignment:{task['id']}:{work['phase']}:{work['attempt']}"
    ctx = CallContext(
        *cp,
        event,
        role,
        custom["id"] if custom else project_agent_id(project, role),
        custom["model"] if custom else os.environ.get("DARKROOM_MODEL_" + role.upper(), DEFAULT_MODEL),
    )
    check = Checkpoints(db, *cp, event, claim["token"])
    try:
        ledger = _TaskLedger(engine, task)
        if model_client is None:
            model = Responses(db, ledger)
        elif isinstance(model_client, Responses):
            model = Responses(db, ledger, sender=model_client.sender, api_key=model_client.api_key)
        else:
            model = model_client
        payload = _perform(
            check,
            ctx,
            role,
            task,
            work,
            claim["run"],
            provisioner or Provisioner(db),
            model,
            exercise or exercise_example,
            custom,
        )
        with atomic(db):
            check.active()
            _advance(engine, engine._run(*cp), task, work, payload, ctx.agent, reviewing)
    except (BudgetError, WorkerError, ProvisionError, WorkflowError) as exc:
        if engine._run(*cp)["claim"] != claim["token"]:
            return True
        if isinstance(exc, BudgetError) and exc.scope != "subtask":
            engine.require_budget(*cp, claim["token"], exc)
        else:
            if isinstance(exc, WorkerError):
                kind = {"retryable": "transient", "uncertain": "uncertain", "permission": "permission"}.get(
                    exc.kind, "permanent"
                )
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
            result = engine.fail(*cp, claim["token"], str(exc), kind, getattr(exc, "retry_after", 0))
            if result["status"] == "partial":
                with atomic(db):
                    db.execute("UPDATE dr_tasks SET status='partial' WHERE id=?", (task["id"],))
    return True
