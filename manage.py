"""Operator commands for a single persistent IPO Atlas deployment."""

import argparse
from contextlib import closing
from getpass import getpass
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import market
import storage
import updates
import workspace


def backup(destination):
    destination = destination.resolve()
    if destination.exists():
        raise ValueError("Choose a new backup directory.")
    if destination.is_relative_to(storage.ROOT / "static"):
        raise ValueError("Choose a location outside the public assets.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with storage.collector_lock(), tempfile.TemporaryDirectory(
        dir=destination.parent
    ) as working:
        staged = Path(working) / "snapshot"
        staged.mkdir(mode=0o700)
        with storage.connection() as db, closing(
            sqlite3.connect(staged / "documents.sqlite")
        ) as target:
            db.backup(target)
        for source in (market.DATA, updates.STATE):
            if source.exists():
                shutil.copyfile(source, staged / source.name)
        manifest = {}
        for path in staged.iterdir():
            with path.open("rb") as stream:
                manifest[path.name] = hashlib.file_digest(stream, "sha256").hexdigest()
        storage.atomic_json(staged / "manifest.json", manifest)
        staged.rename(destination)
    print("Backup complete:", destination)


def restore(source):
    if storage.DIRECTORY.exists() and any(storage.DIRECTORY.iterdir()):
        raise ValueError(
            "Restore into an empty IPO_DATA_DIR so existing research is preserved."
        )
    checks = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    allowed = {"documents.sqlite", market.DATA.name, updates.STATE.name}
    if "documents.sqlite" not in checks or not set(checks) <= allowed:
        raise ValueError("The backup does not match the configured data source.")
    storage.DIRECTORY.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=storage.DIRECTORY.parent) as working:
        staged = Path(working) / "recovered"
        staged.mkdir(mode=0o700)
        for name, digest in checks.items():
            copied = staged / name
            shutil.copyfile(source / name, copied)
            with copied.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                    raise ValueError("Backup integrity check failed.")
        with closing(sqlite3.connect(staged / "documents.sqlite")) as db:
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("Database integrity check failed.")
        if storage.DIRECTORY.exists():
            storage.DIRECTORY.rmdir()
        staged.rename(storage.DIRECTORY)
    print("Backup restored:", storage.DIRECTORY)


def claim_legacy():
    storage.initialize()
    ident = workspace.resolve_key(getpass("Destination workspace access key: "))
    if not ident:
        raise ValueError("Unrecognized workspace key.")
    with storage.connection() as db:
        count = db.execute(
            "UPDATE docs SET owner=? WHERE owner='legacy'", (ident,)
        ).rowcount
    print("Recovered private documents:", count)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    sub.add_parser("refresh")
    sub.add_parser("status")
    sub.add_parser("claim-legacy")
    sub.add_parser("backup").add_argument("directory", type=Path)
    sub.add_parser("restore").add_argument("directory", type=Path)
    args = cli.parse_args()
    try:
        if args.command == "refresh":
            state = updates.refresh_once(force=True)
            print(state["outcome"])
            if state["outcome"] == "failed":
                raise SystemExit(1)
        elif args.command == "status":
            print(json.dumps(updates.status(), indent=2))
        elif args.command == "backup":
            backup(args.directory)
        elif args.command == "restore":
            restore(args.directory)
        else:
            claim_legacy()
    except (ValueError, OSError, storage.CollectorBusy) as exc:
        cli.exit(1, str(exc) + "\n")
