"""Supervisor credentials for project Git. No agent or browser receives the signing key."""

import base64
import binascii
import hashlib
import json
import os
import re
import threading
import time
from datetime import datetime

import jwt

# The process shares installation tokens across short-lived HTTP and worker adapters.
# Token keys include the signing key digest, installation, privilege and repository ID.
_tokens = {}
_lock = threading.Lock()
APP_FIELDS = (
    "DARKROOM_GITHUB_APP_ID",
    "DARKROOM_GITHUB_INSTALLATION_ID",
    "DARKROOM_GITHUB_APP_PRIVATE_KEY_B64",
)
FULL_NAME = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+\Z")


class GitHubGrantError(ValueError):
    pass


class GitHubCredentials:
    def __init__(self, token=None):
        self.static = token or os.getenv("DARKROOM_GITHUB_TOKEN")
        self.app_fields = tuple(os.getenv(key, "") for key in APP_FIELDS)
        # Dedicated explicit credentials passed by a caller take precedence over deployment config.
        self.app = not token and any(self.app_fields)

    def get(self, request, repo_id=None, *, provision=False, rejected=None):
        if not self.app:
            if self.static:
                return self.static
            raise GitHubGrantError("Configure the product GitHub App or a dedicated runtime token.")
        app_id, installation, encoded = self.app_fields
        if not app_id.isdecimal() or not installation.isdecimal() or not encoded:
            raise GitHubGrantError("Complete the GitHub App ID, installation ID and signing key settings.")
        if repo_id is not None and not re.fullmatch("[1-9][0-9]*", str(repo_id)):
            raise GitHubGrantError("The product requires an immutable GitHub repository ID.")
        key = (
            app_id,
            installation,
            hashlib.sha256(encoded.encode()).digest(),
            str(repo_id),
            provision,
        )
        with _lock:
            now = time.time()
            existing = _tokens.get(key)
            if existing and existing[1] > now + 300 and existing[0] != rejected:
                return existing[0]
            for idx, (_, expires) in list(_tokens.items()):
                if expires <= now + 300:
                    _tokens.pop(idx, None)
            try:
                private_key = base64.b64decode(encoded, validate=True)
                assertion = jwt.encode(
                    {"iss": app_id, "iat": int(now) - 60, "exp": int(now) + 540},
                    private_key,
                    algorithm="RS256",
                )
            except (ValueError, TypeError, binascii.Error, jwt.PyJWTError):
                raise GitHubGrantError("The GitHub App RSA signing key could not be used.") from None
            permissions = {"metadata": "read"}
            payload = {"permissions": permissions}
            if provision:
                permissions["administration"] = "write"
            elif repo_id is not None:
                permissions.update(contents="write", pull_requests="write")
                payload["repository_ids"] = [int(repo_id)]
            response = request(
                "GitHub",
                f"https://api.github.com/app/installations/{installation}/access_tokens",
                "POST",
                payload,
                {
                    "Authorization": "Bearer " + assertion,
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "darkroom-factory",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
            )
            try:
                token = response["token"]
                expires = datetime.fromisoformat(response["expires_at"]).timestamp()
                if not isinstance(token, str) or not token or expires <= now + 300:
                    raise ValueError
            except (KeyError, TypeError, AttributeError, ValueError):
                raise GitHubGrantError("GitHub did not issue a usable installation token.") from None
            _tokens[key] = (token, expires)
            return token


def selected_repository(company, project):
    raw = os.getenv("DARKROOM_GITHUB_REPOSITORIES")
    if not raw:
        return None
    invalid = "Review the company/project coordinates and unique GitHub repository IDs in the bindings."
    try:
        rows = json.loads(raw)
        if not isinstance(rows, list):
            raise TypeError
        coordinates, ids, names = set(), set(), set()
        selected = None
        for row in rows:
            scope = (row["company_id"], row["project_id"])
            rid, name = str(row["repository_id"]), row["full_name"]
            if (
                not all(isinstance(part, str) and part for part in scope)
                or not FULL_NAME.fullmatch(name)
                or name.split("/")[1] in (".", "..")
                or not re.fullmatch("[1-9][0-9]*", rid)
                or scope in coordinates
                or rid in ids
                or name.lower() in names
            ):
                raise ValueError
            coordinates.add(scope)
            ids.add(rid)
            names.add(name.lower())
            if scope == (company, project):
                selected = (name, rid)
        return selected
    except (ValueError, TypeError, KeyError):
        raise GitHubGrantError(invalid) from None
