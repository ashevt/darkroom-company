"""Run one untrusted frontend journey in a credential-free gVisor container."""

import json
import os
import re
import socket
import subprocess
import sys
import uuid

from .exercise import Assets, browser_checks, recipe
from .workers import WorkerError, editable_asset


def isolated_checks(example, assets, image):
    # Operator-configured image digest. Requests and project files never choose a runtime/image.
    if not re.fullmatch(r"(?:[a-z0-9./:_-]+@)?sha256:[a-f0-9]{64}", image):
        raise WorkerError("Pin the isolated browser image by its SHA-256 digest.")
    files = {}
    byte_count = 0
    for name in sorted(assets.files):
        if not editable_asset(name):
            continue
        status, _, text = assets.get(
            "/" if name == "public/index.html" else name.removeprefix("public")
        )
        if status != 200:
            raise WorkerError("An asset for the agreed preview is unavailable: " + name)
        byte_count += len(text.encode())
        if byte_count > 512_000 or len(files) >= 48:
            raise WorkerError("The product exceeds the isolated browser's asset bound.")
        files[name] = text
    payload = json.dumps(
        {"example": example, "snapshot": {"revision": assets.revision, "files": files}}
    ).encode()
    if os.environ.get("DARKROOM_BROWSER_BROKER") == "1":
        try:
            with socket.socket(socket.AF_UNIX) as channel:
                channel.settimeout(95)
                channel.connect("/run/darkroom-browser.sock")
                channel.sendall(image.encode("ascii") + b"\n" + payload)
                channel.shutdown(socket.SHUT_WR)
                with channel.makefile("rb") as stream:
                    return validate_observation(stream.read(12001))
        except OSError:
            raise WorkerError("The isolated browser service is unavailable.") from None
    return validate_observation(run_container(image, payload))


def run_container(image, payload, *, preview=False, tip=False, breakdown=False):
    name = "darkroom-check-" + uuid.uuid4().hex
    args = [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "--name",
        name,
        "--runtime=runsc",
        "--network=none",
        "--read-only",
        "--user=1000:1000",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=200",
        "--memory=900m",
        "--memory-swap=900m",
        "--cpus=1.5",
        "--shm-size=192m",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,size=128m",
        "-i",
        image,
    ]
    if tip:
        # Only the operator CLI can select this tracked check. No command from the request.
        from pathlib import Path
        check = Path(__file__).resolve().parents[1] / "examples/mobile/check_tip.py"
        args[-1:] = ["--entrypoint", "python", image, "-c", check.read_text(), "--tip18"]
        if breakdown:
            args.append("--breakdown")
    elif preview:
        from .preview import PROGRAM
        args[-1:] = ["--entrypoint", "python", image, "-c", PROGRAM]
    client_env = {
        k: os.environ[k]
        for k in (
            "HOME",
            "PATH",
            "DOCKER_HOST",
            "DOCKER_CONFIG",
            "DOCKER_CONTEXT",
            "XDG_RUNTIME_DIR",
        )
        if k in os.environ
    }
    try:
        result = subprocess.run(
            args,
            input=payload,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=client_env,
            timeout=75,
            check=False,
        )
    except subprocess.TimeoutExpired:
        try:
            subprocess.run(
                ["docker", "rm", "-f", name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=client_env,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
        raise WorkerError("The isolated browser exceeded its time limit.") from None
    except OSError:
        raise WorkerError("The isolated browser runtime is unavailable.") from None
    if result.returncode:
        raise WorkerError("Isolated browser check failed.")
    return result.stdout


def validate_observation(raw):
    try:
        if len(raw) > 12_000:
            raise ValueError
        observation = json.loads(raw)
        if (
            set(observation) != {"method", "passed", "expected", "actual"}
            or type(observation["passed"]) is not bool
            or observation["method"] != "isolated-browser"
        ):
            raise ValueError
    except (ValueError, TypeError, KeyError):
        raise WorkerError(
            "The isolated browser did not return a valid user observation."
        ) from None
    return {**observation, "method": "gvisor-chromium"}


def runtime_status():
    from .browser_preflight import status

    return status()


def broker(stream, image):
    # Only the installation controls the executable, image, flags and filesystem.
    if (
        not re.fullmatch(r"sha256:[a-f0-9]{64}", image)
        or stream.readline(128) != image.encode() + b"\n"
    ):
        raise ValueError("Browser image mismatch")
    data = stream.read(2_000_001)
    if not data or len(data) > 2_000_000:
        raise ValueError("Invalid journey size")
    from .preview import MAX_SOURCE, PREFIX, checked
    if data.startswith(PREFIX):
        html = data[len(PREFIX):]
        if not 0 < len(html) <= MAX_SOURCE:
            raise ValueError("Invalid preview size")
        return checked(run_container(image, html, preview=True))
    raw = run_container(image, data)
    validate_observation(raw)
    return raw


def main():
    if sys.argv[1:] == ["--broker"]:
        sys.stdout.buffer.write(
            broker(sys.stdin.buffer, os.environ["DARKROOM_BROWSER_IMAGE"])
        )
        return
    if sys.argv[1:] == ["--ensure-verified"] and runtime_status()["status"] in {
        "unconfigured",
        "verified",
    }:
        return
    if sys.argv[1:] in (["--verify"], ["--ensure-verified"]):
        from .browser_preflight import verify

        print(json.dumps(verify()))
        return
    if sys.argv[1:]:
        raise SystemExit("Unknown operator argument.")
    data = sys.stdin.buffer.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("Oversized journey")
    payload = json.loads(data)
    ex = recipe({"example": payload["example"]})
    # The parent assembled the exact pinned public responses. Here every read is in-memory;
    # the container has no network, volumes, provider keys or factory database.
    print(
        json.dumps(
            browser_checks(ex, Assets(payload["snapshot"]), isolated_container=True)
        )
    )


if __name__ == "__main__":
    main()
