"""Replay the MOB-1 design in an offline, touch-enabled Chromium context."""
import shutil
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

source = Path(__file__).with_name("half-and-half.html")
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=shutil.which("chromium"))
    for width, height in [(320, 640), (390, 844), (430, 932)]:
        page = browser.new_page(viewport={"width": width, "height": height},
                                has_touch=True, is_mobile=True, offline=True)
        page.route("**/*", lambda route: route.abort())
        errors = []
        page.on("pageerror", lambda exc, errors=errors: errors.append(str(exc)))
        page.set_content(source.read_text())
        field = page.locator("#total")
        submit = page.get_by_role("button", name="Split")

        def inside(page=page, submit=submit):
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert submit.bounding_box()["height"] >= 44

        inside()
        submit.tap()
        assert page.locator("#alex").inner_text() == "$6.26"
        assert page.locator("#sam").inner_text() == "$6.25"
        inside()
        if len(sys.argv) == 2:
            page.screenshot(path=Path(sys.argv[1]) / f"half-{width}.png", full_page=True)
        for invalid in ("1.999", "0", "-1", ""):
            field.fill(invalid)
            submit.tap()
            assert field.get_attribute("aria-invalid") == "true"
            assert page.locator("#error").inner_text()
            assert field.input_value() == invalid
            inside()
        field.fill("4.00")
        submit.tap()
        assert [page.locator(key).inner_text() for key in ("#alex", "#sam")] == ["$2.00"] * 2
        page.get_by_role("button", name="Reset").tap()
        assert field.input_value() == "12.51" and not page.locator("#error").inner_text()
        assert not errors, errors
        print(width, "MOB-1 passed")
        page.close()
    browser.close()
