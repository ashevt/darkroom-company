"""Execute handoffs with private real Git and isolated model/hosting fixtures."""

import json
from unittest.mock import patch

from factory import access
from factory.dispatch import tick
from factory.exercise import Assets, exercise
from factory.local_product_git import LocalProductGit
from factory.workers import Responses

from . import given, then, when
from .pilot_steps import ScriptedModel, csv_project
from .provider_steps import setup


def prepare(w, *, additional_template=None, native_issue=None):
    setup(w)
    w.host.served = "latest"
    base = w.product.head(w.repo, "main")
    w.template = w.product.change(
        w.repo,
        "main",
        base,
        {**csv_project(w), **(additional_template or {})},
        "Versioned product template",
        "template",
    )
    w.prompts = []
    w.uploaded = {}
    provider_create = w.host.create

    def create(host, files, revision, op, target):
        response = provider_create(host, files, revision, op, target)
        w.uploaded[("https://" + response["url"], revision)] = dict(files)
        return response

    w.host.create = create
    local_get = Assets.get

    def hosted(assets, path):
        if not assets.url:
            return local_get(assets, path)
        files = w.uploaded[(assets.url, assets.revision)]
        return local_get(Assets({"revision": assets.revision, "files": files}), path)

    w.stack.enter_context(patch.object(Assets, "get", hosted))
    w.stack.enter_context(
        patch.object(LocalProductGit, "pr", return_value="https://github.com/fixture/product/pull/7")
    )

    def response(body, key, op):
        params = json.loads(body)
        operation = params["text"]["format"]["name"]
        data = json.loads(params["input"])
        w.prompts.append((operation, params["instructions"], data))
        if operation in ("scope", "develop"):
            answer = ScriptedModel().ask(
                type("Actor", (), {"role": operation, "agent": "fixture"})(), operation
            )
        elif operation == "review" and "only exports PDF" in data["user_instructions"].get(
            "docs/user-guide.md", ""
        ):
            clause = next(
                path
                for path, content in data["project"].items()
                if path.startswith("docs/clauses/") and "CSV" in content
            )
            answer = {
                "approved": False,
                "evidence": f"docs/user-guide.md#export contradicts {clause} on CSV.",
                "new_check": f"Update docs/user-guide.md#export to match {clause} and verify the download instructions.",
            }
        elif operation == "review":
            answer = {
                "approved": data["observed"]["passed"],
                "evidence": "Compared the downloaded file with the founder's fixture.",
                "new_check": "",
            }
        elif operation == "accept":
            answer = {
                "accepted": data["observed"]["passed"],
                "observed": "Followed the served CSV link and compared both rows.",
                "limitations": "Synthetic fixture.",
            }
        elif operation == "assignment":
            answer = {
                "completed": True,
                "title": "Export announcement",
                "summary": "Draft for review.",
                "markdown": "The product exports a synthetic CSV.",
                "references": ["README.md"],
                "limitations": "Synthetic release.",
            }
        elif operation == "assignment_review":
            draft = data["submission"]["artifact_path"]
            matches = (
                "The product exports" in data["cited_project_files"][draft]
                and "README.md" in data["cited_project_files"]
            )
            answer = {
                "approved": matches,
                "evidence": "Read the draft and cited revision.",
                "new_check": "" if matches else "Compare both files.",
            }
        else:
            raise AssertionError(operation)
        return {
            "model": params["model"],
            "id": "fixture-" + op,
            "status": "completed",
            "usage": {"input_tokens": 60, "output_tokens": 20},
            "output": [
                {"type": "message", "content": [{"type": "output_text", "text": json.dumps(answer)}]}
            ],
        }

    w.model = Responses(w.db, w.eng.ledger, sender=response, api_key="fixture")
    goal = "Export the founder's corrected amount as a CSV."
    if native_issue:
        w.run = w.eng.start(w.a, w.x, "owner", "paperclip/" + native_issue, goal, run_limit_usd="0.50")
        w.key = (w.a, w.x, w.run["id"])
    else:
        w.start(goal)
    w.tick = lambda: tick(w.db, *w.key, provisioner=w.service, model_client=w.model, exercise=exercise)


def approved(w):
    prepare(w)
    w.card = w.tick()["decisions"][0]
    w.answer("approve")


def reviewed(w):
    approved(w)
    w.candidate = w.tick()["candidate"]
    assert w.candidate["baseline"]["passed"] is False and w.candidate["developer_check"]["passed"] is True
    run = w.tick()
    assert run["review"]["approved"] and run["review"]["revision"] == w.candidate["revision"]
    deployed = w.service.verify(w.a, w.x, w.candidate["revision"])
    w.observation = exercise(run["scope"], w.service.snapshot(w.a, w.x, deployed["revision"]), deployed)
    assert w.observation["passed"] and w.observation["actual"] == "amount\n350"


@given("the founder agreed to the outcome in an identifiable decision")
def approved_clause(w):
    approved(w)
    assert w.detail()["decision_id"] == w.card["id"]


@when("the PM records the new observable promise in Git")
def record(w):
    w.candidate = w.tick()["candidate"]


@then("the clause has a stable ID and decision link, and the scenario references that ID")
def trace(w):
    clause = w.candidate["clause_id"]
    files = w.product.read(w.repo, w.candidate["contract_revision"])
    assert w.card["id"] in files[f"docs/clauses/{clause}.md"]
    assert f"@covers_{clause}" in files[f"specs/{clause}.feature"]
    assert clause in files["docs/AGENTS.md"] and clause in files["specs/AGENTS.md"]


@given("Reviewer approved C and the PM exercised the agreed path on deployment V of C")
def accepted_ready(w):
    reviewed(w)


@when("the PM accepts the delivery")
def accept(w):
    w.tick()


@then("the parent contains one result with V, C, verified outcome, limitations and cost")
def final(w):
    result = w.detail()["result"]
    assert result["revision"] == w.candidate["revision"] and result["preview_url"] == w.observation["url"]
    assert result["observation"]["actual"] == "amount\n350" and result["limitations"]
    assert (
        result["estimated_usd"] == w.detail()["budget"]["estimated_usd"]
        and float(result["estimated_usd"]) > 0
    )
    assert sum(e["type"] == "accept" for e in w.detail()["events"]) == 1


@given("the owner's initiative went through a PR, review, deployment and acceptance")
def delivered(w):
    reviewed(w)
    w.tick()
    assert w.detail()["status"] == "completed"


@when("the owner opens its history")
def history(w):
    w.audit = w.detail()


@then("the initiative leads to clauses, calls, commit, deployment, evidence and decision author")
def history_links(w):
    run = w.audit
    result = run["result"]
    assert (
        result["pr_url"] == "https://github.com/fixture/product/pull/7"
        and result["deployment_id"] == "deployment-D"
    )
    assert len(run["calls"]) == 4 and len({call["receipt_id"] for call in run["calls"]}) == 4
    assert run["review"]["revision"] == result["revision"] == result["observation"]["revision"]
    assert w.product.head(w.repo, "main") == result["revision"] and result["observation"]["passed"]
    assert run["decisions"][0]["recipient"] == "owner" and any(
        e["actor"] == "owner" and e["type"] == "answered" for e in run["events"]
    )
    trace(w)


@given(
    r"project B has template V, a fresh session and (PM|Developer|Reviewer) may access only B", pattern=True
)
def company_template(w, role):
    w.a, w.x = w.b, w.z
    access.invite(w.db, w.x, "partner", "owner@example.invalid")
    prepare(w)
    if role != "PM":
        w.card = w.tick()["decisions"][0]
        w.answer("approve")
    if role == "Reviewer":
        w.tick()


@when(r"(PM|Developer|Reviewer) opens its assigned work in B", pattern=True)
def role_work(w, role):
    assert w.detail()["role"] == role
    state = w.tick()
    event = next(
        e for e in reversed(state["events"]) if e["actor"] == role and "role_context" in e["payload"]
    )
    w.context = event["payload"]["role_context"]


@then(
    r"its starting context names (roles/(?:pm|developer|reviewer)\.md) at V and B's root guide, and its run record identifies V",
    pattern=True,
)
def started_at_version(w, path):
    ctx = w.context
    assert (
        ctx["company"] == w.b
        and ctx["project"] == w.z
        and ctx["agent"] == access.project_agent_id(w.z, ctx["role"])
    )
    assert (
        ctx["template_revision"] == w.template
        and ctx["root_guide"] == "AGENTS.md"
        and ctx["instructions"] == path
    )
    start = w.product.read(w.repo, ctx["revision"])
    original = w.product.read(w.repo, w.template)
    assert start[path] == original[path] and start["AGENTS.md"] == original["AGENTS.md"]
    assert path in w.prompts[-1][1] and "AGENTS.md" in w.prompts[-1][1]


@given("the template changed from V1 to V2 and Reviewer's V2 file is missing from the workspace")
def lost_guide(w):
    prepare(w)
    w.updated = w.product.change(
        w.repo, "main", w.template, {"roles/reviewer.md": None}, "Lost role guide", "lost-guide"
    )


@when("the factory checks project readiness")
def check_guides(w):
    w.service.check_roles(w.a, w.x)
    w.readiness = w.service.status(w.a, w.x)


@then("the result identifies Reviewer, V2 and the missing path before any paid role execution")
def missing_guide(w):
    role = w.readiness["resources"]["roles"]["checks"]["Reviewer"]
    assert (
        role["status"] == "attention"
        and role["revision"] == w.updated
        and role["missing"] == ["roles/reviewer.md"]
    )
    assert w.detail()["calls"] == [] and w.prompts == []


@given(
    "a founder belongs to A and B, completed an initiative in A, and has switched to a ready project in B"
)
def switch_company(w):
    access.invite(w.db, w.x, "owner", "ira@example.invalid")
    reviewed(w)
    w.original = w.tick()
    w.a, w.x = w.b, w.z
    access.invite(w.db, w.x, "partner", "owner@example.invalid")
    approved(w)


@when("the founder launches an agreed change in B")
def launch_in_b(w):
    for stage in ("development", "review", "acceptance"):
        assert w.detail()["stage"] == stage
        w.tick()


@then("its task, agent resource bindings and charges refer to B")
def scoped_b(w):
    run = w.detail()
    assert run["id"] != w.original["id"] and run["company_id"] == w.b and run["project_id"] == w.z
    assert run["status"] == "completed"
    contexts = [e["payload"]["role_context"] for e in run["events"] if "role_context" in e["payload"]]
    assert len(contexts) == 4 and all(c["company"] == w.b and c["project"] == w.z for c in contexts)
    assert {c["agent"] for c in contexts} == {
        access.project_agent_id(w.z, r) for r in ["PM", "Developer", "Reviewer"]
    }
    assert {c["agent"] for c in run["calls"]} == {c["agent"] for c in contexts}
    assert run["budget"]["estimated_usd"] == w.eng.budget(w.b, w.z)["estimated_usd"]
    assert (
        w.eng.get(w.original["company_id"], w.original["project_id"], w.original["id"])["calls"]
        == w.original["calls"]
    )


@then("a member who belongs only to A cannot retrieve B's result or evidence")
def private_history(w):
    response = w.endpoint("GET", "initiatives/" + w.run["id"], project=w.z, person="ira", status=404)
    assert "revision" not in response and "events" not in response and "result" not in response
    assert all(c["id"] != w.b for c in w.request("GET", "/api/companies", person="ira")["companies"])


@given("an owner has installed a Release Writer with a 0.30 USD cap and an approved product brief")
def funded_writer(w):
    approved(w)
    dept = w.endpoint(
        "POST", "departments", data={"template": "marketing", "request_key": "marketing", "cap_usd": "0.30"}
    )
    w.writer = next(r for r in dept["roles"] if r["name"] == "Release Writer")
    assert w.writer["budget_micros"] == 300000


@when("the owner assigns release notes to that role and starts the assignment")
def run_writer(w):
    from factory.task_dispatch import tick as child_tick

    prefix = "initiatives/" + w.run["id"]
    w.child = w.endpoint(
        "POST",
        prefix + "/subtasks",
        data={"request_key": "release-note", "title": "Draft release notes", "assignee": w.writer["id"]},
    )
    w.endpoint("POST", prefix + "/run-with-subtasks", data={})
    assert child_tick(w.db, *w.key, provisioner=w.service, model_client=w.model)
    assert child_tick(w.db, *w.key, provisioner=w.service, model_client=w.model)


@then(
    "the independent Reviewer approves a cited Markdown draft from the pinned writer version in this project's repository"
)
def writer_evidence(w):
    run = w.detail()
    child = next(t for t in run["subtasks"] if t["id"] == w.child["id"])
    assert child["status"] == "completed"
    event = next(
        e
        for e in run["events"]
        if e["type"] == "subtask_evidence" and e["payload"]["task_id"] == child["id"]
    )
    proof = event["payload"]
    assert event["actor"] == w.writer["id"] and proof["role_version"] == w.writer["instruction_version"]
    assert (
        proof["artifact_path"].startswith("docs/drafts/")
        and run["subtask_base_revision"] == proof["revision"]
    )
    files = w.product.read(w.repo, proof["revision"])
    assert "(../../README.md)" in files[proof["artifact_path"]] and "README.md" in files
    verdict = next(
        e for e in run["events"] if e["type"] == "subtask_review" and e["payload"]["task_id"] == child["id"]
    )
    assert verdict["actor"] == w.writer["reviewer_id"] and verdict["payload"]["approved"] is True


@given("the PM requests medium reasoning, its adapter does not support it and fallback is disallowed")
def unsupported_model(w):
    from os import environ

    prepare(w)
    w.stack.enter_context(patch.dict(environ, {"DARKROOM_REASONING_PM": "medium"}))


@when("setup validates the role before the first paid run")
def check_reasoning(w):
    w.service.check_roles(w.a, w.x)
    w.setup = w.service.status(w.a, w.x)
    w.tick()  # Also check a manual attempt cannot bypass the preflight.


@then("the owner sees the unsupported setting and no paid fallback call is sent")
def config_error(w):
    state = w.setup["resources"]["roles"]["checks"]["PM"]
    assert state["status"] == "attention" and state["requested_reasoning"] == "medium"
    assert "medium" not in state["supported_reasoning"]
    assert w.detail()["calls"] == [] and w.prompts == []


@given(
    "the PM recorded an agreed rule, source and independent example totaling 125 and the baseline returns 120"
)
def arithmetic_input(w):
    from factory.knowledge import clause_files

    w.local_product()
    w.start("Export the sum of the synthetic founder-provided amounts 80 and 45.")
    w.numeric = {
        "given": "The input has amounts 80 and 45.",
        "when": "The visitor downloads the total.",
        "then": "The document contains 125.",
        "reference": "Founder-provided immutable fixture: 80 + 45 = 125.",
        "setup": [],
        "trigger": "click",
        "control": "Total",
        "observe": "download",
        "target": "total.txt",
        "expected": "125",
    }
    proposal = {**w.scope("Export the sum of the input amounts."), "example": w.numeric}
    w.card = w.stage("PM", "numeric", "propose", proposal)["decisions"][0]
    w.answer("approve")
    w.numeric_scope = w.detail()["scope"]
    files = clause_files("TOTAL-1", proposal["outcome"], w.card["id"], w.numeric)
    files.update(
        {
            "public/index.html": '<a download href="total.txt">Total</a>',
            "public/total.txt": "120",
            "docs/reference.md": w.numeric["reference"],
        }
    )
    head = w.product.head(w.repo, "main")
    w.old = w.product.change(
        w.repo, "main", head, files, "Record the independent fixture and baseline", "initial-total"
    )
    w.red = exercise(w.numeric_scope, {"revision": w.old, "files": w.product.read(w.repo, w.old)})
    assert w.red["actual"] == "120" and w.red["passed"] is False


@when("Developer runs the same example against the corrected revision")
def corrected_total(w):
    w.correct = w.product.change(
        w.repo, "main", w.old, {"public/total.txt": "125"}, "Correct output", "fix-total"
    )
    w.green = exercise(w.numeric_scope, {"revision": w.correct, "files": w.product.read(w.repo, w.correct)})


@then("evidence shows the original 120 instead of 125 and the corrected result of 125")
def total_evidence(w):
    assert w.red["expected"] == "125" and w.red["actual"] == "120" and not w.red["passed"]
    assert w.green["expected"] == "125" and w.green["actual"] == "125" and w.green["passed"]
    assert w.old != w.correct and w.green["revision"] == w.correct and w.red["revision"] == w.old


@given(
    "an invited founder has a ready project, an approved bounded run and an agreed synthetic CSV export example"
)
def pilot_founder(w):
    w.a, w.x = w.b, w.z
    invited = access.invite(w.db, w.x, "partner", "owner@example.invalid")
    assert invited["id"] == "owner" and invited["role"] == "member"
    approved(w)
    w.service._bind(w.a, w.x, "supabase", {"status": "ready", "id": "fixture-product-store"})
    w.service.check_roles(w.a, w.x)
    assert w.service.status(w.a, w.x)["setup_status"] == "ready"
    run = w.detail()
    assert run["decision_id"] == w.card["id"] and run["scope"]["example"]["expected"] == "amount\n350"
    assert run["budget"]["limit_usd"]


@given("the fixture product needs a change to produce the agreed CSV")
def changed_csv(w):
    baseline = w.service.snapshot(w.a, w.x)
    observed = exercise(w.detail()["scope"], baseline)
    assert observed["passed"] is False


@when("the founder starts delivery from the parent initiative")
def full_delivery(w):
    authorized = w.detail()
    assert authorized["stage"] == "development" and authorized["id"] == w.run["id"]
    w.candidate = w.tick()["candidate"]
    reviewed = w.tick()
    assert reviewed["review"]["approved"] and reviewed["review"]["revision"] == w.candidate["revision"]
    accepted = w.tick()
    assert accepted["status"] == "completed"
    w.audit = w.detail()
    w.observation = w.audit["result"]["observation"]


@then("the parent eventually contains one PM-accepted result with a working preview and total run spend")
def one_parent_result(w):
    final(w)
    result = w.audit["result"]
    assert (
        result["observation"]["passed"]
        and w.service.verify(w.a, w.x, result["revision"])["url"] == result["preview_url"]
    )
    assert len(w.endpoint("GET", "workspace")["initiatives"]) == 1


@then("a tester can sign in with Google and download the agreed CSV from that revision")
def signed_download(w):
    from .provider_steps import product_account_client

    result = w.audit["result"]
    snapshot = w.service.snapshot(w.a, w.x, result["revision"])
    deployed = w.service.verify(w.a, w.x, snapshot["revision"])
    assets = Assets(snapshot, deployed["url"])
    # Execute only the trusted first-party account code that was actually delivered.
    assert assets.get("/account/account.js")[2] == w.provision._template()["public/account/account.js"]
    import re
    from urllib.parse import urljoin

    entry = urljoin(deployed["url"], "/account/")
    scripts = re.findall(r"""<script\b[^>]*?\bsrc=["']([^"']+)["']""", assets.get("/account/index.html")[2])
    assert urljoin(entry, "account.js") in {urljoin(entry, src) for src in scripts}
    receipt = product_account_client(w, origin=deployed["url"])
    assert receipt["first"] and receipt["returning"]
    observation = exercise(w.audit["scope"], snapshot, deployed)
    assert (
        observation["passed"]
        and observation["actual"] == "amount\n350"
        and observation["revision"] == result["revision"]
    )


@then(
    "the task history links the clause, Developer's PR, independent review, deployment and PM acceptance to their revisions"
)
def pilot_links(w):
    history_links(w)


@given("a passing scenario and accepted clause require export B but user instructions still promise only A")
def obsolete(w):
    prepare(
        w,
        additional_template={
            "docs/user-guide.md": "# User guide\n\n## Export\n\nThe product only exports PDF.\n"
        },
    )
    w.card = w.tick()["decisions"][0]
    w.answer("approve")
    w.candidate = w.tick()["candidate"]
    assert w.candidate["developer_check"]["passed"] and w.detail()["stage"] == "review"


@when("Reviewer checks the candidate")
def review_documents(w):
    w.result = w.tick()


@then("it returns to Developer with the obsolete section and accepted clause before PM acceptance")
def obsolete_return(w):
    run = w.result
    verdict = run["review"]
    assert run["stage"] == "development" and run["result"] is None
    assert not verdict["approved"] and verdict["revision"] == w.candidate["revision"]
    assert (
        "docs/user-guide.md#export" in verdict["new_check"]
        and w.candidate["clause_id"] in verdict["new_check"]
    )
    assert not any(event["type"] == "accept" for event in run["events"])
