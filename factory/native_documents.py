"""Immutable Paperclip artifacts derived from the selected project's delivery."""

import json
from urllib.parse import urlsplit
from .paperclip import PaperclipError


def document(client, iid, key, title, body):
    path = f"issues/{iid}/documents/{key}"
    try:
        doc = client._request("GET", path)
    except PaperclipError as exc:
        if exc.status != 404:
            raise
        client._request(
            "PUT", path, {"format": "markdown", "title": title, "body": body}
        )
        doc = client._request("GET", path)
    if (
        doc["body"].strip() != body.strip()
        or doc["issueId"] != iid
        or doc["key"] != key
    ):
        raise PaperclipError(
            "Unexpected document contents. Preserve the original and reconcile."
        )
    return dict(
        type="issue_document",
        key=key,
        issueId=iid,
        documentId=doc["id"],
        revisionId=doc["latestRevisionId"],
        revisionNumber=doc["latestRevisionNumber"],
        label=title,
    )


def scope_body(card):
    data = card["data"]
    parts = [data["conditions"]]
    for key, title in [
        ("exclusions", "Out of scope"),
        ("example", "Acceptance example"),
    ]:
        if data.get(key):
            parts.extend(
                [
                    "## " + title,
                    "\n".join(
                        "    " + line
                        for line in json.dumps(
                            data[key], ensure_ascii=False, indent=2
                        ).splitlines()
                    ),
                ]
            )
    return "\n\n".join(parts)


def scope_target(client, iid, card):
    return document(
        client, iid, "scope-" + card["id"], "Delivery requirements", scope_body(card)
    )


def pinned(issue, target):
    return (
        "/"
        + issue["identifier"].split("-")[0]
        + "/issues/"
        + issue["identifier"]
        + "#document-"
        + target["key"]
        + "&revision="
        + target["revisionId"]
    )


def external(label, url):
    if (
        not url
        or urlsplit(url).scheme != "https"
        or not urlsplit(url).hostname
        or any(c in url for c in "()<> \n")
    ):
        return ""
    return f"[{label}]({url})"


def report(client, issue, run):
    """Create once, including a link back to the scope and reviewed revision."""
    iid = issue["id"]
    candidate = run.get("candidate") or {}
    review = run.get("review") or {}
    result = run["result"]
    if (
        not review.get("approved")
        or not result.get("revision")
        or not (
            result["revision"] == review.get("revision") == candidate.get("revision")
        )
    ):
        raise PaperclipError("Delivery evidence refers to different revisions.")
    lines = [
        external("Open prototype", result.get("preview_url")),
        external("Developer · GitHub", candidate.get("pr_url")),
    ]
    for card in run["decisions"]:
        if card["kind"] == "scope" and card.get("answer") == "approve":
            target = scope_target(client, iid, card)
            lines.append("[Approved requirements](" + pinned(issue, target) + ")")
    lines.extend(
        [
            "## Technical review",
            review.get("evidence"),
            "## PM acceptance",
            result.get("observed"),
            "## Limitations",
            result.get("limitations"),
            "Revision `" + result["revision"] + "`",
            "Estimated model spend $" + str(run["budget"]["estimated_usd"]),
        ]
    )
    body = "\n\n".join(str(line) for line in lines if line)
    target = document(client, iid, "delivery-" + run["id"], "Delivery and review", body)
    return " · ".join(
        [l for l in lines[:2] if l]
        + ["[Review and requirements](" + pinned(issue, target) + ")"]
    )
