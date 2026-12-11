"""Supervisor-only lifecycle for specifically granted per-project exe.dev compute."""

import hashlib
import json
import os
import re
import urllib.error
import urllib.request

from .product_providers import ProvisionError, _NoRedirect, marker


def scope_info(company, project):
    # These names can never address the factory host or the pre-existing funds service.
    scope = marker(company, project)
    return "darkroom-worker-" + scope[:16], "darkroom-" + scope


def grant_for(company, project):
    try:
        value = json.loads(os.environ.get("DARKROOM_EXE_WORKER_GRANTS", "{}")).get(company, {}).get(project)
    except (AttributeError, ValueError):
        raise ProvisionError("Invalid dedicated worker grants.", provider="exe.dev") from None
    if value is None:
        return None
    if (
        not isinstance(value, dict)
        or set(value)
        - {
            "account",
            "provider_id",
            "included_create",
            "existing_pool",
            "personal_shared",
        }
        or not isinstance(value.get("account"), str)
        or "@" not in value["account"]
        or not (isinstance(value.get("provider_id"), str) or value.get("included_create") is True)
    ):
        raise ProvisionError(
            "Select an exe.dev account and an existing worker ID or explicitly granted included capacity.",
            provider="exe.dev",
        )
    return value


class DedicatedWorker:
    def __init__(self, token=None):
        self.token = token or os.getenv("DARKROOM_EXE_WORKER_TOKEN") or os.getenv("EXE_TOKEN")

    def command(self, command):
        if not self.token:
            raise ProvisionError(
                "Bind the project worker's exe.dev service grant.",
                provider="exe.dev",
                code=401,
            )
        query = urllib.request.Request(
            "https://exe.dev/exec",
            data=command.encode(),
            headers={
                "Authorization": "Bearer " + self.token,
                "Content-Type": "text/plain",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.build_opener(_NoRedirect()).open(query, timeout=30) as response:
                body = response.read(1_000_001)
                if len(body) > 1_000_000:
                    raise ValueError()
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as exc:
            raise ProvisionError(
                f"exe.dev returned HTTP {exc.code}.", provider="exe.dev", code=exc.code
            ) from None
        except (OSError, ValueError):
            raise ProvisionError(
                "exe.dev did not confirm the worker operation.",
                provider="exe.dev",
                code=503,
            ) from None

    def inventory(self, company, project, grant):
        owner = self.command("whoami").get("email")
        if not isinstance(owner, str) or owner.casefold() != grant["account"].casefold():
            raise ProvisionError(
                "The worker grant belongs to another provider account.",
                provider="exe.dev",
                code=403,
            )
        name, tag = scope_info(company, project)
        rows = [r for r in self.command("ls").get("vms", []) if r.get("vm_name", r.get("name")) == name]
        if not rows:
            return None
        if len(rows) != 1:
            raise ProvisionError("The project worker is ambiguous.", provider="exe.dev")
        vm = rows[0]
        raw_id = vm.get("vm_id") or vm.get("id") or vm.get("uuid")
        if (
            not isinstance(raw_id, str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{4,128}", raw_id)
            or raw_id == name
            or tag not in (vm.get("tags") or [])
        ):
            raise ProvisionError(
                "Provider has not confirmed the dedicated worker ID and project tag.",
                provider="exe.dev",
            )
        if grant.get("provider_id") and grant["provider_id"] != raw_id:
            raise ProvisionError(
                "The provider worker ID has changed. Review the binding.",
                provider="exe.dev",
                code=403,
            )
        return {
            "id": raw_id,
            "name": name,
            "tag": tag,
            "account_digest": hashlib.sha256(owner.lower().encode()).hexdigest(),
            "scope": marker(company, project),
            "provider": "exe.dev",
            "power": vm.get("status", vm.get("state", "unknown")),
        }

    def create(self, company, project, grant):
        if grant.get("included_create") is not True:
            raise ProvisionError(
                "No creation grant exists for this dedicated worker.",
                provider="exe.dev",
            )
        name, tag = scope_info(company, project)
        pool = grant.get("existing_pool")
        if isinstance(pool, str) and re.fullmatch(r"[a-z][a-z0-9-]{0,62}", pool):
            placement = " --pool=" + pool
        elif grant.get("personal_shared") is True:
            placement = ""
        else:
            raise ProvisionError(
                "Select an already reserved pool or confirm Personal shared placement before creating compute.",
                provider="exe.dev",
            )
        return self.command("new --name=" + name + " --tag=" + tag + placement)

    def pause(self, company, project, record, grant):
        vm = self.inventory(company, project, grant)
        if not vm or any(
            vm[key] != record.get(key) for key in ("id", "name", "tag", "scope", "account_digest")
        ):
            raise ProvisionError(
                "No matching dedicated worker is visible to pause.",
                provider="exe.dev",
                code=403,
            )
        if str(vm["power"]).lower() in ("paused", "stopped", "suspended"):
            return
        self.command("pause " + vm["name"])
