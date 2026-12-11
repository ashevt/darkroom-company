"""Private bare Git back end for the explicitly designated synthetic pilot."""

import fcntl
import os
import re
import subprocess
import tempfile
from pathlib import Path

from .product_providers import ProvisionError, marker, product_file, slug


class LocalProductGit:
    def __init__(self, root, scope):
        self.root = Path(root).resolve()
        self.scope = scope
        self.directory = self.root / (marker(*scope) + ".git")

    def git(self, *args, data=None, env=None, check=True):
        clean = {
            "PATH": os.defpath,
            "HOME": str(self.root),
            "LC_ALL": "C",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_TERMINAL_PROMPT": "0",
            **(env or {}),
        }
        r = subprocess.run(
            [
                "git",
                "-c",
                "core.hooksPath=/dev/null",
                "--git-dir=" + str(self.directory),
                *args,
            ],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=clean,
            timeout=40,
            check=False,
        )
        if r.returncode and check:
            raise ProvisionError(
                "Local Git operation failed on the assigned project.",
                provider="Local Git",
            )
        return r

    def repository(self, company, project):
        if (company, project) != self.scope:
            raise ProvisionError("Local pilot scope mismatch.", code=403)
        shared = os.environ.get("DARKROOM_SHARED_DATA") == "1"
        directory_mode = 0o2770 if shared else 0o700
        if not self.root.exists():
            self.root.mkdir(parents=True, exist_ok=True, mode=directory_mode)
            self.root.chmod(directory_mode)
        if self.directory.is_symlink():
            raise ProvisionError("Invalid local repository binding.")
        with (self.root / (self.directory.name + ".lock")).open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if not self.directory.exists():
                self.directory.mkdir(mode=directory_mode)
                self.directory.chmod(directory_mode)
            identity = self.directory / "darkroom-project-id"
            if identity.exists() and identity.read_text() != marker(company, project):
                raise ProvisionError("Mismatched local repository.")
            if not identity.exists():
                if any(self.directory.iterdir()):
                    raise ProvisionError("Local repository directory already occupied.")
                identity.write_text(marker(company, project))
                if shared:
                    identity.chmod(0o660)
            if not (self.directory / "HEAD").is_file():
                self.git(
                    "init",
                    "--bare",
                    "--initial-branch=main",
                    *(["--shared=group"] if shared else []),
                )
            if not self.head({"id": marker(*self.scope)}, "main"):
                tree = self.git("mktree", data=b"").stdout.decode().strip()
                sha = self._commit(tree, None, "Initialize synthetic product repository", 1700000000)
                self.git("update-ref", "refs/heads/main", sha, "0" * 40)
        # Never publish a filesystem location in a card for members.
        return {
            "id": marker(company, project),
            "full_name": slug(company, project),
            "url": None,
            "default_branch": "main",
            "backend": "local_git",
            "github_status": "pending",
            "detail": "Synthetic pilot has a private local Git repository. Connect GitHub to publish pull requests.",
        }

    def _require_repo(self, repo):
        if not isinstance(repo, dict) or repo.get("id") != marker(*self.scope):
            raise ProvisionError("The Git binding does not belong to the active project.", code=403)

    def head(self, repo, branch):
        self._require_repo(repo)
        if not re.fullmatch(r"(main|darkroom/[a-z0-9]+)", branch):
            raise ProvisionError("Invalid local branch.")
        r = self.git("rev-parse", "--verify", "refs/heads/" + branch, check=False)
        return None if r.returncode else r.stdout.decode().strip()

    def _commit(self, tree, base, message, stamp):
        identity = {
            "GIT_AUTHOR_NAME": "Darkroom Factory",
            "GIT_AUTHOR_EMAIL": "factory@localhost",
            "GIT_COMMITTER_NAME": "Darkroom Factory",
            "GIT_COMMITTER_EMAIL": "factory@localhost",
            "GIT_AUTHOR_DATE": f"{stamp} +0000",
            "GIT_COMMITTER_DATE": f"{stamp} +0000",
        }
        return (
            self.git(
                "commit-tree",
                tree,
                *(["-p", base] if base else []),
                "-F",
                "-",
                data=message.encode(),
                env=identity,
            )
            .stdout.decode()
            .strip()
        )

    def read(self, repo, revision):
        self._require_repo(repo)
        listing = self.git("ls-tree", "-r", "-z", revision).stdout.split(b"\0")
        result, size = {}, 0
        for row in listing:
            if not row:
                continue
            descriptor, name = row.split(b"\t", 1)
            mode, kind, sha = descriptor.split()
            key = name.decode()
            if mode != b"100644" or kind != b"blob" or not product_file(key):
                continue
            value = self.git("cat-file", "blob", sha.decode()).stdout
            size += len(value)
            if len(result) >= 180 or size > 2000000:
                raise ProvisionError("Product exceeds snapshot limits.")
            result[key] = value.decode()
        return result

    def change(self, repo, branch, base, changes, message, op):
        self._require_repo(repo)
        with tempfile.TemporaryDirectory(dir=self.root) as temp:
            env = {"GIT_INDEX_FILE": str(Path(temp) / "index")}
            self.git("read-tree", base, env=env)
            for path, value in sorted(changes.items()):
                if not product_file(path):
                    raise ProvisionError("Invalid product path.")
                if value is None:
                    self.git(
                        "update-index",
                        "-z",
                        "--index-info",
                        data=("0 " + "0" * 40 + "\t" + path + "\0").encode(),
                        env=env,
                    )
                else:
                    sha = (
                        self.git("hash-object", "-w", "--stdin", data=value.encode())
                        .stdout.decode()
                        .strip()
                    )
                    self.git(
                        "update-index",
                        "--add",
                        "--cacheinfo",
                        "100644",
                        sha,
                        path,
                        env=env,
                    )
            tree = self.git("write-tree", env=env).stdout.decode().strip()
        old_tree = self.git("rev-parse", base + "^{tree}").stdout.decode().strip()
        if tree == old_tree:
            raise ProvisionError("No changes to publish.")
        stamp = int(self.git("show", "-s", "--format=%ct", base).stdout.strip()) + 1
        revision = self._commit(tree, base, message[:160] + "\n\nDarkroom-Operation: " + op, stamp)
        head = self.head(repo, branch)
        if head == revision:
            return revision
        if head and head != base:
            raise ProvisionError("The branch advanced; reconcile changes before retrying.")
        self.git("update-ref", "refs/heads/" + branch, revision, head or "0" * 40)
        return revision

    def pr(self, repo, branch, summary):
        self._require_repo(repo)
        return None

    def accept(self, repo, revision):
        self._require_repo(repo)
        head = self.head(repo, repo["default_branch"])
        if self.git("merge-base", "--is-ancestor", head, revision, check=False).returncode:
            raise ProvisionError("The accepted commit cannot be fast-forwarded; review the updated base.")
        self.git("update-ref", "refs/heads/" + repo["default_branch"], revision, head)
