"""Offline factory operator commands. Run on the host that owns DARKROOM_DATA."""

import argparse
import contextlib
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from . import db, recovery


def _ticket(args):
    from .identity import create_ticket, email_address, invited_person, public_origin

    origin = public_origin()
    if not origin:
        raise ValueError("Configure DARKROOM_ORIGIN before issuing a link.")
    if not args.output and not sys.stdout.isatty():
        raise ValueError("Use --output with a new private filename or run in an interactive terminal.")
    address = email_address(args.email)
    # Reserve the destination before replacing any previously issued ticket.
    if args.output:
        descriptor = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        sink = os.fdopen(descriptor, "w")
    else:
        sink = contextlib.nullcontext(sys.stdout)
    try:
        with sink as output:
            db.initialize()
            with contextlib.closing(db.connect()) as conn:
                if args.command == "setup-ticket":
                    with db.write(conn):
                        invited_person(conn, address, owner=True)
                token = create_ticket(conn, address)
            prefix = "/factory" if Path("/etc/nginx/conf.d/darkroom.conf").is_file() else ""
            output.write(origin + prefix + "/#ticket=" + token + "\n")
    except BaseException:
        if args.output:
            args.output.unlink(missing_ok=True)
        raise
    if args.output:
        print("One-time link written to the private output file. It expires in 15 minutes.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, description in [
        ("setup-ticket", "Grant operator access and issue a one-time setup link."),
        ("login-ticket", "Issue a one-time link to an existing member or operator."),
    ]:
        command = commands.add_parser(name, help=description)
        command.add_argument("email")
        command.add_argument(
            "--output", type=Path, help="New private file, mode 0600. Default: interactive terminal."
        )
    backup = commands.add_parser("backup", help="Create a verified, private offline checkpoint.")
    backup.add_argument("destination", type=Path)
    verify = commands.add_parser("verify", help="Verify integrity of a private checkpoint.")
    verify.add_argument("snapshot", type=Path)
    restore = commands.add_parser("restore", help="Restore to a new directory with paid execution paused.")
    restore.add_argument("snapshot", type=Path)
    restore.add_argument("destination", type=Path)
    commands.add_parser("recovery-status", help="Show outstanding operations for the selected local state.")
    commands.add_parser(
        "reconcile-deployments",
        help="Look up pending Vercel deployments by their stored operation IDs in a paused restore.",
    )
    promote = commands.add_parser(
        "recovery-resume", help="Enable a reconciled restore after retiring its previous writer."
    )
    promote.add_argument("--source-retired", action="store_true", required=True)
    promote.add_argument(
        "--evidence",
        required=True,
        help="Operator reconciliation reference covering checkpoint through now.",
    )
    serve = commands.add_parser("serve-lock", help="Hold the application maintenance lock for a command.")
    serve.add_argument("service", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        if args.command in ("setup-ticket", "login-ticket"):
            with recovery.running(db.root()):
                _ticket(args)
        elif args.command == "backup":
            product_git = os.environ.get("DARKROOM_PRODUCT_REPO_ROOT")
            if os.environ.get("DARKROOM_LOCAL_GIT_PILOT") and not product_git:
                raise ValueError("Select the local pilot Git directory before backup.")
            result = recovery.backup(db.root(), args.destination, product_git)
            print(f"Verified private checkpoint with {len(result['files'])} files.")
        elif args.command == "verify":
            result = recovery.verify(args.snapshot)
            print(f"Checkpoint verified: {len(result['files'])} files.")
        elif args.command == "restore":
            result = recovery.restore(args.snapshot, args.destination)
            print(json.dumps(result, indent=2))
        elif args.command == "recovery-status":
            database = (db.root() / "factory.sqlite3").resolve()
            with contextlib.closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as conn:
                print(json.dumps(recovery.status(conn), indent=2))
        elif args.command == "reconcile-deployments":
            print(json.dumps(recovery.reconcile_deployments(db.root()), indent=2))
        elif args.command == "recovery-resume":
            print(json.dumps(recovery.resume(db.root(), args.evidence, args.source_retired), indent=2))
        else:
            service = args.service[1:] if args.service[:1] == ["--"] else args.service
            if not service:
                raise ValueError("Supply the factory service or worker command to run.")
            with recovery.running(db.root()):
                return subprocess.call(service)
    except (OSError, sqlite3.Error, ValueError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"Operator command failed: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
