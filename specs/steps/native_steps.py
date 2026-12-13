"""Native binding verification against recorded provider-response shapes."""

from factory.native_sync import remember, sync_project
from factory.paperclip import PaperclipError
from factory.skill_pack import PINS

from . import given, then, when


class NativeReadFixture:
    def __init__(self, w):
        self.project = {"id": w.x, "companyId": w.a, "visibility": "private"}
        self.roles = {
            role: {
                "companyId": w.a,
                "permissions": {"trustPreset": "low_trust_review"},
                "runtimeConfig": {
                    "heartbeat": {"enabled": False, "wakeOnDemand": False}
                },
            }
            for role in ("pm", "developer", "reviewer")
        }
        self.grants = {r: [w.x] for r in self.roles}
        self.observed = set()

    def _request(self, method, path):
        assert method == "GET"
        self.observed.add(path)
        if path == "projects/" + self.project["id"]:
            return self.project
        family, role, *resource = path.split("/")
        assert family == "agents" and role in self.roles
        if resource:
            assert resource == ["project-access"]
            return {"projectIds": self.grants[role]}
        return self.roles[role]


@given("a saved native project and three scoped role identities")
def saved(w):
    w.provider_fixture = True
    w.native = NativeReadFixture(w)
    remember(
        w.db,
        w.x,
        {"company": w.a, "project": w.x, **{"agent/" + r: r for r in w.native.roles}},
    )


@given(
    r"the provider now reports (an additional project grant|another tenant on one role|native on-demand wakes enabled|an open project)",
    pattern=True,
)
def drift(w, condition):
    if condition == "an additional project grant":
        w.native.grants["developer"].append(w.z)
    elif condition == "another tenant on one role":
        w.native.roles["pm"]["companyId"] = w.b
    elif condition == "native on-demand wakes enabled":
        w.native.roles["reviewer"]["runtimeConfig"]["heartbeat"]["wakeOnDemand"] = True
    else:
        w.native.project["visibility"] = "open"


@when("the factory rechecks the installation against Paperclip")
def recheck(w):
    try:
        w.native_result = sync_project(w.db, w.a, w.x, client=w.native)
        w.native_error = None
    except PaperclipError as exc:
        w.native_result = None
        w.native_error = exc


@then(
    "all three roles must belong only to that private project and have native wakes disabled"
)
def confirmed(w):
    assert w.native_result["project_id"] == w.x and len(w.native_result["agents"]) == 3
    assert w.native.observed == {
        "projects/" + w.x,
        *("agents/" + r for r in w.native.roles),
        *("agents/" + r + "/project-access" for r in w.native.roles),
    }


@then("the setup check returns a native binding error")
def denied(w):
    assert w.native_result is None and isinstance(w.native_error, PaperclipError)


@given("the project explicitly admits the three process adapters")
def admitted(w):
    from unittest.mock import patch

    from factory.paperclip import role_adapter

    with patch.dict("os.environ", {"DARKROOM_NATIVE_DELIVERY": "1"}):
        for role, details in w.native.roles.items():
            details.update(
                role_adapter(),
                reportsTo=None if role == "pm" else "pm",
                metadata={"darkroomProjectId": w.x, "darkroomRoleId": role},
            )
            details["adapterConfig"].update(
                instructionsBundleMode="managed",
                instructionsRootPath="/managed/" + role,
                instructionsEntryFile="AGENTS.md",
                instructionsFilePath="/managed/" + role + "/AGENTS.md",
            )
            w.native.grants[role] = []
    w.native.empty_bundle = None
    original = w.native._request

    def get(method, path):
        if method == "GET" and path == f"projects/{w.x}/access-members":
            return [{"subjectType": "agent", "subjectId": r} for r in w.native.roles]
        if method == "GET" and path.endswith("/instructions-bundle"):
            role = path.split("/")[1]
            entry = dict(path="AGENTS.md", isEntryFile=True, size=300)
            return dict(
                managedRootPath="/managed/" + role,
                mode="managed",
                files=[] if role == w.native.empty_bundle else [entry],
            )
        return original(method, path)

    w.native._request = get


@given("the reviewer has no saved instruction file")
def empty_reviewer(w):
    w.native.empty_bundle = "reviewer"


@given("the developer command is different from the registered adapter")
def changed(w):
    w.native.roles["developer"]["adapterConfig"]["command"] = "/other"


@when("the factory verifies the assignment-driven installation")
def verify_active(w):
    from unittest.mock import patch

    with patch.dict("os.environ", {"DARKROOM_NATIVE_DELIVERY": "1"}):
        recheck(w)


@then("the three roles can wake on demand with all periodic triggers disabled")
def demand(w):
    assert len(w.native_result["agents"]) == 3
    for role in w.native.roles.values():
        heartbeat = role["runtimeConfig"]["heartbeat"]
        assert heartbeat["enabled"] is False and heartbeat["wakeOnDemand"] is True


@given("a native scope proposal with a concrete acceptance example")
def scope_fixture(w):
    w.provider_fixture = True
    w.native_card = {
        "id": "decision",
        "kind": "scope",
        "title": "Scope",
        "status": "open",
        "data": {
            "conditions": "Download the receipt.",
            "example": {"given": "Receipt", "when": "Download", "then": "USD 12.50"},
        },
    }
    w.documents = {}
    w.requests = []

    class Provider:
        def _request(self, method, path, body=None):
            if method == "GET":
                if path not in w.documents:
                    raise PaperclipError("Missing", 404)
                return w.documents[path]
            if method == "PUT":
                assert path not in w.documents
                w.documents[path] = dict(
                    body,
                    issueId="issue",
                    key="scope-decision",
                    id="doc",
                    latestRevisionId="rev",
                    latestRevisionNumber=1,
                )
            else:
                assert method == "POST" and path == "issues/issue/interactions"
                w.requests.append(body)

    w.provider = Provider()


@when("the same scope confirmation is published twice")
def publish(w):
    from factory.native_delivery import scope_card

    for _ in range(2):
        scope_card(w.provider, "issue", {"decisions": [w.native_card]})


@then("both confirmations point to the same saved document revision and decision key")
def pinned(w):
    assert len(w.requests) == 2 and w.requests[0] == w.requests[1]
    assert w.requests[0]["idempotencyKey"] == "scope/decision"
    assert w.requests[0]["payload"]["target"]["revisionId"] == "rev"
    assert "USD 12.50" in w.documents["issues/issue/documents/scope-decision"]["body"]


@when("a second company tries to bind that same native organization")
def bind_other(w):
    try:
        remember(w.db, w.z, {"company": w.a, "project": w.z})
    except PaperclipError:
        return
    raise AssertionError("Conflicting binding was allowed")


@then("the second company has no saved native binding")
def different(w):
    from factory.native_sync import mapping

    assert mapping(w.db, w.z) == {} and mapping(w.db, w.x)["company"] == w.a


@given(
    r"an owner opened a projectless chat with (PM|Developer|Reviewer|Designer) in Paperclip",
    pattern=True,
)
def chat_open(w, role):
    import uuid
    from unittest.mock import Mock, patch

    from factory import native_delivery

    saved(w)
    if role == "Designer":
        from copy import deepcopy

        w.native.roles["designer"] = deepcopy(w.native.roles["developer"])
        w.native.grants["designer"] = [w.x]
        remember(w.db, w.x, {"agent/designer": "designer"})
    w.native.roles[role.lower()]["adapterType"] = "process"
    native_delivery.prepare(w.db)
    w.db.execute("UPDATE setup_jobs SET status='ready' WHERE project=?", (w.x,))
    w.db.commit()
    w.chat_role = role
    w.chat_id = str(uuid.uuid4())
    w.chat_message = str(uuid.uuid4())
    w.chat_run = {
        "companyId": w.a,
        "agentId": role.lower(),
        "status": "running",
        "invocationSource": "on_demand",
        "contextSnapshot": {
            "issueId": w.chat_id,
            "wakeCommentId": w.chat_message,
            "conversationMode": True,
            "conversationSessionGeneration": 1,
        },
    }
    w.chat_issue = {
        "id": w.chat_id,
        "companyId": w.a,
        "scope": "chat",
        "conversationState": "active",
        "conversationAgentId": role.lower(),
        "assigneeAgentId": role.lower(),
        "conversationUserId": "board-owner",
        "createdByUserId": "board-owner",
        "conversationSessionGeneration": 1,
        "status": "in_progress",
    }
    msg = {
        "id": w.chat_message,
        "issueId": w.chat_id,
        "companyId": w.a,
        "authorUserId": "board-owner",
        "body": "Help plan a receipt.",
        "origin": "comment",
        "createdAt": "2026-12-11T02:00:00Z",
    }
    comments = [
        dict(msg, id="old", body="OLD SECRET", createdAt="2026-12-11T01:00:00Z"),
        dict(
            msg,
            id="reset",
            body="/new",
            conversationSessionGeneration=1,
            createdAt="2026-12-11T01:30:00Z",
        ),
        msg,
        dict(msg, id="later", body="NOT YET", createdAt="2026-12-11T03:00:00Z"),
    ]
    w.chat_client = Mock()
    w.chat_client.identity.return_value = {"userId": "board-owner"}

    def fetch(method, path):
        assert method == "GET"
        if path.startswith("heartbeat-runs/"):
            return w.chat_run
        if path == "issues/" + w.chat_id:
            return w.chat_issue
        if path.startswith("issues/" + w.chat_id + "/comments"):
            return comments
        if path == "companies/" + w.a:
            return {"status": "active"}
        return w.native._request(method, path)

    w.chat_client._request.side_effect = fetch
    w.chat_inputs = []

    def send(self, body, *args):
        import json

        request = json.loads(body)
        w.chat_inputs.append(request)
        return {
            "model": request["model"],
            "id": "resp_role",
            "status": "completed",
            "usage": {"input_tokens": 100, "output_tokens": 50},
            "output": [
                {
                    "type": "message",
                    "content": [
                        {
                            "type": "output_text",
                            "text": '{"reply":"What should the receipt show?"}',
                        }
                    ],
                }
            ],
        }

    w.stack.enter_context(patch.dict("os.environ", OPENAI_API_KEY="fixture"))
    w.stack.enter_context(patch("factory.workers.Responses._send", send))


@when("Paperclip retries the same saved human message")
def chat_retry(w):
    from factory.native_delivery import dispatch

    w.chat_results = [dispatch(w.db, w.chat_client, h) for h in ("first", "second")]


@then("the same role answers once using only the current conversation")
def chat_reply(w):
    import json

    assert len(w.chat_inputs) == 1
    payload = w.chat_inputs[0]
    assert w.chat_role in payload["instructions"]
    assert "Help plan a receipt." in payload["input"]
    assert "OLD SECRET" not in payload["input"] and "NOT YET" not in payload["input"]
    assert w.chat_results[0] == w.chat_results[1]
    assert json.loads(w.chat_results[0]) == {
        "issue": w.chat_id,
        "body": "What should the receipt show?\n\n**150 tokens** (100 fresh input · 0 cached · 50 output) · Estimated $0.000120",
    }


@then("no delivery or approval starts and one model call is charged")
def chat_no_work(w):
    for table in ("dr_runs", "dr_decisions"):
        assert w.db.execute("SELECT COUNT(*) FROM " + table).fetchone()[0] == 0
    assert (
        w.db.execute("SELECT COUNT(*) FROM dr_calls WHERE state='settled'").fetchone()[
            0
        ]
        == 1
    )
    assert [
        r[0]
        for r in w.db.execute("SELECT estimate FROM native_receipts ORDER BY rowid")
    ] == [120, 0]


@when("the chat points to an unrelated company")
def wrong_chat_company(w):
    from factory.native_delivery import dispatch

    w.chat_issue["companyId"] = w.b
    try:
        dispatch(w.db, w.chat_client, "denied")
    except PermissionError:
        return
    raise AssertionError("Unrelated company allowed")


@then(
    "the worker refuses the message and records zero provider usage for the rejected attempt"
)
def chat_no_spend(w):
    assert not w.chat_inputs
    assert (
        w.db.execute(
            "SELECT estimate FROM native_receipts WHERE heartbeat='denied'"
        ).fetchone()[0]
        == 0
    )


@when("Paperclip restores the failed turn with only its original run identifier")
def restore_chat(w):
    from factory.native_delivery import dispatch

    original = dict(w.chat_run, status="failed")
    fetch = w.chat_client._request.side_effect
    old_id = "11111111-1111-4111-8111-111111111111"
    retried_id = "22222222-2222-4222-8222-222222222222"
    retried = dict(
        original,
        contextSnapshot={
            "issueId": w.chat_id,
            "previousRunId": old_id,
            "conversationSessionGeneration": 1,
            "conversationMode": True,
            "wakeReason": "task_retry",
        },
    )
    w.chat_client._request.side_effect = lambda method, path: (
        original
        if path == "heartbeat-runs/" + old_id
        else retried
        if path == "heartbeat-runs/" + retried_id
        else fetch(method, path)
    )
    w.chat_run.update(
        invocationSource="automation",
        contextSnapshot={
            "issueId": w.chat_id,
            "retryOfRunId": retried_id,
            "conversationSessionGeneration": 1,
            "conversationMode": True,
            "wakeReason": "issue_recovery_action_restored",
        },
    )
    w.restored_chat = dispatch(w.db, w.chat_client, "restored")


@then("the PM replies to the original message without processing a newer one")
def restored_chat_result(w):
    import json

    assert (
        json.loads(w.restored_chat)["body"]
        == "What should the receipt show?\n\n**150 tokens** (100 fresh input · 0 cached · 50 output) · Estimated $0.000120"
    )
    assert "Help plan a receipt." in w.chat_inputs[0]["input"]
    assert "NOT YET" not in w.chat_inputs[0]["input"]


def native_run(w, documented=False):
    w.provider_fixture = True
    from uuid import uuid4

    from .worker_steps import prepare

    w.issue = str(uuid4())
    guide = {"docs/user-guide.md": "Use Download CSV to export the amount."} if documented else {}
    prepare(w, additional_template=guide, native_issue=w.issue)
    w.card = w.tick()["decisions"][0]


@given("a native PM assignment waiting on a saved scope decision")
def pending_pm(w):
    native_run(w)
    saved(w)
    remember(w.db, w.x, {"run/" + w.run["id"]: w.issue})
    w.db.execute("UPDATE setup_jobs SET status='ready' WHERE project=?", (w.x,))
    w.db.commit()


@when("the PM heartbeat resolves the founder's approval")
def resolve_pm(w):
    from unittest.mock import Mock, patch

    from factory import native_delivery as nd
    from factory import native_sync as ns

    client = Mock()
    client._request.side_effect = lambda method, path: (
        dict(id=w.issue, companyId=w.a, projectId=w.x, assigneeAgentId="pm", status="blocked")
        if path.startswith("issues/") else {"status": "active"}
    )
    team = ns.cached_team(ns.mapping(w.db, w.x))
    with patch.object(ns, "sync_project", return_value=team), patch.object(
        nd, "resolve_scope", side_effect=lambda *args: w.answer("approve")
    ), patch.object(nd, "tick") as w.dispatch:
        nd.handle(w.db, client, dict(companyId=w.a, agentId="pm", status="running"), w.issue)


@then("development is queued with no Developer call on that heartbeat")
def queued_developer(w):
    run = w.detail()
    assert run["role"] == "Developer" and run["status"] == "queued"
    w.dispatch.assert_not_called()


@given("a reviewed native preview with matching user instructions")
def reviewed_native(w):
    native_run(w, documented=True)
    w.answer("approve")
    w.candidate = w.tick()["candidate"]
    assert w.tick()["review"]["approved"]


@when("the PM accepts the native preview")
def accept_native(w):
    w.accepted = w.tick()


@then("the accepted deployment and pull request refer to the reviewed revision and main stays unchanged")
def preview_only(w):
    result = w.accepted["result"]
    assert result["pr_url"] == w.candidate["pr_url"] and result["pr_url"]
    assert result["revision"] == w.candidate["revision"] == w.host.result["meta"]["darkroomRevision"]
    assert w.product.head(w.repo, "main") == w.template


@given("a passing native download with no instructions for its new button")
def missing_native_guide(w):
    native_run(w)
    w.answer("approve")
    w.candidate = w.tick()["candidate"]
    assert w.candidate["developer_check"]["passed"] and not w.candidate["baseline"]["passed"]


@then("Developer receives the missing control label and guide path before acceptance")
def missing_control(w):
    assert w.result["stage"] == "development" and not w.result["review"]["approved"]
    feedback = w.result["review"]["new_check"]
    assert "docs/user-guide.md" in feedback and "Download CSV" in feedback


@given(r"a hosted (PM|Designer|Developer|Reviewer) using the approved medium profile", pattern=True)
def hosted_role(w, role):
    import os
    from unittest.mock import patch
    w.provider_fixture = True
    w.role = role
    w.stack.enter_context(patch.dict(os.environ, DARKROOM_REASONING_TEAM="1"))
    w.start()


@when("that role submits a structured response request")
def send_medium(w):
    import json

    from factory.workers import TEXT, CallContext, Responses, obj, role_profile
    w.requests = []

    def send(body, *_):
        request = json.loads(body)
        w.requests.append(request)
        return dict(model=request['model'], id="receipt", status="completed",
                    usage=dict(input_tokens=1000, input_tokens_details={"cached_tokens": 100},
                               output_tokens=100, output_tokens_details={"reasoning_tokens": 50}),
                    output=[{"type":"message", "content":[{"type":"output_text","text":'{"answer":"ok"}'}]}])

    agent = Responses(w.db, w.ledger, sender=send, api_key="fixture")
    ctx = CallContext(*w.key, "event", w.role, "agent", role_profile(w.role)["model"])
    for _ in range(2):
        agent.ask(ctx, "chat", "Answer", {}, obj(answer=TEXT))


@then(r"the provider receives (gpt-6\.3-astra|gpt-6\.2-sol) with medium effort and usage is priced once", pattern=True)
def check_price(w, model):
    assert len(w.requests) == 1 and w.requests[0]["model"] == model
    assert w.requests[0]["reasoning"]["effort"] == "medium"
    assert [row[0] for row in w.db.execute("SELECT estimate FROM dr_calls")] == [11240 if model == "gpt-6.3-astra" else 2810]


@given("the bound project has a revision with a private role guide")
def chat_project(w):
    from unittest.mock import patch
    w.stack.enter_context(patch("factory.provision.Provisioner.snapshot", return_value={
        "revision": "b" * 40,
        "files": {"roles/pm.md": "PM: confirm the testable boundary.", "AGENTS.md": "Demo repository guide."}
    }))
    w.stack.enter_context(patch.dict("os.environ", DARKROOM_PROJECT_CHAT="1"))


@then("chat uses the pinned PM instructions and project guide once")
def chat_context(w):
    assert len(w.chat_inputs) == 1
    request = w.chat_inputs[0]
    assert "confirm the testable boundary" in request["instructions"]
    assert "Demo repository guide." in request["input"] and "b" * 40 in request["instructions"]


@given("a PM has a product snapshot and one assigned skill")
def prepare_guide(w):
    w.files = {"docs/detail.md": "Invoice fields", ".env": "private"}
    w.skills = {"create-prd": "Draft acceptance examples"}


@when("PM reads a deep guide and requests a file outside the project")
def deep_guide(w):
    from factory.studio import read_paths
    w.read = read_paths(w.files, w.skills, ["docs/detail.md", "skills/create-prd/SKILL.md", "../../.env", ".env"])


@then("only the guide and assigned skill are returned and the outside path is unavailable")
def scoped_guide(w):
    assert w.read == {"docs/detail.md": "Invoice fields", "skills/create-prd/SKILL.md": "Draft acceptance examples"}


@given("the owner explicitly saves a product backlog item")
def draft_item(w):
    from unittest.mock import patch
    w.stack.enter_context(patch.dict("os.environ", DARKROOM_STUDIO="1"))
    comments = w.chat_client._request("GET", "issues/"+w.chat_id+"/comments")
    next(m for m in comments if m["id"] == w.chat_message)["body"] = "/task Show note\nReveal a sample."
    w.chat_client.create_issue.return_value = {"identifier":"DAR-50","companyId":w.a,"projectId":w.x}


@then("there is one unassigned backlog item with only the supplied handoff and no paid dispatch")
def one_draft(w):
    assert not w.chat_inputs and w.chat_results[0] == w.chat_results[1]
    assert "DAR-50" in w.chat_results[0]
    w.chat_client.create_issue.assert_called_once()
    call = w.chat_client.create_issue.call_args
    assert call.args == (w.a, w.x)
    assert call.kwargs["status"] == "backlog" and not call.kwargs.get("assignee_id")
    assert call.kwargs["description"] == "Reveal a sample."


@given("two companies with settled API usage and an unavailable Codex connection")
def usage_history(w):
    from uuid import uuid4
    w.provider_fixture = True
    w.window = {"provider": "openai", "ok": False, "windows": []}
    w.company_id = str(uuid4())
    for company, project, remote, state, n in [
        (w.a, w.x, w.company_id, "settled", 100),
        (w.a, w.x, w.company_id, "reserved", 200),
        (w.b, w.z, str(uuid4()), "settled", 900),
    ]:
        remember(w.db, project, {"company": remote})
        w.db.execute("""INSERT INTO dr_calls
            (company,project,run_id,request_key,agent,provider,requested_model,actual_model,
             state,maximum,input_tokens,cached_tokens,output_tokens,estimate,created_at)
            VALUES(?,?,?,'one','Developer','openai','requested','actual',?,500,?,10,5,300,123)""",
            (company, project, str(uuid4()), state, n))


@given("the connected account reports a fractional Codex usage percentage")
def fractional(w):
    w.window.update(ok=True, windows=[dict(label="Weekly", usedPercent=0.5,
                                          resetsAt="2026-12-15T00:00:00Z")])


@when("the operator reads the first company's usage")
def operator_usage(w):
    from deploy.paperclip.pilot import usage

    def request(method, path):
        assert (method, path) == ("GET", f"companies/{w.company_id}/costs/quota-windows")
        return [w.window]

    w.report = usage(request, w.db, w.company_id)


@then("only its settled receipts contribute to model tokens and estimated USD")
def settled_usage(w):
    assert w.report["darkroomSettledApiAllTime"] == [
        dict(model="actual", receipts=1, freshInput=90, cachedInput=10, output=5, estimatedUSD="0.000300")]


@then("subscription quota is unavailable and no work starts")
def unknown_usage(w):
    assert w.report["openaiAccountWindows"] == [dict(status="unavailable", windows=[])]
    assert not w.db.execute("SELECT 1 FROM dr_runs").fetchone()


@then("the window retains its reset time and fractional percentage without changing estimated USD")
def fractional_report(w):
    settled_usage(w)
    assert w.report["openaiAccountWindows"] == [
        dict(status="reported", windows=[dict(label="Weekly", usedPercent=0.5,
                                             remainingPercent=99.5, resetsAt="2026-12-15T00:00:00Z")])]


class PilotFixture:
    isolated = True
    connected = True
    extra = False
    credentials = True
    foreign_key = False

    def __init__(self):
        self.rows = {"routines": [], "companies": [{"name": "Active team"}], "plugins": [], "skills": [],
                     "projects": [], "environments": [], "agents": [], "access-members": [], "file": []}
        self.actions = []

    def __call__(self, method, path, body=None):
        from uuid import uuid4

        from deploy.paperclip.pilot import REVISION, SKILLS, VERCEL
        resource = path.split("/")[-1]
        who = path.split("/")[1] if path.startswith("agents/") else None
        files = [f for f in self.rows["file"] if f["agentId"] == who]
        if method == "PATCH" and resource == "files":
            skill = next(s for s in self.rows["skills"] if s["id"] == path.split("/")[-2])
            assert body["expectedVersionId"] == skill["currentVersionId"]
            assert body["path"] == "LICENSE.txt" and body["executable"] is False
            skill["license"] = body["content"]
            skill["currentVersionId"] = str(uuid4())
            self.actions.append("license")
            return skill
        if method == "GET":
            if path == "instance/settings/experimental":
                return {"enableIsolatedWorkspaces": self.isolated}
            if resource == "ai-connections":
                return {"connections": [dict(provider="openai", method="subscription", ownership="shared",
                                             status="connected" if self.connected else "revoked", companyId=self.cid, id="lab", grantId="grant")]}
            if "/skills/" in path:
                return next(s for s in self.rows["skills"] if s["id"]==resource)
            if resource == "project-access":
                grants = [self.rows["projects"][0]["id"] for m in self.rows["access-members"] if m["subjectId"] == who]
                return {"projectIds": grants + (["extra"] if self.extra else [])}
            if resource == "instructions-bundle":
                return dict(mode="managed", entryFile="AGENTS.md", files=files)
            if resource.startswith("file?"):
                return dict(isEntryFile=True, content=files[0]["content"])
            if resource == "capabilities":
                return {"sandboxProviders": {"exe-dev": {}}}
            if resource == "secrets":
                if not self.credentials:
                    return []
                return [dict(id=str(uuid4()), name=name, status="active", companyId=self.cid)
                        for name in ("EXE_SANDBOX_API_KEY", "EXE_SANDBOX_SSH_KEY")]
            if resource == "secret-refs":
                return {"refs": [dict(configPath=key, status="active", companyId="foreign" if self.foreign_key and key == "sshPrivateKey" else self.cid)
                                 for key in ("apiKey", "sshPrivateKey")]}
            if path.startswith("agents/"):
                return next(r for r in self.rows["agents"] if r["id"] == who)
            return self.rows[resource]
        assert method == ("PUT" if resource == "file" else "POST")
        self.actions.append(resource)
        from copy import deepcopy
        row = dict(deepcopy(body), id=str(uuid4()))
        if resource == "file":
            row["agentId"] = who
        if resource == "install":
            resource = "plugins"
            row.update(pluginKey="paperclip.exe-dev-sandbox-provider", status="ready")
        elif resource == "companies":
            self.cid = row["id"]
        elif resource == "skills":
            row.update(key="company/"+self.cid+"/"+row["slug"],companyId=self.cid,currentVersionId=str(uuid4()))
        elif resource == "import":
            resource = "skills"
            slug, support = SKILLS[body["source"].split()[-1]]
            row.update(slug=slug, key=slug, companyId=self.cid, currentVersionId=str(uuid4()),
                       sourceRef=REVISION, sourceLocator=VERCEL,
                       fileInventory=[{"path": "SKILL.md"}, {"path": support}])
        elif resource == "agents":
            row["adapterConfig"] = dict(body["adapterConfig"], paperclipSkillSync={"desiredSkills": body["desiredSkills"]})
            row.update(id=body["setupId"], companyId=self.cid, lifecycleHolds=["setup"])
        self.rows[resource].append(row)
        return row


@given("a Paperclip instance with a working exe.dev plugin and an existing team")
def pilot_instance(w):
    w.provider_fixture = True
    w.instance = PilotFixture()


@when("the operator stages the Codex pilot twice")
def pilot_stage(w):
    from deploy.paperclip.pilot import stage
    w.first = stage(w.instance)
    w.second = stage(w.instance)


@then("one private pilot and disposable environment exist with the Developer on setup hold")
def pilot_held(w):
    assert w.first == w.second and not w.second["qualified"]
    project, = w.instance.rows["projects"]
    env, = w.instance.rows["environments"]
    agent = w.instance.rows["agents"][0]
    assert project["visibility"] == "private"
    assert env["config"]["provider"] == "exe-dev" and env["config"]["reuseLease"] is False
    assert agent["defaultEnvironmentId"] == env["id"] and agent["lifecycleHolds"] == ["setup"]
    assert agent["adapterType"] == "codex_local" and agent["adapterConfig"]["timeoutSec"] == 300
    assert agent["adapterConfig"]["dangerouslyBypassApprovalsAndSandbox"] is False
    assert agent["desiredSkills"][0] == "vercel-react-best-practices"
    assert agent["runtimeConfig"]["heartbeat"] == dict(enabled=False, wakeOnDemand=False, maxConcurrentRuns=1)


@then("the native adapter selects the CLI without reinstalling the VM toolchain")
def pilot_cli(w):
    agent = w.instance.rows["agents"][0]
    environment, = w.instance.rows["environments"]
    assert agent["runner"] == "legacy" and agent["adapterConfig"]["engine"] == "cli"
    setup = environment["config"]["setupScript"]
    assert setup == "true" and "@sha256:" in environment["config"]["image"]


@then("the lab guide requires offline evidence in the final answer")
def pilot_offline(w):
    guide = w.instance.rows["file"][0]["content"]
    assert "offline" in guide and "final answer" in guide and "source and tests" in guide


@then("the Developer is confined to the private project with isolated workspaces enabled")
def pilot_scope(w):
    agent = w.instance.rows["agents"][0]
    project, = w.instance.rows["projects"]
    assert agent["permissions"]["authorizationPolicy"]["trustBoundary"] == dict(
        mode="low_trust_review", companyId=w.first["company"], projectIds=[project["id"]])
    assert project["executionWorkspacePolicy"]["defaultMode"] == "isolated_workspace"
    assert w.instance.isolated


@then("the existing team is unchanged and no probe or wake was sent")
def pilot_unchanged(w):
    assert w.instance.rows["companies"][0] == {"name": "Active team"}
    assert sorted(w.instance.actions) == sorted(["install", "companies", "projects", "import",
                                                  "import", "environments", "license"] + ["skills"] * len(PINS) + ["agents", "file", "access-members"] * 4)


@given("the pilot has no sandbox credentials")
def pilot_credentials_missing(w):
    w.instance.credentials = False


@then("the operator sees the missing credential and there is no new environment or agent")
def pilot_no_fallback(w):
    assert w.first == w.second and w.second["status"] == "awaiting_credentials"
    assert w.second["missing"] == "EXE_SANDBOX_API_KEY" and not w.second["qualified"]
    assert not w.instance.rows["environments"] and not w.instance.rows["agents"]


@given(r"a staged pilot now has (a foreign SSH credential|approval bypass enabled|a different instruction file|a retained sandbox|disabled isolation|a second project boundary|a revoked subscription|a second project grant|demand wakes during setup|periodic wakes after approval|a lab routine with demand wakes|a renamed private project|disabled hiring approval|a second task assigner|a renamed reference company)", pattern=True)
def drift_pilot(w, change):
    from copy import deepcopy

    from deploy.paperclip.pilot import stage
    stage(w.instance)
    rows = w.instance.rows
    if change == "a renamed private project":
        rows["projects"][0]["name"] = "Native delivery rehearsal"
    elif change == "disabled hiring approval":
        rows["companies"][-1]["requireBoardApprovalForNewAgents"] = False
    elif change == "a second task assigner":
        rows["agents"][0]["permissions"]["canAssignTasks"] = True
    elif change == "a renamed reference company":
        rows["companies"][-1].update(name="Moved", issuePrefix="COD")
    elif change == "demand wakes during setup":
        pilot_demand(w)
    elif change in ("periodic wakes after approval", "a lab routine with demand wakes"):
        approved_pilot(w)
        pilot_demand(w)
        if change == "periodic wakes after approval":
            rows["agents"][0]["runtimeConfig"]["heartbeat"]["enabled"] = True
        else:
            rows["routines"].append({"name": "Unexpected schedule"})
    elif change == "a revoked subscription":
        approved_pilot(w)
        w.instance.connected = False
    elif change == "a second project grant":
        w.instance.extra = True
    elif change == "disabled isolation":
        w.instance.isolated = False
    elif change == "a second project boundary":
        rows["agents"][0]["permissions"]["authorizationPolicy"]["trustBoundary"]["projectIds"].append("extra")
    elif change == "a foreign SSH credential":
        w.instance.foreign_key = True
    elif change == "approval bypass enabled":
        rows["agents"][0]["adapterConfig"]["dangerouslyBypassApprovalsAndSandbox"] = True
    elif change == "a different instruction file":
        rows["file"][0]["content"] = "Unreviewed replacement"
    else:
        rows["environments"][0]["config"]["reuseLease"] = True
    w.before = deepcopy(rows)
    w.instance.actions.clear()


@when("the operator rechecks the staged pilot")
def pilot_recheck(w):
    from deploy.paperclip.pilot import stage
    try:
        w.report = stage(w.instance)
    except RuntimeError as error:
        w.pilot_error = str(error)


@then("qualification is refused without dispatch or changing the saved configuration")
def pilot_drift_rejected(w):
    assert w.pilot_error in {"Review the existing private project before staging",
                             "Review the existing reference company before staging", "Unexpected companies",
                             "Missing or foreign environment credentials", "Check adapterConfig",
                             "Check role instructions", "Unexpected environment settings",
                             "Enable isolated workspaces in Paperclip", "Check Developer permissions",
                             "Check lab subscription", "Check Developer project grants",
                             "Check runtimeConfig", "Check interactive lab routines"}
    assert not w.instance.actions and w.instance.rows == w.before

@given("the operator has approved the held Developer with a shared lab subscription")
def approved_pilot(w):
    from deploy.paperclip.pilot import stage
    stage(w.instance)
    agent = w.instance.rows["agents"][0]
    designer = w.instance.rows["agents"][1]
    designer.update(lifecycleState="ready", lifecycleHolds=[])
    agent.update(lifecycleState="ready", lifecycleHolds=[])
    agent["runtimeConfig"] = dict(agent["runtimeConfig"], aiConnection=dict(
        provider="openai", method="subscription", mode="shared", connectionId="lab", grantId="grant"))
    for role in w.instance.rows["agents"][1:]:
        role.update(lifecycleState="ready",lifecycleHolds=[],runtimeConfig=dict(agent["runtimeConfig"]))
    w.instance.actions.clear()


@then("the installed Developer is reported without writes or qualification")
def installed_pilot(w):
    assert w.report["status"] == "installed" and not w.report["qualified"]
    assert not w.instance.actions

@given("the operator enabled demand wakes for the lab")
def pilot_demand(w):
    from copy import deepcopy
    agent = w.instance.rows["agents"][0]
    agent["runtimeConfig"] = deepcopy(agent["runtimeConfig"])
    agent["runtimeConfig"]["heartbeat"]["wakeOnDemand"] = True


@then("the operator sees demand wakes enabled with the periodic heartbeat off")
def demand_report(w):
    assert w.report["wakeOnDemand"] is True and w.report["timerEnabled"] is False
    assert w.instance.rows["agents"][0]["runtimeConfig"]["heartbeat"] == {
        "enabled": False, "wakeOnDemand": True, "maxConcurrentRuns": 1}

@then("the lab binds all four roles to the pinned engineering image")
def verify_engineering_image(w):
    import re
    env, = w.instance.rows["environments"]
    config = env["config"]
    assert re.fullmatch(r"darkroom-images\.exe\.xyz/engineering@sha256:[a-f0-9]{64}", config["image"])
    assert config["tags"] == ["darkroom-sandbox"] and config["reuseLease"] is False
    assert config["setupScript"] == "true"
    assert len(w.instance.rows["agents"]) == 4
    for agent in w.instance.rows["agents"]:
        assert agent["defaultEnvironmentId"] == env["id"]


@then("the mobile designer has an independent guide and design skill under the same restrictions")
def verify_designer(w):
    developer, designer = w.instance.rows["agents"][:2]
    assert developer["id"] != designer["id"] == w.second["designer"]
    assert designer["role"] == "designer" and designer["desiredSkills"][0] == "web-design-guidelines"
    assert designer["permissions"] == developer["permissions"]
    assert designer["lifecycleHolds"] == ["setup"]
    assert designer["runtimeConfig"]["heartbeat"] == developer["runtimeConfig"]["heartbeat"]
    assert designer["adapterConfig"]["dangerouslyBypassApprovalsAndSandbox"] is False
    guide = w.instance.rows["file"][1]["content"]
    assert "Product Designer" in guide and "Given" in guide and "safe area" in guide
    assert "Product Designer" not in w.instance.rows["file"][0]["content"]


@then("only Product Designer receives frontend-design and the image approval instructions")
def designer_art_direction(w):
    key = f"company/{w.instance.cid}/frontend-design"
    skill = next(s for s in w.instance.rows["skills"] if s["key"] == key)
    assert "Apache License" in skill["license"]
    for agent in w.instance.rows["agents"]:
        is_designer = agent["role"] == "designer"
        assert agent["desiredSkills"].count(key) == int(is_designer)
        assert any(k.endswith("/darkroom-interface-review") for k in agent["desiredSkills"])
    guide = w.instance.rows["file"][1]["content"]
    assert all(term in guide for term in ("frontend-design", "Higgsfield", "approved budget", "placeholder"))


@then("the designer checks existing Composio tools before escalating missing access")
def designer_discovers_tools(w):
    guide = w.instance.rows["file"][1]["content"]
    assert "current company" in guide and "owner decision" in guide
    assert "COMPOSIO_SEARCH_TOOLS" in guide and "COMPOSIO_GET_TOOL_SCHEMAS" in guide
    assert "mcp.higgsfield.ai" not in guide


@then("the assigned design guides cover responsive web, mobile adaptation and art continuity")
def designer_surface_guides(w):
    guide = w.instance.rows["file"][1]["content"]
    for slug in ("darkroom-mobile-design", "darkroom-art-direction"):
        assert slug in guide
        key = f"company/{w.instance.cid}/{slug}"
        owners = [a["role"] for a in w.instance.rows["agents"] if key in a["desiredSkills"]]
        assert owners == ["designer"]
    skills = {s["slug"]: s["markdown"] for s in w.instance.rows["skills"] if "markdown" in s}
    assert all(term in guide for term in ("web-design-guidelines", "keyboard", "390", "1280"))
    assert all(term in skills["darkroom-mobile-design"] for term in (
        "Dynamic Type", "48 dp", "44 pt", "safe area", "Back", "Given", "Then"
    ))
    assert all(term in skills["darkroom-art-direction"] for term in (
        "reference", "crop", "alt text", "jobId", "approved budget"
    ))


@then("the first image example quotes one Higgsfield MCP image without submitting a job")
def designer_quote(w):
    import json

    guide = w.instance.rows["file"][1]["content"]
    art = next(s["markdown"] for s in w.instance.rows["skills"] if s["slug"] == "darkroom-art-direction")
    for text in (guide, art):
        assert "HIGGSFIELD_ESTIMATE_SOUL_V2_COST" not in text
        assert "HIGGSFIELD_GET_REQUEST_STATUS" not in text
    assert art.index("HIGGSFIELD_MCP_MODELS_EXPLORE") < art.index("HIGGSFIELD_MCP_GENERATE_IMAGE")
    assert "HIGGSFIELD_MCP_JOB_STATUS" in art
    example = json.loads(art.split("```json\n", 1)[1].split("```", 1)[0])
    tool, = example["tools"]
    assert tool["tool_slug"] == "HIGGSFIELD_MCP_GENERATE_IMAGE"
    params = tool["arguments"]["params"]
    assert params["get_cost"] is True and params["count"] == 1
    assert params["prompt"] and params["model"] and "use_unlim" not in params
    assert example["sync_response_to_workbench"] is False


def reference_skill(w):
    return next(s for s in w.instance.rows["skills"] if s["slug"] == "darkroom-visual-references")


@then("only the designer gets guidance for supplied images and a style search")
def designer_references(w):
    skill = reference_skill(w)
    assert skill["slug"] in w.instance.rows["file"][1]["content"]
    owners = [a["role"] for a in w.instance.rows["agents"] if skill["key"] in a["desiredSkills"]]
    assert owners == ["designer"]
    assert all(term in skill["markdown"] for term in (
        "Supplied images", "Style only", "unviewed", "Prompt only", "explicit permission",
        "image_references", "darkroom-art-direction",
    ))


@then("the reference example quotes a standalone prompt without sharing source images")
def designer_reference_example(w):
    import json

    skill = reference_skill(w)["markdown"]
    example = json.loads(skill.split("```json\n", 1)[1].split("```", 1)[0])
    tool, = example["tools"]
    params = tool["arguments"]["params"]
    assert example == {
        "tools": [{"tool_slug": "HIGGSFIELD_MCP_GENERATE_IMAGE", "arguments": {"params": params}}],
        "sync_response_to_workbench": False,
    }
    assert set(params) == {"prompt", "aspect_ratio", "count", "get_cost", "model"}
    assert params["get_cost"] is True and params["count"] == 1 and params["model"]
    assert params["aspect_ratio"] == "4:5"
    prompt = params["prompt"].lower()
    assert all(term in prompt for term in ("cyan", "lavender", "reflection", "top quarter"))
    assert all(term not in prompt for term in ("http", "github", "attachment", "reference", "microsoft"))


@given(r"the engineering lab has (an unapproved image|an external designer project|a designer with coding skills|an unexpected team member)", pattern=True)
def change_lab(w, fault):
    from copy import deepcopy

    from deploy.paperclip.pilot import stage
    stage(w.instance)
    rows = w.instance.rows
    if fault == "an unapproved image":
        rows["environments"][0]["config"]["image"] = "different:latest"
    elif fault == "an external designer project":
        rows["agents"][1]["permissions"]["authorizationPolicy"]["trustBoundary"]["projectIds"] = ["foreign"]
    elif fault == "a designer with coding skills":
        rows["agents"][1]["adapterConfig"]["paperclipSkillSync"]["desiredSkills"] = ["vercel-react-best-practices"]
    else:
        rows["agents"].append({"id": "new-agent"})
    w.before = deepcopy(rows)
    w.instance.actions.clear()


@then("the engineering mismatch is rejected without a new grant or run")
def reject_lab(w):
    assert w.pilot_error in {"Unexpected environment settings", "Check Designer permissions",
                             "Check Designer skill assignment", "Unexpected team in pilot"}
    assert not w.instance.actions and w.instance.rows == w.before


@given("a saved offline mock with a subscription receipt")
def offline_mock(w):
    from unittest.mock import MagicMock
    from uuid import uuid4

    w.provider_fixture = True
    w.issue = {"id": str(uuid4()), "companyId": w.a, "projectId": w.x}
    w.usage = dict(
        inputTokens=12806,
        cachedInputTokens=110848,
        outputTokens=7345,
        rawInputIncludesCached=False,
        model="gpt-6.2-sol",
        billingType="subscription_included",
    )
    w.mock_text = "Take a look\n```html\n<!doctype html><title>Example</title>\n```"
    w.client = MagicMock()
    w.client.identity.return_value = {"userId": "owner"}
    files = []
    w.client._request.return_value = files
    w.render = MagicMock(return_value=b"png")

    def attach(cid, iid, name, data):
        assert cid == w.a and iid == w.issue["id"] and data == b"png"
        files.append(
            dict(
                originalFilename=name,
                createdByUserId="owner",
                companyId=cid,
                issueId=iid,
                id=str(uuid4()),
                contentType="image/png",
            )
        )
        return files[-1]

    w.client.attach_preview.side_effect = attach


@given("rendering the mock fails")
def failed_render(w):
    from factory.workers import WorkerError

    w.render.side_effect = WorkerError("Browser offline")


@when("the result is published twice")
def twice(w):
    from factory.results import present, usage_line

    w.outputs = [
        present(w.client, w.issue, w.mock_text, usage_line(w.usage), render=w.render)
        for _ in range(2)
    ]
    assert w.outputs[0] == w.outputs[1]


@then("one issue image is shown above the source with a single usage receipt")
def one_attachment(w):
    answer = w.outputs[0]
    assert answer.startswith("![") and answer.index("/api/attachments/") < answer.index(
        "```html"
    )
    assert (
        answer.count("130,999") == 1
        and "subscription" in answer
        and "$0.110147" in answer
    )
    assert w.client.attach_preview.call_count == w.render.call_count == 1


@then("the receipt identifies the missing preview and keeps the source")
def preserve_result(w):
    assert "Preview unavailable" in w.outputs[0] and "130,999" in w.outputs[0]
    assert w.mock_text in w.outputs[0] and not w.client.attach_preview.called


@when("the operator installs a designer twice for the same project")
def install_twice(w):
    from unittest.mock import MagicMock

    from factory.native_sync import cached_team, install_designer, mapping

    w.board = MagicMock()
    w.board.hire_role.return_value = "designer-for-x"
    for _ in range(2):
        w.team = cached_team(mapping(w.db, w.x))
        install_designer(w.db, w.board, w.x, w.team)


@then("the designer is bound once to the project under its PM")
def one_designer(w):
    assert w.board.hire_role.call_count == 1
    args = w.board.hire_role.call_args.kwargs
    assert args["pid"] == w.x and args["cid"] == w.a and args["manager"] == "pm"
    assert (
        args["role"] == "designer" and w.team["agents"]["designer"] == "designer-for-x"
    )


@given("a reviewed four-role company package")
def release_source(w):
    from deploy.paperclip.company import ROOT, drift, files
    w.package = files()
    assert not drift(ROOT/"company", w.package)
    assert len([key for key in w.package if key.startswith("agents/")]) == 4
    assert all("aiConnection" not in s and "grantId" not in s for s in w.package.values())


@when("a maintainer edits just the PM guide in a fork")
def edit_release(w):
    import shutil
    import tempfile
    from pathlib import Path

    from deploy.paperclip.company import ROOT, files
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for folder in ("roles", "deploy/paperclip/skills"):
            shutil.copytree(ROOT/folder, root/folder)
        (root/"roles/pm.md").write_text("A forked guide")
        w.fork = files(root)


@then("the original release detects the changed PM and preserves the other guides")
def check_release(w):
    from deploy.paperclip.company import ROOT, drift
    assert drift(ROOT/"company", w.fork) == ["agents/pm/AGENTS.md"]


@then("the four distinct lab roles have pinned guidance and no automatic wake")
def team_staged(w):
    assert w.first==w.second
    assert set(w.second["roles"])=={"pm","designer","developer","reviewer"}
    agents=w.instance.rows["agents"]
    assert len({a["id"] for a in agents})==4
    assert len(w.instance.rows["access-members"])==4
    for a in agents:
        model="gpt-6.3-astra" if a["role"] in ("pm", "designer") else "gpt-6.2-sol"
        assert a["adapterConfig"]["model"]==model
        assert a["adapterConfig"]["modelReasoningEffort"]=="medium"
        assert not a["runtimeConfig"]["heartbeat"]["wakeOnDemand"]
        assert a["lifecycleHolds"]==["setup"]
        assert any(skill.endswith("/darkroom-interface-review") for skill in a["desiredSkills"])
        if a["role"]=="pm":
            assert {k.split("/")[-1] for k in a["desiredSkills"]}=={"create-prd","interview-script","darkroom-interface-review"}


@given(r"a tested preview and a (matching|different revision|rejected|missing check) review",pattern=True)
def reviewed_preview(w, kind):
    w.revision="a"*64
    w.review=("REJECT " if kind=="rejected" else "APPROVE ")+("b"*64 if kind=="different revision" else w.revision)
    w.checked=kind!="missing check"


@when("the operator checks the review for PM handoff")
def acceptance_allowed(w):
    from deploy.paperclip.rehearsal import gate
    w.allowed=gate(w.review,w.revision,w.checked)


@then(r"the acceptance gate is (open|closed)",pattern=True)
def verdict_expected(w, state):
    assert w.allowed==(state=="open")


@given("an assigned offline design guide with a replaced reference")
def edited_skill(w):
    from factory.skill_pack import REVISION, VERCEL
    w.provider_fixture = True
    w.entry = dict(slug="web-design-guidelines", companyId=w.a, sourceLocator=VERCEL,
                   sourceRef=REVISION,id="guide",currentVersionId="v1", key="github/guide")


@when("the Studio worker loads the reference")
def get_reference(w):
    from factory.skill_pack import reference
    from factory.workers import WorkerError
    def api(method,path):
        assert method=="GET" and path.endswith("/guide/files?path=references%2Fcommand.md")
        return dict(versionId="v1",skillId="guide",path="references/command.md",
                    executable=False,content="unreviewed",encoding="utf8")
    try:
        reference(api, w.a, w.entry)
    except WorkerError as exc:
        w.error = str(exc)


@then("the modified file is withheld before the model runs")
def reference_rejected(w):
    assert "reference" in w.error


@given("an 18 percent selector that also loads another script")
def extra_script(w):
    w.patch = """```html
<label class="chip"><input id="tip18" type="radio" name="tip" value="18">
<span><b aria-hidden="true">✓</b>18%</span></label><script src="/extra.js"></script>
```
```css
.choices { grid-template-columns: repeat(2, minmax(0, 1fr)); }
```"""


@when("the lab validates the submitted change")
def validate_patch(w):
    from deploy.paperclip.trial import build
    try:
        w.page = build(w.patch)
    except ValueError as exc:
        w.error = str(exc)


@then("the new page is withheld from staging")
def patch_rejected(w):
    assert w.error == "Unapproved selector" and not getattr(w, "page", None)


@given(r"a candidate native team with (.+)", pattern=True)
def missing_prerequisite(w, gap):
    from deploy.paperclip.company import NAMES
    from factory.paperclip_codex import workspace
    w.provider_fixture = True
    pid = "55bc4a48-007e-458a-9001-7f9022257231"
    w.team = dict(company_id=w.a, project_id=pid, agents=dict(NAMES))
    w.candidate = dict(companyId=w.a, id=pid, visibility="private",
        primaryWorkspace=dict(id="receipt-demo", cwd=workspace(pid)),
        executionWorkspacePolicy=dict(enabled=True, allowIssueOverride=False,
            sharedWorkspaceConcurrency="serialize", defaultMode="shared_workspace",
            defaultProjectWorkspaceId="receipt-demo", workspaceStrategy=dict(type="project_primary")))
    owner = "foreign" if gap == "foreign project credentials" else w.a
    w.grants = [dict(companyId=owner, provider="openai", method="api_key",
                     ownership="shared", status="connected", id="test", grantId="assigned")]
    w.policies = [dict(companyId=w.a, scopeType="company", scopeId=w.a, metric="billed_cents",
                  windowKind="calendar_month_utc", isActive=True, amount=5000, hardStopEnabled=True,
                  unpricedUsagePolicy="block", reservationCents=0 if gap=="missing run reservation" else 50)]
    w.preview = gap != "missing browser evidence"


@when("the operator checks the provider switch")
def check_product_plan(w):
    from deploy.paperclip.cutover import plan
    w.report = plan(w.team, w.candidate, w.grants, w.policies, drift=[], preview=w.preview)


@then(r"the existing product stays active with a report of (.+)", pattern=True)
def no_change(w, gap):
    assert w.report["action"] == "keep current team"
    assert w.report["gaps"] == [gap]


@given("a native Codex workspace for one Studio project")
def native_workspace(w):
    missing_prerequisite(w, "")


@when("an agent tries the same command for a different project")
def foreign_workspace(w):
    from factory.paperclip_codex import check_project
    w.candidate["primaryWorkspace"]["cwd"]="/var/lib/darkroom-paperclip/projects/foreign"
    try:
        check_project(w.team,w.candidate)
    except PaperclipError as exc:
        w.error=str(exc)


@then("the sandbox request is rejected before any model call")
def workspace_denied(w):
    assert "workspace" in w.error


@given("a dedicated empty preview target that promotes its first upload")
def first_promotion(w):
    from factory.product_providers import Vercel
    w.provider_fixture=True
    w.host={"id":"project","team":"team","name":"darkroom-sample"}
    w.uploads=[]
    w.vercel=Vercel("fixture","team")
    def api(path,method="GET",body=None,**kw):
        if path=="/v9/projects/project":
            production={"id":"1"} if w.uploads else {}
            return dict(id="project",accountId="team",targets={"production":production})
        if path=="/v6/deployments":
            return {"deployments":[]}
        if method=="POST":
            assert path=="/v13/deployments" and body["target"]=="staging"
            w.uploads.append(body)
            return dict(id=str(len(w.uploads)),projectId="project",target="production" if len(w.uploads)==1 else "staging")
        assert path.endswith("/deployments/1")
        return dict(id="1",projectId="project",readyState="READY",target="production",meta=w.uploads[0]["meta"])
    w.vercel.api=api


@when("Studio prepares the first product preview")
def first_preview(w):
    w.first=w.vercel.create(w.host,{"public/index.html":"product"},"a"*40,"deploy")
    w.vercel.prepare_preview(w.host)


@then("only an empty marker reaches the production target and the sample goes to staging")
def marker_only(w):
    marker,sample=w.uploads
    assert [f["file"] for f in marker["files"]]==["404.html"]
    assert "product" not in marker["files"][0]["data"]
    assert sample["files"][0]["data"]=="product"
    assert w.first["target"]=="staging"

@when("the old worker receives a run assigned to a native Codex agent")
def reject_duplicate(w):
    from factory.native_delivery import dispatch

    w.native.roles["pm"]["adapterType"] = "codex_local"
    try:
        dispatch(w.db, w.chat_client, "native")
    except PermissionError:
        return
    raise AssertionError("Native Codex reached process delivery")


@then("the worker makes no request and creates no second accounting record")
def no_duplicate(w):
    assert not w.chat_inputs
    assert not w.db.execute("SELECT 1 FROM native_receipts").fetchone()
    assert not w.db.execute("SELECT 1 FROM dr_calls").fetchone()


@then("Darkroom requires board approval for hires and only PM can assign within its private project")
def primary_team_policy(w):
    rows = w.instance.rows
    primary, = [c for c in rows["companies"] if c["name"] == "Darkroom"]
    assert primary["id"] == w.second["company"]
    assert primary["requireBoardApprovalForNewAgents"] is True
    project, = rows["projects"]
    assert project["visibility"] == "private" and project["status"] == "in_progress"
    assert {a["name"] for a in rows["agents"]} == {"PM", "Product Designer", "Developer", "Reviewer"}
    for agent in rows["agents"]:
        permissions = agent["permissions"]
        assert permissions["canAssignTasks"] is (agent["name"] == "PM")
        assert permissions["canCreateAgents"] is False
        assert permissions["authorizationPolicy"]["trustBoundary"] == {
            "mode": "low_trust_review", "companyId": primary["id"], "projectIds": [project["id"]]
        }


@given(r"a static implementation with (matching|absent|different|rejected|unchecked) staging authorization", pattern=True)
def static_approval(w, authorization):
    from hashlib import sha256

    w.implementation = b"<!doctype html><title>Example</title>"
    digest = sha256(w.implementation).hexdigest()
    w.authorized = {"different": "c" * 64, "absent": None}.get(authorization, digest)
    w.evidence = {"passed": authorization != "unchecked", "sha256": digest}
    w.verdict = ("REJECT " if authorization == "rejected" else "APPROVE ") + digest
    w.provider_fixture = True


@when("the operator requests publication of the checked implementation")
def try_static_release(w):
    from unittest.mock import patch

    from deploy.paperclip import trial

    with patch.object(trial, "preview") as publish:
        try:
            trial.release({}, w.implementation, w.evidence, w.verdict, w.authorized)
        except RuntimeError as exc:
            assert "staging" in str(exc)
        w.upload_count = publish.call_count


@then(r"the staging client is called (\d+) times", pattern=True)
def static_uploads(w, times):
    assert w.upload_count == int(times)


@given(r"a synthetic change with a (positive|negative) independent review and no staging consent", pattern=True)
def pending_consent(w, verdict):
    from hashlib import sha256

    from .trial_fixture import Board

    w.provider_fixture = True
    w.board = Board()
    html = "<!doctype html><html><title>Private</title></html>"
    w.board.patch = "```html\n" + html + "\n```"
    w.board.digest = sha256(html.encode()).hexdigest()
    w.board.verdict = "APPROVE" if verdict == "positive" else "REJECT"


@when("the operator runs the change until the first stop")
def run_until_paused(w):
    from unittest.mock import patch

    from deploy.paperclip import rehearsal, trial

    evidence = dict(passed=True, sha256=w.board.digest, summary="fixture")
    with (
        patch.object(trial, "audit", return_value=w.board.team),
        patch.object(rehearsal, "audit", return_value=w.board.team),
        patch.object(trial, "check_team", return_value=[]),
        patch.object(trial, "check", return_value=evidence),
        patch.object(trial, "preview") as staging,
        patch.object(trial, "print"),
    ):
        try:
            trial.run(w.board, "lab", "project", name="breakdown")
        except RuntimeError as exc:
            w.stop = str(exc)
        else:
            raise AssertionError("The operator did not stop")
        w.upload_count = staging.call_count


@then("the root waits in backlog and the design and implementation are done")
def pause_without_repair(w):
    assert [i["status"] for i in w.board.issues[:3]] == ["backlog", "done", "done"]


@then(r"the review is (done|backlog) with four assignments, restored demand and no staging upload", pattern=True)
def pause_review(w, status):
    assert w.board.issues[3]["status"] == status
    assert ("before staging" if status == "done" else "Review stopped") in w.stop
    assert len(w.board.runs) == 4 and w.upload_count == 0
    for aid in w.board.team["roles"].values():
        assert w.board.rows["agents/" + aid]["runtimeConfig"]["heartbeat"]["wakeOnDemand"]
