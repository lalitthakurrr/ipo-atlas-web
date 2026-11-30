"""Refresh the market snapshot for the public GitHub Pages artifact."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

WORKSPACE = Path(__file__).resolve().parents[1]
SITE_DATA = WORKSPACE / "site" / "data" / "market.json"


def previous_publication():
    url = os.getenv("IPO_PUBLIC_URL", "").rstrip("/")
    if not url:
        return None
    req = Request(
        url + "/data/market.json",
        headers={"User-Agent": "IPO-Atlas-public-release/1.0"},
    )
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
    if (
        old.get("delivery", {}).get("mode") == mode
        and old.get("source") == snapshot["source"]
        and as_of < datetime.fromisoformat(old["asOf"])
    ):
        raise ValueError("The provider returned an older snapshot.")
    next_check = checked_at.replace(minute=17, second=0, microsecond=0)
    if next_check <= checked_at:
        next_check += timedelta(hours=1)
    snapshot = {**snapshot, "warnings": snapshot.get("warnings", [])}
    raw = json.dumps(snapshot, ensure_ascii=False, sort_keys=True).encode()
    snapshot["delivery"] = {
        "mode": mode,
        "checkedAt": checked_at.isoformat(),
        "nextCheckAt": next_check.isoformat(),
        "version": hashlib.sha256(raw).hexdigest()[:20],
    }
    return snapshot


def refresh():
    url = os.environ.get("IPO_FEED_URL", "").strip()
    try:
        old = previous_publication() or {}
    except (OSError, ValueError):
        old = {}
    if url:
        from feed import fetch

        # External errors can contain the secret endpoint. Keep messages out of public logs.
        try:
            snapshot = fetch(url)
        except Exception as error:
            raise SystemExit(
                "Authorized feed check failed: " + type(error).__name__
            ) from None
        mode = "feed"
    else:
        baseline = json.loads(SITE_DATA.read_text(encoding="utf-8"))
        previous = baseline
        if (
            old.get("delivery", {}).get("mode") == "public-filings"
            and old["asOf"] >= baseline["asOf"]
        ):
            previous = old
        snapshot = public_snapshot(previous)
        mode = "public-filings"
    published = package(snapshot, mode, datetime.now(timezone.utc), old)
    SITE_DATA.parent.mkdir(parents=True, exist_ok=True)
    SITE_DATA.write_text(
        json.dumps(published, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print("Published directory prepared:", len(snapshot["issues"]), "records,", mode)


def add_gmp_data(snapshot):
    """Merge InvestorGain GMP data into matching issues by company name."""
    try:
        os.environ.setdefault("IPO_SOURCE", "publishers")
        import market
        from market_disclosures import company_name
        ig_rows = market.listings()
        indexed = {}
        for r in ig_rows:
            key = company_name(r["name"])
            indexed[key] = r
        matched = 0
        for row in snapshot["issues"]:
            key = company_name(row["name"])
            ig = indexed.get(key)
            if ig:
                if ig.get("gmp") is not None:
                    row["gmp"] = ig["gmp"]
                if ig.get("gmpSource"):
                    row["gmpSource"] = ig["gmpSource"]
                if ig.get("price") is not None:
                    row["price"] = ig["price"]
                if ig.get("low") is not None:
                    row["low"] = ig["low"]
                if ig.get("lot") is not None:
                    row["lot"] = ig["lot"]
                if ig.get("size") is not None:
                    row["size"] = ig["size"]
                if ig.get("subscription") is not None:
                    row["subscription"] = ig["subscription"]
                if ig.get("gain") is not None:
                    row["gain"] = ig["gain"]
                if ig.get("updated"):
                    row["updated"] = ig["updated"]
                if ig.get("provider"):
                    row["provider"] = ig["provider"]
                if ig.get("history"):
                    row["history"] = ig["history"]
                matched += 1
        if matched:
            snapshot["warnings"] = [
                w for w in snapshot.get("warnings", [])
                if "InvestorGain" not in w
            ]
        return matched
    except Exception:
        snapshot["warnings"].append(
            "InvestorGain GMP • latest quotes unavailable"
        )
        return 0


def public_snapshot(previous):
    from issuer_calendar import add_current, RHP_LIST
    from market_disclosures import add_nse_historical, add_research, IST
    from public_feed import collect

    try:
        snapshot = collect()
        snapshot["historyCheckedAt"] = snapshot["asOf"]
    except (OSError, ValueError):
        snapshot = {
            "issues": [
                dict(r) for r in previous["issues"] if r["id"].startswith("wd-")
            ],
            "warnings": ["Wikidata archive • showing last verified records"],
            "historyCheckedAt": previous.get("historyCheckedAt", previous["asOf"]),
        }
    try:
        add_current(snapshot, previous)
    except (OSError, ValueError):
        snapshot["issues"].extend(
            dict(r) for r in previous["issues"] if r.get("filingDate")
        )
        snapshot["announcements"] = previous.get("announcements", [])
        snapshot["filingsCheckedAt"] = previous.get("filingsCheckedAt")
        snapshot["warnings"].append("SEBI filings • showing last verified records")
    snapshot.pop("license", None)
    snapshot.update(
        source=RHP_LIST,
        asOf=datetime.now(timezone.utc).isoformat(),
        coverage="Filed bid schedules, issuer financials and verified listings",
    )
    snapshot["marketNotes"] = json.loads(
        (WORKSPACE / "data/market-notes.json").read_text(encoding="utf-8")
    )
    snapshot = add_research(snapshot, previous)
    add_nse_historical(snapshot, datetime.now(IST).date())
    add_gmp_data(snapshot)
    return snapshot


if __name__ == "__main__":
    refresh()
