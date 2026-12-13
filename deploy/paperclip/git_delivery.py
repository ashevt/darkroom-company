"""One owner-authorized application request. Publish evidence through Paperclip. Never merge a branch."""

import argparse
import base64
import json
import os
import re
import time
from uuid import UUID, uuid5

from factory import git_preview as git
from factory.native_preview import bound, evidence, reviewed
from factory.paperclip import PaperclipClient
from factory.product_providers import ProvisionError, Vercel
from factory.vercel_preview import project_for, protected_preview


def grant(api, cfg):
    """The operator pins identities and scope outside model-controlled task content."""
    cid, pid, iid = (str(UUID(cfg[key])) for key in ("company", "project", "issue"))
    roles = cfg["agents"]
    git.require(
        set(roles) == {"pm", "developer", "reviewer"} and len(set(roles.values())) == 3,
        "Pin three distinct team identities",
    )
    project = api("GET", "projects/" + pid)
    root = api("GET", "issues/" + iid)
    git.require(
        project["visibility"] == "private"
        and project["companyId"] == cid
        and project["id"] == pid
        and root["id"] == iid
        and bound(root, cid, pid)
        and not root.get("parentId")
        and not root.get("createdByAgentId")
        and root["createdByUserId"] == cfg["owner"]
        and cfg["owner"]
        and root["assigneeAgentId"] == roles["pm"]
        and root["status"] != "cancelled",
        "Unexpected private application task",
    )
    return root


def attest(body, marker):
    lines = re.findall(rf"^{marker} ({git.OID}) ({git.OID})[ \t]*$", body, re.M)
    git.require(len(lines) == 1, f"Expected exactly one {marker} line")
    return lines[0]


def collect(api, cfg):
    root = grant(api, cfg)
    cid, pid, iid = root["companyId"], root["projectId"], root["id"]
    roles = cfg["agents"]
    children = api("GET", f"companies/{cid}/issues?parentId={iid}")
    matches = [
        t
        for t in children
        if t["parentId"] == iid
        and t.get("assigneeAgentId") == roles["reviewer"]
        and t["status"] == "done"
    ]
    if not matches:
        return None
    git.require(len(matches) == 1, "Ambiguous implementation")
    path = "issues/" + str(UUID(matches[0]["id"]))
    work = api("GET", path)
    git.require(
        bound(work, cid, pid, scope="agent")
        and work["parentId"] == iid
        and work["status"] == "done"
        and work["id"] == matches[0]["id"]
        and work["createdByAgentId"] == roles["pm"]
        and work["assigneeAgentId"] == roles["reviewer"]
        and reviewed(work, roles),
        "Independent native review missing",
    )
    comments = evidence(api, work, {k: roles[k] for k in ("developer", "reviewer")})
    if not comments:
        return None  # The approval PATCH can precede the terminal heartbeat.
    doc = api("GET", path + "/documents/git-candidate")
    git.require(
        doc["companyId"] == cid
        and doc["issueId"] == work["id"]
        and doc["createdByAgentId"] == doc["updatedByAgentId"] == roles["developer"]
        and not doc.get("updatedByUserId")
        and doc["updatedAt"]
        <= comments["developer"]["createdAt"]
        <= comments["reviewer"]["createdAt"],
        "Candidate changed after handoff",
    )
    pair = attest(comments["developer"]["body"], "CANDIDATE")
    verdict = attest(comments["reviewer"]["body"], "VERIFIED")
    git.require(pair == verdict, "Reviewer inspected another revision")
    return base64.b64decode(doc["body"].strip(), validate=True), pair, verdict


def record(api, path, key, title, body, owner):
    """Create once and refuse conflicting documents on a retry."""
    documents = path + "/documents"
    target = documents + "/" + key
    if any(item["key"] == key for item in api("GET", documents)):
        prior = api("GET", target)
        git.require(
            prior["createdByUserId"] == prior["updatedByUserId"] == owner
            and prior["body"].strip() == body.strip(),
            "Review existing " + key,
        )
        return
    api(
        "PUT",
        target,
        dict(format="markdown", title=title, body=body, baseRevisionId=None),
    )


def instructions(base, scope):
    return f"""PM links this document and git-seed on the review-controlled implementation child.
Change only `{scope}`. Start in a fresh issue-local directory. Decode the raw base64
git-seed document from this parent into /tmp/seed.bundle. Leave the outer .git alone.

```sh
git init
git bundle unbundle /tmp/seed.bundle
echo {base} > .git/shallow
git checkout -b candidate {base}
```

Developer commits the failing example under `{scope}/specs/` first, then the fix
and guides as a second commit. Record the before and after observations.

```sh
git bundle create /tmp/result.bundle {base}..HEAD
git rev-parse HEAD^ HEAD
```

Save only the raw base64 of result.bundle as git-candidate on the implementation
issue. Follow the CANDIDATE and VERIFIED comment format from your role guide.
Reviewer starts from a fresh seed and unbundles the result before replaying both
revisions. The trusted publisher checks the branch and records git-receipt here.
A push does not establish that the preview built or passed acceptance."""


def deliver(api, cfg, token, *, start=False, wait=0):
    repo = cfg["repository"]
    git.require(
        token and re.fullmatch(rf"{git.SEGMENT}/{git.SEGMENT}", repo),
        "A private GitHub grant is required",
    )
    remote = "https://x-access-token@github.com/" + repo + ".git"
    source, base = cfg["source"], cfg["base"]
    branch = "paperclip/" + str(UUID(cfg["issue"]))
    path = "issues/" + cfg["issue"]
    hosting = Vercel() if "vercelProject" in cfg else None
    if start:
        root = grant(api, cfg)
        git.require(root["status"] == "backlog", "Start only an unstarted backlog item")
        if hosting:
            project_for(hosting, cfg, branch)
        bundle = git.seed(remote, source, base, token=token)
        record(
            api,
            path,
            "git-seed",
            "Git seed " + base,
            base64.b64encode(bundle).decode(),
            cfg["owner"],
        )
        record(
            api,
            path,
            "git-workflow",
            "Isolated feature delivery",
            instructions(base, cfg["directory"]),
            cfg["owner"],
        )
        api("PATCH", path, dict(status="todo"))
    until = time.monotonic() + wait
    while True:
        result = collect(api, cfg)
        if result:
            if hosting:
                project_for(hosting, cfg, branch)
            tip = git.publish(
                remote, source, base, cfg["directory"], branch, *result, token=token
            )
            body = (
                f"GitHub confirmed `{repo}` branch `{branch}` at "
                f"[{tip}](https://github.com/{repo}/commit/{tip}). "
                f"Example revision `{result[1][0]}`. Check deployment and product acceptance separately."
            )
            record(api, path, "git-receipt", "Reviewed Git branch", body, cfg["owner"])
            receipt = {"branch": branch, "commit": tip, "repository": repo}
            if hosting:
                url = protected_preview(hosting, cfg, receipt)
                record(
                    api,
                    path,
                    "preview-receipt",
                    "Protected Vercel Preview",
                    f"Vercel READY · [Open protected Preview]({url}) · `{repo}` "
                    f"branch `{branch}` at `{tip}`. Check product behavior separately.",
                    cfg["owner"],
                )
                # Board comments have native request deduplication and assignee wakeup.
                # Never force a transition, clear blockers or start a second PM run.
                if grant(api, cfg)["status"] not in {"done", "backlog"}:
                    api(
                        "POST",
                        path + "/comments",
                        dict(
                            clientRequestId=str(
                                uuid5(UUID(cfg["issue"]), "preview:" + tip)
                            ),
                            body=(
                                f"Automated delivery · [Protected Vercel Preview]({url}) "
                                f"is READY on `{branch}` at `{tip}`. "
                                "PM, check preview-receipt and any attached verification "
                                "against acceptance. Report hosted and local checks separately. "
                                "Leave any outstanding external access checks explicit."
                            ),
                        ),
                    )
                receipt["preview"] = url
            return receipt
        remaining = until - time.monotonic()
        if remaining <= 0:
            raise git.DeliveryError("Waiting for a completed native review")
        time.sleep(min(20, remaining))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("grant", type=argparse.FileType("r"))
    parser.add_argument("--start", action="store_true")
    parser.add_argument(
        "--wait", type=int, default=0, help="Maximum seconds to wait for review"
    )
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                deliver(
                    PaperclipClient.from_env()._request,
                    json.load(args.grant),
                    os.environ["DARKROOM_GITHUB_TOKEN"],
                    start=args.start,
                    wait=args.wait,
                )
            )
        )
    except (git.DeliveryError, ProvisionError) as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
