"""Run a single authorized delivery step for the current Paperclip assignment."""

import logging
import socket
import time
import uuid
from pathlib import Path

from . import access, native_sync, recovery, native_documents
from .db import root, write
from .engine import Engine
from .paperclip import PaperclipClient
from .knowledge import project_store
from .dispatch import tick

SOCKET = Path("/run/darkroom-native/dispatch.sock")
logger = logging.getLogger(__name__)


def listener():
    SOCKET.unlink(missing_ok=True)
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(SOCKET))
    server.listen(16)
    server.setblocking(False)
    return server


def receive(server, db):
    try:
        conn, _ = server.accept()
    except BlockingIOError:
        return False
    with conn:
        conn.settimeout(3)
        try:
            heartbeat = str(uuid.UUID(bytes=conn.recv(16, socket.MSG_WAITALL)))
            message = dispatch(db, PaperclipClient.from_env(), heartbeat)
        except Exception as exc:
            logger.warning("Paperclip adapter failed: %s", type(exc).__name__)
            message = "Error: delivery unavailable. Check the factory worker."
        try:
            conn.sendall(message.encode())
        except OSError:
            pass
    return True


def dispatch(db, client, heartbeat):
    run = client._request("GET", "heartbeat-runs/" + heartbeat)
    context = run.get("contextSnapshot") or {}
    iid = context.get("issueId") or context.get("taskId")
    before = db.execute("select coalesce(max(rowid),0) from dr_calls").fetchone()[0]
    if (
        run.get("status") != "running"
        or run.get("invocationSource") == "timer"
        or recovery.paused(db)
        or client._request("GET", "agents/" + run["agentId"]).get("adapterType") != "process"
    ):
        raise PermissionError

    try:
        return handle(db, client, run, iid)
    finally:
        # Even a rejected dispatch emits an unpriced Paperclip process event.
        # Reconcile only known agents, and never price an uncertain model call at zero.
        if db.execute(
            """SELECT 1 FROM mirrors c JOIN mirrors a ON a.project=c.project
            WHERE c.local_key='company' AND c.remote_id=? AND a.local_key LIKE 'agent/%' AND a.remote_id=?""",
            (run["companyId"], run["agentId"]),
        ).fetchone():
            record(db, heartbeat, run["companyId"], run["agentId"], before)


def handle(db, client, run, iid):
    if not iid:
        return "OK Assign a project task to PM to start a delivery."
    iid = str(uuid.UUID(iid))
    issue = client._request("GET", "issues/" + iid)
    if issue.get("scope") == "chat":
        from .native_chat import answer

        return answer(db, client, run, issue)
    binding = db.execute(
        """SELECT p.id,p.company,c.creator FROM projects p
        JOIN companies c ON p.company=c.id JOIN setup_jobs s ON s.project=p.id
        JOIN mirrors m ON m.project=p.id AND m.local_key='project'
        WHERE m.remote_id=? AND p.retired=0 AND s.status='ready'""",
        (issue.get("projectId"),),
    ).fetchone()
    if not binding or recovery.paused(db):
        raise PermissionError
    pid, cid, owner = binding
    team = native_sync.sync_project(db, cid, pid, client=client)
    agents = team["agents"]
    if (
        run.get("status") != "running"
        or run.get("companyId") != team["company_id"]
        or issue["companyId"] != team["company_id"]
        or run.get("invocationSource") == "timer"
    ):
        raise PermissionError
    if (
        issue["status"] not in ("todo", "in_progress", "blocked", "in_review")
        or issue.get("assigneeAgentId") != run["agentId"]
    ):
        return "OK Assignment has changed."
    access.project(db, pid, owner)
    row = db.execute(
        "SELECT local_key FROM mirrors WHERE project=? AND remote_id=? AND local_key LIKE 'run/%'",
        (pid, iid),
    ).fetchone()
    engine = Engine(db)
    if not row:
        if (
            run["agentId"] == agents.get("designer")
            and issue.get("createdByUserId") == client.identity()["userId"]
            and issue["status"] in ("todo", "in_progress")
            and not issue.get("parentId")
            and not issue.get("executionPolicy")
            and issue.get("originKind") != "routine_execution"
            and client._request("GET", "companies/" + team["company_id"])["status"]
            == "active"
        ):
            from .native_chat import design_task

            return design_task(db, client, issue, team, cid, pid)
        if (
            run["agentId"] != agents["pm"]
            or issue.get("createdByUserId") != client.identity()["userId"]
            or issue["status"] not in ("todo", "in_progress")
            or issue.get("parentId")
            or issue.get("executionPolicy")
            or issue.get("originKind") == "routine_execution"
        ):
            return "OK Only a new owner task assigned to PM can start a delivery."
        goal = issue["title"] + "\n" + (issue.get("description") or "")
        with write(db):
            result = engine.start(
                cid, pid, owner, "paperclip/" + iid, goal, run_limit_usd="0.50"
            )
            rid = result["id"]
            db.execute(
                "INSERT OR IGNORE INTO run_index VALUES(?,?,?,?,?,?,?)",
                (rid, cid, pid, issue["title"], None, "Reviewer", time.time()),
            )
            db.execute("INSERT INTO mirrors VALUES(?,?,?)", (pid, "run/" + rid, iid))
    else:
        rid = row[0][4:]
    if not db.execute(
        "SELECT 1 FROM dr_runs WHERE id=? AND request_key=?", (rid, "paperclip/" + iid)
    ).fetchone():
        return "OK Existing factory assignment."
    state = engine.get(cid, pid, rid)
    if agents.get(state["role"].lower()) != run["agentId"]:
        return "OK Waiting for the assigned delivery role."
    if state["status"] == "awaiting_decision":
        resolve_scope(db, client, issue, state)
        state = engine.get(cid, pid, rid)
        # A decision can transfer ownership. Never bill the next role to this wake.
        if agents.get(state["role"].lower()) != run["agentId"]:
            return "OK Waiting for the assigned delivery role."
    if state["status"] in ("queued", "waiting_retry"):
        if (
            client._request("GET", "companies/" + team["company_id"])["status"]
            != "active"
        ):
            return "OK Company paused."

        def memory(ctx, query):
            return project_store(root(), db, cid, pid, ctx.agent).context(query)

        tick(db, cid, pid, rid, knowledge=memory)
    state = engine.get(cid, pid, rid)
    return (
        "OK "
        + state["stage"]
        + " · "
        + state["status"]
        + " "
        + str((state.get("result") or {}).get("preview_url") or "")
    )


def scope_card(client, iid, state):
    for card in state["decisions"]:
        if card["status"] == "open" and card["kind"] == "scope":
            target = native_documents.scope_target(client, iid, card)
            return client._request(
                "POST",
                "issues/" + iid + "/interactions",
                {
                    "kind": "request_confirmation",
                    "idempotencyKey": "scope/" + card["id"],
                    "title": card["title"],
                    "continuationPolicy": "wake_assignee",
                    "payload": {
                        "version": 1,
                        "target": target,
                        "prompt": "Approve this delivery scope?",
                        "detailsMarkdown": card["data"]["conditions"][:20000],
                        "acceptLabel": "Approve",
                        "rejectLabel": "Decline",
                    },
                },
            )


def resolve_scope(db, client, issue, state):
    card = next(
        (
            x
            for x in state["decisions"]
            if x["kind"] == "scope" and x["status"] == "open"
        ),
        None,
    )
    if not card:
        return
    for item in client._request("GET", "issues/" + issue["id"] + "/interactions"):
        if (
            item.get("idempotencyKey") == "scope/" + card["id"]
            and item["status"] in ("accepted", "declined", "rejected")
            and item.get("resolvedByUserId") == client.identity()["userId"]
        ):
            target = (item.get("payload") or {}).get("target")
            if item["status"] == "accepted":
                if not isinstance(target, dict):
                    raise PermissionError(
                        "Approval needs a saved requirements revision."
                    )
                saved = native_documents.scope_target(client, issue["id"], card)
                if any(
                    target.get(k) != saved[k]
                    for k in ("key", "revisionId", "issueId", "documentId")
                ):
                    raise PermissionError("The approved revision has changed.")
            Engine(db).answer(
                state["company_id"],
                state["project_id"],
                state["id"],
                card["id"],
                state["owner_id"],
                "approve" if item["status"] == "accepted" else "decline",
                item["id"],
                "",
            )


def reconcile_decisions(db):
    """Read native answers even when a blocked issue suppresses the wake."""
    rows = db.execute("""SELECT r.company,r.project,r.id,m.remote_id FROM dr_runs r
        JOIN mirrors m ON r.project=m.project AND m.local_key='run/'||r.id
        JOIN projects p ON p.id=r.project AND p.retired=0
        WHERE r.status='awaiting_decision' AND r.request_key LIKE 'paperclip/%'""")
    for cid, pid, rid, iid in rows.fetchall():
        try:
            client = PaperclipClient.from_env()
            issue = client._request("GET", "issues/" + iid)
            known = native_sync.mapping(db, pid)
            if (
                issue.get("companyId") != known["company"]
                or issue.get("projectId") != known["project"]
            ):
                continue
            state = Engine(db).get(cid, pid, rid)
            if issue["status"] in ("cancelled", "done"):
                Engine(db).stop(cid, pid, rid, state["owner_id"], "Closed in Paperclip")
            else:
                resolve_scope(db, client, issue, state)
        except Exception as exc:
            logger.warning(
                "Native decision pending for %s (%s)", rid, type(exc).__name__
            )


def prepare(db):
    db.execute("""CREATE TABLE IF NOT EXISTS native_receipts(
      heartbeat TEXT PRIMARY KEY, company TEXT, agent TEXT, estimate INTEGER, synced INTEGER DEFAULT 0)""")
    db.execute("""CREATE TABLE IF NOT EXISTS native_handoffs(
      event INTEGER PRIMARY KEY, heartbeat TEXT)""")


def record(db, heartbeat, company, agent, before):
    # The single worker serializes role execution. Never infer zero from an open reservation.
    total, pending = db.execute(
        """SELECT coalesce(sum(estimate),0),
        count(*) filter(where state!='released' and (state!='settled' or estimate is null))
        FROM dr_calls WHERE rowid>?""",
        (before,),
    ).fetchone()
    if not pending:
        with write(db):
            db.execute(
                "INSERT OR IGNORE INTO native_receipts VALUES(?,?,?,?,0)",
                (heartbeat, company, agent, total),
            )


def reconcile_costs(db, client):
    for heartbeat, company, agent, total in db.execute(
        "SELECT heartbeat,company,agent,estimate FROM native_receipts WHERE synced=0 LIMIT 10"
    ).fetchall():
        base = "companies/" + company + "/"
        events = client._request("GET", base + "activity?runId=" + heartbeat)
        for event in events:
            if (
                event.get("runId") != heartbeat
                or event.get("agentId") != agent
                or event.get("action") != "cost.reported"
                or event.get("actorType") != "system"
                or event.get("details", {}).get("costStatus") != "unpriced"
            ):
                continue
            client._request(
                "POST",
                base + "accounting/events/" + event["entityId"] + "/adjustments",
                {
                    "idempotencyKey": "darkroom/" + heartbeat,
                    "expectedCents": "0",
                    "correctedCents": f"{total // 10000}.{total % 10000:04d}",
                    "reason": "Reconcile Darkroom process adapter usage for "
                    + heartbeat,
                    "pricing": {
                        "source": "rate_card",
                        "evidence": "Darkroom settled model receipts in micro USD: "
                        + str(total),
                    },
                },
            )
            with write(db):
                db.execute(
                    "UPDATE native_receipts SET synced=1 WHERE heartbeat=?",
                    (heartbeat,),
                )
            break


def handoffs(db, client):
    rows = db.execute(
        """SELECT r.company,r.project,r.id,m.remote_id,max(e.id) AS last
        FROM dr_runs r JOIN mirrors m ON r.project=m.project AND m.local_key='run/'||r.id
        JOIN projects p ON r.project=p.id AND p.retired=0
        JOIN dr_events e ON e.run_id=r.id
        WHERE r.request_key LIKE 'paperclip/%' AND (r.status='queued' OR
        (r.status='waiting_retry' AND r.retry_at<=?)) AND r.updated_at<=?
        GROUP BY r.id HAVING last NOT IN (SELECT event FROM native_handoffs)""",
        (time.time(), time.time() - 10),
    ).fetchall()
    for cid, pid, rid, iid, event in rows:
        known = native_sync.mapping(db, pid)
        issue = client._request("GET", "issues/" + iid)
        state = Engine(db).get(cid, pid, rid)
        agent = known.get("agent/" + state["role"].lower())
        if (
            issue.get("companyId") != known["company"]
            or issue.get("projectId") != known["project"]
            or issue.get("executionRunId")
            or issue.get("assigneeAgentId") != agent
            or issue.get("status") not in ("todo", "in_progress", "blocked")
            or client._request("GET", "companies/" + known["company"])["status"]
            != "active"
        ):
            continue
        # At most one recovery wake per local transition, even on ambiguous network errors.
        with write(db):
            db.execute("INSERT INTO native_handoffs VALUES(?,NULL)", (event,))
        result = client._request(
            "POST",
            "agents/" + agent + "/wakeup",
            {
                "source": "on_demand",
                "triggerDetail": "manual",
                "payload": {"issueId": iid, "taskId": iid},
            },
        )
        with write(db):
            db.execute(
                "UPDATE native_handoffs SET heartbeat=? WHERE event=?",
                (result.get("id"), event),
            )
