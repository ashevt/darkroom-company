"""Paperclip direct messages are advisory. They never enter the delivery queue."""

import json
import os
import uuid

from . import access, native_sync
from .ledger import PILOT_CAP, Ledger, atomic
from .paperclip import ROLE_NAMES
from .workers import (
    ROLE_BOUNDARY,
    TEXT,
    CallContext,
    Responses,
    digest,
    obj,
    project_brief,
    role_profile,
)

GUIDES = {
    "Designer": "Plan one testable interaction and supply an offline HTML mock when requested.",
    "PM": "Help the founder turn an idea into a scoped outcome and one observable example.",
    "Developer": "Explain implementation choices, constraints and possible tests.",
    "Reviewer": "Identify a concrete risk or gap and suggest how to check it.",
}


def history(comments, issue, context):
    """Use only the current generation through the human message that woke the run."""
    rows = sorted(
        (
            c
            for c in comments
            if c.get("issueId") == issue["id"]
            and c.get("companyId") == issue["companyId"]
            and not c.get("deletedAt")
            and c.get("origin") == "comment"
        ),
        key=lambda c: (c["createdAt"], c["id"]),
    )
    target = (
        context.get("conversationReplyBoundaryCommentId")
        or context.get("wakeCommentId")
        or context.get("commentId")
    )
    generation = context.get("conversationSessionGeneration", 0)
    if generation != issue.get("conversationSessionGeneration", 0):
        raise PermissionError
    start = 0
    if generation:
        boundaries = [
            j
            for j, c in enumerate(rows)
            if c.get("authorUserId") == issue["conversationUserId"]
            and c.get("conversationSessionGeneration") == generation
            and c["body"].strip() == "/new"
        ]
        # Without a reset marker, never infer that older text belongs to this session.
        start = boundaries[-1] + 1 if boundaries else len(rows)
    end = next((j for j, c in enumerate(rows) if c["id"] == target), None)
    if end is None or rows[end].get("authorUserId") != issue["conversationUserId"]:
        raise PermissionError
    if any(
        c.get("authorAgentId") == issue["conversationAgentId"]
        and c.get("createdByRunId")
        for c in rows[end + 1 :]
    ):
        return target, []
    messages = []
    for c in rows[min(start, end) : end + 1][-10:]:
        if c.get("authorUserId") == issue["conversationUserId"]:
            role = "user"
        elif c.get("authorAgentId") == issue["conversationAgentId"]:
            role = "assistant"
        else:
            continue
        messages.append({"role": role, "text": c["body"][:2000]})
    return target, messages


def source_run(run):
    context = run.get("contextSnapshot") or {}
    return (
        context.get("retryOfRunId")
        or run.get("retryOfRunId")
        or (
            context.get("previousRunId")
            if context.get("wakeReason") == "task_retry"
            else None
        )
    )


def answer(db, client, run, issue):
    context = run["contextSnapshot"]
    aid, company = run["agentId"], run["companyId"]
    # A reconciled wake may carry only the source run. Never guess by picking
    # the latest user comment, which might have arrived after the failure.
    retry = source_run(run)
    cursor = retry
    seen = set()
    while cursor and not context.get("wakeCommentId") and not context.get("commentId"):
        if cursor in seen or len(seen) >= 12:
            raise PermissionError
        seen.add(cursor)
        source = client._request("GET", "heartbeat-runs/" + str(uuid.UUID(cursor)))
        cursor = source_run(source)
        previous = source.get("contextSnapshot") or {}
        if (
            source["companyId"] != company
            or source["agentId"] != aid
            or source["status"] not in {"failed", "timed_out", "interrupted"}
            or source["invocationSource"] != "on_demand"
            or not previous.get("conversationMode")
            or previous.get("issueId") != issue["id"]
            or previous.get("conversationSessionGeneration")
            != context.get("conversationSessionGeneration")
        ):
            raise PermissionError
        context = dict(
            context,
            wakeCommentId=previous.get("conversationReplyBoundaryCommentId")
            or previous.get("wakeCommentId")
            or previous.get("commentId"),
        )
    if (
        issue["companyId"] != company
        or issue["id"] != context.get("issueId")
        or issue.get("conversationAgentId") != aid
        or issue.get("assigneeAgentId") != aid
        or not issue.get("conversationUserId")
        or issue.get("conversationState") != "active"
        or (
            run["invocationSource"] != "on_demand"
            and not (
                retry
                and run["invocationSource"] == "automation"
                and context.get("wakeReason")
                in {"task_retry", "issue_recovery_action_restored"}
            )
        )
        or not context.get("conversationMode")
    ):
        raise PermissionError
    binding = db.execute(
        """SELECT p.id,p.company,a.local_key FROM projects p
           JOIN setup_jobs s ON s.project=p.id
           JOIN mirrors a ON a.project=p.id AND a.local_key LIKE 'agent/%'
           JOIN mirrors c ON c.project=p.id AND c.local_key='company'
           WHERE p.retired=0 AND s.status='ready' AND a.remote_id=? AND c.remote_id=?""",
        (aid, company),
    ).fetchall()
    if len(binding) != 1:
        raise PermissionError
    pid, cid, role_key = binding[0]
    role = (
        "Designer"
        if role_key == "agent/designer"
        else ROLE_NAMES[role_key.split("/")[1]]
    )
    team = native_sync.cached_team(native_sync.mapping(db, pid))
    if not team or issue.get("projectId") not in (None, team["project_id"]):
        raise PermissionError
    if context.get("conversationReset"):
        return "OK Conversation reset."
    if issue["conversationUserId"] != client.identity()["userId"]:
        return json.dumps(
            {
                "issue": issue["id"],
                "body": "Only the installation owner can start a paid chat in this pilot. You can still collaborate on tasks in Paperclip.",
            }
        )
    native_sync.verify_team(client, team)
    if client._request("GET", "companies/" + company)["status"] != "active":
        raise PermissionError
    comments = client._request("GET", "issues/" + issue["id"] + "/comments")
    message, turns = history(comments, issue, context)
    if not turns:
        return "OK Already answered."
    reply = compose(
        db,
        client,
        issue,
        company,
        aid,
        cid,
        pid,
        team,
        role,
        message,
        turns,
        next(c["body"] for c in comments if c["id"] == message),
    )
    return json.dumps({"issue": issue["id"], "body": reply}, ensure_ascii=False)


def compose(
    db,
    client,
    issue,
    company,
    aid,
    cid,
    pid,
    team,
    role,
    message,
    turns,
    command,
    *,
    task=False,
):
    from .results import ledger_line, present

    # One ledger entry per human message. No synthetic delivery, checkout or deploy.
    key = "chat/" + digest([company, aid, issue["id"], message])
    ledger = Ledger(db)
    with atomic(db):
        db.execute(
            """INSERT OR IGNORE INTO dr_chat_turns(id,company,project,run_limit,status)
                      VALUES(?,?,?,?,'working')""",
            (
                key,
                cid,
                pid,
                500000 if os.getenv("DARKROOM_STUDIO") == "1" else PILOT_CAP,
            ),
        )
        saved = db.execute(
            "SELECT reply FROM dr_chat_turns WHERE id=? AND company=? AND project=?",
            (key, cid, pid),
        ).fetchone()
    reply = saved[0]
    if not reply:
        ctx = CallContext(
            cid,
            pid,
            key,
            message,
            role,
            access.project_agent_id(pid, role),
            role_profile(role)["model"],
        )
        studio = os.getenv("DARKROOM_STUDIO") == "1"
        if studio and role == "PM" and command.startswith("/task "):
            handoff = command[6:].strip()
            title, _, details = handoff.partition("\n")
            if not title or len(title) > 180 or len(handoff) > 12000:
                reply = "Use /task followed by a short title (180 characters) and details on the next line (12,000 characters total)."
            else:
                draft = client.create_issue(
                    company,
                    team["project_id"],
                    title=title,
                    description=details.strip() or title,
                    key=key,
                    status="backlog",
                )
                if (
                    draft["companyId"] != company
                    or draft["projectId"] != team["project_id"]
                ):
                    raise PermissionError
                code = draft["identifier"]
                reply = f"Saved [{code}](/{code.split('-')[0]}/issues/{code}) in the project backlog. Set Todo and assign PM to start. No delivery has started."
        elif studio and not task and command.startswith("/research "):
            from .studio import research
            from .workers import WorkerError

            try:
                reply = research(Responses(db, ledger), ctx, command[10:].strip())
            except WorkerError as error:
                if error.kind == "uncertain":
                    raise
                reply = str(error)
        else:
            snapshot = None
            payload = {"messages": turns}
            instructions = ROLE_BOUNDARY + " " + GUIDES[role]
            if os.getenv("DARKROOM_PROJECT_CHAT") == "1":
                from .provision import Provisioner

                snapshot = Provisioner(db).snapshot(cid, pid)
                instructions, local = project_brief(snapshot, role, turns[-1]["text"])
                payload["project"] = local
                payload["revision"] = snapshot["revision"]
            if role == "Designer":
                instructions += (
                    "\nUse one complete standalone HTML page inside a single fenced html block "
                    "starting with <!doctype html> for mock requests. No remote assets or external resources. "
                    "Make the opening screen visually representative at 390x844. The service renders it after "
                    "your reply. Never claim that you ran a browser yourself."
                )
            result = Responses(db, ledger).ask(
                ctx,
                "design" if role == "Designer" else "chat",
                instructions + f"\nYou are the {role} in a private Paperclip chat. "
                "Reply directly and briefly in the user's language. On a greeting, introduce your role and offer help. "
                "Use supplied project evidence. Distinguish planned, reviewed and merged work. "
                "Ask one material product question at a time. Reuse answers. When ready draft a handoff with "
                "the goal, constraints, open decisions and Given / When / Then. Never start, approve or deploy in chat. "
                "The owner can use New task and assign PM. With Studio, /task TITLE then a newline and the owner’s handoff saves a backlog item in PM chat. /research PUBLIC TOPIC runs a separate public search. "
                "Never claim an action was performed. Do not mention agents with @ or ask for secrets. "
                "Name missing grants and direct the owner to the provider's secret settings.",
                payload,
                obj(reply=TEXT),
                **(
                    {"snapshot": snapshot}
                    if os.getenv("DARKROOM_STUDIO") == "1"
                    else {}
                ),
            )
            reply = result["reply"].strip()
        if not reply:
            raise ValueError("Missing chat reply")
        with atomic(db):
            db.execute(
                "UPDATE dr_chat_turns SET status='completed', reply=? WHERE id=?",
                (reply, key),
            )
    current = client._request("GET", "issues/" + issue["id"])
    if (
        current.get("companyId") != company
        or current.get("projectId") != issue.get("projectId")
        or current.get("assigneeAgentId") != aid
        or (task and current["status"] not in ("todo", "in_progress"))
    ):
        raise PermissionError
    return present(client, issue, reply, ledger_line(db, cid, pid, key))


def design_task(db, client, issue, team, cid, pid):
    from .native_documents import document, pinned

    label = issue["title"] + "\n" + (issue.get("description") or "")
    key = digest([issue["id"], label])
    answer = compose(
        db,
        client,
        issue,
        team["company_id"],
        team["agents"]["designer"],
        cid,
        pid,
        team,
        "Designer",
        key,
        [{"role": "user", "text": label}],
        label,
        task=True,
    )
    target = document(
        client, issue["id"], "design-" + key[:16], "Product design and usage", answer
    )
    current = client._request("GET", "issues/" + issue["id"])
    if any(
        current.get(k) != issue.get(k)
        for k in ("companyId", "projectId", "title", "description", "assigneeAgentId")
    ):
        raise PermissionError
    if current["status"] in ("todo", "in_progress"):
        client._request(
            "PATCH",
            "issues/" + issue["id"],
            dict(
                status="done",
                comment="[Design and usage]("
                + pinned(issue, target)
                + ")\n\n"
                + answer.split("```html", 1)[0][:2400],
            ),
        )
    return "OK Design saved in Paperclip."
