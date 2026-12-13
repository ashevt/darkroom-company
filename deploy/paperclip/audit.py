"""Compare a named installation to the checkout. Read only by default. No model or scheduled jobs."""

import argparse
import hashlib
import json
import os
import sqlite3
from uuid import UUID

from factory import native_sync, skill_pack
from factory.db import root
from factory.paperclip import PaperclipClient, studio_guide
from factory.provision import Provisioner
from factory.skill_pack import PINS

from .company import NAMES, ROOT, SKILLS, VERSION, drift, files
from .rehearsal import audit as check_lab


def product_drift(tree):
    blobs = {
        row["path"]: row["sha"]
        for row in tree
        if row["type"] == "blob" and row["mode"] == "100644"
    }
    changes = []
    for slug in (*NAMES, "AGENTS"):
        path = f"roles/{slug}.md"
        data = (ROOT / path).read_bytes()
        blob = hashlib.sha1(
            b"blob " + str(len(data)).encode() + b"\0" + data
        ).hexdigest()
        if blobs.get(path) != blob:
            changes.append(path)
    return changes


def check_team(client, team, *, lab=False):
    api = client._request
    cid = team["company_id"]
    base = "companies/" + cid + "/skills"
    catalog = api("GET", base)
    changes = []
    for role, label in NAMES.items():
        path = "agents/" + team["agents"][role]
        if not lab:  # The reference installer already verified the combined guide.
            guide = api("GET", path + "/instructions-bundle/file?path=AGENTS.md")
            canonical = (ROOT / "roles" / (role + ".md")).read_text()
            if guide["content"].strip() != studio_guide(role, canonical).strip():
                changes.append(label + " instructions")
        assigned = api("GET", path + "/skills")["desiredSkills"]
        for slug in SKILLS[role]:
            key = f"company/{cid}/{slug}"
            found = [s for s in catalog if s["key"] == key]
            if key not in assigned or len(found) != 1:
                changes.append(label + "/" + slug)
                continue
            item = api("GET", base + "/" + found[0]["id"])
            if (
                item["companyId"] != cid
                or item["key"] != key
                or hashlib.sha256(item["markdown"].encode()).hexdigest() != PINS[slug]
            ):
                changes.append(label + "/" + slug)
        if role in skill_pack.EXTRA:
            slug = skill_pack.SKILLS[skill_pack.EXTRA[role]][0]
            found = [s for s in catalog if s["slug"] == slug and s["key"] in assigned]
            if len(found) != 1:
                changes.append(label + "/" + slug)
            else:
                skill_pack.load(api, cid, found[0])
    return changes


def studio(client, db, project, *, add=False):
    if (
        os.getenv("DARKROOM_NATIVE_DELIVERY") != "1"
        or os.getenv("DARKROOM_STUDIO_SKILLS") != "1"
    ):
        raise RuntimeError("Load the native worker profile")
    team = native_sync.cached_team(native_sync.mapping(db, project))
    if not team or set(team["agents"]) != set(NAMES):
        raise RuntimeError("Check Studio enrollment")
    native_sync.verify_team(client, team)
    row = db.execute(
        "SELECT company,data FROM provision_bindings WHERE project=? AND kind='repository'",
        (project,),
    ).fetchone()
    repo = json.loads(row["data"])
    git = Provisioner(db)._git(row["company"], project)
    head = git.head(repo, repo["default_branch"])
    _, tree = git.tree(repo, head)
    changes = product_drift(tree)
    if add:
        if changes or any(
            client._request("GET", "agents/" + a)["status"] != "idle"
            for a in team["agents"].values()
        ):
            raise RuntimeError(
                "Check project drift and active runs before adding skills"
            )
        skill_pack.install(client._request, team)
    return changes + check_team(client, team)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--primary", "--lab", dest="primary", action="store_true")
    group.add_argument("--studio", type=UUID, metavar="LOCAL_PROJECT_UUID")
    parser.add_argument(
        "--add-upstream",
        action="store_true",
        help="Explicitly add the pinned Studio skills",
    )
    args = parser.parse_args()
    changes = drift(ROOT / "company", files())
    if changes:
        raise SystemExit("Rebuild the portable package first")
    client = PaperclipClient.from_env()
    if args.primary:
        if args.add_upstream:
            parser.error("Only valid with --studio")
        from .autonomy import audit
        from .pilot import PLAN

        api = client._request
        (primary,) = [
            c for c in api("GET", "companies") if c["name"] == PLAN["company"]["name"]
        ]
        cid = primary["id"]
        (project,) = [
            p
            for p in api("GET", f"companies/{cid}/projects")
            if p["name"] == PLAN["project"]["name"]
        ]
        strategy = (project.get("executionWorkspacePolicy") or {}).get(
            "workspaceStrategy"
        )
        if strategy == {"type": "project_primary"}:
            t = audit(api, cid, project["id"])
        else:
            t = check_lab(client)
        changes = check_team(client, dict(company_id=t["company"], agents=t), lab=True)
    else:
        with sqlite3.connect(
            (root() / "factory.sqlite3").as_uri() + "?mode=ro", uri=True
        ) as db:
            db.row_factory = sqlite3.Row
            changes = studio(client, db, str(args.studio), add=args.add_upstream)
    print(json.dumps({"expectedVersion": VERSION, "drift": changes}))
    raise SystemExit(int(bool(changes)))
