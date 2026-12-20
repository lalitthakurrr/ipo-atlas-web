"""Fetch selected Indian IPO listing dates from Wikidata's CC0 structured data."""

from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API = "https://www.wikidata.org/w/api.php"
SOURCE = "https://www.wikidata.org/wiki/Property:P414"
LICENSE = "https://www.wikidata.org/wiki/Wikidata:Licensing"
NSE, BSE = "Q638740", "Q638398"

# These exchange admissions were checked against the original IPO's listing,
# to exclude secondary listings, transfers and corporate reorganizations.
# Keep the issuer's historical display name when the company changes its name.
ISSUES = {
    "Q24947602": ("Octaware Technologies", BSE, "SME"),
    "Q3530250": ("Bharat Dynamics", NSE, "Mainboard"),
    "Q8073715": ("Zomato", NSE, "Mainboard"),
    "Q2767170": ("Life Insurance Corporation of India", NSE, "Mainboard"),
    "Q141798236": ("eMudhra", NSE, "Mainboard"),
    "Q141802383": ("Gopal Snacks", NSE, "Mainboard"),
}


def listing_date(entity, exchange, today):
    dates = set()
    for statement in entity.get("claims", {}).get("P414", []):
        venue = statement.get("mainsnak", {}).get("datavalue", {}).get("value", {})
        if statement.get("rank") == "deprecated" or venue.get("id") != exchange:
            continue
        for qualifier in statement.get("qualifiers", {}).get("P580", []):
            stamp = qualifier.get("datavalue", {}).get("value", {})
            if stamp.get("precision") != 11 or not stamp.get("calendarmodel", "").endswith("/Q1985727"):
                continue
            raw = stamp.get("time", "")
            if raw.startswith("+") and raw.endswith("T00:00:00Z"):
                value = date.fromisoformat(raw[1:-10])
                if value <= today:
                    dates.add(value)
    if len(dates) != 1:
        raise ValueError(f"Expected one dated historical IPO listing for {entity.get('id')}.")
    return dates.pop().isoformat()


def collect():
    query = urlencode({
        "action": "wbgetentities",
        "ids": "|".join(ISSUES),
        "props": "claims",
        "format": "json",
    })
    request = Request(f"{API}?{query}", headers={
        "User-Agent": "IPOAtlas/1.0 (https://github.com/lalitthakurrr/ipo-atlas-web; Indian IPO listing archive)",
        "Accept": "application/json",
    })
    with urlopen(request, timeout=25) as response:
        result = json.load(response)
    if "error" in result:
        error = result["error"]
        raise ValueError(f"Wikidata API error ({error.get('code')}): {error.get('info')}")
    entities = result.get("entities", {})
    if set(entities) != set(ISSUES):
        raise ValueError("Wikidata returned an incomplete selection of issuers.")

    checked = datetime.now(timezone.utc)
    rows = []
    for qid, (name, exchange, board) in ISSUES.items():
        rows.append({
            "id": "wd-" + qid,
            "name": name,
            "board": board,
            "status": "Listed",
            "listing": listing_date(entities[qid], exchange, checked.date()),
            "provider": "Wikidata",
            "source": f"https://www.wikidata.org/wiki/{qid}#P414",
            "researchAt": checked.isoformat(),
            "gmp": None,
            "history": [],
            "docs": [],
        })
    return {
        "asOf": checked.isoformat(),
        "source": SOURCE,
        "license": LICENSE,
        "coverage": "Selected historical Indian IPO listing dates",
        "issues": sorted(rows, key=lambda row: row["listing"], reverse=True),
        "warnings": [],
    }


if __name__ == "__main__":
    snapshot = collect()
    target = Path(__file__).resolve().parent / "data" / "open-issues.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as file:
        staged = Path(file.name)
    try:
        staged.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(staged, target)
    finally:
        staged.unlink(missing_ok=True)
    print(f"Checked {len(snapshot['issues'])} historical listings from Wikidata.")
