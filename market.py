"""Fetch published Indian IPO records and keep the last complete local snapshot."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin
import json
import re
import os
import hashlib
import storage
import feed
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
SEED = ROOT / "data" / "market.json"
FEED_URL = os.getenv("IPO_FEED_URL", "").strip()
SOURCE = os.getenv("IPO_SOURCE", "feed" if FEED_URL else "publishers").strip().lower()
if os.getenv("IPO_SOURCE", "").strip().startswith("https://"):
    FEED_URL = os.environ["IPO_SOURCE"].strip()
    SOURCE = "feed"
if SOURCE not in ("publishers", "feed") or SOURCE == "feed" and not FEED_URL:
    raise RuntimeError(
        "Set IPO_SOURCE to publishers, or set IPO_SOURCE to feed and supply IPO_FEED_URL."
    )
source_name = (
    "market"
    if SOURCE == "publishers"
    else "feed-" + hashlib.sha256(FEED_URL.encode()).hexdigest()[:12]
)
DATA = storage.DIRECTORY / (source_name + ".json")
BASE = "https://www.investorgain.com"
REPORT = BASE + "/report/ipo-gmp-live/331/"
IST = timezone(timedelta(hours=5, minutes=30))
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; IPOAtlas/1.0; public research reader)"
}
SECTORS = {
    "1810": "Food & hospitality",
    "2316": "Technology",
    "2232": "Engineering",
    "2340": "Consumer goods",
    "2290": "Rubber products",
    "2247": "Packaging",
    "2029": "Medical technology",
    "2384": "Consumer staples",
    "2401": "Mining",
}
ARCHIVE = [
    "swiggy-ipo",
    "hyundai-motor-ipo",
    "bajaj-housing-finance-ipo",
    "tata-technologies-ipo",
]


def now():
    return datetime.now(IST)


def soup(url):
    r = requests.get(url, headers=HEADERS, timeout=(5, 16))
    r.raise_for_status()
    return BeautifulSoup(r.content, "html.parser")


def txt(el):
    return " ".join(el.stripped_strings) if el else ""


def num(value):
    match = re.search(r"-?[\d,]+(?:\.\d+)?", str(value or ""))
    return float(match[0].replace(",", "")) if match else None


def date_near(value, reference):
    m = re.search(r"(\d{1,2})[- ]([A-Za-z]{3})", value)
    if not m:
        return None
    try:
        dates = []
        for offset in (-1, 0, 1):
            try:
                dates.append(
                    datetime.strptime(
                        f"{m[1]}-{m[2]}-{reference.year+offset}", "%d-%b-%Y"
                    ).date()
                )
            except ValueError:
                continue
        return min(dates, key=lambda d: abs((d - reference).days)).isoformat()
    except ValueError:
        return None


def table_rows(table):
    return (
        [
            [txt(c) for c in tr.find_all(["td", "th"], recursive=False)]
            for tr in table.select("tr")
        ]
        if table
        else []
    )


def listings():
    doc = soup(REPORT)
    rows = []
    for tr in doc.select("table tr"):
        cells = tr.find_all("td", recursive=False)
        if len(cells) < 12:
            continue
        a = cells[0].select_one('a[href^="/gmp/"]')
        if not a:
            continue
        gmp_url = urljoin(BASE, a["href"])
        key = gmp_url.rstrip("/").split("/")[-1]
        badges = [txt(b) for b in cells[0].select(".badge")]
        state = next((x for x in badges if x in ["O", "U", "C"]), None)
        gain = re.search(r"\((-?[\d.]+)%\)", txt(cells[0]))
        price = num(txt(cells[4]))
        board = next((x for x in badges if "SME" in x), "Mainboard")
        dates = [date_near(txt(c), now().date()) for c in cells[7:11]]
        rows.append(
            dict(
                id=key,
                name=a.get("title") or txt(a),
                board=board,
                sector=SECTORS.get(key, ""),
                status={"O": "Open", "U": "Upcoming", "C": "Closed"}.get(
                    state, "Listed" if gain else "Closed"
                ),
                price=price,
                lot=num(txt(cells[6])),
                size=num(txt(cells[5])),
                gmp=num(txt(cells[1].select_one("b"))),
                subscription=num(txt(cells[3])),
                open=dates[0],
                close=dates[1],
                allot=dates[2],
                listing=dates[3],
                gain=float(gain[1]) if gain else None,
                source=gmp_url.replace("/gmp/", "/ipo/"),
                gmpSource=gmp_url,
                provider="InvestorGain",
                updated=txt(cells[11]),
                history=[],
            )
        )
    if not rows:
        raise ValueError("The market provider did not return issue records.")
    return rows


def enrich(row):
    detail = soup(row["source"])
    if not detail.select_one(".info-table, #financials, .timeline, #objectives"):
        raise ValueError("Issue details are unavailable from the publisher.")
    facts = {}
    for tr in detail.select("table tr"):
        cells = tr.find_all("td", recursive=False)
        if len(cells) == 2:
            facts[txt(cells[0])] = txt(cells[1])
    band = re.findall(r"\d+(?:\.\d+)?", facts.get("Price Band", ""))
    about = next((h for h in detail.select("h2,h3") if txt(h) == "About Company"), None)
    paragraph = about.find_next("p") if about else None
    row.update(
        low=float(band[0]) if band else None,
        registrar=facts.get("Registrar"),
        fresh=(
            num(facts.get("Fresh Issue"))
            if "₹" in facts.get("Fresh Issue", "")
            else None
        ),
        ofs=(
            num(facts.get("Offer for Sale"))
            if "₹" in facts.get("Offer for Sale", "")
            else None
        ),
        about=(
            txt(paragraph)
            if paragraph and not txt(paragraph).startswith("The Company proposes")
            else ""
        ),
    )
    row["financials"] = table_rows(detail.select_one(".fin-table-new"))
    row["valuation"] = table_rows(
        next((t for t in detail.select(".kpi-table") if "Pre IPO" in txt(t)), None)
    )
    row["peers"] = table_rows(
        next(
            (
                t
                for t in detail.select("table")
                if "EPS" in txt(t.select_one("thead"))
                and "RoNW" in txt(t.select_one("thead"))
            ),
            None,
        )
    )
    row["objects"] = [
        r[1:]
        for r in table_rows(detail.select_one("#ObjectiveIssue"))
        if len(r) > 2 and r[0].isdigit()
    ]
    row["minLots"] = num(txt(detail.select_one(".lot-card-half .lot-card-meta-val")))
    row["docs"] = []
    for tr in detail.select("table tr"):
        cells = tr.find_all("td", recursive=False)
        if len(cells) != 2 or txt(cells[0]) not in (
            "RHP",
            "DRHP",
            "Anchor List",
            "Prospectus",
        ):
            continue
        a = cells[1].select_one("a[href]")
        if a:
            row["docs"].append({"label": txt(cells[0]), "url": a["href"]})
    for item in detail.select(".tl-item"):
        label = txt(item.select_one(".tl-title"))
        date = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", txt(item.select_one(".tl-date")))
        key = {
            "IPO Opens": "open",
            "IPO Closes": "close",
            "Basis of Allotment": "allot",
            "Listing Date": "listing",
        }.get(label)
        if key:
            try:
                row[key] = datetime.strptime(date, "%d %b %Y").date().isoformat()
            except ValueError:
                pass
    row["researchAt"] = now().isoformat()
    return row


def gmp_history(row):
    doc = soup(row["gmpSource"])
    ref = (
        datetime.fromisoformat(row["listing"]).date()
        if row.get("listing")
        else now().date()
    )
    series = {}
    for tr in doc.select("table:first-of-type tr"):
        cells = tr.find_all("td", recursive=False)
        if len(cells) < 3 or "₹" not in txt(cells[1]):
            continue
        day = date_near(txt(cells[0]), ref)
        if not re.match(r"\d{1,2}-[A-Za-z]{3}", txt(cells[0])):
            continue
        value = num(txt(cells[1]).split("(")[0])
        if day and value is not None:
            series[day] = value
    return [{"date": day, "value": v} for day, v in sorted(series.items())]


def groww_data(slug):
    if not re.fullmatch(r"[a-z0-9-]{2,130}", slug):
        raise ValueError("Invalid company identifier.")
    url = "https://groww.in/ipo/" + slug
    page = soup(url)
    return json.loads(page.select_one("#__NEXT_DATA__").string)["props"]["pageProps"][
        "ipoData"
    ]


def archive(slug):
    url = "https://groww.in/ipo/" + slug
    data = groww_data(slug)
    if (
        not data.get("listingDate")
        or not data.get("endDate")
        or data["listingDate"][:10] < data["endDate"][:10]
    ):
        raise ValueError("The provider has inconsistent issue and listing dates.")
    years = sorted(
        {y for f in data.get("financials", []) for y in f.get("yearly", {})},
        reverse=True,
    )
    fin = [["Period ended", *["31 Mar " + y for y in years]]]
    for f in data.get("financials", []):
        fin.append([f["title"], *[str(f["yearly"].get(y, "—")) for y in years]])
    listed = data["listing"]["listingPrice"]
    price = data["issuePrice"]
    if not listed or not price:
        raise ValueError("The listing price is not yet available.")
    subs = {
        x["category"]: x["subscriptionRate"] for x in data.get("subscriptionRates", [])
    }
    cat = next(
        (c for c in data.get("categories", []) if c.get("category") == "IND"), {}
    )
    min_lots = (
        cat.get("minBidQuantity") / data["lotSize"]
        if cat.get("minBidQuantity") and data.get("lotSize")
        else None
    )
    return dict(
        id=slug,
        name=data["companyShortName"].strip(),
        board="SME" if data.get("isSme") else "Mainboard",
        sector=data.get("sector"),
        status="Listed",
        price=price,
        low=data.get("minPrice"),
        lot=data.get("lotSize"),
        minLots=min_lots,
        size=round(data["issueSize"] / 1e7, 2) if data.get("issueSize") else None,
        gmp=None,
        history=[],
        gain=round(100 * (listed / price - 1), 2),
        listingPrice=listed,
        symbol=data["listing"].get("nseScripCode"),
        subscription=subs.get("TOTAL"),
        subscriptions=subs,
        open=data["startDate"],
        close=data["endDate"],
        allot=(data.get("allotmentDate") or "")[:10],
        listing=(data.get("listingDate") or "")[:10],
        source=url,
        provider="Groww",
        gmpSource=None,
        financials=fin,
        about=data.get("aboutCompany", {}).get("aboutCompany", ""),
        objects=[],
        valuation=[],
        risks=data.get("cons", []),
        strengths=data.get("pros", []),
        researchAt=now().isoformat(),
        docs=(
            [{"label": "Offer document", "url": data["documentUrl"]}]
            if data.get("documentUrl")
            else []
        ),
    )


def active_path():
    if DATA.exists():
        return DATA
    return SEED if SOURCE == "publishers" and SEED.exists() else None


def read():
    path = active_path()
    if path is None:
        return {"asOf": None, "issues": [], "source": None, "warnings": []}
    return json.loads(path.read_text(encoding="utf-8"))


def version():
    path = active_path()
    if not path:
        return "empty"
    stat = path.stat()
    return f"{source_name}-{stat.st_mtime_ns:x}-{stat.st_size:x}"


def save(snapshot):
    storage.atomic_json(DATA, snapshot)


def norm(value):
    return re.sub(r"[^a-z0-9]", "", value.lower().replace("&", "and"))


def broaden(rows, old):
    """Join the exchange-symbol directory and import published listing outcomes."""
    doc = soup("https://groww.in/ipo")
    lists = json.loads(doc.select_one("#__NEXT_DATA__").string)["props"]["pageProps"]
    added = []
    for entry in (
        lists["openDataList"] + lists["upcomingDataList"] + lists["closedDataList"]
    ):
        slug = entry["searchId"]
        match = next(
            (
                r
                for r in rows
                if slug == r["source"].split("/")[-3]
                or norm(entry["companyName"]) == norm(r["name"])
            ),
            None,
        )
        if not match and entry.get("openingDate"):
            candidates = [
                r
                for r in rows
                if r.get("open") == entry["openingDate"]
                and r.get("price") == entry.get("issuePrice")
                and r["name"].split()[0].lower()
                == entry["companyName"].split()[0].lower()
            ]
            if len(candidates) == 1:
                match = candidates[0]
        if match:
            match["growwSlug"] = slug
            match["symbol"] = entry.get("symbol")
            if entry.get("listingPrice"):
                match["listingPrice"] = entry["listingPrice"]
            if match["status"] in ("Open", "Upcoming"):
                try:
                    details = groww_data(slug)
                    match["risks"] = details.get("cons") or []
                    match["strengths"] = details.get("pros") or []
                    match["secondarySource"] = "https://groww.in/ipo/" + slug
                    match["subscriptions"] = {
                        s["category"]: s["subscriptionRate"]
                        for s in details.get("subscriptionRates") or []
                    }
                    match["subUpdated"] = details.get("subscriptionUpdatedAt")
                    if details.get("documentUrl") and details["documentUrl"] not in [
                        d["url"] for d in match.get("docs", [])
                    ]:
                        match.setdefault("docs", []).append(
                            {
                                "label": "Offer document (alternate publisher)",
                                "url": details["documentUrl"],
                            }
                        )
                except (
                    ValueError,
                    KeyError,
                    AttributeError,
                    requests.RequestException,
                ):
                    pass
            continue
        if (
            not entry.get("isListed")
            or not entry.get("listingPrice")
            or not entry.get("issuePrice")
        ):
            continue
        listed_on = (
            datetime.fromtimestamp(entry["listingTimestamp"] / 1000, IST)
            .date()
            .isoformat()
        )
        if not entry.get("closingDate") or listed_on < entry["closingDate"]:
            continue
        basic = dict(
            id=slug,
            name=entry["companyName"],
            status="Listed",
            symbol=entry.get("symbol"),
            board="SME" if entry.get("isSme") else "Mainboard",
            open=entry.get("openingDate"),
            close=entry.get("closingDate"),
            listing=listed_on,
            allot=entry.get("allotmentDate"),
            price=entry["issuePrice"],
            listingPrice=entry["listingPrice"],
            gain=round((entry["listingPrice"] / entry["issuePrice"] - 1) * 100, 2),
            subscription=entry.get("overallSubscription"),
            source="https://groww.in/ipo/" + slug,
            provider="Groww",
            gmp=None,
            gmpSource=None,
            history=[],
            needsDetails=not bool(old.get(slug, {}).get("researchAt")),
        )
        previous = old.get(slug) or next(
            (r for r in old.values() if r.get("growwSlug") == slug), {}
        )
        merged = {**basic, **previous}
        for field in (
            "status",
            "price",
            "listingPrice",
            "listing",
            "gain",
            "open",
            "close",
            "allot",
            "subscription",
        ):
            if basic.get(field) is not None:
                merged[field] = basic[field]
        merged.pop("unconfirmed", None)
        added.append(merged)
    rows.extend(added)


def load_archive(slug):
    with storage.collector_lock():
        snapshot = read()
        index = next(
            (i for i, r in enumerate(snapshot["issues"]) if r["id"] == slug), None
        )
        if index is None:
            raise KeyError(slug)
        old = snapshot["issues"][index]
        if not old.get("needsDetails"):
            return old
        row = archive(old.get("growwSlug") or slug)
        row["id"] = slug
        snapshot["issues"][index] = row
        save(snapshot)
        return row


def collect():
    """Build a candidate snapshot. The coordinator owns locking and publication."""
    if SOURCE == "feed":
        snapshot = feed.fetch(FEED_URL)
        previous = read()["asOf"]
        if previous and feed.timestamp(snapshot["asOf"]) < feed.timestamp(previous):
            raise ValueError("Publisher returned an older snapshot.")
        return snapshot
    old = {r["id"]: r for r in read()["issues"]}
    rows = listings()
    warnings = []
    stamp = now().isoformat()

    def hydrate(base):
        previous = old.get(base["id"], {})
        current = {**previous, **base, "quoteFetchedAt": stamp}
        current.pop("unconfirmed", None)
        try:
            enrich(current)
        except (requests.RequestException, ValueError):
            warnings.append(base["name"] + " issue details")
        try:
            series = gmp_history(current)
            if not series and previous.get("history"):
                warnings.append(base["name"] + " GMP history")
            combined = {
                p["date"]: p["value"] for p in previous.get("history", []) + series
            }
            current["history"] = [
                {"date": d, "value": combined[d]} for d in sorted(combined)
            ]
        except (requests.RequestException, ValueError):
            current["history"] = previous.get("history", [])
            warnings.append(base["name"] + " GMP history")
        return current

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(hydrate, rows))
    for slug in ARCHIVE:
        if slug not in old:
            try:
                old[slug] = archive(slug)
            except (
                KeyError,
                AttributeError,
                TypeError,
                ValueError,
                requests.RequestException,
            ):
                warnings.append(slug)
    try:
        broaden(rows, old)
    except (KeyError, AttributeError, TypeError, ValueError, requests.RequestException):
        warnings.append("Historical directory")
    seen = {r["id"] for r in rows}
    for key, previous in old.items():
        if key in seen:
            continue
        if previous["status"] == "Listed":
            if (previous.get("listing") or "") >= (previous.get("close") or ""):
                rows.append(previous)
        else:
            rows.append({**previous, "unconfirmed": True})
            warnings.append(
                previous["name"] + " missing from the latest issue directory"
            )
    return {
        "asOf": stamp,
        "issues": rows,
        "warnings": sorted(set(warnings)),
        "source": REPORT,
    }


if __name__ == "__main__":
    from updates import refresh_once

    state = refresh_once(force=True)
    print("Market update:", state["outcome"])
    if state["outcome"] == "failed":
        raise SystemExit(1)
