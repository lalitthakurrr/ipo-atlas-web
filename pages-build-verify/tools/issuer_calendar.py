"""Read filing announcements and bid windows from original offer documents."""

from datetime import datetime, timedelta, timezone
from io import BytesIO
from urllib.parse import parse_qs, urljoin, urlsplit
import re

from bs4 import BeautifulSoup
import pypdfium2 as pdfium
import requests
from filing_financials import annual_financials

RHP_LIST = "https://www.sebi.gov.in/sebiweb/home/HomeAction.do?doListing=yes&sid=3&ssid=15&smid=11"
IST = timezone(timedelta(hours=5, minutes=30))
# Direct issuer / lead-manager publications for SME filings outside the SEBI RHP directory.
ISSUER_PDFS = (
    (
        "airpro-technology",
        "Airpro Technology",
        "NSE SME",
        "2026-11-22",
        "https://investors.airpronetworks.com/ipo/prospectus/Airpro_Prospectus_Final_Version.pdf",
    ),
    (
        "aj-packaging",
        "A J Packaging",
        "NSE SME",
        "2026-11-18",
        "https://dnafinserv.com/wp-content/uploads/2026/11/Red-Herring-Prospectus.pdf",
    ),
    (
        "vishwas-refoils",
        "Vishwas Refoils & Consumer",
        "BSE SME",
        "2026-11-25",
        "https://vishwasrefoils.com/static/media/RHP.20261125.pdf",
    ),
)
MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
DAY = r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)"
DATE = rf"(?:{MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}|\d{{1,2}}(?:st|nd|rd|th)?\s+{MONTH},?\s+\d{{4}})"
MARKS = r"(?:[\s:,*#^†$–-]|\(\d{1,2}\))*"


def window(text):
    """Require explicit retail issue labels and complete, consistent printed dates."""
    values = []
    for verb in ("OPEN", "CLOS"):
        pattern = rf"\b(?:OFFER|ISSUE|BID)\s+{verb}(?:S|ES|ING)\s*(?:DATE|ON)?{MARKS}(?:{DAY},?\s*)?({DATE})"
        found = set()
        for match in re.finditer(pattern, text, re.I):
            if re.search(
                r"\bANCHOR(?: INVESTOR)?(?: BID)?(?:\s*/)?\s*$",
                text[max(0, match.start() - 35) : match.start()],
                re.I,
            ):
                continue
            value = match[1]
            clean = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b|,", "", value, flags=re.I)
            fmt = "%B %d %Y" if clean[0].isalpha() else "%d %B %Y"
            try:
                found.add(datetime.strptime(clean, fmt).date())
            except ValueError:
                continue
        if len(found) != 1:
            return None
        values.append(found.pop())
    start, end = values
    return (
        (start.isoformat(), end.isoformat()) if 0 <= (end - start).days <= 24 else None
    )


def fetch(url, limit, headers=None):
    with requests.get(
        url,
        timeout=(7, 30),
        stream=True,
        headers=headers
        or {
            "User-Agent": "IPOAtlas/1.0 (Indian IPO research; github.com/lalitthakurrr/ipo-atlas-web)"
        },
    ) as r:
        r.raise_for_status()
        data = BytesIO()
        for chunk in r.iter_content(131072):
            data.write(chunk)
            if data.tell() > limit:
                raise ValueError("Filing exceeds size limit.")
        return data.getvalue()


def html(url):
    return BeautifulSoup(fetch(url, 3_000_000), "html.parser")


def filing_pages(url, count):
    data = fetch(url, 65_000_000)
    if not data.startswith(b"%PDF-"):
        raise ValueError("The filing URL did not return a PDF.")
    parts = []
    with pdfium.PdfDocument(data) as doc:
        for i in range(min(count, len(doc))):
            page = doc[i]
            try:
                txt = page.get_textpage()
                try:
                    parts.append(txt.get_text_bounded())
                finally:
                    txt.close()
            finally:
                page.close()
    return parts


def official_pdf(url):
    return (
        urlsplit(url).scheme == "https"
        and urlsplit(url).hostname == "www.sebi.gov.in"
        and urlsplit(url).path.lower().endswith(".pdf")
    )


def directory(today):
    doc = html(RHP_LIST)
    found, announcements = {}, []
    for tr in doc.select("tbody tr"):
        cells = tr.select("td")
        if len(cells) < 2:
            continue
        anchor = cells[1].select_one('a[href*="/filings/public-issues/"]')
        if not anchor:
            continue
        url = urljoin(RHP_LIST, anchor["href"])
        if urlsplit(url).hostname != "www.sebi.gov.in":
            continue
        filed = datetime.strptime(cells[0].get_text(strip=True), "%b %d, %Y").date()
        if not today - timedelta(days=50) <= filed <= today:
            continue
        title = " ".join(str(anchor.find(string=True) or "").split())
        if not title:
            continue
        announcements.append({"title": title, "date": filed.isoformat(), "url": url})
        token = re.search(r"_(\d+)\.html$", url)
        if not token or re.search(r"addendum|corrigendum|withdraw", title, re.I):
            continue
        name = re.sub(
            r"[\s:–-]*(?:red herring prospectus|RHP)\b.*$", "", title, flags=re.I
        ).strip()
        key = "sebi-" + token[1]
        abr = cells[1].select_one('a[href*="/commondocs/"]')
        abr = urljoin(url, abr["href"].strip()) if abr else None
        if abr and not official_pdf(abr):
            abr = None
        found[key] = (name, "Mainboard", filed.isoformat(), url, abr)
    if not doc.select_one('tbody a[href*="/filings/public-issues/"]'):
        raise ValueError("SEBI did not return its filing directory.")
    for slug, name, board, filed, url in ISSUER_PDFS:
        found["issuer-" + slug] = (name, board, filed, url, url)
    return found, announcements


def original_pdf(page):
    frame = html(page).select_one('iframe[src*="file="]')
    url = parse_qs(urlsplit(frame["src"]).query).get("file", [""])[0] if frame else ""
    return url if official_pdf(url) else None


def add_current(snapshot, previous=None):
    now = datetime.now(IST)
    today = now.date().isoformat()
    found, notices = directory(now.date())
    saved = {
        r["id"]: r.copy()
        for r in (previous or {}).get("issues", [])
        if r.get("filingDate")
    }
    warnings = []
    for key, (name, board, filed, source, abr) in found.items():
        prior = saved.get(key, {})
        # Completed offers retain the verified window; active filings are re-read daily.
        if (
            prior.get("calendarVersion") == 2
            and prior.get("close")
            and (prior["close"] < today or prior.get("verifiedOn") == today)
        ):
            continue
        row = dict(
            id=key,
            name=name,
            board=board,
            provider="SEBI filing" if key.startswith("sebi-") else "Issuer filing",
            source=source,
            filingDate=filed,
            history=[],
            docs=[],
            gmp=None,
        )
        try:
            pdf_url = abr
            pages = (
                filing_pages(pdf_url, 70 if key.startswith("issuer-") else 24)
                if pdf_url
                else []
            )
            financials = annual_financials(pages, pdf_url) if pages else {}
            dates = window(" ".join(" ".join(pages[:6]).split()))
            if not dates and key.startswith("sebi-"):
                full = original_pdf(source)
                if full and full != pdf_url:
                    pdf_url = full
                    pages = filing_pages(full, 6)
                    dates = window(" ".join(" ".join(pages).split()))
            if not dates:
                raise ValueError(
                    "Bid dates were not available in searchable cover text."
                )
            row.update(financials)
            row.update(
                open=dates[0],
                close=dates[1],
                verifiedOn=today,
                calendarVersion=2,
                researchAt=now.isoformat(),
                docs=[dict(label="Offer document", url=pdf_url)],
            )
            if abr and abr != pdf_url:
                row["docs"].append(dict(label="Abridged prospectus", url=abr))
            saved[key] = row
        except (requests.RequestException, ValueError, pdfium.PdfiumError, OSError):
            warnings.append(name + " · bid dates need verification")
    for row in saved.values():
        row["status"] = (
            "Upcoming"
            if today < row["open"]
            else "Open" if today <= row["close"] else "Closed"
        )
    for row in saved.values():
        stem = re.sub(r"\s+(?:limited|ltd)\.?$", "", row["name"], flags=re.I).lower()
        for notice in notices:
            if (
                notice["date"] >= row["filingDate"]
                and stem in notice["title"].lower()
                and re.search("addendum|corrigendum|withdraw", notice["title"], re.I)
            ):
                row["scheduleNotice"] = notice["url"]
                break
    snapshot["issues"].extend(
        sorted(saved.values(), key=lambda x: (x["open"], x["name"]))
    )
    snapshot["announcements"] = notices
    snapshot["filingsCheckedAt"] = now.isoformat()
    snapshot["warnings"].extend(warnings)
    snapshot["coverage"] = (
        "Issuer bid schedules, filing announcements and verified historical listings"
    )
    return snapshot
