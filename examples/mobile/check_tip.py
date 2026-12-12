"""TIP-1. Run reviewed static HTML offline. Use the browser box for new model output."""

import hashlib
import json
import os
import sys
from playwright.sync_api import sync_playwright

html = sys.stdin.buffer.read()
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("DARKROOM_CHROMIUM") or None)
    for width in (320, 390, 430):
        page = browser.new_page(
            viewport={"width": width, "height": 844},
            is_mobile=True,
            has_touch=True,
            offline=True,
            service_workers="block",
        )
        page.set_default_timeout(3000)
        page.route("**/*", lambda route: route.abort())
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_content(html.decode())
        field = page.locator("#subtotal")
        total = page.locator("#total")
        error = page.locator("#error")

        def visible():
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")

        visible()
        assert total.inner_text().strip() == "$14.38"
        assert page.get_by_role("textbox", name="Bill amount (USD)").count() == 1
        assert field.bounding_box()["height"] >= 44
        page.keyboard.press("Tab")
        assert field.evaluate(
            "el=>el===document.activeElement && getComputedStyle(el.parentElement).outlineStyle!='none'"
        )
        page.keyboard.press("Tab")
        assert page.locator("#tip15").evaluate(
            "el=>el===document.activeElement && getComputedStyle(el.nextElementSibling).outlineStyle!='none'"
        )
        page.keyboard.press("ArrowRight")
        assert total.inner_text().strip() == "$15.00"
        page.keyboard.press("ArrowLeft")
        for tip, value in [(20, "$15.00"), (0, "$12.50"), (15, "$14.38")]:
            option = page.locator("#tip" + str(tip))
            target = option.locator("..")
            assert (
                page.get_by_role("radio", name=str(tip) + "%", exact=True).count() == 1
            )
            assert min(target.bounding_box()[k] for k in ("height", "width")) >= 44
            target.tap()
            assert total.inner_text().strip() == value
            visible()
        for raw in ["0", "-1", "1.999", ""]:
            field.fill(raw)
            assert error.is_visible() and error.inner_text().strip()
            assert "$14.38" not in total.inner_text()
            visible()
        field.fill("1.10")
        assert total.inner_text().strip() == "$1.27"
        assert not error.is_visible() or not error.inner_text().strip()
        assert not errors
        page.close()
    browser.close()
print(
    json.dumps(
        dict(
            sha256=hashlib.sha256(html).hexdigest(),
            passed=True,
            summary="320, 390 and 430 px. $12.50 at default 15% = $14.38, tapped 20%, 0%, 15%. Rejected zero, negative, fractional cent and blank. Corrected $1.10 at 15% = $1.27. Labels, 44px touch targets, focus outlines and arrow keys passed. No horizontal overflow or JS errors.",
        )
    )
)
