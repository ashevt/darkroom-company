"""Project-local department templates, role delegations and immutable evaluations."""

import hashlib
import json
import time
import uuid

from .knowledge import identifier, short_text
from .ledger import PILOT_CAP, atomic, units

BUILTIN_TOOLS = frozenset({"read_project", "write_draft", "submit_review", "propose_role"})
DEFAULT_MODEL = "gpt-4.1-mini-2025-04-14"
MARKETING = (
    (
        "Research Editor",
        "Find customer questions in approved project material.",
        "Read the product guide and released revision. List the three questions best supported by project sources. Cite each source and label gaps.",
        "Reviewer can reproduce each citation and its relevance to the release.",
    ),
    (
        "Release Writer",
        "Prepare a founder-reviewable announcement.",
        "Use accepted product behavior. Draft one short announcement with citations. Keep unverified claims in a separate list. Submit the draft for review inside the project.",
        "Reviewer can open the released revision, confirm the claims and edit the draft.",
    ),
)
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS growth_departments(id TEXT PRIMARY KEY, company TEXT, project TEXT,
       template TEXT, request_key TEXT, owner TEXT, UNIQUE(company,project,request_key), UNIQUE(company,project,template))""",
    """CREATE TABLE IF NOT EXISTS growth_role_budgets(id TEXT PRIMARY KEY, role TEXT, old_cap INTEGER,
       new_cap INTEGER, actor TEXT, created REAL)""",
    """CREATE TABLE IF NOT EXISTS growth_delegations(company TEXT, project TEXT, builder TEXT, owner TEXT,
       tools TEXT, cap INTEGER, PRIMARY KEY(company,project,builder))""",
    """CREATE TABLE IF NOT EXISTS growth_proposals(id TEXT PRIMARY KEY, company TEXT, project TEXT,
       request_key TEXT, builder TEXT, owner TEXT, definition TEXT, status TEXT, role_id TEXT,
       requested_tools TEXT, additional_budget INTEGER, UNIQUE(company, project,builder,request_key))""",
    """CREATE TABLE IF NOT EXISTS growth_roles(id TEXT PRIMARY KEY, company TEXT, project TEXT, department TEXT,
       name TEXT, definition TEXT, active_version TEXT, activated_by TEXT, created REAL)""",
    """CREATE TABLE IF NOT EXISTS growth_versions(role TEXT, version TEXT, instructions TEXT, model TEXT,
       created_by TEXT, created REAL, PRIMARY KEY(role,version))""",
    """CREATE TABLE IF NOT EXISTS growth_evals(id TEXT PRIMARY KEY, role TEXT, version TEXT, model TEXT,
       fixture TEXT, expected TEXT, observed TEXT, passed INTEGER, actor TEXT, created REAL,
       UNIQUE(role,version,fixture,expected,observed))""",
    """CREATE TABLE IF NOT EXISTS growth_selections(id TEXT PRIMARY KEY, role TEXT, previous TEXT,
       selected TEXT, actor TEXT, created REAL)""",
)


class CatalogError(ValueError):
    pass


def uid():
    return str(uuid.uuid4())


def serialize(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def validate_tools(tools):
    if not isinstance(tools, (tuple, list, set, frozenset)) or len(tools) > 30:
        raise CatalogError("Choose up to 30 named tools.")
    return sorted({identifier(value) for value in tools})


def cap(amount):
    limit = units(amount)
    if limit > PILOT_CAP:
        raise CatalogError("Role cap exceeds the factory's current ceiling.")
    return limit


def validate_definition(fields):
    if not isinstance(fields, dict):
        raise CatalogError("A role definition is required.")
    return {
        "name": short_text(fields.get("name"), 80, "role name"),
        "purpose": short_text(fields.get("purpose"), 450, "role purpose"),
        "instructions": short_text(fields.get("instructions"), 6000, "role instructions"),
        "model": identifier(fields.get("model")),
        "tools": validate_tools(fields.get("tools", [])),
        "budget_micros": cap(fields.get("cap_usd")),
        "reviewer_id": identifier(fields.get("reviewer_id")),
        "handoff": short_text(fields.get("handoff"), 900, "handoff check"),
    }


class Catalog:
    def __init__(self, db, company, project):
        self.db = db
        self.company, self.project = identifier(company), identifier(project)
        self.scope = (self.company, self.project)
        for statement in SCHEMA:
            db.execute(statement)

    def _role(self, role):
        found = self.db.execute(
            "SELECT * FROM growth_roles WHERE company=? AND project=? AND id=?", (*self.scope, role)
        ).fetchone()
        if not found:
            raise FileNotFoundError("Role not found in project.")
        return found

    def _version(self, role, version):
        row = self.db.execute(
            "SELECT * FROM growth_versions WHERE role=? AND version=?", (role, version)
        ).fetchone()
        if not row:
            raise FileNotFoundError("Role version not found.")
        return row

    def _store_version(self, role, instructions, model, actor):
        revision = hashlib.sha256(serialize([instructions, model]).encode()).hexdigest()
        self.db.execute(
            "INSERT OR IGNORE INTO growth_versions VALUES(?,?,?,?,?,?)",
            (role, revision, instructions, model, actor, time.time()),
        )
        return revision

    def _activate(self, definition, actor, department=None):
        rid = uid()
        version = self._store_version(rid, definition["instructions"], definition["model"], actor)
        public = dict(definition)
        del public["instructions"]
        self.db.execute(
            "INSERT INTO growth_roles VALUES(?,?,?,?,?,?,?,?,?)",
            (
                rid,
                *self.scope,
                department,
                definition["name"],
                serialize(public),
                version,
                actor,
                time.time(),
            ),
        )
        return rid

    def _describe(self, row):
        d = json.loads(row["definition"])
        v = self._version(row["id"], row["active_version"])
        return {
            "id": row["id"],
            "name": row["name"],
            "role": row["name"],
            "purpose": d["purpose"],
            "department_id": row["department"],
            "instruction_version": v["version"],
            "model": v["model"],
            "instructions": f"/api/projects/{self.project}/roles/{row['id']}/versions/{v['version']}",
            "budget_micros": d["budget_micros"],
            "reviewer_id": d["reviewer_id"],
            "permitted_tools": d["tools"],
            "check": d["handoff"],
        }

    def roster(self):
        rows = self.db.execute(
            "SELECT * FROM growth_roles WHERE company=? AND project=? ORDER BY created,id", self.scope
        )
        return [self._describe(r) for r in rows]

    def departments(self):
        roles = self.roster()
        rows = self.db.execute(
            "SELECT * FROM growth_departments WHERE company=? AND project=? ORDER BY template",
            self.scope,
        )
        return [
            {
                "id": r["id"],
                "name": r["template"].capitalize(),
                "owner": r["owner"],
                "roles": [role for role in roles if role["department_id"] == r["id"]],
            }
            for r in rows
        ]

    def install(self, template, request_key, owner, reviewer_id, cap_usd=0):
        cap(cap_usd)
        if template != "marketing":
            raise CatalogError("Unknown department template.")
        request_key, reviewer_id = identifier(request_key), identifier(reviewer_id)
        with atomic(self.db):
            existing = self.db.execute(
                "SELECT * FROM growth_departments WHERE company=? AND project=? AND (request_key=? OR template=?)",
                (*self.scope, request_key, template),
            ).fetchone()
            if existing:
                dept = existing["id"]
            else:
                dept = uid()
                self.db.execute(
                    "INSERT INTO growth_departments VALUES(?,?,?,?,?,?)",
                    (dept, *self.scope, template, request_key, owner),
                )
                for name, purpose, instructions, handoff in MARKETING:
                    self._activate(
                        validate_definition(
                            {
                                "name": name,
                                "purpose": purpose,
                                "instructions": instructions,
                                "model": DEFAULT_MODEL,
                                "tools": ["read_project", "write_draft", "submit_review"],
                                "cap_usd": cap_usd,
                                "reviewer_id": reviewer_id,
                                "handoff": handoff,
                            }
                        ),
                        owner,
                        dept,
                    )
        return next(d for d in self.departments() if d["id"] == dept)

    def role_budget(self, role, owner, cap_usd):
        limit=cap(cap_usd)
        with atomic(self.db):
            row=self._role(role)
            definition=json.loads(row["definition"])
            old=definition["budget_micros"]
            if old!=limit:
                definition["budget_micros"]=limit
                self.db.execute("UPDATE growth_roles SET definition=? WHERE id=? AND company=? AND project=?",
                                (serialize(definition),role,*self.scope))
                self.db.execute("INSERT INTO growth_role_budgets VALUES(?,?,?,?,?,?)",
                                (uid(),role,old,limit,owner,time.time()))
        return self._describe(self._role(role))

    def delegate(self, builder, owner, tools, cap_usd):
        builder = identifier(builder)
        tools = validate_tools(tools)
        if not set(tools) <= BUILTIN_TOOLS:
            raise CatalogError("The delegation contains an unbound project tool.")
        limit = cap(cap_usd)
        with atomic(self.db):
            self.db.execute(
                """INSERT INTO growth_delegations VALUES(?,?,?,?,?,?)
                ON CONFLICT(company,project,builder) DO UPDATE SET owner=excluded.owner,tools=excluded.tools,cap=excluded.cap""",
                (*self.scope, builder, owner, serialize(tools), limit),
            )
        return {"builder": builder, "owner": owner, "tools": tools, "budget_micros": limit}

    def _proposal(self, row):
        return {
            "id": row["id"],
            "builder": row["builder"],
            "owner": row["owner"],
            "status": row["status"],
            "role_id": row["role_id"],
            "role": json.loads(row["definition"]),
            "requested_tools": json.loads(row["requested_tools"]),
            "additional_budget_micros": row["additional_budget"],
        }

    def proposals(self):
        rows = self.db.execute(
            "SELECT * FROM growth_proposals WHERE company=? AND project=? ORDER BY rowid DESC",
            self.scope,
        )
        return [self._proposal(r) for r in rows]

    def propose(self, builder, request_key, fields, owner):
        request_key = identifier(request_key)
        definition = validate_definition(fields)
        with atomic(self.db):
            existing = self.db.execute(
                "SELECT * FROM growth_proposals WHERE company=? AND project=? AND builder=? AND request_key=?",
                (*self.scope, builder, request_key),
            ).fetchone()
            if existing:
                if serialize(definition) != existing["definition"]:
                    raise CatalogError("This request already identifies a different role.")
                return self._proposal(existing)
            delegation = self.db.execute(
                "SELECT * FROM growth_delegations WHERE company=? AND project=? AND builder=?",
                (*self.scope, builder),
            ).fetchone()
            if not delegation and builder != owner:
                raise PermissionError("A project owner must delegate role proposals first.")
            owner = delegation["owner"] if delegation else owner
            grants = set(json.loads(delegation["tools"])) if delegation else set(BUILTIN_TOOLS)
            missing = sorted(set(definition["tools"]) - grants)
            spent = sum(
                json.loads(r["definition"])["budget_micros"]
                for r in self.db.execute(
                    "SELECT definition FROM growth_proposals WHERE company=? AND project=? AND builder=? AND status='active'",
                    (*self.scope, builder),
                )
            )
            headroom = max(0, delegation["cap"] - spent) if delegation else 0
            over = max(0, definition["budget_micros"] - headroom)
            active = bool(delegation) and not missing and not over
            rid = self._activate(definition, builder) if active else None
            pid = uid()
            self.db.execute(
                "INSERT INTO growth_proposals VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    pid,
                    *self.scope,
                    request_key,
                    builder,
                    owner,
                    serialize(definition),
                    "active" if active else "awaiting_owner",
                    rid,
                    serialize(missing),
                    over,
                ),
            )
            return self._proposal(
                self.db.execute("SELECT * FROM growth_proposals WHERE id=?", (pid,)).fetchone()
            )

    def resolve(self, proposal, actor, answer, bound_tools=BUILTIN_TOOLS):
        if answer not in ("approve", "decline"):
            raise CatalogError("Choose approve or decline.")
        with atomic(self.db):
            row = self.db.execute(
                "SELECT * FROM growth_proposals WHERE id=? AND company=? AND project=?",
                (proposal, *self.scope),
            ).fetchone()
            if not row:
                raise FileNotFoundError("Role proposal not found in project.")
            if row["owner"] != actor:
                raise PermissionError("Only the named owner can answer.")
            target = "active" if answer == "approve" else "declined"
            if row["status"] == target:
                return self._proposal(row)
            if row["status"] != "awaiting_owner":
                raise CatalogError("This proposal has already been decided.")
            definition = json.loads(row["definition"])
            if answer == "approve" and not set(definition["tools"]) <= set(bound_tools):
                raise CatalogError("The project still lacks a requested tool grant.")
            rid = self._activate(definition, actor) if answer == "approve" else None
            self.db.execute(
                "UPDATE growth_proposals SET role_id=?,status=? WHERE id=?", (rid, target, proposal)
            )
            return self._proposal(
                self.db.execute("SELECT * FROM growth_proposals WHERE id=?", (proposal,)).fetchone()
            )

    def version(self, role, version):
        self._role(role)
        return dict(self._version(role, version))

    def revise(self, role, instructions, actor, model=None):
        with atomic(self.db):
            row = self._role(role)
            active = self._version(role, row["active_version"])
            return self._store_version(
                role,
                short_text(instructions, 6000, "role instructions"),
                identifier(model or active["model"]),
                actor,
            )

    def evaluate(self, role, version, fixture, expected, observed, actor):
        self._role(role)
        v = self._version(role, version)
        values = (
            role,
            version,
            short_text(fixture, 500, "synthetic reference"),
            short_text(expected, 1500, "expected outcome"),
            short_text(observed, 1500, "observed outcome"),
        )
        with atomic(self.db):
            self.db.execute(
                "INSERT OR IGNORE INTO growth_evals VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    uid(),
                    role,
                    version,
                    v["model"],
                    *values[2:],
                    int(values[3] == values[4]),
                    actor,
                    time.time(),
                ),
            )
            return dict(
                self.db.execute(
                    """SELECT * FROM growth_evals WHERE role=? AND version=? AND fixture=?
                AND expected=? AND observed=?""",
                    values,
                ).fetchone()
            )

    def evaluations(self, role):
        self._role(role)
        return [
            dict(r)
            for r in self.db.execute("SELECT * FROM growth_evals WHERE role=? ORDER BY created", (role,))
        ]

    def select_version(self, role, version, actor):
        with atomic(self.db):
            row = self._role(role)
            self._version(role, version)
            latest = {}
            for evidence in self.evaluations(role):
                if evidence["version"] == version:
                    latest[evidence["fixture"]] = evidence["passed"]
            if not latest or not all(latest.values()):
                raise CatalogError(
                    "This instruction version needs passing evidence on its synthetic reference cases."
                )
            if row["active_version"] != version:
                self.db.execute("UPDATE growth_roles SET active_version=? WHERE id=?", (version, role))
                self.db.execute(
                    "INSERT INTO growth_selections VALUES(?,?,?,?,?,?)",
                    (uid(), role, row["active_version"], version, actor, time.time()),
                )
        return self._describe(self._role(role))


def growth_roster(db, company, project):
    return Catalog(db, company, project).roster()
