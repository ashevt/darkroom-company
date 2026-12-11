"""Durable, project-scoped supervisor operations. Callers authorize company/project first."""

import hashlib
import json
import os
import re
import time
import uuid
from pathlib import Path

from . import dedicated_worker, product_database, recovery
from .local_product_git import LocalProductGit
from .product_providers import GitHub, ProvisionError, Vercel, marker, product_file

ROOT = Path(__file__).resolve().parents[1]
SHA = re.compile(r"[a-f0-9]{40}\Z")


def _digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()


class OperationInProgress(ProvisionError):
    pass


class Provisioner:
    def __init__(self, db, github=None, vercel=None, worker_provider=None):
        self.db = db
        self.github = github or GitHub()
        self.vercel = vercel or Vercel()
        self.worker_provider = worker_provider or dedicated_worker.DedicatedWorker()
        # Schema changes do not commit any pending caller work.
        for statement in (
            """CREATE TABLE IF NOT EXISTS provision_bindings(
               company TEXT NOT NULL, project TEXT NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL,
               PRIMARY KEY(company,project,kind))""",
            """CREATE TABLE IF NOT EXISTS provision_jobs(
               company TEXT NOT NULL, project TEXT NOT NULL, op TEXT NOT NULL, token TEXT NOT NULL,
               until_at INTEGER NOT NULL, result TEXT, PRIMARY KEY(company,project,op))""",
            """CREATE TABLE IF NOT EXISTS provision_store_claims(
               team TEXT NOT NULL, identity TEXT NOT NULL, company TEXT NOT NULL, project TEXT NOT NULL, environment TEXT NOT NULL,
               PRIMARY KEY(team,identity), UNIQUE(company,project,environment))""",
            """CREATE TABLE IF NOT EXISTS provision_commits(
               company TEXT NOT NULL, project TEXT NOT NULL, revision TEXT NOT NULL, files TEXT NOT NULL,
               PRIMARY KEY(company,project,revision))""",
            """CREATE TABLE IF NOT EXISTS provision_release_history(
               company TEXT NOT NULL, project TEXT NOT NULL, operation TEXT NOT NULL,
               occurred REAL NOT NULL, data TEXT NOT NULL, PRIMARY KEY(company,project,operation))""",
            """CREATE TABLE IF NOT EXISTS provision_releases(
               company TEXT NOT NULL, project TEXT NOT NULL, revision TEXT NOT NULL, target TEXT NOT NULL,
               deployment TEXT, attempted INTEGER NOT NULL, PRIMARY KEY(company,project,revision,target))""",
        ):
            db.execute(statement)

    def _require_active(self, company, project):
        if recovery.paused(self.db):
            raise ProvisionError(
                "Provider dispatch is paused while this recovery is reconciled."
            )
        if self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='projects'"
        ).fetchone():
            product = self.db.execute(
                "SELECT company,retired FROM projects WHERE id=?", (project,)
            ).fetchone()
            if product and (product[0] != company or product[1]):
                raise ProvisionError(
                    "The requested product is outside this active project.", code=403
                )

    def _git(self, company, project):
        pilot = os.environ.get("DARKROOM_LOCAL_GIT_PILOT")
        root = os.environ.get("DARKROOM_PRODUCT_REPO_ROOT")
        if pilot and pilot == f"{company}/{project}":
            if not root or not Path(root).is_absolute():
                raise ProvisionError(
                    "Configure an absolute private pilot Git directory."
                )
            return LocalProductGit(root, (company, project))
        return self.github

    def _bind(self, company, project, kind, data):
        with self.db:
            self.db.execute(
                "INSERT INTO provision_bindings VALUES(?,?,?,?) ON CONFLICT(company,project,kind) DO UPDATE SET data=excluded.data",
                (company, project, kind, json.dumps(data)),
            )
        return data

    def _bindings(self, company, project):
        return {
            k: json.loads(v)
            for k, v in self.db.execute(
                "SELECT kind,data FROM provision_bindings WHERE company=? AND project=?",
                (company, project),
            )
        }

    def _resource(self, company, project, key):
        res = self._bindings(company, project).get(key, {})
        if res.get("status") != "ready":
            raise ProvisionError(f"Project {key} has not passed its access check.")
        return res

    def _job(self, company, project, op, work):
        now, token = int(time.time()), uuid.uuid4().hex
        with self.db:
            result = self.db.execute(
                """INSERT INTO provision_jobs VALUES(?,?,?,?,?,NULL)
                   ON CONFLICT(company,project,op) DO UPDATE SET until_at=excluded.until_at, token=excluded.token
                   WHERE provision_jobs.result IS NULL AND provision_jobs.until_at<=?""",
                (company, project, op, token, now + 300, now),
            )
            if not result.rowcount:
                row = self.db.execute(
                    "SELECT result FROM provision_jobs WHERE company=? AND project=? AND op=?",
                    (company, project, op),
                ).fetchone()
                if row and row[0]:
                    return json.loads(row[0])
                raise OperationInProgress(
                    "This project operation is active. Retry to read its recorded outcome.",
                    code=409,
                )
        try:
            value = work()
        except BaseException:
            with self.db:
                self.db.execute(
                    "UPDATE provision_jobs SET until_at=0 WHERE company=? AND project=? AND op=? AND token=?",
                    (company, project, op, token),
                )
            raise
        with self.db:
            changed = self.db.execute(
                "UPDATE provision_jobs SET until_at=0,result=? WHERE company=? AND project=? AND op=? AND token=?",
                (json.dumps(value), company, project, op, token),
            )
            if not changed.rowcount:
                raise ProvisionError(
                    "Project operation lease expired; reconcile before continuing."
                )
        return value

    def _cache(self, company, project, revision, files):
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO provision_commits VALUES(?,?,?,?)",
                (company, project, revision, json.dumps(files)),
            )
        return {"revision": revision, "files": files}

    def _cached_files(self, company, project, revision):
        row = self.db.execute(
            "SELECT files FROM provision_commits WHERE company=? AND project=? AND revision=?",
            (company, project, revision),
        ).fetchone()
        return json.loads(row[0]) if row else None

    @staticmethod
    def _template():
        root = ROOT / "templates/product"
        files = {
            p.relative_to(root).as_posix(): p.read_text()
            for p in root.rglob("*")
            if p.is_file()
        }
        for p in (ROOT / "roles").glob("*.md"):
            files["roles/" + p.name] = p.read_text()
        return files

    def _seed(self, company, project, repo):
        files = self._template()
        op = "template-" + marker(company, project)

        def seed():
            head = self._git(company, project).head(repo, repo["default_branch"])
            if not head:
                raise ProvisionError(
                    "GitHub has not exposed the initial branch; retry setup.",
                    provider="GitHub",
                    code=503,
                )
            previous = self._git(company, project).read(repo, head)
            # Recover the existing seed when binding from another host or retrying after lost state.
            if "AGENTS.md" in previous and all(
                "roles/" + role + ".md" in previous
                for role in ("pm", "developer", "reviewer")
            ):
                self._cache(company, project, head, previous)
                return {"revision": head}
            if any(
                path in previous and previous[path] != text
                for path, text in files.items()
                if path != "README.md"
            ):
                raise ProvisionError(
                    "Existing repository has unrecognized project instructions."
                )
            delta = {
                path: text for path, text in files.items() if previous.get(path) != text
            }
            revision = self._git(company, project).change(
                repo,
                repo["default_branch"],
                head,
                delta,
                "Install Darkroom project template",
                op,
            )
            self._cache(company, project, revision, {**previous, **files})
            return {"revision": revision}

        return self._job(company, project, op, seed)

    def _attach_store(
        self, company, project, host, name, expected_id=None, environment="preview"
    ):
        # Acquire ownership before attaching credentials at the provider. The second
        # Vercel identity check catches a concurrent rename or delete/recreate.
        if hasattr(self.vercel, "resolve_store"):
            found = self.vercel.resolve_store(name)["id"]
            if expected_id and expected_id != found:
                raise ProvisionError(
                    "The selected store ID changed.", provider="Supabase"
                )
            expected_id = found
        identity = expected_id or name
        team = host.get("team", "")
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO provision_store_claims VALUES(?,?,?,?,?)",
                (team, identity, company, project, environment),
            )
            # A restored or upgraded database may already contain a verified binding
            # from before receipts reserved store IDs. Vercel store IDs are global.
            existing = self.db.execute(
                """SELECT 1 FROM provision_bindings
                   WHERE kind IN ('supabase','production_storage') AND json_extract(data,'$.id')=?
                   AND NOT (company=? AND project=? AND kind=?) LIMIT 1""",
                (
                    identity,
                    company,
                    project,
                    "supabase" if environment == "preview" else "production_storage",
                ),
            ).fetchone()
            holder = self.db.execute(
                "SELECT company,project,environment FROM provision_store_claims WHERE team=? AND identity=?",
                (team, identity),
            ).fetchone()
            if (
                existing
                or not holder
                or tuple(holder) != (company, project, environment)
            ):
                raise ProvisionError(
                    "This store or environment already belongs to a different binding.",
                    provider="Supabase",
                )
        if environment != "preview":
            return self.vercel.store(host, name, expected_id, environment=environment)
        if expected_id:
            return self.vercel.store(host, name, expected_id)
        return self.vercel.store(host, name)

    def provision(self, company, project):
        self._require_active(company, project)

        def repository():
            repo = self._git(company, project).repository(company, project)
            seed = self._seed(company, project, repo)
            return {**repo, "seed_revision": seed["revision"]}

        def hosting():
            return self.vercel.project(company, project)

        def database():
            try:
                stores = json.loads(os.environ.get("DARKROOM_SUPABASE_BINDINGS", "{}"))
            except ValueError:
                raise ProvisionError(
                    "Invalid Supabase binding configuration.", provider="Supabase"
                )
            if not isinstance(stores, dict) or any(
                not isinstance(v, dict) for v in stores.values()
            ):
                raise ProvisionError(
                    "Invalid Supabase binding configuration.", provider="Supabase"
                )
            name = stores.get(company, {}).get(project)
            if not name:
                try:
                    grant = (
                        json.loads(
                            os.environ.get("DARKROOM_SUPABASE_FREE_GRANTS", "{}")
                        )
                        .get(company, {})
                        .get(project)
                    )
                except (ValueError, AttributeError):
                    raise ProvisionError(
                        "Invalid project-specific free-store grants.",
                        provider="Supabase",
                    )
                if not isinstance(grant, dict):
                    raise ProvisionError(
                        "Bind a dedicated Supabase store or authorize a free store for this project.",
                        provider="Supabase",
                    )
                host = self._resource(company, project, "hosting")

                # Record the intent before POST. An ambiguous purchase requires explicit operator
                # reconciliation against Vercel instead of ever submitting a second creation.
                def create_store():
                    intent = self._bindings(company, project).get("store_creation", {})
                    if intent.get("status") == "requested":
                        raise ProvisionError(
                            "Reconcile the requested free store in Vercel and bind its name.",
                            provider="Supabase",
                        )
                    self._bind(
                        company,
                        project,
                        "store_creation",
                        {"status": "requested", "name": host["name"] + "-db"},
                    )
                    try:
                        return self.vercel.free_product_store(host, grant)
                    except ProvisionError as exc:
                        if 400 <= exc.code < 500 and exc.code != 408:
                            self._bind(
                                company,
                                project,
                                "store_creation",
                                {"status": "denied", "http": exc.code},
                            )
                        raise

                created = self._job(company, project, "create-free-store", create_store)
                info = self._attach_store(
                    company, project, host, created["name"], created["id"]
                )
                if info.get("status") != "available":
                    raise ProvisionError(
                        "The free store is still being provisioned.",
                        provider="Supabase",
                        code=503,
                    )
                self._bind(
                    company,
                    project,
                    "store_creation",
                    {"status": "ready", "id": created["id"], "plan": "free"},
                )
                return {**info, "provider_status": info["status"]}
            count = sum(
                1
                for products in stores.values()
                for configured in products.values()
                if configured == name
            )
            if count != 1:
                raise ProvisionError(
                    "A Supabase store cannot be shared across product bindings.",
                    provider="Supabase",
                )
            info = self._attach_store(
                company, project, self._resource(company, project, "hosting"), name
            )
            if info.get("status") != "available":
                raise ProvisionError(
                    "Supabase has not confirmed that its store is available.",
                    provider="Supabase",
                    code=503,
                )
            return {**info, "provider_status": info["status"]}

        static_projects = os.getenv("DARKROOM_STATIC_PREVIEW_PROJECTS", "").split()
        for kind, action in (
            ("repository", repository),
            ("hosting", hosting),
            ("supabase", database),
        ):
            if kind == "supabase" and f"{company}/{project}" in static_projects:
                existing = self._bindings(company, project).get(kind, {})
                if existing.get("status") != "ready":
                    self._bind(company, project, kind, {"status": "unused", "detail": "Static preview without product accounts or storage."})
                continue
            try:
                result = self._job(company, project, "bind-" + kind, action)
                self._bind(company, project, kind, {**result, "status": "ready"})
            except OperationInProgress:
                # Another supervisor owns this setup step. Its old binding can legitimately
                # still be visible; neither revalidate it nor dispatch dependent actions.
                observed = self.status(company, project)
                return {**observed, "setup_status": "pending"}
            except ProvisionError as exc:
                link = {
                    "repository": "https://github.com/settings/installations",
                    "hosting": "https://vercel.com/account",
                    "supabase": "https://vercel.com/dashboard/stores",
                }[kind]
                self._bind(
                    company,
                    project,
                    kind,
                    {
                        "status": "attention",
                        "detail": str(exc),
                        "provider": exc.provider,
                        "http": exc.code,
                        "action_url": link,
                    },
                )
        if (
            self._bindings(company, project).get("repository", {}).get("status")
            == "ready"
        ):
            self.check_roles(company, project)
        try:
            self.bind_worker(company, project)
        except ProvisionError as exc:
            self._bind(
                company,
                project,
                "worker_vm",
                {
                    "status": "attention",
                    "detail": str(exc),
                    "provider": exc.provider,
                    "http": exc.code,
                },
            )
        return self.status(company, project)

    def bind_worker(self, company, project):
        """The static runtime requires no VM. Reserve extra compute only under a project grant."""
        grant = dedicated_worker.grant_for(company, project)
        if not grant:
            return None
        self._require_active(company, project)

        def bind():
            vm = self.worker_provider.inventory(company, project, grant)
            if not vm and grant.get("included_create") is True:
                # Keep uncertain creation visible until the same tagged worker is found.
                intent = self._bindings(company, project).get("worker_vm_creation", {})
                if intent.get("status") != "requested":
                    self._bind(
                        company,
                        project,
                        "worker_vm_creation",
                        {
                            "status": "requested",
                            "name": dedicated_worker.scope_info(company, project)[0],
                        },
                    )
                    try:
                        self.worker_provider.create(company, project, grant)
                    except ProvisionError as exc:
                        if 400 <= exc.code < 500 and exc.code != 408:
                            self._bind(
                                company,
                                project,
                                "worker_vm_creation",
                                {"status": "denied", "http": exc.code},
                            )
                        raise
                vm = self.worker_provider.inventory(company, project, grant)
            if not vm:
                raise ProvisionError(
                    "The approved dedicated worker has not appeared in inventory.",
                    provider="exe.dev",
                    code=503,
                )
            return vm

        vm = self._job(company, project, "dedicated-worker", bind)
        return self._bind(
            company,
            project,
            "worker_vm",
            {
                **vm,
                "status": "ready",
                "detail": "Additional dedicated compute reservation. Static product delivery uses the project-scoped role runtime.",
            },
        )

    def release_worker(self, company, project):
        """Only an active retirement request may revoke compute; never delete persistent resources."""
        if recovery.paused(self.db):
            raise ProvisionError("Provider dispatch is paused during recovery.")
        row = self.db.execute(
            "SELECT retired FROM projects WHERE company=? AND id=?", (company, project)
        ).fetchone()
        if not row or not row[0]:
            raise ProvisionError(
                "Retire this project before releasing its worker.", code=403
            )
        data = self._bindings(company, project)
        runtime = data.get("worker_runtime", {})
        self._bind(
            company,
            project,
            "worker_runtime",
            {
                **runtime,
                "status": "released",
                "company_id": company,
                "project_id": project,
                "detail": "The supervisor excludes this retired project from new role executions. Shared control-plane compute is retained.",
            },
        )
        record = data.get("worker_vm", {})
        storage = data.get("supabase", {})
        info = {
            "database": {
                "id": storage.get("id"),
                "status": "retained",
                "may_incur_charges": bool(storage.get("id")),
            }
        }
        if not record:
            return self._bind(
                company,
                project,
                "retirement",
                {
                    **info,
                    "status": "ready",
                    "worker": {"provider": "factory", "status": "released"},
                    "detail": "Project runtime grant revoked. No dedicated provider VM was bound.",
                },
            )

        def pending(detail):
            return self._bind(
                company,
                project,
                "retirement",
                {
                    **info,
                    "status": "pending",
                    "worker": {
                        "provider": "exe.dev",
                        "id": record.get("id"),
                        "status": "awaiting_confirmation",
                        "may_incur_charges": True,
                    },
                    "detail": detail,
                },
            )

        grant = dedicated_worker.grant_for(company, project)
        if not grant:
            return pending(
                "Rebind the original dedicated worker grant to verify its current state."
            )
        try:
            vm = self.worker_provider.inventory(company, project, grant)
            if not vm or any(
                vm.get(k) != record.get(k)
                for k in ("scope", "id", "name", "tag", "account_digest")
            ):
                return pending(
                    "Provider did not confirm the original worker ID, owner and project scope."
                )
            if str(vm["power"]).lower() not in ("paused", "suspended", "stopped"):
                result = data.get("worker_pause_intent", {})
                if not result.get("requested"):
                    self._bind(
                        company,
                        project,
                        "worker_pause_intent",
                        {"requested": True, "id": record["id"]},
                    )
                    try:
                        self.worker_provider.pause(company, project, record, grant)
                    except ProvisionError as exc:
                        if 400 <= exc.code < 500 and exc.code != 408:
                            self._bind(
                                company,
                                project,
                                "worker_pause_intent",
                                {"requested": False, "http": exc.code},
                            )
                        raise
                vm = self.worker_provider.inventory(company, project, grant)
            if (
                not vm
                or any(
                    vm.get(k) != record.get(k)
                    for k in ("scope", "id", "name", "tag", "account_digest")
                )
                or str(vm["power"]).lower() not in ("paused", "suspended", "stopped")
            ):
                return pending(
                    "Provider has not yet confirmed that the dedicated worker stopped."
                )
            self._bind(
                company,
                project,
                "worker_vm",
                {**record, "status": "stopped", "power": vm["power"]},
            )
            return self._bind(
                company,
                project,
                "retirement",
                {
                    **info,
                    "status": "ready",
                    "worker": {
                        "id": record["id"],
                        "provider": "exe.dev",
                        "status": "stopped",
                        "power": vm["power"],
                        "persistent_disk_retained": True,
                    },
                    "detail": "Provider confirmed the dedicated worker is stopped. Its disk allocation is retained.",
                },
            )
        except ProvisionError as exc:
            return pending(str(exc))

    def check_roles(self, company, project):
        """Use the same project Git reader as the dispatched workers, bypassing snapshot cache."""
        self._require_active(company, project)
        repo = self._resource(company, project, "repository")
        git = self._git(company, project)
        reports = {}
        revision = None
        try:
            revision = git.head(repo, repo["default_branch"])
            if not revision or not SHA.fullmatch(revision):
                raise ProvisionError(
                    "The assigned repository has no readable default revision."
                )
            files = git.read(repo, revision)
            detail = "The assigned repository is readable."
        except ProvisionError as exc:
            files = {}
            detail = str(exc)
        from .workers import role_profile

        for role in ("PM", "Developer", "Reviewer"):
            profile = role_profile(role)
            paths = ["AGENTS.md", "roles/" + role.lower() + ".md"]
            missing = [path for path in paths if not files.get(path, "").strip()]
            reports[role] = {
                **profile,
                "status": "attention" if missing else profile["status"],
                "revision": revision,
                "instructions": paths[-1],
                "missing": missing,
            }
        from .browser_preflight import status as browser_status

        browser = browser_status()
        passed = all(r["status"] == "ready" for r in reports.values())
        self._bind(
            company,
            project,
            "worker_runtime",
            {
                "status": "ready" if passed else "attention",
                "id": "roles-" + marker(company, project),
                "company_id": company,
                "project_id": project,
                "profile": "scoped provider roles and a static frontend",
                "role_context": "project Git and project knowledge",
                "arbitrary_shell": False,
                "provider_credentials_in_product": False,
                "browser_image": browser["status"],
                "browser_verification": browser,
                "detail": "One project-scoped execution identity per role. General backend builds require another runtime profile.",
            },
        )
        return self._bind(
            company,
            project,
            "roles",
            {
                "status": "ready" if passed else "attention",
                "checks": reports,
                "detail": detail,
            },
        )

    def configure_product_data(self, company, project):
        """Owner-scoped, lazy schema install. A static-only product can run independently."""
        self._require_active(company, project)
        host = self._resource(company, project, "hosting")
        store = self._resource(company, project, "supabase")
        host = {**host, "store_id": store["id"]}
        try:
            public = self.vercel.public_product_config(host)
            ref = store.get("project_ref")
            if not ref:
                # Upgrade a pre-v1.1 binding, checking both the remote product and original store ID.
                store_info = self._attach_store(
                    company, project, host, store["name"], store["id"]
                )
                ref = store_info.get("project_ref")
                store = self._bind(
                    company, project, "supabase", {**store, "project_ref": ref}
                )
            product_database.checked_ref(ref, public.get("url", ""))
            auth = product_database.google_settings(ref, public)
            self._bind(
                company,
                project,
                "product_auth",
                dict(auth, status="enabled" if auth["enabled"] else "attention"),
            )
            grant = os.environ.get("SUPABASE_ACCESS_TOKEN")
            try:
                sql = product_database.install(
                    ref,
                    public["url"],
                    management_token=grant,
                    dsn=None if grant else self.vercel.product_database_url(host),
                )
            except ProvisionError as exc:
                if (
                    grant
                    or exc.code not in (409, 503)
                    or os.getenv("DARKROOM_SCHEMA_BUILD", "1") != "1"
                ):
                    raise
                sql = self._storage_build(company, project, host, ref)
            return self._bind(company, project, "product_storage", sql)
        except ProvisionError as exc:
            return self._bind(
                company,
                project,
                "product_storage",
                {
                    "status": "attention",
                    "detail": str(exc),
                    "provider": exc.provider,
                    "http": exc.code,
                    "action_url": "https://supabase.com/dashboard",
                },
            )

    def _storage_build(self, company, project, host, ref):
        """Run reviewed SQL within the integration's network. Keep all provider keys out of the request."""
        source = ROOT / "deploy/vercel/storage"
        files = {
            path.name: path.read_text()
            for path in source.iterdir()
            if path.name
            in {
                "install.mjs",
                "package.json",
                "package-lock.json",
                "supabase-root-2021.crt",
            }
        }
        files["storage.sql"] = product_database.SQL.read_text()
        files["verify.sql"] = product_database.VERIFY
        op = "schema-" + _digest([company, project, ref, files])
        contract = {
            "project_ref": ref,
            "schema_sha256": hashlib.sha256(files["storage.sql"].encode()).hexdigest(),
            "operation": op,
        }
        files["operation.json"] = json.dumps(contract)

        def submit():
            found = self.vercel.find_deployment(host, op, "preview")
            if found:
                return {"id": found["id"]}
            old = self._bindings(company, project).get("schema_build_intent", {})
            if old.get("operation") == op and old.get("status") == "submitted":
                raise ProvisionError(
                    "Awaiting a provider receipt for the existing schema build.",
                    provider="Vercel",
                )
            self._bind(
                company,
                project,
                "schema_build_intent",
                {"operation": op, "status": "submitted"},
            )
            try:
                created = self.vercel.schema_build(host, files, op)
            except ProvisionError as exc:
                if 400 <= exc.code < 500 and exc.code != 408:
                    self._bind(
                        company,
                        project,
                        "schema_build_intent",
                        {"operation": op, "status": "denied", "http": exc.code},
                    )
                raise
            return {"id": created["id"]}

        receipt = self._job(company, project, op, submit)
        build = self.vercel.deployment(receipt["id"])
        if (
            build.get("projectId") != host["id"]
            or build.get("target") not in ("staging", "preview")
            or build.get("meta", {}).get("darkroomOperation") != op
            or build.get("meta", {}).get("darkroomKind") != "storage-policy"
        ):
            raise ProvisionError("Schema deployment scope mismatch.", provider="Vercel")
        state = build.get("readyState")
        if state != "READY":
            status = "failed" if state in ("CANCELED", "ERROR") else "building"
            return {
                "status": status,
                "deployment_id": receipt["id"],
                "provider_state": state,
                "detail": "Check the dedicated project's storage-policy build.",
            }
        origin = build.get("url", "")
        if not re.fullmatch(r"[a-z0-9-]+\.vercel\.app", origin):
            raise ProvisionError(
                "Unrecognized storage receipt origin.", provider="Vercel"
            )
        from .product_providers import request

        observed = request(
            "Storage receipt", "https://" + origin + "/storage-receipt.json"
        )
        if observed != {**contract, "status": "ready", "bucket": "user-documents"}:
            raise ProvisionError(
                "The database build did not return its exact scoped proof.",
                provider="Supabase",
            )
        self._bind(
            company,
            project,
            "schema_build_intent",
            {"operation": op, "status": "confirmed", "deployment_id": receipt["id"]},
        )
        return {**observed, "deployment_id": receipt["id"]}

    def status(self, company, project):
        data = self._bindings(company, project)
        history = self.db.execute(
            "SELECT data FROM provision_release_history WHERE company=? AND project=? ORDER BY occurred DESC LIMIT 40",
            (company, project),
        ).fetchall()
        if history:
            data["release_history"] = {
                "status": "recorded",
                "entries": [json.loads(row[0]) for row in history],
            }
        setup = (
            "ready"
            if all(
                data.get(k, {}).get("status") == "ready"
                for k in ("repository", "hosting", "roles")
            )
            and (data.get("supabase", {}).get("status") == "ready" or (
                data.get("supabase", {}).get("status") == "unused" and
                f"{company}/{project}" in os.getenv("DARKROOM_STATIC_PREVIEW_PROJECTS", "").split()
            ))
            else "pending"
        )
        active_setup = self.db.execute(
            """SELECT 1 FROM provision_jobs WHERE company=? AND project=?
                  AND op IN ('bind-repository','bind-hosting','bind-supabase','dedicated-worker')
                  AND result IS NULL AND until_at>? LIMIT 1""",
            (company, project, int(time.time())),
        ).fetchone()
        if active_setup or data.get("worker_vm", {}).get("status") == "attention":
            setup = "pending"
        return {
            "company_id": company,
            "project_id": project,
            "setup_status": setup,
            "resources": data,
        }

    def snapshot(self, company, project, revision=None):
        repo = self._resource(company, project, "repository")
        if revision is None:
            revision = self._git(company, project).head(repo, repo["default_branch"])
        if not revision or not SHA.fullmatch(revision):
            raise ProvisionError("Invalid Git revision.")
        old = self._cached_files(company, project, revision)
        if old is not None:
            return {"revision": revision, "files": old}
        return self._cache(
            company, project, revision, self._git(company, project).read(repo, revision)
        )

    def submit(self, company, project, run_id, base_revision, files, summary):
        self._require_active(company, project)
        if (
            not isinstance(run_id, str)
            or not run_id
            or not isinstance(summary, str)
            or not summary.strip()
        ):
            raise ProvisionError("The change needs a run and an explanation.")
        if not isinstance(files, dict) or not files or len(files) > 120:
            raise ProvisionError("Provide a bounded set of project file changes.")
        for path, value in files.items():
            if (
                not product_file(path)
                or path.startswith(
                    ("roles/", "database/", "public/account/", "public/_darkroom/")
                )
                or path in ("AGENTS.md", "knowledge/AGENTS.md")
            ):
                raise ProvisionError(
                    "A change is outside Developer's writable project files."
                )
            if value is not None and (
                not isinstance(value, str) or len(value.encode()) > 350_000
            ):
                raise ProvisionError("A product file exceeds the text limit.")
        op = "commit-" + _digest([run_id, base_revision, files])

        def commit():
            repo = self._resource(company, project, "repository")
            previous = self.snapshot(company, project, base_revision)["files"]
            updated = {**previous, **files}
            updated = {
                key: value for key, value in updated.items() if value is not None
            }
            if sum(len(s.encode()) for s in updated.values()) > 2_000_000:
                raise ProvisionError("Product exceeds the text limit.")
            branch = "darkroom/" + _digest(run_id)[:24]
            revision = self._git(company, project).change(
                repo, branch, base_revision, files, summary, op
            )
            url = self._git(company, project).pr(repo, branch, summary)
            self._cache(company, project, revision, updated)
            return {
                "revision": revision,
                "branch": branch,
                "pr_url": url,
                "review_ref": url or f"git diff {base_revision}..{revision}",
                "base_revision": base_revision,
            }

        return self._job(company, project, op, commit)

    def _deployment(self, company, project, revision, target):
        self._require_active(company, project)
        if not SHA.fullmatch(revision or ""):
            raise ProvisionError("Invalid Git revision.")
        host = self._resource(company, project, "hosting")
        store = self._bindings(company, project).get("supabase", {})
        if store.get("status") == "ready":
            host = {**host, "store_id": store["id"]}
        source = self.snapshot(company, project, revision)
        if target == "production" and "public/account/account.js" in source["files"]:
            try:
                name = (
                    json.loads(
                        os.environ.get("DARKROOM_SUPABASE_PRODUCTION_BINDINGS", "{}")
                    )
                    .get(company, {})
                    .get(project)
                )
            except (ValueError, AttributeError):
                name = None
            if not isinstance(name, str) or not name or name == store.get("name"):
                raise ProvisionError(
                    "Authorize a dedicated production database before releasing a product with accounts.",
                    provider="Supabase",
                )
            if (
                source["files"].get("database/storage.sql")
                != product_database.SQL.read_text()
            ):
                raise ProvisionError(
                    "This revision needs a reviewed upgrade to the current storage contract.",
                    provider="Supabase",
                )
            production_store = self._attach_store(
                company, project, host, name, environment="production"
            )
            if production_store.get("status") != "available":
                raise ProvisionError(
                    "The dedicated production store is unavailable.",
                    provider="Supabase",
                )
            host = {
                **host,
                "store_id": production_store["id"],
                "store_environment": "production",
            }
            config = self.vercel.public_product_config(host)
            ref = product_database.checked_ref(
                production_store.get("project_ref"), config.get("url")
            )
            auth = product_database.google_settings(ref, config)
            if not auth["enabled"]:
                raise ProvisionError(
                    "Enable Google sign-in on the product's production store.",
                    provider="Supabase",
                )
            grant = os.environ.get("SUPABASE_ACCESS_TOKEN")
            schema = product_database.install(
                ref,
                config["url"],
                management_token=grant,
                dsn=None if grant else self.vercel.product_database_url(host),
            )
            self._bind(
                company,
                project,
                "production_storage",
                {**schema, "id": production_store["id"], "name": name},
            )
        op = _digest([company, project, revision, target])
        key = (company, project, revision, target)

        def dispatch():
            with self.db:
                self.db.execute(
                    "INSERT OR IGNORE INTO provision_releases VALUES(?,?,?,?,NULL,0)",
                    key,
                )
                row = self.db.execute(
                    "SELECT deployment,attempted FROM provision_releases WHERE company=? AND project=? AND revision=? AND target=?",
                    key,
                ).fetchone()
            if row[0]:
                provider = self.vercel.deployment(row[0])
            else:
                provider = self.vercel.find_deployment(host, op, target)
                if not provider and row[1]:
                    raise ProvisionError(
                        "The provider has not confirmed the previous deployment request; retry reconciliation.",
                        provider="Vercel",
                    )
                if not provider:
                    with self.db:
                        self.db.execute(
                            "UPDATE provision_releases SET attempted=1 WHERE company=? AND project=? AND revision=? AND target=?",
                            key,
                        )
                    try:
                        provider = self.vercel.create(
                            host, source["files"], revision, op, target
                        )
                    except ProvisionError as exc:
                        if 400 <= exc.code < 500 and exc.code != 408:
                            with self.db:
                                self.db.execute(
                                    "UPDATE provision_releases SET attempted=0 WHERE company=? AND project=? AND revision=? AND target=?",
                                    key,
                                )
                        raise
            identity = provider["id"]
            with self.db:
                self.db.execute(
                    "UPDATE provision_releases SET deployment=? WHERE company=? AND project=? AND revision=? AND target=?",
                    (identity, *key),
                )
            return {"deployment_id": identity}

        receipt = self._job(company, project, "deploy-" + op, dispatch)
        result = self._observe(host, revision, target, op, receipt["deployment_id"])
        return (
            self._bind(company, project, target, result)
            if target == "preview"
            else result
        )

    def _observe(self, host, revision, target, op, identity):
        deployment = self.vercel.deployment(identity)
        if (
            deployment.get("projectId") != host["id"]
            or deployment.get("meta", {}).get("darkroomOperation") != op
            or deployment.get("meta", {}).get("darkroomRevision") != revision
            or (deployment.get("target") or "preview")
            not in (("staging", "preview") if target == "preview" else ("production",))
        ):
            raise ProvisionError(
                "The deployment is not the requested project, revision and environment."
            )
        url = "https://" + deployment["url"]
        state = deployment.get("readyState") or deployment.get("state", "unknown")
        if state == "READY":
            status = self.vercel.probe(url, revision)
        elif state in ("ERROR", "CANCELED"):
            status = "failed"
        else:
            status = "building"
        return {
            "status": status,
            "url": url,
            "revision": revision,
            "project_id": host["id"],
            "deployment_id": identity,
            "environment": target,
        }

    def preview(self, company, project, revision):
        return self._deployment(company, project, revision, "preview")

    def verify(self, company, project, revision):
        host = self._resource(company, project, "hosting")
        row = self.db.execute(
            "SELECT deployment FROM provision_releases WHERE company=? AND project=? AND revision=? AND target='preview'",
            (company, project, revision),
        ).fetchone()
        if not row or not row[0]:
            raise ProvisionError("No preview receipt exists for that revision.")
        return self._observe(
            host,
            revision,
            "preview",
            _digest([company, project, revision, "preview"]),
            row[0],
        )

    def accept(self, company, project, revision):
        self._require_active(company, project)
        evidence = self.verify(company, project, revision)
        if evidence["status"] != "ready":
            raise ProvisionError("The preview did not serve the reviewed commit.")
        repo = self._resource(company, project, "repository")
        self._git(company, project).accept(repo, revision)
        return self._bind(company, project, "accepted", evidence)

    def _production_evidence(self, host, deploy):
        live = self.vercel.live_production(host)
        if live["deployment_id"] != deploy["deployment_id"]:
            raise ProvisionError(
                "The selected revision is awaiting the production traffic switch.",
                provider="Vercel",
                code=503,
            )
        for name in live["aliases"]:
            url = "https://" + name
            if self.vercel.probe(url, deploy["revision"]) == "ready":
                return {
                    **deploy,
                    "url": url,
                    "deployment_url": deploy["url"],
                    "status": "ready",
                }
        raise ProvisionError(
            "The stable production alias has not served the approved revision.",
            provider="Vercel",
            code=503,
        )

    def _record_release(
        self, company, project, operation, owner, previous, evidence, action, schema
    ):
        data = {
            **evidence,
            "release_owner": owner,
            "previous_revision": previous,
            "action": action,
            "schema": schema,
        }
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO provision_release_history VALUES(?,?,?,?,?)",
                (company, project, operation, time.time(), json.dumps(data)),
            )
        return self._bind(company, project, "production", data)

    def _schema(self, company, project, revision):
        files = self.snapshot(company, project, revision)["files"]
        if "public/account/account.js" not in files:
            return "static"
        current = self._bindings(company, project).get("production_storage", {})
        expected = hashlib.sha256(
            files.get("database/storage.sql", "").encode()
        ).hexdigest()
        if not current.get("schema_sha256") or current["schema_sha256"] != expected:
            raise ProvisionError(
                "The product cannot use the current production storage contract."
            )
        return expected

    def release(
        self, company, project, revision, *, authorized_revision, release_owner
    ):
        """The HTTP layer derives release authority from a persisted owner decision."""
        self._require_active(company, project)
        if not release_owner or authorized_revision != revision:
            raise ProvisionError(
                "An owner decision is required for this revision.", code=403
            )
        data = self._bindings(company, project)
        if data.get("accepted", {}).get("revision") != revision:
            raise ProvisionError(
                "The requested revision has no current product acceptance."
            )
        host = self._resource(company, project, "hosting")
        previous = data.get("production", {}).get("revision")
        deploy = self._deployment(company, project, revision, "production")
        if deploy["status"] != "ready":
            return deploy
        schema = self._schema(company, project, revision)
        if (
            self.vercel.live_production(host)["deployment_id"]
            != deploy["deployment_id"]
        ):
            # A previously published revision can be promoted again without a new deployment.
            self.vercel.move_production(host, deploy["deployment_id"], rollback=False)
        evidence = self._production_evidence(host, deploy)
        if previous == revision:
            return (
                data["production"]
                if data["production"].get("deployment_id") == deploy["deployment_id"]
                else evidence
            )
        operation = "release-" + _digest([previous, revision, release_owner])
        return self._record_release(
            company,
            project,
            operation,
            release_owner,
            previous,
            evidence,
            "release",
            schema,
        )

    def restore_release(
        self,
        company,
        project,
        revision,
        *,
        authorized_revision,
        release_owner,
        request_id,
    ):
        """Roll back to this project's previously verified compatible production revision."""
        self._require_active(company, project)
        if (
            not release_owner
            or revision != authorized_revision
            or not SHA.fullmatch(revision or "")
            or not isinstance(request_id, str)
            or not request_id
        ):
            raise ProvisionError(
                "A revision-specific owner restoration decision is required.", code=403
            )
        operation = "restore-" + _digest(request_id)

        def restore():
            history = self.db.execute(
                "SELECT data FROM provision_release_history WHERE company=? AND project=? ORDER BY occurred DESC",
                (company, project),
            ).fetchall()
            previous = (
                self._bindings(company, project).get("production", {}).get("revision")
            )
            records = (json.loads(row[0]) for row in history)
            selected = next(
                (row for row in records if row["revision"] == revision), None
            )
            if not selected:
                raise ProvisionError(
                    "No verified production receipt exists for that revision."
                )
            schema = self._schema(company, project, revision)
            if selected["schema"] != schema:
                raise ProvisionError("Incompatible production schema.")
            host = self._resource(company, project, "hosting")
            deploy = self._observe(
                host,
                revision,
                "production",
                _digest([company, project, revision, "production"]),
                selected["deployment_id"],
            )
            if deploy["status"] != "ready":
                raise ProvisionError(
                    "The previously verified deployment is unavailable."
                )
            if (
                self.vercel.live_production(host)["deployment_id"]
                != deploy["deployment_id"]
            ):
                self.vercel.move_production(
                    host, deploy["deployment_id"], rollback=True
                )
            evidence = self._production_evidence(host, deploy)
            return self._record_release(
                company,
                project,
                operation,
                release_owner,
                previous,
                evidence,
                "restore",
                schema,
            )

        result = self._job(company, project, operation, restore)
        if result["revision"] != revision or result["release_owner"] != release_owner:
            raise ProvisionError(
                "Restoration request key already belongs to another owner or revision."
            )
        return result
