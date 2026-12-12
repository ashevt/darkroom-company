"""Publish a committed release over exe.dev's authenticated SSH transport."""

import argparse
import base64
import hashlib
import io
import json
import os
import re
import shlex
import subprocess
import tarfile
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib import error, parse, request

VM = re.compile(r"darkroom-[a-z0-9]+(?:-[a-z0-9]+)*\Z")
WEB_KEYS = {"DARKROOM_GOOGLE_CLIENT_ID", "DARKROOM_GOOGLE_CLIENT_SECRET"}
WORKER_KEYS = {
    "OPENAI_API_KEY",
    "OPENAI_PROJECT_ID",
    "DARKROOM_GITHUB_TOKEN",
    "DARKROOM_GITHUB_OWNER",
    "DARKROOM_GITHUB_APP_ID",
    "DARKROOM_GITHUB_INSTALLATION_ID",
    "DARKROOM_GITHUB_APP_PRIVATE_KEY_B64",
    "DARKROOM_GITHUB_REPOSITORIES",
    "DARKROOM_VERCEL_TEAM_ID",
    "VERCEL_TEAM_ID",
    "VERCEL_TOKEN",
    "SUPABASE_ACCESS_TOKEN",
    "DARKROOM_SUPABASE_BINDINGS",
    "DARKROOM_SUPABASE_FREE_GRANTS",
    "DARKROOM_SUPABASE_PRODUCTION_BINDINGS",
    "DARKROOM_SCHEMA_BUILD",
    "DARKROOM_EXE_WORKER_GRANTS",
    "DARKROOM_EXE_WORKER_TOKEN",
    "DARKROOM_REASONING_PM",
    "DARKROOM_REASONING_DEVELOPER",
    "DARKROOM_REASONING_REVIEWER",
    "DARKROOM_MODEL_PM",
    "DARKROOM_MODEL_DEVELOPER",
    "DARKROOM_MODEL_REVIEWER",
}
ROOT = Path(__file__).resolve().parents[2]


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Exe:
    def __init__(self, token):
        if not token:
            raise ValueError("Set the dedicated EXE_TOKEN in this process environment.")
        self.token = token
        self.http = request.build_opener(NoRedirect)

    def post(self, command, accept, timeout):
        req = request.Request(
            "https://exe.dev/exec",
            data=command.encode(),
            headers={
                "Authorization": "Bearer " + self.token,
                "Content-Type": "text/plain",
                "Accept": accept,
            },
        )
        try:
            with self.http.open(req, timeout=timeout) as response:
                return response.read()
        except error.HTTPError as exc:
            raise RuntimeError(f"exe.dev rejected {command.split()[0]} with HTTP {exc.code}.") from None

    def inventory(self):
        return json.loads(self.post("ls", "application/json", 30))["vms"]

    def ssh(self, vm, script, timeout=60):
        raw = self.post(
            "ssh " + shlex.quote(vm) + " " + shlex.quote(script),
            "application/x-ndjson",
            timeout,
        )
        out = bytearray()
        exit_code = None
        for line in raw.splitlines():
            event = json.loads(line)
            if "stdout" in event:
                out.extend(base64.b64decode(event["stdout"], validate=True))
            if "exit_code" in event:
                exit_code = event["exit_code"]
        if exit_code != 0:
            # Remote stderr can include environment bindings, URLs and command bodies.
            raise RuntimeError(f"Remote operation failed on {vm} (exit {exit_code}).")
        return bytes(out)


def private_env(keys, extra):
    entries = {k: os.environ[k] for k in sorted(keys) if os.environ.get(k)}
    entries.update(extra)
    for name, val in entries.items():
        if any(c in val for c in ("\0", "\r", "\n")):
            raise ValueError(f"Unsupported multiline environment entry {name}")
    # systemd EnvironmentFile double quotes recognize backslash, dollar, quote and backtick escapes.
    return "".join(
        f'{k}="{v.replace(chr(92), chr(92) * 2).replace(chr(34), chr(92) + chr(34))}"\n'
        for k, v in entries.items()
    ).encode()


def envelope(vm, cert, revision, origin=None):
    origin = origin or "https://" + vm + ".exe.xyz"
    with tempfile.TemporaryDirectory(prefix="darkroom-upload-") as tmp:
        folder = Path(tmp)
        pem = folder / "recipient.crt"
        pem.write_bytes(cert)
        release = subprocess.check_output(["git", "archive", "--format=tar.gz", revision], cwd=ROOT)
        members = {
            "release.tar.gz": release,
            "api.env": private_env(WEB_KEYS, {"DARKROOM_ORIGIN": origin}),
            "worker.env": private_env(WORKER_KEYS, {"DARKROOM_ORIGIN": origin}),
        }
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w") as archive:
            for name, data in members.items():
                member = tarfile.TarInfo(name)
                member.size = len(data)
                member.mode = 0o600
                archive.addfile(member, io.BytesIO(data))
        result = subprocess.run(
            [
                "openssl",
                "cms",
                "-encrypt",
                "-binary",
                "-aes-256-gcm",
                "-outform",
                "DER",
                "-recip",
                str(pem),
                "-keyopt",
                "rsa_padding_mode:oaep",
                "-keyopt",
                "rsa_oaep_md:sha256",
            ],
            input=stream.getvalue(),
            check=False,
            capture_output=True,
        )
        if result.returncode:
            raise RuntimeError("OpenSSL failed to seal the release for the dedicated host.")
        return result.stdout


def get_target(api, name, approved_create):
    if not VM.fullmatch(name):
        raise ValueError("Use a dedicated darkroom- VM name.")

    def found():
        for row in api.inventory():
            if row.get("vm_name", row.get("name")) != name:
                continue
            if "darkroom" not in (row.get("tags") or []):
                raise RuntimeError("The selected VM does not have the darkroom tag.")
            return True
        return False

    if found():
        return
    if not approved_create:
        raise RuntimeError(
            "No allocated dedicated VM is visible. Supply an existing VM or verify included capacity first."
        )
    # This explicit option accepts a previously verified quota; it does not infer
    # entitlement from a successful subscription login or try a paid standalone VM.
    api.post("new --name=" + name + " --tag=darkroom", "application/json", 240)
    for _ in range(20):
        if found():
            return
        time.sleep(3)
    raise RuntimeError(
        "exe.dev accepted VM creation; its inventory has not converged. Retry with the same name."
    )


@contextmanager
def remote_staging(api, name):
    stage = api.ssh(name, "sudo mktemp -d /var/tmp/darkroom-rollout-XXXXXXXXXX").decode().strip()
    if not re.fullmatch(r"/var/tmp/darkroom-rollout-[A-Za-z0-9]{10}", stage):
        raise RuntimeError("Could not identify a private staging directory on the allocated host.")
    try:
        yield stage
    finally:
        api.ssh(name, f"sudo rm -rf -- {stage}")


def rollout(args):
    api = Exe(os.getenv("EXE_TOKEN"))
    if args.origin:
        parts = parse.urlsplit(args.origin)
        if (
            parts.scheme != "https"
            or not parts.hostname
            or parts.username
            or parts.password
            or parts.path not in ("", "/")
            or parts.query
            or parts.fragment
        ):
            raise ValueError("Use the registered HTTPS origin without a path or user information.")
    if os.getenv("DARKROOM_EXE_WORKER_TOKEN") and os.getenv("DARKROOM_EXE_WORKER_TOKEN") == os.getenv(
        "EXE_TOKEN"
    ):
        raise ValueError("Dedicated product workers require a separate, project-scoped exe.dev token.")
    google_fields = {key for key in WEB_KEYS if os.getenv(key)}
    if google_fields and google_fields != WEB_KEYS:
        raise ValueError("Supply both factory Google OAuth fields or bootstrap with operator tickets.")
    required = {"OPENAI_API_KEY", "VERCEL_TOKEN"}
    absent = sorted(k for k in required if not os.getenv(k))
    if absent:
        raise ValueError("Missing deployment environment names: " + ", ".join(absent))
    rev = subprocess.check_output(
        [
            "git",
            "rev-parse",
            "--verify",
            "--end-of-options",
            args.revision + "^{commit}",
        ],
        cwd=ROOT,
        text=True,
    ).strip()
    if not re.fullmatch(r"[0-9a-f]{40}", rev):
        raise ValueError("Expected a full immutable release revision.")
    for entry in (
        "deploy/host/install.sh",
        "deploy/paperclip/install.sh",
        "factory/runtime.py",
        "factory/app.py",
    ):
        subprocess.run(["git", "cat-file", "-e", rev + ":" + entry], cwd=ROOT, check=True)
    get_target(api, args.vm, args.create_with_verified_included_quota)
    with remote_staging(api, args.vm) as stage:
        cert = api.ssh(
            args.vm,
            "sudo sh -c "
            + shlex.quote(
                f"set -eu; umask 077; cd {stage}; openssl req -new -x509 -days 1 -newkey rsa:3072 -nodes "
                "-subj '/CN=Darkroom release receiver' -keyout key.pem -out cert.pem 2>/dev/null; cat cert.pem"
            ),
        )
        payload = envelope(args.vm, cert, rev, args.origin.rstrip("/") if args.origin else None)
        digest = hashlib.sha256(payload).hexdigest()
        for start in range(0, len(payload), 24576):
            chunk = base64.b64encode(payload[start : start + 24576]).decode("ascii")
            # Numbered chunks make a retry overwrite the exact part.
            api.ssh(
                args.vm,
                "sudo sh -c "
                + shlex.quote(f"umask 077; printf %s {chunk} | base64 -d > {stage}/part-{start:012d}"),
            )
        install = f"""set -eu
umask 077
cd {stage}
cat part-* > sealed.der
echo '{digest}  sealed.der' | sha256sum --check --status
openssl cms -decrypt -binary -inform DER -in sealed.der -recip cert.pem -inkey key.pem -out payload.tar
tar -xf payload.tar release.tar.gz api.env worker.env
install -d -m 0755 /opt/darkroom/releases
if [ ! -d /opt/darkroom/releases/{rev} ]; then
    mkdir source
    tar -xzf release.tar.gz -C source --no-same-owner
    chmod -R a+rX source
    mv source /opt/darkroom/releases/{rev}
fi
install -d -m 0700 /etc/darkroom
install -d -m 0700 /etc/darkroom/env-releases/{digest}
install -m 0600 api.env /etc/darkroom/env-releases/{digest}/api.env
install -m 0600 worker.env /etc/darkroom/env-releases/{digest}/worker.env
"""
        api.ssh(args.vm, "sudo sh -c " + shlex.quote(install))
        # A transient unit survives HTTP/SSH disconnects. Output remains in the
        # host journal, and only a small non-sensitive status crosses this channel.
        mode = "isolated" if args.with_isolated_browser else "static"
        unit = "darkroom-rollout-" + digest[:24]
        api.ssh(
            args.vm,
            "sudo sh -c "
            + shlex.quote(
                f"case $(systemctl show -p ActiveState --value {unit}) in active|activating) exit 0;; esac; "
                f"systemctl reset-failed {unit} >/dev/null 2>&1 || true; "
                f"systemd-run --no-block --collect --unit={unit} --property=Type=oneshot "
                f"/usr/bin/flock -w 1800 /run/lock/darkroom-install.lock /bin/bash /opt/darkroom/releases/{rev}/deploy/host/install.sh /etc/darkroom/env-releases/{digest} {mode}"
            ),
        )
    # Verify the running *release*, API, supervisor and real authenticated Paperclip.
    probe = (
        f"sudo test -f /var/lib/darkroom-host/rollouts/{digest}"
        f' && test "$(readlink -f /opt/darkroom/current)" = /opt/darkroom/releases/{rev}'
        " && systemctl is-active --quiet darkroom-api && systemctl is-active --quiet darkroom-worker && systemctl is-active --quiet darkroom-paperclip"
        " && curl -fsS --max-time 5 http://127.0.0.1:8000/api/health >/dev/null"
        f" && sudo python3 /opt/darkroom/releases/{rev}/deploy/paperclip/bootstrap.py authorize --state /etc/darkroom/paperclip >/dev/null"
    )
    for _ in range(180):
        if api.ssh(args.vm, "if " + probe + "; then echo ready; else echo waiting; fi").strip() == b"ready":
            print(
                "Verified API, delivery supervisor and private Paperclip on",
                args.vm,
                rev,
            )
            return
        if api.ssh(args.vm, f"systemctl is-failed {unit} || true").strip() in (
            b"failed",
            b"inactive",
            b"unknown",
        ):
            raise RuntimeError(
                "Rollout finished without readiness. Inspect its systemd journal on the dedicated host."
            )
        time.sleep(5)
    raise RuntimeError("The remote rollout has not reached readiness. Its systemd unit retains progress.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vm", required=True)
    parser.add_argument("--revision", default="HEAD")
    parser.add_argument("--origin", help="Registered HTTPS portal origin (defaults to the selected VM).")
    parser.add_argument(
        "--with-isolated-browser",
        action="store_true",
        help="Install the separately allocated Docker/gVisor browser capability.",
    )
    parser.add_argument(
        "--create-with-verified-included-quota",
        action="store_true",
        help="Owner has verified headroom for a default shared instance, disk and network.",
    )
    rollout(parser.parse_args())
