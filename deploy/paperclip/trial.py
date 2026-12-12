"""One supervised, replayable TIP-2 exercise. Only Paperclip starts agents."""

import argparse
import fcntl
import hashlib
import http.client
import json
import os
import re
import time
from contextlib import ExitStack
from pathlib import Path
from uuid import UUID

from factory.browser_box import run_container
from factory.paperclip import PaperclipClient
from factory.product_providers import Vercel
from factory.results import image, usage_line

from .audit import check_team
from .rehearsal import STEPS, audit, demand, step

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


def check(data):
    result = json.loads(
        run_container(os.environ["DARKROOM_BROWSER_IMAGE"], data, tip=True)
    )
    if result["passed"] is not True or result["sha256"] != sha(data):
        raise RuntimeError("Unexpected browser evidence")
    return result


def preview(team, data):
    provider = Vercel()
    host = provider.project(team["company"], team["project"], existing_only=True)
    digest = sha(data)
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
    check(data)
    return url


def wait_result(api, rid, aid):
    path = "heartbeat-runs/" + str(UUID(rid))
    for _ in range(100):
        row = api("GET", path)
        if row["agentId"] != aid or row["status"] not in (
            "queued",
            "running",
            "succeeded",
        ):
            raise RuntimeError("Inspect native run " + rid)
        if row["status"] == "succeeded":
            usage = row.get("usageJson") or {}
            if usage.get("billingType") != "subscription_included":
                raise RuntimeError("Missing lab subscription receipt")
            return usage_line(usage)
        time.sleep(4)
    raise RuntimeError("Run deadline exceeded")


def verify_saved(client, config, agents):
    """Replay a signed-off example locally. Never fetch the preview or start work."""
    records = config["records"]
    step(client, 2, dispatch=False, **config)
    data = build(records[2][2]).encode()
    evidence = check(data)
    digest = sha(data)
    root = records[0][0]
    comments = client._request("GET", "issues/" + root["id"] + "/comments")
    # The original preview receipt is historical evidence, not a new uptime check.
    if not any(
        not row.get("deletedAt")
        and not row.get("authorAgentId")
        and row.get("body", "").startswith(
            "**Pocket Tip · 18%** · [Open tested preview]("
        )
        and f"Reviewer and PM accepted `{digest}`." in row["body"]
        for row in comments
    ):
        raise RuntimeError("Missing saved preview receipt for this revision")
    evidence = dict(evidence, previewSha256=digest)
    step(client, len(STAGES) - 1, evidence, dispatch=False, **config)
    for index, (role, _, _) in enumerate(STAGES):
        issue, run_id, _ = records[index]
        if issue["status"] != "done":
            raise RuntimeError("Incomplete saved trial")
        wait_result(client._request, run_id, agents[role])
    return root["identifier"], evidence["summary"], digest


def run(client, company, project, *, verify_only=False):
    team = audit(client)
    if (team["company"], team["project"]) != (company, project):
        raise RuntimeError("Check operator binding")
    agents = {role: team[role] for role in team["roles"]}
    if check_team(client, {"company_id": company, "agents": agents}, lab=True):
        raise RuntimeError("Lab release drift")
    api = client._request
    records = {}
    evidence = None
    receipts = []
    config = {
        "goal": GOAL + "\nBase page follows.\n" + source(),
        "title_prefix": "Pocket Tip 18%",
        "steps": STAGES,
        "key_prefix": "tip2-v1",
        "build": build,
        "records": records,
        "expected_team": team,
    }
    if verify_only:
        return verify_saved(client, config, agents)
    with ExitStack() as restore:
        for aid in agents.values():
            path = "agents/" + aid
            agent = api("GET", path)
            if (
                agent["status"] != "idle"
                or not agent["runtimeConfig"]["heartbeat"]["wakeOnDemand"]
            ):
                raise RuntimeError("Requires an idle interactive lab")
            restore.callback(demand, api, path, True)
            demand(api, path, False)
        for i, (role, label, _) in enumerate(STAGES):
            status, rid, _ = step(client, i, evidence, **config)
            if status != "Already completed":
                print(status, label, rid, flush=True)
                wait_result(api, rid, agents[role])
                if (
                    step(client, i, evidence, dispatch=False, **config)[0]
                    != "Already completed"
                ):
                    raise RuntimeError("Unexpected second dispatch")
            issue, saved, body = records[i]
            receipts.append(label + " · " + wait_result(api, saved, agents[role]))
            if i == 0 and (
                "TIP-2" not in body
                or not all(word in body.lower() for word in ("given", "when", "then"))
            ):
                raise RuntimeError("Scope needs an executable example")
            if i == 2:
                html = build(body)
                data = html.encode()
                evidence = check(data)
                print("Checked", sha(data), flush=True)
            if i == 3:
                url = preview(team, data)
                evidence["previewSha256"] = sha(data)
                print("Verified", url, flush=True)
        root = records[0][0]
        report = "\n\n".join(
            [
                "**Pocket Tip · 18%** · [Open tested preview](" + url + ")",
                image(client, root, html),
                evidence["summary"],
                "Reviewer and PM accepted `"
                + sha(data)
                + "`. Mobile web simulation only.",
                *receipts,
            ]
        )
        client.add_comment(root["id"], body=report, key="tip2-" + sha(data))
        for issue, _, _ in reversed(list(records.values())):
            if issue["status"] != "done":
                client.update_issue(issue["id"], status="done")
        return root["identifier"], url, sha(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--primary", "--lab", dest="company", required=True, type=UUID)
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Check saved work without dispatching or publishing",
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
            )
        )
