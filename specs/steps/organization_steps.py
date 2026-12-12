from factory import organization as org
from factory.paperclip_codex import heartbeat, profile, worktrees

from . import given, then, when


@given("a private software team with four installed agents")
def software(w):
    w.team = {
        "company_id": w.a,
        "project_id": w.x,
        "agents": {r: r for r in ("pm", "designer", "developer", "reviewer")},
    }


@when("the PM prepares a design for independent review")
def design(w):
    w.issue = org.review_issue(w.team, "Design")


@then("the issue requests its PM watchdog and a separate reviewer")
def policy(w):
    assert w.issue["watchdog"]["agentId"] == "pm"
    assert w.issue["executionPolicy"]["stages"][0]["participants"] == [
        {"type": "agent", "agentId": "reviewer"}
    ]


@then("every role allows both silence thresholds without an interval wake")
def limits(w):
    for role in [*w.team["agents"], *org.STAFF]:
        assert profile("55bc4a48-007e-458a-9001-7f9022257231", role)["timeoutSec"] > 900
        assert heartbeat(role)["enabled"] is False


@when("the PM plans two independent changes")
def plan(w):
    w.parts = org.changes(w.team, "root", ["API contract", "Web UI"])
    w.join = org.integration(
        w.team,
        "root",
        [dict(x, id=str(i), companyId=w.a) for i, x in enumerate(w.parts)],
    )


@then("the changes share a parent and the integration depends on both")
def dependency(w):
    assert all(x["parentId"] == "root" for x in w.parts)
    assert w.join["blockedByIssueIds"] == ["0", "1"] and w.join["status"] == "blocked"


@then("two developer slots require isolated Git worktrees")
def concurrent(w):
    assert heartbeat("developer")["maxConcurrentRuns"] == 1
    assert heartbeat("developer", parallel=True)["maxConcurrentRuns"] == 2
    assert worktrees("checkout")["workspaceStrategy"]["type"] == "git_worktree"


@given("a candidate that saves tokens but misses a reference defect")
def regression(w):
    w.base = {"reference/citation": True, "holdout/foreign": True}
    w.variant = {**w.base, "reference/citation": False}


@when("the improvement agent evaluates the candidate")
def compare(w):
    w.report = org.compare(w.base, w.variant)


@then("the baseline stays and the failed check is reported")
def retain(w):
    assert w.report == {"decision": "retain", "failed": ["reference/citation"]}


@given("an approved employee already covers the requested capability")
def available(w):
    w.catalog = {"draft PRD": "PM"}


@when("HR assesses the request")
def ask(w):
    w.result = org.staffing("draft PRD", w.catalog, {})


@then("HR recommends reuse without a hire or an additional permission")
def reuse(w):
    assert w.result == "reuse" and w.catalog == {"draft PRD": "PM"}
