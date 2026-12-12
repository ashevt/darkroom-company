"""Inside the disposable networkless image only. No credentials or host mounts."""

import base64
import json
import os
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


def exchange(event):
    print(json.dumps(event), flush=True)
    return json.loads(sys.stdin.readline())


class Relay(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        size = int(self.headers.get("Content-Length", 0))
        if self.path != "/v1/responses" or not 0 < size <= 3000000:
            return self.send_error(403)
        body = json.loads(self.rfile.read(size))
        result = exchange({"request": body})
        self.send_response(result["status"])
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(result["data"].encode())


def main():
    job = json.loads(sys.stdin.readline())
    work = Path("/tmp/product")
    home = Path("/tmp/agent")
    home.mkdir()
    work.mkdir()
    os.chdir(work)
    for name, data in job["files"].items():
        file = Path(name)
        if file.is_absolute() or ".." in file.parts:
            raise ValueError()
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_text(data)
    if "demo" in job:
        from playwright.sync_api import sync_playwright

        ex = job["demo"]
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = browser.new_context(
                viewport={"width": 1280, "height": 840},
                record_video_dir="/tmp/recording",
            )
            page = ctx.new_page()
            page.set_default_timeout(3500)
            page.goto(Path("public/index.html").absolute().as_uri())
            page.wait_for_timeout(900)
            if ex["trigger"] == "click":
                name = ex["control"]
                control = (
                    page.locator(name)
                    if name.startswith("#")
                    else page.get_by_text(name, exact=True)
                )
                control.hover()
                page.wait_for_timeout(400)
                if ex["observe"] == "download":
                    with page.expect_download() as download:
                        control.click()
                    if Path(download.value.path()).read_text() != ex["expected"]:
                        return
                else:
                    control.click()
            if ex["observe"] == "text":
                page.get_by_text(ex["expected"], exact=False).first.wait_for()
            page.wait_for_timeout(1400)
            ctx.close()
            path = Path(page.video.path())
            if path.stat().st_size <= 1800000:
                print(
                    json.dumps({"video": base64.b64encode(path.read_bytes()).decode()}),
                    flush=True,
                )
            browser.close()
        return
    for slug, text in job["skills"].items():
        skill = work / ".agents" / "skills" / slug / "SKILL.md"
        skill.parent.mkdir(parents=True, exist_ok=True)
        skill.write_text(text)
    http = HTTPServer(("127.0.0.1", 0), Relay)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    (home / "config.toml").write_text(f"""model_provider = "studio"
model_reasoning_effort = "medium"
web_search = "disabled"
[model_providers.studio]
name = "studio"
base_url = "http://127.0.0.1:{http.server_port}/v1"
wire_api = "responses"
request_max_retries = 0
stream_max_retries = 0
[projects."/tmp/product"]
trust_level = "trusted"
""")
    shutil.copytree("/opt/offline", "/tmp/npm", copy_function=shutil.copyfile)
    subprocess.run(["chmod", "-R", "u+w", "/tmp/npm"], check=True)
    os.environ.update(
        HOME=str(home),
        CODEX_HOME=str(home),
        NODE_PATH="/opt/ui/node_modules",
        npm_config_offline="true",
        npm_config_cache="/tmp/npm",
        npm_config_ignore_scripts="true",
        PATH="/opt/ui/node_modules/.bin:" + os.environ["PATH"],
    )
    schema = Path("/tmp/handoff.json")
    schema.write_text(json.dumps(job["schema"]))
    answer = Path("/tmp/result.json")
    # The outer gVisor container is the sandbox. No host workspace is mounted.
    if os.getuid() != 1000 or not os.path.isfile("/.dockerenv"):
        raise RuntimeError("This entrypoint requires the external container sandbox.")
    run = subprocess.run(
        [
            "codex",
            "exec",
            "--ephemeral",
            "--skip-git-repo-check",
            "--json",
            "--sandbox",
            "danger-full-access",
            "--model",
            job["model"],
            "--output-schema",
            str(schema),
            "-o",
            str(answer),
            "-",
        ],
        input=job["prompt"],
        check=False,
        capture_output=True,
        text=True,
        timeout=235,
    )
    if run.returncode or not answer.exists():
        print(
            json.dumps(
                {
                    "error": "codex",
                    "exit": run.returncode,
                    "diagnostic": (run.stderr[-320:] + run.stdout[-320:]),
                }
            ),
            flush=True,
        )
        return
    result = json.loads(answer.read_text())
    if job["edit"]:
        changes = []
        for f in [*Path("public").rglob("*"), Path("docs/user-guide.md")]:
            if f.is_file() and not f.is_symlink() and f.stat().st_size <= 96000:
                content = f.read_text()
                if content != job["files"].get(str(f)):
                    changes.append(dict(path=str(f), content=content))
        result["files"] = changes
    print(json.dumps({"result": result}), flush=True)


if __name__ == "__main__":
    main()
