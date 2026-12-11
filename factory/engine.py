"""Durable transitions for one founder-authorized delivery.

Caller authenticates membership before invoking the engine. Agent transitions are
internal operations. Each transition records its evidence and its next assignment
in the same SQLite transaction.
"""

import json
import sqlite3
import time
import uuid
from urllib.parse import urlsplit

from .ledger import (
    PILOT_CAP,
    BudgetError,
    Ledger,
    WorkflowError,
    atomic,
    dollars,
    units,
)
from .recovery import paused

ROLES = {
    "discovery": "PM",
    "development": "Developer",
    "review": "Reviewer",
    "acceptance": "PM",
    "pm_choice": "PM",
}
TERMINAL = {"completed", "partial", "stopped"}
PERMITTED = {
    "discovery": {"propose", "ask", "partial"},
    "development": {"submit", "ask", "partial", "refer"},
    "pm_choice": {"choose", "ask", "partial"},
    "review": {"review", "ask", "partial"},
    "acceptance": {"accept", "ask", "partial"},
}
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS dr_runs (
        id TEXT PRIMARY KEY, company TEXT NOT NULL, project TEXT NOT NULL, owner TEXT NOT NULL,
        request_key TEXT NOT NULL, goal TEXT NOT NULL, run_limit INTEGER NOT NULL, original_limit INTEGER NOT NULL,
        status TEXT NOT NULL, stage TEXT NOT NULL, iteration INTEGER NOT NULL DEFAULT 1,
        epoch INTEGER NOT NULL DEFAULT 1, scope TEXT, proposal TEXT, candidate TEXT, review TEXT, result TEXT,
        decision_id TEXT, cause TEXT, initiative_id TEXT NOT NULL, previous_run TEXT, created_at INTEGER NOT NULL,
        updated_at INTEGER NOT NULL, claim TEXT, worker TEXT, retry_at INTEGER, failures INTEGER NOT NULL DEFAULT 0,
        UNIQUE(company,project,owner,request_key))""",
    "CREATE INDEX IF NOT EXISTS dr_runs_scope ON dr_runs(company,project,created_at)",
    """CREATE TABLE IF NOT EXISTS dr_events (
        id INTEGER PRIMARY KEY, run_id TEXT NOT NULL, event_key TEXT NOT NULL, actor TEXT NOT NULL,
        type TEXT NOT NULL, payload TEXT NOT NULL, created_at INTEGER NOT NULL,
        UNIQUE(run_id,event_key))""",
    """CREATE TABLE IF NOT EXISTS dr_decisions (
        id TEXT PRIMARY KEY, run_id TEXT NOT NULL, choice_key TEXT NOT NULL, epoch INTEGER NOT NULL,
        kind TEXT NOT NULL, title TEXT NOT NULL, options TEXT NOT NULL, recommendation TEXT NOT NULL,
        consequences TEXT NOT NULL, recipient TEXT NOT NULL, status TEXT NOT NULL, data TEXT NOT NULL,
        answer TEXT, comment TEXT, answered_at INTEGER, created_at INTEGER NOT NULL, UNIQUE(run_id,choice_key))""",
    """CREATE TABLE IF NOT EXISTS dr_tasks (
        id TEXT PRIMARY KEY, run_id TEXT NOT NULL, task_key TEXT NOT NULL, title TEXT NOT NULL, parent_id TEXT,
        assignee TEXT NOT NULL, reviewer TEXT NOT NULL, pm TEXT NOT NULL, status TEXT NOT NULL,
        override_actor TEXT, override_reason TEXT, UNIQUE(run_id,task_key))""",
    """CREATE TABLE IF NOT EXISTS dr_task_work (
        task TEXT PRIMARY KEY, phase TEXT NOT NULL DEFAULT 'execute', attempt INTEGER NOT NULL DEFAULT 1,
        draft TEXT, verdict TEXT, accepted_event INTEGER, cap INTEGER)""",
    """CREATE TABLE IF NOT EXISTS dr_task_roles (
        task TEXT PRIMARY KEY, role TEXT NOT NULL, version TEXT NOT NULL, model TEXT, budget INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS dr_task_calls (
        task TEXT NOT NULL, run_id TEXT NOT NULL, request_key TEXT NOT NULL,
        PRIMARY KEY(run_id,request_key))""",
    """CREATE TABLE IF NOT EXISTS dr_dependencies (
        task TEXT NOT NULL, dependency TEXT NOT NULL, PRIMARY KEY(task,dependency))""",
)
JSON_FIELDS = ("scope", "proposal", "candidate", "review", "result")


def stamp():
    return int(time.time())


def identifier():
    return str(uuid.uuid4())


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def decode(row, keys):
    return {k: json.loads(v) if k in keys and v is not None else v for k, v in dict(row).items()}


def require_text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise WorkflowError(f"Missing {name}")
    return value.strip()


def required(payload, *keys):
    for key in keys:
        if key not in payload or payload[key] is None or payload[key] == "" or payload[key] == {}:
            raise WorkflowError(f"Missing {key}")


def preview(url):
    try:
        parts = urlsplit(url)
        if parts.scheme == "https" and parts.hostname and not parts.username and not parts.password:
            return url
    except (ValueError, TypeError):
        pass
    raise WorkflowError("Expected an HTTPS preview URL")


class Engine:
    def __init__(self, db):
        self.db = db
        db.row_factory = sqlite3.Row
        self.ledger = Ledger(db)
        with atomic(db):
            for statement in SCHEMA:
                db.execute(statement)

    def _run(self, company, project, run_id):
        return self.ledger._run(company, project, run_id)

    def _event(self, run_id, key, actor, event, payload):
        self.db.execute(
            "INSERT INTO dr_events(run_id,event_key,actor,type,payload,created_at) VALUES(?,?,?,?,?,?)",
            (run_id, key, actor, event, encode(payload), stamp()),
        )

    def _replayed(self, run_id, key, actor, event, payload):
        previous = self.db.execute(
            "SELECT actor,type,payload FROM dr_events WHERE run_id=? AND event_key=?",
            (run_id, key),
        ).fetchone()
        if not previous:
            return False
        if tuple(previous) != (actor, event, encode(payload)):
            raise WorkflowError("The event key has already been used with different inputs")
        return True

    def _change(self, run, **fields):
        # Only internal call sites choose SQL columns.
        fields["updated_at"] = stamp()
        args = [encode(v) if k in JSON_FIELDS and v is not None else v for k, v in fields.items()]
        self.db.execute(
            "UPDATE dr_runs SET " + ",".join(k + "=?" for k in fields) + " WHERE id=?",
            (*args, run["id"]),
        )

    def _advance(self, run, stage, status="queued", **fields):
        self._change(
            run,
            stage=stage,
            status=status,
            epoch=run["epoch"] + 1,
            claim=None,
            worker=None,
            retry_at=None,
            failures=0,
            **fields,
        )

    def start(
        self,
        company,
        project,
        actor,
        request_key,
        goal,
        run_limit_usd="1.00",
        previous_run=None,
    ):
        for value, name in (
            (company, "company"),
            (project, "project"),
            (actor, "actor"),
            (request_key, "request key"),
            (goal, "goal"),
        ):
            require_text(value, name)
        limit = units(run_limit_usd)
        if limit > PILOT_CAP:
            raise BudgetError("The run limit exceeds the pilot cap")
        with atomic(self.db):
            prior = self.db.execute(
                "SELECT * FROM dr_runs WHERE company=? AND project=? AND owner=? AND request_key=?",
                (company, project, actor, request_key),
            ).fetchone()
            if prior:
                if (prior["goal"], prior["original_limit"], prior["previous_run"]) != (
                    goal,
                    limit,
                    previous_run,
                ):
                    raise WorkflowError("Request key already names another initiative")
                return self.get(company, project, prior["id"])
            if paused(self.db):
                raise WorkflowError("This restore awaits provider reconciliation")
            self.ledger.register_owner(company, actor)
            run_id = identifier()
            initiative_id = run_id
            if previous_run:
                previous = self._run(company, project, previous_run)
                if previous["status"] not in TERMINAL:
                    raise WorkflowError("The previous iteration is still running")
                initiative_id = previous["initiative_id"]
            self.db.execute(
                """INSERT INTO dr_runs(id,company,project,owner,request_key,goal,run_limit,original_limit,
                   status,stage,initiative_id,previous_run,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?,?,'queued','discovery',?,?,?,?)""",
                (
                    run_id,
                    company,
                    project,
                    actor,
                    request_key,
                    goal,
                    limit,
                    limit,
                    initiative_id,
                    previous_run,
                    stamp(),
                    stamp(),
                ),
            )
            self._event(
                run_id,
                "start",
                actor,
                "started",
                {
                    "goal": goal,
                    "previous_run": previous_run,
                    "run_limit_usd": dollars(limit),
                },
            )
        return self.get(company, project, run_id)

    def _summary(self, row):
        run = decode(row, JSON_FIELDS)
        return {
            "id": run["id"],
            "company_id": run["company"],
            "project_id": run["project"],
            "owner_id": run["owner"],
            "owner": run["owner"],
            "goal": run["goal"],
            "request": run["goal"],
            "status": run["status"],
            "stage": run["stage"],
            "role": ROLES[run["stage"]],
            "iteration": run["iteration"],
            "revision": run["epoch"],
            "created_at": run["created_at"],
            "updated_at": run["updated_at"],
            "retry_at": run["retry_at"],
            "cause": run["cause"],
            "decision_id": run["decision_id"],
            "previous_run": run["previous_run"],
            "initiative_id": run["initiative_id"],
            **{f: run[f] for f in JSON_FIELDS},
        }

    def runs(self, company, project):
        return [
            self._summary(row)
            for row in self.db.execute(
                "SELECT * FROM dr_runs WHERE company=? AND project=? ORDER BY created_at DESC,rowid DESC",
                (company, project),
            )
        ]

    def get(self, company, project, run_id):
        run = self._summary(self._run(company, project, run_id))
        run["decisions"] = [
            self._card(row)
            for row in self.db.execute(
                "SELECT * FROM dr_decisions WHERE run_id=? ORDER BY rowid", (run_id,)
            )
        ]
        run["events"] = [
            decode(row, ("payload",))
            for row in self.db.execute(
                "SELECT id,type,actor,payload,created_at FROM dr_events WHERE run_id=? ORDER BY id",
                (run_id,),
            )
        ]
        run["pm_choices"] = []
        referral = None
        for event in run["events"]:
            if event["type"] == "refer":
                referral = event["payload"]
            elif event["type"] == "choose" and referral:
                run["pm_choices"].append(
                    {
                        **referral,
                        **event["payload"],
                        "actor": event["actor"],
                        "answered_at": event["created_at"],
                    }
                )
                referral = None
        run["pm_referral"] = referral if run["stage"] == "pm_choice" else None
        run["subtasks"] = [
            dict(row)
            for row in self.db.execute(
                """SELECT t.*, w.phase, w.attempt,
            w.draft, w.verdict, w.accepted_event, w.cap, pin.version role_version, pin.model role_model FROM dr_tasks t LEFT JOIN dr_task_work w ON t.id=w.task LEFT JOIN dr_task_roles pin ON pin.task=t.id
            WHERE t.run_id=? ORDER BY t.rowid""",
                (run_id,),
            )
        ]
        last_submission = self.db.execute(
            "SELECT COALESCE(MAX(id),0) FROM dr_events WHERE run_id=? AND type='submit'",
            (run_id,),
        ).fetchone()[0]
        run["subtask_evidence"] = []
        run["subtask_base_revision"] = None
        latest_code = last_submission
        for task in run["subtasks"]:
            task["evidence"] = json.loads(task.pop("draft") or "null")
            task["review"] = json.loads(task.pop("verdict") or "null")
            cap = task.pop("cap")
            task["limit_usd"] = dollars(cap) if cap is not None else None
            if task["accepted_event"] and task["evidence"]:
                draft = task["evidence"]
                run["subtask_evidence"].append(
                    {
                        "task": task["title"],
                        "outcome": draft.get("summary", ""),
                        "revision": draft.get("revision"),
                    }
                )
                if (draft.get("changed_code") or draft.get("changed_repository")) and task[
                    "accepted_event"
                ] > latest_code:
                    latest_code, run["subtask_base_revision"] = (
                        task["accepted_event"],
                        draft["revision"],
                    )
        run["budget"] = self.budget(company, project, run_id)
        run["calls"] = self.ledger.calls(company, project, run_id)
        assigned = {
            row["request_key"]: row["task"]
            for row in self.db.execute(
                "SELECT task,request_key FROM dr_task_calls WHERE run_id=?", (run_id,)
            )
        }
        metered = {t["id"]: [0, 0] for t in run["subtasks"]}
        for call in run["calls"]:
            call["subtask_id"] = assigned.get(call["request_key"])
            if call["subtask_id"] in metered:
                totals = metered[call["subtask_id"]]
                if call["state"] == "reserved":
                    totals[0] += units(call["max_usd"])
                elif call["state"] == "settled":
                    totals[1] += units(call["estimated_usd"])
        for t in run["subtasks"]:
            t["reserved_usd"], t["estimated_usd"] = map(dollars, metered[t["id"]])
        return run

    def budget(self, company, project, run_id=None):
        return self.ledger.budget(company, project, run_id)

    def _card(self, row):
        return decode(row, ("options", "data"))

    def decisions(self, company, project, actor, pending_only=True):
        query = """SELECT d.* FROM dr_decisions d JOIN dr_runs r ON r.id=d.run_id
                   WHERE r.company=? AND r.project=? AND d.recipient=?"""
        if pending_only:
            query += " AND d.status='open'"
        return [
            self._card(r) for r in self.db.execute(query + " ORDER BY d.rowid", (company, project, actor))
        ]

    def _open_tasks(self, run_id):
        return bool(
            self.db.execute(
                "SELECT 1 FROM dr_tasks WHERE run_id=? AND status NOT IN ('completed','stopped') LIMIT 1",
                (run_id,),
            ).fetchone()
        )

    def _hold_acceptance(self, run):
        self._change(
            run,
            status="awaiting_subtask",
            claim=None,
            worker=None,
            cause="Complete the remaining assignments. Use Run with subtasks to dispatch the tree.",
        )

    def claim(self, company, project, run_id, worker_id, *, subtask=False):
        require_text(worker_id, "worker identity")
        with atomic(self.db):
            if paused(self.db):
                return None
            run = self._run(company, project, run_id)
            if run["status"] == "waiting_retry" and run["retry_at"] > stamp():
                return None
            if run["status"] not in ("queued", "waiting_retry"):
                return None
            if not subtask and run["scope"] and self._open_tasks(run_id):
                if self.db.execute(
                    "SELECT 1 FROM dr_events WHERE run_id=? AND event_key='tree:launch'",
                    (run_id,),
                ).fetchone():
                    return None
                if run["stage"] == "acceptance":
                    self._hold_acceptance(run)
                    return None
            token = identifier()
            self._change(
                run,
                status="working",
                claim=token,
                worker=worker_id,
                retry_at=None,
                cause=None,
            )
            event_id = f"{run_id}:{run['epoch']}:{run['stage']}"
            self._event(
                run_id,
                "claim:" + token,
                worker_id,
                "claimed",
                {"stage": run["stage"], "operation": event_id},
            )
            return {
                "token": token,
                "event_id": event_id,
                "role": ROLES[run["stage"]],
                "native_preview": run["request_key"].startswith("paperclip/"),
                "stage": run["stage"],
                "revision": run["epoch"],
                "run": self.get(company, project, run_id),
            }

    def finish(self, company, project, run_id, token, action, payload):
        with atomic(self.db):
            run = self._run(company, project, run_id)
            key = "agent:" + require_text(token, "claim token")
            previous = self.db.execute(
                "SELECT type,payload FROM dr_events WHERE run_id=? AND event_key=?",
                (run_id, key),
            ).fetchone()
            if previous and tuple(previous) == (action, encode(payload)):
                return self.get(company, project, run_id)
            if run["claim"] != token or run["status"] != "working":
                raise WorkflowError("Stage claim is stale")
            self._apply(run, ROLES[run["stage"]], key, action, payload)
        return self.get(company, project, run_id)

    def transition(self, company, project, run_id, role, event_key, action, payload):
        """Direct internal adapter path. Never expose role selection to an end user."""
        key = "event:" + require_text(event_key, "event key")
        with atomic(self.db):
            run = self._run(company, project, run_id)
            if self._replayed(run_id, key, role, action, payload):
                return self.get(company, project, run_id)
            if run["status"] != "queued":
                raise WorkflowError("This stage is not queued")
            self._apply(run, role, key, action, payload)
        return self.get(company, project, run_id)

    def _apply(self, run, role, key, action, payload):
        if role != ROLES[run["stage"]] or action not in PERMITTED[run["stage"]]:
            raise WorkflowError("This action belongs to a different stage")
        if not isinstance(payload, dict):
            raise WorkflowError("Expected a structured stage result")
        self._event(run["id"], key, role, action, payload)
        if action == "propose":
            required(payload, "user", "outcome", "conditions", "exclusions", "example")
            self._change(run, proposal=payload)
            self._decision(
                run,
                "scope",
                "Approve the proposed scope",
                ["approve", "clarify", "decline"],
                "approve",
                "Approval hands the agreed example to Developer. Clarification returns it to PM.",
                payload,
            )
        elif action == "refer":
            required(payload, "question", "options", "contract_ref", "authority")
            if payload["authority"] != "implementation" or payload["contract_ref"] != run["decision_id"]:
                raise WorkflowError("A PM implementation choice must refer to the accepted scope.")
            options = payload["options"]
            if (
                not isinstance(payload["question"], str)
                or not payload["question"].strip()
                or not isinstance(options, list)
                or not (2 <= len(options) <= 8)
                or not all(isinstance(v, str) and v.strip() for v in options)
                or len(set(options)) != len(options)
            ):
                raise WorkflowError("Supply an implementation question and two to eight distinct choices.")
            answered = self.get(run["company"], run["project"], run["id"])["pm_choices"]
            known = next(
                (
                    v
                    for v in answered
                    if v["contract_ref"] == run["decision_id"]
                    and v["question"].strip().casefold() == payload["question"].strip().casefold()
                ),
                None,
            )
            if known:
                self._partial(
                    run,
                    "The implementation question already has an answer: " + known["option"],
                    "Use the recorded choice or a different reproducible check.",
                    {"pm_choice": known},
                )
            else:
                self._advance(run, "pm_choice", cause=payload["question"])
        elif action == "choose":
            required(payload, "option", "reason")
            latest = self.db.execute(
                "SELECT payload FROM dr_events WHERE run_id=? AND type='refer' ORDER BY id DESC LIMIT 1",
                (run["id"],),
            ).fetchone()
            if (
                not latest
                or payload["option"] not in json.loads(latest[0])["options"]
                or not isinstance(payload["reason"], str)
                or not payload["reason"].strip()
            ):
                raise WorkflowError("Choose an offered implementation option and record the reason.")
            self._advance(run, "development", cause="PM selected " + payload["option"])
        elif action == "submit":
            required(payload, "revision", "preview_url", "summary")
            if not payload.get("pr_url") and not payload.get("review_ref"):
                raise WorkflowError("Link an independent review reference for this revision")
            preview(payload["preview_url"])
            self._advance(run, "review", candidate=payload, review=None, cause=None)
        elif action == "review":
            self._review(run, payload)
        elif action == "accept":
            self._accept(run, payload)
        elif action == "ask":
            kind = payload.get("kind")
            if kind not in ("budget", "scope_change", "authority"):
                raise WorkflowError("Only a change of budget, scope or authority belongs in Decisions")
            required(payload, "title", "options", "recommendation", "consequences")
            if kind == "budget" and units(payload.get("extra_usd")) == 0:
                raise WorkflowError("A budget decision requires a positive increase")
            if kind == "scope_change":
                required(payload, "proposal", "affected_checks")
                base = payload.get("base_decision", run["decision_id"])
                if not base or base != run["decision_id"]:
                    raise WorkflowError("Reload the accepted scope before proposing a change.")
                payload = {**payload, "base_decision": base}
            self._decision(
                run,
                kind,
                payload["title"],
                payload["options"],
                payload["recommendation"],
                payload["consequences"],
                payload,
            )
        else:
            required(payload, "reason", "resume_when")
            self._partial(run, payload["reason"], payload["resume_when"], payload)

    def _decision(self, run, kind, title, options, recommendation, consequences, data):
        if (
            not isinstance(options, list)
            or len(options) < 2
            or not all(isinstance(o, str) and o.strip() for o in options)
        ):
            raise WorkflowError("Provide at least two named choices")
        if len(set(options)) != len(options) or recommendation not in options:
            raise WorkflowError("Provide distinct choices and a recommendation from that list")
        card_id = identifier()
        key = f"{run['epoch']}:{kind}"
        self.db.execute(
            """INSERT INTO dr_decisions(id,run_id,choice_key,epoch,kind,title,options,recommendation,
               consequences,recipient,status,data,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,'open',?,?)""",
            (
                card_id,
                run["id"],
                key,
                run["epoch"],
                kind,
                title,
                encode(options),
                recommendation,
                consequences,
                self.ledger.billing_owner(run["company"]) if kind == "budget" else run["owner"],
                encode(data),
                stamp(),
            ),
        )
        self._change(run, status="awaiting_decision", claim=None, worker=None, cause=title)

    def answer(
        self,
        company,
        project,
        run_id,
        decision_id,
        actor,
        option,
        answer_key,
        comment="",
    ):
        require_text(answer_key, "answer key")
        with atomic(self.db):
            run = self._run(company, project, run_id)
            row = self.db.execute(
                "SELECT * FROM dr_decisions WHERE run_id=? AND id=?",
                (run_id, decision_id),
            ).fetchone()
            if not row or row["recipient"] != actor:
                raise WorkflowError("Decision is unavailable to this actor")
            card = self._card(row)
            if card["status"] == "answered" and card["answer"] == option and card["comment"] == comment:
                return self.get(company, project, run_id)
            if (
                card["kind"] == "scope_change"
                and option == "approve"
                and card["data"].get("base_decision", run["decision_id"]) != run["decision_id"]
            ):
                latest = json.loads(run["scope"] or "{}").get("outcome", "See the current agreement.")
                proposed = card["data"]["proposal"].get("outcome", "")
                raise WorkflowError(
                    f"An owner has agreed to a newer scope: {str(latest)[:140]}. "
                    f"This earlier proposal asked for: {str(proposed)[:140]}. Open the current agreement."
                )
            if (
                card["status"] != "open"
                or card["epoch"] != run["epoch"]
                or run["status"] != "awaiting_decision"
            ):
                raise WorkflowError("Decision is no longer current")
            if option not in card["options"]:
                raise WorkflowError("Choose one of the offered options")
            self._event(
                run_id,
                "answer:" + answer_key,
                actor,
                "answered",
                {"decision_id": decision_id, "option": option, "comment": comment},
            )
            self.db.execute(
                "UPDATE dr_decisions SET status='answered',answer=?,comment=?,answered_at=? WHERE id=?",
                (option, comment, stamp(), decision_id),
            )
            kind = card["kind"]
            if kind == "scope" and option == "approve":
                self._advance(
                    run,
                    "development",
                    scope=card["data"],
                    decision_id=decision_id,
                    cause=None,
                )
            elif kind in ("scope", "scope_change") and option == "clarify":
                self._advance(run, "discovery", cause=comment or "Clarify proposed scope")
            elif kind == "scope_change" and option == "approve":
                self._advance(
                    run,
                    "development",
                    scope=card["data"]["proposal"],
                    decision_id=decision_id,
                    candidate=None,
                    review=None,
                    cause=None,
                )
            elif kind == "budget" and option == "approve":
                extra = units(card["data"]["extra_usd"])
                if run["run_limit"] + extra > PILOT_CAP:
                    raise BudgetError("The increase exceeds the pilot cap")
                self._advance(run, run["stage"], run_limit=run["run_limit"] + extra, cause=None)
            elif kind == "scope_change" or (kind == "authority" and option == "approve"):
                self._advance(run, run["stage"], cause=comment or option)
            else:
                self._partial(
                    run,
                    comment or f"Owner selected {option}",
                    "Request a new iteration with revised scope",
                    {},
                )
        return self.get(company, project, run_id)

    def _review(self, run, payload):
        required(payload, "revision", "evidence")
        candidate = json.loads(run["candidate"])
        if payload["revision"] != candidate["revision"]:
            raise WorkflowError("Verdict does not identify the current candidate")
        if type(payload.get("approved")) is not bool:
            raise WorkflowError("Reviewer must give an explicit verdict")
        if payload["approved"]:
            self._advance(run, "acceptance", review=payload)
            return
        new_check = str(payload.get("new_check") or "").strip()
        prior = self.db.execute(
            "SELECT payload FROM dr_events WHERE run_id=? AND type='review' ORDER BY id DESC LIMIT -1 OFFSET 1",
            (run["id"],),
        ).fetchall()
        repeat = any(
            str(json.loads(e[0]).get("new_check", "")).strip().casefold() == new_check.casefold()
            for e in prior
        )
        if run["iteration"] >= 3 or not new_check or repeat:
            self._change(run, review=payload)
            self._partial(
                run,
                payload["evidence"],
                new_check or "Provide a new source or a distinguishing check",
                {},
            )
        else:
            self._advance(
                run,
                "development",
                review=payload,
                iteration=run["iteration"] + 1,
                cause=new_check,
            )

    def _accept(self, run, payload):
        if self._open_tasks(run["id"]):
            self._hold_acceptance(run)
            return
        required(payload, "revision", "preview_url", "observed")
        candidate, verdict = json.loads(run["candidate"]), json.loads(run["review"])
        if payload["revision"] != candidate["revision"]:
            preview(payload["preview_url"])
            # The trusted PM verifier observed a different deployed revision. Its
            # provenance is recorded separately from the previously approved PR.
            observed_candidate = {
                "revision": payload["revision"],
                "preview_url": payload["preview_url"],
                "summary": "The PM observed a newer deployed revision",
                "review_ref": payload["revision"],
                "prior_revision": candidate["revision"],
            }
            self._event(
                run["id"],
                "stale:" + str(run["epoch"]),
                "PM",
                "review_stale",
                {"reviewed": candidate["revision"], "observed": payload["revision"]},
            )
            self._advance(
                run,
                "review",
                candidate=observed_candidate,
                review=None,
                cause="The observed revision needs a current technical verdict",
            )
            return
        if verdict["revision"] != payload["revision"] or not verdict["approved"]:
            raise WorkflowError("Acceptance requires technical approval of this exact candidate")
        if payload["preview_url"] != candidate["preview_url"]:
            raise WorkflowError("Acceptance requires the reviewed deployment")
        cost = self.budget(run["company"], run["project"], run["id"])
        result = {
            **candidate,
            **payload,
            "limitations": payload.get("limitations", []),
            "estimated_usd": cost["estimated_usd"],
            "reserved_usd": cost["reserved_usd"],
            "accepted_scope": json.loads(run["scope"]),
        }
        if not candidate.get("pr_url"):
            result["review_source"] = "local_git"
            result["publication_limit"] = (
                "The revision was reviewed locally. A GitHub pull request is unavailable."
            )
        self._advance(run, "acceptance", "completed", result=result, cause=None)

    def _partial(self, run, reason, resume_when, artifact):
        candidate = json.loads(run["candidate"]) if run["candidate"] else {}
        cost = self.budget(run["company"], run["project"], run["id"])
        result = {
            **candidate,
            **artifact,
            "reason": reason,
            "resume_when": resume_when,
            "attempts": run["iteration"],
            "estimated_usd": cost["estimated_usd"],
            "reserved_usd": cost["reserved_usd"],
        }
        self.db.execute(
            "UPDATE dr_tasks SET status='stopped' WHERE run_id=? AND status IN ('waiting','running','queued','awaiting_human','awaiting_review')",
            (run["id"],),
        )
        self._advance(run, run["stage"], "partial", result=result, cause=reason)

    def require_budget(self, company, project, run_id, token, error):
        if error.scope != "run" or not error.extra_usd:
            return self.fail(company, project, run_id, token, str(error), "budget")
        return self.finish(
            company,
            project,
            run_id,
            token,
            "ask",
            {
                "kind": "budget",
                "title": f"Authorize another USD {error.extra_usd} for this run?",
                "extra_usd": error.extra_usd,
                "options": ["approve", "decline"],
                "recommendation": "approve",
                "consequences": "Approval raises only this run's ceiling. Declining returns the current partial result.",
            },
        )

    def fail(self, company, project, run_id, token, reason, kind="uncertain", retry_after=0):
        require_text(reason, "failure reason")
        kind = {
            "retryable": "transient",
            "blocked": "permanent",
            "invalid": "permanent",
        }.get(kind, kind)
        if kind not in ("uncertain", "transient", "permission", "budget", "permanent"):
            raise WorkflowError("Unknown failure type")
        with atomic(self.db):
            run = self._run(company, project, run_id)
            if run["claim"] != token or run["status"] != "working":
                raise WorkflowError("Stage claim is stale")
            failures = run["failures"] + 1
            self._event(
                run_id,
                "failed:" + token,
                run["worker"],
                "failed",
                {"kind": kind, "reason": reason, "attempt": failures},
            )
            if kind == "transient" and failures < 3:
                wait = max(1, int(retry_after), 2 ** (failures - 1))
                self._change(
                    run,
                    status="waiting_retry",
                    retry_at=stamp() + wait,
                    claim=None,
                    worker=None,
                    cause=reason,
                    failures=failures,
                )
            elif kind == "permanent" or (kind == "transient" and failures >= 3):
                self._partial(
                    run,
                    reason,
                    "Resolve the recorded failure before requesting another iteration",
                    {},
                )
            else:
                resume_when = {
                    "budget": "Restore budget headroom or select a bounded mode with an authorized maximum cost.",
                    "permission": "Reconnect the project's missing grant and resume the same run.",
                    "uncertain": "Reconcile the previous provider request and its receipt before resuming.",
                }[kind]
                candidate = json.loads(run["candidate"] or "{}")
                cost = self.budget(company, project, run_id)
                partial = {
                    **candidate,
                    "partial": True,
                    "reason": reason,
                    "resume_when": resume_when,
                    "estimated_usd": cost["estimated_usd"],
                    "reserved_usd": cost["reserved_usd"],
                }
                self._change(
                    run,
                    status="blocked",
                    claim=None,
                    worker=None,
                    cause=reason,
                    failures=failures,
                    result=partial,
                )
        return self.get(company, project, run_id)

    def stop(self, company, project, run_id, actor, reason="Stopped by owner"):
        with atomic(self.db):
            run = self._run(company, project, run_id)
            if run["owner"] != actor:
                raise WorkflowError("Only the run owner can stop this run")
            if run["status"] not in TERMINAL:
                self._event(run_id, "stop", actor, "stopped", {"reason": reason})
                self.db.execute(
                    "UPDATE dr_decisions SET status='closed' WHERE run_id=? AND status='open'",
                    (run_id,),
                )
                self.db.execute(
                    "UPDATE dr_tasks SET status='stopped' WHERE run_id=? AND status IN ('queued','waiting','running','awaiting_human','awaiting_review')",
                    (run_id,),
                )
                self._advance(run, run["stage"], "stopped", cause=reason)
        return self.get(company, project, run_id)

    def _task(self, run_id, task_id):
        row = self.db.execute(
            "SELECT * FROM dr_tasks WHERE run_id=? AND id=?", (run_id, task_id)
        ).fetchone()
        if row is None:
            raise WorkflowError("Subtask not found")
        return row

    def _has_review_override(self, run):
        if not self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='run_index'"
        ).fetchone():
            return False
        row = self.db.execute(
            "SELECT reviewer FROM run_index WHERE id=? AND project=? AND company=?",
            (run["id"], run["project"], run["company"]),
        ).fetchone()
        return bool(row and row["reviewer"])

    def _root_policy(self, run):
        # During standalone operation the configured role is the project's Reviewer.
        # The portal persists an explicit routine selection on the run at creation.
        index = self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='run_index'"
        ).fetchone()
        if index:
            item = self.db.execute(
                "SELECT reviewer FROM run_index WHERE id=? AND company=? AND project=?",
                (run["id"], run["company"], run["project"]),
            ).fetchone()
            if item and item["reviewer"]:
                return item["reviewer"], "PM"
        return "Reviewer", "PM"

    def add_subtask(
        self,
        company,
        project,
        run_id,
        actor,
        task_key,
        title,
        assignee,
        parent_id=None,
        depends_on=(),
        reviewer=None,
        pm=None,
        budget_usd=None,
    ):
        for value, name in (
            (task_key, "subtask key"),
            (title, "title"),
            (assignee, "assignee"),
        ):
            require_text(value, name)
        with atomic(self.db):
            run = self._run(company, project, run_id)
            parent = self._task(run_id, parent_id) if parent_id else None
            default = (parent["reviewer"], parent["pm"]) if parent else self._root_policy(run)
            if reviewer not in (None, default[0]) or pm not in (None, default[1]):
                raise WorkflowError("Reviewer changes need an explicit authorized override with a reason")
            deps = sorted(set(depends_on))
            for dep in deps:
                self._task(run_id, dep)
            existing = self.db.execute(
                "SELECT * FROM dr_tasks WHERE run_id=? AND task_key=?",
                (run_id, task_key),
            ).fetchone()
            if existing:
                old_deps = [
                    r[0]
                    for r in self.db.execute(
                        "SELECT dependency FROM dr_dependencies WHERE task=? ORDER BY dependency",
                        (existing["id"],),
                    )
                ]
                if (
                    existing["title"],
                    existing["assignee"],
                    existing["parent_id"],
                    old_deps,
                ) != (
                    title,
                    assignee,
                    parent_id,
                    deps,
                ):
                    raise WorkflowError("The subtask key already names different work")
                prior_cap = self.db.execute(
                    "SELECT cap FROM dr_task_work WHERE task=?", (existing["id"],)
                ).fetchone()
                if (None if not prior_cap else prior_cap[0]) != (
                    None if budget_usd is None else units(budget_usd)
                ):
                    raise WorkflowError("The subtask already has a different budget")
                return dict(existing)
            if run["status"] in TERMINAL:
                raise WorkflowError("The run is closed")
            task_id = identifier()
            self.db.execute(
                """INSERT INTO dr_tasks(id,run_id,task_key,title,parent_id,assignee,reviewer,pm,status)
                               VALUES(?,?,?,?,?,?,?,?,'waiting')""",
                (task_id, run_id, task_key, title, parent_id, assignee, *default),
            )
            if self.db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='growth_roles' AND type='table'"
            ).fetchone():
                role = self.db.execute(
                    """SELECT r.active_version,r.definition,v.model FROM growth_roles r JOIN growth_versions v
                    ON v.role=r.id AND v.version=r.active_version WHERE r.id=? AND r.company=? AND r.project=?""",
                    (assignee, company, project),
                ).fetchone()
                if role:
                    config = json.loads(role["definition"])
                    self.db.execute(
                        "INSERT INTO dr_task_roles VALUES(?,?,?,?,?)",
                        (
                            task_id,
                            assignee,
                            role["active_version"],
                            role["model"],
                            config["budget_micros"],
                        ),
                    )
                    if not parent and not self._has_review_override(run) and config.get("reviewer_id"):
                        self.db.execute(
                            "UPDATE dr_tasks SET reviewer=? WHERE id=?",
                            (config["reviewer_id"], task_id),
                        )
            if budget_usd is not None:
                self.db.execute(
                    "INSERT INTO dr_task_work(task,cap) VALUES(?,?)",
                    (task_id, units(budget_usd)),
                )
            self.db.executemany(
                "INSERT INTO dr_dependencies VALUES(?,?)",
                [(task_id, dep) for dep in deps],
            )
            self._event(
                run_id,
                "task:" + task_id,
                actor,
                "subtask_created",
                {"task_id": task_id, "parent_id": parent_id, "reviewer": default[0]},
            )
            self._release_ready(run)
            return dict(self._task(run_id, task_id))

    def _release_ready(self, run):
        if (
            run["status"] in TERMINAL
            or not self.db.execute(
                "SELECT 1 FROM dr_events WHERE run_id=? AND event_key='tree:launch'",
                (run["id"],),
            ).fetchone()
        ):
            return
        ready = self.db.execute(
            """SELECT id,assignee,reviewer FROM dr_tasks t WHERE run_id=? AND status='waiting' AND NOT EXISTS(
                   SELECT 1 FROM dr_dependencies d JOIN dr_tasks dep ON dep.id=d.dependency
                   WHERE d.task=t.id AND dep.status!='completed')""",
            (run["id"],),
        ).fetchall()
        for task in ready:
            self.db.execute("UPDATE dr_tasks SET status='queued' WHERE id=?", (task["id"],))
            self._event(
                run["id"],
                "queue:" + task["id"],
                "factory",
                "subtask_queued",
                dict(task),
            )

    def run_subtasks(self, company, project, run_id, actor):
        with atomic(self.db):
            run = self._run(company, project, run_id)
            if run["owner"] != actor or run["status"] in TERMINAL:
                raise WorkflowError("This task tree cannot be launched by this actor")
            if not self._replayed(run_id, "tree:launch", actor, "subtasks_requested", {}):
                self._event(run_id, "tree:launch", actor, "subtasks_requested", {})
                self._release_ready(run)
            if (
                run["status"] == "awaiting_subtask"
                and self.db.execute(
                    "SELECT 1 FROM dr_tasks WHERE run_id=? AND status='queued' LIMIT 1",
                    (run_id,),
                ).fetchone()
            ):
                self._change(run, status="queued", cause=None)
        return self.get(company, project, run_id)

    def complete_subtask(self, company, project, run_id, task_id, actor, evidence="", approved=True):
        with atomic(self.db):
            run = self._run(company, project, run_id)
            task = self._task(run_id, task_id)
            work = self.db.execute("SELECT * FROM dr_task_work WHERE task=?", (task_id,)).fetchone()
            if work and evidence:
                reviewed = self.db.execute(
                    "SELECT payload FROM dr_events WHERE run_id=? AND actor=? AND type IN ('subtask_evidence','subtask_review') AND event_key LIKE ? ORDER BY id DESC LIMIT 1",
                    (
                        run_id,
                        actor,
                        "subtask:" + task_id + ":" + str(work["attempt"]) + ":%",
                    ),
                ).fetchone()
                if reviewed:
                    recorded = json.loads(reviewed[0])
                    matching = (
                        recorded.get("evidence") == evidence and recorded.get("approved") is approved
                    ) or (recorded.get("summary") == evidence and approved)
                    if matching:
                        return self.get(company, project, run_id)
            launched = self.db.execute(
                "SELECT 1 FROM dr_events WHERE run_id=? AND event_key='tree:launch'",
                (run_id,),
            ).fetchone()
            if (
                launched
                and task["status"] == "queued"
                and not work
                and actor == run["owner"]
                and actor != task["assignee"]
            ):
                raise WorkflowError("This child requires evidence from its assigned role")
            if work and task["status"] in (
                "awaiting_human",
                "awaiting_review",
                "completed",
            ):
                from .task_dispatch import human_answer

                return human_answer(self, run, task, work, actor, evidence, approved)
            if work and task["status"] in ("queued", "running"):
                raise WorkflowError("This assignment is owned by its dispatched worker")
            if actor not in (task["assignee"], run["owner"]):
                raise WorkflowError("Completion requires the assigned role or run owner")
            if task["status"] == "completed":
                return self.get(company, project, run_id)
            if run["status"] in TERMINAL or task["status"] == "stopped":
                raise WorkflowError("The run is closed")
            unresolved = self.db.execute(
                """SELECT 1 FROM dr_dependencies d JOIN dr_tasks t ON t.id=d.dependency
                                            WHERE d.task=? AND t.status!='completed' LIMIT 1""",
                (task_id,),
            ).fetchone()
            if unresolved:
                raise WorkflowError("This task still depends on unfinished work")
            self.db.execute("UPDATE dr_tasks SET status='completed' WHERE id=?", (task_id,))
            self._event(
                run_id,
                "complete:" + task_id,
                actor,
                "subtask_completed",
                {"task_id": task_id},
            )
            self._release_ready(run)
            if run["status"] == "awaiting_subtask" and not self._open_tasks(run_id):
                self._change(run, status="queued", cause=None)
        return self.get(company, project, run_id)

    def override_reviewer(self, company, project, run_id, task_id, actor, reviewer, reason):
        for value, name in ((reviewer, "reviewer"), (reason, "reason")):
            require_text(value, name)
        with atomic(self.db):
            run = self._run(company, project, run_id)
            task = self._task(run_id, task_id)
            if (
                actor != run["owner"]
                or run["status"] in TERMINAL
                or task["status"] in ("completed", "stopped", "partial", "running")
            ):
                raise WorkflowError("Reviewer override needs an owner and open work")
            self.db.execute(
                "UPDATE dr_tasks SET reviewer=?,override_actor=?,override_reason=? WHERE id=?",
                (reviewer, actor, reason, task_id),
            )
            if task["status"] == "awaiting_review":
                self.db.execute("UPDATE dr_tasks SET status='queued' WHERE id=?", (task_id,))
                if run["status"] == "awaiting_subtask":
                    self._change(run, status="queued", cause=None)
            self._event(
                run_id,
                "override:" + identifier(),
                actor,
                "reviewer_overridden",
                {
                    "task_id": task_id,
                    "previous": task["reviewer"],
                    "reviewer": reviewer,
                    "reason": reason,
                },
            )
        return dict(self._task(run_id, task_id))

    def resume(self, company, project, run_id, actor, reason):
        """Manually retry confirmed safe work after restoring a missing grant.

        A previously claimed stage needs holder confirmation or provider reconciliation;
        a stopped/timed-out shell is not evidence that an external action failed.
        """
        require_text(reason, "resumption reason")
        with atomic(self.db):
            run = self._run(company, project, run_id)
            if run["owner"] != actor or run["status"] != "blocked":
                raise WorkflowError("This run cannot be resumed by this actor")
            if self.db.execute(
                "SELECT 1 FROM dr_calls WHERE run_id=? AND state='reserved' LIMIT 1",
                (run_id,),
            ).fetchone():
                raise WorkflowError("Reconcile outstanding provider reservations before resuming")
            previous = self.db.execute(
                "SELECT payload FROM dr_events WHERE run_id=? AND type='failed' ORDER BY id DESC LIMIT 1",
                (run_id,),
            ).fetchone()
            if previous and json.loads(previous["payload"])["kind"] == "uncertain":
                raise WorkflowError("The provider outcome needs independent reconciliation")
            self._event(run_id, "resume:" + identifier(), actor, "resumed", {"reason": reason})
            self._change(run, status="queued", claim=None, worker=None, cause=None, retry_at=None)
        return self.get(company, project, run_id)

    def runnable(self, limit=25):
        """Internal scheduler query; only stages of a manually authorized run appear here."""
        if paused(self.db):
            return []
        return [
            dict(row)
            for row in self.db.execute(
                """SELECT company,project,id,stage FROM dr_runs WHERE status='queued'
               OR (status='waiting_retry' AND retry_at<=?) ORDER BY updated_at,rowid LIMIT ?""",
                (stamp(), max(1, min(int(limit), 100))),
            )
        ]

    def interrupted(self):
        """Call on daemon startup only, once the previous supervisor has exited."""
        return [
            dict(row)
            for row in self.db.execute(
                "SELECT company,project,id,worker,stage FROM dr_runs WHERE status='working' ORDER BY updated_at"
            )
        ]

    def recover_interrupted(self, company, project, run_id, worker_id):
        """Caller holds the exclusive daemon lock; retain operation identity for provider lookup."""
        with atomic(self.db):
            run = self._run(company, project, run_id)
            if run["status"] != "working":
                return self.get(company, project, run_id)
            has_cache = self.db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='wr_response'"
            ).fetchone()
            unknown = self.db.execute(
                """SELECT c.request_key FROM dr_calls c WHERE c.run_id=? AND state='reserved' """
                + (
                    """AND NOT EXISTS(SELECT 1 FROM wr_response r WHERE r.run_id=c.run_id
                      AND r.company=c.company AND r.project=c.project AND r.request_key=c.request_key)"""
                    if has_cache
                    else ""
                )
                + " LIMIT 1",
                (run_id,),
            ).fetchone()
            if unknown:
                status, reason = (
                    "blocked",
                    "An interrupted model call lacks a confirmed receipt. Reconcile it before another dispatch.",
                )
            else:
                status, reason = (
                    "queued",
                    "Recovered the stage. Existing operations will be looked up using the same identifier.",
                )
            self._event(
                run_id,
                "recover:" + run["claim"],
                worker_id,
                "recovered",
                {
                    "prior_worker": run["worker"],
                    "status": status,
                    "reason": reason,
                    "stage": run["stage"],
                },
            )
            self._change(run, status=status, claim=None, worker=None, retry_at=None, cause=reason)
        return self.get(company, project, run_id)

    def wait(self, company, project, run_id, token, until_seconds, reason):
        """Continue checking an existing remote job. The deadline is fixed on the first poll."""
        require_text(reason, "wait reason")
        now = stamp()
        with atomic(self.db):
            run = self._run(company, project, run_id)
            if run["claim"] != token or run["status"] != "working":
                raise WorkflowError("Stage claim is stale")
            first = self.db.execute(
                "SELECT created_at FROM dr_events WHERE run_id=? AND event_key=?",
                (run_id, "wait-start:" + str(run["epoch"])),
            ).fetchone()
            if not first:
                self._event(
                    run_id,
                    "wait-start:" + str(run["epoch"]),
                    run["worker"],
                    "waiting",
                    {"reason": reason},
                )
            deadline = (first[0] if first else now) + 15 * 60
            if now >= deadline:
                self._partial(
                    run,
                    reason,
                    "Check the existing provider job and resume after it completes",
                    {},
                )
            else:
                next_check = min(deadline, max(now + 1, int(until_seconds)))
                self._event(
                    run_id,
                    "wait:" + token,
                    run["worker"],
                    "provider_pending",
                    {"reason": reason, "check_after": next_check, "deadline": deadline},
                )
                self._change(
                    run,
                    status="waiting_retry",
                    claim=None,
                    worker=None,
                    retry_at=next_check,
                    cause=reason,
                )
        return self.get(company, project, run_id)
