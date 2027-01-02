import importlib.util
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from app.routers import brooks as api
from app.services import brooks

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("brooks_monthly_under_test", ROOT / "ai_brook" / "brooks_research" / "monthly.py")
monthly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monthly)

STATE = dict(run=20, gap=21, crash_on="2026-11-20", allowed=False, reason="走過頭。", next="再等。", c1_signal=False,
             c1_note="還沒跌破。", g1_allowed=1, g1_picks=[])


class BrooksTest(unittest.TestCase):
    def test_month_end_list_is_saved_once(self):
        days = ["2026-12-29", "2026-12-30", "2026-12-31"]
        self.assertEqual(monthly.pending(days[:2], set(), False), [])
        self.assertEqual(monthly.pending(days, set(), True), ["2026-12-31"])
        self.assertEqual(monthly.pending(days, {"2026-12-31"}, True), [])

    def test_missed_month_end_is_saved_on_the_next_run(self):
        days = ["2026-12-31", "2027-01-04", "2027-01-05"]
        self.assertEqual(monthly.pending(days, set(), False), ["2026-12-31"])
        self.assertEqual(monthly.pending(days, {"2026-12-31"}, False), [])

    def test_months_before_the_first_record_are_never_backfilled(self):
        self.assertEqual(monthly.pending(["2026-11-30", "2026-12-01"], set(), False), [])
        self.assertEqual(monthly.pending([], set(), False), [])

    def test_earliest_month_to_buy_again(self):
        self.assertEqual(monthly.add_months("2026-12", 10), "2027-10")
        self.assertEqual(monthly.add_months("2026-12", -12), "2025-12")
        self.assertIn("最早 2027 年 10 月底", monthly.next_step(20, 30, "2026-12", False))   # 月底前仍可能在這個月跌破
        self.assertIn("最早 2027 年 11 月底", monthly.next_step(20, 30, "2026-12", True))
        self.assertIn("再等 7 個月，最早 2027 年 7 月底", monthly.next_step(0, 3, "2026-12", True))
        self.assertIn("隔天開盤買", monthly.next_step(5, 12, "2026-12", True))

    def test_c1_note_uses_plain_words(self):
        self.assertEqual(monthly.plain("月收盤還沒跌破 20 個月均線，第二批先不動用"), "月收盤還沒跌破 20 個月均線，先不買")
        self.assertNotIn("第二批", "".join(monthly.plain(k) for k in monthly.C1_WORDS))

    def test_strategy_state_follows_the_market(self):
        by_id = {s["id"]: s for s in monthly.strategies(STATE)}
        self.assertEqual([by_id[k]["tone"] for k in ("S1", "C1", "E1", "G1")], ["wait", "wait", "small", "wait"])
        good = dict(STATE, run=5, crash_on=None, allowed=True, c1_signal=True, g1_allowed=2,
                    g1_picks=[dict(id="006207", name="復華滬深", market="上海"), dict(id="00652", name="富邦印度", market="印度")])
        by_id = {s["id"]: s for s in monthly.strategies(good)}
        self.assertEqual([by_id[k]["tone"] for k in ("S1", "C1", "E1", "G1")], ["yes"] * 4)
        self.assertIn("名單有中國", by_id["G1"]["why"])

    def test_page_reads_the_saved_file_and_warns_when_it_is_old(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "brooks" / "latest.json"
            monthly.write(dict(as_of="2026-12-31", records=[]), path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["as_of"], "2026-12-31")
            self.assertEqual(brooks.report(path, date(2027, 1, 4))["warnings"], [])
            self.assertIn("已經 11 天沒有更新", brooks.report(path, date(2027, 1, 11))["warnings"][0])
            self.assertFalse(path.with_suffix(".tmp").exists())

    def test_missing_file_tells_the_user_what_to_run(self):
        with patch.object(brooks, "report", side_effect=FileNotFoundError):
            with self.assertRaises(HTTPException) as caught:
                api.overview()
        self.assertEqual(caught.exception.status_code, 503)
        self.assertIn("nightly.py --only brooks", caught.exception.detail)

    def test_records_include_electronics_short_basket(self):
        import pandas as pd
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as folder:
            keep = Path(folder)
            pd.DataFrame([
                dict(signal="2026-12-31", allowed="否", reason="走過頭", rank="1", stock_id="2330", name="台積電", close="1000", recorded="2026-12-31 14:00"),
                dict(signal="2026-12-31", allowed="否", reason="走過頭", rank="2", stock_id="2454", name="聯發科", close="1200", recorded="2026-12-31 14:00"),
            ]).to_csv(keep / "s1e_signals.csv", index=False, encoding="utf-8-sig")
            fake_s1 = SimpleNamespace(
                KEEP=keep,
                crate=lambda codes, first, index, plan: dict(狀態="下個交易日開盤期滿", 買進日=first, 日期="2027-07-02", 天數=121, 平均=0.98, 淨報酬=-0.028, 賺錢=0, 沒買到=[], 明細={"2330": -0.01, "2454": -0.03}),
            )
            idx = pd.Series([37000.0, 37100.0, 36500.0], index=["2026-12-31", "2027-01-04", "2027-07-02"])
            recs = monthly.records(fake_s1, idx)
            self.assertEqual(len(recs), 1)
            self.assertEqual(recs[0]["strategy"], "S1電短")
            self.assertEqual(recs[0]["state"], "明天開盤全部賣出")
            self.assertEqual(recs[0]["net"], -2.8)


if __name__ == "__main__":
    unittest.main()
