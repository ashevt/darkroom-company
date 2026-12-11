"""Load the current, reachable contract and its checks from one pinned product tree."""

import posixpath
import re
from pathlib import PurePosixPath


def _words(value):
    return set(re.findall(r"[\w-]{3,}", value.casefold())) - {
        "and",
        "are",
        "can",
        "does",
        "for",
        "from",
        "how",
        "its",
        "our",
        "that",
        "the",
        "their",
        "them",
        "then",
        "this",
        "what",
        "when",
        "where",
        "which",
        "with",
        "would",
        "you",
    }


def _targets(path, files):
    text = files[path]
    links = re.findall(r"\[[^\]]*\]\(([^)\s#:]+)(?:#[^)\s]*)?\)", text)
    # First-generation product templates named these directories in prose.
    if path == "AGENTS.md":
        for directory in ("docs", "specs"):
            if re.search(r"\b" + directory + r"/", text):
                links.append(directory + "/AGENTS.md")
    for item in links:
        if item.startswith("/") or "\\" in item:
            continue
        target = posixpath.normpath(posixpath.join(posixpath.dirname(path), item))
        if item.endswith("/"):
            target += "/AGENTS.md"
        if target not in files or not target.startswith(("docs/", "specs/")):
            continue
        if any(part.startswith(".") for part in PurePosixPath(target).parts):
            continue
        if (
            target.endswith("/AGENTS.md")
            or (target.startswith(("docs/clauses/", "docs/contract/")) and target.endswith(".md"))
            or (target.startswith("specs/") and target.endswith(".feature"))
        ):
            yield target


def guided_context(files, query):
    """Return navigable excerpts for up to three matching clauses and their examples.

    Traversal starts at the root guide. A retained file stops being current when its
    guide no longer references it. Historical citations can still retain that blob.
    """
    root = "AGENTS.md"
    if root not in files:
        return {}
    result = {root: files[root][:3000]}
    routes = {root: (root,)}
    pending = [root]
    for path in pending:
        if len(routes[path]) >= 8 or not path.endswith("AGENTS.md"):
            continue
        for target in _targets(path, files):
            if target not in routes:
                routes[target] = (*routes[path], target)
                pending.append(target)

    terms = _words(query)
    ranks = []
    for path in routes:
        if path.startswith(("docs/clauses/", "docs/contract/")) and not path.endswith("/AGENTS.md"):
            match = len(terms & _words(path + "\n" + files[path]))
            if match:
                ranks.append((-match, path))
    for _, path in sorted(ranks)[:3]:
        for step in routes[path]:
            result.setdefault(step, files[step][:2200])
        for spec in _targets(path, files):
            if spec.startswith("specs/") and spec.endswith(".feature"):
                result.setdefault(spec, files[spec][:2200])
                break
    if len(result) == 1:
        for overview in ("docs/AGENTS.md", "specs/AGENTS.md"):
            if overview in routes:
                result[overview] = files[overview][:2200]
    return result
