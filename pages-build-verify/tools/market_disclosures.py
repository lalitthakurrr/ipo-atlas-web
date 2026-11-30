"""Match filed offers to exchange notices and add dated press references."""

import csv
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from io import StringIO
import json
import re
from urllib.parse import quote, urlencode, urlsplit
from xml.etree import ElementTree

from issuer_calendar import fetch, IST

NSE = "https://www.nseindia.com"
DIRECTORY = NSE + "/market-data/all-upcoming-issues-ipo"
SECURITIES = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"
SME = "https://archives.nseindia.com/emerge/corporates/content/SME_EQUITY_L.csv"
OFFERS = ("/api/ipo-current-issue", "/api/all-upcoming-issues?category=ipo")
WIKIDATA_SYMBOLS = {
    "wd-Q3530250": "BDL",
    "wd-Q8073715": "ETERNAL",
    "wd-Q2767170": "LICI",
    "wd-Q141798236": "EMUDHRA",
    "wd-Q141802383": "GOPAL",
}
NEWS = "https://news.google.com/rss/search?"


def company_name(value):
    value = re.sub(r"\b(?:limited|ltd)\.?\s*$", "", value, flags=re.I)
    return " ".join(re.findall(r"[a-z0-9]+", value.lower().replace("&", " and ")))


def active_status(row, today):
    if row.get("listing") and row["listing"] <= today:
        return "Listed"
    if row.get("scheduleNotice"):
        return "Under review"
    return (
        "Upcoming"
        if today < row["open"]
        else "Open" if today <= row["close"] else "Closed"
    )


def exchange_terms(snapshot, previous, today):
    rows = snapshot["issues"]
    indexed = {company_name(r["name"]): r for r in rows}
    if "airpro technology" in indexed:
        indexed["airpro technology india"] = indexed["airpro technology"]
    # Keep previously discovered NSE-only issues through outages and after bidding closes.
    for old in previous.get("issues", []):
        if (
            old["id"].startswith("nse-offer-")
            and company_name(old["name"]) not in indexed
        ):
            row = old.copy()
            indexed[company_name(row["name"])] = row
            rows.append(row)
    old_by_id = {r["id"]: r for r in previous.get("issues", [])}
    for row in rows:
        old = old_by_id.get(row["id"], {})
        for field in (
            "low",
            "price",
            "offerSource",
            "offerCheckedAt",
            "symbol",
            "exchange",
            "listing",
            "listingSource",
            "listingCheckedAt",
        ):
            if field in old:
                row.setdefault(field, old[field])
    now = datetime.now(IST).isoformat()
    for path in OFFERS:
        try:
            records = json.loads(
                fetch(
                    NSE + path,
                    2_000_000,
                    {"User-Agent": "Mozilla/5.0", "Accept": "*/*"},
                )
            )
            if not isinstance(records, list):
                raise ValueError("Issue calendar unavailable")
            for item in records:
                if item.get("series") not in ("Equity", "EQ", "SME") or not item.get(
                    "symbol"
                ):
                    continue
                key = company_name(item["companyName"])
                start, end = (
                    datetime.strptime(item[k], "%d-%b-%Y").date().isoformat()
                    for k in ("issueStartDate", "issueEndDate")
                )
                if (
                    end < start
                    or (
                        datetime.fromisoformat(end) - datetime.fromisoformat(start)
                    ).days
                    > 24
                ):
                    continue
                row = indexed.get(key)
                if not row:
                    row = {
                        "id": "nse-offer-" + quote(item["symbol"].lower(), safe=""),
                        "name": item["companyName"],
                        "board": "NSE SME" if item["series"] == "SME" else "Mainboard",
                        "provider": "NSE offer schedule",
                        "source": DIRECTORY,
                        "gmp": None,
                        "history": [],
                        "docs": [],
                    }
                    rows.append(row)
                    indexed[key] = row
                row.update(
                    open=start,
                    close=end,
                    offerSource=DIRECTORY,
                    offerCheckedAt=now,
                    symbol=item["symbol"],
                    exchange="NSE",
                )
                row.pop("scheduleNotice", None)
                price = re.fullmatch(
                    r"Rs\.\s*([\d,.]+)(?:\s+to\s+Rs\.\s*([\d,.]+))?",
                    item.get("issuePrice") or "",
                    re.I,
                )
                if price:
                    row["low"] = float(price[1].replace(",", ""))
                    row["price"] = float((price[2] or price[1]).replace(",", ""))
        except (OSError, ValueError, KeyError, TypeError):
            snapshot["warnings"].append("NSE offer schedule • latest check incomplete")
    for url in (SECURITIES, SME):
        try:
            records = csv.DictReader(
                StringIO(fetch(url, 4_000_000).decode("utf-8-sig"))
            )
            headers = [
                h.strip().upper().replace("_", " ") for h in records.fieldnames or []
            ]
            if not {"NAME OF COMPANY", "SYMBOL", "DATE OF LISTING"}.issubset(headers):
                raise ValueError("Unknown security directory")
            records.fieldnames = headers
            for item in records:
                row = indexed.get(company_name(item["NAME OF COMPANY"]))
                if not row or not row.get("close"):
                    continue
                raw = item["DATE OF LISTING"].strip()
                listed = datetime.strptime(
                    raw, "%d-%b-%Y" if len(raw.split("-")[-1]) == 4 else "%d-%b-%y"
                ).date()
                gap = (listed - datetime.fromisoformat(row["close"]).date()).days
                if 0 < gap <= 35 and listed.isoformat() <= today:
                    row.update(
                        listing=listed.isoformat(),
                        symbol=item["SYMBOL"],
                        exchange="NSE",
                        listingSource=url,
                        listingCheckedAt=now,
                    )
        except (OSError, ValueError, KeyError):
            snapshot["warnings"].append(
                "NSE listing directory • latest check incomplete"
            )
    for row in rows:
        if row.get("open"):
            row["status"] = active_status(row, today)
        if row["id"] in WIKIDATA_SYMBOLS:
            row.update(symbol=WIKIDATA_SYMBOLS[row["id"]], exchange="NSE")


def add_nse_historical(snapshot, today):
    """Add NSE-listed issuers from the past 12 months not already in coverage."""
    rows = snapshot["issues"]
    indexed = {company_name(r["name"]): r for r in rows}
    cutoff = today - timedelta(days=365)
    added = 0
    for url, board in ((SECURITIES, "Mainboard"), (SME, "SME")):
        try:
            records = csv.DictReader(
                StringIO(fetch(url, 4_000_000).decode("utf-8-sig"))
            )
            headers = [
                h.strip().upper().replace("_", " ") for h in records.fieldnames or []
            ]
            if not {"NAME OF COMPANY", "SYMBOL", "DATE OF LISTING"}.issubset(headers):
                continue
            records.fieldnames = headers
            for item in records:
                raw = item["DATE OF LISTING"].strip()
                listed = datetime.strptime(
                    raw, "%d-%b-%Y" if len(raw.split("-")[-1]) == 4 else "%d-%b-%y"
                ).date()
                if listed < cutoff or listed > today:
                    continue
                key = company_name(item["NAME OF COMPANY"])
                if key in indexed:
                    continue
                symbol = item["SYMBOL"].strip()
                row = {
                    "id": "nse-hist-" + symbol.lower(),
                    "name": item["NAME OF COMPANY"].strip(),
                    "board": board,
                    "status": "Listed",
                    "listing": listed.isoformat(),
                    "symbol": symbol,
                    "exchange": "NSE",
                    "listingSource": url,
                    "listingCheckedAt": datetime.now(IST).isoformat(),
                    "provider": "NSE listing directory",
                    "source": DIRECTORY,
                    "gmp": None,
                    "history": [],
                    "docs": [],
                }
                rows.append(row)
                indexed[key] = row
                added += 1
        except (OSError, ValueError, KeyError):
            snapshot["warnings"].append(
                "NSE listing directory • 1-year backfill incomplete"
            )
    return added


def press(row):
    name = re.sub(r"\s+(?:limited|ltd)\.?\s*$", "", row["name"], flags=re.I)
    words = company_name(name).split()
    search = " ".join(words[:3] if all(len(w) < 3 for w in words[:2]) else words[:2])
    listing = row.get("listing")
    query = '"' + search + '" IPO when:30d'
    if listing:
        day = datetime.fromisoformat(listing)
        query = f'"{search}" IPO listing after:{(day-timedelta(days=1)):%Y-%m-%d} before:{(day+timedelta(days=4)):%Y-%m-%d}'
    url = NEWS + urlencode({"q": query, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
    root = ElementTree.fromstring(fetch(url, 2_000_000))
    items = []
    seen = set()
    for item in root.findall("./channel/item"):
        title, link, publisher = (
            item.findtext(k, "").strip() for k in ("title", "link", "source")
        )
        if not title or not publisher or urlsplit(link).hostname != "news.google.com":
            continue
        title = title.removesuffix(" - " + publisher)
        topic = (
            r"\blists?\b|\blist(?:ing|ed)\b|\bdebut"
            if listing
            else r"\bIPO\b|public (issue|offer)"
        )
        if (
            search not in company_name(title)
            or title.casefold() in seen
            or not re.search(topic, title, re.I)
        ):
            continue
        date = parsedate_to_datetime(item.findtext("pubDate")).astimezone(timezone.utc)
        if date > datetime.now(timezone.utc) + timedelta(minutes=5):
            continue
        seen.add(title.casefold())
        items.append(
            {
                "title": title[:320],
                "publisher": publisher[:120],
                "date": date.isoformat(),
                "link": link,
            }
        )
    return sorted(items, key=lambda x: x["date"], reverse=True)[:6]


def add_research(snapshot, previous):
    today = datetime.now(IST).date().isoformat()
    exchange_terms(snapshot, previous, today)
    old = previous.get("press", {})
    news = {
        r["id"]: old[r["id"]]
        for r in snapshot["issues"]
        if r.get("listing") and old.get(r["id"], {}).get("items")
    }
    rows = [
        r
        for r in snapshot["issues"]
        if r["status"] in ("Open", "Upcoming")
        or (r.get("listing") and r.get("listingSource") and r["id"] not in news)
    ]

    def load(row):
        try:
            items = press(row)
            return {"items": items, "checkedAt": datetime.now(IST).isoformat()}
        except (OSError, ValueError, TypeError, ElementTree.ParseError):
            return {**old.get(row["id"], {"items": []}), "delayed": True}

    with ThreadPoolExecutor(max_workers=4) as pool:
        for row, result in zip(rows, pool.map(load, rows)):
            news[row["id"]] = result
    snapshot["press"] = news
    notes = list(snapshot.get("marketNotes", []))
    indication = re.compile(
        r"\b(?:GMP|grey market premium)\s+(?:(?:at|of|is|was|hits|reaches)\s+)?(?:₹\s*([+-]?\d+(?:\.\d+)?)|([+-]?\d+(?:\.\d+)?)\s*%)(?![\w.,%]|\s*(?:crore|lakh|to\b))",
        re.I,
    )
    for row in rows:
        if row["status"] not in ("Open", "Upcoming"):
            continue
        for article in news[row["id"]]["items"]:
            match = indication.search(article["title"])
            if match and not re.search(
                r"per lot|per application|\bvs\b|versus", article["title"], re.I
            ):
                notes.append(
                    {
                        "issue": row["id"],
                        "name": row["name"],
                        "value": float(match[1] or match[2]),
                        "unit": "INR per share" if match[1] else "%",
                        "publishedAt": article["date"],
                        "publisher": article["publisher"],
                        "url": article["link"],
                    }
                )
    snapshot["marketNotes"] = sorted(
        notes, key=lambda n: datetime.fromisoformat(n["publishedAt"]), reverse=True
    )
    return snapshot
