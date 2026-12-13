"""Native response fixtures at the board and provider boundaries."""

import hashlib
from uuid import uuid4

from factory.paperclip import PaperclipError, reference_agent_ids


class PreviewBoard:
    source = "<!doctype html><title>A different prototype</title><p>one</p>"

    def __init__(self):
        self.cid, self.pid, self.root, self.design, self.dev = [
            str(uuid4()) for _ in range(5)
        ]
        self.agents = reference_agent_ids(self.cid)
        self.uploads = []
        self.data = {
            "projects/" + self.pid: dict(
                id=self.pid, companyId=self.cid, visibility="private"
            )
        }
        self.receipt = None

    def identity(self):
        return {"userId": "owner"}

    def finish(self):
        title = "[Preview] A different prototype"
        for role, iid in [
            ("pm", self.root),
            ("designer", self.design),
            ("developer", self.dev),
        ]:
            self.data["issues/" + iid] = dict(
                id=iid,
                companyId=self.cid,
                projectId=self.pid,
                status="done",
                title=title if role == "pm" else role,
                scope="board" if role == "pm" else "agent",
                parentId=None if role == "pm" else self.root,
                createdByUserId="owner" if role == "pm" else None,
                assigneeAgentId=self.agents[role],
                createdByAgentId=None if role == "pm" else self.agents["pm"],
            )
        # Paperclip leaves a completed review assigned to its reviewer.
        self.data["issues/" + self.dev].update(
            assigneeAgentId=self.agents["reviewer"],
            executionState=dict(
                status="completed",
                lastDecisionOutcome="approved",
                returnAssignee=dict(type="agent", agentId=self.agents["developer"]),
                completedStageIds=["review"],
            ),
            executionPolicy=dict(
                stages=[
                    dict(
                        id="review",
                        type="review",
                        participants=[
                            dict(type="agent", agentId=self.agents["reviewer"])
                        ],
                    )
                ]
            ),
        )
        self.data[f"companies/{self.cid}/issues?parentId={self.root}"] = [
            self.data["issues/" + iid] for iid in (self.design, self.dev)
        ]
        self.data["issues/" + self.root + "/activity"] = [
            dict(
                actorType="user",
                actorId="owner",
                companyId=self.cid,
                entityId=self.root,
                action="issue.created",
                details=dict(title=title, assigneeAgentId=self.agents["pm"]),
            )
        ]
        digest = hashlib.sha256(self.source.encode()).hexdigest()
        for i, (iid, role, message) in enumerate(
            [
                (self.design, "designer", "DESIGN"),
                (
                    self.dev,
                    "developer",
                    "IMPLEMENT " + digest + "\n```html\n" + self.source + "\n```",
                ),
                (self.dev, "reviewer", "APPROVE " + digest),
                (self.root, "pm", "ACCEPT " + digest),
            ]
        ):
            run = str(uuid4())
            path = "issues/" + iid
            self.data.setdefault(path + "/comments", []).append(
                dict(
                    issueId=iid,
                    companyId=self.cid,
                    createdByRunId=run,
                    authorAgentId=self.agents[role],
                    createdAt=f"2026-01-01T00:00:0{i}.000Z",
                    body=message + "\nVerified",
                )
            )
            self.data.setdefault(path + "/runs", []).append(
                dict(
                    runId=run,
                    contextIssueId=iid,
                    agentId=self.agents[role],
                    status="succeeded",
                    adapterType="codex_local",
                )
            )

    def _request(self, method, path, payload=None):
        if path == "issues/" + self.root + "/documents/preview":
            if method == "PUT":
                self.receipt = dict(
                    payload, createdByUserId="owner", updatedByUserId="owner"
                )
            if not self.receipt:
                raise PaperclipError("Missing", 404)
            return self.receipt
        assert method == "GET"
        return self.data[path]

    def invalidate(self, what):
        if what == "creator":
            self.data["issues/" + self.root]["createdByAgentId"] = self.agents["pm"]
        else:
            c = self.data["issues/" + self.dev + "/comments"][0]
            c["body"] = c["body"].replace("one", "two")

    def sync(self):
        from factory.native_preview import publish

        def send(team, raw):
            assert team == dict(company=self.cid, project=self.pid)
            self.uploads.append(raw)
            return "https://one.vercel.app"

        return publish(
            self,
            self.cid,
            self.pid,
            self.root,
            deploy=send,
            render=lambda *_: "screenshot",
        )
