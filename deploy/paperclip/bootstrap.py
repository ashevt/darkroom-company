"""Initialize a dedicated, loopback-only Paperclip and authorize its supervisor."""
import argparse
import fcntl
import http.cookiejar
import json
import os
import secrets
import tempfile
import time
from pathlib import Path
from urllib import error, parse, request


def private_write(path, contents):
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as file:
            file.write(contents)
            file.flush()
            os.fsync(file.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Session:
    def __init__(self, url):
        self.url = url
        self.http = request.build_opener(NoRedirect, request.ProxyHandler({}),
                                         request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, route, data=None, bearer=None):
        headers = {"Accept": "application/json", "Content-Type": "application/json", "Origin": self.url}
        if bearer:
            headers["Authorization"] = "Bearer " + bearer
        req = request.Request(self.url + "/api/" + route, headers=headers,
                              data=json.dumps(data).encode() if data is not None else None)
        try:
            with self.http.open(req, timeout=10) as response:
                return response.status, json.load(response)
        except error.HTTPError as exc:
            return exc.code, {}


def initialize(state, url):
    path = state / "paperclip.env"
    if path.exists():
        return
    values = {
        "HOST": "127.0.0.1", "PORT": parse.urlsplit(url).port, "PAPERCLIP_BIND": "loopback",
        "PAPERCLIP_PUBLIC_URL": url, "PAPERCLIP_DEPLOYMENT_MODE": "authenticated",
        "PAPERCLIP_DEPLOYMENT_EXPOSURE": "private", "HEARTBEAT_SCHEDULER_ENABLED": "true",
        "PAPERCLIP_MIGRATION_AUTO_APPLY": "true", "BETTER_AUTH_SECRET": secrets.token_hex(32),
        "PAPERCLIP_TOOL_ACTION_SIGNING_SECRET": secrets.token_hex(32),
        "PAPERCLIP_AGENT_JWT_SECRET": secrets.token_hex(32),
    }
    private_write(path, "".join(f"{key}={value}\n" for key, value in values.items()))


def authorize(state, url):
    session = Session(url)
    for attempt in range(121):
        try:
            status, health = session.call("health")
            if status == 200 and health.get("status") == "ok":
                break
        except OSError:
            pass
        if attempt == 120:
            raise SystemExit("Paperclip did not reach authenticated readiness on the configured loopback port.")
        time.sleep(1)
    if (health.get("deploymentMode"), health.get("deploymentExposure")) != ("authenticated", "private"):
        raise SystemExit("Expected an authenticated private instance.")
    binding = state / "supervisor.env"
    if binding.exists():
        values = dict(line.split("=", 1) for line in binding.read_text().splitlines())
        status, me = session.call("cli-auth/me", bearer=values["PAPERCLIP_BOARD_TOKEN"])
        if status == 200 and me.get("isInstanceAdmin") and me.get("source") == "board_key":
            return
        raise SystemExit("The saved Paperclip supervisor credential needs operator reconciliation.")
    password_file = state / "operator-password"
    if not password_file.exists():
        if health.get("bootstrapStatus") != "bootstrap_pending":
            raise SystemExit("This is an existing claimed Paperclip instance. Use its operator-issued credential.")
        private_write(password_file, secrets.token_urlsafe(48))
    login = {"email": "supervisor@darkroom.invalid", "password": password_file.read_text()}
    status, _ = session.call("auth/sign-in/email", login)
    if status != 200:
        if health.get("bootstrapStatus") != "bootstrap_pending":
            raise SystemExit("The saved supervisor sign-in was rejected by a claimed instance.")
        status, _ = session.call("auth/sign-up/email", dict(login, name="Supervisor · local alias"))
        if status not in (200, 201):
            raise SystemExit(f"Paperclip operator registration returned HTTP {status}.")
    if health.get("bootstrapStatus") == "bootstrap_pending":
        status, _ = session.call("bootstrap/claim", {})
        if status != 200:
            raise SystemExit(f"Paperclip first-operator claim returned HTTP {status}.")
    status, me = session.call("cli-auth/me")
    if status != 200 or not me.get("isInstanceAdmin"):
        raise SystemExit("Paperclip operator lacks instance provisioning authority.")
    status, challenge = session.call("cli-auth/challenges", {
        "command": "darkroom supervise", "clientName": "Darkroom Factory",
        "requestedAccess": "instance_admin_required",
    })
    if status != 201:
        raise SystemExit(f"Paperclip challenge creation returned HTTP {status}.")
    status, resolution = session.call("cli-auth/challenges/" + challenge["id"] + "/approve",
                                      {"token": challenge["token"]})
    if status != 200 or not resolution.get("approved"):
        raise SystemExit(f"Paperclip challenge approval returned HTTP {status}.")
    token = challenge["boardApiToken"]
    status, identity = Session(url).call("cli-auth/me", bearer=token)
    if status != 200 or not identity.get("isInstanceAdmin") or identity.get("source") != "board_key":
        raise SystemExit("New credential failed the Paperclip identity check.")
    private_write(binding, f"PAPERCLIP_API_URL={url}\nPAPERCLIP_BOARD_TOKEN={token}\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["initialize", "authorize"])
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--port", type=int, default=3100)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("invalid port")
    args.state.mkdir(parents=True, mode=0o700, exist_ok=True)
    if args.state.stat().st_mode & 0o077:
        parser.error("state directory must be private (mode 0700)")
    with (args.state / "bootstrap.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        fun = initialize if args.operation == "initialize" else authorize
        fun(args.state, f"http://127.0.0.1:{args.port}")
    print(f"Paperclip {args.operation} succeeded.")


if __name__ == "__main__":
    main()
