"""Exercise a verified visitor on the disposable stock board with slow invite data."""

import os
import re
import secrets
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from playwright.sync_api import expect

from factory import board_auth, db, identity
from factory.app import app


def check_invitation(root, url, api, browser, company):
    route = f"companies/{company['id']}/"
    invitation = api(
        "POST", route + "invites", dict(allowedJoinTypes="human", humanRole="viewer")
    )
    path = invitation["invitePath"]
    (root / "member-key").write_bytes(secrets.token_bytes(32))
    env = dict(
        DARKROOM_ORIGIN=url,
        DARKROOM_DATA=str(root / "visitor"),
        DARKROOM_BOARD_OWNER="owner",
        DARKROOM_GOOGLE_CLIENT_ID="test",
        DARKROOM_GOOGLE_CLIENT_SECRET="test",
        CREDENTIALS_DIRECTORY=str(root),
    )
    with (
        patch.dict(os.environ, env),
        patch.object(board_auth, "BASE", url),
        TestClient(app, base_url=url, follow_redirects=False) as client,
        closing(db.connect()) as conn,
    ):
        # The signed Google callback is covered separately. Start with verified claims.
        response = identity.complete_sign_in(
            conn, dict(email="viewer@example.org", sub="fixture", name="Viewer"), "/"
        )
        assert response.headers["location"] == "/auth/join"
        token = response.headers["set-cookie"].split(";", 1)[0].split("=", 1)[1]
        client.cookies.set(identity.join_cookie, token)
        assert client.get("/auth/join").status_code == 200
        result = client.post(
            "/auth/join", headers={"Origin": url}, data={"invitation": url + path}
        )
        assert result.status_code == 303 and result.headers["location"] == path
        assert client.get("/auth/board-access").status_code == 200
        cookie = client.cookies[board_auth.COOKIE]

    context = browser.new_context(viewport={"width": 390, "height": 844})
    context.add_cookies([dict(name=board_auth.COOKIE, value=cookie, url=url)])
    assert context.request.get(url + "/api/companies").json() == []
    page = context.new_page()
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
    waiting = []
    page.route(url + "/api/invites/" + invitation["token"], lambda r: waiting.append(r))
    with page.expect_response("**/api/auth/get-session") as session:
        page.goto(url + path, wait_until="domcontentloaded")
    assert session.value.ok
    page.wait_for_timeout(500)
    assert waiting
    page.unroute(url + "/api/invites/" + invitation["token"])
    with page.expect_response("**/accept", timeout=12000) as accepted:
        waiting[0].continue_()
    assert accepted.value.ok
    expect(page.get_by_text("Invite not found", exact=True)).to_have_count(0)
    visible = context.request.get(url + "/api/companies").json()
    assert [row["id"] for row in visible] == [company["id"]]
    member = context.request.get(url + "/api/auth/get-session").json()["user"]
    roles = [
        m["membershipRole"]
        for m in api("GET", route + "members")["members"]
        if m["principalId"] == member["id"]
    ]
    assert roles == ["viewer"]
    with patch.object(board_auth, "BASE", url):
        assert not board_auth.human_invitation(path)
    context.close()
    print(
        "Slow invite resolved to exactly one Viewer membership on the native board.",
        flush=True,
    )
