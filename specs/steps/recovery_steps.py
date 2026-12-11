"""Exercise dispatch holds, concurrency, user-visible emptiness and isolated restore."""

import contextlib
import json
import sqlite3
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from fastapi import HTTPException

from factory import access, db, recovery
from factory.dispatch import tick
from factory.engine import Engine
from factory.ledger import BudgetError
from factory.product_providers import ProvisionError
from factory.provision import Provisioner
from factory.workers import Responses

from . import given, then, when


@given(r"the available balance is (\d+) units and two runs each request (\d+)", pattern=True)
def simultaneous(w, available, requested):
    w.start(limit=available)
    w.ledger.set_company_cap(w.a, "owner", available, "Concurrent reservation exercise")
    second = w.endpoint(
        "POST",
        "initiatives",
        data={"request": "Second request", "request_key": "second", "run_limit_usd": available},
    )
    w.candidates = (w.run["id"], second["id"])
    w.requested = requested


@when("the factory processes both reservations concurrently")
def race(w):
    gate = threading.Barrier(2, timeout=5)

    def request(rid):
        with contextlib.closing(db.connect()) as conn:
            ledger = Engine(conn).ledger
            gate.wait()
            try:
                return ledger.reserve(w.a, w.x, rid, "PM", "race", "openai", "priced", w.requested)
            except BudgetError as exc:
                assert exc.scope == "company"
                return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        w.winners = list(pool.map(request, w.candidates))


@then(r"only one succeeds and the available balance is (\d+)", pattern=True)
def reserved_once(w, amount):
    assert w.winners.count(True) == 1
    assert Decimal(w.endpoint("GET", "budget")["available_usd"]) == Decimal(amount)


@given("one call has been dispatched and three steps are queued")
def queued(w):
    w.start()
    w.ledger.reserve(*w.key, "Developer", "sent", "openai", "priced", 1)
    for i in range(3):
        w.eng.add_subtask(*w.key, "owner", "child-" + str(i), "Related work", "Developer")
    w.eng.run_subtasks(*w.key, "owner")
    assert [t["status"] for t in w.detail()["subtasks"]] == ["queued"] * 3


@then("new paid calls are blocked and the dispatched call remains in the ledger")
def stopped(w):
    try:
        w.ledger.reserve(*w.key, "PM", "another", "openai", "priced", 1)
    except BudgetError:
        pass
    else:
        raise AssertionError("Stopped run allowed a paid call")
    run = w.detail()
    assert all(t["status"] == "stopped" for t in run["subtasks"])
    assert [(c["request_key"], c["state"]) for c in run["calls"]] == [("sent", "reserved")]


@given("all available funds are reserved and partial work has been saved")
def exhausted(w):
    w.start(limit="1")
    w.ledger.set_company_cap(w.a, "owner", "1", "Exercise limited capacity")
    w.proposal()
    w.answer("approve")
    w.stage(
        "Developer",
        "partial",
        "submit",
        {
            "revision": "revision-C",
            "review_ref": "git diff A..C",
            "preview_url": "https://fixture.example",
            "summary": "CSV prototype ready for testing",
        },
    )
    w.ledger.reserve(*w.key, "Developer", "sent", "openai", "priced", 1)


@when("the next step requests a paid call")
def no_funds(w):
    token = w.eng.claim(*w.key, "worker")["token"]
    try:
        w.ledger.reserve(*w.key, "Reviewer", "review", "openai", "priced", ".01")
    except BudgetError as exc:
        w.eng.require_budget(*w.key, token, exc)
    else:
        raise AssertionError("Dispatched beyond the available balance")


@then("nothing is dispatched and the user sees the partial result and resumption condition")
def stopped_view(w):
    run = w.detail()
    assert run["status"] == "blocked" and len(run["calls"]) == 1
    assert (
        run["result"]["summary"] == "CSV prototype ready for testing"
        and run["result"]["preview_url"] == "https://fixture.example"
    )
    assert run["result"]["partial"] and "budget" in run["result"]["resume_when"].lower()
    assert not w.eng.runnable()


@given("the adapter cannot bound the operation and the owner has granted no exception")
def unpriced(w):
    w.start()
    w.maximum = None


@when("the run requests that operation")
def unknown_cost(w):
    token = w.eng.claim(*w.key, "worker")["token"]
    try:
        w.ledger.reserve(*w.key, "PM", "unbounded", "openai", "model", w.maximum)
    except BudgetError as exc:
        w.eng.require_budget(*w.key, token, exc)
    else:
        raise AssertionError("Allowed the unknown maximum")


@then("no paid request is sent and the owner sees the choice of a bounded mode or explicit authorization")
def withheld(w):
    run = w.detail()
    assert run["status"] == "blocked" and run["calls"] == []
    assert "bounded" in run["cause"].lower() and "billing owner" in run["cause"].lower()


@given(
    r"budget remains for one retry and the provider returns HTTP 429 with Retry-After of (\d+) seconds",
    pattern=True,
)
def rate_limited(w, seconds):
    w.start()
    w.local_product()
    w.delay = int(seconds)
    w.service = Provisioner(w.db)
    head = w.product.head(w.repo, "main")
    w.product.change(w.repo, "main", head, w.service._template(), "Project role instructions", "seed")
    assert Decimal(w.eng.budget(*w.key)["available_usd"]) > 1
    w.transport = Mock()
    w.transport.open.side_effect = HTTPError(
        "https://api.openai.com/v1/responses", 429, "quota", {"Retry-After": seconds}, None
    )
    w.model = Responses(w.db, w.ledger, api_key="fixture")
    w.provider_fixture = True


@when("the factory handles the response")
def retry(w):
    w.clock = int(time.time())
    with (
        patch("factory.engine.stamp", return_value=w.clock),
        patch("urllib.request.build_opener", return_value=w.transport),
    ):
        tick(w.db, *w.key, provisioner=w.service, model_client=w.model, knowledge=lambda *_: [])


@then("the reason and waiting period are visible and no request is sent before the permitted time")
def verify_wait(w):
    run = w.detail()
    assert (
        run["status"] == "waiting_retry" and "429" in run["cause"] and run["retry_at"] == w.clock + w.delay
    )
    with (
        patch("factory.engine.stamp", return_value=w.clock + w.delay - 1),
        patch("urllib.request.build_opener", return_value=w.transport),
    ):
        tick(w.db, *w.key, provisioner=w.service, model_client=w.model, knowledge=lambda *_: [])
        assert not w.eng.runnable()
    assert w.transport.open.call_count == 1 and w.detail()["calls"][0]["state"] == "released"


@given("a project's test provider requires a binding that has been revoked")
def denied(w):
    w.start()
    w.service = Provisioner(w.db)
    w.service._bind(
        w.a,
        w.x,
        "repository",
        {
            "status": "ready",
            "id": "hosted-repository",
            "url": "https://github.com/fixture/repo",
            "full_name": "fixture/repo",
            "default_branch": "main",
        },
    )
    w.denied = ProvisionError("GitHub denied the repository grant (HTTP 403).", provider="GitHub", code=403)
    w.provider_fixture = True


@when("the agent attempts an authorized project lookup and the provider denies access")
def denied_lookup(w):
    with patch.object(w.service.github, "head", side_effect=w.denied) as query:
        tick(w.db, *w.key, provisioner=w.service, knowledge=lambda *_: [])
        assert query.call_count == 1


@then("the task identifies the missing grant and remains available for resumption after reconnection")
def grant_ui(w):
    run = w.detail()
    assert run["status"] == "blocked" and "GitHub" in run["cause"] and "403" in run["cause"]
    assert "Reconnect" in run["result"]["resume_when"]


@then("it records neither an empty success nor a timed rate-limit retry")
def no_retry(w):
    run = w.detail()
    assert not run["calls"] and run["retry_at"] is None and not w.eng.runnable()
    assert run["events"][-1]["payload"]["kind"] == "permission"


@given("a successful query returned an empty list")
def zero(w):
    w.results = w.endpoint("GET", "knowledge/context?q=absent-example")
    assert w.results == []


@when("the factory displays the result")
def display_zero(w):
    # Render the same result component that the workspace invokes after successful HTTP search.
    source = Path(__file__).resolve().parents[2] / "factory/static/views.js"
    script = (
        "import {meetingResults} from "
        + json.dumps(source.as_uri())
        + ";process.stdout.write(meetingResults(JSON.parse(process.argv[1])))"
    )
    w.html = subprocess.run(
        ["node", "--input-type=module", "-e", script, json.dumps(w.results)],
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    ).stdout


@then("it shows a successful query with zero records and creates no connection card")
def zero_view(w):
    assert "No matching sources" in w.html and "Connect" not in w.html and "error" not in w.html.lower()
    assert w.endpoint("GET", "workspace")["decisions"] == []


@given(
    "a tested backup at T contains project A's membership, a closed decision, a settled receipt and an unconfirmed deployment key"
)
def checkpoint(w):
    w.start()
    w.ledger.reserve(*w.key, "PM", "call", "openai", "model", "1")
    w.ledger.settle(*w.key, "call", "U", "model", 4, 2, 1, ".01")
    w.proposal()
    w.answer("approve")
    Provisioner(w.db)
    with w.db:
        w.db.execute(
            "INSERT INTO provision_releases VALUES(?,?,?,'preview',NULL,1)", (w.a, w.x, "release-D")
        )
    location = Path(w.stack.enter_context(tempfile.TemporaryDirectory()))
    w.snapshot = location / "checkpoint"
    w.restore = location / "restore"
    w.checkpoint = recovery.backup(w.area, w.snapshot)
    assert recovery.verify(w.snapshot) == w.checkpoint


@when("an operator restores it to an isolated recovery environment")
def restore(w):
    w.restored_status = recovery.restore(w.snapshot, w.restore)
    w.restored = w.stack.enter_context(contextlib.closing(sqlite3.connect(w.restore / "factory.sqlite3")))
    w.restored_engine = Engine(w.restored)


@then("authorized users can retrieve those records at T and a B-only user cannot read them")
def verify_restored(w):
    assert w.checkpoint["created_at"] == w.restored_status["checkpoint"]["captured_at"]
    assert access.project(w.restored, w.x, "owner")["id"] == w.x
    run = w.restored_engine.get(*w.key)
    assert run["decisions"][0]["id"] == w.card["id"] and run["decisions"][0]["answer"] == "approve"
    assert run["calls"][0]["receipt_id"] == "U" and run["calls"][0]["state"] == "settled"
    try:
        access.project(w.restored, w.x, "partner")
    except HTTPException as exc:
        assert exc.status_code == 404
    else:
        raise AssertionError("Owner of another company accessed restored project A")


@then("paid dispatch stays paused pending provider reconciliation for the unconfirmed deployment")
def guarded(w):
    assert w.restored_status["unconfirmed"]["deployments"] == [
        {"company": w.a, "project": w.x, "revision": "release-D", "target": "preview"}
    ]
    assert w.restored_status["paused"] and w.restored_engine.claim(*w.key, "recovered-worker") is None
    try:
        w.restored_engine.ledger.reserve(*w.key, "Developer", "following", "openai", "model", 1)
    except BudgetError as exc:
        assert "reconciliation" in str(exc)
    else:
        raise AssertionError("A restored ledger authorized dispatch")
