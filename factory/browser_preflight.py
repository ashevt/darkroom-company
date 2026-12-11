"""Manual, credential-free browser capability verification for this worker installation."""

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

from . import db
from .exercise import exercise
from .workers import WorkerError


def host_key():
    return hashlib.sha256(Path("/proc/sys/kernel/random/boot_id").read_bytes()).hexdigest()


def receipt_path():
    return db.root() / "browser-verification.json"


def save(receipt):
    path = receipt_path()
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as temporary:
        try:
            if os.getenv("DARKROOM_SHARED_DATA") == "1":
                # The portal may read this capability receipt; only the supervisor writes it.
                os.fchmod(temporary.fileno(), 0o640)
            json.dump(receipt, temporary)
            temporary.flush()
            os.fsync(temporary.fileno())
            os.replace(temporary.name, path)
        finally:
            Path(temporary.name).unlink(missing_ok=True)


def status():
    image = os.getenv("DARKROOM_BROWSER_IMAGE")
    if not image:
        return {"status": "unconfigured"}
    result = {"image": image, "status": "unverified"}
    try:
        proof = json.loads(receipt_path().read_text())
        if proof["image"] != image or proof["boot_key"] != host_key():
            return result
        result["verified_at"] = proof["checked_at"]
        if proof["status"] == "verified" and proof["observed"] == ["0", "21"]:
            return {
                **result,
                "status": "verified",
                "method": "gvisor-chromium",
                "observed": proof["observed"],
            }
        return {
            **result,
            "status": proof["status"] if proof["status"] in {"checking", "failed"} else "unverified",
        }
    except (KeyError, TypeError, ValueError, OSError):
        return result


def verify():
    image = os.getenv("DARKROOM_BROWSER_IMAGE")
    if not image:
        raise WorkerError("Set DARKROOM_BROWSER_IMAGE to the digest to be checked.")
    proof = {"image": image, "boot_key": host_key(), "checked_at": int(time.time()), "status": "checking"}
    save(proof)
    example = {
        "given": "A receipt calculator is open.",
        "when": "Enter seven and click Calculate.",
        "then": "The total reads 21.",
        "reference": "Seven units at three each totals 21.",
        "setup": [{"action": "fill", "target": "Quantity", "value": "7"}],
        "trigger": "click",
        "control": "Calculate",
        "observe": "text",
        "target": "#total",
        "expected": "21",
    }
    html = (
        '<label>Quantity<input id="q"></label><button id="calc">Calculate</button>'
        '<output id="total">0</output><script src="app.js"></script>'
    )
    scripts = (
        ("void 0;", False, "0"),
        (
            'document.querySelector("#calc").onclick=()=>{document.querySelector("#total").textContent=Number(document.querySelector("#q").value)*3};',
            True,
            "21",
        ),
    )
    observed = []
    try:
        for script, passes, expected in scripts:
            snapshot = {
                "revision": hashlib.sha256(script.encode()).hexdigest(),
                "files": {"public/index.html": html, "public/app.js": script},
            }
            outcome = exercise({"example": example}, snapshot)
            if (
                outcome["method"] != "gvisor-chromium"
                or outcome["passed"] is not passes
                or outcome["actual"] != expected
            ):
                raise WorkerError(
                    "The isolated browser returned an unexpected observation for the fixed fixture."
                )
            observed.append(outcome["actual"])
    except Exception:
        save({**proof, "status": "failed", "observed": observed})
        raise
    save({**proof, "status": "verified", "observed": observed})
    return status()
