"""Native binding verification against recorded provider-response shapes."""

from factory.native_sync import remember, sync_project
from factory.paperclip import PaperclipError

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
            details.update(role_adapter(), metadata={"darkroomProjectId": w.x})
            w.native.grants[role] = []
    original = w.native._request

    def get(method, path):
        if method == "GET" and path == f"projects/{w.x}/access-members":
            return [{"subjectType": "agent", "subjectId": r} for r in w.native.roles]
        return original(method, path)

    w.native._request = get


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
