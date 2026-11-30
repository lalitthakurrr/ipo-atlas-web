"""Release regressions. The suite uses temporary storage and never calls publishers."""

import gzip
import io
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

sandbox = tempfile.TemporaryDirectory(prefix="atlas-release-tests-")
unittest.addModuleCleanup(sandbox.cleanup)
os.environ.update(
    IPO_DATA_DIR=str(Path(sandbox.name) / "service"),
    IPO_ENV="production",
    IPO_SOURCE="publishers",
    IPO_AUTO_REFRESH="0",
    IPO_ADMIN_TOKEN=secrets.token_urlsafe(),
)
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app
import documents
import feed
import manage
import market
import storage
import updates

SITE = "https://atlas.example"
WRITE = {"X-IPO-Atlas": "1"}


def client():
    return app.app.test_client()


def call(c, verb, path, **kwargs):
    hdr = kwargs.pop("headers", {})
    return c.open(path, method=verb, base_url=SITE, headers={**WRITE, **hdr}, **kwargs)


def reading(c, path):
    return call(c, "GET", path)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def example():
    return {
        "asOf": stamp(),
        "source": "https://example.com/issues",
        "issues": [
            {
                "id": "issuer-a",
                "name": "Example issuer",
                "provider": "Test publisher",
                "status": "Open",
                "board": "Mainboard",
                "price": 200,
                "gmp": 20,
                "open": "2026-11-26",
                "close": "2026-12-01",
                "listing": "2026-12-07",
                "history": [
                    {"date": "2026-11-26", "value": 15},
                    {"date": "2026-11-27", "value": 20},
                ],
            }
        ],
    }


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b = client(), client()
        reading(self.a, "/api/workspace")
        reading(self.b, "/api/workspace")

    def test_private_filing_all_read_paths_and_duplicate_uploads(self):
        raw = b"We provide research services to several companies. We depend on limited suppliers and changes in prices could adversely affect our operations."

        def upload(c):
            resp = call(
                c,
                "POST",
                "/api/documents",
                data={"file": (io.BytesIO(raw), "Private research.txt")},
            )
            self.assertEqual(resp.status_code, 201, resp.data)
            return resp.json["id"]

        first = upload(self.a)
        self.assertEqual(first, upload(self.a))
        second = upload(self.b)
        self.assertNotEqual(first, second)
        for url in [
            f"/api/documents/{first}",
            f"/api/documents/{first}/pages?page=1",
            f"/api/documents/{first}/pages?q=prices",
        ]:
            self.assertEqual(reading(self.b, url).status_code, 404)
        self.assertNotIn(
            first, [r["id"] for r in reading(self.b, "/api/documents").json]
        )
        self.assertEqual(
            call(self.b, "DELETE", "/api/documents/" + first).status_code, 404
        )
        self.assertEqual(
            reading(self.a, f"/api/documents/{first}/pages?q=suppliers").json["total"],
            1,
        )
        self.assertEqual(
            call(self.a, "DELETE", "/api/documents/" + first).status_code, 204
        )
        self.assertEqual(reading(self.a, "/api/documents/" + first).status_code, 404)

    def test_pdf_pages_and_public_seed(self):
        raw = (ROOT / "tests" / "fixtures" / "two-pages.pdf").read_bytes()
        result = call(
            self.a,
            "POST",
            "/api/documents",
            data={"file": (io.BytesIO(raw), "Issuer.pdf"), "issue": "1810"},
        )
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.json["pageCount"], 2)
        self.assertEqual(
            reading(
                self.a, "/api/documents/" + result.json["id"] + "/pages?q=inventories"
            ).json["results"][0]["page"],
            2,
        )
        seed = next(
            r for r in reading(self.b, "/api/documents").json if not r["private"]
        )
        self.assertEqual(seed["pageCount"], 505)
        self.assertEqual(
            call(self.b, "DELETE", "/api/documents/" + seed["id"]).status_code, 404
        )

    def test_portable_workspace_rotation_and_logout(self):
        call(self.a, "PUT", "/api/workspace/watch/1810")
        n = call(
            self.a,
            "POST",
            "/api/workspace/notes/1810",
            json={
                "text": "Review the offer terms.",
                "url": "https://example.com/report",
            },
        ).json["notes"]["1810"][0]
        self.assertEqual(reading(self.b, "/api/workspace").json["watch"], [])
        call(self.b, "DELETE", "/api/workspace/notes/" + n["id"])
        old = call(self.a, "POST", "/api/workspace/key").json["key"]
        new = call(self.a, "POST", "/api/workspace/key").json["key"]
        self.assertEqual(
            call(self.b, "POST", "/api/workspace/open", json={"key": old}).status_code,
            401,
        )
        restored = call(self.b, "POST", "/api/workspace/open", json={"key": new}).json
        self.assertEqual(restored["watch"], ["1810"])
        self.assertEqual(restored["notes"]["1810"][0]["id"], n["id"])
        self.assertEqual(call(self.b, "POST", "/api/workspace/leave").json["notes"], {})
        self.assertTrue(reading(self.a, "/api/workspace").json["portable"])

    def test_browser_data_import_is_idempotent(self):
        payload = {
            "watch": ["1810"],
            "notes": {
                "1810": [
                    {"date": stamp(), "text": "Review", "url": "https://example.com"}
                ]
            },
        }
        for _ in range(2):
            self.assertEqual(
                call(self.a, "POST", "/api/workspace/import", json=payload).status_code,
                200,
            )
        result = reading(self.a, "/api/workspace").json
        self.assertEqual(result["watch"], ["1810"])
        self.assertEqual(len(result["notes"]["1810"]), 1)

    def test_legacy_store_upgrade_keeps_private_records_unassigned(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(
            storage, "DATABASE", Path(folder) / "legacy.sqlite"
        ):
            db = sqlite3.connect(storage.DATABASE)
            db.execute(
                "CREATE TABLE docs (id TEXT PRIMARY KEY,name TEXT,issue TEXT,created TEXT,source TEXT,summary TEXT,pages BLOB)"
            )
            db.execute(
                "INSERT INTO docs VALUES('old','Old.txt',NULL,'2025',NULL,'{}',NULL)"
            )
            db.commit()
            db.close()
            storage.initialize()
            storage.initialize()
            self.assertEqual(documents.library("someone"), [])
            with storage.connection() as db:
                self.assertEqual(
                    db.execute("SELECT owner FROM docs WHERE id='old'").fetchone()[0],
                    "legacy",
                )


class MarketTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        for obj, attr, name in [
            (market, "DATA", "market.json"),
            (updates, "STATE", "status.json"),
        ]:
            p = patch.object(obj, attr, Path(self.temp.name) / name)
            p.start()
            self.addCleanup(p.stop)
        app.catalog_body.cache_clear()
        updates.snapshot_meta.cache_clear()

    def test_collector_retries_and_preserves_last_snapshot(self):
        snapshot = feed.validate(example())
        with patch.object(market, "collect", return_value=snapshot) as collect:
            self.assertEqual(updates.refresh_once()["outcome"], "ok")
            updates.refresh_once()
            self.assertEqual(collect.call_count, 1)
        original = market.DATA.read_bytes()
        with patch.object(
            market, "collect", side_effect=ValueError("unexpected response")
        ):
            failed = updates.refresh_once(force=True)
            self.assertEqual(failed["outcome"], "failed")
            self.assertIn("nextAttemptAt", failed)
        self.assertEqual(market.DATA.read_bytes(), original)
        changed = feed.validate(example())
        changed["issues"][0]["gmp"] = 24
        changed["warnings"] = ["Delayed detail"]
        with patch.object(market, "collect", return_value=changed):
            result = updates.refresh_once(force=True)
        self.assertEqual(result["outcome"], "partial")
        self.assertEqual(result["failures"], 0)
        self.assertEqual(market.read()["changes"][0]["after"], 24)

    def test_feed_validation_and_older_snapshot(self):
        data = example()
        data["issues"].append(data["issues"][0].copy())
        with self.assertRaises(ValueError):
            feed.validate(data)
        data = example()
        data["issues"][0]["listing"] = "2025-01-01"
        with self.assertRaises(ValueError):
            feed.validate(data)
        current = feed.validate(example())
        market.save(current)
        earlier = {
            **current,
            "asOf": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
        }
        with patch.object(market, "SOURCE", "feed"), patch.object(
            feed, "fetch", return_value=earlier
        ):
            with self.assertRaises(ValueError):
                market.collect()
        self.assertEqual(market.read(), current)

    def test_etag_and_india_date_are_independent_of_snapshot(self):
        snap = feed.validate(example())
        snap["asOf"] = "2024-01-01T00:00:00+00:00"
        market.save(snap)
        c = client()
        s = reading(c, "/api/status").json
        self.assertTrue(s["stale"])
        self.assertEqual(s["today"], datetime.now(market.IST).date().isoformat())
        res = call(c, "GET", "/api/market", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(json.loads(gzip.decompress(res.data)), snap)
        cached = call(
            c,
            "GET",
            "/api/market",
            headers={"Accept-Encoding": "gzip", "If-None-Match": res.headers["ETag"]},
        )
        self.assertEqual(cached.status_code, 304)
        snap["issues"][0]["gmp"] = 30
        market.save(snap)
        self.assertNotEqual(
            call(c, "GET", "/api/market", headers={"Accept-Encoding": "gzip"}).headers[
                "ETag"
            ],
            res.headers["ETag"],
        )

    def test_writer_lock_across_processes(self):
        code = "import storage\ntry:\n with storage.collector_lock(): raise SystemExit(2)\nexcept storage.CollectorBusy: pass"
        with storage.collector_lock():
            subprocess.run(
                [sys.executable, "-c", code], cwd=ROOT, check=True, timeout=10
            )
            self.assertTrue(reading(client(), "/healthz").json["status"] == "ok")

    def test_backup_restore_and_integrity(self):
        c = client()
        call(c, "PUT", "/api/workspace/watch/1810")
        key = call(c, "POST", "/api/workspace/key").json["key"]
        market.save(feed.validate(example()))
        dest = Path(self.temp.name) / "backup"
        manage.backup(dest)
        restored = Path(self.temp.name) / "restored"
        with patch.object(storage, "DIRECTORY", restored), patch.object(
            storage, "DATABASE", restored / "documents.sqlite"
        ):
            manage.restore(dest)
            self.assertTrue((restored / market.DATA.name).is_file())
            self.assertEqual(
                call(client(), "POST", "/api/workspace/open", json={"key": key}).json[
                    "watch"
                ],
                ["1810"],
            )
            with self.assertRaises(ValueError):
                manage.restore(dest)
        (dest / market.DATA.name).write_text("bad", encoding="utf-8")
        with patch.object(storage, "DIRECTORY", Path(self.temp.name) / "another"):
            with self.assertRaises(ValueError):
                manage.restore(dest)


class DeliveryTests(unittest.TestCase):
    def test_production_actions_and_cache_policy(self):
        c = client()
        w = reading(c, "/api/workspace")
        cookie = w.headers["Set-Cookie"]
        for flag in ["Secure", "HttpOnly", "SameSite=Lax"]:
            self.assertIn(flag, cookie)
        self.assertIn("no-store", w.headers["Cache-Control"])
        self.assertFalse(reading(c, "/api/status").json["canRefresh"])
        self.assertEqual(call(c, "POST", "/api/refresh").status_code, 403)
        self.assertEqual(c.post("/api/workspace/key", base_url=SITE).status_code, 403)
        with patch("app.Thread") as thread:
            accepted = c.post(
                "/api/refresh",
                base_url=SITE,
                headers={"Authorization": "Bearer " + os.environ["IPO_ADMIN_TOKEN"]},
            )
            try:
                self.assertEqual(accepted.status_code, 202)
                thread.return_value.start.assert_called_once()
            finally:
                app.MANUAL.release()
        self.assertEqual(reading(c, "/healthz").json, {"status": "ok"})
