"""IPO Atlas research terminal. Run with python app.py."""

from datetime import datetime, timedelta
from pathlib import Path
from threading import Lock, BoundedSemaphore, Thread
from urllib.parse import quote
from xml.etree import ElementTree
from email.utils import parsedate_to_datetime
import json
import gzip
import secrets
import logging
from functools import lru_cache
from contextlib import contextmanager
import math
import os
import time
import requests
from flask import Flask, jsonify, request, send_from_directory, abort, Response
from werkzeug.exceptions import HTTPException
from waitress import serve
import market
import documents
import storage
import workspace
import updates

app = Flask(__name__, static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = documents.LIMIT + 1024 * 1024
CACHE = {}
CACHE_LOCK = Lock()
app.secret_key = storage.initialize()
app.config.update(
    SESSION_COOKIE_NAME="atlas_workspace",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=storage.PRODUCTION,
    PERMANENT_SESSION_LIFETIME=timedelta(days=180),
    SESSION_REFRESH_EACH_REQUEST=False,
)
app.register_blueprint(workspace.routes)
if market.SOURCE == "publishers":
    documents.initialize()
ANALYSIS = BoundedSemaphore(1)
MANUAL = Lock()
NEWS_ENABLED = (
    os.getenv("IPO_ENABLE_NEWS", "1" if market.SOURCE == "publishers" else "0") == "1"
)
PRICES_ENABLED = (
    os.getenv("IPO_ENABLE_PRICES", "1" if market.SOURCE == "publishers" else "0") == "1"
)


@contextmanager
def analysis_slot():
    if not ANALYSIS.acquire(blocking=False):
        abort(429, "Another filing is being processed. Try again shortly.")
    try:
        yield
    finally:
        ANALYSIS.release()


def local_admin():
    return (
        not storage.PRODUCTION
        and request.remote_addr in ("127.0.0.1", "::1")
        and request.host.split(":")[0] in ("localhost", "127.0.0.1")
    )


def admin_token():
    expected = os.getenv("IPO_ADMIN_TOKEN", "")
    token = request.headers.get("Authorization", "")
    return bool(
        expected
        and secrets.compare_digest(token.encode(), ("Bearer " + expected).encode())
    )


@app.before_request
def local_writes():
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        if request.endpoint == "refresh" and admin_token():
            return None
        if (
            request.headers.get("Sec-Fetch-Site") == "cross-site"
            or request.headers.get("X-IPO-Atlas") != "1"
        ):
            abort(403, "Use the research workspace to make this change.")
        if request.endpoint != "upload":
            request.max_content_length = 1024 * 1024
    return None


@app.after_request
def response_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    )
    if storage.PRODUCTION:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if request.path.startswith("/api/") and request.endpoint != "catalog":
        response.headers["Cache-Control"] = "private, no-store"
    return response


@app.errorhandler(Exception)
def error(exc):
    if isinstance(exc, HTTPException):
        return jsonify(error=exc.description), exc.code
    if isinstance(exc, storage.CollectorBusy):
        return jsonify(error=str(exc)), 409
    if isinstance(exc, KeyError):
        return jsonify(error="This record could not be found."), 404
    if isinstance(exc, ValueError):
        return jsonify(error=str(exc)), 400
    if isinstance(exc, requests.RequestException):
        return (
            jsonify(
                error="The publisher is temporarily unavailable. Please try again shortly."
            ),
            502,
        )
    app.logger.exception("Request failed")
    return jsonify(error="This request could not be completed."), 500


@app.get("/")
def home():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/public/")
def public_home():
    """Serve the public site homepage from site/index.html."""
    public_index = Path(__file__).parent / "site" / "index.html"
    if public_index.exists():
        return public_index.read_text(encoding='utf-8')
    abort(404, "Public site not built. Run 'python pages/build.py' first.")


@lru_cache(maxsize=3)
def catalog_body(version, compressed):
    raw = json.dumps(market.read(), ensure_ascii=False, separators=(",", ":")).encode()
    return gzip.compress(raw, compresslevel=4, mtime=0) if compressed else raw


@app.get("/api/market")
def catalog():
    version = market.version()
    compressed = request.accept_encodings["gzip"] > 0
    etag = version + ("-gz" if compressed else "")
    response = (
        Response(status=304)
        if request.if_none_match.contains(etag)
        else Response(catalog_body(version, compressed), mimetype="application/json")
    )
    if compressed:
        response.headers["Content-Encoding"] = "gzip"
    response.headers["Vary"] = "Accept-Encoding"
    response.headers["Cache-Control"] = "public, max-age=0, must-revalidate"
    response.set_etag(etag)
    return response


@app.get("/api/market.json")
def public_market():
    """Serve the public site dataset from site/data/market.json at /api/market.json."""
    public_data_path = Path(__file__).parent / "site" / "data" / "market.json"
    if not public_data_path.exists():
        abort(404, "Public market data not available.")
    with open(public_data_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return jsonify(data)


@app.get("/healthz")
def health():
    with storage.connection() as db:
        db.execute("SELECT value FROM settings WHERE key='session-secret'").fetchone()
    return jsonify(status="ok")


@app.get("/api/status")
def collector_status():
    return jsonify(
        **updates.status(),
        canRefresh=local_admin(),
        newsEnabled=NEWS_ENABLED,
        pricesEnabled=PRICES_ENABLED,
    )


@app.post("/api/refresh")
def refresh():
    if not (local_admin() or admin_token()):
        abort(403, "Market refresh is managed by the service operator.")
    if not MANUAL.acquire(blocking=False):
        return jsonify(queued=False, running=True), 202

    def work():
        try:
            updates.refresh_once(force=True)
        except storage.CollectorBusy:
            pass
        finally:
            MANUAL.release()

    Thread(target=work, name="manual-market-refresh", daemon=True).start()
    return jsonify(queued=True), 202


@app.post("/api/archive/<key>")
def historical_issue(key):
    return jsonify(market.load_archive(key))


def issue(key):
    for row in market.read()["issues"]:
        if row["id"] == key:
            return row
    raise KeyError(key)


def cached(key, fetch, ttl):
    with CACHE_LOCK:
        item = CACHE.get(key)
    if item and time.time() - item[0] < ttl:
        return item[1]
    value = fetch()
    with CACHE_LOCK:
        CACHE[key] = (time.time(), value)
    return value


@app.get("/api/news/<key>")
def news(key):
    row = issue(key)
    if not NEWS_ENABLED:
        return jsonify(
            items=[],
            unconfirmed=[],
            message="News coverage is disabled for this deployment.",
        )

    def fetch():
        r = requests.get(
            "https://news.google.com/rss/search",
            params={
                "q": '"' + row["name"] + '" IPO',
                "hl": "en-IN",
                "gl": "IN",
                "ceid": "IN:en",
            },
            timeout=10,
        )
        r.raise_for_status()
        items = []
        for node in ElementTree.fromstring(r.content).findall("./channel/item")[:8]:
            publisher = node.findtext("source", "News")
            items.append(
                dict(
                    title=node.findtext("title", "").removesuffix(" - " + publisher),
                    publisher=publisher,
                    link=node.findtext("link"),
                    date=parsedate_to_datetime(node.findtext("pubDate")).isoformat(),
                )
            )
        import re

        speculative = re.compile(
            r"\b(rumou?rs?|speculation|reportedly|likely to|may (?:list|file|raise)|expected to|sources say)\b",
            re.I,
        )
        return {
            "items": items,
            "unconfirmed": [
                item for item in items if speculative.search(item["title"])
            ],
        }

    return jsonify(cached("news-" + key, fetch, 1800))


@app.get("/api/technicals/<key>")
def technicals(key):
    row = issue(key)
    if not PRICES_ENABLED:
        return jsonify(
            available=False,
            reason="Daily price coverage is disabled for this deployment.",
        )
    if row["status"] != "Listed":
        return jsonify(available=False, reason="Exchange trading begins after listing.")
    symbol = row.get("symbol")
    if not symbol:
        return jsonify(
            available=False,
            reason="An exchange price series has not been linked for this issuer.",
        )

    def fetch():
        url = "https://query1.finance.yahoo.com/v8/finance/chart/" + quote(
            symbol + ".NS", safe=""
        )
        r = requests.get(
            url,
            params={"interval": "1d", "range": "6mo"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=12,
        )
        r.raise_for_status()
        data = r.json()["chart"]["result"][0]
        closes = data["indicators"]["quote"][0]["close"]
        points = [
            {
                "date": datetime.fromtimestamp(t, market.IST).date().isoformat(),
                "value": round(v, 2),
            }
            for t, v in zip(data["timestamp"], closes)
            if v is not None and math.isfinite(v)
        ]
        if not points:
            return {
                "available": False,
                "reason": "No daily closing prices are available.",
            }
        values = [p["value"] for p in points]
        avg = lambda n: round(sum(values[-n:]) / n, 2) if len(values) >= n else None
        returns = [
            values[i] / values[i - 1] - 1
            for i in range(1, len(values))
            if values[i - 1]
        ]
        import statistics

        return dict(
            available=True,
            series=points,
            symbol=symbol + ".NS",
            sma20=avg(20),
            sma50=avg(50),
            volatility=(
                round(statistics.stdev(returns[-20:]) * math.sqrt(252) * 100, 2)
                if len(returns) >= 20
                else None
            ),
            source="https://finance.yahoo.com/quote/"
            + quote(symbol + ".NS")
            + "/history/",
        )

    return jsonify(cached("prices-" + key, fetch, 3600))


@app.get("/api/documents")
def library():
    return jsonify(documents.library(workspace.owner()))


@app.post("/api/documents")
def upload():
    f = request.files.get("file")
    if not f or not f.filename:
        raise ValueError("Select a PDF or TXT file.")
    name = Path(f.filename.replace("\\", "/")).name
    if not name.lower().endswith((".pdf", ".txt")):
        raise ValueError("Choose a .pdf or .txt file.")
    key = request.form.get("issue") or None
    if key:
        issue(key)
    with analysis_slot():
        ident = workspace.owner()
        doc = documents.extract_isolated(f.read(), name, key)
        return jsonify(documents.record(documents.persist(doc, ident), ident)), 201


@app.post("/api/documents/import/<key>/<int:index>")
def import_filing(key, index):
    row = issue(key)
    try:
        filing = row.get("docs", [])[index]
    except IndexError:
        raise KeyError(key)
    existing = next(
        (
            d
            for d in documents.library(workspace.owner())
            if d["issue"] == key
            and d["name"] == row["name"] + " · " + filing["label"] + ".pdf"
        ),
        None,
    )
    if existing:
        return jsonify(documents.record(existing["id"], workspace.owner()))
    with analysis_slot():
        ident = workspace.owner()
        body, source = documents.fetch_filing(filing["url"])
        doc = documents.extract_isolated(
            body, row["name"] + " · " + filing["label"] + ".pdf", key, source
        )
        return jsonify(documents.record(documents.persist(doc, ident), ident))


@app.delete("/api/documents/<key>")
def delete_document(key):
    documents.remove(key, workspace.owner())
    return "", 204


@app.get("/api/documents/<key>")
def doc(key):
    return jsonify(documents.record(key, workspace.owner()))


@app.get("/api/documents/<key>/pages")
def pages(key):
    data = documents.record(key, workspace.owner(), True)
    q = request.args.get("q", "").strip()
    if q:
        if len(q) > 200:
            raise ValueError("Use a search phrase under 200 characters.")
        hits = []
        q = " ".join(q.split())
        for n, page_text in enumerate(data["pages"], 1):
            p = " ".join(page_text.split())
            idx = p.casefold().find(q.casefold())
            if idx >= 0:
                hits.append(
                    {"page": n, "text": p[max(0, idx - 95) : idx + len(q) + 165]}
                )
        return jsonify(results=hits[:100], total=len(hits))
    page = request.args.get("page", 1, type=int)
    if not 1 <= page <= len(data["pages"]):
        raise ValueError("Page number is outside the document.")
    return jsonify(page=page, text=data["pages"][page - 1])


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5173"))
    host = os.getenv("HOST", "0.0.0.0" if storage.PRODUCTION else "127.0.0.1")
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    updates.start()
    print(f"IPO Atlas listening on {host}:{port}", flush=True)
    try:
        serve(
            app,
            host=host,
            port=port,
            threads=8,
            max_request_body_size=app.config["MAX_CONTENT_LENGTH"],
            channel_timeout=150,
        )
    finally:
        updates.STOP.set()
