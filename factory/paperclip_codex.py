"""Validate stock Paperclip settings. No launcher, provider or token handling here."""

from decimal import Decimal
from pathlib import Path
from uuid import UUID

from .paperclip import PaperclipError
from .paperclip_accounts import checked_choice
from .workers import TEAM


def workspace(pid):
    return "/var/lib/darkroom-paperclip/projects/" + str(UUID(pid))


ASTRA_CODEX = Path("/usr/local/lib/codex/releases/darkroom-0.177.4/bin/codex")

TIMEOUTS = {
    "pm": 1200,
    "developer": 3600,
    "reviewer": 1800,
    "designer": 1800,
    "sia": 1800,
    "hr": 1200,
    "research": 1800,
    "writer": 1800,
}


def worktrees(primary_id):
    return {
        "enabled": True,
        "allowIssueOverride": False,
        "defaultMode": "isolated_workspace",
        "sharedWorkspaceConcurrency": "serialize",
        "defaultProjectWorkspaceId": primary_id,
        "workspaceStrategy": {"type": "git_worktree", "baseRef": "main"},
    }


def heartbeat(role, *, parallel=False):
    return {
        "enabled": False,
        "wakeOnDemand": True,
        "maxConcurrentRuns": 2 if parallel and role == "developer" else 1,
    }


def profile(pid, role, method="api_key"):
    return {
        "engine": "cli",
        "cwd": workspace(pid),
        **(
            {"command": str(ASTRA_CODEX)}
            if role in {"pm", "designer"} and method == "subscription"
            else {}
        ),
        "model": TEAM[
            {
                "pm": "PM",
                "sia": "Reviewer",
                "hr": "Reviewer",
                "research": "Reviewer",
                "writer": "Reviewer",
            }.get(role, role.title())
        ],
        "timeoutSec": TIMEOUTS[role],
        "modelReasoningEffort": "medium",
        "dangerouslyBypassApprovalsAndSandbox": False,
        "filesystemScope": "workspace",
        # The host scratch directory is outside the sandbox. Each run has a private tmpfs.
        # Declare names for Codex's shell policy. Paperclip supplies the values
        # inside the sandbox only. A host-side credential probe has no proxy.
        "env": {
            "TMPDIR": "/tmp",
            "TMP": "/tmp",
            "TEMP": "/tmp",
            "http_proxy": "",
            "https_proxy": "",
            "HTTP_PROXY": "",
            "HTTPS_PROXY": "",
        },
        "search": True,
        "networkScope": "allowlist",
        "networkAllowlist": [
            "registry.npmjs.org:443",
            "github.com:443",
            "api.github.com:443",
            "codeload.github.com:443",
            "raw.githubusercontent.com:443",
            "nextjs.org:443",
            "react.dev:443",
            "supabase.com:443",
            "vercel.com:443",
            "developer.mozilla.org:443",
        ]
        + (
            [
                "api.openai.com:443",
                "chatgpt.com:443",
                "auth.openai.com:443",
            ]
            if method == "subscription"
            else ["api.openai.com:443"]
        ),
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
        or not (
            policy == worktrees(primary["id"])
            or (
                policy.get("workspaceStrategy") == {"type": "project_primary"}
                and policy.get("defaultMode") == "shared_workspace"
            )
        )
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


def matches_config(cfg, expected, *, migration=False):
    fixed = dict(expected)
    if migration and cfg.get("timeoutSec") == 300:
        fixed["timeoutSec"] = 300
    # The board redacts the values, even for plain settings. Verify names
    # and types here and require real shell reads in the delivery check.
    expected_env = fixed["env"]
    if cfg.get("env") != expected_env:
        fixed["env"] = {
            name: {"type": "plain", "value": "***REDACTED***"} for name in expected_env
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
    return (
        not extra
        and all(cfg.get(k) == v for k, v in fixed.items())
        and cfg.get("instructionsBundleMode") == "managed"
        and bool(cfg.get("instructionsFilePath"))
    )


def validate(client, team, project, *, migration=False):
    from .organization import STAFF

    check_project(team, project)
    api = client._request
    cid, pid = team["company_id"], team["project_id"]
    base = f"companies/{cid}/"
    if not reserved(cid, api("GET", base + "budgets/overview")["policies"]):
        raise PaperclipError("Missing run reservation.")
    connections = api("GET", base + "ai-connections")["connections"]
    payers = set()
    staff = team.get("staff", {})
    for role, ident in {**team["agents"], **staff}.items():
        manager = None if role == "pm" else team["agents"]["pm"]
        if role == "writer":
            manager = staff.get("research")
            if not manager:
                raise PaperclipError("Missing Research Editor.")
        path = "agents/" + ident
        a = api("GET", path)
        meta = a.get("metadata") or {}
        cfg = a["adapterConfig"]
        runtime = a["runtimeConfig"]
        auth = runtime.get("aiConnection") or {}
        mode = checked_choice(cid, auth, connections)
        heartbeat = runtime["heartbeat"]
        fixed = profile(pid, role, auth.get("method"))
        if (
            a["companyId"] != cid
            or a["id"] != ident
            or meta.get("darkroomProjectId") != pid
            or (
                meta.get("darkroomRoleId") != ident
                if role not in STAFF
                else (
                    meta.get("staffRole") != role
                    or a["name"] != STAFF[role][0]
                    or a["status"] == "pending_approval"
                )
            )
            or a["adapterType"] != "codex_local"
            or not matches_config(cfg, fixed, migration=migration and role not in STAFF)
            or a.get("defaultEnvironmentId")
            or a.get("reportsTo") != manager
            or bool(a["permissions"].get("canCreateAgents")) != (role == "hr")
            or (role in STAFF and a["permissions"].get("canAssignTasks"))
            or a["permissions"].get("canCreateSkills")
            or a["permissions"].get("trustPreset") != "standard"
            or api("GET", path + "/project-access")["projectIds"] not in ([], [pid])
            or heartbeat.get("enabled") is not False
            or heartbeat.get("maxConcurrentRuns")
            not in (
                (1, 2)
                if role == "developer"
                and project["executionWorkspacePolicy"]["defaultMode"]
                == "isolated_workspace"
                else (1,)
            )
            or runtime.get("env")
            or auth.get("provider") != "openai"
        ):
            raise PaperclipError("Check native Codex profile for " + role)
        payers.add((mode, auth.get("grantId")))
    if len(payers) != 1:
        raise PaperclipError("Inconsistent native payer.")
    return team
