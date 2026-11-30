"""Local full-text document library with page-level evidence and extractive briefs."""

from pathlib import Path
import shutil
import sys
import tempfile
import subprocess
from datetime import datetime, timezone
from urllib.parse import urlparse, parse_qs, urljoin
import hashlib
import json
import re
import storage
import market
import gzip
import requests
import pypdfium2 as pdfium
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
SEED = ROOT / "data" / "featured-document.json.gz"
LIMIT = 60 * 1024 * 1024
TOPICS = {
    "Business model": [
        "our business model",
        "our integrated business",
        "we operate",
        "we provide",
        "our company operates",
        "our business comprises",
        "we manufacture",
        "we offer",
    ],
    "Financial performance": [
        "profit after tax",
        "revenue from operations",
        "total income",
        "net profit",
        "net loss",
        "operating cash flow",
    ],
    "Risk factors": [
        "adversely affect",
        "material adverse",
        "we depend",
        "unable to",
        "we rely",
        "concentration",
        "adversely impact",
    ],
    "Use of proceeds": [
        "net proceeds",
        "funding of capital",
        "repayment of",
        "objects of the offer",
        "capital expenditure",
        "propose to utilise",
    ],
    "Debt & liquidity": [
        "outstanding borrowings",
        "indebtedness",
        "working capital",
        "cash flows",
        "debt obligations",
        "liquidity",
    ],
    "Governance & litigation": [
        "legal proceedings",
        "related party transactions",
        "material litigation",
        "promoters",
        "regulatory proceedings",
    ],
}


def analyse(binary, name, issue=None, source=None):
    if len(binary) > LIMIT:
        raise ValueError("Choose a document under 60 MB.")
    key = hashlib.sha256(binary).hexdigest()[:24]
    if name.lower().endswith(".txt"):
        text = binary.decode("utf-8-sig", errors="replace").strip()
        pages = (
            text.split("\f")
            if "\f" in text
            else [text[i : i + 6400] for i in range(0, len(text), 6400)]
        )
    else:
        if not binary.lstrip().startswith(b"%PDF-"):
            raise ValueError("Choose a PDF or UTF-8 text file.")
        try:
            with pdfium.PdfDocument(binary) as pdf:
                if len(pdf) > 1800:
                    raise ValueError(
                        "Split documents longer than 1,800 pages into volumes."
                    )
                pages = []
                length = 0
                for page in pdf:
                    try:
                        text_page = page.get_textpage()
                        try:
                            text = text_page.get_text_bounded()
                        finally:
                            text_page.close()
                    finally:
                        page.close()
                    length += len(text)
                    if length > 12_000_000:
                        raise ValueError(
                            "Split this filing into smaller volumes before uploading."
                        )
                    pages.append(text)
        except pdfium.PdfiumError as e:
            if getattr(e, "err_code", None) == pdfium.raw.FPDF_ERR_PASSWORD:
                raise ValueError("Unlock the PDF before uploading it.") from e
            raise ValueError("This PDF could not be read. Try another copy.") from e
    pages = [re.sub(r"[ \t]+", " ", p).strip() for p in pages]
    if len(pages) > 2000 or sum(map(len, pages)) > 12_000_000:
        raise ValueError("Split this document into smaller volumes before uploading.")
    readable = sum(len(p) > 30 for p in pages)
    if not readable:
        raise ValueError(
            "No readable text was found. Upload a searchable or OCR-processed copy."
        )
    picks = {key: [] for key in TOPICS}
    words = 0
    for index, p in enumerate(pages):
        flat = " ".join(p.split())
        words += len(flat.split())
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z₹“(\d])", flat):
            if (
                not 65 <= len(sentence) <= 690
                or ".." in sentence
                or len(sentence.split()) < 12
            ):
                continue
            lower = sentence.lower()
            if "see “" in lower and "on page" in lower or lower.count("page ") > 1:
                continue
            if any(
                noise in lower
                for noise in (
                    "table below",
                    "table sets",
                    "set forth below",
                    "following table",
                    "table above",
                    "particulars",
                    "as defined",
                    "is defined as",
                    "measurement of our financial performance",
                    "non-gaap measures",
                    " = ",
                    "percentage contribut",
                    "refer to the section",
                    "reconciliation of our financial information",
                    "csr activities",
                    "certificate dated",
                )
            ):
                continue
            if (
                sum(1 for word in sentence.split() if len(word) > 2 and word.isupper())
                > 6
            ):
                continue
            for topic, terms in TOPICS.items():
                hits = sum(1 for term in terms if term in lower)
                if not hits:
                    continue
                score = hits * 3 + int(100 < len(sentence) < 460)
                if re.match(r"^(We |Our |The [Cc]ompany |If we |As of )", sentence):
                    score += 3
                if re.search(
                    r"\b(increased|decreased|derived|incurred|contributed|accounted for|operate|provide|utilize|utilise|borrowed|outstanding)\b",
                    lower,
                ):
                    score += 2
                if topic == "Financial performance" and re.search(
                    r"\d+[.,%]", sentence
                ):
                    score += 4
                if topic == "Financial performance" and not re.search(r"\d", sentence):
                    score -= 4
                if topic == "Business model" and re.search(
                    r"\b(kitchens?|customers?|facilities|products?|services?|manufactur\w*|distribution|portfolio|network|across)\b",
                    lower,
                ):
                    score += 4
                if topic == "Debt & liquidity":
                    if "cash flows" in lower and not re.search(
                        r"(borrow|operating activities|financing activities|working capital|cash flows from|debt|liquidity)",
                        lower,
                    ):
                        continue
                    if re.search(
                        r"(borrowing|interest rate|credit facilit|working capital requirement)",
                        lower,
                    ):
                        score += 4
                if topic == "Financial performance" and re.search(
                    r"(\d+\.\d+%|\d+\.\d+ million|\d+\.\d+ crore)", lower
                ):
                    score += 4
                if topic == "Governance & litigation" and re.search(
                    r"\b(pending|against|criminal|civil|outstanding)\b", lower
                ):
                    score += 4
                score -= lower.count("see “") * 2
                picks[topic].append((score, index + 1, sentence))
    highlights = []
    for topic, candidates in picks.items():
        selected = []
        for _, page, sentence in sorted(candidates, key=lambda p: (-p[0], p[1])):
            words_here = set(re.findall(r"\w+", sentence.lower()))

            def similar(text):
                other = set(re.findall(r"\w+", text.lower()))
                return len(words_here & other) / max(1, len(words_here | other)) > 0.55

            if any(
                p == page or s[:65].lower() == sentence[:65].lower() or similar(s)
                for p, s in selected
            ):
                continue
            selected.append((page, sentence))
            if len(selected) == 3:
                break
        highlights.extend({"topic": topic, "page": p, "text": s} for p, s in selected)
    return dict(
        id=key,
        name=name,
        issue=issue,
        source=source,
        created=datetime.now(timezone.utc).isoformat(),
        summary={
            "pageCount": len(pages),
            "readable": readable,
            "words": words,
            "highlights": highlights,
            "unit": "section" if name.lower().endswith(".txt") else "page",
        },
        pages=pages,
    )


def persist(doc, owner):
    key = (
        doc["id"]
        if owner == storage.PUBLIC
        else hashlib.sha256(
            "\0".join((owner, doc["id"], doc.get("issue") or "")).encode()
        ).hexdigest()[:32]
    )
    with storage.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute("SELECT owner FROM docs WHERE id=?", (key,)).fetchone()
        if existing and existing["owner"] == owner:
            return key
        if owner == storage.PUBLIC and existing:
            db.execute("UPDATE docs SET id=? WHERE id=?", ("legacy-" + key, key))
        if (
            owner != storage.PUBLIC
            and db.execute(
                "SELECT COUNT(*) FROM docs WHERE owner=?", (owner,)
            ).fetchone()[0]
            >= 100
        ):
            raise ValueError(
                "This workspace has 100 documents. Remove a document to make room."
            )
        packed = gzip.compress(json.dumps(doc["pages"]).encode())
        if (
            owner != storage.PUBLIC
            and shutil.disk_usage(storage.DIRECTORY).free
            < len(packed) * 2 + 64 * 1024 * 1024
        ):
            raise ValueError(
                "Document storage is currently full. The operator can increase the persistent disk."
            )
        db.execute(
            "INSERT INTO docs (id,name,issue,created,source,summary,pages,owner) VALUES (?,?,?,?,?,?,?,?)",
            (
                key,
                doc["name"],
                doc.get("issue"),
                doc["created"],
                doc.get("source"),
                json.dumps(doc["summary"]),
                packed,
                owner,
            ),
        )
    return key


def initialize():
    if SEED.exists():
        with gzip.open(SEED, "rt", encoding="utf-8") as file:
            persist(json.load(file), storage.PUBLIC)


def record(key, owner, with_pages=False):
    columns = "*" if with_pages else "id,name,issue,created,source,summary,owner"
    with storage.connection() as db:
        row = db.execute(
            f"SELECT {columns} FROM docs WHERE id=? AND owner IN (?,?)",
            (key, owner, storage.PUBLIC if market.SOURCE == "publishers" else owner),
        ).fetchone()
    if not row:
        raise KeyError(key)
    doc = {k: row[k] for k in ["id", "name", "issue", "created", "source"]}
    doc["private"] = row["owner"] != storage.PUBLIC
    doc.update(json.loads(row["summary"]))
    if with_pages:
        doc["pages"] = json.loads(gzip.decompress(row["pages"]))
    return doc


def library(owner):
    with storage.connection() as db:
        rows = db.execute(
            "SELECT id,name,issue,created,source,summary,owner FROM docs WHERE owner IN (?,?) ORDER BY created DESC",
            (owner, storage.PUBLIC if market.SOURCE == "publishers" else owner),
        ).fetchall()
    items = []
    for row in rows:
        summary = json.loads(row["summary"])
        excerpt = next(
            (p for p in summary["highlights"] if p["topic"] == "Risk factors"), None
        )
        items.append(
            {
                **{k: row[k] for k in ["id", "name", "issue", "created", "source"]},
                "pageCount": summary["pageCount"],
                "evidence": excerpt,
                "private": row["owner"] != storage.PUBLIC,
            }
        )
    return items


def remove(key, owner):
    with storage.connection() as db:
        if (
            db.execute("DELETE FROM docs WHERE id=? AND owner=?", (key, owner)).rowcount
            != 1
        ):
            raise KeyError(key)


def extract_isolated(binary, name, issue, source=None):
    """Run native PDF parsing outside the web process with a time and memory budget."""
    with tempfile.TemporaryDirectory(prefix="atlas-filing-") as folder:
        work = Path(folder)
        (work / "input").write_bytes(binary)
        (work / "meta.json").write_text(
            json.dumps([name, issue, source]), encoding="utf-8"
        )
        try:
            result = subprocess.run(
                [sys.executable, __file__, "extract", folder],
                timeout=120,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError(
                "Document processing timed out. Try a smaller volume."
            ) from exc
        if result.returncode:
            error = work / "error.txt"
            raise ValueError(
                error.read_text(encoding="utf-8")
                if error.exists()
                else "The document exceeded the processing limits or could not be read."
            )
        with gzip.open(work / "result.json.gz", "rt", encoding="utf-8") as stream:
            return json.load(stream)


def fetch_filing(url):
    # Import URLs come from the issuer catalog; accept only document publishers.
    allowed = (
        "sebi.gov.in",
        "bseindia.com",
        "nseindia.com",
        "nsearchives.nseindia.com",
        "swiggy.com",
        "groww.in",
        "tatatechnologies.com",
        "chittorgarh.net",
        "ipoarchives.nseindia.com",
        "bajajhousingfinance.in",
    )
    for _ in range(5):
        host = (urlparse(url).hostname or "").lower()
        hosted_filing = host == "s3.ap-south-1.amazonaws.com" and urlparse(
            url
        ).path.startswith("/cms.equirus.tech/")
        if urlparse(url).scheme != "https" or not (
            hosted_filing or any(host == d or host.endswith("." + d) for d in allowed)
        ):
            raise ValueError(
                "Open the filing at its publisher and upload the downloaded PDF."
            )
        with requests.get(
            url,
            timeout=(5, 28),
            headers={"User-Agent": "Mozilla/5.0"},
            stream=True,
            allow_redirects=False,
        ) as r:
            if r.is_redirect:
                url = urljoin(url, r.headers["Location"])
                continue
            r.raise_for_status()
            body = bytearray()
            for chunk in r.iter_content(131072):
                body.extend(chunk)
                if len(body) > LIMIT:
                    raise ValueError("This filing exceeds the 60 MB import limit.")
        if body.lstrip().startswith(b"%PDF-"):
            return bytes(body), url
        doc = BeautifulSoup(bytes(body), "html.parser")
        frame = doc.select_one("iframe[src]")
        nested = parse_qs(urlparse(frame["src"]).query).get("file", []) if frame else []
        if nested:
            url = urljoin(url, nested[0])
            continue
        break
    raise ValueError(
        "The publisher did not return a PDF. Download the filing and upload it here."
    )


if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] == "extract":
    work = Path(sys.argv[2])
    if sys.platform.startswith("linux"):
        import resource

        memory = 800 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        resource.setrlimit(resource.RLIMIT_CPU, (110, 115))
    try:
        metadata = json.loads((work / "meta.json").read_text(encoding="utf-8"))
        result = analyse((work / "input").read_bytes(), *metadata)
        with gzip.open(work / "result.json.gz", "wt", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False)
    except ValueError as exc:
        (work / "error.txt").write_text(str(exc), encoding="utf-8")
        sys.exit(1)
