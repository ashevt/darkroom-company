from . import given, when, then


def invite(w, person, project, owner):
    result = w.endpoint(
        "POST", "invitations", project=project, person=owner, data={"email": person + "@example.invalid"}
    )
    assert result["id"] == person


@given("Lena belongs only to A and knows the identifier of a private project in B")
def member(w):
    invite(w, "lena", w.x, "owner")
    assert [c["id"] for c in w.request("GET", "/api/companies", person="lena")["companies"]] == [w.a]


@when("Lena requests B's project by ID")
def direct(w):
    w.reply = w.endpoint("GET", "workspace", project=w.z, person="lena", status=404)


@then("its name, tasks and contents are withheld")
def withheld(w):
    assert w.reply == {"detail": "Project not found."}


@given("Ira is signed in to A and B and the owner revoked her access to a project in A")
def revoked(w):
    invite(w, "ira", w.x, "owner")
    invite(w, "ira", w.z, "partner")
    assert w.endpoint("GET", "workspace", person="ira")["project"]["id"] == w.x
    w.endpoint("DELETE", "members/ira")


@when("Ira requests the restricted project again in her existing session")
def same_session(w):
    w.reply = w.endpoint("GET", "workspace", person="ira", status=404)


@then("access is denied and her membership in B is preserved")
def other_membership(w):
    assert w.reply.get("detail") == "Project not found."
    assert w.endpoint("GET", "workspace", project=w.z, person="ira")["project"]["id"] == w.z


@given("A owns projects X and Y and Ira already has a factory account")
def sharing_owner(w):
    projects = w.request("GET", "/api/companies/" + w.a + "/projects")["projects"]
    assert {p["id"] for p in projects} == {w.x, w.y}
    assert w.request("GET", "/api/session", person="ira")["user"]["id"] == "ira"


@when("the owner grants Ira access to X only")
def grant(w):
    invite(w, "ira", w.x, "owner")


@then("Ira can open X and cannot see private project Y")
def see_one(w):
    assert w.endpoint("GET", "workspace", person="ira")["project"]["id"] == w.x
    assert (
        w.endpoint("GET", "workspace", project=w.y, person="ira", status=404)["detail"]
        == "Project not found."
    )
    assert [
        p["id"]
        for p in w.request("GET", "/api/companies/" + w.a + "/projects", person="ira")["projects"]
    ] == [w.x]


@given("Ira belongs to A and B and has switched from A to B")
def choose_b(w):
    invite(w, "ira", w.x, "owner")
    invite(w, "ira", w.z, "partner")
    for project in (w.x, w.z):
        assert w.endpoint("GET", "workspace", project=project, person="ira")["project"]["id"] == project


@when("Ira creates an initiative in a B project")
def start_b(w):
    w.start(project=w.z, person="ira")


@then("the initiative and its spending allocation belong to B")
def bound_b(w):
    run = w.endpoint("GET", "initiatives/" + w.run["id"], project=w.z, person="ira")
    assert (run["company_id"], run["project_id"], run["owner"]) == (w.b, w.z, "ira")
    assert w.eng.budget(*w.key)["limit_usd"] == "10.000000"
    assert not w.endpoint("GET", "workspace", project=w.x, person="ira")["initiatives"]
