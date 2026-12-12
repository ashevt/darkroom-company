"""A loopback-free Paperclip response fixture for supervised exercises."""

from uuid import uuid4

from deploy.paperclip.company import NAMES

PATCH = """```html
<label class="chip"><input id="tip18" type="radio" name="tip" value="18">
<span><b aria-hidden="true">✓</b>18%</span></label>
```
```css
.choices { grid-template-columns: repeat(2, minmax(0, 1fr)); }
```"""


class Board:
    def __init__(self):
        self.rows = {}
        self.team = dict(company="lab", project="project", roles=NAMES, **NAMES)
        self.runs = []
        self.issues = []
        self.comments = {}
        self.patch = PATCH
        self.verdict = "APPROVE"
        self.rows["companies/lab/issues"] = self.issues
        self.rows["companies/lab/heartbeat-runs"] = self.runs
        for role in NAMES.values():
            self.rows["agents/" + role] = {
                "status": "idle",
                "runtimeConfig": {"heartbeat": {"wakeOnDemand": True}},
            }

    def _request(self, method, path, body=None):
        if method == "GET":
            return self.rows[path]
        if method == "PATCH":
            self.rows[path].update(body)
            return self.rows[path]
        assert method == "POST" and path.endswith("/wakeup")
        aid = path.split("/")[1]
        iid = body["payload"]["issueId"]
        rid = str(uuid4())
        answers = [
            (
                "TIP-3"
                if "TIP-3" in self.rows["issues/" + iid]["description"]
                else "TIP-2"
            )
            + " Given When Then",
            "Design",
            self.patch,
            self.verdict + " " + self.digest,
            "ACCEPT " + self.digest,
        ]
        answer = answers[len(self.runs)]
        row = {
            "id": rid,
            "runId": rid,
            "agentId": aid,
            "status": "succeeded",
            "adapterType": "codex_local",
            "invocationSource": "on_demand",
            "contextIssueId": iid,
            "issueId": iid,
            "companyId": "lab",
            "usageJson": {
                "billingType": "subscription_included",
                "inputTokens": 100,
                "cachedInputTokens": 0,
                "outputTokens": 50,
            },
        }
        self.runs.append(row)
        self.rows["heartbeat-runs/" + rid] = row
        self.rows["issues/" + iid + "/runs"].append(row)
        self.rows["issues/" + iid + "/comments"].append(
            {
                "companyId": "lab",
                "issueId": iid,
                "createdByRunId": rid,
                "authorAgentId": aid,
                "body": answer,
            }
        )
        return row

    def create_issue(
        self, cid, pid, *, title, description, key, assignee_id, parent_id
    ):
        iid = str(uuid4())
        issue = {
            "id": iid,
            "identifier": key,
            "companyId": cid,
            "projectId": pid,
            "title": title,
            "description": description,
            "parentId": parent_id,
            "assigneeAgentId": assignee_id,
            "status": "in_progress",
        }
        self.issues.append(dict(issue, description=description[:1200]))
        self.rows["issues/" + iid] = issue
        self.rows["issues/" + iid + "/runs"] = []
        self.rows["issues/" + iid + "/comments"] = []
        return issue

    def identity(self):
        return {"userId": "owner"}

    def add_comment(self, iid, *, body, key):
        self.rows["issues/" + iid + "/comments"].append(
            {"authorUserId": "owner", "issueId": iid, "companyId": "lab", "body": body}
        )
        self.comments[iid, key] = body

    def update_issue(self, iid, *, status):
        self.rows["issues/" + iid]["status"] = status
        next(i for i in self.issues if i["id"] == iid)["status"] = status
