"""Read an operator-configured, authorized market snapshot over HTTPS."""

from datetime import date, datetime, timezone
import json
import math
import os
import re
from urllib.parse import urlsplit
import requests


def timestamp(value):
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("The feed timestamp must include a timezone.")
    if (dt - datetime.now(timezone.utc)).total_seconds() > 300:
        raise ValueError("The feed timestamp is in the future.")
    return dt


def https_url(value):
    if not isinstance(value, str):
        raise ValueError("Expected a public HTTPS source link.")
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise ValueError("Expected a public HTTPS source link.")
    return value


def date_value(value):
    if not value:
        return None
    return date.fromisoformat(value).isoformat()


def number(value):
    if value is None:
        return None
    if (
        isinstance(value, bool)
        or not isinstance(value, (float, int))
        or not math.isfinite(value)
    ):
        raise ValueError("Market amounts must be finite numbers or null.")
    return value


def validate(payload):
    if (
        not isinstance(payload, dict)
        or not isinstance(payload.get("issues"), list)
        or not 1 <= len(payload["issues"]) <= 12000
    ):
        raise ValueError("Expected a complete snapshot with an issues array.")
    stamp = timestamp(payload.get("asOf")).isoformat()
    source = https_url(payload.get("source"))
    rows = []
    ids = set()
    for item in payload["issues"]:
        if not isinstance(item, dict):
            raise ValueError("Invalid issue record.")
        key = item.get("id")
        if (
            not isinstance(key, str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,140}", key)
            or key in ids
        ):
            raise ValueError("Issue identifiers must be unique.")
        ids.add(key)
        for field in ["name", "board", "provider"]:
            if not isinstance(item.get(field), str) or not item[field].strip():
                raise ValueError("Missing issuer or source information.")
        if item.get("status") not in ["Open", "Upcoming", "Closed", "Listed"]:
            raise ValueError("Unknown issue status.")
        row = {k: item[k] for k in ["id", "name", "board", "status", "provider"]}
        row["source"] = https_url(item.get("source", source))
        for k in [
            "low",
            "price",
            "lot",
            "size",
            "subscription",
            "gmp",
            "gain",
            "listingPrice",
            "fresh",
            "ofs",
            "minLots",
        ]:
            row[k] = number(item.get(k))
        for k in ["open", "close", "allot", "listing"]:
            row[k] = date_value(item.get(k))
        if row["close"] and row["open"] and row["close"] < row["open"]:
            raise ValueError("Issue closes before opening.")
        if row["listing"] and row["close"] and row["listing"] < row["close"]:
            raise ValueError("Listing precedes the closing date.")
        for k in ["about", "sector", "registrar", "updated", "symbol"]:
            row[k] = str(item.get(k) or "")
        for k in ["researchAt", "subUpdated", "quoteFetchedAt"]:
            if item.get(k):
                row[k] = timestamp(item[k]).isoformat()
        for k in ["gmpSource", "secondarySource"]:
            row[k] = https_url(item[k]) if item.get(k) else None
        for k in ["risks", "strengths"]:
            row[k] = [str(s) for s in (item.get(k) or [])]
        for k in ["financials", "valuation", "peers", "objects"]:
            table = item.get(k) or []
            if not isinstance(table, list) or any(
                not isinstance(r, list) for r in table
            ):
                raise ValueError("Invalid financial table.")
            row[k] = [[str(c) if c is not None else "" for c in r] for r in table]
        row["docs"] = [
            {"label": str(d["label"]), "url": https_url(d["url"])}
            for d in item.get("docs") or []
        ]
        row["subscriptions"] = {
            k: number(v) for k, v in (item.get("subscriptions") or {}).items()
        }
        history = {}
        for point in item.get("history") or []:
            d = date_value(point["date"])
            v = number(point["value"])
            if not d or v is None:
                raise ValueError("Each GMP observation needs a date and value.")
            history[d] = v
        row["history"] = [{"date": d, "value": history[d]} for d in sorted(history)]
        rows.append(row)
    return {"asOf": stamp, "issues": rows, "source": source, "warnings": []}


def fetch(url):
    https_url(url)
    headers = {"Accept": "application/json", "User-Agent": "IPOAtlas/2.0"}
    token = os.getenv("IPO_FEED_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    with requests.get(
        url, headers=headers, timeout=(5, 30), stream=True, allow_redirects=False
    ) as response:
        if response.is_redirect:
            raise ValueError("Use the final HTTPS feed URL.")
        response.raise_for_status()
        raw = bytearray()
        for chunk in response.iter_content(131072):
            raw.extend(chunk)
            if len(raw) > 32 * 1024 * 1024:
                raise ValueError("The market feed exceeds 32 MB.")
    return validate(json.loads(raw))
