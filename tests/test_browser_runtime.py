"""Opt-in acceptance check for a configured, sandboxed Chromium worker. No model calls."""

import os
import unittest

from factory.exercise import exercise


@unittest.skipUnless(
    os.environ.get("DARKROOM_BROWSER_IMAGE") or os.environ.get("DARKROOM_CHROMIUM"),
    "Configure the sandboxed Chromium worker to exercise JavaScript",
)
class DynamicBrowser(unittest.TestCase):
    def test_download_on_a_fresh_styled_product(self):
        from factory.provision import Provisioner

        example = {
            "given": "A new product.",
            "when": "Download the CSV.",
            "then": "The CSV contains 350.",
            "reference": "Founder supplied 350.",
            "setup": [],
            "trigger": "click",
            "control": "Download CSV",
            "observe": "download",
            "target": "amount.csv",
            "expected": "amount\n350",
        }
        files = Provisioner._template()
        for added in (False, True):
            if added:
                files["public/index.html"] = files["public/index.html"].replace(
                    "</main>", '<a href="amount.csv" download>Download CSV</a></main>'
                )
                files["public/amount.csv"] = "amount\n350"
            seen = exercise({"example": example}, {"revision": f"styled-{added}", "files": files})
            self.assertEqual(seen["passed"], added, seen)
            self.assertIn(seen["method"], ("isolated-browser", "gvisor-chromium"))

    def test_quantity_is_recalculated_after_click(self):
        example = {
            "given": "A fresh browser displays the receipt editor.",
            "when": "Enter seven and calculate.",
            "then": "The receipt shows twenty-one.",
            "reference": "Founder fixture: seven units at three each.",
            "setup": [{"action": "fill", "target": "Quantity", "value": "7"}],
            "trigger": "click",
            "control": "Calculate",
            "observe": "text",
            "target": "#total",
            "expected": "21",
        }
        page = (
            '<label>Quantity<input id="q"></label><button id="calc">Calculate</button>'
            '<output id="total">0</output><script src="app.js"></script>'
        )
        correct = 'document.querySelector("#calc").onclick=()=>{document.querySelector("#total").textContent=Number(document.querySelector("#q").value)*3};'
        for script, expected in [("void 0;", False), (correct, True)]:
            with self.subTest(expected=expected):
                snap = {
                    "revision": "synthetic-" + str(expected),
                    "files": {"public/index.html": page, "public/app.js": script},
                }
                seen = exercise({"example": example}, snap)
                self.assertEqual(seen["passed"], expected, seen)


class BrowserBroker(unittest.TestCase):
    def test_only_the_host_image_and_a_bounded_payload_can_run(self):
        from io import BytesIO
        from unittest.mock import patch

        from factory import browser_box

        image = "sha256:" + "a" * 64
        header = image.encode() + b"\n"
        with patch.object(browser_box, "run_container") as run:
            for request in (b"another-image\n{}", header, header + b"x" * 2_000_001):
                with self.assertRaises(ValueError):
                    browser_box.broker(BytesIO(request), image)
            run.assert_not_called()
            run.return_value = b'{"method":"isolated-browser","passed":true,"expected":"ok","actual":"ok"}'
            self.assertEqual(browser_box.broker(BytesIO(header + b"{}"), image), run.return_value)
            run.assert_called_once_with(image, b"{}")


class RuntimeReceipt(unittest.TestCase):
    def test_receipt_binds_host_and_image_and_a_failed_repeat_replaces_it(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from factory import browser_preflight

        first_image = "sha256:" + "a" * 64
        another = "sha256:" + "b" * 64
        fake = [
            {"method": "gvisor-chromium", "passed": False, "actual": "0"},
            {"method": "gvisor-chromium", "passed": True, "actual": "21"},
        ]
        with (
            TemporaryDirectory() as root,
            patch.dict(os.environ, DARKROOM_DATA=root, DARKROOM_BROWSER_IMAGE=first_image),
        ):
            with patch.object(browser_preflight, "exercise", side_effect=fake):
                self.assertEqual(browser_preflight.verify()["status"], "verified")
            with patch.dict(os.environ, DARKROOM_BROWSER_IMAGE=another):
                self.assertEqual(browser_preflight.status()["status"], "unverified")
            with patch.object(browser_preflight, "host_key", return_value="rebooted"):
                self.assertEqual(browser_preflight.status()["status"], "unverified")
            with patch.object(browser_preflight, "exercise", side_effect=RuntimeError("unavailable")):
                with self.assertRaisesRegex(RuntimeError, "unavailable"):
                    browser_preflight.verify()
            self.assertEqual(browser_preflight.status()["status"], "failed")


if __name__ == "__main__":
    unittest.main()
