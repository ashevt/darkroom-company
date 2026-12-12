"""Paperclip issue payloads and evidence checks. No polling or model calls."""

from .growth import MARKETING

STAFF = {
    "sia": ("System Improvement Agent", "researcher"),
    "hr": ("HR", "general"),
    "research": (MARKETING[0][0], "researcher"),
    "writer": (MARKETING[1][0], "general"),
}


def staffing(capability, employees, skills):
    if not capability.strip():
        raise ValueError("Describe the task first")
    if capability in employees:
        return "reuse"
    if capability in skills:
        return "teach"
    return "propose"


def compare(baseline, candidate):
    """Require complete paired boolean observations, including a hidden holdout."""
    if (
        not baseline
        or not any(k.startswith("holdout/") for k in baseline)
        or not any(k.startswith("reference/") for k in baseline)
        or baseline.keys() != candidate.keys()
        or any(
            type(v) is not bool for row in (baseline, candidate) for v in row.values()
        )
    ):
        return {"decision": "retain", "reason": "incomplete evidence"}
    failed = sorted(k for k in baseline if not candidate[k])
    return {"decision": "retain" if failed else "owner_review", "failed": failed}


def review_issue(team, title, role="designer"):
    agents = team["agents"]
    if len({agents[r] for r in (role, "pm", "reviewer")}) != 3:
        raise ValueError("Separate implementation, supervision and review")
    return {
        "title": title,
        "projectId": team["project_id"],
        "status": "todo",
        "assigneeAgentId": agents[role],
        "watchdog": {
            "agentId": agents["pm"],
            "instructions": (
                "Inspect the pending stage and the saved revision. Preserve review. "
                "Do not force release or wake duplicate runs. Complete this assessment "
                "with the next owner so child completion can resume pending review."
            ),
        },
        "executionPolicy": {
            "mode": "normal",
            "commentRequired": True,
            "stages": [
                {
                    "type": "review",
                    "participants": [{"type": "agent", "agentId": agents["reviewer"]}],
                }
            ],
        },
    }


def changes(team, parent, titles):
    if len(set(titles)) != 2 or len(titles) != 2 or not all(t.strip() for t in titles):
        raise ValueError("Expected two independent examples")
    return [
        {
            "projectId": team["project_id"],
            "parentId": parent,
            "status": "todo",
            "title": t,
            "assigneeAgentId": team["agents"]["developer"],
        }
        for t in titles
    ]


def integration(team, parent, children):
    if (
        len(children) != 2
        or len({x["id"] for x in children}) != 2
        or any(
            x["companyId"] != team["company_id"]
            or x["projectId"] != team["project_id"]
            or x["parentId"] != parent
            for x in children
        )
    ):
        raise ValueError("Expected two distinct siblings in this project")
    return dict(
        review_issue(team, "Verify the combined revision", "developer"),
        parentId=parent,
        status="blocked",
        blockedByIssueIds=[x["id"] for x in children],
    )
