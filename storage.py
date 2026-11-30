"""Durable service state shared by the web server and the market collector."""

from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import secrets
import sqlite3
import tempfile

ROOT = Path(__file__).resolve().parent
DIRECTORY = Path(os.getenv("IPO_DATA_DIR", ROOT / ".local")).expanduser().resolve()
DATABASE = DIRECTORY / "documents.sqlite"
PUBLIC = "public"
PRODUCTION = os.getenv("IPO_ENV", "local").lower() == "production"


@contextmanager
def connection():
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DATABASE, timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        yield db


def initialize():
    with connection() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        db.execute(
            "INSERT OR IGNORE INTO settings VALUES ('session-secret', ?)",
            (secrets.token_hex(48),),
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS recovery (owner TEXT PRIMARY KEY, digest TEXT UNIQUE NOT NULL)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS bookmarks (owner TEXT, issue TEXT, PRIMARY KEY(owner,issue))"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS notes (id TEXT PRIMARY KEY, owner TEXT NOT NULL, issue TEXT NOT NULL, claim TEXT NOT NULL, url TEXT NOT NULL, created TEXT NOT NULL)"
        )
        db.execute("CREATE INDEX IF NOT EXISTS owner_notes ON notes(owner, created)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS docs (id TEXT PRIMARY KEY, name TEXT, issue TEXT, created TEXT, source TEXT, summary TEXT, pages BLOB, owner TEXT NOT NULL DEFAULT 'legacy')"
        )
        if "owner" not in {r["name"] for r in db.execute("PRAGMA table_info(docs)")}:
            db.execute(
                "ALTER TABLE docs ADD COLUMN owner TEXT NOT NULL DEFAULT 'legacy'"
            )
        db.execute("CREATE INDEX IF NOT EXISTS owner_docs ON docs(owner,created)")
        return db.execute(
            "SELECT value FROM settings WHERE key='session-secret'"
        ).fetchone()[0]


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(
                data, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            )
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


class CollectorBusy(RuntimeError):
    pass


@contextmanager
def collector_lock():
    # A separate SQLite file lets a long network refresh coexist with private writes.
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DIRECTORY / "collector-lock.sqlite", timeout=0)) as db:
        try:
            db.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise CollectorBusy("A market update is already in progress.") from exc
            raise
        try:
            yield
        finally:
            db.rollback()
