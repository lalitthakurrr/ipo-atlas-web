"""Refresh the market snapshot for the public GitHub Pages artifact."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
from urllib.request import Request, urlopen
from urllib.error import HTTPError

WORKSPACE = Path(__file__).resolve().parents[1]
SITE_DATA = WORKSPACE / "site" / "data" / "market.json"

def previous_publication():
    url = os.getenv("IPO_PUBLIC_URL", "").rstrip("/")
    if not url:
        return None
    req = Request(url + "/data/market.json", headers={"User-Agent": "IPO-Atlas-public-release/1.0"})
    try:
        with urlopen(req, timeout=15) as response:
            return json.load(response)
    except HTTPError as error:
        if error.code == 404:
            return None
        raise

def package(snapshot, mode, checked_at, old=None):
    as_of = datetime.fromisoformat(snapshot["asOf"])
    old = old or {}
    if (old.get("delivery", {}).get("mode") == mode and old.get("source") == snapshot["source"]
            and as_of < datetime.fromisoformat(old["asOf"])):
        raise ValueError("The provider returned an older snapshot.")
    next_check = checked_at.replace(minute=17, second=0, microsecond=0)
    if next_check <= checked_at:
        next_check += timedelta(hours=1)
    snapshot = {**snapshot, "warnings": snapshot.get("warnings", [])}
    raw = json.dumps(snapshot, ensure_ascii=False, sort_keys=True).encode()
    snapshot["delivery"] = {
        "mode": mode, "checkedAt": checked_at.isoformat(), "nextCheckAt": next_check.isoformat(),
        "version": hashlib.sha256(raw).hexdigest()[:20],
    }
    return snapshot

def refresh():
    url = os.environ.get("IPO_FEED_URL", "").strip()
    if url:
        from feed import fetch
        # External errors can contain the secret endpoint. Keep messages out of public logs.
        try:
            snapshot = fetch(url)
        except Exception as error:
            raise SystemExit("Authorized feed check failed: " + type(error).__name__) from None
        mode = "feed"
    else:
        from public_feed import collect
        snapshot = collect()
        mode = "open-history"
    old = previous_publication()
    published = package(snapshot, mode, datetime.now(timezone.utc), old)
    SITE_DATA.parent.mkdir(parents=True, exist_ok=True)
    SITE_DATA.write_text(json.dumps(published, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("Published directory prepared:", len(snapshot["issues"]), "records,", mode)
if __name__ == "__main__":
    refresh()
