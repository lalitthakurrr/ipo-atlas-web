"""A single background collector, durable retry state, and reader-facing freshness."""

from datetime import datetime, timezone, timedelta
from functools import lru_cache
import json
import logging
import os
import threading
import time
import market
import storage

LOG = logging.getLogger("ipoatlas.collector")
INTERVAL = int(os.getenv("IPO_REFRESH_MINUTES", "60"))
if not 1 <= INTERVAL <= 10080:
    raise RuntimeError("IPO_REFRESH_MINUTES must be between 1 and 10080.")
ENABLED = os.getenv("IPO_AUTO_REFRESH", "1") != "0"
STATE = storage.DIRECTORY / (market.source_name + "-updates.json")
STOP = threading.Event()
THREAD = None


def utcnow():
    return datetime.now(timezone.utc)


def last_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


@lru_cache(maxsize=2)
def snapshot_meta(version):
    snapshot = market.read()
    return (
        snapshot.get("asOf"),
        len(snapshot.get("warnings", [])),
        len(snapshot["issues"]),
    )


def status():
    state = last_state()
    version = market.version()
    as_of, warnings, count = snapshot_meta(version)
    now = utcnow()
    age = (now - datetime.fromisoformat(as_of)).total_seconds() if as_of else None
    return {
        **state,
        "autoRefresh": ENABLED,
        "intervalMinutes": INTERVAL,
        "version": version,
        "asOf": as_of,
        "warnings": warnings,
        "count": count,
        "sourceMode": market.SOURCE,
        "stale": age is None or age > INTERVAL * 120,
        "serverTime": now.isoformat(),
        "today": now.astimezone(market.IST).date().isoformat(),
    }


def recent_changes(old, new, stamp):
    previous = {r["id"]: r for r in old.get("issues", [])}
    changes = []
    if previous:
        for r in new["issues"]:
            p = previous.get(r["id"])
            if p is None:
                changes.append(
                    dict(
                        id=r["id"],
                        field="New issue",
                        before=None,
                        after=r["name"],
                        date=stamp,
                    )
                )
                continue
            for key, label in (
                ("close", "Closing date"),
                ("listing", "Listing date"),
                ("status", "Issue status"),
                ("gmp", "GMP"),
            ):
                a, b = p.get(key), r.get(key)
                if a != b and a is not None and b is not None:
                    changes.append(
                        dict(id=r["id"], field=label, before=a, after=b, date=stamp)
                    )
    return (changes + old.get("changes", []))[:120]


def refresh_once(force=False):
    with storage.collector_lock():
        state = last_state()
        now = utcnow()
        next_at = state.get("nextAttemptAt")
        if (
            not force
            and next_at
            and now < datetime.fromisoformat(next_at)
            and state.get("outcome") != "running"
        ):
            return state
        state.update(lastAttemptAt=now.isoformat(), outcome="running")
        storage.atomic_json(STATE, state)
        try:
            old = market.read()
            new = market.collect()
            completed = utcnow()
            new["changes"] = recent_changes(old, new, completed.isoformat())
            market.save(new)
            state.update(
                outcome="partial" if new.get("warnings") else "ok",
                lastSuccessAt=completed.isoformat(),
                failures=0,
                nextAttemptAt=(completed + timedelta(minutes=INTERVAL)).isoformat(),
            )
            LOG.info(
                "Published %d issues with %d source warnings",
                len(new["issues"]),
                len(new.get("warnings", [])),
            )
        except Exception as exc:
            failures = state.get("failures", 0) + 1
            delay = min(INTERVAL, 5 * 2 ** min(failures - 1, 5))
            state.update(
                outcome="failed",
                failures=failures,
                nextAttemptAt=(utcnow() + timedelta(minutes=delay)).isoformat(),
            )
            # Exception messages from external providers may contain private feed URLs.
            LOG.error(
                "Refresh failed (%s); retry scheduled in %d minutes",
                type(exc).__name__,
                delay,
            )
        storage.atomic_json(STATE, state)
        return state


def run():
    while not STOP.is_set():
        try:
            state = refresh_once()
        except storage.CollectorBusy:
            STOP.wait(10)
            continue
        except Exception:
            LOG.exception("Collector storage unavailable")
            STOP.wait(30)
            continue
        wait = max(
            1,
            (datetime.fromisoformat(state["nextAttemptAt"]) - utcnow()).total_seconds(),
        )
        STOP.wait(min(wait, 60))


def start():
    global THREAD
    if ENABLED and not (THREAD and THREAD.is_alive()):
        STOP.clear()
        THREAD = threading.Thread(name="ipo-market-collector", target=run, daemon=True)
        THREAD.start()
