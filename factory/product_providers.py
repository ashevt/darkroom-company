"""Supervisor-only HTTPS adapters for isolated product repositories and previews."""

import base64
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta

from .github_auth import GitHubCredentials, GitHubGrantError, selected_repository


class ProvisionError(Exception):
    def __init__(self, message, *, provider="", code=409):
        super().__init__(message)
        self.provider = provider
        self.code = code


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(provider, url, method="GET", body=None, headers=None):
    """Never forward credentials across redirects or include provider error text in evidence."""
    payload = (
        json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    )
    req = urllib.request.Request(
        url,
        data=payload,
        method=method,
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with urllib.request.build_opener(_NoRedirect()).open(
            req, timeout=30
        ) as response:
            data = response.read(16_000_001)
            if len(data) > 16_000_000:
                raise ProvisionError(
                    f"{provider} response exceeded the size limit.", provider=provider
                )
            return json.loads(data) if data else {}
    except urllib.error.HTTPError as exc:
        raise ProvisionError(
            f"{provider} returned HTTP {exc.code}.", provider=provider, code=exc.code
        ) from None
    except (OSError, ValueError):
        raise ProvisionError(
            f"{provider} response was unavailable.", provider=provider, code=503
        ) from None


def optional(call, *args):
    try:
        return call(*args)
    except ProvisionError as exc:
        if exc.code != 404:
            raise


def marker(company, project):
    return hashlib.sha256(
        json.dumps([company, project], separators=(",", ":")).encode()
    ).hexdigest()[:24]


def slug(company, project):
    hint = (
        re.sub(r"[^a-z0-9]+", "-", str(project).lower()).strip("-")[:20].strip("-")
        or "project"
    )
    return f"darkroom-{hint}-{marker(company, project)[:12]}"


def safe_path(path):
    return (
        isinstance(path, str)
        and 0 < len(path) < 240
        and re.fullmatch(r"[A-Za-z0-9_./ -]+", path) is not None
        and all(
            part and part not in (".", "..") and not part.startswith(".")
            for part in path.split("/")
        )
    )


def product_file(path):
    return safe_path(path) and (
        path in ("README.md", "AGENTS.md", "knowledge/AGENTS.md")
        or path.startswith(("docs/", "roles/", "specs/", "public/", "database/"))
    )


def encode(part):
    return urllib.parse.quote(part, safe="")


class GitHub:
    def __init__(self, token=None, owner=None):
        self.credentials = GitHubCredentials(token)
        self.owner = owner or os.getenv("DARKROOM_GITHUB_OWNER")
        self.repository_ids = {}

    def token_for(self, repo_id=None, *, provision=False, rejected=None):
        try:
            return self.credentials.get(
                request, repo_id, provision=provision, rejected=rejected
            )
        except GitHubGrantError as exc:
            raise ProvisionError(str(exc), provider="GitHub", code=401) from None

    def api(self, path, method="GET", body=None):
        match = re.match(r"^/repos/([^/]+/[^/?]+)(/|\?|$)", path)
        rid = self.repository_ids.get(match[1].lower()) if match else None
        is_create = method == "POST" and bool(
            re.fullmatch("/orgs/[A-Za-z0-9-]+/repos", path)
        )
        if self.credentials.app and method != "GET" and not rid and not is_create:
            raise ProvisionError(
                "This GitHub operation needs a bound product repository.",
                provider="GitHub",
                code=403,
            )
        token = self.token_for(rid, provision=is_create)

        def send(token):
            return request(
                "GitHub",
                "https://api.github.com" + path,
                method,
                body,
                {
                    "Authorization": "Bearer " + token,
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "darkroom-factory",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
            )

        try:
            return send(token)
        except ProvisionError as exc:
            if not self.credentials.app or exc.code != 401:
                raise
        return send(self.token_for(rid, provision=is_create, rejected=token))

    def repository(self, company, project):
        try:
            selected = selected_repository(company, project)
        except GitHubGrantError as exc:
            raise ProvisionError(str(exc), provider="GitHub", code=422) from None
        if selected:
            return self._adopt(company, project, *selected)
        if self.credentials.app and not self.owner:
            raise ProvisionError(
                "Set the GitHub organization that owns product repositories.",
                provider="GitHub",
                code=422,
            )
        user = self.api("/user")["login"] if not self.owner else self.owner
        if not re.fullmatch("[A-Za-z0-9-]+", user):
            raise ProvisionError("Invalid configured GitHub owner.")
        name = slug(company, project)
        description = "Darkroom product " + marker(company, project)
        full_name = f"{user}/{name}"
        path = "/repos/" + full_name
        repo = optional(self.api, path)
        if not repo:
            owner = self.api("/users/" + encode(user))
            if self.credentials.app and owner["type"] != "Organization":
                raise ProvisionError(
                    "Bind an empty private repository in this personal account or install the App in a product organization.",
                    provider="GitHub",
                    code=403,
                )
            endpoint = (
                "/orgs/" + encode(user) + "/repos"
                if owner["type"] == "Organization"
                else "/user/repos"
            )
            if (
                owner["type"] != "Organization"
                and self.api("/user")["login"].lower() != user.lower()
            ):
                raise ProvisionError(
                    "Personal repositories require the selected owner's own provisioning grant.",
                    provider="GitHub",
                )
            try:
                repo = self.api(
                    endpoint,
                    "POST",
                    {
                        "name": name,
                        "private": True,
                        "auto_init": True,
                        "description": description,
                        "has_wiki": False,
                    },
                )
            except ProvisionError as exc:
                if exc.code != 422:
                    raise
                repo = self.api(path)
        if (
            not repo.get("private")
            or repo["full_name"].lower() != full_name.lower()
            or repo.get("description") != description
        ):
            raise ProvisionError(
                "Repository name is occupied or its scope marker changed.",
                provider="GitHub",
            )
        return self._binding(repo)

    def _adopt(self, company, project, full_name, rid):
        if self.owner and full_name.split("/")[0].lower() != self.owner.lower():
            raise ProvisionError(
                "The bound repository owner does not match the configured owner.",
                provider="GitHub",
                code=403,
            )
        self.repository_ids[full_name.lower()] = rid
        path = "/repos/" + full_name
        repo = self.api(path)
        if (
            not repo.get("private")
            or repo.get("archived")
            or repo.get("disabled")
            or repo.get("full_name", "").lower() != full_name.lower()
            or str(repo.get("id")) != rid
        ):
            raise ProvisionError(
                "The private product repository could not be verified by name and immutable ID.",
                provider="GitHub",
                code=403,
            )
        entry = path + "/contents/.darkroom-factory-binding"
        expected = base64.b64encode((marker(company, project) + "\n").encode()).decode()

        def claimed():
            item = optional(self.api, entry)
            if item is None:
                return False
            if (
                item.get("type") != "file"
                or item.get("encoding") != "base64"
                or "".join(item.get("content", "").split()) != expected
            ):
                raise ProvisionError(
                    "This repository belongs to another scope.",
                    provider="GitHub",
                    code=409,
                )
            return True

        if not claimed():
            if self.api(path + "/branches?per_page=1") or self.api(
                path + "/tags?per_page=1"
            ):
                raise ProvisionError(
                    "An explicit product repository must be empty on its first binding.",
                    provider="GitHub",
                    code=409,
                )
            try:
                self.api(
                    entry,
                    "PUT",
                    {"message": "Bind private product repository", "content": expected},
                )
            except ProvisionError as exc:
                if exc.code not in (409, 422) or not claimed():
                    raise
            if not claimed():
                raise ProvisionError(
                    "The repository binding could not be verified.", provider="GitHub"
                )
        return self._binding(repo)

    def _binding(self, repo):
        self.repository_ids[repo["full_name"].lower()] = str(repo["id"])
        return {
            "id": str(repo["id"]),
            "full_name": repo["full_name"],
            "url": repo["html_url"],
            "default_branch": repo["default_branch"],
            "backend": "github",
        }

    def head(self, repo, branch):
        ref = optional(self.api, self._path(repo) + "/git/ref/heads/" + encode(branch))
        return ref["object"]["sha"] if ref else None

    def _path(self, repo):
        if repo.get("id"):
            self.repository_ids[repo["full_name"].lower()] = str(repo["id"])
        return "/repos/" + repo["full_name"]

    def tree(self, repo, revision):
        path = self._path(repo)
        commit = self.api(f"{path}/git/commits/{revision}")
        tree = self.api(f"{path}/git/trees/{commit['tree']['sha']}?recursive=1")
        if tree.get("truncated"):
            raise ProvisionError(
                "Product tree exceeds the supported snapshot size.", provider="GitHub"
            )
        return commit, tree["tree"]

    def read(self, repo, revision):
        _, rows = self.tree(repo, revision)
        files = [
            item
            for item in rows
            if product_file(item["path"])
            and item["type"] == "blob"
            and item["mode"] == "100644"
        ]
        if len(files) > 180 or sum(entry.get("size", 0) for entry in files) > 2_000_000:
            raise ProvisionError(
                "Product exceeds the supported text snapshot size.", provider="GitHub"
            )
        result = {}
        for entry in files:
            blob = self.api(self._path(repo) + "/git/blobs/" + entry["sha"])
            try:
                result[entry["path"]] = base64.b64decode(blob["content"]).decode(
                    "utf-8"
                )
            except (ValueError, KeyError, UnicodeError):
                raise ProvisionError(
                    "This product profile supports UTF-8 text files.", provider="GitHub"
                ) from None
        return result

    def change(self, repo, branch, base, changes, message, op):
        """Compare-and-swap a run branch. Deterministic Git objects recover lost ref replies."""
        path = self._path(repo)
        parent = self.api(f"{path}/git/commits/{base}")
        rows = [
            {
                "path": key,
                "type": "blob",
                "mode": "100644",
                **({"sha": None} if value is None else {"content": value}),
            }
            for key, value in sorted(changes.items())
        ]
        tree = self.api(
            f"{path}/git/trees",
            "POST",
            {"base_tree": parent["tree"]["sha"], "tree": rows},
        )
        if tree["sha"] == parent["tree"]["sha"]:
            raise ProvisionError("The submitted change has no effect on this revision.")
        when = datetime.fromisoformat(
            parent["committer"]["date"]
        ) + timedelta(seconds=1)
        actor = {
            "name": "Darkroom Factory",
            "email": "factory@users.noreply.github.com",
            "date": when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        commit = self.api(
            f"{path}/git/commits",
            "POST",
            {
                "message": message[:160] + "\n\nDarkroom-Operation: " + op,
                "tree": tree["sha"],
                "parents": [base],
                "author": actor,
                "committer": actor,
            },
        )
        revision = commit["sha"]
        head = self.head(repo, branch)
        if head == revision:
            return revision
        if head and head != base:
            raise ProvisionError(
                "The branch advanced; review the latest revision before retrying."
            )
        try:
            if head:
                self.api(
                    f"{path}/git/refs/heads/{encode(branch)}",
                    "PATCH",
                    {"sha": revision, "force": False},
                )
            else:
                self.api(
                    path + "/git/refs",
                    "POST",
                    {"ref": "refs/heads/" + branch, "sha": revision},
                )
        except ProvisionError:
            if self.head(repo, branch) != revision:
                raise
        return revision

    def pr(self, repo, branch, summary):
        path = self._path(repo)

        def existing():
            query = urllib.parse.urlencode(
                {
                    "head": repo["full_name"].split("/")[0] + ":" + branch,
                    "base": repo["default_branch"],
                    "state": "open",
                }
            )
            return self.api(path + "/pulls?" + query)

        found = existing()
        if found:
            return found[0]["html_url"]
        try:
            return self.api(
                path + "/pulls",
                "POST",
                {
                    "title": summary[:150],
                    "head": branch,
                    "base": repo["default_branch"],
                    "body": "Product revision for independent review.",
                },
            )["html_url"]
        except ProvisionError:
            found = existing()
            if not found:
                raise
            return found[0]["html_url"]

    def accept(self, repo, revision):
        self.api(
            self._path(repo) + "/git/refs/heads/" + encode(repo["default_branch"]),
            "PATCH",
            {"sha": revision, "force": False},
        )


class Vercel:
    def __init__(self, token=None, team=None):
        self.token = token or os.getenv("VERCEL_TOKEN")
        self.team = (
            team or os.getenv("VERCEL_TEAM_ID") or os.getenv("DARKROOM_VERCEL_TEAM_ID")
        )

    def api(self, path, method="GET", body=None, **query):
        if not self.token or not self.team:
            raise ProvisionError(
                "Connect the Vercel provisioner and select its team.",
                provider="Vercel",
                code=401,
            )
        suffix = urllib.parse.urlencode({**query, "teamId": self.team})
        return request(
            "Vercel",
            "https://api.vercel.com" + path + "?" + suffix,
            method,
            body,
            {"Authorization": "Bearer " + self.token},
        )

    def project(self, company, project, *, existing_only=False):
        name, scope = slug(company, project), marker(company, project)
        path = "/v9/projects/" + name
        current = self.api(path) if existing_only else optional(self.api, path)
        if not current and not existing_only:
            try:
                current = self.api(
                    "/v11/projects",
                    "POST",
                    {
                        "name": name,
                        "framework": None,
                        "environmentVariables": [
                            {
                                "key": "DARKROOM_SCOPE_ID",
                                "value": scope,
                                "type": "plain",
                                "target": ["preview"],
                            }
                        ],
                    },
                )
            except ProvisionError as exc:
                if exc.code not in (400, 409):
                    raise
                current = self.api(path)
        if current.get("accountId") != self.team or current.get("name") != name:
            raise ProvisionError(
                "Hosting project ownership could not be established.", provider="Vercel"
            )
        env = self.api("/v9/projects/" + current["id"] + "/env")
        if not any(
            e.get("key") == "DARKROOM_SCOPE_ID" and e.get("value") == scope
            for e in env.get("envs", [])
        ):
            raise ProvisionError(
                "Vercel project scope marker does not match the requested project.",
                provider="Vercel",
            )
        if current.get("link"):
            raise ProvisionError(
                "Project already has a Git release trigger; review its release policy.",
                provider="Vercel",
            )
        # This is a dedicated public demo project; product data remains behind its own Auth.
        if current.get("ssoProtection"):
            if existing_only:
                raise ProvisionError("Private staging target.", provider="Vercel")
            self.api(path, "PATCH", {"ssoProtection": None})
        return {"id": current["id"], "name": name, "team": self.team}

    def resolve_store(self, store_name):
        stores = self.api("/v1/storage/stores").get("stores", [])
        matches = [
            s
            for s in stores
            if s.get("name") == store_name and s.get("type") == "integration"
        ]
        if len(matches) != 1:
            raise ProvisionError(
                "The configured product store was not uniquely resolved.",
                provider="Supabase",
            )
        return matches[0]

    def store(self, project, store_name, expected_id=None, environment="preview"):
        store = self.resolve_store(store_name)
        if expected_id and expected_id != store["id"]:
            raise ProvisionError(
                "The selected store does not match the provisioned store ID.",
                provider="Supabase",
            )
        url = "/v1/storage/stores/" + encode(store["id"]) + "/connections"

        def is_linked():
            connections = self.api(url).get("connections", [])
            if any(c.get("projectId") != project["id"] for c in connections):
                raise ProvisionError(
                    "This store is already bound to another product.",
                    provider="Supabase",
                )
            return any(
                c.get("projectId") == project["id"]
                and environment in c.get("envVarEnvironments", [])
                for c in connections
            )

        if not is_linked():
            try:
                self.api(
                    url,
                    "POST",
                    {
                        "envVarEnvironments": [environment],
                        "projectId": project["id"],
                        "type": "integration",
                    },
                )
            except ProvisionError:
                if not is_linked():
                    raise
        if not is_linked():
            raise ProvisionError(
                "Vercel has not confirmed the store connection yet.",
                provider="Supabase",
                code=503,
            )
        return {
            "id": store["id"],
            "name": store_name,
            "status": store.get("status", "unknown"),
            "project_ref": store.get("externalResourceId"),
        }

    def free_product_store(self, project, grant):
        """Only Vercel's free-plan discovery path. Paid plan identifiers cannot be passed."""
        config = grant.get("installation_id", "")
        product = grant.get("product_id", "")
        if (
            set(grant) != {"installation_id", "product_id", "max_monthly_cents"}
            or type(grant.get("max_monthly_cents")) is not int
            or grant["max_monthly_cents"] != 0
        ):
            raise ProvisionError(
                "Use an explicit zero-dollar store grant; paid stores require separate provisioning.",
                provider="Supabase",
            )
        if not re.fullmatch(r"icfg_[A-Za-z0-9]+", config) or not re.fullmatch(
            r"iap_[A-Za-z0-9_]+", product
        ):
            raise ProvisionError(
                "Invalid Supabase installation or product grant.", provider="Supabase"
            )
        # Marketplace pricing may belong to the installation. Omitting a
        # resource plan on a paid installation still uses its paid plan.
        installations = self.api("/v2/integrations/configurations", view="account")
        selected = [
            row for row in installations
            if row.get("id") == config and row.get("teamId") == self.team
            and row.get("slug") == "supabase"
        ]
        plan = (selected[0].get("billingPlan") or {}) if len(selected) == 1 else {}
        if (
            plan.get("scope") != "installation"
            or plan.get("id") != "free"
            or plan.get("paymentMethodRequired") is not False
            or (selected[0].get("vendorBillingPlan") or {}).get("id") != "free"
        ):
            raise ProvisionError(
                "Confirm Marketplace pricing or bind an existing dedicated Supabase store.",
                provider="Supabase",
                code=422,
            )
        name = project["name"] + "-db"
        payload = {
            "name": name,
            "integrationConfigurationId": config,
            "integrationProductIdOrSlug": product,
            "externalId": project["id"],
            "source": "external",
        }
        created = self.api("/v1/storage/stores/integration/direct", "POST", payload)
        result = created.get("store") or created
        if not re.fullmatch(r"store_[A-Za-z0-9]+", str(result.get("id", ""))):
            raise ProvisionError(
                "The store creation is awaiting a provider receipt. Reconcile in Vercel.",
                provider="Supabase",
                code=503,
            )
        return {"id": result["id"], "name": name}

    def _selected_configuration(self, project, names):
        # Project membership alone is insufficient: each variable must originate in
        # the exact store bound to this project and have no Git branch override.
        if not project.get("store_id"):
            return {}
        env = self.api("/v9/projects/" + project["id"] + "/env").get("envs", [])
        selected = {}
        for entry in env:
            key = entry.get("key")
            if (
                key not in names
                or project.get("store_environment", "preview")
                not in entry.get("target", [])
                or entry.get("gitBranch")
                or (entry.get("contentHint") or {}).get("storeId")
                != project["store_id"]
            ):
                continue
            if key in selected:
                raise ProvisionError(
                    "The bound store has ambiguous environment settings.",
                    provider="Supabase",
                )
            selected[key] = self.api(
                "/v1/projects/" + project["id"] + "/env/" + encode(entry["id"]),
                decrypt="true",
            ).get("value", "")
        return selected

    def public_product_config(self, project):
        names = ("NEXT_PUBLIC_SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY")
        data = self._selected_configuration(project, names)
        url, key = (data.get(name, "") for name in names)
        if not re.fullmatch(
            r"https://[a-z0-9]{20}\.supabase\.co/?", url
        ) or not re.fullmatch(r"sb_publishable_[A-Za-z0-9_-]+", key):
            return {}
        return {"url": url.rstrip("/"), "publishableKey": key}

    def product_database_url(self, project):
        """Available to the trusted schema reconciler only. Never returned in project status."""
        return self._selected_configuration(project, {"POSTGRES_URL_NON_POOLING"}).get(
            "POSTGRES_URL_NON_POOLING", ""
        )

    def find_deployment(self, project, op, target):
        rows = self.api(
            "/v6/deployments",
            projectId=project["id"],
            limit=100,
            **{"meta-darkroomOperation": op},
        ).get("deployments", [])
        for row in rows:
            if row.get("meta", {}).get("darkroomOperation") == op and (
                (row.get("target") or "preview") in ("staging", "preview")
                if target == "preview"
                else row.get("target") == "production"
            ):
                return self.deployment(row.get("uid") or row["id"])
        return None

    def prepare_preview(self, project):
        """Absorb first-deploy promotion with a static, empty 404 on a dedicated project."""
        live = self.live_production(project)["deployment_id"]
        if live:
            return live
        if project.get("team") != self.team or not project["name"].startswith(
            "darkroom-"
        ):
            raise ProvisionError(
                "Check the dedicated staging target.", provider="Vercel"
            )
        operation = "darkroom-empty-v1-" + project["id"]
        rows = self.api("/v6/deployments", projectId=project["id"], limit=10)[
            "deployments"
        ]
        found = next(
            (
                r
                for r in rows
                if r.get("meta", {}).get("darkroomOperation") == operation
            ),
            None,
        )
        if found:
            identity = found.get("uid") or found["id"]
        else:
            marker = {
                "name": project["name"],
                "project": project["id"],
                "target": "staging",
                "files": [
                    {
                        "file": "404.html",
                        "data": "<!doctype html><title>404</title>",
                        "encoding": "utf-8",
                    }
                ],
                "projectSettings": {
                    "framework": None,
                    "buildCommand": "",
                    "installCommand": "",
                    "outputDirectory": ".",
                },
                "meta": {"darkroomOperation": operation},
            }
            identity = self.api("/v13/deployments", "POST", marker)["id"]
        for _ in range(30):
            dep = self.deployment(identity)
            if (
                dep.get("projectId") != project["id"]
                or dep.get("meta", {}).get("darkroomOperation") != operation
            ):
                break
            if dep.get("readyState") == "READY":
                active = self.live_production(project)["deployment_id"]
                if active == identity and dep.get("target") == "production":
                    return active
                if not active and dep.get("target") in ("preview", "staging", None):
                    return None
            if dep.get("readyState") in ("ERROR", "CANCELED"):
                break
            time.sleep(1)
        raise ProvisionError(
            "Check the empty deployment before shipping any product.", provider="Vercel"
        )

    def _upload_preview(self, project, payload):
        live = self.prepare_preview(project)
        dep = self.api("/v13/deployments", "POST", payload)
        if (
            dep.get("target") not in ("staging", "preview", None)
            or dep.get("projectId") != project["id"]
            or self.live_production(project)["deployment_id"] != live
        ):
            raise ProvisionError("Unexpected preview assignment.", provider="Vercel")
        return dep

    def schema_build(self, project, files, op):
        payload = {
            "name": project["name"],
            "project": project["id"],
            "target": "staging",
            "files": [{"file": path, "data": body} for path, body in files.items()],
            "projectSettings": {
                "framework": None,
                "nodeVersion": "22.x",
                "installCommand": "npm ci --ignore-scripts --no-audit --no-fund",
                "buildCommand": "node install.mjs",
                "outputDirectory": "dist",
            },
            "meta": {"darkroomOperation": op, "darkroomKind": "storage-policy"},
        }
        return self._upload_preview(project, payload)

    def live_production(self, project):
        current = self.api("/v9/projects/" + encode(project["id"]))
        if current.get("id") != project["id"] or current.get("accountId") != self.team:
            raise ProvisionError(
                "Production project identity mismatch.", provider="Vercel"
            )
        live = current.get("targets", {}).get("production") or {}
        aliases = [
            name
            for name in live.get("alias", [])
            if re.fullmatch(r"[a-z0-9-]+\.vercel\.app", name)
        ]
        return {"deployment_id": live.get("id"), "aliases": aliases}

    def move_production(self, project, identity, *, rollback):
        path = ("/v1/projects/" if rollback else "/v10/projects/") + encode(
            project["id"]
        )
        return self.api(
            path + ("/rollback/" if rollback else "/promote/") + encode(identity),
            "POST",
        )

    def deployment(self, deployment_id):
        return self.api("/v13/deployments/" + encode(deployment_id))

    def create(self, project, files, revision, op, target="preview"):
        assets = [
            {"file": path[len("public/") :], "data": value, "encoding": "utf-8"}
            for path, value in sorted(files.items())
            if path.startswith("public/") and safe_path(path)
        ]
        if not any(x["file"] == "index.html" for x in assets):
            raise ProvisionError(
                "The preview requires public/index.html.", provider="Vercel"
            )
        assets.append(
            {
                "file": ".well-known/darkroom-revision.json",
                "data": json.dumps({"revision": revision}),
            }
        )
        if any(asset["file"] == "account/account.js" for asset in assets):
            public_config = self.public_product_config(project)
            assets.append(
                {
                    "file": ".well-known/darkroom-product.json",
                    "data": json.dumps(public_config),
                }
            )
            connect = public_config.get("url", "")
            policy = (
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self' "
                + connect
                + "; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
            )
            headers = [
                {"key": "Content-Security-Policy", "value": policy},
                {"key": "Referrer-Policy", "value": "no-referrer"},
                {"key": "X-Content-Type-Options", "value": "nosniff"},
            ]
            account_headers = {
                "headers": [{"source": "/account/(.*)", "headers": headers}]
            }
        # Ignore product build scripts/configuration. Only the approved static files are published.
        reserved = {
            "api",
            "node_modules",
            "vercel.json",
            "package.json",
            "middleware.js",
            "middleware.ts",
            "proxy.js",
            "proxy.ts",
            "build.sh",
        }
        if any(a["file"].lower().split("/")[0] in reserved for a in assets):
            raise ProvisionError(
                "This preview profile accepts static assets only.", provider="Vercel"
            )
        if any(asset["file"] == "account/account.js" for asset in assets):
            assets.append({"file": "vercel.json", "data": json.dumps(account_headers)})
        elif target == "preview" and op == "prototype-" + revision:
            # Public prototypes use inline assets. Keep the policy outside model control.
            policy = (
                "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                "img-src data: blob:; font-src data:; connect-src 'none'; base-uri 'none'; "
                "form-action 'none'; frame-ancestors 'none'; object-src 'none'"
            )
            headers = [
                {"key": "Content-Security-Policy", "value": policy},
                {"key": "Referrer-Policy", "value": "no-referrer"},
                {"key": "X-Content-Type-Options", "value": "nosniff"},
            ]
            rules = {"headers": [{"source": "/(.*)", "headers": headers}]}
            assets.append({"file": "vercel.json", "data": json.dumps(rules)})
        payload = {
            "name": project["name"],
            "project": project["id"],
            "files": assets,
            "projectSettings": {
                "framework": None,
                "buildCommand": "",
                "installCommand": "",
                "outputDirectory": ".",
            },
            "meta": {"darkroomOperation": op, "darkroomRevision": revision},
        }
        if target == "preview":
            payload["target"] = "staging"
            return self._upload_preview(project, payload)
        if target != "production":
            raise ProvisionError("Unknown deployment target.", provider="Vercel")
        payload["target"] = "production"
        return self.api("/v13/deployments", "POST", payload)

    @staticmethod
    def probe(url, revision):
        parsed = urllib.parse.urlsplit(url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or not parsed.hostname.endswith(".vercel.app")
            or parsed.netloc != parsed.hostname
        ):
            raise ProvisionError("Invalid preview origin.", provider="Vercel")
        try:
            observed = request(
                "Preview", url.rstrip("/") + "/.well-known/darkroom-revision.json"
            )
        except ProvisionError:
            return "unreachable"
        return "ready" if observed.get("revision") == revision else "revision_mismatch"
