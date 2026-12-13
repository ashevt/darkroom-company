"""Test an isolated Fieldbook build with real Supabase email sessions and a Google redirect."""

import json
import re
import secrets
import shutil
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from probe import local_client, signup

ORIGIN = "http://127.0.0.1:3180/"


def check_redirect(page, client):
    # Inspect the response at the local Auth boundary, before the external redirect.
    url = str(client.base_url).rstrip("/") + "/auth/v1/authorize"
    page.route(
        url + "*", lambda route: route.fulfill(status=200, body="Stopped at OAuth")
    )
    page.goto(ORIGIN)
    with page.expect_request(url + "*") as nav:
        page.get_by_role("button", name="Continue with Google").click()
    params = parse_qs(urlsplit(nav.value.url).query)
    assert params["provider"] == ["google"]
    assert params["redirect_to"] == [ORIGIN]
    assert params["code_challenge_method"][0].lower() == "s256"
    response = client.get(nav.value.url)
    assert response.status_code == 302
    login = urlsplit(response.headers["location"])
    assert login.scheme == "https" and login.hostname == "accounts.google.com"
    assert parse_qs(login.query)["redirect_uri"][0].endswith("/auth/v1/callback")
    print("Supabase redirected to Google. Browser stopped before provider login.")


def verify(page, key, client):
    password = secrets.token_urlsafe(32)
    first, second = signup(client, password), signup(client)

    def sign_in(session):
        # Start from a real local Auth session. Do not fabricate an OAuth callback.
        page.evaluate(
            "([key,value]) => localStorage.setItem(key,value)",
            [key, json.dumps(session)],
        )
        page.reload()
        expect(page.get_by_role("heading", name="Private journal")).to_be_visible()

    def sign_out():
        page.get_by_role("button", name="Sign out").click()
        expect(page.get_by_role("heading", name="Guest journal")).to_be_visible()
        expect(page.get_by_text("Ridge", exact=True)).to_have_count(0)

    page.goto(ORIGIN)
    sign_in(first)
    page.locator('input[type="file"]').set_input_files(
        dict(
            name="trails.csv",
            mimeType="text/csv",
            buffer=b"name,km\nCedar Loop,2.5\nRidge,4\n",
        )
    )
    page.get_by_role("button", name="Import CSV", exact=True).click()
    total = page.locator(".summary .distance")
    expect(total).to_have_text("6.5 km")
    page.reload()
    expect(total).to_have_text("6.5 km")
    assert not page.evaluate("JSON.stringify(localStorage).includes('Cedar Loop')")
    sign_out()
    sign_in(second)
    expect(total).to_have_text("0 km")
    expect(page.get_by_text("Cedar Loop", exact=True)).to_have_count(0)
    sign_out()
    again = client.post(
        "/auth/v1/token?grant_type=password",
        json={"email": first["user"]["email"], "password": password},
    )
    again.raise_for_status()
    sign_in(again.json())
    expect(total).to_have_text("6.5 km")
    page.get_by_role("link", name=re.compile("Ridge")).click()
    page.get_by_role("button", name="Delete hike").click()
    page.get_by_role("dialog").get_by_role("button", name="Delete hike").click()
    expect(total).to_have_text("2.5 km")
    page.reload()
    expect(total).to_have_text("2.5 km")
    print(
        "A imported and reloaded 6.5 km. Guest and B saw no private data. A returned and saved 2.5 km."
    )


def main():
    if not __debug__:
        raise SystemExit("Enable Python assertions")
    with sync_playwright() as playwright, local_client() as client:
        browser = playwright.chromium.launch(executable_path=shutil.which("chromium"))
        check_redirect(browser.new_page(), client)
        key = f"sb-{client.base_url.host.split('.')[0]}-auth-token"
        verify(browser.new_page(), key, client)
        browser.close()


if __name__ == "__main__":
    main()
