"""Exact English Gherkin steps or parameterized regular expressions. No name-only bindings."""

import re

RULES = {"Context": [], "Action": [], "Outcome": []}


def register(kind, text, *, pattern=False):
    match = re.compile(text if pattern else re.escape(text))

    def add(fn):
        RULES[kind].append((match, fn))
        return fn

    return add


def given(text, **kwargs):
    return register("Context", text, **kwargs)


def when(text, **kwargs):
    return register("Action", text, **kwargs)


def then(text, **kwargs):
    return register("Outcome", text, **kwargs)


def binding(step):
    matches = []
    for regex, fn in RULES.get(step["type"], []):
        match = regex.fullmatch(step["text"])
        if match:
            matches.append((fn, match.groups()))
    if len(matches) > 1:
        raise ValueError("Ambiguous step: " + step["text"])
    return matches[0] if matches else None
