"""Build the portable Paperclip directory. Never export an installed tenant."""

import argparse
import hashlib
import json
import re
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from factory.paperclip import PAPERCLIP_ROLES, TEAM_NAMES
from factory.skill_pack import FRONTEND_LICENSE_SHA256, PINS, role_skills

ROOT = Path(__file__).resolve().parents[2]
VERSION = "1.5.0"
NAMES = TEAM_NAMES
SKILLS = {role: role_skills(role) for role in NAMES}


def files(root=ROOT, *, adapter="codex_local"):
    # Paperclip validates actual availability when previewing the import.
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", adapter):
        raise ValueError("Use the native Paperclip adapter ID")
    out = {
        "COMPANY.md": f"""---
schema: agentcompanies/v1
name: Darkroom
slug: darkroom
description: A software team delivering observable product changes.
version: {VERSION}
---

Start with PM. Agree on a clause and an example. For UI work include Product Designer.
Developer supplies a tested revision. Reviewer checks it independently. PM accepts that revision as a user.
Install project access, budgets and execution settings separately in the destination.
"""
    }
    # Paperclip falls back to Process for an unspecified adapter. Leave the
    # actual connection, workspace and model selection with the new owner.
    out[".paperclip.yaml"] = (
        "schema: paperclip/v1\nschemaVersion: 7\n"
        "company:\n  requireBoardApprovalForNewAgents: true\nagents:\n"
        + "".join(
            f"  {slug}:\n    adapter:\n      type: {adapter}\n      runner: legacy\n"
            "    runtime:\n      heartbeat:\n        enabled: false\n        wakeOnDemand: false\n"
            f"        maxConcurrentRuns: {2 if slug == 'developer' else 1}\n"
            for slug in sorted(NAMES)
        )
    )
    for slug, name in NAMES.items():
        manager = "null" if slug == "pm" else "pm"
        skills = "".join("  - " + skill + "\n" for skill in SKILLS[slug])
        instructions = (root / "roles" / (slug + ".md")).read_text()
        out[f"agents/{slug}/AGENTS.md"] = (
            f"""---
name: {name}
slug: {slug}
title: {name}
role: {PAPERCLIP_ROLES[slug]}
reportsTo: {manager}
skills:
{skills}---

"""
            + instructions
            + "\n"
            + (root / "roles/evidence.md").read_text()
            + "\n"
            + (root / "roles/application.md").read_text()
        )
    reviewed = {f"skills/{slug}/SKILL.md": pin for slug, pin in PINS.items()}
    reviewed["skills/frontend-design/LICENSE.txt"] = FRONTEND_LICENSE_SHA256
    for path, pin in reviewed.items():
        body = (root / "deploy/paperclip" / path).read_text()
        if hashlib.sha256(body.encode()).hexdigest() != pin:
            raise ValueError("Unreviewed skill file " + path)
        out[path] = body
    return out


def drift(folder, source):
    saved = {
        p.relative_to(folder).as_posix(): p.read_text()
        for p in folder.rglob("*")
        if p.is_file()
    }
    return sorted(
        k for k in source.keys() | saved.keys() if saved.get(k) != source.get(k)
    )


def archive(*, adapter="codex_local"):
    """Use reviewed input only. ZipInfo defaults to a fixed timestamp."""
    package = files()
    if drift(ROOT / "company", package):
        raise ValueError("Review company package drift before export")
    package = files(adapter=adapter)
    buf = BytesIO()
    with ZipFile(buf, "w") as bundle:
        for path, body in sorted(package.items()):
            entry = ZipInfo(path)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            bundle.writestr(entry, body.encode())
    return buf.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--zip", action="store_true", help="Write darkroom-team.zip")
    parser.add_argument(
        "--adapter", default="codex_local", help="Native import adapter ID"
    )
    args = parser.parse_args()
    folder = ROOT / "company"
    package = files()
    if args.write:
        for rel, body in package.items():
            target = folder / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body)
    changes = drift(folder, package)
    if changes:
        raise SystemExit("Review company package drift: " + ", ".join(changes))
    package = files(adapter=args.adapter)
    print(
        VERSION,
        hashlib.sha256(json.dumps(package, sort_keys=True).encode()).hexdigest(),
    )
    if args.zip:
        data = archive(adapter=args.adapter)
        suffix = "" if args.adapter == "codex_local" else "-" + args.adapter
        dest = Path(f"darkroom-team{suffix}.zip")
        dest.write_bytes(data)
        print(dest, hashlib.sha256(data).hexdigest())
    if args.preview:
        from factory.paperclip import PaperclipClient

        preview = PaperclipClient.from_env()._request(
            "POST",
            "companies/import/preview",
            dict(
                source=dict(
                    type="inline", files=package, expectedFileCount=len(package)
                ),
                target=dict(mode="new_company"),
                collisionStrategy="skip",
            ),
        )
        agents = preview["manifest"]["agents"]
        if (
            preview["errors"]
            or preview["envInputs"]
            or len(agents) != len(NAMES)
            or any(
                a["adapterType"] != args.adapter
                or a.get("runner") != "legacy"
                or a["role"] != PAPERCLIP_ROLES[a["slug"]]
                or sorted(a["skills"]) != sorted(SKILLS[a["slug"]])
                or a["reportsToSlug"] != (None if a["slug"] == "pm" else "pm")
                for a in agents
            )
        ):
            raise SystemExit("Review the Paperclip import plan")
        print(json.dumps(preview.get("plan", {}), indent=2))
