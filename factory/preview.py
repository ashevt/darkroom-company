"""One phone screenshot. The fixed program runs inside the existing browser box only."""

import os
import socket

from .workers import WorkerError

PROGRAM = """
import os,sys,json,mimetypes,urllib.parse
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("DARKROOM_CHROMIUM") or None)
    page = browser.new_page(viewport=dict(width=390,height=844),is_mobile=True,
                            has_touch=True,offline=True,service_workers="block")
    page.set_default_timeout(8000)
    payload=sys.stdin.buffer.read()
    if payload.startswith(b"{"):
        files=json.loads(payload)
        def respond(route):
            url=urllib.parse.urlsplit(route.request.url)
            name="public"+(url.path if url.path!="/" else "/index.html")
            if url.scheme!="https" or url.netloc!="preview.invalid" or name not in files:
                return route.abort()
            route.fulfill(body=files[name],content_type=mimetypes.guess_type(name)[0] or "text/plain")
        page.route("**/*",respond)
        page.goto("https://preview.invalid/",wait_until="load")
    else:
        page.route("**/*",lambda r:r.abort())
        page.set_content(payload.decode(),wait_until="load")
    page.wait_for_timeout(350)
    data = page.screenshot(animations="disabled",timeout=8000)
    browser.close()
    sys.stdout.buffer.write(data)
"""
PREFIX = b"mobile-png-v1\n"
MAX_SOURCE = 512000
MAX_BYTES = 1500000


def checked(data):
    header = bytes.fromhex("89504e470d0a1a0a0000000d49484452000001860000034c")
    if (
        not data.startswith(header)
        or len(data) > MAX_BYTES
        or not data.endswith(bytes.fromhex("49454e44ae426082"))
    ):
        raise WorkerError("No valid 390 by 844 preview.")
    return data


def screenshot(html):
    raw = html.encode()
    if not raw or len(raw) > MAX_SOURCE:
        raise WorkerError("Expected one small inline prototype.")
    try:
        with socket.socket(socket.AF_UNIX) as channel:
            channel.settimeout(90)
            channel.connect("/run/darkroom-browser.sock")
            channel.sendall(
                os.environ["DARKROOM_BROWSER_IMAGE"].encode("ascii")
                + b"\n"
                + PREFIX
                + raw
            )
            channel.shutdown(socket.SHUT_WR)
            with channel.makefile("rb") as stream:
                return checked(stream.read(MAX_BYTES + 1))
    except (OSError, KeyError):
        raise WorkerError("Offline preview service unavailable.") from None
