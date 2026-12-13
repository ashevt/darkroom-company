"""Read two completed UI requests and verify native per-user routing without printing identities."""

import argparse
from uuid import UUID

from factory.paperclip import PaperclipClient, PaperclipError


def check(condition, reason):
    if not condition:
        raise PaperclipError(reason)


def receipt(api, company, issue, agents):
    parent = api("GET", "issues/" + issue)
    owner = parent.get("createdByUserId")
    check(
        owner and parent["id"] == issue and not parent.get("parentId"),
        "Use a human root request.",
    )
    # Native watchdogs can be children of the implementation or design task.
    pending = [(parent, None)]
    visited = set()
    seen = set()
    grants = set()
    count = 0
    while pending:
        task, expected_parent = pending.pop()
        check(
            task["companyId"] == company
            and task["projectId"] == parent["projectId"]
            and task["status"] == "done"
            and task.get("parentId") == expected_parent
            and task["id"] not in visited,
            "Use one completed delivery in this company.",
        )
        visited.add(task["id"])
        before = count
        for run in api("GET", "issues/" + task["id"] + "/runs"):
            if run.get("contextIssueId") != task["id"]:
                continue  # Paperclip includes linked runs from the parent too.
            h = api("GET", "heartbeat-runs/" + run["runId"])
            auth = (h.get("contextSnapshot") or {}).get("aiConnection") or {}
            check(
                h["companyId"] == company
                and h["issueId"] == task["id"]
                and h["agentId"] == run["agentId"]
                and h["id"] == run["runId"]
                and h.get("responsibleUserId")
                == auth.get("responsibleUserId")
                == owner,
                "A run has missing or different responsibility.",
            )
            check(
                auth.get("mode") == "responsible_user"
                and auth.get("method") == "subscription"
                and auth.get("provider")
                and auth.get("grantId")
                and auth.get("connectionId"),
                "A run lacks a personal subscription receipt.",
            )
            check(
                h["status"] == "succeeded"
                or (
                    h["status"] == "cancelled"
                    and h.get("errorCode") == "issue_reassigned"
                ),
                "A run is incomplete or failed.",
            )
            grants.add((auth["provider"], auth["grantId"], auth["connectionId"]))
            seen.add(h["agentId"])
            count += 1
        check(count > before, "An issue has no attributed run.")
        children = api("GET", f"companies/{company}/issues?parentId={task['id']}")
        pending.extend((child, task["id"]) for child in children)
    check(
        seen == agents and len(grants) == 1,
        "Expected one personal grant across all four roles.",
    )
    return owner, grants.pop(), count


def verify(api, company, roots, agents):
    check(
        len(set(roots)) == 2 and len(set(agents)) == 4,
        "Choose two tasks and four distinct agents.",
    )
    a, b = [receipt(api, company, issue, set(agents)) for issue in roots]
    check(
        a[0] != b[0] and a[1][1] != b[1][1] and a[1][2] != b[1][2],
        "Two separate users and connections are required.",
    )
    return a[2] + b[2]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("company", type=UUID)
    parser.add_argument("requests", nargs=2, type=UUID)
    parser.add_argument("agents", nargs=4, type=UUID)
    args = parser.parse_args()
    try:
        total = verify(
            PaperclipClient.from_env()._request,
            str(args.company),
            list(map(str, args.requests)),
            list(map(str, args.agents)),
        )
    except PaperclipError as exc:
        raise SystemExit(str(exc)) from None
    print(
        "Verified two distinct personal subscription connections across", total, "runs."
    )
