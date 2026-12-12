"""Execute a founder-approved, data-only user journey from a clean session."""

import html.parser
import http.server
import mimetypes
import os
import posixpath
import re
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from contextlib import ExitStack, contextmanager

from .workers import NoRedirect, WorkerError


def recipe(scope):
    ex = scope.get("example")
    if not isinstance(ex, dict) or not all(
        isinstance(ex.get(k), str) and ex[k].strip()
        for k in ("given", "when", "then", "reference", "expected")
    ):
        raise WorkerError(
            "The agreed example needs initial state, action, expected result and an independent reference."
        )
    if ex.get("trigger") not in {"open", "click"} or ex.get("observe") not in {"text", "value", "download"}:
        raise WorkerError("This product example has no supported observable action.")
    if ex["trigger"] == "click" and not ex.get("control"):
        raise WorkerError("The example must name the control the user activates.")
    if ex["observe"] == "value" and not ex.get("target"):
        raise WorkerError("The example must identify the value under observation.")
    setup = ex.get("setup")
    if (
        not isinstance(setup, list)
        or len(setup) > 8
        or any(
            not isinstance(s, dict)
            or s.get("action") not in {"fill", "upload", "select"}
            or not s.get("target")
            or not isinstance(s.get("value"), str)
            for s in setup
        )
    ):
        raise WorkerError("The example's setup steps cannot be exercised safely.")
    if ex["observe"] == "download" and ex["trigger"] != "click":
        raise WorkerError("A download requires a user action.")
    if len(ex["expected"].encode()) > 5000:
        raise WorkerError("The independent reference exceeds the bounded example size.")
    return ex


def clean_path(path):
    parsed = urllib.parse.urlsplit(path)
    clean = urllib.parse.unquote(parsed.path)
    parts = clean.strip("/").split("/")
    if parsed.scheme or parsed.netloc or "\\" in clean or any(p in (".", "..") for p in parts):
        raise WorkerError("The example requested a resource outside this product.")
    return posixpath.normpath("/" + clean.lstrip("/"))


class Assets:
    """Read only text served by the bound project, locally or at its pinned deployment."""

    def __init__(self, snapshot, url=None):
        self.files = snapshot["files"]
        self.revision = snapshot["revision"]
        self.url = url
        if url:
            u = urllib.parse.urlsplit(url)
            if (
                u.scheme != "https"
                or not u.hostname
                or not u.hostname.endswith(".vercel.app")
                or u.port not in (443, None)
                or u.username
                or u.password
                or u.query
                or u.fragment
                or u.path not in ("", "/")
            ):
                raise WorkerError("The deployment URL is not a supported pinned Vercel origin.")

    def get(self, path):
        path = clean_path(path)
        if path == "/":
            path = "/index.html"
        if not self.url:
            text = self.files.get("public" + path)
            return (
                (404, "text/plain", "")
                if text is None
                else (200, mimetypes.guess_type(path)[0] or "text/plain", text)
            )
        req = urllib.request.Request(
            self.url.rstrip("/") + urllib.parse.quote(path, safe="/-._"),
            headers={"Accept": "*/*", "User-Agent": "Darkroom-Acceptance/1"},
        )
        try:
            with urllib.request.build_opener(NoRedirect).open(req, timeout=12) as r:
                data = r.read(256_001)
                if len(data) > 256_000:
                    raise WorkerError("Preview artifact exceeds the bounded verification size.")
                return r.status, r.headers.get_content_type(), data.decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            if exc.code in (404, 410):
                return exc.code, "text/plain", ""
            raise WorkerError(f"Preview HTTP {exc.code} while checking {path}.") from None
        except OSError:
            raise WorkerError("Pinned preview could not be reached.", "retryable", 10) from None


class Links(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.active = None
        self.dynamic = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if (
            tag
            in {
                "script",
                "base",
                "iframe",
                "object",
                "style",
                "link",
                "dialog",
                "details",
                "template",
                "noscript",
            }
            or "style" in attrs
            or "hidden" in attrs
            or "inert" in attrs
            or attrs.get("aria-hidden") == "true"
            or any(key.startswith("on") for key in attrs)
        ):
            self.dynamic = True
        if tag == "a":
            self.active = {
                "href": attrs.get("href"),
                "id": attrs.get("id"),
                "name": attrs.get("aria-label"),
                "text": "",
                "download": attrs.get("download") or "",
                "has_download": "download" in attrs,
                "hidden": "hidden" in attrs or attrs.get("aria-hidden") == "true",
            }
            self.links.append(self.active)

    def handle_endtag(self, tag):
        if tag == "a":
            self.active = None

    def handle_data(self, data):
        if self.active is not None:
            self.active["text"] += data


def result(passed, method, actual, expected):
    return {
        "passed": bool(passed),
        "method": method,
        "actual": str(actual)[:1200],
        "expected": str(expected)[:1200],
    }


def static_download(ex, assets):
    """Exercise an ordinary HTML link and the exact response contents, as an HTTP client."""
    if ex["observe"] != "download" or ex["setup"]:
        return None
    status, _, document = assets.get("/")
    if status != 200:
        return result(False, "http-link", f"Home returned HTTP {status}", ex["expected"])
    page = Links()
    page.feed(document)
    if page.dynamic:
        return None
    control = ex["control"]
    links = [
        a
        for a in page.links
        if not a["hidden"]
        and (("#" + (a["id"] or "")) == control or " ".join((a["name"] or a["text"]).split()) == control)
    ]
    if len(links) != 1:
        return result(False, "http-link", f"Matching links: {len(links)}", ex["expected"])
    path = links[0]["href"] or ""
    if path.startswith(("blob:", "data:", "#")):
        return None
    if not links[0]["has_download"]:
        return None  # A browser decides whether the response downloads or opens inline.
    filename = links[0]["download"] or posixpath.basename(clean_path(path))
    if ex.get("target") and ex["target"] != filename:
        return result(False, "http-link", "Downloaded filename: " + filename, ex["target"])
    status, _, body = assets.get(path)
    return result(
        status == 200 and body == ex["expected"],
        "http-link",
        body if status == 200 else f"Download returned HTTP {status}",
        ex["expected"],
    )


def locator(page, name, button=False):
    if re.fullmatch(r"#[a-zA-Z_][a-zA-Z0-9_-]*", name):
        return page.locator(name)
    if button:
        return page.get_by_role("button", name=name, exact=True).or_(
            page.get_by_role("link", name=name, exact=True)
        )
    return page.get_by_label(name, exact=True)


BROWSER_CSP = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-src 'none'; form-action 'none'; object-src 'none'; base-uri 'none'; worker-src 'none'"


@contextmanager
def download_origin(assets):
    """Chromium can fetch a download outside Playwright's page interception.

    Serve only the in-memory public snapshot on an ephemeral loopback port.
    The production browser runs inside gVisor with networking disabled.
    """
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.headers.get("Host") != self.server.expected_host:
                return self.send_error(403)
            try:
                status, mime, text = assets.get(urllib.parse.urlsplit(self.path).path)
            except (WorkerError, ValueError):
                return self.send_error(400)
            body = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Security-Policy", BROWSER_CSP)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.expected_host = f"127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            yield "http://" + server.expected_host
        finally:
            server.shutdown()
            thread.join()


def browser_checks(ex, assets, *, isolated_container=False):
    try:
        from playwright.sync_api import Error, sync_playwright
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
    except ImportError:
        raise WorkerError(
            "Install Playwright and a sandbox-capable Chromium on this worker for this journey."
        ) from None

    with tempfile.TemporaryDirectory(prefix="darkroom-browser-") as tmp, sync_playwright() as p, ExitStack() as stack:
        env = {"HOME": tmp, "TMPDIR": tmp, "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
        try:
            browser = p.chromium.launch(
                executable_path=os.getenv("DARKROOM_CHROMIUM") or None,
                chromium_sandbox=not isolated_container,
                env=env,
                timeout=25_000,
            )
        except Error:
            raise WorkerError(
                "This worker needs a sandbox-capable Chromium installation to exercise the agreed browser action."
            ) from None
        try:
            context = browser.new_context(
                service_workers="block", accept_downloads=ex["observe"] == "download"
            )
            failures = []
            origin = assets.url.rstrip("/") if assets.url else "https://product.test"

            loopback = ex["observe"] == "download" and not assets.url
            if loopback:
                origin = stack.enter_context(download_origin(assets))

            def route(r):
                u = urllib.parse.urlsplit(r.request.url)
                if r.request.method != "GET" or u.scheme + "://" + u.netloc != origin:
                    r.abort()
                    return
                if loopback:
                    return r.continue_()
                try:
                    status, content_type, text = assets.get(u.path)
                    r.fulfill(
                        status=status,
                        content_type=content_type,
                        body=text,
                        headers={"Content-Security-Policy": BROWSER_CSP},
                    )
                except WorkerError as exc:
                    failures.append(exc)
                    r.abort()

            context.route("**/*", route)
            # A static product has no WebSocket dependency; prevent direct connections.
            context.route_web_socket("**/*", lambda ws: ws.close())
            page = context.new_page()
            page.set_default_timeout(3500)
            try:
                page.goto(origin + "/", wait_until="domcontentloaded", timeout=10_000)
                for step in ex["setup"]:
                    node = locator(page, step["target"])
                    if step["action"] == "fill":
                        node.fill(step["value"])
                    elif step["action"] == "select":
                        node.select_option(label=step["value"])
                    else:
                        node.set_input_files(
                            {
                                "name": "example.txt",
                                "mimeType": "text/plain",
                                "buffer": step["value"].encode(),
                            }
                        )
                if ex["observe"] == "download":
                    with page.expect_download() as wait:
                        locator(page, ex["control"], button=True).click()
                    filepath = wait.value.path()
                    with open(filepath, "rb") as f:
                        data = f.read(256_001)
                    if len(data) > 256_000:
                        raise WorkerError("Download exceeds the acceptance size bound.")
                    actual = data.decode("utf-8", errors="replace")
                    passed = actual == ex["expected"]
                    if ex.get("target") and wait.value.suggested_filename != ex["target"]:
                        return result(
                            False,
                            "isolated-browser",
                            "Downloaded filename: " + wait.value.suggested_filename,
                            ex["target"],
                        )
                else:
                    if ex["trigger"] == "click":
                        locator(page, ex["control"], button=True).click()
                    if ex["observe"] == "value":
                        actual = locator(page, ex["target"]).input_value()
                        passed = actual == ex["expected"]
                    else:
                        node = locator(page, ex["target"]) if ex["target"] else page.locator("body")
                        # Normal Playwright assertions wait for asynchronously updated text.
                        from playwright.sync_api import expect

                        try:
                            expect(node).to_contain_text(ex["expected"], use_inner_text=True, timeout=3000)
                        except AssertionError:
                            pass
                        actual = node.inner_text()
                        passed = ex["expected"] in actual
                observation = result(passed, "isolated-browser", actual, ex["expected"])
            except PlaywrightTimeout:
                observation = result(
                    False,
                    "isolated-browser",
                    "The expected control or result did not appear.",
                    ex["expected"],
                )
            except Error:
                observation = result(
                    False,
                    "isolated-browser",
                    "The specified user action could not be completed.",
                    ex["expected"],
                )
            if failures:
                raise failures[0]
            return observation
        finally:
            browser.close()


def exercise(scope, snapshot, deployment=None):
    ex = recipe(scope)
    if deployment and (
        deployment.get("revision") != snapshot["revision"]
        or deployment.get("status") not in ("ready", "verified", "READY")
    ):
        raise WorkerError("The deployment and Git revision have different identity or readiness.")
    assets = Assets(snapshot, deployment.get("url") if deployment else None)
    checked = static_download(ex, assets)
    if checked is None:
        if image := os.environ.get("DARKROOM_BROWSER_IMAGE"):
            from .browser_box import isolated_checks

            checked = isolated_checks(ex, assets, image)
        elif os.environ.get("DARKROOM_REQUIRE_ISOLATED_BROWSER") == "1":
            raise WorkerError("This worker has no verified isolated browser for the agreed dynamic journey.")
        else:
            checked = browser_checks(ex, assets)
    return {**checked, "revision": snapshot["revision"], "url": assets.url}
