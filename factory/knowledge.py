"""Project meeting intake and versioned, audience-aware Git citations."""

import base64
import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlencode

from .local_product_git import LocalProductGit
from .product_providers import GitHub, ProvisionError


class KnowledgeError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = self.status_code = status


IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}\Z")
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
REVISION = re.compile(r"[0-9a-f]{64}\Z")
GITHUB = re.compile(r"https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?\Z")
SIMPLE = re.compile(r"[A-Za-z0-9][\w./-]{0,300}\Z")
KINDS = {
    "decision": "Previously accepted decisions",
    "proposal": "Proposals",
    "question": "Open questions",
    "assignment": "Assignments",
    "observation": "Reported observations",
}


def now():
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def identifier(value):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value) or value in {".", ".."}:
        raise KnowledgeError("Invalid project or record identifier.")
    return value


def short_text(value, limit, field):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or "\x00" in value:
        raise KnowledgeError(f"Supply a valid {field} (up to {limit} characters).")
    return value.strip()


def inline(value):
    """Quote untrusted prose as a single line, including link and HTML syntax."""
    return re.sub(r"([\\\x60*_\[\]<>#!|])", r"\\\1", " ".join(str(value).split()))


def guide(existing, link, title, heading):
    if link in existing:
        return existing
    return (existing.rstrip() or f"# {heading}") + f"\n\n- [{title}]({link})\n"


def clause_files(clause_id, promise, decision_id, scenario, *, previous=None):
    clause_id = identifier(clause_id)
    promise = short_text(promise, 8000, "promise")
    decision_id = identifier(decision_id)
    if isinstance(scenario, str):
        match = re.fullmatch(
            r"\s*Given (.+?)\s+When (.+?)\s+Then (.+?)\s*", scenario, re.IGNORECASE | re.DOTALL
        )
        if match:
            scenario = dict(zip(("given", "when", "then"), match.groups()))
    if not isinstance(scenario, dict):
        raise KnowledgeError("The example needs a Given, When and Then.")
    steps = {key: short_text(scenario.get(key), 2500, key) for key in ("given", "when", "then")}
    feature = (
        "Feature: "
        + clause_id
        + "\n\n  @covers_"
        + clause_id
        + "\n  Scenario: "
        + " ".join(promise.split())[:140]
        + "\n"
        + "".join(f"    {key.title()} {' '.join(value.split())}\n" for key, value in steps.items())
    )
    contract = f"# {clause_id}\n\n{promise}\n\nAccepted decision: `{decision_id}`.\n"
    if previous:
        contract += f"\nSupersedes revision `{identifier(previous)}`.\n"
    contract += f"\n[Executable example](../../specs/{clause_id}.feature)\n"
    return {f"docs/clauses/{clause_id}.md": contract, f"specs/{clause_id}.feature": feature}


class KnowledgeStore:
    """The caller verifies project membership. Readers can further narrow one source's audience.

    Git holds only team-safe files. Restricted source data and readers live in a private
    per-project receipt database. A local commit is visible as stored_locally. A remote
    binding publishes a review branch and waits for acceptance on the product's base.
    """

    def __init__(
        self,
        root,
        company,
        project,
        actor,
        *,
        member_ids=(),
        repository=None,
        remote=None,
        branch="main",
        decision_lookup=None,
    ):
        self.company, self.project = identifier(company), identifier(project)
        self.actor = short_text(actor, 255, "authenticated actor")
        self.members = set(member_ids or ())
        self.decision_lookup = decision_lookup
        self.branch = identifier(branch)
        self.remote = None
        self.github = None
        if remote:
            match = GITHUB.fullmatch(remote)
            if not match or any(x in (".", "..") for x in match.groups()):
                raise KnowledgeError("The repository binding must identify a GitHub project.")
            self.github = "/".join(match.groups())
            self.remote = f"https://github.com/{self.github}.git"
        elif repository:
            location = Path(repository)
            if not location.is_absolute():
                raise KnowledgeError("A local repository binding must be absolute.")
            self.remote = str(location.resolve(strict=True))
        base = Path(root).resolve()
        path = base
        for component in ("knowledge", self.company, self.project):
            path = path / component
            if path.is_symlink():
                raise KnowledgeError("Invalid project data directory.")
            path.mkdir(parents=True, mode=0o700, exist_ok=True)
        self.path = path
        self.git = path / "objects.git"
        self.database = path / "receipts.sqlite3"
        with self.lock(), self.connect() as db:
            if self.git.is_symlink() or self.database.is_symlink():
                raise KnowledgeError("Invalid project storage.")
            if not (self.git / "HEAD").is_file():
                subprocess.run(
                    ["git", "init", "--bare", "--quiet", str(self.git)],
                    check=True,
                    capture_output=True,
                    timeout=10,
                )
            db.executescript("""
                CREATE TABLE IF NOT EXISTS captures (
                    seq INTEGER PRIMARY KEY, source_id TEXT NOT NULL, revision TEXT NOT NULL, version TEXT,
                    previous TEXT, title TEXT NOT NULL, body TEXT NOT NULL, summary TEXT NOT NULL,
                    provenance TEXT NOT NULL, received TEXT NOT NULL, meeting_date TEXT,
                    readers TEXT, conclusions TEXT NOT NULL, commit_sha TEXT, status TEXT NOT NULL,
                    pr TEXT, published TEXT, failure TEXT, binding TEXT,
                    UNIQUE(source_id,revision), UNIQUE(source_id,version)
                );
                CREATE INDEX IF NOT EXISTS captures_source ON captures(source_id,seq);
            """)

    @contextlib.contextmanager
    def lock(self):
        with (self.path / "capture.lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    @contextlib.contextmanager
    def connect(self):
        db = sqlite3.connect(self.database, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def _git(self, *args, data=None, index=None, ok=(0,)):
        env = {
            "PATH": os.environ.get("PATH", os.defpath),
            "HOME": str(Path.home()),
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_AUTHOR_NAME": "Darkroom PM",
            "GIT_COMMITTER_NAME": "Darkroom PM",
            "GIT_AUTHOR_EMAIL": "pm@darkroom.invalid",
            "GIT_COMMITTER_EMAIL": "pm@darkroom.invalid",
        }
        # Credentials stay with the supervisor and can be supplied by its normal GitHub helper.
        for key in (
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "ALL_PROXY",
            "NO_PROXY",
            "http_proxy",
            "https_proxy",
            "all_proxy",
            "no_proxy",
            "SSL_CERT_FILE",
            "GIT_SSL_CAINFO",
            "XDG_CONFIG_HOME",
            "GH_CONFIG_DIR",
        ):
            if os.getenv(key):
                env[key] = os.environ[key]
        token = os.getenv("DARKROOM_GITHUB_TOKEN") or os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN")
        if index:
            env["GIT_INDEX_FILE"] = str(index)
        cmd = [
            "git",
            "--git-dir",
            str(self.git),
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            "http.followRedirects=false",
        ]
        if self.github and token:
            auth = base64.b64encode(("x-access-token:" + token).encode()).decode()
            env["DARKROOM_GIT_HEADER"] = "Authorization: Basic " + auth
            cmd += [
                "-c",
                "credential.helper=",
                "--config-env=http.https://github.com/.extraHeader=DARKROOM_GIT_HEADER",
            ]
        result = subprocess.run(cmd + list(args), input=data, capture_output=True, env=env, timeout=35)
        if result.returncode not in ok:
            raise KnowledgeError("Git could not complete the requested knowledge operation.", 503)
        return result.stdout.decode()

    def _blob(self, commit, path):
        out = self._git("ls-tree", commit, "--", path)
        if not out:
            return ""
        mode = out.split(maxsplit=1)[0]
        if mode not in ("100644", "100755"):
            raise KnowledgeError("A knowledge path collides with a non-file entry.", 409)
        return self._git("show", f"{commit}:{path}")

    def _commit_files(self, record, parent):
        files = self._files(record)
        guides = {
            "AGENTS.md": ("knowledge/AGENTS.md", "Project knowledge", "Project guide"),
            "knowledge/AGENTS.md": ("02_index/cards/AGENTS.md", "Meeting cards", "Knowledge"),
            "knowledge/02_index/AGENTS.md": ("cards/AGENTS.md", "Meeting cards", "Project index"),
            "knowledge/02_index/cards/AGENTS.md": (
                record["source_id"] + ".md",
                inline(self._public_title(record)),
                "Meeting cards",
            ),
        }
        for path, (link, title, heading) in guides.items():
            existing = self._blob(parent, path) if parent else ""
            files[path] = guide(existing, link, title, heading)
        with tempfile.TemporaryDirectory(dir=self.path) as temp:
            index = Path(temp) / "index"
            if parent:
                self._git("read-tree", parent, index=index)
            for path, content in files.items():
                oid = self._git("hash-object", "-w", "--stdin", data=content.encode()).strip()
                self._git("update-index", "--add", "--cacheinfo", f"100644,{oid},{path}", index=index)
            tree = self._git("write-tree", index=index).strip()
            if parent and tree == self._git("rev-parse", f"{parent}^{{tree}}").strip():
                return parent
            return self._git(
                "commit-tree",
                tree,
                *(("-p", parent) if parent else ()),
                data=f"Index source {record['source_id']} at {record['revision'][:12]}\n".encode(),
            ).strip()

    @staticmethod
    def _public_title(row):
        return "Meeting summary" if row["readers"] is not None else row["title"]

    @staticmethod
    def _paths(row):
        sid, revision = row["source_id"], row["revision"]
        source = f"knowledge/01_capture/meetings/{sid}/{revision}"
        card = f"knowledge/02_index/cards/{sid}"
        return source, card + ".md", card + "/" + revision + ".md"

    @staticmethod
    def _paragraphs(body):
        return [p.strip() for p in re.split(r"\n\s*\n", body.replace("\r\n", "\n")) if p.strip()]

    def _files(self, row):
        source, card, snapshot = self._paths(row)
        restricted = row["readers"] is not None
        title = self._public_title(row)
        text = f"# {inline(title)}\n\n{inline(row['summary'])}\n\n"
        files = {}
        if restricted:
            text += "This summary was approved for the project. Original access is restricted.\n"
        else:
            paragraphs = self._paragraphs(row["body"])
            source_link = f"../../01_capture/meetings/{row['source_id']}/{row['revision']}"
            text += f"Source: {inline(row['provenance'])}. Received {row['received']}. Verification: reported by source.\n\n"
            if row["meeting_date"]:
                text += f"Meeting date: {row['meeting_date']}.\n\n"
            if row["previous"]:
                text += f"Corrects [previous source](../../01_capture/meetings/{row['source_id']}/{row['previous']}.md).\n\n"
            notes = json.loads(row["conclusions"])
            for kind, heading in KINDS.items():
                section = [n for n in notes if n["kind"] == kind]
                if not section:
                    continue
                text += f"## {heading}\n\n"
                for n in section:
                    reference = (
                        f" · [Decision {n['decision_id']}]({n['decision_url']})"
                        if n.get("decision_url")
                        else ""
                    )
                    text += f"- {inline(n['text'])}{reference} · [¶{n['paragraph']}]({source_link}.md#p{n['paragraph']})\n"
                text += "\n"
            text += (
                f"[Original transcript]({source_link}.txt) · [Numbered paragraphs]({source_link}.md)\n"
            )
            files[source + ".txt"] = row["body"]
            files[source + ".md"] = (
                f"# {inline(title)}\n\n"
                + "\n\n".join(
                    f'<a id="p{i}"></a>\n\n**¶{i}.** {inline(p)}' for i, p in enumerate(paragraphs, 1)
                )
                + "\n"
            )
        files[card] = text
        files[snapshot] = text.replace("](../../01_capture/", "](../../../01_capture/")
        return files

    def _notes(self, body, conclusions):
        paragraphs = self._paragraphs(body)
        if not paragraphs:
            raise KnowledgeError("Provide at least one non-empty paragraph.")
        if not conclusions:
            notes = []
            for index, p in enumerate(paragraphs[:6], 1):
                kind = "observation"
                if "?" in p:
                    kind = "question"
                elif re.search(
                    r"\b(could|suggest|propos\w*|maybe|perhaps|предлага\w*|возможно)\b", p, re.IGNORECASE
                ):
                    kind = "proposal"
                notes.append({"kind": kind, "paragraph": index, "text": " ".join(p.split())[:300]})
            return notes
        if not isinstance(conclusions, (list, tuple)) or len(conclusions) > 60:
            raise KnowledgeError("A meeting accepts up to 60 cited conclusions.")
        notes = []
        for n in conclusions:
            if not isinstance(n, dict) or n.get("kind") not in KINDS:
                raise KnowledgeError("Unknown conclusion category.")
            i = n.get("paragraph")
            if type(i) is not int or i < 1 or i > len(paragraphs):
                raise KnowledgeError("A conclusion must cite an existing paragraph.")
            note = {
                "kind": n["kind"],
                "paragraph": i,
                "text": short_text(n.get("text"), 1400, "conclusion"),
            }
            if n.get("decision_id") or n["kind"] == "decision":
                note["decision_id"] = identifier(n.get("decision_id"))
                decision = self.decision_lookup(note["decision_id"]) if self.decision_lookup else None
                if not decision:
                    raise KnowledgeError("The referenced decision cannot be found in this project.", 404)
                if n["kind"] == "decision" and decision.get("status") != "answered":
                    raise KnowledgeError("An open choice must stay a proposal or question.", 409)
                if "run_id" in decision:
                    rid = identifier(decision["run_id"])
                    note["decision_url"] = f"/#/{self.company}/{self.project}/initiative/{rid}"
                if n["kind"] == "decision" and decision.get("answer"):
                    note["text"] = f"{decision['title']} — {decision['answer']}"
            notes.append(note)
        return notes

    def _can_read(self, row):
        return row["readers"] is None or self.actor in json.loads(row["readers"])

    def _one(self, db, sid, rev=None):
        sid = identifier(sid)
        if rev is None:
            row = db.execute(
                "SELECT * FROM captures WHERE source_id=? ORDER BY seq DESC LIMIT 1", (sid,)
            ).fetchone()
        else:
            if not isinstance(rev, str) or not REVISION.fullmatch(rev):
                raise KnowledgeError("Unknown source revision.", 404)
            row = db.execute(
                "SELECT * FROM captures WHERE source_id=? AND revision=?", (sid, rev)
            ).fetchone()
        if not row or (not self._can_read(row) and not row["summary"]):
            raise KnowledgeError("Source not found.", 404)
        return row

    def capture(
        self,
        title,
        text,
        *,
        source_id=None,
        version=None,
        previous=None,
        provenance="Founder submission",
        meeting_date=None,
        readers=None,
        approved_summary=None,
        conclusions=(),
    ):
        title = short_text(title, 160, "meeting title")
        short_text(text, 1_000_000, "transcript")
        provenance = short_text(provenance, 400, "source provenance")
        if meeting_date:
            try:
                dt.date.fromisoformat(meeting_date)
            except (TypeError, ValueError):
                raise KnowledgeError("Use the ISO meeting date YYYY-MM-DD.") from None
        if readers is not None:
            if not isinstance(readers, (list, tuple, set)) or not all(
                isinstance(p, str) for p in readers
            ):
                raise KnowledgeError("Select project members for the restricted source.")
            audience = set(readers)
            if self.actor not in audience or not audience <= (self.members | {self.actor}):
                raise KnowledgeError("The submitter and every reader must belong to the project.", 403)
            acl = json.dumps(sorted(audience))
            summary = short_text(approved_summary, 2500, "approved summary") if approved_summary else ""
        else:
            acl = None
            summary = (
                short_text(approved_summary, 2500, "summary")
                if approved_summary
                else " ".join(" ".join(p.split()) for p in self._paragraphs(text)[:3])[:560]
            )
        notes = self._notes(text, conclusions)
        version = identifier(version) if version else None
        digest = hashlib.sha256(text.encode()).hexdigest()
        sid = (
            identifier(source_id)
            if source_id
            else "meeting-" + hashlib.sha256((title + "\n" + text).encode()).hexdigest()[:24]
        )
        with self.lock():
            with self.connect() as db:
                current = db.execute(
                    "SELECT * FROM captures WHERE source_id=? ORDER BY seq DESC LIMIT 1", (sid,)
                ).fetchone()
                if current and (not self._can_read(current) or current["readers"] != acl):
                    raise KnowledgeError(
                        "This source's audience is fixed. Use the original access scope.", 403
                    )
                duplicate = db.execute(
                    "SELECT * FROM captures WHERE source_id=? AND (revision=? OR version=?)",
                    (sid, digest, version),
                ).fetchone()
                if duplicate:
                    if duplicate["revision"] != digest:
                        raise KnowledgeError("This source version already names different content.", 409)
                    if duplicate["seq"] != current["seq"] or duplicate["status"] in (
                        "published",
                        "restricted",
                    ):
                        return self._receipt(duplicate)
                else:
                    if (current and previous != current["revision"]) or (
                        not current and previous is not None
                    ):
                        raise KnowledgeError("A correction must name the current source revision.", 409)
                    db.execute(
                        """INSERT INTO captures (source_id,revision,version,previous,title,body,summary,provenance,
                       received,meeting_date,readers,conclusions,status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (
                            sid,
                            digest,
                            version,
                            previous,
                            title,
                            text,
                            summary,
                            provenance,
                            now(),
                            meeting_date,
                            acl,
                            json.dumps(notes),
                            "captured",
                        ),
                    )
            return self._finish(sid, digest)

    def _finish(self, sid, digest):
        with self.connect() as db:
            row = self._one(db, sid, digest)
            commit, pr, published = row["commit_sha"], row["pr"], row["published"]
            status, failure = row["status"], None
            try:
                if row["readers"] and not row["summary"]:
                    status = "restricted"
                else:
                    if not commit:
                        base = (
                            self._git("rev-parse", "--verify", "refs/heads/index", ok=(0, 128)).strip()
                            or None
                        )
                        commit = self._commit_files(row, base)
                        self._git("update-ref", "refs/heads/index", commit)
                    if self.remote:
                        if row["binding"] and row["binding"] != self.remote:
                            raise KnowledgeError("A different repository is already bound.", 409)
                        status, pr, published = self._publish(row)
                    else:
                        status = "stored_locally"
            except (KnowledgeError, OSError, subprocess.SubprocessError):
                status, failure = (
                    "failed",
                    "Could not store the card in its target repository. Retry this same source after access or storage is restored.",
                )
            db.execute(
                "UPDATE captures SET commit_sha=?,status=?,pr=?,published=?,failure=?,binding=COALESCE(binding,?) WHERE seq=?",
                (commit, status, pr, published, failure, self.remote, row["seq"]),
            )
            return self._receipt(self._one(db, sid, digest))

    def _publish(self, row):
        # A protected branch may require independent sign-off. Publish only a review branch.
        self._git(
            "fetch",
            "--quiet",
            "--no-tags",
            self.remote,
            f"refs/heads/{self.branch}:refs/remotes/product/base",
        )
        parent = self._git("rev-parse", "refs/remotes/product/base").strip()
        _, _, snapshot = self._paths(row)
        if self._blob(parent, snapshot) == self._files(row)[snapshot]:
            return "published", row["pr"], parent
        branch = f"darkroom/meeting/{row['source_id']}/{row['revision'][:16]}"
        found = self._git("ls-remote", self.remote, f"refs/heads/{branch}").strip()
        if not found:
            commit = self._commit_files(row, parent)
            self._git("push", "--quiet", self.remote, f"{commit}:refs/heads/{branch}")
        else:
            self._git("fetch", "--quiet", "--no-tags", self.remote, f"refs/heads/{branch}")
            commit = self._git("rev-parse", "FETCH_HEAD").strip()
            if self._blob(commit, snapshot) != self._files(row)[snapshot]:
                raise KnowledgeError("The review branch contains a different card.", 409)
        if self.github:
            return "awaiting_merge", self._pull_request(branch, row), None
        return "awaiting_merge", None, None

    def _pull_request(self, branch, row):
        repo = {"full_name": self.github, "default_branch": self.branch}
        provider = GitHub()
        query = urlencode(
            {"head": self.github.split("/")[0] + ":" + branch, "base": self.branch, "state": "all"}
        )
        try:
            pulls = provider.api(f"/repos/{self.github}/pulls?" + query)
            if pulls:
                if pulls[0]["state"] == "closed":
                    raise KnowledgeError("The knowledge change is no longer open for acceptance.", 409)
                return pulls[0]["html_url"]
            return provider.pr(repo, branch, "Index " + self._public_title(row))
        except ProvisionError as exc:
            raise KnowledgeError("GitHub could not open the knowledge review.", exc.code) from None

    def _receipt(self, row):
        authorized = self._can_read(row)
        source, card, _ = self._paths(row)
        entry = f"/api/projects/{self.project}/knowledge/"
        complete = (
            row["status"] in ("stored_locally", "awaiting_merge", "published") and row["commit_sha"]
        )
        return {
            "source_id": row["source_id"],
            "revision": row["revision"],
            "previous": row["previous"],
            "title": row["title"] if authorized else self._public_title(row),
            "summary": row["summary"],
            "received": row["received"],
            "meeting_date": row["meeting_date"] if authorized else None,
            "status": row["status"],
            "verification": "reported by source",
            "commit": row["commit_sha"],
            "published_commit": row["published"],
            "pull_request": row["pr"],
            "error": row["failure"],
            "audience": "restricted" if row["readers"] else "project",
            "card_path": card if complete else None,
            "card_url": entry + "files/" + row["commit_sha"] + "/" + card if complete else None,
            "source_url": entry + "sources/" + row["source_id"] + "/" + row["revision"]
            if authorized
            else None,
        }

    def refresh(self, source_id):
        with self.lock():
            with self.connect() as db:
                row = self._one(db, source_id)
                if not self._can_read(row):
                    raise KnowledgeError("Only a source reader can resubmit the capture.", 403)
            return self._finish(source_id, row["revision"])

    def meetings(self):
        with self.connect() as db:
            rows = db.execute("""SELECT * FROM captures WHERE seq IN (SELECT MAX(seq) FROM captures GROUP BY source_id)
                            ORDER BY seq DESC""").fetchall()
            return [self._receipt(row) for row in rows if self._can_read(row) or row["summary"]]

    def meeting(self, source_id, revision=None):
        with self.connect() as db:
            return self._receipt(self._one(db, source_id, revision))

    def source(self, source_id, revision):
        with self.connect() as db:
            row = self._one(db, source_id, revision)
            if not self._can_read(row):
                raise KnowledgeError("Source not found.", 404)
            return row["body"]

    def read_file(self, commit, path):
        if (
            not isinstance(commit, str)
            or not COMMIT.fullmatch(commit)
            or not isinstance(path, str)
            or not SIMPLE.fullmatch(path)
            or ".." in path.split("/")
            or not (path == "AGENTS.md" or path.startswith("knowledge/"))
        ):
            raise KnowledgeError("Invalid knowledge citation.", 404)
        with self.connect() as db:
            rows = db.execute("SELECT * FROM captures WHERE commit_sha=?", (commit,)).fetchall()
            if not rows:
                raise KnowledgeError("Knowledge revision not found.", 404)
            if path in (
                "AGENTS.md",
                "knowledge/AGENTS.md",
                "knowledge/02_index/AGENTS.md",
                "knowledge/02_index/cards/AGENTS.md",
            ):
                return self._blob(commit, path)
            # A newer checkout also contains immutable source passages cited by older cards.
            parts = path.split("/")
            if parts[:3] == ["knowledge", "01_capture", "meetings"] and len(parts) == 5:
                sid = parts[3]
            elif parts[:3] == ["knowledge", "02_index", "cards"] and len(parts) in (4, 5):
                sid = parts[3].removesuffix(".md") if len(parts) == 4 else parts[3]
            else:
                raise KnowledgeError("Unknown knowledge path.", 404)
            for row in db.execute("SELECT * FROM captures WHERE source_id=?", (sid,)):
                source, card, snapshot = self._paths(row)
                safe = path in (card, snapshot) and (self._can_read(row) or row["summary"])
                safe = safe or (row["readers"] is None and path in (source + ".txt", source + ".md"))
                if safe:
                    blob = self._blob(commit, path)
                    if blob:
                        return blob
        raise KnowledgeError("Knowledge citation not found.", 404)

    def context(self, query, limit=4):
        words = set(re.findall(r"\w+", short_text(query, 5000, "lookup").casefold()))
        scored = []
        for entry in self.meetings():
            terms = set(re.findall(r"\w+", (entry["title"] + " " + entry["summary"]).casefold()))
            score = len(terms & words)
            if score:
                scored.append((score, entry))
        scored.sort(key=lambda x: -x[0])
        return [entry for _, entry in scored[: min(15, max(0, int(limit)))]]


def project_store(root, db, company, project, actor, *, member_ids=()):
    """Open only the product repository bound by the provisioner for this tenant."""
    from .engine import Engine
    from .provision import Provisioner

    provider = Provisioner(db)
    binding = provider.status(company, project)["resources"].get("repository", {})
    target = {}
    if binding.get("status") == "ready":
        target["branch"] = binding.get("default_branch", "main")
        if binding.get("backend") == "local_git":
            configured = os.environ.get("DARKROOM_LOCAL_GIT_PILOT")
            location = os.environ.get("DARKROOM_PRODUCT_REPO_ROOT", "")
            if configured != f"{company}/{project}" or not Path(location).is_absolute():
                raise KnowledgeError(
                    "The private product repository is not available for this project.", 503
                )
            directory = LocalProductGit(location, (company, project)).directory
            marker = directory / "darkroom-project-id"
            if directory.is_symlink() or not marker.is_file() or marker.read_text() != binding.get("id"):
                raise KnowledgeError(
                    "The private repository could not be verified for this project.", 503
                )
            target["repository"] = directory
        else:
            url = binding.get("url")
            if (
                not url
                or not GITHUB.fullmatch(url)
                or url != "https://github.com/" + str(binding.get("full_name", ""))
            ):
                raise KnowledgeError("The assigned GitHub repository binding is invalid.", 503)
            target["remote"] = url

    def decision_lookup(decision_id):
        Engine(db)  # A new project may not yet have an initiative.
        row = db.execute(
            """SELECT d.id, d.run_id, d.title, d.answer, d.status FROM dr_decisions d
               JOIN dr_runs r ON r.id=d.run_id WHERE r.company=? AND r.project=? AND d.id=?""",
            (company, project, decision_id),
        ).fetchone()
        return dict(row) if row else None

    return KnowledgeStore(
        root, company, project, actor, member_ids=member_ids, decision_lookup=decision_lookup, **target
    )
