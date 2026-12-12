"""Validate stock Paperclip settings. No launcher, provider or token handling here."""

from decimal import Decimal
from uuid import UUID

from .paperclip import PaperclipError
from .workers import TEAM


def workspace(pid):
    return "/var/lib/darkroom-paperclip/projects/" + str(UUID(pid))


def profile(pid, role, method="api_key"):
    return {
        "engine": "cli",
        "cwd": workspace(pid),
        "model": "gpt-6.2-astra"
        if role == "pm" and method == "subscription"
        else TEAM["PM" if role == "pm" else role.title()],
        "timeoutSec": 300,
        "modelReasoningEffort": "medium",
        "dangerouslyBypassApprovalsAndSandbox": False,
        "filesystemScope": "workspace",
        # The host scratch directory is outside the sandbox. Each run has a private tmpfs.
        # Include Paperclip's own sandbox proxy in Codex's shell environment.
        # The adapter injects it after computing which names child shells inherit.
        "env": {
            "TMPDIR": "/tmp",
            "TMP": "/tmp",
            "TEMP": "/tmp",
            "http_proxy": "http://127.0.0.1:31337",
            "https_proxy": "http://127.0.0.1:31337",
            "HTTP_PROXY": "http://127.0.0.1:31337",
            "HTTPS_PROXY": "http://127.0.0.1:31337",
        },
        "networkScope": "allowlist",
        "networkAllowlist": [
            "api.openai.com:443",
            "chatgpt.com:443",
            "auth.openai.com:443",
        ]
        if method == "subscription"
        else ["api.openai.com:443"],
    }


def check_project(team, project):
    pid = team["project_id"]
    policy = project.get("executionWorkspacePolicy") or {}
    primary = project.get("primaryWorkspace") or {}
    if (
        project["id"] != pid
        or project["companyId"] != team["company_id"]
        or project.get("visibility") != "private"
        or primary.get("cwd") != workspace(pid)
        or not primary.get("id")
        or policy.get("defaultProjectWorkspaceId") != primary["id"]
        or policy.get("enabled") is not True
        or policy.get("allowIssueOverride") is not False
        or policy.get("sharedWorkspaceConcurrency") != "serialize"
        or policy.get("workspaceStrategy") != {"type": "project_primary"}
        or policy.get("defaultMode") != "shared_workspace"
    ):
        raise PaperclipError("Check private workspace and project binding.")


def reserved(cid, policies):
    return any(
        p.get("companyId") == cid
        and p.get("scopeType") == "company"
        and p.get("scopeId") == cid
        and p.get("metric") == "billed_cents"
        and p.get("windowKind") == "calendar_month_utc"
        and p.get("isActive") is True
        and p.get("amount", 0) > 0
        and p.get("hardStopEnabled") is True
        and p.get("unpricedUsagePolicy") == "block"
        and Decimal(str(p.get("reservationCents") or 0)) >= 50
        for p in policies
    )


def binding(cid, connection):
    if not (
        connection.get("companyId") == cid
        and connection.get("provider") == "openai"
        and connection.get("ownership") == "shared"
        and connection.get("method") in ("api_key", "subscription")
        and connection.get("status") == "connected"
        and connection.get("id")
        and connection.get("grantId")
    ):
        raise PaperclipError("Check the company connection grant.")
    return {
        "mode": "shared",
        "provider": "openai",
        "method": connection["method"],
        "connectionId": connection["id"],
        "grantId": connection["grantId"],
    }


def validate(client, team, project):
    check_project(team, project)
    api = client._request
    cid, pid = team["company_id"], team["project_id"]
    base = f"companies/{cid}/"
    if not reserved(cid, api("GET", base + "budgets/overview")["policies"]):
        raise PaperclipError("Missing run reservation.")
    connections = api("GET", base + "ai-connections")["connections"]
    payers = set()
    for role, ident in team["agents"].items():
        path = "agents/" + ident
        a = api("GET", path)
        meta = a.get("metadata") or {}
        cfg = a["adapterConfig"]
        runtime = a["runtimeConfig"]
        auth = runtime.get("aiConnection") or {}
        found = [c for c in connections if c["id"] == auth.get("connectionId")]
        heartbeat = runtime["heartbeat"]
        fixed = profile(pid, role, auth.get("method"))
        # The board redacts the values, even for plain settings. Verify names
        # and types here and require real shell reads in the delivery check.
        expected_env = fixed["env"]
        if cfg.get("env") != expected_env:
            fixed["env"] = {
                name: {"type": "plain", "value": "***REDACTED***"}
                for name in expected_env
            }
        extra = (
            set(cfg)
            - set(fixed)
            - {
                "paperclipSkillSync",
                "instructionsFilePath",
                "instructionsRootPath",
                "instructionsBundleMode",
                "instructionsEntryFile",
            }
        )
        if (
            a["companyId"] != cid
            or a["id"] != ident
            or meta.get("darkroomProjectId") != pid
            or meta.get("darkroomRoleId") != ident
            or a["adapterType"] != "codex_local"
            or extra
            or any(cfg.get(k) != v for k, v in fixed.items())
            or cfg.get("instructionsBundleMode") != "managed"
            or not cfg.get("instructionsFilePath")
            or a.get("defaultEnvironmentId")
            or a.get("reportsTo") != (None if role == "pm" else team["agents"]["pm"])
            or a["permissions"].get("canCreateAgents")
            or a["permissions"].get("canCreateSkills")
            or a["permissions"].get("trustPreset") != "standard"
            or api("GET", path + "/project-access")["projectIds"] not in ([], [pid])
            or heartbeat.get("enabled") is not False
            or heartbeat.get("maxConcurrentRuns") != 1
            or runtime.get("env")
            or len(found) != 1
            or binding(cid, found[0]) != auth
        ):
            raise PaperclipError("Check native Codex profile for " + role)
        payers.add(auth["grantId"])
    if len(payers) != 1:
        raise PaperclipError("Inconsistent native payer.")
    return team
