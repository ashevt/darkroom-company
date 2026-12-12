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


def report(client, issue, run, *, video=None):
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
    if video:
        lines.append("[Watch demo](" + video + ") · Recorded on the reviewed build")
    links = list(lines)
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
    headline = (
        "Your prototype is ready. " if review.get("workspace") == "studio" else ""
    )
    return headline + " · ".join(
        [link for link in links if link]
        + ["[Review and requirements](" + pinned(issue, target) + ")"]
    )


def demo_link(db, client, issue, run, company, project):
    """A recording supplements the independent check. It is never the verdict."""
    import logging
    from uuid import UUID

    from .provision import Provisioner, ProvisionError
    from .studio import record_demo

    if run["review"].get("workspace") != "studio":
        return None
    revision = run["result"]["revision"]
    if not revision == run["candidate"]["revision"] == run["review"]["revision"]:
        return None
    try:
        iid = issue["id"]
        files = client._request("GET", f"issues/{iid}/attachments")
        item = next(
            (
                f
                for f in files
                if f.get("originalFilename") == "demo-" + revision + ".webm"
                and f.get("createdByUserId") == client.identity()["userId"]
            ),
            None,
        )
        if not item:
            snapshot = Provisioner(db).snapshot(company, project, revision)
            if snapshot["revision"] != revision:
                return None
            data = record_demo(snapshot, run["result"]["accepted_scope"]["example"])
            if not data:
                return None
            item = client.attach_demo(issue["companyId"], iid, revision, data)
        if item["issueId"] == iid and item["contentType"] == "video/webm":
            return "/api/attachments/" + str(UUID(item["id"])) + "/content"
    except (
        PaperclipError,
        ProvisionError,
        KeyError,
        ValueError,
        TypeError,
        OSError,
    ) as exc:
        logging.getLogger(__name__).warning(
            "Optional recording unavailable: %s", type(exc).__name__
        )
    return None
