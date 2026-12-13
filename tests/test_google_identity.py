"""Exercise Google's authorization-code callback using a local signing key and token issuer."""

import base64
import contextlib
import hashlib
import io
import json
import os
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from factory import db
from factory.app import app
from factory.identity import invited_person


class GoogleIdentityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "DARKROOM_DATA": temp,
                    "DARKROOM_ORIGIN": "https://factory.example",
                    "DARKROOM_GOOGLE_CLIENT_ID": "factory-client",
                    "DARKROOM_GOOGLE_CLIENT_SECRET": "test-only",
                },
            )
        )
        self.client = self.enterContext(
            TestClient(app, base_url="https://factory.example", follow_redirects=False)
        )
        self.enterContext(
            patch(
                "factory.identity.google_keys.get_signing_key_from_jwt",
                return_value=SimpleNamespace(key=self.key.public_key()),
            )
        )
        with contextlib.closing(db.connect()) as conn, db.write(conn):
            invited_person(conn, "founder@example.org", owner=True)

    def exchange(self, email="founder@example.org", **changes):
        redirect = self.client.get("/auth/login")
        query = parse_qs(urlsplit(redirect.headers["Location"]).query)
        self.assertEqual(
            query["redirect_uri"], ["https://factory.example/auth/callback"]
        )

        def exchange(request, timeout):
            payload = parse_qs(request.data.decode())
            self.assertEqual(
                set(payload),
                {
                    "client_id",
                    "client_secret",
                    "code",
                    "code_verifier",
                    "redirect_uri",
                    "grant_type",
                },
            )
            computed = (
                base64.urlsafe_b64encode(
                    hashlib.sha256(payload["code_verifier"][0].encode()).digest()
                )
                .decode()
                .rstrip("=")
            )
            self.assertEqual(computed, query["code_challenge"][0])
            claims = {
                "iss": "https://accounts.google.com",
                "sub": "subject-1",
                "aud": "factory-client",
                "iat": int(time.time()),
                "exp": int(time.time()) + 600,
                "email": email,
                "email_verified": True,
                "nonce": query["nonce"][0],
                **changes,
            }
            signed = jwt.encode(
                claims, self.key, algorithm="RS256", headers={"kid": "fixture"}
            )
            return io.BytesIO(json.dumps({"id_token": signed}).encode())

        callback = "/auth/callback?state=" + query["state"][0] + "&code=fixture"
        with patch("factory.identity.request.urlopen", side_effect=exchange):
            return self.client.get(callback), callback

    def test_google_callback_uses_membership_pkce_nonce_and_one_time_state(self):
        result, callback = self.exchange()
        self.assertEqual(result.status_code, 303)
        session = self.client.get("/api/session").json()
        self.assertEqual(session["user"]["email"], "founder@example.org")
        self.assertEqual(self.client.get(callback).status_code, 400)
        self.assertEqual(
            self.client.post("/api/companies", json={"name": "Studio"}).status_code, 403
        )
        self.assertEqual(
            self.client.post(
                "/api/companies",
                json={"name": "Studio"},
                headers={"X-CSRF-Token": session["csrf_token"]},
            ).status_code,
            200,
        )
        _, _ = self.exchange()
        self.assertEqual(
            self.client.get("/api/session").json()["user"]["id"], session["user"]["id"]
        )

    def test_wrong_audience_or_nonce_is_refused(self):
        self.assertEqual(self.exchange(aud="different-project")[0].status_code, 401)
        self.assertEqual(self.exchange(nonce="different-attempt")[0].status_code, 403)

    def test_external_tester_and_unverified_email_do_not_gain_factory_membership(self):
        self.assertEqual(self.exchange(email="tester@example.org")[0].status_code, 403)
        self.assertEqual(self.exchange(email_verified=False)[0].status_code, 403)
        self.assertIsNone(self.client.get("/api/session").json()["user"])

    def test_native_access_requires_a_paired_session_even_for_operator(self):
        self.client.cookies.set("paperclip-default.session_token", "stale")
        self.assertEqual(self.client.get("/auth/board-access").status_code, 401)
        self.exchange()
        user = self.client.get("/api/session").json()["user"]
        with patch.dict(os.environ, {"DARKROOM_BOARD_OWNER": "someone-else"}):
            self.assertEqual(self.client.get("/auth/board-access").status_code, 403)
        with patch.dict(os.environ, {"DARKROOM_BOARD_OWNER": user["id"]}):
            self.assertEqual(self.client.get("/auth/board-access").status_code, 403)
            with patch("factory.board_auth.sign_in", return_value=("admin", "paired")):
                response = self.client.get("/auth/board?next=//external.example")
            self.assertEqual(response.headers["location"], "/")
            self.assertEqual(self.client.get("/auth/board-access").status_code, 200)
        csrf = self.client.get("/api/session").json()["csrf_token"]
        with patch.dict(os.environ, {"DARKROOM_BOARD_OWNER": user["id"]}):
            self.client.post("/auth/logout", headers={"X-CSRF-Token": csrf})
            self.assertEqual(self.client.get("/auth/board-access").status_code, 401)

    @patch.dict(os.environ, {"DARKROOM_BOARD_OWNER": "existing-owner"})
    def test_join_rejects_expiry_wrong_origin_and_foreign_links_before_lookup(self):
        path = "/invite/pcp_invite_" + "x" * 43
        origin = "https://factory.example"
        result, _ = self.exchange(email="member@example.org")
        self.assertEqual(result.headers["location"], "/auth/join")
        self.assertEqual(self.client.get("/auth/join").status_code, 200)
        self.assertNotIn("darkroom_session", self.client.cookies)
        self.assertIn("HttpOnly", result.headers["set-cookie"])
        self.assertIn("Secure", result.headers["set-cookie"])

        def send(value, site=origin):
            return self.client.post(
                "/auth/join", data={"invitation": value}, headers={"Origin": site}
            )

        with patch("factory.board_auth.invitation") as lookup:
            for value in (
                origin,
                "//example.org" + path,
                origin + "@other.example" + path,
                path + "?next=/",
                path + "#extra",
                path[:-1],
                path + "/more",
            ):
                self.assertEqual(send(value).status_code, 403)
            self.assertEqual(send(path, "https://other.example").status_code, 403)
            with contextlib.closing(db.connect()) as conn, db.write(conn):
                conn.execute("UPDATE board_joins SET expires=0")
            self.assertEqual(send(path).status_code, 403)
            self.assertIn("expired", self.client.get("/auth/join").text)
            lookup.assert_not_called()
        self.assertEqual(self.client.get("/auth/board-access").status_code, 401)

    @patch.dict(os.environ, {"DARKROOM_BOARD_OWNER": "existing-owner"})
    def test_join_can_retry_with_a_current_link_after_an_invalid_one(self):
        self.exchange(email="member@example.org")
        path = "/invite/pcp_invite_" + "x" * 43
        headers = {"Origin": "https://factory.example"}
        data = {"invitation": path + "/"}
        info = dict(
            inviteType="company_join", allowedJoinTypes="human", companyId="one"
        )
        with (
            patch(
                "factory.board_auth.invitation",
                side_effect=[
                    {},
                    dict(info, joinRequestStatus="pending"),
                    dict(info, allowedJoinTypes="agent"),
                    info,
                ],
            ),
            patch(
                "factory.board_auth.sign_in", return_value=("member", "paired")
            ) as register,
        ):
            for _ in range(3):
                r = self.client.post("/auth/join", headers=headers, data=data)
                self.assertEqual(r.status_code, 403)
                self.assertNotIn(path, r.text)
                register.assert_not_called()
            result = self.client.post("/auth/join", headers=headers, data=data)
            self.assertEqual(result.headers["location"], path)
            self.assertNotIn("darkroom_join", self.client.cookies)
            self.assertEqual(self.client.get("/auth/board-access").status_code, 200)
            register.assert_called_once()
