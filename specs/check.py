"""Check the Gherkin design inventory. Behavioral acceptance runs separately."""

import argparse
import re
import sys
from pathlib import Path

from gherkin.errors import CompositeParserException
from gherkin.parser import Parser
from gherkin.pickles.compiler import Compiler


ROOT = Path(__file__).resolve().parents[1]
CLAUSE = re.compile(r"^\*\*(DR-\d+\.\d+)\.\*\*", re.MULTILINE)


def check(show_coverage):
    references = {}
    errors = []
    for path in sorted((ROOT / "docs/contract").glob("*.md")):
        for clause in CLAUSE.findall(path.read_text(encoding="utf-8")):
            if clause in references:
                errors.append(f"{path.name}: duplicate definition of {clause}")
            references[clause] = []

    case_count = 0
    by_feature = {}
    for path in sorted((ROOT / "specs").glob("*.feature")):
        try:
            document = Parser().parse(path.read_text(encoding="utf-8"))
            document["uri"] = str(path.relative_to(ROOT))
            cases = Compiler().compile(document)
        except CompositeParserException as error:
            errors.append(f"{path.name}: {error}")
            continue
        if not cases:
            errors.append(f"{path.name}: no compiled examples")
        by_feature[path.name] = len(cases)
        case_count += len(cases)
        for case in cases:
            label = f"{path.name} / {case['name']}"
            clauses = [t["name"].removeprefix("@covers_") for t in case["tags"]
                       if t["name"].startswith("@covers_")]
            if not clauses or len(clauses) != len(set(clauses)):
                errors.append(f"{label}: missing or duplicate Covers tags")
            for clause in clauses:
                if clause in references:
                    references[clause].append(label)
                else:
                    errors.append(f"{label}: unknown clause {clause}")
            steps = [step["type"] for step in case["steps"]]
            # Gherkin assigns And the semantic type of its preceding step.
            action = steps.index("Action") if "Action" in steps else -1
            valid_order = (
                action > 0
                and action < len(steps) - 1
                and all(step == "Context" for step in steps[:action])
                and all(step == "Outcome" for step in steps[action + 1:])
            )
            if not valid_order:
                errors.append(f"{label}: expected preconditions, one action and observable outcomes")

    for clause, cases in references.items():
        if not cases:
            errors.append(f"{clause}: no example")
        if show_coverage:
            print(clause, *cases, sep="\n  ")
    for feature, count in by_feature.items():
        print(f"{feature}: {count}")
    print(f"{len(references)} clauses, {case_count} compiled cases")
    for error in errors:
        print(error, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--coverage", action="store_true", help="list examples for each clause")
    sys.exit(check(parser.parse_args().coverage))
