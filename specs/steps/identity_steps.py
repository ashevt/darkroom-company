"""A signed local Google token exercises the same callback and membership lookup as a live login."""

import io
import json
import os
import time
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from factory.app import app

from . import given, then, when


def _invite(w):
    w.provider_fixture = True
    w.stack.enter_context(
        patch.dict(
            os.environ,
            {
                "DARKROOM_GOOGLE_CLIENT_ID": "test-factory",
                "DARKROOM_GOOGLE_CLIENT_SECRET": "test-secret",
                "DARKROOM_ORIGIN": "https://factory.invalid",
            },
        )
    )
    w.google = TestClient(
        app, base_url="https://factory.invalid", follow_redirects=False
    )
    w.stack.callback(w.google.close)
    w.keypair = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    w.stack.enter_context(
        patch(
            "factory.identity.google_keys.get_signing_key_from_jwt",
            return_value=SimpleNamespace(key=w.keypair.public_key()),
        )
    )
    w.request(
        "POST",
        "/api/companies/" + w.a + "/invitations",
        data={"email": "lena@example.invalid"},
    )


def _sign_in(w, email, destination="/"):
    redirect = w.google.get("/auth/login", params={"next": destination})
    params = parse_qs(urlsplit(redirect.headers["location"]).query)
    assert params["scope"] == ["openid email profile"]
    now = int(time.time())
    claims = {
        "iss": "https://accounts.google.com",
        "sub": "google:" + email,
        "email": email,
        "email_verified": True,
        "iat": now,
        "exp": now + 120,
        "aud": "test-factory",
        "nonce": params["nonce"][0],
    }
    token = jwt.encode(
        claims, w.keypair, algorithm="RS256", headers={"kid": "synthetic"}
    )
    with patch(
        "factory.identity.request.urlopen",
        return_value=io.BytesIO(json.dumps({"id_token": token}).encode()),
    ):
        w.google_reply = w.google.get(
            "/auth/callback", params={"code": "test-code", "state": params["state"][0]}
        )


@given("Lena holds an invitation to A for her verified Google address")
@given("the invitation to A is addressed to Lena")
def invitation(w):
    _invite(w)


@when("Lena signs in to the factory through Google")
@when("Lena signs in with the same Google identity")
def login(w):
    _sign_in(w, "lena@example.invalid")


@then("Lena has one membership in A")
def membership(w):
    assert w.google_reply.status_code == 303
    assert [c["id"] for c in w.google.get("/api/companies").json()["companies"]] == [
        w.a
    ]
    assert (
        w.db.execute(
            "SELECT COUNT(*) FROM company_members WHERE company=? AND user_id='lena'",
            (w.a,),
        ).fetchone()[0]
        == 1
    )


@when("a friend opens it and signs in with their own verified address")
def wrong_account(w):
    _sign_in(w, "friend@example.invalid")


@then("the friend gains no membership and sees no projects in A")
def denied(w):
    assert w.google_reply.status_code == 403
    assert w.google.get("/api/companies/" + w.a + "/projects").status_code == 401
    assert (
        w.db.execute(
            "SELECT COUNT(*) FROM people WHERE email='friend@example.invalid'"
        ).fetchone()[0]
        == 0
    )


@given("Lena accepted an invitation to A and has open tasks")
def earlier_sign_in(w):
    _invite(w)
    _sign_in(w, "lena@example.invalid")
    w.original_person = w.google.get("/api/session").json()["user"]["id"]
    w.start(person="lena")
    w.google.cookies.clear()


@then("the original account opens with its membership and accessible tasks")
def return_to_run(w):
    membership(w)
    assert w.google.get("/api/session").json()["user"]["id"] == w.original_person
    detail = w.google.get(f"/api/projects/{w.x}/initiatives/{w.run['id']}").json()
    assert detail["owner_id"] == w.original_person and detail["status"] == "queued"


def native_invitation(w, allowed):
    _invite(w)
    w.stack.enter_context(patch.dict(os.environ, {"DARKROOM_BOARD_OWNER": "founder"}))
    w.invite = "/invite/pcp_invite_" + "a" * 43
    w.invite_type = allowed


@given("an unused Paperclip invitation for a person")
def native_human(w):
    native_invitation(w, "human")


@given("a Paperclip invitation limited to agents")
def native_agent(w):
    native_invitation(w, "agent")


@when("a new teammate signs in through Google from the invitation")
def sign_in_native(w):
    _native_responses(w)
    _sign_in(w, "peer@example.invalid", w.invite)


def _native_responses(w):
    w.lookup = w.stack.enter_context(
        patch(
            "factory.board_auth.invitation",
            return_value={
                "inviteType": "company_join",
                "allowedJoinTypes": w.invite_type,
                "companyId": "first",
            },
        )
    )
    w.personal = w.stack.enter_context(
        patch(
            "factory.board_auth.sign_in",
            return_value=("personal-id", "personal-session"),
        )
    )


@given("a teammate reached the board home without the link after Google verification")
def board_home(w):
    native_invitation(w, "human")
    _native_responses(w)
    _sign_in(w, "peer@example.invalid")
    assert w.google_reply.status_code == 303
    assert w.google_reply.headers["location"] == "/auth/join"
    screen = w.google.get("/auth/join")
    assert (
        "Paperclip invitation" in screen.text and 'action="/auth/join"' in screen.text
    )
    assert screen.headers["cache-control"] == "no-store"
    assert w.google.get("/auth/board-access").status_code == 401
    w.personal.assert_not_called()
    w.lookup.assert_not_called()
    w.resume = w.google.cookies["darkroom_join"]


def _paste(w, host="https://factory.invalid"):
    return w.google.post(
        "/auth/join",
        headers={"Origin": "https://factory.invalid"},
        data={"invitation": host + w.invite},
    )


@when("the teammate pastes the original invitation from this host")
def resume(w):
    w.google_reply = _paste(w)
    w.lookup.assert_called_once_with(w.invite)


@when("the teammate pastes a link from a different host")
def wrong_host(w):
    w.google_reply = _paste(w, "https://factory.invalid.other.invalid")


@then("no invitation was looked up")
def no_lookup(w):
    w.lookup.assert_not_called()


@then("the continuation cannot be used a second time")
def cannot_replay(w):
    w.google.cookies.clear()
    w.google.cookies.set("darkroom_join", w.resume)
    assert _paste(w).status_code == 403
    assert w.google.get("/auth/board-access").status_code == 401
    w.personal.assert_called_once()


@then("the teammate returns to the native invitation with a personal session")
def native_session(w):
    assert w.google_reply.status_code == 303
    assert w.google_reply.headers["location"] == w.invite
    assert w.personal.call_args.args[0]["email"] == "peer@example.invalid"
    assert w.google.get("/auth/board-access").status_code == 200


@then("the operator cookie cannot replace that session")
def wrong_cookie(w):
    w.google.cookies.delete("paperclip-default.session_token")
    w.google.cookies.set("paperclip-default.session_token", "operator-session")
    assert w.google.get("/auth/board-access").status_code == 403


@then("no personal board session is issued")
def no_native(w):
    assert w.google_reply.status_code == 403
    w.personal.assert_not_called()
    assert w.google.get("/auth/board-access").status_code == 401


@then("the internal service does not serve the legacy workspace")
def no_legacy_workspace(w):
    for path in ("/", "/static/index.html", "/api/companies"):
        assert w.google.get(path).status_code == 404, path
    assert w.google.get("/api/health").status_code == 200
