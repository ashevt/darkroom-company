"""Stage only the reviewed HTML in a pre-bound project and verify the served bytes."""

import hashlib
import http.client
import re
import time

from .product_providers import Vercel


def preview(team, data, *, provider=None, namespace="prototype-"):
    provider = provider or Vercel()
    host = provider.project(team["company"], team["project"], existing_only=True)
    digest = hashlib.sha256(data).hexdigest()
    # Preserve the existing provider key namespace across exercises and upgrades.
    key = namespace + digest
    live = provider.live_production(host)["deployment_id"]
    dep = provider.find_deployment(host, key, "preview")
    if not dep:
        live = provider.prepare_preview(host)
        dep = provider.create(
            host, {"public/index.html": data.decode()}, digest, key, target="preview"
        )
    for _ in range(35):
        dep = provider.deployment(dep["id"])
        if dep.get("readyState") in ("READY", "ERROR", "CANCELED"):
            break
        time.sleep(2)
    domain = dep["url"]
    if (
        provider.live_production(host)["deployment_id"] != live
        or dep["projectId"] != host["id"]
        or dep.get("meta", {}).get("darkroomRevision") != digest
        or dep.get("meta", {}).get("darkroomOperation") != key
        or dep.get("target") not in (None, "preview", "staging")
        or dep.get("readyState") != "READY"
        or not re.fullmatch(r"[a-z0-9-]+\.vercel\.app", domain)
    ):
        raise RuntimeError("Check staging target")
    url = "https://" + domain
    if provider.probe(url, digest) != "ready":
        raise RuntimeError("Check deployment revision")
    conn = http.client.HTTPSConnection(domain, timeout=12)
    try:
        conn.request("GET", "/")
        res = conn.getresponse()
        if res.status != 200 or res.read(len(data) + 1) != data:
            raise RuntimeError("Preview bytes changed")
    finally:
        conn.close()
    return url
