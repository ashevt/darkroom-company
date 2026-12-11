"""Run compiled business examples against the factory. Each scenario starts with fresh state."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gherkin.parser import Parser
from gherkin.pickles.compiler import Compiler

from steps import binding
from steps import access_steps, delivery_steps, growth_steps, knowledge_steps, money_steps  # noqa: F401
from steps.world import World


def examples():
    for path in sorted((ROOT/'specs').glob('*.feature')):
        doc=Parser().parse(path.read_text(encoding="utf8"))
        doc["uri"]=str(path.relative_to(ROOT))
        for case in Compiler().compile(doc):
            yield path.name, case


def evaluate(feature, case):
    steps=case["steps"]
    record={"feature":feature,"case":case["name"],"clauses":[tag["name"][7:] for tag in case["tags"] if tag["name"].startswith("@covers_")]}
    actions=[binding(step) for step in steps]
    missing=[s["text"] for s,b in zip(steps,actions) if not b]
    if missing:
        return {**record,"status":"unbound","unbound_steps":missing}
    try:
        with World() as world:
            for step,(fn,args) in zip(steps,actions):
                fn(world,*args)
    except Exception:
        return {**record,"status":"failed","step":step["text"],"error":traceback.format_exc()}
    return {**record,"status":"passed"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case",help="Run case names or filenames containing this string")
    parser.add_argument("--details",action="store_true",help="List the status of each selected example")
    parser.add_argument("--json",type=Path,help="Write evidence for this invocation")
    parser.add_argument("--strict",action="store_true",help="Also fail if any selected step is unbound")
    args=parser.parse_args()
    if not __debug__:
        parser.error("Use Python without -O so contract assertions are enabled.")
    cases=[(feat,c) for feat,c in examples() if not args.case or args.case.casefold() in (feat+" "+c["name"]).casefold()]
    if not cases:
        parser.error("No matching examples")
    results=[evaluate(feat,c) for feat,c in cases]
    for r in results:
        if args.details or r["status"]=="failed":
            print(f"{r['status']:8s} {r['feature']} / {r['case']}")
        if r["status"]=="failed":
            print(r["error"],file=sys.stderr)
    counts=Counter(r["status"] for r in results)
    print(f"{len(cases)} compiled cases: {counts['passed']} passed, {counts['failed']} failed, {counts['unbound']} unbound.")
    if args.json:
        digest=hashlib.sha256()
        sources=sorted((ROOT/'specs').glob('*.feature'))+sorted((ROOT/'specs').rglob('*.py'))+sorted((ROOT/'factory').rglob('*.py'))
        for path in sources:
            digest.update(str(path.relative_to(ROOT)).encode()+b'\0'+path.read_bytes()+b'\0')
        args.json.write_text(json.dumps({"code_and_features_sha256":digest.hexdigest(),"mode":"isolated_local","results":results},indent=2)+"\n")
    return int(bool(counts["failed"] or (args.strict and counts["unbound"])))


if __name__ == "__main__":
    raise SystemExit(main())
