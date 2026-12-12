"""Check both entry points with synthetic auth config and a loopback HTTP server."""

import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class Serve(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def check(browser, directory):
    with ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(Serve, directory=str(directory))
    ) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        origin = "http://127.0.0.1:" + str(server.server_port)
        try:
            for width in (360, 390, 768, 1280):
                page = browser.new_page(viewport={"width": width, "height": 844})
                page.set_default_timeout(5000)
                errors = []
                page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))

                def route(req):
                    if req.request.url == origin + "/.well-known/darkroom-product.json":
                        return req.fulfill(
                            json={
                                "url": "https://example.supabase.co",
                                "publishableKey": "test",
                            }
                        )
                    if req.request.url.startswith(
                        "https://example.supabase.co/auth/v1/authorize?"
                    ):
                        return req.fulfill(status=200, body="OAuth provider stub")
                    if req.request.url.startswith(origin + "/"):
                        return req.continue_()
                    return req.abort()

                page.route("**/*", route)
                page.goto(origin + "/")
                link = page.get_by_role("link", name="Open documents")
                expect(link).to_be_visible()
                assert link.bounding_box()["height"] >= 44
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
                if os.getenv("SCREENSHOTS"):
                    page.screenshot(
                        path=f"{os.environ['SCREENSHOTS']}/{directory.name}-{width}.png"
                    )
                page.keyboard.press("Tab")
                expect(link).to_be_focused()
                page.keyboard.press("Enter")
                page.wait_for_url(origin + "/account/")
                expect(
                    page.get_by_role("button", name="Sign in with Google")
                ).to_be_visible()
                expect(page.locator("#signed")).to_be_hidden()
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
                with page.expect_request(
                    lambda r: r.url.startswith(
                        "https://example.supabase.co/auth/v1/authorize?"
                    )
                ) as auth:
                    page.get_by_role("button", name="Sign in with Google").click()
                params = parse_qs(urlsplit(auth.value.url).query)
                assert params["provider"] == ["google"]
                assert params["redirect_to"] == [origin + "/account/"]
                assert (
                    params["code_challenge_method"] == ["s256"]
                    and params["code_challenge"]
                )
                assert not errors, errors
                print(directory.name, width, "pass")
                page.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("DARKROOM_CHROMIUM"))
        for folder in (ROOT.parent / "product" / "public", ROOT / "out"):
            check(browser, folder)
        browser.close()
