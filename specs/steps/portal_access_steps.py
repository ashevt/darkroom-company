"""Tenant boundaries exercised by HTTP, Chromium and project-bound product Git."""

import json
import os
import shutil
from decimal import Decimal
from unittest.mock import patch
from urllib.parse import quote, urlsplit

from playwright.sync_api import expect, sync_playwright

from factory import access
from factory.identity import session_cookie
from factory.local_product_git import LocalProductGit
from factory.product_providers import ProvisionError

from . import given, then, when
from .access_steps import invite


@given("B alone has a decision with a unique title and Lena belongs only to A")
def private_decision(w):
    invite(w, "lena", w.x, "owner")
    w.start(project=w.z, person="partner")
    w.unique = "Approve the brass telescope purchase"
    w.stage(
        "PM",
        "approval",
        "ask",
        {
            "kind": "authority",
            "title": w.unique,
            "options": ["allow", "decline"],
            "recommendation": "decline",
            "consequences": "Company B will purchase its equipment if approved.",
        },
    )
    actual = w.endpoint("GET", "search?q=" + quote(w.unique), project=w.z, person="partner")
    assert actual["count"] == 1 and actual["results"][0]["category"] == "Decision"


@when("Lena searches for the title from A")
def search(w):
    w.result = w.endpoint("GET", "search?q=" + quote(w.unique), person="lena")


@then("search results and counts reveal no private decision")
def no_results(w):
    assert w.result == {"count": 0, "results": []}
    assert w.endpoint("GET", "search?q=" + quote(w.unique), person="lena", project=w.z, status=404) == {
        "detail": "Project not found."
    }


@given("A's Developer template was installed in B with B's own resources")
def developers(w):
    roles = [next(r for r in access.agent_roster(w.db, p) if r["role"] == "Developer") for p in (w.x, w.z)]
    assert roles[0]["instructions"] == roles[1]["instructions"] and roles[0]["id"] != roles[1]["id"]
    w.start()
    ag = w.local_product()
    w.revision = ag.change(
        w.repo,
        "darkroom/a1",
        ag.head(w.repo, "main"),
        {"README.md": "Company A only"},
        "A private product change",
        "change-a",
    )
    assert ag.read(w.repo, w.revision)["README.md"] == "Company A only"
    w.bg = LocalProductGit(w.area / "products", (w.b, w.z))
    w.brepo = w.bg.repository(w.b, w.z)
    w.provision._bind(w.b, w.z, "repository", {**w.brepo, "status": "ready"})
    assert w.brepo["id"] != w.repo["id"]


@when("Developer in B requests A's private repository")
def foreign_repo(w):
    try:
        w.bg.repository(w.a, w.x)
    except ProvisionError as exc:
        assert exc.code == 403
    else:
        raise AssertionError("A foreign repository was opened")
    try:
        w.bg.read(w.repo, w.revision)
    except ProvisionError:
        return
    raise AssertionError("Company B read a commit from A")


@then("access is denied and A's run history is unavailable")
def foreign_history(w):
    w.stack.enter_context(patch.dict(os.environ, {"DARKROOM_LOCAL_GIT_PILOT": w.b + "/" + w.z}))
    current = w.endpoint("GET", "workspace", project=w.z, person="partner")
    assert current["initiatives"] == []
    assert w.run["id"] not in json.dumps(current)
    assert w.endpoint("GET", "workspace", project=w.x, person="partner", status=404) == {
        "detail": "Project not found."
    }


def memberships(w):
    with w.db:
        w.db.execute("UPDATE companies SET name='Fund' WHERE id=?", (w.a,))
        w.db.execute("UPDATE companies SET name='Tax' WHERE id=?", (w.b,))
    invite(w, "owner", w.z, "partner")


def browser(w):
    """Chromium runs the shipping UI. Route requests into ASGI without allowing external network traffic."""
    from concurrent.futures import ThreadPoolExecutor

    from fastapi.testclient import TestClient

    from factory.app import app

    pw = w.stack.enter_context(sync_playwright())
    proc = pw.chromium.launch(
        executable_path=shutil.which("chromium"),
        args=["--no-sandbox", "--disable-dev-shm-usage"],
    )
    w.stack.callback(proc.close)
    context = proc.new_context()
    origin = "https://factory.invalid"
    context.add_cookies(
        [
            {
                "name": session_cookie,
                "value": "ses-owner",
                "url": origin,
                "httpOnly": True,
                "secure": True,
            }
        ]
    )
    page = context.new_page()
    page.set_default_timeout(6000)
    # Playwright's sync facade uses an asyncio dispatcher. ASGI's sync TestClient
    # runs on its own thread, leaving that dispatcher available for the browser.
    pool = w.stack.enter_context(ThreadPoolExecutor(max_workers=1))

    def serve(req):
        url = urlsplit(req.request.url)
        if url.netloc != "factory.invalid":
            req.abort()
            return
        request = req.request
        headers = {
            k: v
            for k, v in request.all_headers().items()
            if k in ("cookie", "x-csrf-token", "origin", "content-type")
        }
        path = url.path + ("?" + url.query if url.query else "")

        def send():
            with TestClient(app, base_url=origin) as client:
                return client.request(
                    request_method,
                    path,
                    headers=headers,
                    content=body,
                    follow_redirects=False,
                )

        request_method, body = request.method, request.post_data_buffer
        response = pool.submit(send).result()
        req.fulfill(
            status=response.status_code,
            headers={"Content-Type": response.headers.get("content-type", "application/octet-stream")},
            body=response.content,
        )

    # Install routing on the context so that every loaded resource follows this boundary.
    context.route("**/*", serve)
    page.goto(origin + "/#/" + w.a + "/" + w.x + "/activity")
    return page


def go(w, view):
    w.page.get_by_role("navigation").get_by_role("link", name=view, exact=False).first.click()


@given(
    "the founder belongs to Fund and Tax and each company installed distinct PM, Developer and Reviewer agents"
)
def founder(w):
    memberships(w)
    w.agents = {}
    for p in (w.x, w.z):
        rows = access.agent_roster(w.db, p)
        assert {r["role"] for r in rows} == {"PM", "Developer", "Reviewer"}
        w.agents[p] = {r["id"] for r in rows}
    assert not (w.agents[w.x] & w.agents[w.z])


@given("Fund has a private chat, a project artifact, an inbox item and an open decision while Tax has none")
def fund_activity(w):
    w.start()
    w.proposal()
    w.endpoint(
        "POST",
        "chat",
        data={
            "text": "The Fund team will review the investment thesis.",
            "request_key": "fund-chat",
        },
    )
    w.endpoint(
        "POST",
        "knowledge/meetings",
        data={
            "title": "Fund investment meeting",
            "text": "The Fund reviewed its investment thesis.",
            "provenance": "founder meeting",
        },
    )
    workspace = w.endpoint("GET", "workspace")
    assert all(workspace["activity"].values()) and workspace["decisions"]
    tax = w.endpoint("GET", "workspace", project=w.z)
    assert not any(tax["activity"].values()) and not tax["decisions"]


@when("the founder selects Tax in the company switcher")
def select_tax(w):
    w.page = browser(w)
    expect(
        w.page.get_by_text("The Fund team will review the investment thesis.", exact=True)
    ).to_be_visible()
    w.page.get_by_label("Company", exact=True).select_option(w.b)
    expect(w.page.get_by_role("combobox", name="Project", exact=True)).to_have_value(w.z)


@then(
    "Tax is displayed as the active company and its agent directory and task assignee picker show the Tax agent IDs"
)
def tax_team(w):
    page = w.page
    expect(page.get_by_label("Company", exact=True)).to_have_value(w.b)
    go(w, "Team")
    expect(page.get_by_role("heading", name="Project team")).to_be_visible()
    rows = page.locator("[data-agent-id]").evaluate_all("(rows)=>rows.map(r=>r.dataset.agentId)")
    assert set(rows) == w.agents[w.z]
    # Submit an actual Tax request so the picker has a real parent initiative.
    go(w, "Initiatives")
    page.get_by_role("button", name="New initiative").click()
    page.locator("dialog [name=title]").fill("Import test form")
    page.locator("dialog [name=request]").fill("Allow a tester to import a form.")
    page.locator("dialog [type=submit]").click()
    page.get_by_role("button", name="Add subtask").click()
    choices = set(
        page.locator("dialog select[name=assignee] option").evaluate_all("(opts)=>opts.map(o=>o.value)")
    )
    assert w.agents[w.z] <= choices and not (w.agents[w.x] & choices)
    page.get_by_role("button", name="Cancel", exact=True).click()


@then(
    "the Tax workspace shows no Fund agents, chat or artifact and its inbox and open decision counts are zero"
)
def tax_empty(w):
    go(w, "Activity")
    for label in ("Inbox · 0", "Artifacts · 0", "No project messages"):
        expect(w.page.get_by_role("heading", name=label, exact=True)).to_be_visible()
    assert "Fund investment meeting" not in w.page.locator("#main").inner_text()
    assert "investment thesis" not in w.page.locator("#main").inner_text()
    go(w, "Decisions")
    expect(w.page.get_by_role("heading", name="No open decisions")).to_be_visible()


@given("a Fund run dispatched a billable call before the founder switched to Tax")
def settle_after_switch(w):
    memberships(w)
    w.start()
    w.claim = w.eng.claim(*w.key, "fund-worker")
    w.ledger.reserve(*w.key, "PM", "fund-call", "openai", "requested-model", "0.40", "fund-pilot")
    w.before = w.endpoint("GET", "workspace", project=w.z)
    # Browser-side active selection cannot change the worker's immutable run key.
    w.page = browser(w)
    expect(w.page.get_by_role("heading", name="Project activity")).to_be_visible()
    w.page.get_by_label("Company", exact=True).select_option(w.b)
    expect(w.page.get_by_role("combobox", name="Project", exact=True)).to_have_value(w.z)


@when("the provider returns the result and its final receipt for that call")
def returned(w):
    w.ledger.settle(*w.key, "fund-call", "provider-receipt-fund", "actual-model", 80, 10, 12, "0.12")
    w.eng.finish(*w.key, w.claim["token"], "propose", w.scope("Show the Fund's private result"))


@then("the result and charge belong to the original Fund run and agent")
def original_run(w):
    detail = w.detail()
    assert detail["proposal"]["outcome"] == "Show the Fund's private result"
    receipt = w.endpoint("GET", "budget")["receipts"][0]
    assert (
        receipt["project"],
        receipt["run_id"],
        receipt["agent"],
        receipt["receipt_id"],
    ) == (w.x, w.key[2], "PM", "provider-receipt-fund")
    assert Decimal(receipt["estimated_usd"]) == Decimal("0.12")


@then("Tax's run history and spending total are unchanged")
def same_history(w):
    tax = w.endpoint("GET", "workspace", project=w.z)
    assert w.before["initiatives"] == tax["initiatives"] == []
    assert w.before["budget"]["estimated_usd"] == tax["budget"]["estimated_usd"] == "0.000000"
    assert tax["budget"]["receipts"] == []
