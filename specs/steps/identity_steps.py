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


def _sign_in(w, email):
    redirect = w.google.get("/auth/login")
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


@given("the factory listener is running alongside the native board")
def hosted_listener(w):
    w.stack.enter_context(patch.dict(os.environ, {"DARKROOM_NATIVE_BOARD": "1"}))
    w.listener = TestClient(app, follow_redirects=False)
    w.stack.callback(w.listener.close)


@when(r"a visitor requests (GET|POST) (/[^ ]+) from the factory listener", pattern=True)
def request_internal(w, method, path):
    w.internal_reply = w.listener.request(method, path)


@then("the legacy endpoint is unavailable and no factory session is issued")
def internal_refused(w):
    assert w.internal_reply.status_code == 404
    assert "set-cookie" not in w.internal_reply.headers
    assert "location" not in w.internal_reply.headers


@then("the internal health check still succeeds")
def internal_health(w):
    assert w.listener.get("/api/health").status_code == 200
