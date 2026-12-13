"""Run compiled business examples against the factory. Each scenario starts with fresh state."""

import argparse
import hashlib
import json
import os
import sys
import traceback
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gherkin.parser import Parser
from gherkin.pickles.compiler import Compiler
from steps import (  # noqa: F401
    access_steps,
    binding,
    delivery_control_steps,
    delivery_steps,
    git_steps,
    growth_steps,
    identity_steps,
    knowledge_steps,
    money_steps,
    native_steps,
    organization_steps,
    pilot_steps,
    portal_access_steps,
    provider_steps,
    recovery_steps,
    worker_steps,
)
from steps.world import World


def examples():
    for path in sorted((ROOT / "specs").glob("*.feature")):
        doc = Parser().parse(path.read_text(encoding="utf8"))
        doc["uri"] = str(path.relative_to(ROOT))
        for case in Compiler().compile(doc):
            yield path.name, case


def input_digest():
    """Identify the contracts, application, role templates and fixture code exercised here."""
    extensions = {".py", ".feature", ".js", ".mjs", ".sql", ".html", ".css", ".json", ".tsx", ".ts"}
    files = set(ROOT.glob("requirements*.txt"))
    files.update((ROOT / "docs" / "contract").glob("*.md"))
    files.update((ROOT / "company").rglob("*.md"))
    files.update((ROOT / "company").rglob(".paperclip.yaml"))
    files.update((ROOT / "deploy/paperclip/skills").rglob("SKILL.md"))
    files.update((ROOT / "deploy/paperclip/skills").rglob("LICENSE.txt"))
    files.update((ROOT / "company/skills").rglob("LICENSE.txt"))
    files.update((ROOT / "examples/mobile").glob("*.py"))
    files.update((ROOT / "examples/mobile").glob("*.html"))
    files.update((ROOT / "examples/mobile").glob("*.md"))
    pilot = ROOT / "deploy" / "paperclip"
    for directory, names in (
        (pilot, ("pilot.py", "pilot.json", "autonomy.py", "preview-team.md", "prepare-workspace", "prepare-browser", "prepare-pm", "prepare-node", "accounts.py", "check_subscriptions.py", "git_delivery.py", "lab.md", "design-lab.md", "review-lab.md", "company.py", "audit.py", "rehearsal.py", "trial.py", "cutover.py", "operations.py", "bootstrap.py", "compat.py", "sandbox-setup.sh")),
        (pilot / "image", ("Dockerfile", ".dockerignore", "check.sh", "registry.yml")),
    ):
        files.update(directory / name for name in names if (directory / name).is_file())
    for folder in ("specs", "factory", "templates", "roles"):
        for base, dirs, names in os.walk(ROOT / folder):
            if Path(base) == ROOT / "templates/next":
                # Generated copies of the account script and Next output are not inputs.
                dirs[:] = sorted(set(dirs) - {"node_modules", ".next", "out", "public"})
                names = [name for name in names if name != "next-env.d.ts"]
            for name in names:
                path = Path(base) / name
                if path.suffix in extensions or (folder in ("roles", "templates") and path.suffix == ".md"):
                    files.add(path)
    digest = hashlib.sha256()
    for path in sorted(files):
        digest.update(str(path.relative_to(ROOT)).encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def evaluate(feature, case):
    steps = case["steps"]
    record = {
        "feature": feature,
        "case": case["name"],
        "clauses": [
            tag["name"].removeprefix("@covers_")
            for tag in case["tags"] if tag["name"].startswith("@covers_")
        ],
    }
    actions = [binding(step) for step in steps]
    missing = [s["text"] for s, b in zip(steps, actions, strict=True) if not b]
    if missing:
        return {**record, "status": "unbound", "unbound_steps": missing}
    current_step = "prepare a fresh factory"
    try:
        with World() as world:
            for step, (fn, args) in zip(steps, actions, strict=True):
                current_step = step["text"]
                fn(world, *args)
    except Exception:
        return {**record, "status": "failed", "step": current_step, "error": traceback.format_exc()}
    return {
        **record,
        "status": "passed",
        "evidence": "provider_fixture"
        if getattr(world, "provider_fixture", False)
        or any(
            fn.__module__.endswith(("provider_steps", "pilot_steps", "worker_steps"))
            for fn, args in actions
        )
        else "local_behavior",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", help="Run case names or filenames containing this string")
    parser.add_argument(
        "--details", action="store_true", help="List the status of each selected example"
    )
    parser.add_argument("--json", type=Path, help="Write evidence for this invocation")
    parser.add_argument(
        "--strict", action="store_true", help="Also fail if any selected step is unbound"
    )
    args = parser.parse_args()
    if not __debug__:
        parser.error("Use Python without -O so contract assertions are enabled.")
    digest = input_digest() if args.json or args.strict else None
    cases = [
        (feat, c)
        for feat, c in examples()
        if not args.case or args.case.casefold() in (feat + " " + c["name"]).casefold()
    ]
    if not cases:
        parser.error("No matching examples")
    results = [evaluate(feat, c) for feat, c in cases]
    for r in results:
        if args.details or r["status"] == "failed":
            print(
                f"{r['status']:8s} {r['feature']} / {r['case']}"
                + (f" [{r['evidence']}]" if r.get("evidence") else "")
            )
        if r["status"] == "failed":
            print(r["error"], file=sys.stderr)
    counts = Counter(r["status"] for r in results)
    print(
        f"{len(cases)} compiled cases: {counts['passed']} passed, {counts['failed']} failed, {counts['unbound']} unbound."
    )
    levels = Counter(r.get("evidence") for r in results if r["status"] == "passed")
    print(
        f"Passing evidence: {levels['local_behavior']} local behavior, {levels['provider_fixture']} with simulated external responses."
    )
    changed = digest is not None and input_digest() != digest
    if changed:
        print("Inputs changed during the run. Repeat against one revision.", file=sys.stderr)
    if args.json:
        args.json.write_text(
            json.dumps(
                {
                    "code_and_features_sha256": digest,
                    "inputs_changed_during_run": changed,
                    "mode": "isolated_local",
                    "results": results,
                },
                indent=2,
            )
            + "\n"
        )
    return int(bool(not counts["passed"] or counts["failed"] or (args.strict and (counts["unbound"] or changed))))


if __name__ == "__main__":
    raise SystemExit(main())
