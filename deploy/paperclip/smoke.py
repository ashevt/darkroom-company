"""Exercise real private Paperclip with a disposable example company and no model calls."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from factory.paperclip import PaperclipClient


def run(state, smoke_key):
    env = dict(line.split("=", 1) for line in (state / "supervisor.env").read_text().splitlines())
    client = PaperclipClient(env["PAPERCLIP_API_URL"], env["PAPERCLIP_BOARD_TOKEN"], state / "locks")
    assert client.identity().get("isInstanceAdmin"), "instance provisioning credential"
    team_input = {"workspace_key": smoke_key, "budget_cents": 0,
                  "role_guides": {k: (ROOT / "roles" / f"{k}.md").read_text() for k in ("pm", "developer", "reviewer")}}
    team = client.provision_team("Darkroom release smoke", "Prototype", **team_input)
    assert team == client.provision_team("Darkroom release smoke", "Prototype", **team_input), "idempotent installation"
    roles = team["agents"]
    cid, pid = team["company_id"], team["project_id"]
    parent = client.create_issue(cid, pid, title="Describe a prototype", description="Synthetic release check",
                                 key=smoke_key + "-scope", assignee_id=roles["pm"])
    issue_input = dict(title="Implement accepted scope", description="Synthetic delivery check",
                       key=smoke_key + "-delivery", assignee_id=roles["developer"],
                       reviewer_id=roles["reviewer"], parent_id=parent["id"])
    child = client.create_issue(cid, pid, **issue_input)
    replay = client.create_issue(cid, pid, **issue_input)
    assert child["id"] == replay["id"], "idempotent delivery issue"
    assert child["parentId"] == parent["id"] and child["assigneeAgentId"] == roles["developer"]
    stage = child["executionPolicy"]["stages"][0]
    assert stage["type"] == "review" and stage["participants"][0]["agentId"] == roles["reviewer"]
    note_input = dict(body="Synthetic revision submitted.", key="review-note")
    a = client.add_comment(child["id"], **note_input)
    b = client.add_comment(child["id"], **note_input)
    assert a["id"] == b["id"], "idempotent comment"
    for role_id in roles.values():
        agent = client._request("GET", f"agents/{role_id}")
        heartbeat = agent["runtimeConfig"]["heartbeat"]
        assert heartbeat["enabled"] is False and heartbeat["wakeOnDemand"] is False
    print("Authenticated provisioning, three installed roles, child review and replay checks passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--smoke-key", default="release-2026-1207")
    args = parser.parse_args()
    run(args.state, args.smoke_key)
