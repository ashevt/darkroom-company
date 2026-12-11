"""Verified local adoption and owner-approved practice transfer between companies."""

import hashlib
import json
import re
import time
import uuid

from .knowledge import COMMIT, KnowledgeError, identifier, short_text
from .ledger import atomic
from .product_providers import product_file

PRIVATE_PATTERN = re.compile(
    r"(?i)(?:https?://|www\.|[/\\](?:api|home|Users|knowledge|workspace)/|"
    r"\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b|-----BEGIN [A-Z ]*PRIVATE KEY|"
    r"\b(?:sk[-_]|gh[pousr]_|github_pat_|sb_secret_|AKIA)[a-z0-9_-]{12,}|"
    r"[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}|"
    r"\b(?:api[-_ ]?key|password|secret|bearer|authorization|token)\s*[:=]\s*\S+)"
)

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS practice_shares(
      id TEXT PRIMARY KEY,company TEXT,project TEXT,recipient TEXT,request_key TEXT,owner TEXT,
      title TEXT,method TEXT,approved_at REAL,revoked_at REAL, UNIQUE(company,project,request_key))""",
    """CREATE TABLE IF NOT EXISTS practice_adoptions(
      id TEXT PRIMARY KEY,company TEXT,project TEXT,request_key TEXT,digest TEXT,
      owner TEXT,receipt TEXT,accepted_at REAL, UNIQUE(company,project,request_key))""",
)


class Practices:
    def __init__(self, db, company, project):
        self.db = db
        self.scope = identifier(company), identifier(project)
        for statement in SCHEMA:
            db.execute(statement)

    def shared(self):
        # This projection is the sole cross-company read; never join a source or reveal the grant's owner.
        rows = self.db.execute(
            """SELECT id,title,method,approved_at FROM practice_shares
            WHERE recipient=? AND revoked_at IS NULL ORDER BY approved_at DESC""",
            (self.scope[0],),
        )
        result = []
        for row in rows:
            entry = dict(row)
            entry["revision"] = hashlib.sha256(
                json.dumps([entry["id"], entry["title"], entry["method"]]).encode()
            ).hexdigest()
            result.append(entry)
        return result

    def shared_card(self, share_id):
        for item in self.shared():
            if item["id"] == share_id:
                return item
        raise KnowledgeError("Shared practice not found.", 404)

    def outgoing(self):
        rows = self.db.execute(
            """SELECT id,title,method,recipient,approved_at,revoked_at FROM practice_shares
            WHERE company=? AND project=? ORDER BY approved_at DESC""",
            self.scope,
        )
        return [dict(row) for row in rows]

    def share(self, recipient, title, method, request_key, owner):
        recipient, request_key = identifier(recipient), identifier(request_key)
        title, method = (
            short_text(title, 100, "method title"),
            short_text(method, 2000, "approved method"),
        )
        if recipient == self.scope[0] or PRIVATE_PATTERN.search(title + "\n" + method):
            raise KnowledgeError(
                "Share a standalone description with another company. Remove links, personal IDs and credentials."
            )
        with atomic(self.db):
            rid = str(uuid.uuid4())
            self.db.execute(
                """INSERT INTO practice_shares VALUES(?,?,?,?,?,?,?,?,?,NULL)
                ON CONFLICT(company,project,request_key) DO NOTHING""",
                (rid, *self.scope, recipient, request_key, owner, title, method, time.time()),
            )
            row = self.db.execute(
                """SELECT * FROM practice_shares WHERE company=? AND project=? AND request_key=?""",
                (*self.scope, request_key),
            ).fetchone()
            if (row["recipient"], row["title"], row["method"]) != (recipient, title, method):
                raise KnowledgeError("This request already approved a different description.", 409)
            return {
                key: row[key]
                for key in ("id", "recipient", "title", "method", "approved_at", "revoked_at")
            }

    def revoke(self, share_id, owner):
        with atomic(self.db):
            row = self.db.execute(
                """SELECT revoked_at FROM practice_shares WHERE company=? AND project=? AND id=?""",
                (*self.scope, identifier(share_id)),
            ).fetchone()
            if not row:
                raise KnowledgeError("Practice grant not found.", 404)
            if row["revoked_at"] is None:
                self.db.execute(
                    "UPDATE practice_shares SET revoked_at=? WHERE id=?", (time.time(), share_id)
                )
        return {"id": share_id, "revoked": True}

    def adoptions(self):
        return [
            json.loads(row[0])
            for row in self.db.execute(
                """SELECT receipt FROM practice_adoptions
            WHERE company=? AND project=? ORDER BY accepted_at DESC""",
                self.scope,
            )
        ]

    def adopt(self, data, owner, lookup_source, snapshot):
        """An authorized owner records a manual verification at an existing product revision."""
        key = identifier(data.get("request_key"))
        revision = data.get("revision")
        if not isinstance(revision, str) or not COMMIT.fullmatch(revision):
            raise KnowledgeError("Pin the 40-character Git revision that implements the practice.")
        paths = [data.get("changed_path"), data.get("verification_path")]
        if not all(product_file(path) for path in paths) or paths[0] == paths[1]:
            raise KnowledgeError(
                "Choose the changed file and a separate verification file in this project."
            )
        result = short_text(data.get("result"), 1500, "verification outcome")
        sid, source_revision = identifier(data.get("source_id")), identifier(data.get("source_revision"))
        signature = hashlib.sha256(
            json.dumps([sid, source_revision, revision, *paths, result]).encode()
        ).hexdigest()

        def existing():
            row = self.db.execute(
                """SELECT digest, receipt FROM practice_adoptions WHERE company=? AND project=?
                AND request_key=?""",
                (*self.scope, key),
            ).fetchone()
            if row:
                if row["digest"] != signature:
                    raise KnowledgeError("This request already verified another adoption.", 409)
                return json.loads(row["receipt"])

        previous = existing()
        if previous:
            return previous
        if data.get("source_type") == "shared_practice":
            source = self.shared_card(sid)
            source["card_url"] = f"/api/projects/{self.scope[1]}/knowledge/practices/shared/{sid}"
        else:
            source = lookup_source(sid, source_revision)
        if not source.get("card_url") or source["revision"] != source_revision:
            raise KnowledgeError("Select the team's indexed source revision.", 409)
        tree = snapshot(revision)
        if tree.get("revision") != revision or not all(path in tree["files"] for path in paths):
            raise KnowledgeError("Both files must exist at the specified project revision.", 409)
        with atomic(self.db):
            previous = existing()
            if previous:
                return previous
            receipt = {
                "id": str(uuid.uuid4()),
                "source_card": source["card_url"],
                "source_revision": source_revision,
                "revision": revision,
                "changed_path": paths[0],
                "verification_path": paths[1],
                "result": result,
                "verified_by": owner,
                "verified_at": time.time(),
                "verification_method": "owner_attestation",
            }
            self.db.execute(
                "INSERT INTO practice_adoptions VALUES(?,?,?,?,?,?,?,?)",
                (
                    receipt["id"],
                    *self.scope,
                    key,
                    signature,
                    owner,
                    json.dumps(receipt),
                    receipt["verified_at"],
                ),
            )
        return receipt
