"""Exercise real provisioner and revision checks against deterministic provider responses."""

from unittest.mock import patch

from factory.product_providers import ProvisionError, Vercel
from factory.provision import Provisioner

from . import given, then, when


class Hosting:
    def __init__(self):
        self.result = None
        self.calls = 0
        self.served = "first"
        self.lose = False

    def deployment(self, identity):
        assert self.result["id"] == identity
        return self.result

    def find_deployment(self, project, op, target):
        if self.result:
            assert (
                self.result["meta"]["darkroomOperation"] == op and self.result["projectId"] == project["id"]
            )
        return self.result

    def create(self, host, files, revision, op, target):
        self.calls += 1
        self.result = {
            "id": "deployment-D",
            "target": "staging",
            "readyState": "READY",
            "projectId": host["id"],
            "meta": {"darkroomRevision": revision, "darkroomOperation": op},
            "url": "offline.vercel.app",
        }
        if self.lose:
            self.lose = False
            raise ProvisionError("Provider reply lost", code=503)
        return self.result

    def probe(self, url, revision):
        def transport(provider, location):
            assert location == "https://offline.vercel.app/.well-known/darkroom-revision.json"
            if self.served == "unreachable":
                raise ProvisionError("Fixture returned HTTP 503", code=503)
            return {"revision": revision if self.served == "latest" else self.served}

        with patch("factory.product_providers.request", transport):
            return Vercel.probe(url, revision)


def setup(w):
    w.local_product()
    w.host = Hosting()
    w.service = Provisioner(w.db, vercel=w.host)
    w.service._bind(w.a, w.x, "hosting", {"id": "prj-A", "name": "fixture", "status": "ready"})
    base = w.product.head(w.repo, "main")
    w.first = base
    w.second = w.product.change(
        w.repo,
        "main",
        base,
        {"public/index.html": "<p>Second revision</p>"},
        "Second",
        "change",
    )


@given("the requested candidate is C2 but the reachable demo URL serves C1")
def old(w):
    setup(w)
    w.host.served = w.first
    w.service.preview(w.a, w.x, w.second)


@when("the factory verifies the preview")
@when("the factory processes the deployment result")
def verify(w):
    w.evidence = w.service.verify(w.a, w.x, w.second)


@then("its status identifies the mismatch and the PM cannot accept that URL as C2")
def rejected(w):
    assert w.evidence["status"] == "revision_mismatch" and w.evidence["revision"] == w.second
    try:
        w.service.accept(w.a, w.x, w.second)
    except ProvisionError:
        pass
    else:
        raise AssertionError("Wrong revision was accepted")
    assert "accepted" not in w.service.status(w.a, w.x)["resources"]


@given("Vercel issued an ID and URL for commit C but the application health check returned 503")
def offline(w):
    setup(w)
    w.host.served = "unreachable"
    w.service.preview(w.a, w.x, w.second)


@then("the status identifies the unreachable deployment, its ID and revision C")
def unreachable(w):
    assert w.evidence["status"] == "unreachable"
    assert w.evidence["deployment_id"] == "deployment-D" and w.evidence["revision"] == w.second


@given("a provider created a deployment under key D but the factory stopped before recording its reply")
def lost(w):
    setup(w)
    w.host.served = w.second
    w.host.lose = True
    try:
        w.service.preview(w.a, w.x, w.second)
    except ProvisionError:
        pass
    else:
        raise AssertionError("Lost provider reply succeeded unexpectedly")
    assert w.host.calls == 1


@when("the factory recovers the step")
def recover(w):
    restarted = Provisioner(w.db, vercel=w.host)
    w.evidence = restarted.preview(w.a, w.x, w.second)


@then("it finds the deployment by D and binds it without creating a second deployment")
def find_after(w):
    assert w.host.calls == 1 and w.evidence["deployment_id"] == "deployment-D"
    assert w.evidence == w.service.verify(w.a, w.x, w.second)


# GitHub and hosting return deterministic vendor responses. The real supervisor
# performs ownership checks, seed writes, role probes, deduplication and release gates.
class ProviderFixture:
    def __init__(self, w):
        import os

        from factory.product_providers import GitHub

        w.local_product()
        w.stack.enter_context(
            patch.dict(
                os.environ,
                {
                    "DARKROOM_LOCAL_GIT_PILOT": "",
                    "DARKROOM_SUPABASE_BINDINGS": __import__("json").dumps({w.a: {w.x: "fixture-db"}}),
                },
            )
        )
        self.git = GitHub(token="test", owner="example")
        self.github_calls = 0
        self.repository = None
        self.lose_repository = False
        self.deny_git = False
        self.deny_host = False
        self.host_calls = 0
        self.store_calls = 0

        def api(path, method="GET", body=None):
            if self.deny_git:
                raise ProvisionError("GitHub returned HTTP 403.", provider="GitHub", code=403)
            if path == "/user":
                return {"login": "example"}
            if path == "/users/example":
                return {"type": "User"}
            if path.startswith("/repos/"):
                if self.repository:
                    return self.repository
                raise ProvisionError("missing", code=404)
            assert path == "/user/repos" and method == "POST"
            self.github_calls += 1
            self.repository = {
                "id": 42,
                "private": True,
                "full_name": "example/" + body["name"],
                "default_branch": "main",
                "html_url": "https://github.com/example/" + body["name"],
                "description": body["description"],
            }
            if self.lose_repository:
                self.lose_repository = False
                raise ProvisionError("Lost repository response.", provider="GitHub", code=503)
            return self.repository

        self.git.api = api

        def bind(method):
            def local(repository, *args):
                assert repository.get("id") == "42"
                return method(w.repo, *args)

            return local

        for name in ("head", "read", "change", "pr", "accept"):
            setattr(self.git, name, bind(getattr(w.product, name)))
        self.deployments = {}
        self.production = None
        self.host = False
        self.store_created = False
        self.service = Provisioner(w.db, github=self.git, vercel=self)

    def project(self, company, project):
        from factory.product_providers import marker

        if self.deny_host:
            raise ProvisionError("Vercel returned HTTP 403.", provider="Vercel", code=403)
        if not self.host:
            self.host_calls += 1
        self.host = True
        return {"id": marker(company, project), "name": "demo", "team": "test"}

    def store(self, project, name, *args, **kwargs):
        if not self.store_created:
            self.store_calls += 1
        self.store_created = True
        return {"id": "store_demo", "name": name, "status": "available"}

    def find_deployment(self, project, op, target):
        return next(
            (r for r in self.deployments.values() if r["meta"]["darkroomOperation"] == op),
            None,
        )

    def create(self, host, files, revision, op, target):
        identity = str(len(self.deployments) + 1)
        self.deployments[identity] = {
            "projectId": host["id"],
            "target": "production" if target == "production" else "staging",
            "id": identity,
            "url": "demo.vercel.app",
            "readyState": "READY",
            "meta": {"darkroomRevision": revision, "darkroomOperation": op},
        }
        if target == "production":
            self.production = identity
        return self.deployments[identity]

    def live_production(self, project):
        return {"deployment_id": self.production, "aliases": ["demo.vercel.app"]}

    def move_production(self, project, identity, *, rollback):
        self.production = identity

    def deployment(self, identity):
        return self.deployments[identity]

    def probe(self, url, revision):
        return "ready"


@given("GitHub created a repository for request P, its reply was lost and no deployment exists")
def lost_repository(w):
    w.provider = ProviderFixture(w)
    w.provider.lose_repository = True
    result = w.provider.service.provision(w.a, w.x)
    assert result["resources"]["repository"]["http"] == 503 and w.provider.github_calls == 1
    assert not w.provider.deployments


@when("the owner retries P")
@when("the factory resumes P")
def retry_setup(w):
    w.setup_result = w.provider.service.provision(w.a, w.x)


@then("setup binds the existing repository to P and continues with the missing resource")
@then("the step completes with the binding and the task does not request the connection again")
def retry_complete(w):
    assert w.setup_result["setup_status"] == "ready"
    assert w.setup_result["resources"]["repository"]["id"] == "42"
    assert w.provider.github_calls == w.provider.host_calls == w.provider.store_calls == 1
    assert (
        w.provider.service.provision(w.a, w.x)["setup_status"] == "ready" and w.provider.github_calls == 1
    )


@given("the owner supplied the missing GitHub grant for P")
def restored_github(w):
    w.provider = ProviderFixture(w)
    w.provider.deny_git = True
    status = w.provider.service.provision(w.a, w.x)
    assert status["resources"]["repository"]["http"] == 403
    w.provider.deny_git = False


@given("a founder can access the hosting service from chat but the provisioner lacks access to project A")
def no_runtime_host(w):
    w.provider = ProviderFixture(w)
    w.provider.deny_host = True


@when("the provisioner checks its binding for A")
def inspect_runtime_host(w):
    w.setup_result = w.provider.service.provision(w.a, w.x)


@then(
    "setup shows the missing hosting grant, its owner action and connection link before reporting readiness"
)
def missing_host_action(w):
    binding = w.setup_result["resources"]["hosting"]
    assert w.setup_result["setup_status"] == "pending" and binding["status"] == "attention"
    assert (
        binding["provider"] == "Vercel"
        and binding["http"] == 403
        and binding["action_url"].startswith("https://vercel.com/")
    )


@given("the registry reports ready but Developer cannot read the assigned repository")
def denied_role(w):
    w.provider = ProviderFixture(w)
    assert w.provider.service.provision(w.a, w.x)["setup_status"] == "ready"
    w.provider.git.read = lambda *args: (_ for _ in ()).throw(
        ProvisionError("Repository permission revoked.", code=403)
    )


@when("setup checks readiness using each role's access")
def check_access(w):
    w.provider.service.check_roles(w.a, w.x)
    w.setup_result = w.provider.service.status(w.a, w.x)


@then("setup identifies Developer's denied access and withholds ready status")
def deny_read(w):
    assert w.setup_result["setup_status"] == "pending"
    assert w.setup_result["resources"]["roles"]["checks"]["Developer"]["status"] == "attention"


def release_fixture(w):
    w.provider = ProviderFixture(w)
    w.service = w.provider.service
    result = w.service.provision(w.a, w.x)
    assert result["resources"]["repository"]["id"] == "42"
    head = w.product.head(w.repo, "main")
    w.product.change(
        w.repo,
        "main",
        head,
        {"public/account/account.js": None},
        "Static example",
        "static",
    )
    w.revisions = []
    for step in ("first", "next"):
        base = w.revisions[-1] if w.revisions else w.service.snapshot(w.a, w.x)["revision"]
        revision = w.service.submit(w.a, w.x, step, base, {"public/version.txt": step}, "Publish " + step)[
            "revision"
        ]
        w.service.preview(w.a, w.x, revision)
        w.revisions.append(revision)


@given("the release owner authorized project A revision C1 and previews exist for C1 and newer C2")
def two_previews(w):
    release_fixture(w)
    w.service.accept(w.a, w.x, w.revisions[0])
    w.authority = w.endpoint(
        "POST",
        "release",
        data={"revision": w.revisions[0], "reason": "Ship C1"},
        status=202,
    )


@when("the authorized promotion for C1 completes")
def dispatch_owner_release(w):
    from factory.provider_queue import advance_provider_operation

    assert advance_provider_operation(w.db, provisioner=w.service)


@then("A's production URL serves C1 and its release history identifies the authorization and deployment")
def confirmed_release(w):
    status = w.service.status(w.a, w.x)["resources"]
    assert (
        status["production"]["revision"] == w.revisions[0]
        and status["production"]["url"] == "https://demo.vercel.app"
    )
    assert status["production"]["deployment_id"] == w.provider.production
    assert (
        status["release_history"]["entries"][0]["release_owner"] == "owner"
        and w.authority["revision"] == w.revisions[0]
    )


def released_versions(w):
    release_fixture(w)
    for rev in w.revisions:
        w.service.accept(w.a, w.x, rev)
        w.service.release(w.a, w.x, rev, authorized_revision=rev, release_owner="owner")


@given("production serves C2 and a previously accepted C1 is compatible with the current schema")
def two_releases(w):
    released_versions(w)


@given("production serves C2 and its current schema is incompatible with C1")
def incompatible_release(w):
    released_versions(w)
    w.stack.enter_context(patch.object(w.service, "_schema", return_value="schema-v2"))


@when("the release owner authorizes restoration of C1 in the same project")
@when("the release owner requests restoration of C1")
def request_restore(w):
    from factory.provider_queue import advance_provider_operation, released_operations

    w.endpoint(
        "POST",
        "restore-release",
        data={
            "revision": w.revisions[0],
            "reason": "Restore C1",
            "request_key": "restore-1",
        },
        status=202,
    )
    assert advance_provider_operation(w.db, provisioner=w.service)
    w.operation = released_operations(w.db, w.a, w.x)[0]


@then(
    "the production URL serves C1 and history records the change from C2, its author and verified deployment"
)
def restored_release(w):
    production = w.service.status(w.a, w.x)["resources"]["production"]
    assert w.operation["status"] == "complete" and w.operation["revision"] == w.revisions[0]
    assert production["action"] == "restore" and production["previous_revision"] == w.revisions[1]
    assert production["release_owner"] == "owner" and production["deployment_id"] == w.provider.production


@then("production retains C2 and the owner sees the incompatibility and unresolved recovery action")
def rejected_restore(w):
    assert w.operation["status"] == "attention" and "schema" in w.operation["result"]["detail"].lower()
    assert w.service.status(w.a, w.x)["resources"]["production"]["revision"] == w.revisions[1]


@given("provisioning request P has no resources yet")
def unprovisioned(w):
    w.provider = ProviderFixture(w)
    # The default factory project has one durable setup job.
    assert (
        w.db.execute("SELECT count(*) FROM setup_jobs WHERE project=?", (w.x,)).fetchone()[0] == 1
        and w.provider.github_calls == 0
    )


@when("two deliveries of P arrive simultaneously")
def two_setup_arrivals(w):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from factory import db

    occupied = threading.Event()
    release = threading.Event()
    bind = w.provider.git.repository

    def hold(company, project):
        occupied.set()
        assert release.wait(8)
        return bind(company, project)

    w.provider.git.repository = hold

    def request():
        conn = db.connect()
        try:
            return Provisioner(conn, github=w.provider.git, vercel=w.provider).provision(w.a, w.x)
        finally:
            conn.close()

    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(request)
        assert occupied.wait(8)
        try:
            second = pool.submit(request).result(timeout=8)
        finally:
            release.set()
        w.first = first.result(timeout=12)
        w.second = second


@then("both refer to one setup operation with one binding for each requested resource")
def same_setup(w):
    assert w.first["project_id"] == w.second["project_id"] == w.x
    assert w.provider.github_calls == w.provider.host_calls == w.provider.store_calls == 1
    assert w.provider.service.status(w.a, w.x)["setup_status"] == "ready"
    assert w.db.execute("SELECT count(*) FROM setup_jobs WHERE project=?", (w.x,)).fetchone()[0] == 1


@given("a budget is set and the relevant roles passed the binding checks")
def provision_workspace(w):
    w.provider = ProviderFixture(w)
    assert w.provider.service.provision(w.a, w.x)["setup_status"] == "ready"
    w.endpoint("PUT", "company-budget", data={"amount_usd": "7.50", "reason": "Pilot maximum"})


@when("the owner opens the prepared project")
def open_workspace(w):
    w.workspace = w.endpoint("GET", "workspace")


@then(
    "the page shows the team including Reviewer, repository, isolated runtime, deployment, storage and budget"
)
def workspace_ready(w):
    assert {r["role"] for r in w.workspace["agents"]} >= {"PM", "Developer", "Reviewer"}
    data = {r["key"]: r for r in w.workspace["resources"]}
    assert all(
        data[k]["status"] == "ready" for k in ("repository", "worker_runtime", "hosting", "supabase")
    )
    assert data["worker_runtime"]["project_id"] == w.x and not data["worker_runtime"]["arbitrary_shell"]
    assert float(w.workspace["budget"]["company_limit_usd"]) == 7.5


@given("Developer can update previews and has no production grant for C")
def developer_without_release(w):
    release_fixture(w)
    w.service.accept(w.a, w.x, w.revisions[0])
    from factory import access

    access.invite(w.db, w.x, "owner", "lena@example.invalid")
    assert w.provider.production is None


@when("Developer requests promotion of C to production")
def denied_promote(w):
    w.endpoint(
        "POST",
        "release",
        person="lena",
        data={"revision": w.revisions[0], "reason": "Publish without owner"},
        status=403,
    )


@then("production retains its revision and the owner can see the outstanding release authorization")
def no_production_grant(w):
    ws = w.endpoint("GET", "workspace")
    resources = {item["key"]: item for item in ws["resources"]}
    assert resources["accepted"]["revision"] == w.revisions[0] and "production" not in resources
    assert not ws["provider_operations"] and w.provider.production is None


@given("a test provider returned a diagnostic containing a unique synthetic secret")
def sensitive_response(w):
    import io
    import urllib.error

    from factory.product_providers import request

    w.secret = "synthetic-provider-secret-92ab"
    remote_error = urllib.error.HTTPError(
        "https://api.github.com/", 403, "forbidden", {}, io.BytesIO(w.secret.encode())
    )
    w.provider = ProviderFixture(w)

    def error(*args):
        with patch("urllib.request.OpenerDirector.open", side_effect=remote_error):
            return request("GitHub", "https://api.github.com/user")

    w.provider.git.repository = error
    assert w.provider.service.provision(w.a, w.x)["resources"]["repository"]["http"] == 403


@when("Developer opens the operation log and result card")
def inspect_result(w):
    w.workspace = w.endpoint("GET", "workspace")


@then("the visible diagnostics and result contain no secret value")
def redaction(w):
    assert w.secret not in str(w.workspace)
    result = next(r for r in w.workspace["resources"] if r["key"] == "repository")
    assert result["http"] == 403 and result["provider"] == "GitHub"


def product_account_client(w, origin="https://product.invalid"):
    import json
    import subprocess
    from pathlib import Path

    script = Path(__file__).with_name("product_account.mjs")
    completed = subprocess.run(
        ["node", str(script), origin],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    return json.loads(completed.stdout)


@given("a guest has the public link and no record in the product database")
def fresh_guest(w):
    w.demo_mode = "first"


@when("the guest signs in successfully with Google for the first time")
def first_guest_signin(w):
    w.account = product_account_client(w)


@then("the guest has a product user record and working product session")
def first_session(w):
    assert w.account["first"] and w.account["users"] == 2


@given("a guest has a product record with a saved test object")
def returning_guest(w):
    w.demo_mode = "returning"


@when("the guest signs in to the same product through Google again")
def returning_signin(w):
    w.account = product_account_client(w)


@then("the original record and object are available")
def original_object(w):
    assert w.account["returning"]


@given("two testers signed in to a public demo and one saved a private file")
def separate_testers(w):
    w.factory_members = w.db.execute("SELECT count(*) FROM company_members").fetchone()[0]


@when("the other requests that file using its known ID")
def access_known_file(w):
    w.account = product_account_client(w)


@then("the file is inaccessible and demo sign-in has granted no factory membership")
def boundary_survives(w):
    assert w.account["knownFileStatus"] == 403 and w.account["isolated"]
    assert w.db.execute("SELECT count(*) FROM company_members").fetchone()[0] == w.factory_members
    assert w.db.execute("SELECT count(*) FROM people WHERE email LIKE 'synthetic-%'").fetchone()[0] == 0


def retirement_fixture(w, confirm=True):
    import json
    import os

    from factory.dedicated_worker import DedicatedWorker, scope_info

    w.vm = DedicatedWorker(token="fixture")
    w.vm_rows = []
    w.vm_pauses = []
    w.services = {}
    grants = {}
    for cid, pid in ((w.a, w.x), (w.b, w.z)):
        name, tag = scope_info(cid, pid)
        vid = "vm-" + pid
        w.vm_rows.append({"vm_name": name, "vm_id": vid, "tags": [tag], "status": "running"})
        grants[cid] = {pid: {"account": "test@example.invalid", "provider_id": vid}}
        w.services[pid] = Provisioner(w.db, worker_provider=w.vm)
    w.stack.enter_context(patch.dict(os.environ, {"DARKROOM_EXE_WORKER_GRANTS": json.dumps(grants)}))

    def exe(command):
        if command == "whoami":
            return {"email": "test@example.invalid"}
        if command == "ls":
            return {"vms": w.vm_rows}
        assert command.startswith("pause ")
        target = command.removeprefix("pause ")
        model = next(r for r in w.vm_rows if r["vm_name"] == target)
        w.vm_pauses.append(model["vm_id"])
        if confirm:
            model["status"] = "stopped"
        return {}

    w.vm.command = exe
    for cid, pid in ((w.a, w.x), (w.b, w.z)):
        w.services[pid].bind_worker(cid, pid)
        w.services[pid]._bind(
            cid,
            pid,
            "supabase",
            {"status": "ready", "id": "store-" + pid, "name": "db-" + pid},
        )
    w.start()


def retire_now(w):
    from factory.provider_queue import advance_provider_operation

    w.retire = w.endpoint(
        "POST",
        "retire",
        data={
            "release_worker": True,
            "request_key": "retire-A",
            "reason": "Retain the database, release this worker.",
        },
    )
    assert w.retire["worker_operation"]["status"] == "queued"
    assert advance_provider_operation(w.db, provisioner=w.services[w.x])


@given("project A has a pending run, a worker and a billable database and project B uses a separate worker")
def two_runtime_projects(w):
    retirement_fixture(w)


@when("A's owner retires A with an explicit instruction to release its worker and retain the database")
def release_only_worker(w):
    retire_now(w)


@then(
    "A starts no new paid work, the worker's release is confirmed with the provider and the retained database is shown as billable"
)
def actual_worker_retired(w):
    view = w.endpoint("GET", "workspace")
    item = next(r for r in view["resources"] if r["key"] == "retirement")
    assert item["worker"]["status"] == "stopped" and item["worker"]["id"] == "vm-" + w.x
    assert item["database"] == {
        "id": "store-" + w.x,
        "status": "retained",
        "may_incur_charges": True,
    }
    assert w.vm_pauses == ["vm-" + w.x] and view["project"]["retired"]
    w.endpoint(
        "POST",
        "initiatives",
        data={
            "request": "More paid work",
            "request_key": "retired",
            "run_limit_usd": "1",
        },
        status=409,
    )


@then("A's audit history is readable by its owner and B's worker stays available")
def other_workspace_alive(w):
    assert w.db.execute(
        "SELECT 1 FROM portal_events WHERE company=? AND project=? AND actor='owner' AND kind='project.retired'",
        (w.a, w.x),
    ).fetchone()
    assert w.endpoint("GET", "workspace")["provider_operations"][0]["status"] == "complete"
    assert w.vm_rows[1]["status"] == "running"
    assert w.services[w.z].status(w.b, w.z)["resources"]["worker_vm"]["power"] == "running"


@given("the owner authorized release of A's worker and the provider has not confirmed completion")
def provider_still_running(w):
    retirement_fixture(w, confirm=False)
    retire_now(w)


@when("the owner opens retirement status")
def see_retirement(w):
    w.retired_view = w.endpoint("GET", "workspace")


@then("the worker is shown as awaiting reconciliation with possible ongoing charges and its provider ID")
def waiting_for_provider(w):
    item = next(r for r in w.retired_view["resources"] if r["key"] == "retirement")
    assert (
        item["worker"]["status"] == "awaiting_confirmation" and item["worker"]["may_incur_charges"] is True
    )
    assert (
        item["worker"]["id"] == "vm-" + w.x
        and w.retired_view["provider_operations"][0]["status"] == "reconciling"
    )


@given("the factory has its versioned UI starter")
def starter_source(w):
    w.starter = Provisioner._template


@when("a fresh product receives its initial files")
def new_product_files(w):
    w.product_files = w.starter()


@then("the home page opens the account route and both pages load the shared shadcn styles")
def starter_pages(w):
    files = w.product_files
    home = files["public/index.html"]
    assert 'href="/account/"' in home
    assert 'href="./starter.css"' in home
    account = files["public/account/index.html"]
    assert 'href="./starter.css"' in account
    assert files["public/account/starter.css"] == files["public/starter.css"]
    assert "--primary:" in files["public/starter.css"]
    assert 'data-slot="card"' in home
    assert "_next/" not in home + account


@then("only the existing account module controls sign-in and document uploads")
def starter_account(w):
    files = w.product_files
    account = files["public/account/index.html"]
    assert "<script" not in files["public/index.html"]
    assert account.count("<script") == 1
    assert 'src="/account/account.js"' in account
    assert 'type="module"' in account
    for control in ("login", "logout", "upload", "status", "signed", "files"):
        assert f'id="{control}"' in account
    assert "Sign in with Google" in account
    assert "public/account/account.js" in files


@when("a developer selects the server build for one Next.js workspace")
def select_next_server(w):
    import json
    import os
    import subprocess
    from pathlib import Path

    # Load the real config in separate processes without installing npm dependencies.
    root = Path(__file__).resolve().parents[2] / "templates" / "next"

    def output(env):
        result = subprocess.run(
            [
                "node",
                "--input-type=module",
                "-e",
                "import config from './next.config.ts'; console.log(JSON.stringify(config))",
            ],
            cwd=root,
            env={"PATH": os.environ["PATH"], **env},
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        return json.loads(result.stdout).get("output", "server")

    w.next_profiles = (output({"DARKROOM_NEXT_SERVER": "1"}), output({}))


@then("Next.js allows server handlers in that workspace")
def next_server_selected(w):
    assert w.next_profiles[0] == "server", w.next_profiles


@then("the default build still exports static files and seeds no server code")
def default_static_seed(w):
    assert w.next_profiles[1] == "export"
    files = w.starter()
    assert "public/index.html" in files
    assert "package.json" not in files and not any(
        k.startswith(("app/", "public/api/")) for k in files
    )
