"""Verify independent native handoffs before staging one public, static preview."""

import hashlib
from uuid import UUID

from .paperclip import PaperclipError, reference_agent_ids
from .results import image, mock
from .static_deploy import preview


def bound(issue, company, project, *, scope="board"):
    return (
        issue.get("companyId") == company
        and issue.get("projectId") == project
        and issue.get("scope") == scope
        and not issue.get("archivedAt")
    )


def authorized(api, root, owner, pm):
    if (
        root.get("createdByUserId") != owner
        or root.get("createdByAgentId")
        or root.get("assigneeAgentId") != pm
        or root.get("parentId")
        or not root["title"].startswith("[Preview] ")
    ):
        return False
    # A title edited by a model must never authorize a public deployment.
    actions = api("GET", "issues/" + root["id"] + "/activity")
    return any(
        event["companyId"] == root["companyId"]
        and event["entityId"] == root["id"]
        and event["actorType"] == "user"
        and event["actorId"] == owner
        and event["action"] == "issue.created"
        and event["details"].get("title") == root["title"]
        and event["details"].get("assigneeAgentId") == pm
        for event in actions
    )


def transferred(api, issue, run, roles):
    """Paperclip can stop the implementing process as it accepts the review PATCH."""
    if (run["status"], run.get("errorCode")) != ("cancelled", "issue_reassigned"):
        return False
    for event in api("GET", "issues/" + issue["id"] + "/activity"):
        if event["action"] != "issue.updated" or event.get("runId") != run["runId"]:
            continue
        change = event.get("details") or {}
        stage = change.get("executionState") or {}
        if (
            event["entityId"] == issue["id"]
            and event["companyId"] == issue["companyId"]
            and event["actorType"] == "agent"
            and event["actorId"] == roles["developer"]
            and change.get("status") == "in_review"
            and change.get("assigneeAgentId") == roles["reviewer"]
            and stage.get("status") == "pending"
            and stage.get("currentStageType") == "review"
        ):
            return True
    return False


def evidence(api, issue, roles):
    """Only the latest run for each role can attest to its own work."""
    path = "issues/" + str(UUID(issue["id"]))
    runs = api("GET", path + "/runs")
    comments = api("GET", path + "/comments")
    result = {}
    for role, agent in roles.items():
        latest = max(
            (
                r
                for r in runs
                if r["contextIssueId"] == issue["id"] and r["agentId"] == agent
            ),
            key=lambda r: r.get("createdAt", ""),
            default=None,
        )
        if (
            not latest
            or (
                latest["status"] != "succeeded"
                and not (role == "developer" and transferred(api, issue, latest, roles))
            )
            or latest["adapterType"] != "codex_local"
        ):
            return {}
        match = max(
            (
                c
                for c in comments
                if c.get("createdByRunId") == latest["runId"]
                and c.get("authorAgentId") == agent
                and c["companyId"] == issue["companyId"]
                and c["issueId"] == issue["id"]
                and not c.get("deletedAt")
                and not c.get("editedAt")
            ),
            key=lambda c: c["createdAt"],
            default=None,
        )
        if not match:
            return {}
        result[role] = match
    return result


def reviewed(issue, ids):
    # The list endpoint omits the stage state. On approval the current assignee
    # is the reviewer. The original developer remains in returnAssignee.
    state = issue.get("executionState") or {}
    original = state.get("returnAssignee") or {}
    stages = (issue.get("executionPolicy") or {}).get("stages") or []
    return (
        state.get("status") == "completed"
        and state.get("lastDecisionOutcome") == "approved"
        and original.get("type") == "agent"
        and original.get("agentId") == ids["developer"]
        and any(
            stage.get("type") == "review"
            and stage.get("id") in (state.get("completedStageIds") or [])
            and any(
                person.get("type") == "agent"
                and person.get("agentId") == ids["reviewer"]
                for person in stage.get("participants", [])
            )
            for stage in stages
        )
    )


def submission(api, root, ids):
    cid, pid, iid = root["companyId"], root["projectId"], root["id"]
    tasks = api("GET", f"companies/{cid}/issues?parentId={iid}")
    if len(tasks) != 2 or any(
        not bound(t, cid, pid, scope="agent")
        or t.get("parentId") != iid
        or t["status"] != "done"
        or t.get("createdByAgentId") != ids["pm"]
        for t in tasks
    ):
        return None
    rows = {t["assigneeAgentId"]: t for t in tasks}
    if set(rows) != {ids["designer"], ids["reviewer"]}:
        return None
    implementation = api("GET", "issues/" + str(UUID(rows[ids["reviewer"]]["id"])))
    if (
        not bound(implementation, cid, pid, scope="agent")
        or implementation.get("parentId") != iid
        or implementation.get("status") != "done"
        or not reviewed(implementation, ids)
    ):
        return None
    proofs = evidence(api, rows[ids["designer"]], {"designer": ids["designer"]})
    proofs.update(
        evidence(api, implementation, {r: ids[r] for r in ("developer", "reviewer")})
    )
    proofs.update(evidence(api, root, {"pm": ids["pm"]}))
    if set(proofs) != set(ids):
        return None
    html = mock(proofs["developer"]["body"])
    if not html or len(html.encode()) > 30000:
        return None
    digest = hashlib.sha256(html.encode()).hexdigest()
    expected = {
        "designer": "DESIGN",
        "developer": "IMPLEMENT " + digest,
        "reviewer": "APPROVE " + digest,
        "pm": "ACCEPT " + digest,
    }
    previous = ""
    for role, header in expected.items():
        proof = proofs[role]
        if (
            proof["body"].strip().splitlines()[:1] != [header]
            or proof["createdAt"] <= previous
        ):
            return None
        previous = proof["createdAt"]
    return html, digest


def publish(client, company, project, iid, *, deploy=preview, render=image):
    """Return False while final run receipts may still be settling."""
    api = client._request
    path = "issues/" + str(UUID(iid))
    root = api("GET", path)
    if (
        root["id"] != iid
        or not bound(root, company, project)
        or root["status"] != "done"
        or root.get("parentId")
        or not root["title"].startswith("[Preview] ")
    ):
        return True
    ids = reference_agent_ids(company)
    owner = client.identity()["userId"]
    if not owner or not authorized(api, root, owner, ids["pm"]):
        return True
    docpath = path + "/documents/preview"
    try:
        api("GET", docpath)
        return True  # One request, one release. Never overwrite a user's document.
    except PaperclipError as error:
        if error.status != 404:
            raise
    candidate = submission(api, root, ids)
    if not candidate:
        return False
    html, digest = candidate
    screenshot = render(client, root, html)
    # The render may take seconds. Recheck before crossing the provider boundary.
    current = api("GET", path)
    if (
        not bound(current, company, project)
        or current["status"] != "done"
        or not authorized(api, current, owner, ids["pm"])
        or submission(api, current, ids) != candidate
    ):
        return False
    target = api("GET", "projects/" + project)
    if (target["companyId"], target["id"], target["visibility"]) != (
        company,
        project,
        "private",
    ):
        raise PaperclipError("Preview scope changed")
    url = deploy(dict(company=company, project=project), html.encode())
    final = api("GET", path)
    if not bound(final, company, project) or final["status"] != "done":
        raise PaperclipError("Issue moved during deployment")
    body = (
        f"[Open public prototype]({url})\n\n{screenshot}\n\n"
        f"Independent review and product acceptance · SHA-256 `{digest}`\n\n"
        "Verified the served page against the accepted source. Production unchanged."
    )
    api(
        "PUT",
        docpath,
        dict(format="markdown", title="Open prototype", body=body, baseRevisionId=None),
    )
    return True
