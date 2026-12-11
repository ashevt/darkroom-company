"""Atomic USD reservations, usage receipts and statement reconciliation."""

import sqlite3
import time
import uuid
from contextlib import contextmanager
from decimal import ROUND_CEILING, Decimal, InvalidOperation

from .recovery import paused

MICRO = 1_000_000
PILOT_CAP = 50 * MICRO


class WorkflowError(ValueError):
    """The requested action cannot be applied to this run."""


class BudgetError(WorkflowError):
    """An operation would exceed its authorized cost or has no upper bound."""

    def __init__(self, message, scope=None, extra_usd=None):
        super().__init__(message)
        self.scope = scope
        self.extra_usd = extra_usd


def units(value):
    if value is None or isinstance(value, bool):
        raise BudgetError(
            "Choose a priced, bounded mode or ask the billing owner to authorize a specific maximum USD amount.",
            "unbounded",
        )
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount < 0 or amount > 1_000_000_000:
            raise BudgetError("USD amount is outside the supported range")
        return int((amount * MICRO).to_integral_value(rounding=ROUND_CEILING))
    except InvalidOperation as exc:
        raise BudgetError("Invalid USD amount") from exc


def dollars(value):
    return format(Decimal(value) / MICRO, ".6f")


def usage_estimate(input_tokens, cached_tokens, output_tokens, fresh_rate, cached_rate, output_rate):
    counts = (input_tokens, cached_tokens, output_tokens)
    if any(type(n) is not int or n < 0 for n in counts) or cached_tokens > input_tokens:
        raise WorkflowError("Invalid provider token counts")
    rates = [units(r) for r in (fresh_rate, cached_rate, output_rate)]
    subtotal = (
        (input_tokens - cached_tokens) * rates[0] + cached_tokens * rates[1] + output_tokens * rates[2]
    )
    return dollars((subtotal + MICRO - 1) // MICRO)


@contextmanager
def atomic(db):
    """Serialize read/check/write decisions and respect an outer transaction."""
    nested = db.in_transaction
    savepoint = "dr_" + uuid.uuid4().hex if nested else None
    db.execute("SAVEPOINT " + savepoint if nested else "BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        if nested:
            db.execute("ROLLBACK TO " + savepoint)
            db.execute("RELEASE " + savepoint)
        else:
            db.rollback()
        raise
    else:
        if nested:
            db.execute("RELEASE " + savepoint)
        else:
            db.commit()


LEDGER_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS dr_chat_turns (
        id TEXT PRIMARY KEY, company TEXT NOT NULL, project TEXT NOT NULL, run_limit INTEGER NOT NULL,
        status TEXT NOT NULL, reply TEXT)""",
    """CREATE TABLE IF NOT EXISTS dr_budget_owners (company TEXT PRIMARY KEY, owner TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS dr_budget_changes (
        id INTEGER PRIMARY KEY, company TEXT NOT NULL, actor TEXT NOT NULL, cap INTEGER NOT NULL,
        reason TEXT NOT NULL, changed_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS dr_company_budgets (
        company TEXT PRIMARY KEY, cap INTEGER NOT NULL CHECK(cap >= 0))""",
    """CREATE TABLE IF NOT EXISTS dr_calls (
        run_id TEXT NOT NULL, request_key TEXT NOT NULL, company TEXT NOT NULL,
        project TEXT NOT NULL, agent TEXT NOT NULL, provider TEXT NOT NULL,
        requested_model TEXT NOT NULL, maximum INTEGER NOT NULL, state TEXT NOT NULL,
        provider_project TEXT, actual_model TEXT, receipt_id TEXT, input_tokens INTEGER, cached_tokens INTEGER,
        output_tokens INTEGER, estimate INTEGER, created_at INTEGER NOT NULL, settled_at INTEGER,
        PRIMARY KEY(run_id,request_key), UNIQUE(provider,receipt_id))""",
    "CREATE INDEX IF NOT EXISTS dr_calls_scope ON dr_calls(company,project,created_at)",
    """CREATE TABLE IF NOT EXISTS dr_statements (
        company TEXT NOT NULL, project TEXT NOT NULL, provider TEXT NOT NULL,
        provider_project TEXT NOT NULL, start_utc INTEGER NOT NULL, end_utc INTEGER NOT NULL,
        billed INTEGER NOT NULL, currency TEXT NOT NULL, actor TEXT NOT NULL,
        PRIMARY KEY(company,project,provider,provider_project,start_utc,end_utc,currency))""",
)


class Ledger:
    def __init__(self, db):
        self.db = db
        db.row_factory = sqlite3.Row
        with atomic(db):
            for statement in LEDGER_SCHEMA:
                db.execute(statement)
            if "provider_project" not in {r[1] for r in db.execute("PRAGMA table_info(dr_calls)")}:
                db.execute("ALTER TABLE dr_calls ADD COLUMN provider_project TEXT")

    def register_owner(self, company, first_owner):
        # In the running factory the company's authenticated creator is authoritative.
        source = self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='companies'"
        ).fetchone()
        if source:
            record = self.db.execute("SELECT creator FROM companies WHERE id=?", (company,)).fetchone()
            if record:
                first_owner = record[0]
        self.db.execute("INSERT OR IGNORE INTO dr_budget_owners VALUES(?,?)", (company, first_owner))

    def billing_owner(self, company):
        row = self.db.execute("SELECT owner FROM dr_budget_owners WHERE company=?", (company,)).fetchone()
        if row is None:
            raise WorkflowError("Company billing owner has not been configured")
        return row[0]

    def set_company_cap(self, company, actor, amount_usd, reason):
        cap = units(amount_usd)
        with atomic(self.db):
            if self.billing_owner(company) != actor:
                raise WorkflowError("Only the billing owner may set the company limit")
            if cap > PILOT_CAP or not isinstance(reason, str) or not reason.strip():
                raise WorkflowError("Specify a reason and an amount within the pilot cap")
            self.db.execute(
                "INSERT INTO dr_company_budgets VALUES(?,?) ON CONFLICT(company) DO UPDATE SET cap=excluded.cap",
                (company, cap),
            )
            self.db.execute(
                "INSERT INTO dr_budget_changes(company,actor,cap,reason,changed_at) VALUES(?,?,?,?,?)",
                (company, actor, cap, reason, int(time.time())),
            )
        return dollars(cap)

    def _run(self, company, project, run_id):
        run = self.db.execute(
            "SELECT * FROM dr_runs WHERE company=? AND project=? AND id=?",
            (company, project, run_id),
        ).fetchone()
        if run is None and run_id.startswith("chat/"):
            run = self.db.execute(
                "SELECT * FROM dr_chat_turns WHERE company=? AND project=? AND id=?",
                (company, project, run_id),
            ).fetchone()
        if run is None:
            raise WorkflowError("Run not found")
        return run

    def _totals(self, condition="", args=()):
        row = self.db.execute(
            """SELECT COALESCE(SUM(CASE WHEN state='reserved' THEN maximum ELSE 0 END),0),
                      COALESCE(SUM(CASE WHEN state='settled' THEN estimate ELSE 0 END),0)
                 FROM dr_calls """
            + condition,
            args,
        ).fetchone()
        return tuple(row)

    def _statements(self, company=None, project=None):
        fields = [("s.company", company), ("s.project", project)]
        selected = [(column, value) for column, value in fields if value is not None]
        where = (" WHERE " + " AND ".join(column + "=?" for column, _ in selected)) if selected else ""
        query = (
            """SELECT s.*, COALESCE((SELECT SUM(c.estimate) FROM dr_calls c
                  WHERE c.company=s.company AND c.project=s.project AND c.provider=s.provider
                  AND c.provider_project=s.provider_project AND c.state='settled'
                  AND c.created_at>=s.start_utc AND c.created_at<s.end_utc),0) AS period_estimate
                  FROM dr_statements s"""
            + where
            + " ORDER BY start_utc,provider"
        )
        return list(self.db.execute(query, tuple(value for _, value in selected)))

    def _additional_billed(self, company=None):
        # Withhold unexplained positive billed differences. A provider discount
        # does not expand the run author's original cost authorization.
        return sum(max(0, row["billed"] - row["period_estimate"]) for row in self._statements(company))

    def _company_cap(self, company):
        row = self.db.execute("SELECT cap FROM dr_company_budgets WHERE company=?", (company,)).fetchone()
        return row[0] if row else PILOT_CAP

    def budget(self, company, project, run_id=None):
        cap = self._company_cap(company)
        if run_id:
            run_limit = self._run(company, project, run_id)["run_limit"]
            reserved, estimate = self._totals("WHERE run_id=?", (run_id,))
        else:
            run_limit = cap
            reserved, estimate = self._totals("WHERE company=? AND project=?", (company, project))
        company_headroom = (
            cap - sum(self._totals("WHERE company=?", (company,))) - self._additional_billed(company)
        )
        global_headroom = PILOT_CAP - sum(self._totals()) - self._additional_billed()
        summary = {
            "currency": "USD",
            "limit_usd": dollars(run_limit),
            "company_limit_usd": dollars(cap),
            "global_cap_usd": dollars(PILOT_CAP),
            "reserved_usd": dollars(reserved),
            "estimated_usd": dollars(estimate),
            "available_usd": dollars(
                max(0, min(run_limit - reserved - estimate, company_headroom, global_headroom))
            ),
        }

        if not run_id:
            statements = self._statements(company, project)
            summary["statements"] = [
                {
                    "provider": row["provider"],
                    "provider_project": row["provider_project"],
                    "start_utc": row["start_utc"],
                    "end_utc": row["end_utc"],
                    "currency": row["currency"],
                    "estimated_usd": dollars(row["period_estimate"]),
                    "billed_usd": dollars(row["billed"]),
                    "difference_usd": dollars(row["billed"] - row["period_estimate"]),
                }
                for row in statements
            ]
            summary["reconciled_usd"] = (
                dollars(sum(row["billed"] for row in statements)) if statements else None
            )
            summary["unattributed_usd"] = (
                dollars(sum(max(0, row["billed"] - row["period_estimate"]) for row in statements))
                if statements
                else None
            )
            summary["receipts"] = [
                self._describe_call(row)
                for row in self.db.execute(
                    "SELECT * FROM dr_calls WHERE company=? AND project=? ORDER BY created_at DESC,rowid DESC LIMIT 100",
                    (company, project),
                )
            ]
        return summary

    def reserve(
        self, company, project, run_id, agent, request_key, provider, model, max_usd, provider_project=None
    ):
        amount = units(max_usd)
        if (
            not all(isinstance(x, str) and x.strip() for x in (agent, request_key, provider, model))
            or not amount
        ):
            raise BudgetError("Paid calls need identifiers, a model and a positive maximum cost")
        with atomic(self.db):
            if paused(self.db):
                raise BudgetError("This restore requires provider reconciliation before paid dispatch")
            run = self._run(company, project, run_id)
            existing = self.db.execute(
                "SELECT agent,provider,requested_model,maximum,state,provider_project FROM dr_calls WHERE run_id=? AND request_key=?",
                (run_id, request_key),
            ).fetchone()
            if existing:
                if (
                    tuple(existing)[:4] != (agent, provider, model, amount)
                    or existing["provider_project"] != provider_project
                ):
                    raise WorkflowError("Call key already names a different request")
                if existing["state"] != "released":
                    return False
            if run["status"] not in ("queued", "working"):
                raise BudgetError("This run cannot dispatch paid work in its current state")
            limits = (
                ("pilot", PILOT_CAP, "", ()),
                ("company", self._company_cap(company), "WHERE company=?", (company,)),
                ("run", run["run_limit"], "WHERE run_id=?", (run_id,)),
            )
            for name, cap, where, params in limits:
                delta = (
                    0 if name == "run" else self._additional_billed(company if name == "company" else None)
                )
                excess = amount + sum(self._totals(where, params)) + delta - cap
                if excess > 0:
                    raise BudgetError(
                        f"The requested call exceeds the {name} budget", name, dollars(excess)
                    )
            if existing:
                self.db.execute(
                    "UPDATE dr_calls SET state='reserved',created_at=? WHERE run_id=? AND request_key=?",
                    (int(time.time()), run_id, request_key),
                )
                return True
            self.db.execute(
                """INSERT INTO dr_calls(run_id,request_key,company,project,agent,provider,requested_model,maximum,provider_project,state,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?,'reserved',?)""",
                (
                    run_id,
                    request_key,
                    company,
                    project,
                    agent,
                    provider,
                    model,
                    amount,
                    provider_project,
                    int(time.time()),
                ),
            )
            return True

    def _call(self, company, project, run_id, request_key):
        row = self.db.execute(
            "SELECT * FROM dr_calls WHERE company=? AND project=? AND run_id=? AND request_key=?",
            (company, project, run_id, request_key),
        ).fetchone()
        if row is None:
            raise WorkflowError("Call reservation not found")
        return row

    def settle(
        self,
        company,
        project,
        run_id,
        request_key,
        receipt_id,
        actual_model,
        input_tokens,
        cached_tokens,
        output_tokens,
        estimated_usd,
    ):
        usage_estimate(input_tokens, cached_tokens, output_tokens, 0, 0, 0)
        amount = units(estimated_usd)
        if not receipt_id or not actual_model:
            raise WorkflowError("The provider receipt and actual model are required")
        details = (receipt_id, actual_model, input_tokens, cached_tokens, output_tokens, amount)
        with atomic(self.db):
            call = self._call(company, project, run_id, request_key)
            if call["state"] == "settled":
                keys = (
                    "receipt_id",
                    "actual_model",
                    "input_tokens",
                    "cached_tokens",
                    "output_tokens",
                    "estimate",
                )
                if tuple(call[k] for k in keys) != details:
                    raise WorkflowError("Previously settled receipt has different usage")
                return False
            if call["state"] != "reserved":
                raise WorkflowError("The reservation has already been released")
            try:
                self.db.execute(
                    """UPDATE dr_calls SET state='settled',receipt_id=?,actual_model=?,input_tokens=?,
                       cached_tokens=?,output_tokens=?,estimate=?,settled_at=? WHERE run_id=? AND request_key=?""",
                    (*details, int(time.time()), run_id, request_key),
                )
            except sqlite3.IntegrityError as exc:
                raise WorkflowError("The receipt already belongs to another call") from exc
            return True

    def release(self, company, project, run_id, request_key):
        """Release only after the adapter confirms no request was charged."""
        with atomic(self.db):
            call = self._call(company, project, run_id, request_key)
            if call["state"] == "settled":
                raise WorkflowError("A confirmed usage receipt cannot be released")
            return bool(
                self.db.execute(
                    "UPDATE dr_calls SET state='released' WHERE run_id=? AND request_key=? AND state='reserved'",
                    (run_id, request_key),
                ).rowcount
            )

    @staticmethod
    def _describe_call(row):
        data = dict(row)
        data["max_usd"] = dollars(data.pop("maximum"))
        estimate = data.pop("estimate")
        data["estimated_usd"] = dollars(estimate) if estimate is not None else None
        if data["input_tokens"] is not None:
            data["uncached_input_tokens"] = data["input_tokens"] - data["cached_tokens"]
        return data

    def calls(self, company, project, run_id):
        self._run(company, project, run_id)
        return [
            self._describe_call(row)
            for row in self.db.execute(
                "SELECT * FROM dr_calls WHERE run_id=? ORDER BY created_at,rowid", (run_id,)
            )
        ]

    def reconcile(
        self, company, project, provider, provider_project, start_utc, end_utc, billed_usd, actor
    ):
        """For a project scoped to one provider billing project; periods are half-open UTC."""
        if (
            type(start_utc) is not int
            or type(end_utc) is not int
            or start_utc >= end_utc
            or not provider_project
        ):
            raise WorkflowError("Specify provider project and UTC start/end")
        with atomic(self.db):
            if self.billing_owner(company) != actor:
                raise WorkflowError("Only the company billing owner may reconcile a bill")
            amount = units(billed_usd)
            other = self.db.execute(
                """SELECT 1 FROM dr_statements WHERE provider=? AND provider_project=? AND
                start_utc<? AND end_utc>? AND NOT (company=? AND project=? AND start_utc=? AND end_utc=?) LIMIT 1""",
                (provider, provider_project, end_utc, start_utc, company, project, start_utc, end_utc),
            ).fetchone()
            if other:
                raise WorkflowError(
                    "This provider project already has an overlapping reconciliation period"
                )
            self.db.execute(
                """INSERT INTO dr_statements VALUES(?,?,?,?,?,?,?,'USD',?)
                   ON CONFLICT(company,project,provider,provider_project,start_utc,end_utc,currency)
                   DO UPDATE SET billed=excluded.billed,actor=excluded.actor""",
                (company, project, provider, provider_project, start_utc, end_utc, amount, actor),
            )
            estimate = self._totals(
                "WHERE company=? AND project=? AND provider=? AND provider_project=? AND created_at>=? AND created_at<?",
                (company, project, provider, provider_project, start_utc, end_utc),
            )[1]
        return {
            "currency": "USD",
            "timezone": "UTC",
            "provider_project": provider_project,
            "estimated_usd": dollars(estimate),
            "billed_usd": dollars(amount),
            "difference_usd": dollars(amount - estimate),
        }
