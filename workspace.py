"""Private workspaces use a signed browser session and an optional portable access key."""

from datetime import datetime, timezone
import hashlib
import re
import secrets
from urllib.parse import urlparse
from flask import Blueprint, abort, jsonify, request, session
import storage

routes = Blueprint("workspace", __name__)


def owner():
    if "workspace" not in session:
        session.permanent = True
        session["workspace"] = secrets.token_urlsafe(24)
    return session["workspace"]


def data():
    value = request.get_json(silent=True)
    if not isinstance(value, dict):
        raise ValueError("Send a JSON object.")
    return value


def snapshot():
    ident = owner()
    with storage.connection() as db:
        watch = [
            r[0]
            for r in db.execute(
                "SELECT issue FROM bookmarks WHERE owner=? ORDER BY rowid", (ident,)
            )
        ]
        notes = {}
        for r in db.execute(
            "SELECT * FROM notes WHERE owner=? ORDER BY created DESC,id DESC", (ident,)
        ):
            notes.setdefault(r["issue"], []).append(
                {
                    "id": r["id"],
                    "text": r["claim"],
                    "url": r["url"],
                    "date": r["created"],
                }
            )
        portable = bool(
            db.execute("SELECT 1 FROM recovery WHERE owner=?", (ident,)).fetchone()
        )
    return {"watch": watch, "notes": notes, "portable": portable}


def valid_issue(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,140}", value):
        raise ValueError("Invalid issuer.")
    return value


def claim_values(text, url):
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 1500:
        raise ValueError("Enter a claim of up to 1,500 characters.")
    if (
        not isinstance(url, str)
        or len(url) > 2048
        or urlparse(url).scheme not in ("https", "http")
        or not urlparse(url).hostname
    ):
        raise ValueError("Enter an HTTP or HTTPS source link.")
    return text.strip(), url


@routes.get("/api/workspace")
def current():
    return jsonify(snapshot())


@routes.post("/api/workspace/key")
def new_key():
    key = "atlas_" + secrets.token_urlsafe(32)
    with storage.connection() as db:
        db.execute(
            "INSERT INTO recovery(owner,digest) VALUES(?,?) ON CONFLICT(owner) DO UPDATE SET digest=excluded.digest",
            (owner(), hashlib.sha256(key.encode()).hexdigest()),
        )
    return jsonify(key=key)


def resolve_key(key):
    if not isinstance(key, str) or not 16 <= len(key) <= 100:
        return None
    with storage.connection() as db:
        row = db.execute(
            "SELECT owner FROM recovery WHERE digest=?",
            (hashlib.sha256(key.strip().encode()).hexdigest(),),
        ).fetchone()
    return row[0] if row else None


@routes.post("/api/workspace/open")
def restore():
    ident = resolve_key(data().get("key"))
    if not ident:
        abort(401, "That workspace key was not recognized.")
    session.clear()
    session.permanent = True
    session["workspace"] = ident
    return jsonify(snapshot())


@routes.post("/api/workspace/leave")
def leave():
    session.clear()
    return jsonify(snapshot())


@routes.route("/api/workspace/watch/<key>", methods=["PUT", "DELETE"])
def bookmark(key):
    valid_issue(key)
    with storage.connection() as db:
        if request.method == "PUT":
            db.execute("INSERT OR IGNORE INTO bookmarks VALUES(?,?)", (owner(), key))
        else:
            db.execute(
                "DELETE FROM bookmarks WHERE owner=? AND issue=?", (owner(), key)
            )
    return jsonify(snapshot())


@routes.post("/api/workspace/notes/<key>")
def add_note(key):
    valid_issue(key)
    payload = data()
    text, url = claim_values(payload.get("text"), payload.get("url"))
    with storage.connection() as db:
        db.execute(
            "INSERT INTO notes VALUES(?,?,?,?,?,?)",
            (
                secrets.token_hex(12),
                owner(),
                key,
                text,
                url,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
    return jsonify(snapshot())


@routes.delete("/api/workspace/notes/<note>")
def delete_note(note):
    with storage.connection() as db:
        db.execute("DELETE FROM notes WHERE owner=? AND id=?", (owner(), note))
    return jsonify(snapshot())


@routes.post("/api/workspace/import")
def migrate_browser():
    payload = data()
    watch = payload.get("watch", [])
    groups = payload.get("notes", {})
    if (
        not isinstance(watch, list)
        or not isinstance(groups, dict)
        or len(watch) > 2000
        or len(groups) > 2000
    ):
        raise ValueError("Invalid browser workspace.")
    ident = owner()
    with storage.connection() as db:
        for key in watch:
            db.execute(
                "INSERT OR IGNORE INTO bookmarks VALUES(?,?)", (ident, valid_issue(key))
            )
        for key, rows in groups.items():
            valid_issue(key)
            if not isinstance(rows, list):
                raise ValueError("Invalid saved notes.")
            for row in rows:
                if not isinstance(row, dict):
                    raise ValueError("Invalid saved note.")
                text, url = claim_values(row.get("text"), row.get("url"))
                stamp = datetime.fromisoformat(
                    row["date"].replace("Z", "+00:00")
                ).isoformat()
                note = hashlib.sha256(
                    "\0".join((ident, key, text, url, stamp)).encode()
                ).hexdigest()[:24]
                db.execute(
                    "INSERT OR IGNORE INTO notes VALUES(?,?,?,?,?,?)",
                    (note, ident, key, text, url, stamp),
                )
    return jsonify(snapshot())
