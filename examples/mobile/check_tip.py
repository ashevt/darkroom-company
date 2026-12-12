"""Run reviewed static HTML offline. Use the browser box for new model output."""

import hashlib
import json
import os
import sys

from playwright.sync_api import sync_playwright

if not __debug__:
    sys.exit("Enable assertions to check a mobile example.")

breakdown = "--breakdown" in sys.argv
tip18 = breakdown or "--tip18" in sys.argv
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
        page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
        page.set_content(html.decode())
        field = page.locator("#subtotal")
        total = page.locator("#total")
        error = page.locator("#error")

        def visible(page=page):
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")

        def split(expected, page=page):
            if not breakdown:
                return
            amount = page.locator("#tip-amount")
            assert amount.inner_text().strip() == expected
            assert amount.evaluate(
                "el=>el.getBoundingClientRect().bottom <= document.querySelector('#total').getBoundingClientRect().top"
            )
            assert (
                page.get_by_role("status", name="Tip amount", exact=True).count() == 1
            )

        visible()
        split("$1.88")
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
        if tip18:
            assert total.inner_text().strip() == "$14.75"
            assert page.locator("#tip18").is_checked()
            page.keyboard.press("ArrowRight")
        assert total.inner_text().strip() == "$15.00"
        page.keyboard.press("ArrowLeft")
        for tip, value, amount in [
            (20, "$15.00", "$2.50"),
            (0, "$12.50", "$0.00"),
            (15, "$14.38", "$1.88"),
        ]:
            option = page.locator("#tip" + str(tip))
            target = option.locator("..")
            assert (
                page.get_by_role("radio", name=str(tip) + "%", exact=True).count() == 1
            )
            assert min(target.bounding_box()[k] for k in ("height", "width")) >= 44
            target.tap()
            split(amount)
            assert total.inner_text().strip() == value
            visible()
        if tip18:
            chip = page.get_by_role("radio", name="18%", exact=True).locator("..")
            assert min(chip.bounding_box()[k] for k in ("height", "width")) >= 44
            chip.tap()
            split("$2.25")
            assert total.inner_text().strip() == "$14.75"
            field.fill("0.25")
            split("$0.05")
            assert total.inner_text().strip() == "$0.30"
            page.locator("#tip15").locator("..").tap()
            visible()
        for raw in ["0", "-1", "1.999", ""]:
            field.fill(raw)
            assert error.is_visible() and error.inner_text().strip()
            assert "$14.38" not in total.inner_text()
            if breakdown:
                assert not total.inner_text().strip()
                assert not page.locator("#tip-amount").inner_text().strip()
            visible()
        field.fill("1.10")
        split("$0.17")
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
            summary=(
                "Separate tip $1.88 at 15%, $0.05 on $0.25 at 18%, zero tip, accessible label and stale amounts checked. "
                if breakdown
                else ""
            )
            + (
                "18% via keyboard and touch, $12.50 gives $14.75 and $0.25 gives $0.30. "
                if tip18
                else ""
            )
            + "320, 390 and 430 px. $12.50 at default 15% = $14.38, tapped 20%, 0%, 15%. Rejected zero, negative, fractional cent and blank. Corrected $1.10 at 15% = $1.27. Labels, 44px touch targets, focus outlines and arrow keys passed. No horizontal overflow or JS errors.",
        )
    )
)
