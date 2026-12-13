from . import given, then, when


@given("the founder requested a complete final document")
def initial(w):
    w.start("Prepare a complete final document")


@when("the PM proposes a narrower first delivery")
@when("the PM finishes preparing the proposal")
def propose(w):
    w.proposal()


@then("the parent shows both the original goal and the proposed part")
def preserved(w):
    parent = w.detail()
    assert parent["goal"] == "Prepare a complete final document"
    assert parent["proposal"]["outcome"] == "Export a corrected CSV"


@given("two possible scopes produce different outcomes and the founder has not chosen one")
def undecided(w):
    w.start("Compare a prototype CSV export with a complete production filing")
    assert w.detail()["scope"] is None


@then("the proposal shows the boundaries, example and open choice, and implementation awaits agreement")
def await_agreement(w):
    run = w.detail()
    card = run["decisions"][0]
    assert run["proposal"]["exclusions"] == "production filing"
    assert run["proposal"]["example"]["then"] == "CSV contains 350"
    assert card["recipient"] == "owner" and card["status"] == "open" and len(card["options"]) > 1
    assert run["status"] == "awaiting_decision" and w.eng.claim(*w.key, "developer") is None


@given("the assigned PM has scheduling disabled and no active initiative")
def no_initiative(w):
    state = w.endpoint("GET", "workspace")
    assert state["routines"] == [] and state["initiatives"] == []


@when("the founder sends an instruction to the PM from the project")
def start(w):
    w.start()


@then("exactly one run is associated with the request")
def one_run(w):
    assert [r["id"] for r in w.endpoint("GET", "workspace")["initiatives"]] == [w.run["id"]]


@given("the parent already has an open decision for the founder on the output format")
def format_choice(w):
    w.start("Select an export format")
    w.proposal()


@when("the same choice event is redelivered")
def duplicate_choice(w):
    w.proposal()


@then("the founder sees exactly one open Decisions card for this choice linked to the parent")
def one_card(w):
    cards = w.endpoint("GET", "workspace")["decisions"]
    assert [(d["id"], d["run_id"], d["status"]) for d in cards] == [(w.card["id"], w.run["id"], "open")]


@given("the founder answered the card and the first delivery already resumed the task")
def answered(w):
    w.start()
    w.proposal()
    w.answer("approve")
    assert w.detail()["stage"] == "development"


@when("the handler receives the same answer again")
def repeat(w):
    w.answer("approve")


@then("there is one decision and one continuation")
def one_continuation(w):
    run = w.detail()
    assert len(run["decisions"]) == 1 and run["decisions"][0]["answer"] == "approve"
    assert len([e for e in run["events"] if e["type"] == "answered"]) == 1
    assert len(w.eng.runnable()) == 1 and run["stage"] == "development"


@given("the contract supports format A and a Decisions card proposes B")
@given("the accepted contract requires export A and someone proposed export B during implementation")
def change_contract(w):
    w.start()
    w.proposal()
    w.answer("approve")
    w.previous_scope = w.detail()["scope"]
    from factory.knowledge import clause_files

    w.local_product()
    accepted = clause_files(
        "EXPORT-1", w.previous_scope["outcome"], w.card["id"], w.previous_scope["example"]
    )
    base = w.product.head(w.repo, "main")
    w.prior_revision = w.product.change(w.repo, "main", base, accepted, "Accepted export A", "scope-1")
    other = w.scope("Export B")
    change = {
        "kind": "scope_change",
        "title": "Replace CSV with B?",
        "options": ["approve", "decline"],
        "recommendation": "decline",
        "consequences": "Changes the export promised to the founder.",
        "proposal": other,
        "affected_checks": ["CSV-1"],
    }
    w.card = w.stage("Developer", "change-scope", "ask", change)["decisions"][-1]


@when("the owner accepts the replacement")
def accept_replacement(w):
    w.answer("approve")


@then("history connects both revisions and identifies affected checks")
def versioned(w):
    run = w.detail()
    first, second = run["decisions"]
    assert run["scope"]["outcome"] == "Export B" and first["data"] == w.previous_scope
    assert first["run_id"] == second["run_id"] == run["id"]
    assert second["data"]["affected_checks"] == ["CSV-1"] and second["answer"] == "approve"


@when("the owner declines the proposal")
def decline(w):
    w.answer("decline")


@then(
    "the decision links to the initiative, the clause still promises only A and work on B has not started"
)
def old_agreement(w):
    run = w.detail()
    assert run["scope"] == w.previous_scope and run["candidate"] is None
    assert w.product.head(w.repo, "main") == w.prior_revision
    clause = w.product.read(w.repo, w.prior_revision)["docs/clauses/EXPORT-1.md"]
    assert w.previous_scope["outcome"] in clause and "Export B" not in clause
    assert run["decisions"][-1]["answer"] == "decline" and run["decisions"][-1]["run_id"] == run["id"]
    assert len(w.eng.runs(w.a, w.x)) == 1


@given("Reviewer approved C1 and the PM has opened Developer's newer preview at C2")
def initial_review(w):
    w.start()
    w.proposal()
    w.answer("approve")
    w.stage(
        "Developer",
        "change-C1",
        "submit",
        {
            "revision": "C1",
            "summary": "Fix the export",
            "pr_url": "https://example.invalid/pull/1",
            "preview_url": "https://example.invalid/C1",
        },
    )
    w.stage(
        "Reviewer",
        "verdict",
        "review",
        {"revision": "C1", "approved": True, "evidence": "Export contained 350."},
    )


@when("the PM attempts to accept C2 using the verdict on C1")
def stale(w):
    w.stage(
        "PM",
        "accept",
        "accept",
        {"revision": "C2", "preview_url": "https://example.invalid/C2", "observed": "CSV shows 350."},
    )


@then("C2 returns to technical review with no final acceptance for C2")
def stale_blocked(w):
    parent = w.detail()
    assert (
        parent["stage"] == "review" and parent["candidate"]["revision"] == "C2" and parent["result"] is None
    )
    assert any(e["type"] == "review_stale" for e in parent["events"])


def tree(w):
    w.start()
    w.uri = "initiatives/" + w.run["id"]
    w.reviewer = next(a["id"] for a in w.endpoint("GET", "workspace")["agents"] if a["role"] == "Reviewer")


def task(w, name, parent=None, depends=()):
    return w.endpoint(
        "POST",
        w.uri + "/subtasks",
        data={
            "request_key": name,
            "title": name,
            "assignee": "owner",
            "parent_id": parent,
            "depends_on": list(depends),
        },
    )


def tasks(w):
    return {t["id"]: t for t in w.detail()["subtasks"]}


@given("a parent has a completed child, a ready assignment and a child waiting on that assignment")
def tree_ready(w):
    tree(w)
    w.done = task(w, "Completed")["id"]
    w.endpoint("POST", w.uri + "/subtasks/" + w.done + "/complete")
    w.ready = task(w, "Ready")["id"]
    w.dependent = task(w, "Dependent", depends=[w.ready])["id"]


@when("the founder selects Run with subtasks")
def select_tree(w):
    w.endpoint("POST", w.uri + "/run-with-subtasks")


@then("the ready child starts once, the dependent child waits and the completed child is skipped")
def started_tree(w):
    t = tasks(w)
    assert [t[i]["status"] for i in (w.ready, w.dependent, w.done)] == ["queued", "waiting", "completed"]
    starts = [e["payload"]["id"] for e in w.detail()["events"] if e["type"] == "subtask_queued"]
    assert starts == [w.ready]


@given("a manual tree run is active and subtask B waits for successful completion of A")
def dependency(w):
    tree(w)
    w.ready = task(w, "A")["id"]
    w.dependent = task(w, "B", depends=[w.ready])["id"]
    select_tree(w)


@when("completion of A is confirmed")
def confirm(w):
    w.endpoint("POST", w.uri + "/subtasks/" + w.ready + "/complete")


@then("B receives one start in the original run")
def next_task(w):
    assert tasks(w)[w.dependent]["status"] == "queued" and tasks(w)[w.dependent]["run_id"] == w.run["id"]
    events = [
        e
        for e in w.detail()["events"]
        if e["type"] == "subtask_queued" and e["payload"]["id"] == w.dependent
    ]
    assert len(events) == 1


@given("the routine root uses Reviewer R and PM P and has no local override")
@given("a routine assigns R by default and the project owner may override one child's reviewer")
def routine(w):
    w.reviewer = next(a["id"] for a in w.endpoint("GET", "workspace")["agents"] if a["role"] == "Reviewer")
    config = w.endpoint(
        "POST",
        "routines",
        data={
            "name": "Development",
            "reviewer_id": w.reviewer,
            "request": "Build for the example.",
            "request_key": "routine",
        },
    )
    w.run = w.endpoint("POST", "routines/" + config["id"] + "/run", data={"request_key": "manual"})
    w.key = (w.a, w.x, w.run["id"])
    w.uri = "initiatives/" + w.run["id"]
    w.ready = task(w, "Parent")["id"]
    w.sibling = task(w, "Sibling")["id"]


@when("Developer creates a second-level subtask after the run started")
def descendant(w):
    parent = w.eng.add_subtask(
        *w.key, "Developer", "second", "Second-level task", "Developer", parent_id=w.ready
    )
    w.nested = parent["id"]


@then("the new task's stages identify R and P")
def inherited(w):
    t = tasks(w)[w.nested]
    assert (t["reviewer"], t["pm"], t["parent_id"]) == (w.reviewer, "PM", w.ready)


@when("the owner assigns S to that child with a reason")
def override(w):
    from .access_steps import invite

    invite(w, "ira", w.x, "owner")
    w.endpoint(
        "PATCH",
        w.uri + "/subtasks/" + w.ready + "/reviewer",
        data={"reviewer_id": "ira", "reason": "Requires a specialist check."},
    )


@then("the child shows S, the owner and the reason and its sibling still shows R")
def override_isolated(w):
    t = tasks(w)
    child = t[w.ready]
    assert (child["reviewer"], child["override_actor"], child["override_reason"]) == (
        "ira",
        "owner",
        "Requires a specialist check.",
    )
    assert t[w.sibling]["reviewer"] == w.reviewer


@given("an attempt remains but Reviewer can name no new source or distinguishing check")
def repetitive(w):
    w.start()
    w.proposal()
    w.answer("approve")

    def submit(rev):
        return w.stage(
            "Developer",
            "submit-" + rev,
            "submit",
            {
                "revision": rev,
                "summary": "Partial CSV artifact",
                "pr_url": "https://fixture.invalid/pull/1",
                "preview_url": "https://fixture.invalid/" + rev,
            },
        )

    submit("first")
    w.stage(
        "Reviewer",
        "review-one",
        "review",
        {
            "revision": "first",
            "approved": False,
            "evidence": "Export total missing.",
            "new_check": "Download twice and compare totals.",
        },
    )
    submit("second")


@when("the team concludes the current review")
def review_again(w):
    w.stage(
        "Reviewer",
        "review-two",
        "review",
        {
            "revision": "second",
            "approved": False,
            "evidence": "Export total missing.",
            "new_check": "Download twice and compare totals.",
        },
    )


@then("the parent shows the partial evidence and missing fact, with no further paid search queued")
def stop_review(w):
    r = w.detail()
    assert r["status"] == "partial" and r["result"]["revision"] == "second" and r["result"]["resume_when"]
    assert "total" in str(r["review"]) and not w.eng.runnable()


@given("a card proposes changing A to B but the owner has since agreed to C for that clause")
def newer_scope(w):
    change_contract(w)
    w.stale_card = w.card
    w.answer("decline")
    replacement = {
        **w.card["data"],
        "title": "Replace CSV with C?",
        "proposal": w.scope("Export C"),
    }
    w.card = w.stage("Developer", "propose-c", "ask", replacement)["decisions"][-1]
    w.answer("approve")
    w.event_count = len(w.detail()["events"])


@when("confirmation for the A-to-B proposal arrives")
def stale_scope_answer(w):
    result = w.endpoint(
        "POST",
        "initiatives/" + w.run["id"] + "/decisions/" + w.stale_card["id"] + "/answer",
        data={"option": "approve", "answer_key": "late-approval-b"},
        status=409,
    )
    w.conflict = result["detail"]


@then("the clause retains C and the PM presents the current discrepancy before any change")
def conflict_visible(w):
    current = w.detail()
    assert current["decision_id"] == w.card["id"] and current["scope"]["outcome"] == "Export C"
    assert len(current["events"]) == w.event_count
    assert "Export C" in w.conflict and "Export B" in w.conflict


@given("a private project with a board request for a public prototype")
def preview_owner(w):
    from .preview_fixture import PreviewBoard

    w.provider_fixture = True
    w.board = PreviewBoard()


@when(
    "the designer, developer, independent reviewer and PM finish their native assignments"
)
def native_delivery_finished(w):
    w.board.finish()


@then("only the matching revision is sent to preview even after a restart")
def published_once(w):
    w.board.sync()
    w.board.sync()
    assert w.board.uploads == [w.board.source.encode()]
    assert "https://one.vercel.app" in w.board.receipt["body"]


@then("a changed page or an agent-created request cannot use this grant")
def rejected_delivery(w):
    for change in ("source", "creator"):
        board = type(w.board)()
        board.finish()
        board.invalidate(change)
        board.sync()
        assert not board.uploads and not board.receipt


@given("the private engineering workspace")
def private_workspace(w):
    from uuid import uuid4

    w.workspace = str(uuid4())


@when("the two engineering profiles are prepared")
def engineering_profiles(w):
    from factory.paperclip_codex import profile

    w.profiles = [profile(w.workspace, r, "subscription") for r in ("developer", "reviewer")]


@then("both allow package installation without forcing a sandbox proxy on host probes")
def engineering_ready(w):
    for p in w.profiles:
        assert p["networkScope"] == "allowlist"
        assert "registry.npmjs.org:443" in p["networkAllowlist"]
        assert not p["env"].get("HTTPS_PROXY") and not p["env"].get("http_proxy")
        assert not p["dangerouslyBypassApprovalsAndSandbox"]
        assert p["filesystemScope"] == "workspace"


@when("the owner requests personal connections for native providers")
def select_personal(w):
    from factory.paperclip_accounts import personal

    w.providers = ("openai", "anthropic", "google")
    w.bindings = [
        personal(dict(provider=p, method="subscription", mode="shared", grantId="old", connectionId="old"))
        for p in w.providers
    ]


@then("the harness keeps its provider and drops the shared grant")
def verify_personal(w):
    for provider, binding in zip(w.providers, w.bindings, strict=True):
        assert binding == dict(mode="responsible_user", provider=provider, method="subscription")


@when("the operator prepares the software and optional department instructions")
def team_guides(w):
    from deploy.paperclip.company import NAMES, files
    from deploy.paperclip.operations import instructions
    from factory.paperclip import studio_guide

    w.studio = [studio_guide(role, instructions(role)) for role in NAMES]
    w.guides = [s for k, s in files().items() if k.endswith("/AGENTS.md")]
    w.guides.extend(instructions(role) for role in ("hr", "sia", "research", "writer"))


@then("every guide connects a local source to an example and a handoff")
def verify_team_guides(w):
    assert len(w.guides) == 8 and len(w.studio) == 4
    for doc in w.guides + w.studio:
        assert doc.count("## Project memory and evidence") == 1
        for term in ("AGENTS.md", "Covers", "Given", "When", "Then", "handoff", "evidence"):
            assert term in doc, term
