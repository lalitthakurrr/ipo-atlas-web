"""Refresh the market snapshot for the public GitHub Pages artifact.

This module fetches market data and prepares the snapshot for the public site.
When using the public feed (no IPO_FEED_URL secret), it also includes Open/Upcoming
IPOs from the local data/market.json file to ensure competitive insights are available.
"""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

WORKSPACE = Path(__file__).resolve().parents[1]
SITE_DATA = WORKSPACE / "site" / "data" / "market.json"
SOURCE_DATA = WORKSPACE / "data" / "market.json"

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

def merge_open_upcoming_from_source(base_snapshot, source_path):
    """
    Merge Open/Upcoming IPOs from a source file into the base snapshot.
    This ensures the public site has current Open/Upcoming issues with their
    full data (sector, company info, etc.) from the source file.
    """
    if not os.path.exists(source_path):
        return base_snapshot

    with open(source_path, 'r', encoding='utf-8') as f:
        source = json.load(f)

    source_open_upcoming = {
        i["id"]: i for i in source.get("issues", [])
        if i.get("status") in ["Open", "Upcoming"]
    }

    if not source_open_upcoming:
        return base_snapshot

    base_issues_by_id = {issue["id"]: issue for issue in base_snapshot.get("issues", [])}

    merged_count = 0
    for issue_id, source_issue in source_open_upcoming.items():
        if issue_id in base_issues_by_id:
            # Issue exists in base - ensure all source fields are present
            base_issue = base_issues_by_id[issue_id]
            for key, value in source_issue.items():
                if key not in base_issue and value is not None:
                    base_issue[key] = value
        else:
            # Issue doesn't exist in base - add it completely
            base_snapshot["issues"].append(source_issue.copy())
            merged_count += 1

    print(f"Merged {merged_count} Open/Upcoming IPOs from source")
    return base_snapshot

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

    # Merge Open/Upcoming issues from local source for public feed
    # This ensures competitive insights have data to work with
    if mode == "open-history" and SOURCE_DATA.exists():
        snapshot = merge_open_upcoming_from_source(snapshot, str(SOURCE_DATA))

    old = previous_publication()
    published = package(snapshot, mode, datetime.now(timezone.utc), old)
    SITE_DATA.parent.mkdir(parents=True, exist_ok=True)
    SITE_DATA.write_text(json.dumps(published, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("Published directory prepared:", len(snapshot["issues"]), "records,", mode)
if __name__ == "__main__":
    refresh()
