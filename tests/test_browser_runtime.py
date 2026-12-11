"""Opt-in acceptance check for a configured, sandboxed Chromium worker. No model calls."""

import os
import unittest

from factory.exercise import exercise


@unittest.skipUnless(
    os.environ.get("DARKROOM_BROWSER_IMAGE") or os.environ.get("DARKROOM_CHROMIUM"),
    "Configure the sandboxed Chromium worker to exercise JavaScript",
)
class DynamicBrowser(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
