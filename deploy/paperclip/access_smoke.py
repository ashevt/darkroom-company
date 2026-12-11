"""Check native authorization between two existing synthetic release-smoke companies."""

import argparse
import json
import sys
from contextlib import ExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from factory.paperclip import PaperclipClient, PaperclipError, _marker


def assert_denied(client, path, allowed_status):
    try:
        client._request("GET", path)
    except PaperclipError as exc:
        assert exc.status in allowed_status, (path, exc.status)
        return exc.status
    raise AssertionError("A restricted native resource was readable")


def run(state, keys):
    env = dict(line.split("=", 1) for line in (state / "supervisor.env").read_text().splitlines())
    board = PaperclipClient(env["PAPERCLIP_API_URL"], env["PAPERCLIP_BOARD_TOKEN"], state / "locks")
    companies = board._request("GET", "companies?scope=accessible")
    if keys[0] == keys[1]:
        raise ValueError("Select two distinct synthetic release-smoke companies")
    sessions = []
    with ExitStack() as cleanup:
        for key in keys:
            tag = "Darkroom company " + _marker("company", key)
            team = next(
                c for c in companies if c["description"] == tag and c["name"] == "Darkroom release smoke"
            )
            issues = board._request("GET", f"companies/{team['id']}/issues")
            issue = next(i for i in issues if i["title"] == "Describe a prototype")
            aid = issue["assigneeAgentId"]
            scope = {"kind": "task_bridge", "projectId": issue["projectId"]}
            k = board._request(
                "POST",
                f"agents/{aid}/keys",
                {"name": "Darkroom synthetic tenant verification", "scope": scope},
            )
            cleanup.callback(board._request, "DELETE", f"agents/{aid}/keys/{k['id']}")
            agent = PaperclipClient(board.base_url, k["token"])
            sessions.append((agent, issue, k))
        assert sessions[0][2]["token"] != sessions[1][2]["token"]
        for index, (agent, own, key) in enumerate(sessions):
            other = sessions[1 - index][1]
            me = agent._request("GET", "agents/me")
            assert me["id"] == own["assigneeAgentId"]
            assert own["companyId"] != other["companyId"] and own["projectId"] != other["projectId"]
            assert agent._request("GET", "issues/" + own["id"])["id"] == own["id"]
            assert_denied(agent, "issues/" + other["id"], {403, 404})
            assert_denied(agent, "agents/" + other["assigneeAgentId"] + "/keys", {403, 404})
            assert all(s[2]["token"] not in json.dumps(me) for s in sessions)
    for agent, own, _ in sessions:
        assert_denied(agent, "issues/" + own["id"], {401, 403, 404})
    print(
        "Both native identities read their assigned issue. Other-tenant issue and peer key reads were denied. Both test keys were revoked."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--team-a-key", required=True)
    parser.add_argument("--team-b-key", required=True)
    args = parser.parse_args()
    run(args.state, (args.team_a_key, args.team_b_key))
