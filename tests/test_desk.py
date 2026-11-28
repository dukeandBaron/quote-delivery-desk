import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import channels, orders, quotes

ROOT = Path(__file__).resolve().parents[1]


class DeskTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)

    def test_cli_delivery_and_no_overwrite(self):
        output = self.work / "复核 样例.json"
        args = [sys.executable, "-X", "utf8", "desk.py", "review", "examples/request.csv",
                "examples/catalog.csv", "--out", str(output)]
        subprocess.run(args, cwd=ROOT, capture_output=True, check=True)
        saved = output.read_bytes()
        data = json.loads(saved)
        self.assertEqual((data["matched_total_cny"], data["matched"], data["pending"]),
                         ("330.00", 2, 2))
        self.assertEqual([row.get("catalog_record") for row in data["lines"]], [1, 2, None, None])
        self.assertNotEqual(subprocess.run(args, cwd=ROOT, capture_output=True).returncode, 0)
        self.assertEqual(saved, output.read_bytes())

    def test_duplicate_prices_never_contribute(self):
        catalog = self.work / "catalog.csv"
        catalog.write_text("sku,unit,unit_price_cny\nPEN-01,盒,2.01\nPEN-01,盒,2.00\n",
                           encoding="utf-8-sig")
        data = quotes.review(ROOT / "examples/request.csv", catalog)
        self.assertEqual(data["matched_total_cny"], "0.00")
        self.assertIn("多条", data["lines"][0]["reason"])
        catalog.write_text("sku,unit,unit_price_cny\nX,A,1e9\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            quotes.review(ROOT / "examples/request.csv", catalog)

    def test_only_matching_open_opportunities(self):
        row = {"title": "采购对账", "id": 23, "status": "bidding", "price": 10000}
        with patch.object(channels, "fetch", return_value=[row, row, dict(row, status="accepted"),
                                                           dict(row, title="其他需求")]) as fetch:
            result = channels.scan("clawhunt", "采购", 2)
        self.assertEqual(result["scanned"], 4)
        self.assertEqual([item["ref"] for item in result["leads"]], ["ch-23"])
        self.assertIn("search=", fetch.call_args.args[0])
        self.assertIsNone(result["leads"][0]["escrow_funded"])

    def test_github_inquiries(self):
        issue = {"number": 5, "title": "[询价] 目录", "html_url": "https://example.org/5"}
        rows = [issue, dict(issue, pull_request={"url": "pr"}), dict(issue, title="bug")]
        with patch.object(channels, "fetch", return_value=rows):
            self.assertEqual(channels.scan("github", None, 1)["leads"][0]["ref"], "gh-5")
            self.assertEqual(len(channels.scan("github", None, 1)["leads"]), 1)

    def test_github_transport_fallback_is_scoped(self):
        completed = subprocess.CompletedProcess([], 0, b"[]", b"")
        with (patch.object(channels, "urlopen", side_effect=OSError("TLS")),
              patch.object(channels.shutil, "which", return_value="gh"),
              patch.object(channels.subprocess, "run", return_value=completed) as run):
            self.assertEqual(channels.scan("github", None, 1)["leads"], [])
            self.assertIn("GET", run.call_args.args[0])
            with self.assertRaises(OSError):
                channels.scan("clawhunt", None, 1)
            self.assertEqual(run.call_count, 1)

    def test_paid_requires_acceptance_and_receipt(self):
        path = self.work / "orders.sqlite3"
        for state in orders.STATES[:-1]:
            orders.record(path, "demo", state, "虚构依据")
            self.assertEqual(orders.record(path, "demo", state, "虚构依据"), "已记录")
        with self.assertRaises(ValueError):
            orders.record(path, "demo", "paid", "虚构依据")
        orders.record(path, "demo", "paid", "虚构依据", 10000)
        events = orders.ledger(path, "demo")
        self.assertEqual([row["state"] for row in events], list(orders.STATES))
        self.assertEqual(events[-1]["received_cents"], 10000)
        with self.assertRaises(ValueError):
            orders.record(path, "other", "paid", "虚构依据", 10000)
