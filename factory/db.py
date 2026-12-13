"""Persistent factory control plane. Provider secrets are injected at runtime."""

import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path


def root():
    path = Path(os.environ.get("DARKROOM_DATA", "~/.local/share/darkroom")).expanduser()
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def connect():
    db = sqlite3.connect(
        root() / "factory.sqlite3", timeout=30, check_same_thread=False
    )
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=30000")
    return db


def initialize():
    with connect() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""
        CREATE TABLE IF NOT EXISTS people (
            id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
            subject TEXT UNIQUE, operator INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS sessions (
            digest TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES people(id),
            csrf TEXT NOT NULL, expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS oauth_states (
            digest TEXT PRIMARY KEY, nonce TEXT NOT NULL, verifier TEXT NOT NULL, expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS board_joins (
            digest TEXT PRIMARY KEY, email TEXT NOT NULL, subject TEXT NOT NULL,
            name TEXT NOT NULL, expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS board_routes (
            state TEXT PRIMARY KEY REFERENCES oauth_states(digest) ON DELETE CASCADE, path TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS board_identities (
            person TEXT PRIMARY KEY REFERENCES people(id), native_id TEXT NOT NULL UNIQUE);
        CREATE TABLE IF NOT EXISTS board_sessions (
            session TEXT PRIMARY KEY REFERENCES sessions(digest) ON DELETE CASCADE, cookie_digest TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tickets (
            digest TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES people(id), expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS companies (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, creator TEXT NOT NULL REFERENCES people(id),
            request_key TEXT NOT NULL, created REAL NOT NULL, UNIQUE(creator,request_key));
        CREATE TABLE IF NOT EXISTS company_members (
            company TEXT NOT NULL REFERENCES companies(id), user_id TEXT NOT NULL REFERENCES people(id),
            role TEXT NOT NULL, PRIMARY KEY(company,user_id));
        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY, company TEXT NOT NULL REFERENCES companies(id), name TEXT NOT NULL,
            request_key TEXT NOT NULL, created REAL NOT NULL, retired INTEGER NOT NULL DEFAULT 0,
            UNIQUE(company,request_key));
        CREATE TABLE IF NOT EXISTS project_members (
            project TEXT NOT NULL REFERENCES projects(id), user_id TEXT NOT NULL REFERENCES people(id),
            role TEXT NOT NULL, PRIMARY KEY(project,user_id));
        CREATE TABLE IF NOT EXISTS project_exclusions (
            project TEXT NOT NULL REFERENCES projects(id), user_id TEXT NOT NULL REFERENCES people(id),
            PRIMARY KEY(project,user_id));
        CREATE TABLE IF NOT EXISTS setup_jobs (
            project TEXT PRIMARY KEY REFERENCES projects(id), status TEXT NOT NULL DEFAULT 'queued',
            lease TEXT, expires REAL, detail TEXT NOT NULL DEFAULT '', updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS mirrors (
            project TEXT NOT NULL REFERENCES projects(id), local_key TEXT NOT NULL,
            remote_id TEXT NOT NULL, PRIMARY KEY(project,local_key));
        CREATE TABLE IF NOT EXISTS restore_grants (
            project TEXT NOT NULL, request_key TEXT NOT NULL, revision TEXT NOT NULL, actor TEXT NOT NULL,
            reason TEXT NOT NULL, PRIMARY KEY(project,request_key));
        CREATE TABLE IF NOT EXISTS release_grants (
            project TEXT NOT NULL, revision TEXT NOT NULL, actor TEXT NOT NULL, reason TEXT NOT NULL,
            PRIMARY KEY(project,revision));
        CREATE TABLE IF NOT EXISTS routine_config (
            id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id), name TEXT NOT NULL,
            reviewer TEXT NOT NULL DEFAULT '', request_key TEXT NOT NULL, UNIQUE(project,request_key));
        CREATE TABLE IF NOT EXISTS portal_events (
            id INTEGER PRIMARY KEY, company TEXT NOT NULL, project TEXT, actor TEXT NOT NULL,
            kind TEXT NOT NULL, target TEXT NOT NULL, at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS run_index (
            id TEXT PRIMARY KEY, company TEXT NOT NULL REFERENCES companies(id),
            project TEXT NOT NULL REFERENCES projects(id), title TEXT NOT NULL,
            routine TEXT REFERENCES routine_config(id), reviewer TEXT, created REAL NOT NULL);
        """)
        if "prompt" not in {
            col[1] for col in db.execute("PRAGMA table_info(routine_config)")
        }:
            db.execute(
                "ALTER TABLE routine_config ADD COLUMN prompt TEXT NOT NULL DEFAULT ''"
            )


def uid():
    return str(uuid.uuid4())


def audit(db, company, project, actor, kind, target):
    db.execute(
        "INSERT INTO portal_events(company,project,actor,kind,target,at) VALUES(?,?,?,?,?,?)",
        (company, project, actor, kind, target, time.time()),
    )


@contextmanager
def write(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        db.rollback()
        raise
    else:
        db.commit()
