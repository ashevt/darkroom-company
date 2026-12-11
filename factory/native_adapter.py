"""Paperclip process adapter. The run token stays in the process that owns the turn."""

import http.client
import json
import os
import socket
import sys
import uuid


def publish(run_id, reply):
    # Use the agent's short-lived run identity so Paperclip settles the chat turn.
    issue = str(uuid.UUID(reply["issue"]))
    api = http.client.HTTPConnection("127.0.0.1", 3100, timeout=12)
    try:
        api.request(
            "POST",
            f"/api/issues/{issue}/comments",
            json.dumps({"body": reply["body"]}).encode(),
            {
                "Authorization": "Bearer " + os.environ["PAPERCLIP_API_KEY"],
                "X-Paperclip-Run-Id": run_id,
                "Content-Type": "application/json",
            },
        )
        result = api.getresponse()
        if not 200 <= result.status < 300:
            raise RuntimeError(f"Chat publication returned HTTP {result.status}")
        comment = json.load(result)
        if (
            comment.get("issueId") != issue
            or comment.get("createdByRunId") != run_id
            or comment.get("authorAgentId") != os.environ["PAPERCLIP_AGENT_ID"]
        ):
            raise RuntimeError("Paperclip did not confirm this agent's response.")
    finally:
        api.close()


def main():
    run = uuid.UUID(os.environ["PAPERCLIP_RUN_ID"])
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(300)
        client.connect("/run/darkroom-native/dispatch.sock")
        client.sendall(run.bytes)
        with client.makefile("rb") as stream:
            response = stream.read(65536).decode()
    if response.startswith("{"):
        publish(str(run), json.loads(response))
        response = "OK Replied in Paperclip Chat."
    print(response)
    return 0 if response.startswith("OK ") else 1


if __name__ == "__main__":
    sys.exit(main())
