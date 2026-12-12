"""Shared Paperclip skill catalog and assignments for all execution providers."""

import hashlib
from urllib.parse import quote

from .workers import WorkerError

# Only reviewed Markdown is mounted. A catalog edit requires independent review.
PINS = {
    "create-prd": "d3f840431886c2158fab9e40fd77434fbba12001e2fadf5bfeb54677a10bfeb0",
    "interview-script": "1e2bf5f243ac92c19b897b15e17a79f30c2fd6cf3cf84a009bbe0df1fc0045d1",
    "darkroom-interface-review": "a16910db4d6d0329b7a94c1f52c8bd94b0056f49430c3dfd4890caf23e3dcb36",
}


def role_skills(role):
    return list(PINS) if role == "pm" else ["darkroom-interface-review"]


VERCEL = "https://github.com/vercel-labs/agent-skills"
REVISION = "18e8440f8e9eebe072fe1617bf19af957e942a97"
SKILLS = {
    "react-best-practices": ("vercel-react-best-practices", "rules/async-parallel.md"),
    "web-design-guidelines": ("web-design-guidelines", "references/command.md"),
}
EXTRA = {"developer": "react-best-practices", "designer": "web-design-guidelines"}
FILES = {
    "vercel-react-best-practices": (
        "REFERENCE.md",
        "0d00155e1626c715a89a7d006f46b388df2bbe955cf46f67ca05dce49babeec5",
        "fc93e7421177bbf869cce892bc60a6c83a4517d974bc3bf65c4e2c1e58a6ccf6",
    ),
    "web-design-guidelines": (
        "references/command.md",
        "360b1240acfffa95e76373db9f837a1f28aba8f6d4c361e3d588be0eaefaa070",
        "d246b026f4f29b5823a9cc857f9edf3d2507002e055e32040cadeaf3b38e0234",
    ),
}


def reference(api, cid, entry):
    name, _, expected = FILES[entry["slug"]]
    if (entry["companyId"], entry["sourceLocator"], entry["sourceRef"]) != (
        cid,
        VERCEL,
        REVISION,
    ):
        raise WorkerError("Unverified skill origin")
    item = api(
        "GET",
        f"companies/{cid}/skills/{entry['id']}/files?path=" + quote(name, safe=""),
    )
    if (
        item["path"] != name
        or item["executable"]
        or item["skillId"] != entry["id"]
        or not entry["currentVersionId"]
        or item["versionId"] != entry["currentVersionId"]
        or hashlib.sha256(item["content"].encode()).hexdigest() != expected
    ):
        raise WorkerError("Review the changed skill reference")
    return name, item["content"]


def load(api, cid, entry):
    name, body = reference(api, cid, entry)
    doc = api("GET", f"companies/{cid}/skills/{entry['id']}")
    if (
        doc["companyId"] != cid
        or doc["key"] != entry["key"]
        or doc["currentVersionId"] != entry["currentVersionId"]
        or hashlib.sha256(doc["markdown"].encode()).hexdigest()
        != FILES[entry["slug"]][1]
    ):
        raise WorkerError("Review the changed skill guide")
    return doc["markdown"], name, body


def install(api, team):
    """Explicit opt-in. Resolve company-local keys and add only reviewed packages."""
    cid = team["company_id"]
    base = f"companies/{cid}/skills"
    for role, folder in EXTRA.items():
        slug, _ = SKILLS[folder]
        matches = [s for s in api("GET", base) if s["slug"] == slug]
        if not matches:
            api(
                "POST",
                base + "/import",
                {"source": f"npx skills add {VERCEL}/tree/{REVISION} --skill {folder}"},
            )
            matches = [s for s in api("GET", base) if s["slug"] == slug]
        (entry,) = matches
        load(api, cid, entry)
        path = "agents/" + team["agents"][role]
        if api("GET", path)["companyId"] != cid:
            raise WorkerError("Agent belongs to a different company")
        if entry["key"] not in api("GET", path + "/skills")["desiredSkills"]:
            api(
                "POST",
                path + "/skills/sync",
                {"mode": "add", "desiredSkills": [entry["key"]]},
            )


def provision_skills(api, team):
    """Seed a new team once. Preserve the owner's subsequent assignment choices."""
    from pathlib import Path

    from .paperclip import PaperclipError

    root = Path(__file__).resolve().parents[1] / "deploy" / "paperclip" / "skills"
    cid = team["company_id"]
    base = "companies/" + cid + "/skills"
    known = {s["key"] for s in api("GET", base)}
    keys = {}
    for slug, pin in PINS.items():
        key = "company/" + cid + "/" + slug
        keys[slug] = key
        if key in known:
            continue
        content = (root / slug / "SKILL.md").read_text()
        if hashlib.sha256(content.encode()).hexdigest() != pin:
            raise PaperclipError("Skill bundle mismatch: " + slug)
        skill = api(
            "POST",
            base,
            {
                "idempotencyKey": key + "/" + pin,
                "name": slug,
                "slug": slug,
                "sharingScope": "company",
                "markdown": content,
            },
        )
        if skill["key"] != key:
            raise PaperclipError(
                "Skill was installed outside the expected company path."
            )
    for role, aid in team["agents"].items():
        wanted = [keys[s] for s in role_skills(role)]
        api(
            "POST",
            "agents/" + aid + "/skills/sync",
            {"mode": "add", "desiredSkills": wanted},
        )
