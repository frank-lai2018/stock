from datetime import datetime
from decimal import Decimal
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import auth, db
from app.main import app
from app.repositories import memory_quotes as repository
from app.services import memory, memory_fetch, memory_quotes as quotes
import memory_admin


HEADER = ",".join(quotes.FIELDS[:-1]) + "\n"
QUOTE = 'slc_1,spot,2025-01-05,2025-01-06 14:40,3.335,"來源, 中文",https://example.com,歷史\n'
NOW = datetime(2026, 12, 29, 14, 0, tzinfo=quotes.TAIPEI)

SAMPLE_SA_DDR4 = json.dumps({
    "success": True,
    "data": {
        "dataPoints": [
            {
                "period_label": "Sep 2026",
                "period_sort_key": 202609,
                "value_mid": 26,
                "series_key": "ddr4-8gb",
                "data_type": "Confirmed",
                "is_projection": False,
                "source_date": "Sep 30, 2026",
                "source_url": "https://v.daum.net/v/20260930193900333",
                "source_note": "Monthly contract price",
            },
            {
                "period_label": "Sep 2026",
                "period_sort_key": 202609,
                "value_mid": 46.32,
                "series_key": "ddr4-8gb-spot",
                "data_type": "Confirmed",
                "is_projection": False,
                "source_date": "Sep 30, 2026",
                "source_url": "https://www.trendforce.com/news/2026/09/30/spot/",
                "source_note": "TrendForce weekly average as of Sep 29, 2026.",
            },
            {
                "period_label": "2027F",
                "period_sort_key": 202701,
                "value_mid": 30,
                "series_key": "ddr4-8gb",
                "data_type": "Estimate",
                "is_projection": True,
                "source_date": "Oct 1, 2026",
            },
        ]
    },
})

SAMPLE_SA_HBM = json.dumps({
    "success": True,
    "data": {
        "dataPoints": [
            {
                "period_label": "Q4 2025 SK",
                "value_mid": 9.72,
                "series_key": "hbm3e-contract-stack",
                "source_name": "Dealsite",
                "source_date": "Nov 27, 2025",
                "source_url": "https://dealsite.co.kr/articles/152153",
            },
            {
                "period_label": "Q4 2025 Samsung",
                "value_mid": 6.81,
                "series_key": "hbm3e-contract-stack",
                "source_name": "Dealsite",
                "source_date": "Nov 27, 2025",
                "source_url": "https://dealsite.co.kr/articles/152153",
            },
            {
                "period_label": "Expected CY2027",
                "value_mid": 36.11,
                "series_key": "hbm4-contract",
                "source_name": "Seoul Economic Daily",
                "source_date": "Oct 1, 2026",
                "source_url": "https://www.sedaily.com/article/20097309",
            },
            {
                "period_label": "Seed without date",
                "value_mid": 13.0,
                "series_key": "hbm3e-contract",
                "source_date": "carried seed",
            },
        ]
    },
})

SAMPLE_MI = json.dumps({
    "memory": [
        {"id": "ddr5-16g", "spot_usd": 49.46, "basis": "reported", "as_of": "2026-12-24"},
        {"id": "ddr4-16g", "spot_usd": 63.98, "basis": "reported", "as_of": "2026-12-24"},
        {"id": "ddr4-8g", "spot_usd": 37.59, "basis": "reported", "as_of": "2026-12-24"},
        {"id": "hbm3-24", "spot_usd": 199.5, "basis": "reported", "as_of": "2026-07"},
        {"id": "ddr5-rdimm-64", "spot_usd": 1687, "basis": "derived", "as_of": "2026-12-24"},
    ]
})

SAMPLE_DX = """
<table><tr><td>DRAM Spot Price</td><td>Last Update: Dec.29 2026 11:00 (GMT+8)</td></tr></table>
<table>
  <tr><th>Item</th><th>Daily High</th><th>Daily Low</th><th>Session High</th><th>Session Low</th><th>Session Average</th><th>Session Change</th></tr>
  <tr><td>DDR5 16Gb (2Gx8) 4800/5600</td><td>61.00</td><td>34.00</td><td>61.00</td><td>34.00</td><td>49.141</td><td>-0.05 %</td></tr>
  <tr><td>DDR4 16Gb (2Gx8) 3200</td><td>92.00</td><td>36.00</td><td>92.00</td><td>36.00</td><td>64.125</td><td>-0.58 %</td></tr>
  <tr><td>DDR4 8Gb (1Gx8) 3200</td><td>59.00</td><td>23.45</td><td>59.00</td><td>23.45</td><td>37.900</td><td>-0.53 %</td></tr>
</table>
<table><tr><td>Flash Spot Price</td><td>Last Update: Dec.21 2026 14:40 (GMT+8)</td></tr></table>
<table>
  <tr><th>Item</th><th>Session High</th><th>Session Low</th><th>Session Average</th><th>Session Change</th></tr>
  <tr><td>SLC 2Gb 256MBx8</td><td>4.75</td><td>4.40</td><td>4.588</td><td>0.00 %</td></tr>
  <tr><td>SLC 1Gb 128MBx8</td><td>3.65</td><td>2.78</td><td>3.323</td><td>-0.36 %</td></tr>
  <tr><td>MLC 64Gb 8GBx8</td><td>55.00</td><td>42.80</td><td>45.326</td><td>-0.02 %</td></tr>
  <tr><td>MLC 32Gb 4GBx8</td><td>24.00</td><td>20.65</td><td>21.317</td><td>0.16 %</td></tr>
</table>
<table><tr><td>Wafer Spot Price</td><td>Last Update:Dec.21 2026 14:40 (GMT+8)</td></tr></table>
<table>
  <tr><th>Item</th><th>Session High</th><th>Session Low</th><th>Session Average</th><th>Average Change</th></tr>
  <tr><td>512Gb TLC</td><td>14.00</td><td>7.80</td><td>9.236</td><td>-1.48 %</td></tr>
  <tr><td>256Gb TLC</td><td>13.00</td><td>7.00</td><td>10.893</td><td>-5.86 %</td></tr>
</table>
"""

SAMPLE_CFM = """
<div class="setup"><span class="cfm-icon icon-reload"></span> 2026-12-29 11:00 </div>
<table>
  <tr><th>产品</th><th>本周价</th><th>涨跌额</th><th>涨跌幅</th><th>上周价</th><th>周高点</th><th>周低点</th></tr>
  <tr><th>eMMC 32GB 5.1</th><td>$14.00</td><td>0.00</td><td>0.00%</td><td>$14.00</td><td>$15.30</td><td>$13.50</td></tr>
  <tr><th>eMMC 64GB 5.1</th><td>$14.00</td><td>0.00</td><td>0.00%</td><td>$14.00</td><td>$15.50</td><td>$13.60</td></tr>
</table>
"""


def fake_fetcher(url):
    mapping = {
        memory_fetch.SA_DDR4_URL: SAMPLE_SA_DDR4,
        memory_fetch.SA_HBM_URL: SAMPLE_SA_HBM,
        memory_fetch.MI_PRICES_URL: SAMPLE_MI,
        memory_fetch.DX_HOME_URL: SAMPLE_DX,
        memory_fetch.CFM_EMMC_URL: SAMPLE_CFM,
    }
    if url not in mapping:
        raise AssertionError(f"Unexpected URL {url}")
    return mapping[url]


class MemoryQuotesTest(unittest.TestCase):
    def test_catalog_and_duplicate_lines(self):
        self.assertEqual(len(quotes.GROUPS), 8)
        self.assertEqual(len(quotes.SERIES), 15)
        self.assertEqual({s for _, _, codes in quotes.GROUPS for s in codes}, set(quotes.ROLES))
        row, = quotes.parse_csv("\ufeff" + HEADER + QUOTE * 2)
        self.assertFalse(row[4])
        self.assertEqual(row[6], "來源, 中文")
        self.assertEqual(str(row[5]), "3.335")
        with self.assertRaisesRegex(ValueError, "不同內容"):
            quotes.parse_csv(HEADER + QUOTE + QUOTE.replace("3.335", "3.336"))

    def test_reject_bad_data_before_writing(self):
        for old, replacement in [
            ("3.335", "NaN"), ("3.335", "0"), ("3.335", "1e5"), ("3.335", "0.0123456"),
            ("2025-01-06 14:40", "2025-01-04"), ("2025-01-06", "2999-01-06"),
            ("slc_1", "other"), ("spot", "outlook"), ("spot", "estimate"),
            ("歷史", "=1+2"), ("https://example.com", "javascript:alert(1)"),
            ("https://example.com", "https://user:pwd@example.com"),
        ]:
            with self.subTest(replacement=replacement), self.assertRaisesRegex(ValueError, "第 3 列"):
                quotes.parse_csv(HEADER + QUOTE + QUOTE.replace(old, replacement))

    def test_outlook_is_never_a_quote(self):
        row, = quotes.parse_csv(HEADER + "nor_256,outlook,2025-01-01,2025-01-02,,觀察,,預估區間\n")
        self.assertIsNone(row[5])
        self.assertTrue(row[4])
        with self.assertRaises(ValueError):
            quotes.parse_csv(HEADER + "nor_256,outlook,2025-01-01,2025-01-02,,觀察,,\n")

    def test_backup_retains_original_time(self):
        raw, = quotes.parse_csv(HEADER + QUOTE)
        with patch.object(quotes.db, "query", return_value=[dict(zip(quotes.COLUMNS.split(","), raw))]):
            backup = quotes.export_csv()
        self.assertEqual(quotes.parse_csv(backup, restore=True), [raw])
        with self.assertRaisesRegex(ValueError, "移機"):
            quotes.parse_csv(backup)

    def test_scan_archives_only_good_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "good.csv").write_text(HEADER + QUOTE, encoding="utf-8")
            (root / "bad.csv").write_text("incorrect", encoding="utf-8")
            with patch.object(quotes, "save", return_value=dict(new=1, skipped=0)) as save:
                result = quotes.scan(root)
                save.assert_called_once()
            self.assertEqual(len(result["errors"]), 1)
            self.assertTrue((root / "bad.csv").exists())
            self.assertEqual(len(list((root / "done").glob("*good.csv"))), 1)

    def test_writes_need_admin_and_default_to_preview(self):
        self.addCleanup(app.dependency_overrides.clear)
        client = TestClient(app)
        with patch.object(quotes, "save", return_value={"new": 1}) as save, \
             patch.object(repository, "storage_ready", return_value=True), \
             patch.object(memory_fetch, "sync_online", return_value={"new": 3, "skipped": 1}) as sync:
            for user, code in [(None, 401), ({"role": "user"}, 403)]:
                app.dependency_overrides[auth.optional_auth] = lambda: user
                self.assertEqual(client.post("/api/memory/import", json={"content": HEADER + QUOTE}).status_code, code)
                self.assertEqual(client.post("/api/memory/scan").status_code, code)
                self.assertEqual(client.post("/api/memory/fetch", json={"mode": "all"}).status_code, code)
            save.assert_not_called()
            sync.assert_not_called()
            app.dependency_overrides[auth.optional_auth] = lambda: {"role": "admin"}
            self.assertEqual(client.post("/api/memory/import", json={"content": HEADER + QUOTE}).status_code, 200)
            self.assertTrue(save.call_args.args[1])
            self.assertEqual(client.post("/api/memory/fetch", json={"mode": "api"}).status_code, 200)
            sync.assert_called_once_with("api", preview=False, allow_source_switch=False)
            self.assertEqual(client.post("/api/memory/fetch", json={"mode": "invalid"}).status_code, 422)
            self.assertEqual(client.post("/api/memory/import", json={"content": "bad"}).status_code, 422)

    def test_missing_tables_give_setup_message(self):
        with patch.object(db, "query", side_effect=[[{"t": None}], [dict.fromkeys(["stock","prices","inst","revenue"])]]):
            board = memory.dashboard()
        self.assertIn("init", board["setup"])
        self.assertFalse(board["history"])
        self.assertEqual(len(board["missing"]), 4)

    def test_ensure_env_settings_is_idempotent_and_preserves_secrets(self):
        with tempfile.TemporaryDirectory() as folder:
            env_file = Path(folder) / ".env"
            env_file.write_text("STOCK_DATA_DIR=D:\\data\nDATABASE_URL=postgresql://u:secret@localhost/twstock\n", encoding="utf-8")
            added = memory_admin.ensure_env_settings(env_file)
            self.assertEqual(added, ["MEMORY_INBOX_DIR", "MEMORY_AUTO_FETCH"])
            content = env_file.read_text(encoding="utf-8")
            self.assertIn("DATABASE_URL=postgresql://u:secret@localhost/twstock", content)
            self.assertIn("MEMORY_INBOX_DIR=", content)
            self.assertIn("MEMORY_AUTO_FETCH=all", content)
            self.assertEqual(memory_admin.ensure_env_settings(env_file), [])

    def test_online_fetch_api_and_web_modes_and_guards(self):
        # 1. 方案 1（僅官方免費 API）應抓到 Silicon Analysts (2 筆 DDR4 + 2 筆合併後 HBM outlook) 與 MemoryIndex (3 筆現貨)
        api_only = memory_fetch.collect_quotes("api", fetcher=fake_fetcher, now=NOW)
        self.assertEqual(api_only["errors"], [])
        self.assertEqual(api_only["sources"], {"silicon_analysts": 4, "memory_index": 3})
        parsed_api = quotes.parse_csv(memory_fetch.to_standard_csv(api_only["items"]))
        self.assertEqual(len(parsed_api), 7)

        # 2. 方案 2（僅公開網頁快照）應抓到 DRAMeXchange 9 筆 + CFM 2 筆 = 11 筆現貨
        web_only = memory_fetch.collect_quotes("web", fetcher=fake_fetcher, now=NOW)
        self.assertEqual(web_only["errors"], [])
        self.assertEqual(web_only["sources"], {"dramexchange": 9, "cfm": 2})
        parsed_web = quotes.parse_csv(memory_fetch.to_standard_csv(web_only["items"]))
        self.assertEqual(len(parsed_web), 11)

        # 3. 全部整合模式（all）+ 三大保護測試：
        #    - tlc_512 2026-12-21 14:40 已存在手動截圖紀錄 -> 不報衝突、直接略過
        #    - emmc_64 已有非 CFM 紀錄 22.87 USD -> 自動隔離 CFM 的 14.00 USD，但 emmc_32 正常通過
        #    - MemoryIndex 的 2026-12-24 延遲切片在 DRAMeXchange 已有 2026-12-29 最新現貨時自動讓位
        all_collected = memory_fetch.collect_quotes("all", fetcher=fake_fetcher, now=NOW)
        existing_keys = {("tlc_512", "spot", "2026-12-21", "2026-12-21 14:40")}
        latest_by_sk = {
            ("emmc_64", "spot"): ("2026-12-07", Decimal("22.87"), "使用者提供的追蹤板截圖"),
            ("tlc_512", "spot"): ("2026-12-21", Decimal("9.236"), "使用者提供的追蹤板截圖"),
        }
        dates_by_sk = {
            ("emmc_64", "spot"): {"2026-12-07"},
            ("tlc_512", "spot"): {"2026-12-21"},
        }
        accepted, skipped, notices = memory_fetch.filter_candidates(
            all_collected["items"],
            existing_keys=existing_keys,
            latest_by_sk=latest_by_sk,
            dates_by_sk=dates_by_sk,
            allow_source_switch=False,
        )
        accepted_series_kinds = {(x["series"], x["kind"], x["provider"]) for x in accepted}
        self.assertNotIn(("tlc_512", "spot", "dramexchange"), accepted_series_kinds)
        self.assertNotIn(("emmc_64", "spot", "cfm"), accepted_series_kinds)
        self.assertIn(("emmc_32", "spot", "cfm"), accepted_series_kinds)
        self.assertFalse(any(x["provider"] == "memory_index" for x in accepted))
        self.assertEqual(len(notices), 1)
        self.assertIn("emmc_64", notices[0])
        self.assertEqual(skipped, 5)  # tlc_512 + emmc_64 + 3 筆 memory_index
        # 通過過濾的資料必須 100% 通過標準 CSV 驗證
        self.assertEqual(len(quotes.parse_csv(memory_fetch.to_standard_csv(accepted))), len(accepted))

        # 4. 開啟 allow_source_switch=True 時允許 CFM 寫入 emmc_64
        accepted_sw, _, notices_sw = memory_fetch.filter_candidates(
            all_collected["items"],
            existing_keys=existing_keys,
            latest_by_sk=latest_by_sk,
            dates_by_sk=dates_by_sk,
            allow_source_switch=True,
        )
        self.assertIn(("emmc_64", "spot", "cfm"), {(x["series"], x["kind"], x["provider"]) for x in accepted_sw})
        self.assertEqual(notices_sw, [])

    def test_partial_network_failure_does_not_abort_other_sources(self):
        def flaky_fetcher(url):
            if url == memory_fetch.CFM_EMMC_URL:
                raise OSError("connection timeout")
            return fake_fetcher(url)

        res = memory_fetch.collect_quotes("web", fetcher=flaky_fetcher, now=NOW)
        self.assertEqual(res["sources"]["dramexchange"], 9)
        self.assertEqual(res["sources"]["cfm"], 0)
        self.assertEqual(len(res["errors"]), 1)
        self.assertIn("cfm", res["errors"][0])
