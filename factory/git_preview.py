"""Move two reviewed commits between isolated Git repositories without a checkout."""

import os
import re
import subprocess
import tempfile
from pathlib import Path

OID = r"[0-9a-f]{40}"
SEGMENT = r"[a-zA-Z0-9][a-zA-Z0-9._-]*"
SLUG = rf"{SEGMENT}(?:/{SEGMENT})*"


class DeliveryError(ValueError):
    """An unverified application branch or unavailable transport."""


def require(ok, message):
    if not ok:
        raise DeliveryError(message)


class Git:
    def __init__(self, home, remote, token):
        self.home = Path(home)
        self.remote = remote
        self.token = token
        self.env = {
            "PATH": os.defpath,
            "HOME": home,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_ALLOW_PROTOCOL": "https" if token else "file",
        }
        if token:
            require(
                re.fullmatch(
                    rf"https://x-access-token@github.com/{SEGMENT}/{SEGMENT}\.git",
                    remote,
                ),
                "Invalid GitHub repository",
            )
            helper = self.home / "askpass"
            helper.write_text('#!/bin/sh\nprintf "%s\\n" "$DARKROOM_GIT_PASSWORD"\n')
            helper.chmod(0o700)
            self.env["GIT_ASKPASS"] = str(helper)
        self.run("init", "--bare", "--quiet", "--template=")

    def run(self, *args, network=False):
        env = self.env
        if network and self.token:
            env = dict(env, DARKROOM_GIT_PASSWORD=self.token)
        try:
            return subprocess.run(
                [
                    "git",
                    "-c",
                    "core.hooksPath=/dev/null",
                    "-c",
                    "http.followRedirects=false",
                    "-c",
                    "transfer.fsckObjects=true",
                    *args,
                ],
                cwd=self.home,
                env=env,
                check=True,
                timeout=60,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
            ).stdout
        except (subprocess.SubprocessError, OSError):
            raise DeliveryError(f"Git {args[0]} failed") from None

    def fetch(self, source, base):
        require(re.fullmatch(SLUG, source) and re.fullmatch(OID, base), "Invalid base")
        self.run(
            "fetch",
            "--depth=1",
            "--no-tags",
            self.remote,
            f"refs/heads/{source}:refs/heads/seed",
            network=True,
        )
        require(
            self.run("rev-parse", "refs/heads/seed").decode().strip() == base,
            "The source branch moved",
        )

    def validate(self, base, scope, bundle, red, tip):
        require(len(bundle) <= 390_000, "Bundle too large for a Paperclip document")
        (self.home / "candidate.bundle").write_bytes(bundle)
        self.run("bundle", "verify", "candidate.bundle")
        refs = self.run("bundle", "unbundle", "candidate.bundle").decode("ascii")
        require(refs.strip() == f"{tip} HEAD", "Expected one reviewed HEAD")
        # No checkout, scripts, symlinks, submodules or repository-controlled configuration.
        self.run("fsck", "--strict", "--no-dangling", tip)
        require(
            self.run("rev-list", "--parents", f"{base}..{tip}").decode().splitlines()
            == [f"{tip} {red}", f"{red} {base}"],
            "Expected example then implementation",
        )
        examples = self.paths(base, red, scope)
        changes = self.paths(red, tip, scope)
        require(
            all(p.startswith("specs/") for p in examples)
            and any(
                p.endswith((".cjs", ".mjs", ".js", ".ts", ".py", ".feature"))
                for p in examples
            ),
            "First commit must supply an executable example",
        )
        require(
            changes and all(not p.startswith("specs/") for p in changes),
            "Keep the example unchanged",
        )

    def paths(self, before, after, scope):
        raw = self.run("diff-tree", "-r", "--no-renames", "-z", before, after)
        fields = raw.rstrip(b"\0").split(b"\0") if raw else []
        result = []
        require(len(fields) <= 512, "Too many changed paths")
        for header, path in zip(fields[::2], fields[1::2], strict=True):
            _, mode, _, oid, status = header.split()
            require(
                mode in (b"100644", b"000000") and status in (b"A", b"M", b"D"),
                "Only ordinary application files are allowed",
            )
            require(
                path.startswith((scope + "/").encode()),
                "Change outside the application",
            )
            name = path[len(scope) + 1 :].decode("utf-8", "replace")
            require(
                all(
                    re.fullmatch(r"[A-Za-z0-9_@+()\[\]-][A-Za-z0-9_.@+()\[\]-]*", p)
                    and p not in ("node_modules", "vendor")
                    for p in name.split("/")
                )
                and not name.lower().endswith((".key", ".pem", ".p12", ".env", ".pfx")),
                "Hidden, generated or sensitive path",
            )
            if status != b"D":
                require(
                    int(self.run("cat-file", "-s", oid.decode())) <= 1_000_000,
                    "Large product blob",
                )
            result.append(name)
        return result


def seed(remote, source, base, *, token=None):
    with tempfile.TemporaryDirectory() as home:
        git = Git(home, remote, token)
        git.fetch(source, base)
        data = git.run("bundle", "create", "-", "refs/heads/seed")
        require(len(data) <= 390_000, "Use a project Git grant for a larger repository")
        return data


def publish(
    remote, source, base, scope, branch, bundle, candidate, verified, *, token=None
):
    """Only a trusted caller supplies the remote, source, destination and pinned scope."""
    require(
        candidate == verified and len(candidate) == 2, "Independent review mismatch"
    )
    red, tip = candidate
    require(all(re.fullmatch(OID, sha) for sha in candidate), "Invalid revision")
    require(
        re.fullmatch(SLUG, scope)
        and re.fullmatch(rf"paperclip/{SEGMENT}", branch)
        and branch != source,
        "Invalid preview scope",
    )
    ref = "refs/heads/" + branch
    with tempfile.TemporaryDirectory() as home:
        git = Git(home, remote, token)
        git.fetch(source, base)
        git.validate(base, scope, bundle, red, tip)
        expected = f"{tip}\t{ref}\n".encode()
        present = git.run("ls-remote", "--refs", remote, ref, network=True)
        if not present:
            # An empty expected value is create-only, even if a competing push races us.
            git.run(
                "push",
                f"--force-with-lease={ref}:",
                remote,
                f"{tip}:{ref}",
                network=True,
            )
            present = git.run("ls-remote", "--refs", remote, ref, network=True)
        require(present == expected, "Preview branch already has another tip")
    return tip
