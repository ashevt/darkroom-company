"""Supervised static examples with read-only receipt replay. Only Paperclip starts agents."""

import argparse
import fcntl
import hashlib
import http.client
import json
import os
import re
import time
from collections.abc import Callable
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from factory.browser_box import run_container
from factory.paperclip import PaperclipClient
from factory.product_providers import Vercel
from factory.results import image, usage_line

from .audit import check_team
from .rehearsal import STEPS, audit, demand, gate, step

BASE = Path(__file__).resolve().parents[2] / "examples/mobile/pocket-tip.html"
BASE_SHA = "066df28ba20a2c4b8d13426def7274c0dbb017d668993b6d3d3b7305eb59de6b"
GOAL = """TIP-2. Add an accessible 18% tip choice between 15% (still default) and 20% in Pocket Tip. At $12.50 the new total is $14.75. At $0.25 it rounds half up to $0.30. Keep the zero option, existing invalid-input handling and keyboard + touch support at 320, 390 and 430px. Synthetic static mobile demo only."""
STAGES = [
    ("pm", "Scope", STEPS[0][2].replace("TIP-1", "TIP-2")),
    (
        "designer",
        "Design",
        "Give concise design criteria for adding this chip to the existing three-column grid. Use two or four equal columns and the existing chip pattern. Under 80 words.",
    ),
    (
        "developer",
        "Implementation",
        """Submit a minimal patch for the existing page. Return ONE fenced html block with ONLY the new label and its nested input and span. Copy the 15% chip verbatim changing id to tip18, value and text to 18 and REMOVE checked. Return ONE fenced css block with ONLY the .choices rule setting grid-template-columns: repeat(N, minmax(0, 1fr)); with 2 or 4 for N. No other declarations. The patch runner inserts your label before tip20, replaces the grid definition and updates the output for list. Existing JS already enumerates radios. Verify calculations locally. Brief checks outside fences.""",
    ),
    ("reviewer", "Independent review", STEPS[3][2].replace("TIP-1", "TIP-2")),
    STEPS[4],
]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def source():
    data = BASE.read_bytes()
    if sha(data) != BASE_SHA:
        raise RuntimeError("Review changed base before publication")
    return data.decode().split("<!-- BEGIN OFFLINE TEST")[0].strip()


def build(answer):
    """Restrict public output to the approved chip and layout. Never evaluate a patch."""
    page = source()

    def block(language):
        items = re.findall(
            r"^```" + language + r"\s*\n(.*?)^```[ \t]*$",
            answer,
            re.MULTILINE | re.DOTALL,
        )
        if len(items) != 1:
            raise ValueError("Expected one " + language + " block")
        return items[0].strip()

    chip = block("html")
    rule = block("css")
    if not re.fullmatch(
        r'<label class="chip">\s*<input id="tip18" type="radio" name="tip" value="18"\s*/?>\s*<span><b aria-hidden="true">✓</b>18%</span>\s*</label>',
        chip,
    ):
        raise ValueError("Unapproved selector")
    match = re.fullmatch(
        r"\.choices\s*\{\s*(grid-template-columns:\s*repeat\([24],\s*minmax\(0,\s*1fr\)\);)\s*\}",
        rule,
    )
    if not match:
        raise ValueError("Unapproved layout")
    anchor = '<label class="chip">\n          <input id="tip20"'
    return (
        page.replace(anchor, chip + "\n        " + anchor)
        .replace("tip0 tip15 tip20", "tip0 tip15 tip18 tip20")
        .replace("grid-template-columns: repeat(3, minmax(0, 1fr));", match[1])
    )


@dataclass(frozen=True)
class Example:
    clause: str
    title: str
    key: str
    goal: str
    stages: list
    assemble: Callable[[str], str]
    base: str

    @property
    def heading(self):
        return self.title.replace("Pocket Tip ", "Pocket Tip · ", 1)


def standalone(answer):
    """Extract one candidate without evaluating it on the host."""
    blocks = re.findall(
        r"^```html[ \t]*\r?\n(.*?)^```[ \t]*\r?$", answer, re.M | re.S | re.I
    )
    if len(blocks) != 1:
        raise ValueError("Expected one complete HTML document")
    html = blocks[0].strip()
    if not re.fullmatch(r"<!doctype html>.*</html>", html, re.I | re.S):
        raise ValueError("Incomplete HTML document")
    return html


def example(name):
    if name == "tip2":
        return Example(
            "TIP-2", "Pocket Tip 18%", "tip2-v1", GOAL, STAGES, build, source()
        )
    if name != "breakdown":
        raise ValueError("Unknown example")
    base = build(BASE.with_name("tip-18.md").read_text())
    if (
        sha(base.encode())
        != "2e50119e8d9a823e8cefd3269d35faf0dd1f81d6d37571ddbdd2391b2f0fa6c5"
    ):
        raise RuntimeError("Changed TIP-2 base")
    goal = (
        "TIP-3. A diner wants to see the tip amount separately above Total with tip. "
        "Add an accessible output #tip-amount labelled Tip amount. At $12.50 with 15%, "
        "show $1.88 and $14.38. At $0.25 with 18%, show $0.05 and $0.30. "
        "Zero percent must show $0.00. Clear both amounts on invalid input and restore "
        "both on correction. Keep all four choices, keyboard navigation, 44px touch "
        "targets and responsive layout at 320, 390 and 430px. Static synthetic demo only."
    )
    stages = [
        ("pm", "Scope", STEPS[0][2].replace("TIP-1", "TIP-3")),
        (
            "designer",
            "Design",
            "Specify the hierarchy, interaction and accessible error recovery for this change in under 100 words. No code.",
        ),
        (
            "developer",
            "Implementation",
            "Return the complete updated standalone HTML page in exactly ONE fenced html block, including CSS and JS. Keep the existing visual language and IDs. No links, storage, dependencies or network. Verify arithmetic locally, including rounding, and briefly report checks outside the block.",
        ),
        ("reviewer", "Independent review", STEPS[3][2].replace("TIP-1", "TIP-3")),
        STEPS[4],
    ]
    return Example(
        "TIP-3", "Pocket Tip breakdown", "tip3-v1", goal, stages, standalone, base
    )


def check(data, *, breakdown=False):
    result = json.loads(
        run_container(
            os.environ["DARKROOM_BROWSER_IMAGE"], data, tip=True, breakdown=breakdown
        )
    )
    if result["passed"] is not True or result["sha256"] != sha(data):
        raise RuntimeError("Unexpected browser evidence")
    return result


def release(team, data, evidence, verdict, authorized_sha):
    digest = sha(data)
    if (
        authorized_sha != digest
        or evidence.get("sha256") != digest
        or not gate(verdict, digest, evidence.get("passed"))
    ):
        raise RuntimeError(f"Review the exact revision before staging {digest}")
    return preview(team, data)


def preview(team, data):
    provider = Vercel()
    host = provider.project(team["company"], team["project"], existing_only=True)
    digest = sha(data)
    # Preserve the existing provider key namespace across exercises and upgrades.
    key = "tip2-" + digest
    live = provider.live_production(host)["deployment_id"]
    dep = provider.find_deployment(host, key, "preview")
    if not dep:
        live = provider.prepare_preview(host)
        dep = provider.create(
            host, {"public/index.html": data.decode()}, digest, key, target="preview"
        )
    for _ in range(35):
        dep = provider.deployment(dep["id"])
        if dep.get("readyState") in ("READY", "ERROR", "CANCELED"):
            break
        time.sleep(2)
    domain = dep["url"]
    if (
        provider.live_production(host)["deployment_id"] != live
        or dep["projectId"] != host["id"]
        or dep.get("meta", {}).get("darkroomRevision") != digest
        or dep.get("meta", {}).get("darkroomOperation") != key
        or dep.get("target") not in (None, "preview", "staging")
        or dep.get("readyState") != "READY"
        or not re.fullmatch(r"[a-z0-9-]+\.vercel\.app", domain)
    ):
        raise RuntimeError("Check staging target")
    url = "https://" + domain
    if provider.probe(url, digest) != "ready":
        raise RuntimeError("Check deployment revision")
    conn = http.client.HTTPSConnection(domain, timeout=12)
    try:
        conn.request("GET", "/")
        res = conn.getresponse()
        if res.status != 200 or res.read(len(data) + 1) != data:
            raise RuntimeError("Preview bytes changed")
    finally:
        conn.close()
    return url


def wait_result(api, rid, aid, *, company, issue):
    path = "heartbeat-runs/" + str(UUID(rid))
    for _ in range(100):
        row = api("GET", path)
        if (
            row.get("id"),
            row.get("companyId"),
            row.get("issueId"),
            row.get("agentId"),
        ) != (rid, company, issue, aid) or row["status"] not in (
            "queued",
            "running",
            "succeeded",
        ):
            raise RuntimeError("Inspect native run " + rid)
        if row["status"] == "succeeded":
            if row.get("invocationSource") != "on_demand":
                raise RuntimeError("Unexpected assignment source")
            usage = row.get("usageJson") or {}
            if usage.get("billingType") != "subscription_included":
                raise RuntimeError("Missing lab subscription receipt")
            return usage_line(usage)
        time.sleep(4)
    raise RuntimeError("Run deadline exceeded")


@contextmanager
def supervised(api, agents):
    """Disable unattended repair for the bounded exercise. Always restore demand."""
    paths = ["agents/" + aid for aid in agents.values()]
    for path in paths:
        agent = api("GET", path)
        if (
            agent["status"] != "idle"
            or not agent["runtimeConfig"]["heartbeat"]["wakeOnDemand"]
        ):
            raise RuntimeError("Requires an idle interactive team")
    with ExitStack() as restore:
        for path in paths:
            restore.callback(demand, api, path, True)
            demand(api, path, False)
        yield


def saved_preview(client, root, heading, digest):
    owner = client.identity()["userId"]
    comments = client._request("GET", "issues/" + root["id"] + "/comments")
    prefix = f"**{heading}** · [Open tested preview]("
    matches = []
    for row in comments:
        body = row.get("body") or ""
        if (
            row.get("deletedAt")
            or row.get("authorAgentId")
            or row.get("authorUserId") != owner
            or row.get("issueId") != root["id"]
            or row.get("companyId") != root["companyId"]
            or not body.startswith(prefix)
        ):
            continue
        url = body[len(prefix) :].split(")", 1)[0]
        if (
            not re.fullmatch(r"https://[a-z0-9-]+\.vercel\.app", url)
            or f"Reviewer and PM accepted `{digest}`." not in body
        ):
            raise RuntimeError("Missing saved preview receipt for this revision")
        matches.append(url)
    if len(matches) != 1:
        raise RuntimeError("Missing saved preview receipt for this revision")
    return matches[0]


def stage_result(client, config, index, evidence, *, replay):
    """Collect one assignment before deciding whether its work is acceptable."""
    team = config["expected_team"]
    role = config["steps"][index][0]
    records = config["records"]
    verified = None
    try:
        status, rid, iid = step(client, index, evidence, dispatch=not replay, **config)
        if status != "Already completed":
            print(status, config["steps"][index][1], rid, flush=True)
            usage = wait_result(
                client._request, rid, team[role], company=team["company"], issue=iid
            )
            verified = (iid, rid)
            step(client, index, evidence, dispatch=False, **config)
        issue, saved, body = records[index]
        if replay and issue["status"] != "done":
            raise RuntimeError("Incomplete saved trial")
        if verified is None:
            usage = wait_result(
                client._request,
                saved,
                team[role],
                company=team["company"],
                issue=issue["id"],
            )
            verified = (issue["id"], saved)
        elif verified != (issue["id"], saved):
            raise RuntimeError("Assignment changed")
        return issue, body, usage
    finally:
        # Even a rejected verdict ends an agent's turn. Do not leave it
        # in progress when we restore demand and Paperclip checks for stalls.
        if not replay and index in records:
            current, run_id, _ = records[index]
            if current["status"] in ("todo", "in_progress") and verified == (
                current["id"],
                run_id,
            ):
                client.update_issue(current["id"], status="backlog")


def process(client, team, spec, *, replay, authorized_sha):
    records = {}
    evidence = None
    receipts = []
    config = {
        "goal": spec.goal + "\nBase page follows.\n" + spec.base,
        "title_prefix": spec.title,
        "steps": spec.stages,
        "key_prefix": spec.key,
        "build": spec.assemble,
        "records": records,
        "expected_team": team,
    }
    for i, (_, label, _) in enumerate(spec.stages):
        issue, body, usage = stage_result(client, config, i, evidence, replay=replay)
        receipts.append(label + " · " + usage)
        if i == 0 and (
            spec.clause not in body
            or not all(word in body.lower() for word in ("given", "when", "then"))
        ):
            raise RuntimeError("Scope needs an executable example")
        if i == 2:
            html = spec.assemble(body)
            data = html.encode()
            digest = sha(data)
            evidence = check(data, breakdown=spec.clause == "TIP-3")
            print("Checked", digest, flush=True)
        if i and not replay and issue["status"] != "done":
            client.update_issue(issue["id"], status="done")
        if i == 3:
            if replay:
                url = saved_preview(client, records[0][0], spec.heading, digest)
            else:
                # Only the original two allowlisted fragments have standing permission.
                authorization = digest if spec.assemble is build else authorized_sha
                url = release(team, data, evidence, body, authorization)
                print("Verified", url, flush=True)
            evidence["previewSha256"] = digest
    root = records[0][0]
    if not replay:
        report = "\n\n".join(
            [
                f"**{spec.heading}** · [Open tested preview]({url})",
                image(client, root, html),
                evidence["summary"],
                f"Reviewer and PM accepted `{digest}`. Mobile web simulation only.",
                "Assignment usage. See each task’s Result and usage document for additional recovery runs.",
                *receipts,
            ]
        )
        client.add_comment(
            root["id"],
            body=report,
            key=spec.clause.lower().replace("-", "") + "-" + digest,
        )
        client.update_issue(root["id"], status="done")
    return root["identifier"], url, digest


def run(
    client, company, project, *, verify_only=False, name="tip2", authorized_sha=None
):
    spec = example(name)
    team = audit(client)
    if (team["company"], team["project"]) != (company, project):
        raise RuntimeError("Check operator binding")
    agents = {role: team[role] for role in team["roles"]}
    if check_team(client, {"company_id": company, "agents": agents}, lab=True):
        raise RuntimeError("Reference release drift")
    api = client._request
    roots = [
        i
        for i in api("GET", f"companies/{company}/issues")
        if i["projectId"] == project and i["title"] == spec.title + " · 1 · Scope"
    ]
    if verify_only or any(r.get("status") == "done" for r in roots):
        return process(client, team, spec, replay=True, authorized_sha=None)
    with supervised(api, agents):
        return process(client, team, spec, replay=False, authorized_sha=authorized_sha)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--primary", "--lab", dest="company", required=True, type=UUID)
    parser.add_argument("--example", choices=["tip2", "breakdown"], default="tip2")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--verify-only",
        action="store_true",
        help="Check saved work without dispatching or publishing",
    )
    mode.add_argument(
        "--approve-preview-sha", help="Authorize only these reviewed bytes for staging"
    )
    parser.add_argument("--project", required=True, type=UUID)
    args = parser.parse_args()
    with open("/run/darkroom-tip2.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(
            run(
                PaperclipClient.from_env(),
                str(args.company),
                str(args.project),
                verify_only=args.verify_only,
                name=args.example,
                authorized_sha=args.approve_preview_sha,
            )
        )
