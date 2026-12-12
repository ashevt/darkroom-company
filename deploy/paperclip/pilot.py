"""Stage the private Darkroom reference team or inspect usage. Never dispatch or qualify a VM."""

import argparse
import json
import sqlite3
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from deploy.paperclip.company import SKILLS as COMMON
from factory.ledger import dollars
from factory.paperclip import PaperclipClient, reference_agent_ids
from factory.skill_pack import PINS, REVISION, SKILLS, VERCEL, provision_skills
from factory.workers import TEAM

PLAN = json.loads(Path(__file__).with_name("pilot.json").read_text())


def lab_guide(role_id="developer"):
    role = Path(__file__).resolve().parents[2] / "roles" / (role_id + ".md")
    supplement = "design-lab.md" if role_id == "designer" else "lab.md"
    if role_id in ("pm", "reviewer"):
        supplement = "review-lab.md"
    return (
        role.read_text().rstrip()
        + "\n\n"
        + Path(__file__).with_name(supplement).read_text()
    )


def usage(request, db, company):
    """Existing provider receipts and account windows have different scopes."""
    base = "companies/" + str(UUID(company)) + "/"
    rows = request("GET", base + "costs/quota-windows")
    accounts = []
    for row in rows:
        if row.get("provider") != "openai":
            continue
        windows = []
        for window in row.get("windows", []) if row.get("ok") else []:
            used = window.get("usedPercent")
            if type(used) in (float, int) and 0 <= used <= 100:
                windows.append(
                    dict(
                        label=window.get("label"),
                        usedPercent=used,
                        remainingPercent=round(100 - used, 6),
                        resetsAt=window.get("resetsAt"),
                    )
                )
        accounts.append(
            dict(status="reported" if windows else "unavailable", windows=windows)
        )
    api = []
    for model, count, fresh, cached, output, estimate in db.execute(
        """
        SELECT c.actual_model,count(*),sum(c.input_tokens-c.cached_tokens),
               sum(c.cached_tokens),sum(c.output_tokens),sum(c.estimate)
        FROM dr_calls c JOIN mirrors m ON m.project=c.project AND m.local_key='company'
        WHERE m.remote_id=? AND c.state='settled' AND c.provider='openai'
        GROUP BY c.actual_model ORDER BY c.actual_model""",
        (company,),
    ):
        api.append(
            dict(
                model=model,
                receipts=count,
                freshInput=fresh,
                cachedInput=cached,
                output=output,
                estimatedUSD=dollars(estimate),
            )
        )
    return {
        "darkroomSettledApiAllTime": api,
        "openaiAccountWindows": accounts or [dict(status="unavailable", windows=[])],
    }


def stage(request, *, stock=False):
    """Operator-only, single writer. Leave an interrupted setup on hold."""

    def ensure(path, body):
        existing = request("GET", path)
        rows = [r for r in existing if r["name"] == body["name"]]
        require(len(rows) <= 1, "Ambiguous reference name")
        if not rows:
            if path == "companies":
                require(
                    not any(
                        r["name"] == "Codex Lab" or r.get("issuePrefix") == "COD"
                        for r in existing
                    ),
                    "Review the existing reference company before staging",
                )
            else:
                require(
                    not existing, "Review the existing private project before staging"
                )
        row = rows[0] if rows else request("POST", path, body)
        require(
            all(row.get(k) == v for k, v in body.items()),
            "Unexpected " + path.split("/")[-1],
        )
        return row["id"]

    require(
        request("GET", "instance/settings/experimental").get("enableIsolatedWorkspaces")
        is True,
        "Enable isolated workspaces in Paperclip",
    )
    plugins = request("GET", "plugins")
    if not any(p["packageName"] == PLAN["plugin"]["packageName"] for p in plugins):
        request("POST", "plugins/install", PLAN["plugin"])
        plugins = request("GET", "plugins")
    require(
        any(
            p["pluginKey"] == "paperclip.exe-dev-sandbox-provider"
            and p["packageName"] == PLAN["plugin"]["packageName"]
            and p["status"] == "ready"
            for p in plugins
        ),
        "Check the exe.dev plugin",
    )
    company = ensure("companies", PLAN["company"])
    base = "companies/" + str(UUID(company)) + "/"
    caps = request("GET", base + "environments/capabilities")
    require("exe-dev" in caps["sandboxProviders"], "Missing exe.dev provider")
    project = ensure(base + "projects", PLAN["project"])
    result = dict(company=company, project=project, qualified=False)
    skills = _import_skills(request, base, company)
    environment, missing = _environment(request, base, company, stock)
    if missing:
        return dict(result, status="awaiting_credentials", missing=missing)
    assignments = _assignments(company, skills)
    return _stage_team(request, base, company, project, environment, stock, assignments)


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def _import_skills(request, base, company):
    skills = {}
    for folder, (slug, support) in SKILLS.items():
        path = base + "skills"
        rows = [s for s in request("GET", path) if s["slug"] == slug]
        if not rows:
            source = f"npx skills add {VERCEL}/tree/{REVISION} --skill {folder}"
            request("POST", path + "/import", {"source": source})
            rows = [s for s in request("GET", path) if s["slug"] == slug]
        require(len(rows) == 1, "Missing or ambiguous skill")
        skill = rows[0]
        require(
            skill["companyId"] == company
            and skill["sourceLocator"] == VERCEL
            and skill["sourceRef"] == REVISION
            and skill["currentVersionId"]
            and {"SKILL.md", support} <= {f["path"] for f in skill["fileInventory"]},
            "Skill package mismatch",
        )
        skills[folder] = skill["key"]

    return skills


def _environment(request, base, company, stock):
    template = PLAN["environment"]
    if stock:
        bootstrap = Path(__file__).with_name("sandbox-setup.sh").read_text().strip()
        template = dict(
            template, config=dict(template["config"], image=None, setupScript=bootstrap)
        )
    environments = [
        e
        for e in request("GET", base + "environments")
        if e["name"] == template["name"]
    ]
    require(len(environments) <= 1, "Ambiguous environment")
    if not environments:
        secrets = request("GET", base + "secrets")
        bindings = {}
        for field, name in [
            ("apiKey", "EXE_SANDBOX_API_KEY"),
            ("sshPrivateKey", "EXE_SANDBOX_SSH_KEY"),
        ]:
            matches = [
                s
                for s in secrets
                if s.get("companyId") == company
                and s["name"] == name
                and s["status"] == "active"
            ]
            if not matches:
                return None, name
            require(len(matches) == 1, "Ambiguous secret")
            bindings[field] = str(UUID(matches[0]["id"]))
        environments = [
            request(
                "POST",
                base + "environments",
                {**template, "config": {**template["config"], **bindings}},
            )
        ]
    env = environments[0]
    environment = str(UUID(env["id"]))
    # The official validator materializes omitted defaults on save.
    defaults = {
        "apiUrl": "https://exe.dev/exec",
        "sshPort": 22,
        "timeoutMs": 300000,
        "sourceVm": None,
        "command": None,
        "disk": None,
        "comment": None,
        "env": {},
        "integrations": [],
        "prompt": None,
        "sshIdentityFile": None,
    }
    allowed = set(template["config"]) | {"apiKey", "sshPrivateKey"} | set(defaults)
    require(
        env["driver"] == "sandbox"
        and env["status"] == "active"
        and not env.get("envVars")
        and all(env["config"].get(k) == v for k, v in template["config"].items())
        and set(env["config"]) <= allowed
        and all(env["config"].get(k, v) == v for k, v in defaults.items()),
        "Unexpected environment settings",
    )
    refs = request("GET", "environments/" + environment + "/secret-refs")["refs"]
    require(
        len(refs) == 2
        and {r["configPath"] for r in refs} == {"apiKey", "sshPrivateKey"}
        and all(r["companyId"] == company and r["status"] == "active" for r in refs),
        "Missing or foreign environment credentials",
    )
    return environment, None


def _assignments(company, skills):
    assignments = {
        role: [f"company/{company}/{slug}" for slug in slugs]
        for role, slugs in COMMON.items()
    }
    assignments["developer"].insert(0, skills["react-best-practices"])
    assignments["designer"].insert(0, skills["web-design-guidelines"])
    return assignments


def _verify_skills(request, base, company):
    provision_skills(request, {"company_id": company, "agents": {}})
    local = {s["key"]: s for s in request("GET", base + "skills")}
    for slug, pin in PINS.items():
        key = f"company/{company}/{slug}"
        require(key in local, "Missing skill " + slug)
        item = request("GET", base + "skills/" + local[key]["id"])
        require(
            item["companyId"] == company
            and item["key"] == key
            and sha256(item["markdown"].encode()).hexdigest() == pin,
            "Check " + slug,
        )


def _stage_team(request, base, company, project, environment, stock, assignments):
    ids = reference_agent_ids(company)
    existing = {a["id"] for a in request("GET", base + "agents")}
    require(existing <= set(ids.values()), "Unexpected team in pilot")
    path = f"projects/{project}/access-members"

    def members():
        return {
            m["subjectId"] for m in request("GET", path) if m["subjectType"] == "agent"
        }

    require(members() <= existing, "Check private project access")
    _verify_skills(request, base, company)
    states = {}
    for role, skill in assignments.items():
        states[role] = stage_role(
            request,
            base,
            company,
            project,
            environment,
            role,
            ids[role],
            skill,
            ids[role] not in existing,
        )
    require(members() == set(ids.values()), "Check private project access")
    return dict(
        company=company,
        project=project,
        qualified=False,
        **ids,
        environment=environment,
        roles=states,
        image=None if stock else PLAN["environment"]["config"]["image"],
        wakeOnDemand=states["developer"]["wakeOnDemand"],
        timerEnabled=False,
        status="setup" if any(r["held"] for r in states.values()) else "installed",
    )


def role_template(role):
    template = {**PLAN["developer"], **PLAN[role]}
    name = "PM" if role == "pm" else role.title()
    template["permissions"] = dict(template["permissions"], canAssignTasks=role == "pm")
    template["adapterConfig"] = dict(template["adapterConfig"], model=TEAM[name])
    return template


def stage_role(
    request, base, company, project, environment, role, ident, skill, creating
):
    template = role_template(role)
    label = "PM" if role == "pm" else role.title()
    guide = lab_guide(role)
    boundary = dict(mode="low_trust_review", companyId=company, projectIds=[project])
    permissions = dict(
        template["permissions"], authorizationPolicy={"trustBoundary": boundary}
    )
    if creating:
        request(
            "POST",
            base + "agents",
            {
                **template,
                "setupId": ident,
                "permissions": permissions,
                "desiredSkills": skill,
                "defaultEnvironmentId": environment,
                "metadata": {"darkroomPilot": project},
            },
        )
    agent = request("GET", "agents/" + ident)
    require(
        agent["companyId"] == company
        and agent["role"] == template["role"]
        and agent["name"] == template["name"]
        and agent["adapterType"] == "codex_local"
        and agent.get("defaultEnvironmentId") == environment
        and agent.get("metadata", {}).get("darkroomPilot") == project,
        "Check pilot binding",
    )
    held = "setup" in agent["lifecycleHolds"]
    require(not creating or held, "Missing setup hold")
    if held and creating and agent.get("permissions") != permissions:
        # This server may discard permissions during setup creation.
        request("PATCH", f"agents/{ident}/permissions", permissions)
        agent = request("GET", "agents/" + ident)
    require(agent.get("permissions") == permissions, f"Check {label} permissions")
    interactive = _check_runtime(request, base, company, agent, template, held, label, skill)
    _ensure_guide(request, ident, guide, held)
    _ensure_project_access(request, project, ident, held, label)
    return dict(held=held, wakeOnDemand=interactive, timerEnabled=False)


def _check_runtime(request, base, company, agent, template, held, label, skill):
    require(
        not agent["runtimeConfig"].get("env")
        and not agent["adapterConfig"].get("env")
        and not agent["adapterConfig"].get("extraArgs")
        and not agent["adapterConfig"].get("command"),
        "Unexpected role command or credentials",
    )
    if not held:
        require(
            agent.get("lifecycleState") == "ready" and not agent["lifecycleHolds"],
            f"Check {label} state",
        )
        binding = agent["runtimeConfig"].get("aiConnection")
        connections = request("GET", base + "ai-connections")["connections"]
        require(
            any(
                c["companyId"] == company
                and c["provider"] == "openai"
                and c["status"] == "connected"
                and c["method"] == "subscription"
                and c["ownership"] == "shared"
                and c.get("id")
                and c.get("grantId")
                and binding
                == dict(
                    provider="openai",
                    method="subscription",
                    mode="shared",
                    connectionId=c["id"],
                    grantId=c["grantId"],
                )
                for c in connections
            ),
            "Check lab subscription",
        )
    for section in ("adapterConfig", "runtimeConfig"):
        actual, expected = agent[section], template[section]
        if section == "runtimeConfig":
            actual, expected = actual["heartbeat"], expected["heartbeat"]
            # Paperclip routes comments and assignments through the same demand switch.
            # Staging never flips it, even when verifying a previously approved lab.
            interactive = actual.get("wakeOnDemand") is True
            require(
                actual.get("enabled") is False
                and type(actual.get("wakeOnDemand")) is bool
                and type(actual.get("maxConcurrentRuns")) is int,
                "Check runtimeConfig",
            )
            if interactive and not held:
                require(
                    request("GET", base + "routines") == [],
                    "Check interactive lab routines",
                )
                expected = dict(expected, wakeOnDemand=True)

        require(
            all(actual.get(k) == v for k, v in expected.items()), "Check " + section
        )
    require(
        sorted(agent["adapterConfig"]["paperclipSkillSync"]["desiredSkills"])
        == sorted(skill),
        f"Check {label} skill assignment",
    )
    return interactive


def _ensure_guide(request, ident, guide, held):
    # A setup-only creation can silently discard the inline guide.
    path = f"agents/{ident}/instructions-bundle"
    bundle = request("GET", path)
    require(
        bundle.get("mode") != "external" and bundle["entryFile"] == "AGENTS.md",
        "Unexpected instructions location",
    )
    require(held or bundle["files"], "Check role instructions")
    if not bundle["files"]:
        request(
            "PUT",
            path + "/file",
            {"path": "AGENTS.md", "content": guide, "baseRevisionId": None},
        )
    entry = request("GET", path + "/file?path=AGENTS.md")
    require(
        entry["isEntryFile"] and entry["content"].strip() == guide.strip(),
        "Check role instructions",
    )


def _ensure_project_access(request, project, ident, held, label):
    path = f"projects/{project}/access-members"
    grant = {"subjectType": "agent", "subjectId": ident}
    if held and not any(
        m["subjectType"] == "agent" and m["subjectId"] == ident
        for m in request("GET", path)
    ):
        request("POST", path, grant)
    require(
        request("GET", f"agents/{ident}/project-access")["projectIds"] == [project],
        f"Check {label} project grants",
    )



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_mutually_exclusive_group(required=True)
    commands.add_argument("--stage", action="store_true")
    commands.add_argument("--usage", metavar="PAPERCLIP_COMPANY_UUID")
    parser.add_argument(
        "--stock",
        action="store_true",
        help="Explicitly target the previous stock VM bootstrap",
    )
    args = parser.parse_args()
    client = PaperclipClient.from_env()
    if args.stage:
        result = stage(client._request, stock=args.stock)
    else:
        from factory.db import root

        with sqlite3.connect(
            (root() / "factory.sqlite3").as_uri() + "?mode=ro", uri=True
        ) as conn:
            result = usage(client._request, conn, args.usage)
    print(json.dumps(result, indent=2))
