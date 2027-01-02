"""研究總整理頁、報告連結，以及寫在 LINE 和網頁上的第 88 輪數字。"""
import csv
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import lin_screener
from app.services import stock
from app.services.decision import decision_digest
from app.services.lin import lin_reports

BASE = "/api/lin-screener/reports/"
FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"


class ReportTest(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(lin_screener.router)
        self.client = TestClient(app)

    def test_every_link_in_the_overview_opens(self):
        page = self.client.get(BASE + "overview.html")
        self.assertEqual(page.status_code, 200)
        self.assertIn("測過沒用", page.text)
        self.assertIn("sandbox", page.headers["content-security-policy"])
        links = {x for x in re.findall(r'href="([^"#]+)"', page.text) if not x.startswith("http")}
        self.assertGreater(len(links), 90)
        self.assertEqual([x for x in links if self.client.get(BASE + x).status_code != 200], [])

    def test_only_reports_can_be_read(self):
        for name in ("../app/config.py", "..%2F.env", "%2e%2e/%2e%2e/.env", "research_lin_overview.py", "lin_round49/../../.env",
                     "C:/Windows/win.ini", "lin_round49", "lin_missing.html", "decision_backtest_v3.json"):
            self.assertEqual(self.client.get(BASE + name).status_code, 404, name)

    def test_plain_report_is_escaped_and_ready_page_is_preferred(self):
        self.assertIn("<table", lin_reports.page(lin_reports.find("lin_round36_20261223.md")))
        page = lin_reports.page(lin_reports.find("lin_round136_20270102.md"))
        self.assertIn("<pre>", page)
        self.assertNotIn("<script", page)

    def test_round88_numbers_match_the_saved_result(self):
        with (lin_reports.ROOT / "lin_round88" / "summary.csv").open(encoding="utf-8-sig") as file:
            row = next(csv.DictReader(file))
        card, etf, pairs = f"{float(row['paired_mean']):+.2%}", f"{float(row['benchmark']):+.2%}", f"{int(row['paired']):,} 筆"
        page = (FRONTEND / "utils" / "linRecord.js").read_text(encoding="utf-8")
        for text in (decision_digest.LIN_RECORD, page):
            for value in (card, etf, pairs):
                self.assertIn(value.replace(" ", ""), text.replace(" ", ""))

    def test_support_line_is_not_called_neckline(self):
        bars = [dict(h=p + 1, l=p - 1, c=p) for p in [100, 105, 110, 105] * 10 + [108]]
        with patch.object(stock.repository, "level_bars", return_value=bars):
            found = {x["type"]: x["label"] for x in stock.levels("2330")}
        self.assertEqual(found["neckline"], "多次測試的支撐")


if __name__ == "__main__":
    unittest.main()
