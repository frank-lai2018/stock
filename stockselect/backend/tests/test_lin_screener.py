import json
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

try:
    from fastapi import HTTPException
    from app.routers import lin_screener as api
except ModuleNotFoundError:
    HTTPException = None
    api = None

import test_research_lin_forward_q as tq
from app.services.lin import lin_screener as sc


class ScreenerTests(unittest.TestCase):
    def setUp(self):
        self.dates = pd.bdate_range(end="2026-12-18", periods=360)
        self.b = pd.concat({k: pd.DataFrame(100., index=self.dates, columns=["2330"])
                            for k in ("o", "h", "l", "c", "amt", "vol")}, axis=1)
        self.s = dict(y=np.zeros((360, 1)), y3=np.zeros((360, 1)),
                      m_bal=np.ones((360, 1)), sector=np.array(["半導體業"]), name=np.array(["台積電"]))
        self.tw = pd.Series(np.arange(360) + 100., index=self.dates)

    def run_scan(self, day=None, tw=None, e1=None, e2=None, base=None):
        nothing = [], dict(foreign3_unknown=0)
        with patch.object(sc.fw.data, "load", return_value=(self.b, self.s)), \
             patch.object(sc.fw.rg, "load_twse", return_value=self.tw if tw is None else tw), \
             patch.object(sc.fw, "engine1_rows", side_effect=e1 or (lambda *a: [])), \
             patch.object(sc.fw, "engine2_rows", side_effect=e2 or (lambda *a: [])), \
             patch.object(sc.fq, "sales_history", return_value=None), \
             patch.object(sc.fq, "week_list", side_effect=base or (lambda *a: nothing)):
            return sc.scan(day)

    def test_historical_scan_truncates_all_time_arrays_before_detection(self):
        def detector(b, s, mt, t):
            self.assertEqual(b.index[-1], pd.Timestamp("2026-12-17"))
            self.assertEqual(len(s["y"]), len(b))
            self.assertEqual(len(s["m_bal"]), len(b))
            self.assertEqual(len(s["sector"]), 1)
            self.assertEqual(mt.index[-1], b.index[-1])
            self.assertEqual(t, len(b) - 1)
            return []
        result = self.run_scan("2026-12-17", e1=detector)
        self.assertEqual(result["data_last_day"], "2026-12-18")
        self.assertEqual(result["as_of"], "2026-12-17")
        self.assertEqual(len(self.b), 360)

    def test_stale_index_blocks_ai_instead_of_reusing_old_value(self):
        def fail(*args):
            self.fail("AI detector must not run with stale index")
        result = self.run_scan("2026-12-17", tw=self.tw.loc[:"2026-12-16"], e2=fail, base=fail)
        self.assertIsNone(result["market"]["above_ma60"])
        self.assertIsNone(result["market"]["bear_days"])
        self.assertEqual([s["state"] for s in result["strategies"][1:]], ["指數資料不足"] * 2)
        self.assertTrue(result["warnings"])

    def test_status_ranking_and_json_missing_values(self):
        def rows(*args):
            return [dict(engine="E1", stock="2330", action="skip", reason="大盤收黑",
                         growth=True, fm20=True, f5_lots=np.nan)]
        result = self.run_scan(e1=rows)
        row = result["rows"][0]
        self.assertEqual(row["status"], "blocked")
        self.assertEqual(row["priority"], 3)
        self.assertEqual(row["name"], "台積電")
        self.assertIsNone(row["f5_lots"])
        self.assertEqual(result["strategies"][0]["blocked"], 1)
        json.dumps(result, allow_nan=False)

    def test_non_trading_day_and_insufficient_history_rejected(self):
        for day in ("2026-12-19", self.dates[10].date().isoformat()):
            with self.subTest(day=day), self.assertRaises(ValueError):
                self.run_scan(day)

    @unittest.skipIf(api is None, "fastapi is not installed in this Python environment")
    def test_http_errors_are_actionable(self):
        for error, status in ((FileNotFoundError(), 503), (ValueError("日期沒有行情"), 422)):
            with patch.object(sc, "report", side_effect=error), self.assertRaises(HTTPException) as caught:
                api.overview()
            self.assertEqual(caught.exception.status_code, status)

    def test_round11_dual_ma60_bear_exit_indicator_and_version(self):
        # Rising TAIEX & rising tech stock -> above MA60, bear_exit is False
        rising = pd.DataFrame(np.linspace(80., 140., 360)[:, None], index=self.dates, columns=["2330"])
        self.b = pd.concat({k: (rising if k != "amt" else pd.DataFrame(3e7, index=self.dates, columns=["2330"]))
                            for k in ("o", "h", "l", "c", "amt", "vol")}, axis=1)
        up_res = self.run_scan("2026-12-17")
        self.assertEqual(up_res["version"], "lin-round11-v2")
        self.assertTrue(up_res["market"]["above_ma60"])
        self.assertTrue(up_res["market"]["eq_above_ma60"])
        self.assertFalse(up_res["market"]["bear_exit"])
        self.assertEqual(up_res["market"]["bear_days"], 0)
        self.assertAlmostEqual(up_res["market"]["taiex_ma60"], self.tw.loc[:"2026-12-17"].tail(60).mean())
        self.assertEqual([s["state"] for s in up_res["strategies"][1:]], ["運作中"] * 2)

        # Falling TAIEX & falling tech stock -> both below MA60, bear_exit is True on both Thu and Fri
        falling = pd.DataFrame(np.linspace(140., 80., 360)[:, None], index=self.dates, columns=["2330"])
        self.b = pd.concat({k: (falling if k != "amt" else pd.DataFrame(3e7, index=self.dates, columns=["2330"]))
                            for k in ("o", "h", "l", "c", "amt", "vol")}, axis=1)
        down_tw = pd.Series(np.linspace(500., 200., 360), index=self.dates)
        thu_res = self.run_scan("2026-12-17", tw=down_tw)
        self.assertTrue(thu_res["market"]["bear_exit"])
        self.assertIn("雙破季線觸發清倉", thu_res["strategies"][1]["state"])
        fri_res = self.run_scan("2026-12-18", tw=down_tw)
        self.assertTrue(fri_res["market"]["bear_exit"])
        self.assertIn("雙破季線觸發清倉", fri_res["strategies"][1]["state"])
        self.assertEqual(fri_res["market"]["bear_days"], thu_res["market"]["bear_days"] + 1)

    def test_days_below_both_lines_are_counted_from_the_latest_break(self):
        tw = self.tw.copy()
        tw.iloc[-3:] = 1.                                          # 三天前起跌破；科技指數持平，不算站上季線
        self.assertEqual([self.run_scan(d, tw=tw)["market"]["bear_days"] for d in self.dates[-4:].strftime("%Y-%m-%d")], [0, 1, 2, 3])

    def base_rows(self, *args):
        row = lambda s, tier, q: dict(stock=s, action="buy", reason="", tier=tier, foreign3=tier > 0, high24="", burst=False, q=q,
                                      shapes="帶量長紅、大盤跌時抗跌", close=1., ext_pct=10., vol_ratio=np.nan, yoy=30., yoy3=40.)
        return [row("2330", np.int64(1), 2)], dict(foreign3_unknown=1)

    def test_baseline_is_a_third_list_under_observation(self):
        official = dict(engine="E2", stock="2330", action="buy", reason="", yoy3=40., growth=True, seed=True)
        result = self.run_scan("2026-12-17", e2=lambda *a: [official], base=self.base_rows)
        self.assertEqual([(s["id"], s["usage"], s["qualified"], s["blocked"]) for s in result["strategies"]],
                         [("E1", "觀察名單", 0, 0), ("E2", "主力模擬追蹤", 1, 0), ("Q", "觀察中", 1, 0)])
        row = result["rows"][-1]
        self.assertEqual((row["engine"], row["order"], row["priority"], row["q"], row["name"], row["status"]),
                         ("Q", "二（外資連買）", 1, 2, "台積電", "qualified"))
        self.assertEqual((row["close"], row["signal_day"], row["vol_ratio"], row["foreign3"], row["high24"]), (100., "2026-12-17", None, True, None))
        self.assertIn("研究基準有 1 檔缺外資資料，先買順序以沒有連買計", result["warnings"])
        json.dumps(result, allow_nan=False)

    def test_baseline_looks_on_thursdays_only(self):
        def fail(*args):
            self.fail("the baseline has no list on other days")
        result = self.run_scan("2026-12-18", base=fail)
        self.assertIn("非週四", result["strategies"][2]["state"])

    def test_an_error_in_the_baseline_leaves_the_official_list(self):
        def broken(*args):
            raise KeyError("f_net")
        official = dict(engine="E2", stock="2330", action="buy", reason="", yoy3=40., growth=True, seed=False)
        result = self.run_scan("2026-12-17", e2=lambda *a: [official], base=broken)
        self.assertEqual([r["engine"] for r in result["rows"]], ["E2"])
        self.assertEqual([s["state"] for s in result["strategies"][1:]], ["運作中", "這次算不出來"])
        self.assertIn("研究基準名單這次算不出來（KeyError），正式策略不受影響", result["warnings"])

    def test_shared_ai_detector_is_thursday_only(self):
        # Guard in the actual shared implementation, before theme or sales loading.
        self.assertEqual(sc.fw.engine2_rows(self.b, pd.DataFrame(), 359), [])


class SameListAsTheRecord(tq.Case):
    def test_page_shows_what_was_recorded_that_evening(self):
        b, s, sales = tq.world()
        s = dict(s, m_bal=np.ones(b.o.shape))
        self.scan(b, s, sales, tq.market())
        log = pd.read_csv(sc.fq.LOG, dtype={"stock": str}).fillna({"reason": ""})
        with patch.object(sc.fw.data, "load", return_value=(b, s)), patch.object(sc.fw.rg, "load_twse", return_value=tq.market()), \
             patch.object(sc.fw, "engine2_rows", return_value=[]):
            data = sc.scan("2026-06-11", folder=self.out)          # 快取裡已經有之後兩週的行情
        rows = [r for r in data["rows"] if r["engine"] == "Q"]
        self.assertEqual([r["order"] for r in rows], ["一（外資連買＋營收創高）", "二（外資連買）", "三"])
        for k in ("stock", "name", "sector", "reason", "tier", "q", "ext_pct", "vol_ratio", "yoy", "yoy3"):
            self.assertEqual([r[k] for r in rows], log[k].tolist(), k)


if __name__ == "__main__":
    unittest.main()
