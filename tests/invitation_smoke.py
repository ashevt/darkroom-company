"""Use the real email forms and permissions on a disposable stock Paperclip server."""

import re
import secrets
from pathlib import Path

from playwright.sync_api import expect


def check_invitation(url, api, browser, company):
    route = f"companies/{company['id']}/"
    invitation = api(
        "POST", route + "invites", dict(allowedJoinTypes="human", humanRole="viewer")
    )
    path = invitation["invitePath"]
    email = "viewer@example.org"
    password = secrets.token_urlsafe(30)
    # The disposable server lacks nginx. Let Playwright apply its exact asset
    # filter, including on repeat visits where a service worker can bypass routes.
    context = browser.new_context(
        service_workers="block", viewport={"width": 390, "height": 844}
    )
    page = context.new_page()
    page.set_default_timeout(14000)
    page.route(
        "**/*",
        lambda r: r.continue_() if r.request.url.startswith(url + "/") else r.abort(),
    )
    config = Path(__file__).resolve().parents[1] / "deploy/host/paperclip.nginx"
    asset, before, after = re.search(
        r"location = (/assets/InviteLanding-[\w-]+\.js) [^}]*sub_filter '([^']+)' '([^']+)'",
        config.read_text(),
    ).groups()

    def apply_guard(route):
        response = route.fetch()
        source = response.text()
        assert source.count(before) == 1
        route.fulfill(response=response, body=source.replace(before, after, 1))

    page.route(url + asset, apply_guard)

    def credentials(form):
        form.locator('input[type="email"]').fill(email)
        form.locator('input[type="password"]').fill(password)
        form.locator('button[type="submit"]').click()

    def sign_out():
        assert context.request.post(
            url + "/api/auth/sign-out", headers={"Origin": url}, data={}
        ).ok
        assert context.request.get(url + "/api/companies").status in (401, 403)

    # Registration must work directly from a human invitation in a clean browser.
    page.goto(url + path)
    form = page.get_by_test_id("invite-inline-auth")
    form.locator('input[autocomplete="name"]').fill("Viewer")
    with page.expect_response("**/accept") as accepted:
        credentials(form)
    assert accepted.value.ok
    assert not any(c["name"].startswith("darkroom_") for c in context.cookies())
    visible = context.request.get(url + "/api/companies").json()
    assert [row["id"] for row in visible] == [company["id"]]
    member = context.request.get(url + "/api/auth/get-session").json()["user"]
    roles = [
        m["membershipRole"]
        for m in api("GET", route + "members")["members"]
        if m["principalId"] == member["id"]
    ]
    assert roles == ["viewer"]
    sign_out()
    # Paperclip keeps an accepted summary. A different account cannot reuse the link.
    outsider = browser.new_context()
    assert outsider.request.post(
        url + "/api/auth/sign-up/email",
        headers={"Origin": url},
        data=dict(
            name="Other", email="other@example.org", password=secrets.token_urlsafe(30)
        ),
    ).ok
    assert (
        outsider.request.post(
            url + "/api/invites/" + invitation["token"] + "/accept",
            headers={"Origin": url},
            data={"requestType": "human"},
        ).status
        == 404
    )
    assert outsider.request.get(url + "/api/companies").json() == []
    outsider.close()
    page.goto(url + "/")
    expect(page.locator('input[type="email"]')).to_be_visible()
    with page.expect_response("**/api/auth/sign-in/email") as signed_in:
        credentials(page)
    assert signed_in.value.ok
    assert (
        context.request.get(url + "/api/auth/get-session").json()["user"]["id"]
        == member["id"]
    )
    assert [c["id"] for c in context.request.get(url + "/api/companies").json()] == [
        company["id"]
    ]
    print(
        "Native registration, Viewer membership, sign-out and return passed.",
        flush=True,
    )

    # An existing account must wait for a second invitation even on a slow connection.
    other = api("POST", "companies", {"name": "Second workshop"})
    other_path = f"companies/{other['id']}/"
    assert context.request.get(url + "/api/" + other_path + "members").status in (
        403,
        404,
    )
    agent = api("POST", other_path + "invites", dict(allowedJoinTypes="agent"))
    refused = context.request.post(
        url + "/api/invites/" + agent["token"] + "/accept",
        headers={"Origin": url},
        data={"requestType": "human"},
    )
    assert refused.status == 400
    assert [c["id"] for c in context.request.get(url + "/api/companies").json()] == [
        company["id"]
    ]
    invitation = api(
        "POST",
        other_path + "invites",
        dict(allowedJoinTypes="human", humanRole="viewer"),
    )
    path = invitation["invitePath"]
    waiting = []
    page.route(url + "/api/invites/" + invitation["token"], lambda r: waiting.append(r))
    with page.expect_response("**/api/auth/get-session") as session:
        page.goto(url + path, wait_until="domcontentloaded")
    assert session.value.ok
    page.wait_for_timeout(500)
    assert waiting
    page.unroute(url + "/api/invites/" + invitation["token"])
    with page.expect_response("**/accept", timeout=12000) as accepted:
        for pending in waiting:
            pending.continue_()
    assert accepted.value.ok
    expect(page.get_by_text("Invite not found", exact=True)).to_have_count(0)
    assert {c["id"] for c in context.request.get(url + "/api/companies").json()} == {
        company["id"],
        other["id"],
    }
    context.close()
    print("Agent-only refusal and delayed second company invite passed.", flush=True)
