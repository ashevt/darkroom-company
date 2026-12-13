"""Read native run receipts and publish one versioned, project-scoped issue document."""

import logging
import os
from uuid import UUID

from .native_preview import bound
from .native_preview import publish as publish_preview
from .paperclip import TEAM_NAMES, PaperclipClient, PaperclipError, reference_agent_ids
from .product_providers import ProvisionError
from .results import image, mock, usage_line
from .workers import WorkerError

LOG = logging.getLogger(__name__)
FINISHED = {"succeeded", "failed", "cancelled", "timed_out", "interrupted"}
KEY = "run-results"
TITLE = "Result and usage"


def publish(client, company, project, iid, agents):
    api = client._request
    path = "issues/" + str(UUID(iid))
    issue = api("GET", path)
    if issue.get("id") != iid or not bound(issue, company, project):
        return False
    runs = {}
    for row in api("GET", path + "/runs"):
        if (
            row.get("contextIssueId") == iid
            and row.get("agentId") in agents
            and row.get("status") in FINISHED
            and row.get("adapterType") == "codex_local"
        ):
            runs[row["runId"]] = row
    if not runs:
        return False
    comments = api("GET", path + "/comments")
    linked = [
        c
        for c in comments
        if c.get("createdByRunId") in runs
        and not c.get("deletedAt")
        and c.get("issueId") == iid
        and c.get("companyId") == company
        and c.get("authorAgentId") == runs[c["createdByRunId"]]["agentId"]
    ]
    lines = []
    for row in sorted(runs.values(), key=lambda r: r["createdAt"], reverse=True):
        rid = str(UUID(row["runId"]))
        # The issue list normalizes away model, pricing and caching provenance.
        full = api("GET", "heartbeat-runs/" + rid)
        if (
            full.get("id"),
            full.get("companyId"),
            full.get("issueId"),
            full.get("agentId"),
        ) != (
            rid,
            company,
            iid,
            row["agentId"],
        ):
            raise PaperclipError("Run outside this issue")
        data = full.get("usageJson")
        if full.get("costAccountingPending"):
            return False
        who = agents[row["agentId"]]
        lines.append(f"**{who}** · {row['status']} · `{rid[:8]}`\n\n{usage_line(data)}")
    owner = client.identity()["userId"]
    docpath = path + "/documents/" + KEY
    try:
        doc = api("GET", docpath)
        if (
            doc.get("createdByUserId") != owner
            or doc.get("updatedByUserId") != owner
            or doc.get("title") != TITLE
            or doc.get("lockedAt")
        ):
            return False
    except PaperclipError as exc:
        if exc.status != 404:
            raise
        doc = {}
    for comment in sorted(linked, key=lambda r: r["createdAt"], reverse=True):
        html = mock(comment["body"])
        if html:
            try:
                link = image(client, issue, html)
            except (WorkerError, PaperclipError):
                link = "Preview unavailable · original source retained in the task"
            lines.insert(
                0,
                link
                + "\n\nLatest saved HTML · run `"
                + comment["createdByRunId"][:8]
                + "`",
            )
            break
    body = "\n\n".join(lines)
    if doc.get("body", "").strip() != body.strip():
        if not bound(api("GET", path), company, project):
            return False
        api(
            "PUT",
            docpath,
            dict(
                format="markdown",
                title=TITLE,
                body=body,
                baseRevisionId=doc.get("latestRevisionId"),
            ),
        )
    return True


def sync(client, company, project, seen):
    api = client._request
    info = api("GET", "projects/" + project)
    if (info.get("id"), info.get("companyId"), info.get("visibility")) != (
        project,
        company,
        "private",
    ):
        raise PaperclipError("Lab project boundary changed")
    agents = {
        ident: TEAM_NAMES[role] for role, ident in reference_agent_ids(company).items()
    }
    recent = api("GET", f"companies/{company}/heartbeat-runs?limit=100&summary=true")
    pending = {}
    for row in recent:
        if (
            row.get("companyId") == company
            and row.get("agentId") in agents
            and row.get("issueId")
            and row.get("status") in FINISHED
        ):
            pending.setdefault(row["issueId"], set()).add(row["id"])
    # The worker lives across projects and restarts. Retain only the current poll window.
    for iid in seen.keys() - pending.keys():
        del seen[iid]
    for iid, ids in pending.items():
        if seen.get(iid) == ids:
            continue
        try:
            if not publish(client, company, project, iid, agents):
                continue
            if os.getenv("DARKROOM_PUBLIC_PREVIEWS") == f"{company}/{project}":
                if not publish_preview(client, company, project, iid):
                    continue
            seen[iid] = ids
        except (
            RuntimeError,
            ProvisionError,
            ValueError,
            KeyError,
            TypeError,
            OSError,
            WorkerError,
        ) as exc:
            LOG.warning("Native result pending (%s)", type(exc).__name__)


def follow(halt):
    seen = {}
    company, project = (
        str(UUID(k)) for k in os.environ["DARKROOM_LAB_RESULTS"].split("/")
    )
    while not halt.is_set():
        try:
            sync(PaperclipClient.from_env(), company, project, seen)
        except (
            RuntimeError,
            ProvisionError,
            ValueError,
            KeyError,
            TypeError,
            OSError,
            WorkerError,
        ) as exc:
            LOG.warning("Native results unavailable (%s)", type(exc).__name__)
        halt.wait(20)
