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

from app import lin_screener as sc


class ScreenerTests(unittest.TestCase):
    def setUp(self):
        self.dates = pd.bdate_range(end="2026-12-18", periods=360)
        self.b = pd.concat({k: pd.DataFrame(100., index=self.dates, columns=["2330"])
                            for k in ("o", "h", "l", "c", "amt", "vol")}, axis=1)
        self.s = dict(y=np.zeros((360, 1)), y3=np.zeros((360, 1)),
                      m_bal=np.ones((360, 1)), sector=np.array(["半導體業"]), name=np.array(["台積電"]))
        self.tw = pd.Series(np.arange(360) + 100., index=self.dates)

    def run_scan(self, day=None, tw=None, e1=None, e2=None):
        with patch.object(sc.fw.data, "load", return_value=(self.b, self.s)), \
             patch.object(sc.fw.rg, "load_twse", return_value=self.tw if tw is None else tw), \
             patch.object(sc.fw, "engine1_rows", side_effect=e1 or (lambda *a: [])), \
             patch.object(sc.fw, "engine2_rows", side_effect=e2 or (lambda *a: [])):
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
        result = self.run_scan("2026-12-17", tw=self.tw.loc[:"2026-12-16"], e2=fail)
        self.assertIsNone(result["market"]["above_ma60"])
        self.assertEqual(result["strategies"][1]["state"], "指數資料不足")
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
        self.assertEqual(up_res["version"], "lin-round11-v1")
        self.assertTrue(up_res["market"]["above_ma60"])
        self.assertTrue(up_res["market"]["eq_above_ma60"])
        self.assertFalse(up_res["market"]["bear_exit"])
        self.assertEqual(up_res["strategies"][1]["state"], "運作中")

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

    def test_shared_ai_detector_is_thursday_only(self):
        # Guard in the actual shared implementation, before theme or sales loading.
        self.assertEqual(sc.fw.engine2_rows(self.b, pd.DataFrame(), 359), [])


if __name__ == "__main__":
    unittest.main()
