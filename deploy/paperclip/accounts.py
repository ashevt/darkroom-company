"""Plan or apply Paperclip personal defaults to explicitly selected idle agents."""

import argparse
from uuid import UUID

from factory.paperclip import PaperclipClient, PaperclipError
from factory.paperclip_accounts import personal


def plan(api, company, agent_ids):
    accounts = api("GET", f"companies/{company}/ai-connections")["connections"]
    changes = []
    for ident in dict.fromkeys(agent_ids):
        path = "agents/" + str(UUID(ident))
        agent = api("GET", path)
        if (
            agent["companyId"] != company
            or agent["id"] != ident
            or agent["status"] not in ("paused", "idle")
        ):
            raise PaperclipError("Wait for the selected company agents to be idle.")
        runtime = agent["runtimeConfig"]
        current = runtime.get("aiConnection") or {}
        if current.get("mode") not in {"shared", "responsible_user"}:
            raise PaperclipError("Select this agent's provider in Paperclip first.")
        choice = personal(current)
        if not any(
            a.get("companyId") == company
            and a.get("ownership") == "personal"
            and a.get("isDefault")
            and a.get("status") == "connected"
            and a.get("provider") == choice["provider"]
            and a.get("method") == choice["method"]
            for a in accounts
        ):
            raise PaperclipError(
                "Connect a personal default matching the provider and billing method before migration."
            )
        if choice != current:
            changes.append((path, runtime, choice))
    return changes


def apply(api, changes):
    for path, runtime, choice in changes:
        agent = api("GET", path)
        if agent["runtimeConfig"] != runtime or agent["status"] not in (
            "paused",
            "idle",
        ):
            raise PaperclipError(
                "A role changed. Inspect the team and re-run the plan."
            )
        api("PATCH", path, {"runtimeConfig": dict(runtime, aiConnection=choice)})
        if api("GET", path)["runtimeConfig"].get("aiConnection") != choice:
            raise PaperclipError(
                "Connection was not saved. Inspect the role before resuming."
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("company", type=UUID)
    parser.add_argument("agents", nargs="+", type=UUID)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    api = PaperclipClient.from_env()._request
    changes = plan(api, str(args.company), map(str, args.agents))
    print(len(changes), "native connection changes")
    if args.apply:
        apply(api, changes)
