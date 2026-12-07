"""Checks for the public filing, date and market-source boundaries."""

from datetime import datetime, timezone
import unittest
from unittest.mock import patch

from filing_financials import annual_financials
from issuer_calendar import window
from market_disclosures import active_status, company_name, exchange_terms


class PublicResearchTests(unittest.TestCase):
    def test_anchor_and_revisions(self):
        text = "Anchor investor bid opens on November 25, 2026. Bid/Offer opens on November 26, 2026. Bid/Offer closes on November 30, 2026."
        self.assertEqual(window(text), ("2026-11-26", "2026-11-30"))
        self.assertIsNone(window(text + " Offer closes on December 1, 2026."))

    def test_status_through_listing(self):
        row = {"open": "2026-11-26", "close": "2026-11-30"}
        self.assertEqual(active_status(row, "2026-11-30"), "Open")
        self.assertEqual(active_status(row, "2026-12-01"), "Closed")
        row["scheduleNotice"] = "notice"
        self.assertEqual(active_status(row, "2026-12-01"), "Under review")
        row["listing"] = "2026-12-04"
        self.assertEqual(active_status(row, "2026-12-04"), "Listed")

    def test_currency_units_signs_and_quarters(self):
        page = "\n".join(
            [
                "Restated financials, in ₹ million",
                "Six months ended September 30, 2026",
                "Fiscal 2026 Fiscal 2025 Fiscal 2024",
                "Revenue from Operations 980 1,200 800 500",
                "Profit/(loss) after Tax 20 0 12 (15)",
            ]
        )
        result = annual_financials([page], "https://example.org/filing.pdf")
        self.assertEqual(result["financials"][1], ["Revenue", 120, 80, 50])
        self.assertEqual(result["financials"][2], ["Profit After Tax", 0, 1.2, -1.5])
        self.assertEqual(result["financialPage"], 1)
        self.assertEqual(annual_financials([page.replace("in ₹ million", "")], "x"), {})
        self.assertEqual(
            annual_financials([page.replace("Fiscal 2024", "Fiscal 2022")], "x"), {}
        )

    def test_exchange_match_requires_nearby_admission(self):
        row = {
            "id": "sebi-10",
            "name": "Example & Co Limited",
            "open": "2026-11-03",
            "close": "2026-11-06",
        }
        self.assertEqual(company_name(row["name"]), company_name("Example and Co Ltd."))

        def fetch(url, limit, *args):
            if "/api/" in url:
                return b"[]"
            return b"SYMBOL,NAME OF COMPANY,DATE OF LISTING\nABC,Example and Co Ltd.,19-NOV-2005\n"

        with patch("market_disclosures.fetch", fetch):
            exchange_terms({"issues": [row], "warnings": []}, {}, "2026-11-30")
        self.assertNotIn("listing", row)
        self.assertEqual(row["status"], "Closed")
