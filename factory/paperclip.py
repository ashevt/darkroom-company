"""Server-side adapter for authenticated Paperclip v2026.1207.0.

The Board credential belongs to the provisioner. Role runtimes never receive it.
"""
from __future__ import annotations

import fcntl
import json
import os
from contextlib import contextmanager
from pathlib import Path
from urllib import error, parse, request
from uuid import NAMESPACE_URL, UUID, uuid5

ROLE_NAMES = {"pm": "PM", "developer": "Developer", "reviewer": "Reviewer"}
PAPERCLIP_ROLES = {"designer": "designer", "pm": "pm", "developer": "engineer", "reviewer": "qa"}
TEAM_NAMES = {
    "developer": ROLE_NAMES["developer"],
    "designer": "Product Designer",
    "pm": ROLE_NAMES["pm"],
    "reviewer": ROLE_NAMES["reviewer"],
}
TIMEOUT = 30


def reference_agent_ids(company):
    """Keep installed identities stable across company renames and package upgrades."""
    namespace = UUID(company)
    return {role: str(uuid5(namespace, "darkroom-native-pilot-" + role)) for role in TEAM_NAMES}


# Darkroom owns delivery, authorization and budget reservation. If an operator
# invokes a mirrored role from native Paperclip, fail explicitly instead of
# starting another executor or returning a successful no-op.
TRACKED_ROLE = {
    "adapterType": "process", "runner": "legacy",
    "adapterConfig": {"command": "/usr/bin/python3", "args": [
        "-c", "raise SystemExit('Start or continue this delivery in Darkroom Factory.')",
    ]},
    "permissions": {"trustPreset": "low_trust_review", "canCreateAgents": False, "canCreateSkills": False},
    "runtimeConfig": {"heartbeat": {"enabled": False, "wakeOnDemand": False}},
}


def role_adapter():
    if os.getenv("DARKROOM_NATIVE_DELIVERY") != "1":
        return TRACKED_ROLE
    return {
        **TRACKED_ROLE,
        "permissions": {"trustPreset": "standard", "canCreateAgents": False, "canCreateSkills": False},
        "adapterConfig": {"command": "/usr/bin/python3", "args": [
            "/opt/darkroom/current/factory/native_adapter.py"], "timeoutSec": 320},
        "runtimeConfig": {"heartbeat": {"enabled": False, "wakeOnDemand": True,
                                       "maxConcurrentRuns": 1}},
    }


def studio_guide(role, guide):
    if role not in TEAM_NAMES:
        raise PaperclipError("Unknown delivery role.")
    application = Path(__file__).resolve().parents[1] / "roles/application.md"
    evidence = application.with_name("evidence.md").read_text()
    return f"> Darkroom role source: roles/{role}.md\n\n{guide.rstrip()}\n\n{evidence}\n{application.read_text()}"


def legacy_guide(role, guide):
    return (
        f"> Darkroom role template. During delivery the worker reads roles/{role}.md "
        "from the selected product revision. Edit that file in the product repository "
        "to change behavior.\n\n" + guide
    )


def install_role_guide(client, agent, role, guide):
    """Process adapter hires can silently omit the managed instruction bundle."""
    path = f"agents/{agent}/instructions-bundle"
    bundle = client._request("GET", path)
    if bundle.get("mode") == "external" or bundle.get("entryFile") != "AGENTS.md":
        raise PaperclipError("Unexpected role instruction location.")
    if not bundle["files"]:
        content = studio_guide(role, guide)
        client._request("PUT", path + "/file", {
            "path": "AGENTS.md", "content": content, "baseRevisionId": None
        })
    saved = client._request("GET", path + "/file?path=AGENTS.md")
    if not saved.get("isEntryFile") or not saved["content"].strip():
        raise PaperclipError("Missing native role instructions.")
    if not bundle["files"] and saved["content"] != content:
        raise PaperclipError("The saved role instructions differ from the template.")


class PaperclipError(RuntimeError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _id(value):
    return str(UUID(str(value)))


def _marker(kind, key):
    return str(uuid5(NAMESPACE_URL, "darkroom/" + kind + "/" + key))


@contextmanager
def _lock(directory, key):
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (directory / _marker("lock", key)).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


class PaperclipClient:
    def __init__(self, base_url, board_token, lock_directory=None):
        parsed = parse.urlsplit(base_url)
        local = parsed.hostname in {"127.0.0.1", "localhost", "::1"}
        if (not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment
                or (parsed.scheme != "https" and not (local and parsed.scheme == "http"))):
            raise ValueError("Paperclip needs HTTPS or a loopback HTTP address")
        if not board_token:
            raise ValueError("Missing Paperclip Board credential")
        self.base_url = base_url.rstrip("/").removesuffix("/api")
        self._token = board_token
        self._http = request.build_opener(_NoRedirect)
        self._locks = Path(lock_directory or os.environ.get("DARKROOM_PAPERCLIP_LOCKS") or Path(os.environ.get("DARKROOM_DATA", "~/.local/share/darkroom")).expanduser() / "paperclip-locks")

    @classmethod
    def from_env(cls):
        return cls(os.environ["PAPERCLIP_API_URL"], os.environ["PAPERCLIP_BOARD_TOKEN"])

    def _request(self, method, path, payload=None):
        req = request.Request(
            self.base_url + "/api/" + path,
            data=json.dumps(payload).encode() if payload is not None else None,
            method=method,
            headers={"Accept": "application/json", "Content-Type": "application/json",
                     "Authorization": "Bearer " + self._token},
        )
        try:
            with self._http.open(req, timeout=TIMEOUT) as response:
                return json.load(response) if response.status != 204 else None
        except error.HTTPError as exc:
            # Upstream diagnostics can contain prompts, issue bodies or credentials.
            raise PaperclipError(f"Paperclip {method} {path.split('?')[0]} returned HTTP {exc.code}", exc.code) from None
        except (OSError, ValueError) as exc:
            raise PaperclipError(f"Paperclip {method} {path.split('?')[0]} returned no usable response") from exc

    def attach_demo(self, company, issue, revision, data):
        """Post only a bounded local WebM to the authorized Paperclip issue."""
        import re
        if not re.fullmatch(r"[0-9a-f]{40,64}", revision) or not data.startswith(bytes.fromhex("1a45dfa3")) or len(data)>1800000:
            raise PaperclipError("Invalid recording or revision.")
        return self._attachment(company, issue, f"demo-{revision}.webm", "video/webm", data)

    def attach_preview(self, company, issue, name, data):
        import re

        from .preview import checked
        if not re.fullmatch(r"preview-[a-f0-9]{64}\.png", name):
            raise PaperclipError("Invalid preview name")
        return self._attachment(company, issue, name, "image/png", checked(data))

    def _attachment(self, company, issue, name, mime, data):
        from uuid import uuid4
        path = f"companies/{UUID(company)}/issues/{UUID(issue)}/attachments"
        boundary = uuid4().hex
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
                f'Content-Type: {mime}\r\n\r\n').encode()+data+f'\r\n--{boundary}--\r\n'.encode()
        req = request.Request(self.base_url+"/api/"+path, data=body,headers={
            "Content-Type":"multipart/form-data; boundary="+boundary, "Authorization":"Bearer "+self._token})
        try:
            with self._http.open(req, timeout=TIMEOUT) as response:
                return json.load(response)
        except (OSError,ValueError):
            raise PaperclipError("Unable to confirm native attachment upload.") from None

    def identity(self):
        return self._request("GET", "cli-auth/me")

    def provision_team(self, company_name, project_name, *, role_guides, workspace_key,
                       budget_cents, company_key=None, repo_url=None):
        """Serialize workspace setup; recover committed resources after process failure.

        company_key must be the caller's stable tenant ID when adding projects to
        the same tenant. A lone project's workspace key is also a valid tenant ID.
        """
        if not company_name.strip() or not project_name.strip() or not workspace_key:
            raise ValueError("Company, project and stable workspace key are required")
        if type(budget_cents) is not int or budget_cents < 0:
            raise ValueError("Budget must be a nonnegative integer in cents")
        if any(not role_guides.get(role, "").strip() for role in ROLE_NAMES):
            raise ValueError("PM, Developer and Reviewer each require versioned instructions")
        company_key = company_key or workspace_key
        with _lock(self._locks, company_key):
            tag = "Darkroom company " + _marker("company", company_key)
            companies = self._request("GET", "companies?scope=accessible")
            matches = [row for row in companies if row.get("description") == tag]
            if len(matches) > 1:
                raise PaperclipError("Multiple Paperclip companies match this tenant; reconcile before continuing")
            company = matches[0] if matches else self._request("POST", "companies", {
                "name": company_name, "description": tag, "budgetMonthlyCents": budget_cents,
            })
            cid = _id(company["id"])
            project_marker = _marker("project", company_key + "/" + workspace_key)
            project_data = {"name": project_name, "visibility": "private",
                            "description": "Darkroom project " + project_marker,
                            "idempotencyKey": project_marker}
            if repo_url:
                project_data["workspace"] = {"name": project_name, "repoUrl": repo_url,
                                             "repoRef": "main", "isPrimary": True}
            project = self._request("POST", f"companies/{cid}/projects", project_data)
            pid = _id(project["id"])
            roles = {}
            for role in ROLE_NAMES:
                marker = _marker("role", project_marker + "/" + role)
                roles[role] = self.hire_role(cid=cid, pid=pid, role=role, marker=marker,
                                             manager=roles.get("pm"), guide=role_guides[role])
            return {"company_id": cid, "project_id": pid, "agents": roles}

    def hire_role(self, *, cid, pid, role, marker, manager, guide):
        label = TEAM_NAMES[role]
        agents = self._request("GET", f"companies/{cid}/agents")
        row = next((a for a in agents if (a.get("metadata") or {}).get("darkroomRoleId") == marker), None)
        if row and (row.get("companyId", cid) != cid or row["id"] != marker or
                    (row.get("metadata") or {}).get("darkroomProjectId") != pid):
            raise PaperclipError("Unexpected role binding.")
        if row is None:
            # Native onboarding supports a stable setup ID. The subsequent
            # hire transition releases the setup hold and returns its approval.
            try:
                self._request("POST", f"companies/{cid}/agents", {
                    "setupId": marker, "name": label, "role": PAPERCLIP_ROLES[role],
                    **role_adapter(),
                    "metadata": {"darkroomRoleId": marker, "darkroomProjectId": pid},
                })
            except PaperclipError as exc:
                if exc.status != 409:
                    raise
                existing = self._request("GET", f"agents/{marker}")
                if existing.get("companyId") != cid or (existing.get("metadata") or {}).get("darkroomRoleId") != marker:
                    raise
        aid = _id(marker)
        hire = self._request("POST", f"companies/{cid}/agent-hires", {
            "setupAgentId": aid, "name": label, "role": PAPERCLIP_ROLES[role],
            "title": label, **role_adapter(),
            "reportsTo": manager,
            "instructionsBundle": {"entryFile": "AGENTS.md", "files": {"AGENTS.md": guide}},
            "metadata": {"darkroomRoleId": marker, "darkroomProjectId": pid},
        })
        approval = hire.get("approval") or {}
        if approval.get("status") == "pending":
            self._request("POST", f"approvals/{_id(approval['id'])}/approve", {})
        if os.getenv("DARKROOM_NATIVE_DELIVERY") == "1":
            install_role_guide(self, aid, role, guide)
            self._request("POST", f"projects/{pid}/access-members", {
                "subjectType": "agent", "subjectId": aid,
            })
            self._request("PATCH", f"agents/{aid}/permissions", {
                **role_adapter()["permissions"], "canAssignTasks": False,
            })
        else:
            self._request("POST", f"agents/{aid}/project-access", {"projectIds": [pid]})
        return aid

    def create_issue(self, company_id, project_id, *, title, description, key,
                     assignee_id=None, reviewer_id=None, relay_reviewer_id=None, parent_id=None, status="todo"):
        if not key.strip():
            raise ValueError("Issue creation requires a retry key")
        payload = {"projectId": _id(project_id), "title": title, "description": description,
                   "status": status, "idempotencyKey": key}
        if assignee_id:
            payload["assigneeAgentId"] = _id(assignee_id)
        if parent_id:
            payload["parentId"] = _id(parent_id)
        if reviewer_id or relay_reviewer_id:
            if reviewer_id and reviewer_id == assignee_id:
                raise ValueError("The reviewer must be independent")
            participants = ([{"type": "agent", "agentId": _id(reviewer_id)}] if reviewer_id else [])
            if relay_reviewer_id:
                participants.append({"type": "user", "userId": relay_reviewer_id})
            payload["executionPolicy"] = {"mode": "normal", "commentRequired": True, "stages": [
                {"type": "review", "participants": participants}]}
        return self._request("POST", f"companies/{_id(company_id)}/issues", payload)

    def update_issue(self, issue_id, *, status, description=None):
        payload = {"status": status}
        if description is not None:
            payload["description"] = description
        return self._request("PATCH", f"issues/{_id(issue_id)}", payload)

    def add_comment(self, issue_id, *, body, key):
        if not key.strip():
            raise ValueError("A comment requires a retry key")
        return self._request("POST", f"issues/{_id(issue_id)}/comments", {
            "body": body, "clientRequestId": _marker("comment", str(issue_id) + "/" + key),
        })
