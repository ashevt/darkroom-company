"""Paperclip-native screenshots and usage. Never derive spend from a model answer."""

import hashlib
import re
from decimal import Decimal, InvalidOperation
from uuid import UUID

from .paperclip import PaperclipError
from .preview import screenshot
from .workers import PRICES, WorkerError, cost


def money(value):
    return f"${value:.6f}"


def usage_line(usage):
    if not usage:
        return "Usage unavailable"
    fresh, cached, output = (
        usage.get(k) for k in ("inputTokens", "cachedInputTokens", "outputTokens")
    )
    valid = all(type(x) is int and x >= 0 for x in (fresh, cached, output))
    if (
        valid
        and usage.get("rawInputIncludesCached") is True
        and type(usage.get("rawInputTokens")) is int
    ):
        fresh = usage["rawInputTokens"] - cached
        valid = fresh >= 0
    billing = usage.get("billingType")
    paid = usage.get("costUsdExact")
    if paid is None:
        paid = usage.get("costUsd")
    parts = [
        f"**{fresh + cached + output:,} tokens** ({fresh:,} fresh input · {cached:,} cached · {output:,} output)"
        if valid
        else "Token counts unavailable"
    ]
    if billing == "subscription_included":
        parts.append("Included in subscription · $0.00 extra")
    elif paid is not None and usage.get("costStatus") not in ("unknown", "unpriced"):
        try:
            amount = Decimal(str(paid))
            if amount.is_finite() and 0 <= amount < 10**9:
                parts.append(
                    (
                        "Estimated "
                        if usage.get("costStatus") == "estimated"
                        else "Reported "
                    )
                    + money(amount)
                )
        except InvalidOperation:
            pass
    model = usage.get("model")
    if (
        valid
        and model in PRICES
        and (billing == "subscription_included" or len(parts) == 1)
    ):
        rate = cost(model, fresh + cached, cached, output)
        parts.append("API equivalent (estimate) " + money(rate))
    if len(parts) == 1:
        parts.append("Cost unavailable")
    return " · ".join(parts)


def ledger_line(db, company, project, key):
    rows = db.execute(
        """SELECT state,input_tokens,cached_tokens,output_tokens,estimate FROM dr_calls
        WHERE company=? AND project=? AND run_id=? AND state!='released'""",
        (company, project, key),
    ).fetchall()
    if not rows:
        return ""
    if any(r[0] != "settled" or None in r[1:] for r in rows):
        return "Usage pending reconciliation"
    total, cached, output, micros = map(sum, zip(*(r[1:] for r in rows), strict=True))
    return usage_line(
        dict(
            inputTokens=total - cached,
            cachedInputTokens=cached,
            outputTokens=output,
            costUsdExact=Decimal(micros) / 1000000,
            costStatus="estimated",
        )
    )


def mock(text):
    match = re.search(
        r"^[ \t]*```html[ \t]*\r?\n(.+?)^[ \t]*```[ \t]*\r?$",
        text,
        re.MULTILINE | re.DOTALL | re.IGNORECASE,
    )
    if match and re.match(r"\s*(?:<!doctype html|<html\b)", match[1], re.IGNORECASE):
        return match[1].strip()
    return None


def image(client, issue, html, render=screenshot):
    cid, iid = issue["companyId"], issue["id"]
    name = (
        "preview-" + hashlib.sha256(b"phone-v1\0" + html.encode()).hexdigest() + ".png"
    )
    owner = client.identity()["userId"]
    items = client._request("GET", f"issues/{iid}/attachments")
    item = next(
        (
            x
            for x in items
            if x.get("originalFilename") == name and x.get("createdByUserId") == owner
        ),
        None,
    )
    if not item:
        item = client.attach_preview(cid, iid, name, render(html))
    if (
        item["companyId"] != cid
        or item["issueId"] != iid
        or item["contentType"] != "image/png"
        or item.get("originalFilename") != name
        or item.get("createdByUserId") != owner
    ):
        raise PaperclipError("Preview registration mismatch")
    return f"![Mobile preview · 390 × 844](/api/attachments/{UUID(item['id'])}/content)"


def present(client, issue, answer, usage, *, render=screenshot):
    html = mock(answer)
    if not html:
        return "\n\n".join(x for x in (answer, usage) if x)
    try:
        top = image(client, issue, html, render)
    except (PaperclipError, WorkerError):
        top = "Preview unavailable · source retained below"
    return "\n\n".join(x for x in (top, usage, answer) if x)


def delivery_image(db, client, issue, run, company, project):
    """Use public bytes from exactly the reviewed revision, never visit a supplied URL."""
    import json

    from .provision import Provisioner, ProvisionError
    from .workers import editable_asset

    if run["review"].get("workspace") != "studio":
        return None
    revision = run["result"]["revision"]
    if not revision == run["candidate"]["revision"] == run["review"]["revision"]:
        raise PaperclipError("Unreviewed preview")
    try:
        snapshot = Provisioner(db).snapshot(company, project, revision)
        if snapshot["revision"] != revision:
            return None
        files = {k: v for k, v in snapshot["files"].items() if editable_asset(k)}
        if not files.get("public/index.html"):
            return None
        return image(
            client, issue, json.dumps(files, sort_keys=True, ensure_ascii=False)
        )
    except (WorkerError, PaperclipError, ProvisionError, OSError, ValueError):
        return "Preview unavailable · open the reviewed prototype"
