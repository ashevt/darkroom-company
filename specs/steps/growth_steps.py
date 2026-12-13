from . import given, then, when
from .access_steps import invite


def project_reviewer(w):
    return next(
        a["id"]
        for a in w.endpoint("GET", "workspace")["agents"]
        if a["role"] == "Reviewer"
    )


@given(
    "the owner of A selected a marketing template with two roles and a reviewer for project X"
)
def template(w):
    w.reviewer = project_reviewer(w)
    w.body = {
        "template": "marketing",
        "request_key": "department-I",
        "reviewer_id": w.reviewer,
    }
    foreign = w.endpoint("GET", "workspace", project=w.z, person="partner")
    w.foreign = (foreign["agents"], foreign["budget"])


@when("the owner installs the template in X")
@when("the factory receives I again")
def install(w):
    w.dept = w.endpoint("POST", "departments", data=w.body)


@then(
    "X shows one marketing department with the specified roles and reviewer bound to X"
)
def installed(w):
    state = w.endpoint("GET", "workspace")
    dept = state["departments"][0]
    assert len(state["departments"]) == 1
    assert dept["id"] == w.dept["id"] and dept["name"] == "Marketing"
    assert len(dept["roles"]) == 2 and all(
        role["reviewer_id"] == w.reviewer for role in dept["roles"]
    )
    assert {r["id"] for r in dept["roles"]} <= {a["id"] for a in state["agents"]}


@then("company B's roster and budget retain their previous values")
def isolated(w):
    foreign = w.endpoint("GET", "workspace", project=w.z, person="partner")
    assert (foreign["agents"], foreign["budget"]) == w.foreign


@given(
    "the department and both assigned roles already exist for installation request I"
)
def present(w):
    template(w)
    install(w)
    w.original = w.dept


@then("the owner sees the same department and role IDs with no duplicate assignments")
def same(w):
    assert [w.original] == w.endpoint("GET", "departments")
    assert w.original == w.dept and len({role["id"] for role in w.dept["roles"]}) == 2


@given(
    r"an owner delegated role creation in X within a budget of (\d+) units using an already authorized tool",
    pattern=True,
)
def delegate(w, cap):
    invite(w, "lena", w.x, "owner")
    w.endpoint(
        "POST",
        "role-delegations",
        data={"builder": "lena", "tools": ["read_project"], "cap_usd": cap},
    )
    w.reviewer = project_reviewer(w)


@given(
    r"a proposed role specifies its purpose, instructions V, model, that tool, a (\d+)-unit cap, reviewer and handoff check",
    pattern=True,
)
def proposed(w, cap):
    w.role = {
        "name": "Evidence researcher",
        "purpose": "Find test fixtures.",
        "instructions": "Look up the approved fixture.",
        "model": "gpt-4.1-mini-2025-04-14",
        "tools": ["read_project"],
        "cap_usd": cap,
        "reviewer_id": w.reviewer,
        "handoff": "Link the file and the index entry.",
    }


@when("the role builder activates the proposal in X")
@when("the role builder submits the proposal")
def submit(w):
    w.proposal_receipt = w.endpoint(
        "POST",
        "role-proposals",
        person="lena",
        data={"role": w.role, "request_key": "request-role"},
    )


@then(
    "the new role in X has those bindings and instruction version V within the delegated cap"
)
def activated(w):
    installed = next(
        r
        for r in w.endpoint("GET", "workspace")["agents"]
        if r["id"] == w.proposal_receipt["role_id"]
    )
    assert (
        w.request("GET", installed["instructions"])["instructions"]
        == w.role["instructions"]
        and installed["model"] == w.role["model"]
    )
    assert installed["budget_micros"] == int(w.role["cap_usd"]) * 1_000_000
    assert (
        installed["reviewer_id"] == w.reviewer
        and installed["permitted_tools"] == w.role["tools"]
    )


@given(
    "the role builder may use existing tools but its new role requires a new provider permission"
)
def outside(w):
    delegate(w, "5")
    proposed(w, "3")
    w.role["tools"].append("external_authority")


@then("the proposal awaits the named owner's decision with the requested grant visible")
def awaiting(w):
    choice = next(
        item
        for item in w.endpoint("GET", "role-proposals")
        if item["id"] == w.proposal_receipt["id"]
    )
    assert choice["status"] == "awaiting_owner" and choice["owner"] == "owner"
    assert "external_authority" in choice["requested_tools"]


@then("the new role has no access to the provider")
def no_role(w):
    assert w.proposal_receipt["role_id"] is None
    assert all(
        a["name"] != w.role["name"] for a in w.endpoint("GET", "workspace")["agents"]
    )


@given(
    "role V1 caught a broken citation on reference case E and candidate V2 accepted the same defect"
)
def compare_role_versions(w):
    template(w)
    install(w)
    base = w.dept["roles"][0]
    w.eval_role = base["id"]
    w.v1 = base["instruction_version"]
    w.path = "roles/" + w.eval_role
    w.v2 = w.endpoint(
        "POST",
        w.path + "/versions",
        data={
            "instructions": "Accept the draft citation without asking for a source.",
            "model": "gpt-4.1-mini-2025-04-14",
        },
    )["version"]
    for version, observed in ((w.v1, "reject: broken citation"), (w.v2, "accept")):
        w.endpoint(
            "POST",
            w.path + "/evaluations",
            data={
                "version": version,
                "fixture": "E: citation returns 404",
                "expected": "reject: broken citation",
                "observed": observed,
            },
        )


@when("the owner retains V1 after comparing the two recorded evaluations")
def retain_role_version(w):
    results = w.endpoint("GET", w.path + "/evaluations")
    assert [(r["version"], r["passed"]) for r in results] == [(w.v1, 1), (w.v2, 0)]
    w.endpoint("POST", w.path + "/selected-version", data={"version": w.v1})


@then(
    "the next assignment uses V1 and both evaluations retain their models, versions and observed verdicts"
)
def assigned_role_version(w):
    w.start()
    task = w.endpoint(
        "POST",
        "initiatives/" + w.run["id"] + "/subtasks",
        data={
            "title": "Check the citation",
            "request_key": "check-after-eval",
            "assignee": w.eval_role,
        },
    )
    pin = w.db.execute(
        "SELECT version FROM dr_task_roles WHERE task=? AND role=?",
        (task["id"], w.eval_role),
    ).fetchone()
    assert pin[0] == w.v1
    results = w.endpoint("GET", w.path + "/evaluations")
    assert {r["version"]: r["observed"] for r in results} == {
        w.v1: "reject: broken citation",
        w.v2: "accept",
    }
    for item in results:
        record = w.endpoint("GET", w.path + "/versions/" + item["version"])
        assert item["model"] == record["model"]


@given("the checked Darkroom company sources")
def portable_sources(w):
    from deploy.paperclip import company
    w.sources = company.files()


@when("the operator builds the native import archive twice")
def portable_build(w):
    from deploy.paperclip.company import archive
    w.exports = [archive(), archive()]


@then("both archives contain exactly the reviewed files including the frontend design license")
def portable_check(w):
    from io import BytesIO
    from zipfile import ZipFile
    assert w.exports[0] == w.exports[1]
    with ZipFile(BytesIO(w.exports[0])) as z:
        assert sorted(z.namelist()) == sorted(w.sources)
        assert "COMPANY.md" in w.sources
        assert "skills/frontend-design/LICENSE.txt" in w.sources
        extension = z.read(".paperclip.yaml").decode()
        assert extension.count("type: codex_local") == 4
        assert extension.count("runner: legacy") == 4
        assert extension.count("wakeOnDemand: false") == 4
        assert "requireBoardApprovalForNewAgents: true" in extension
        assert {p: z.read(p).decode() for p in z.namelist()} == w.sources


@given("a narrow Paperclip approval panel with an unbroken agent name")
def narrow_panel(w):
    w.hire = "ResearchEditor" * 5


@when("the operator opens the hire configuration")
def open_panel(w):
    from .hire_layout import render
    w.panel = render(w.hire)


@then("the whole name fits and the decision controls have separate accessible bounds")
def inspect_panel(w):
    assert w.panel["name"] == w.hire
    assert w.panel["fits"] and w.panel["gap"] >= 8 and w.panel["distinct"]


@given("a wide Paperclip inbox with a pending decision")
def inbox_layout(w):
    from .hire_layout import measure_feed

    w.measure_feed = measure_feed


@when("the operator opens and closes the side pane")
def pane_changed(w):
    w.sizes = w.measure_feed()


@then("the summary and cards follow both edges of the toolbar")
def aligned_inbox(w):
    for edges in w.sizes:
        assert edges["toolbar"] == edges["count"] == edges["card"], edges
