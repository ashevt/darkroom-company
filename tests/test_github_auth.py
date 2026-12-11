"""Product GitHub credentials, scoped writes and idempotent adoption."""

import base64
import json
import os
import time
import unittest
from datetime import UTC, datetime
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from factory import github_auth
from factory.github_auth import GitHubCredentials, GitHubGrantError, selected_repository
from factory.product_providers import GitHub, ProvisionError


def fixture_binding(**changes):
    return dict(
        {
            "company_id": "company",
            "project_id": "tax",
            "repository_id": 321,
            "full_name": "owner/product",
        },
        **changes,
    )


class InstallationCredentials(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def setUp(self):
        self.clock = int(time.time())
        self.enterContext(patch("factory.github_auth.time.time", side_effect=lambda: self.clock))
        key = self.key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "DARKROOM_GITHUB_APP_ID": "123",
                    "DARKROOM_GITHUB_INSTALLATION_ID": "456",
                    "DARKROOM_GITHUB_APP_PRIVATE_KEY_B64": base64.b64encode(key).decode(),
                    "GH_TOKEN": "ambient-never-share",
                },
                clear=True,
            )
        )
        self.bodies = []
        github_auth._tokens.clear()
        self.addCleanup(github_auth._tokens.clear)

    def issue(self, provider, url, method, body, headers):
        self.assertEqual(url, "https://api.github.com/app/installations/456/access_tokens")
        self.assertEqual(method, "POST")
        claims = jwt.decode(
            headers["Authorization"].removeprefix("Bearer "),
            self.key.public_key(),
            algorithms=["RS256"],
            options={"verify_exp": False, "verify_iat": False},
        )
        self.assertEqual(claims, {"iss": "123", "iat": self.clock - 60, "exp": self.clock + 540})
        self.bodies.append(body)
        return {
            "token": "synthetic-" + str(len(self.bodies)),
            "expires_at": datetime.fromtimestamp(self.clock + 3600, UTC).isoformat(),
        }

    def test_installation_tokens_are_scoped_shared_and_rotated(self):
        one = GitHubCredentials()
        first = one.get(self.issue, "321")
        self.assertEqual(first, GitHubCredentials().get(self.issue, "321"))
        self.assertEqual(
            self.bodies,
            [
                {
                    "permissions": {
                        "metadata": "read",
                        "contents": "write",
                        "pull_requests": "write",
                    },
                    "repository_ids": [321],
                }
            ],
        )
        self.assertNotEqual(first, one.get(self.issue, "322"))
        self.assertNotEqual(first, one.get(self.issue, provision=True))
        self.assertEqual(
            self.bodies[-1],
            {"permissions": {"metadata": "read", "administration": "write"}},
        )
        self.clock += 3301
        self.assertNotEqual(first, one.get(self.issue, 321))

    def test_only_confirmed_unauthorized_response_refreshes_and_retries(self):
        service = GitHub()
        calls = []

        def call(provider, url, method, body, headers):
            if url.endswith("/access_tokens"):
                return self.issue(provider, url, method, body, headers)
            calls.append(headers["Authorization"])
            if len(calls) == 1:
                raise ProvisionError("expired", provider="GitHub", code=401)
            return {"object": {"sha": "revision"}}

        with patch("factory.product_providers.request", side_effect=call):
            self.assertEqual(
                service.head({"id": "321", "full_name": "owner/product"}, "main"),
                "revision",
            )
        self.assertEqual(calls, ["Bearer synthetic-1", "Bearer synthetic-2"])
        self.assertEqual(self.bodies[0], self.bodies[1])

    def test_ignore_ambient_git_login_and_fail_closed_for_unbound_mutations(self):
        with (
            patch.dict(
                os.environ,
                {"GH_TOKEN": "not-a-grant", "GITHUB_TOKEN": "not-a-grant"},
                clear=True,
            ),
            self.assertRaises(GitHubGrantError),
        ):
            GitHubCredentials().get(self.issue)
        with self.assertRaises(ProvisionError) as error:
            GitHub().api("/repos/owner/unbound/pulls", "POST", {})
        self.assertEqual(error.exception.code, 403)
        self.assertEqual(self.bodies, [])


class EmptyRepositoryBinding(unittest.TestCase):
    def setUp(self):
        self.binding = fixture_binding()
        self.enterContext(
            patch.dict(
                os.environ,
                {"DARKROOM_GITHUB_REPOSITORIES": json.dumps([self.binding])},
                clear=True,
            )
        )
        self.service = GitHub(token="synthetic", owner="owner")
        self.repo = {
            "id": 321,
            "full_name": "owner/product",
            "html_url": "https://github.com/owner/product",
            "private": True,
            "default_branch": "main",
        }
        self.entry = None
        self.branches = []
        self.tags = []
        self.writes = []
        self.enterContext(patch.object(self.service, "api", side_effect=self.handle))

    def handle(self, path, method="GET", body=None):
        if path == "/repos/owner/product":
            return dict(self.repo)
        if path.endswith("branches?per_page=1"):
            return self.branches
        if path.endswith("tags?per_page=1"):
            return self.tags
        if path.endswith("contents/.darkroom-factory-binding"):
            if method == "PUT":
                self.writes.append(path)
                self.entry = {
                    "content": body["content"],
                    "type": "file",
                    "encoding": "base64",
                }
                return {}
            if self.entry:
                return self.entry
            raise ProvisionError("missing", code=404)
        self.fail("Unexpected repository operation")

    def test_empty_explicit_repository_once_and_only_in_its_project(self):
        self.assertIsNone(selected_repository("company", "other"))
        first = self.service.repository("company", "tax")
        self.branches = [{"name": "main"}]
        self.assertEqual(self.service.repository("company", "tax"), first)
        self.assertEqual(first["id"], "321")
        self.assertEqual(len(self.writes), 1)

    def test_nonempty_wrong_private_or_immutable_identity_is_preserved(self):
        for key, bad in [
            ("id", 999),
            ("private", False),
            ("archived", True),
            ("full_name", "owner/different"),
        ]:
            with (
                self.subTest(key=key),
                patch.dict(self.repo, {key: bad}),
                self.assertRaises(ProvisionError),
            ):
                self.service.repository("company", "tax")
        self.tags = [{"name": "v1"}]
        with self.assertRaisesRegex(ProvisionError, "empty"):
            self.service.repository("company", "tax")
        self.tags = []
        self.branches = [{"name": "existing"}]
        with self.assertRaisesRegex(ProvisionError, "empty"):
            self.service.repository("company", "tax")
        self.branches = []
        self.entry = {"content": "other-project", "type": "file", "encoding": "base64"}
        with self.assertRaisesRegex(ProvisionError, "scope"):
            self.service.repository("company", "tax")
        self.assertFalse(self.writes)

    def test_duplicate_repo_across_two_projects_is_rejected(self):
        with (
            patch.dict(
                os.environ,
                {
                    "DARKROOM_GITHUB_REPOSITORIES": json.dumps(
                        [self.binding, fixture_binding(project_id="other")]
                    )
                },
            ),
            self.assertRaises(GitHubGrantError),
        ):
            selected_repository("company", "tax")
