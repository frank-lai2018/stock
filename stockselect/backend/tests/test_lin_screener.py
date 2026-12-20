import json
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
from fastapi import HTTPException

from app import lin_screener as sc
from app.routers import lin_screener as api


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

    def test_http_errors_are_actionable(self):
        for error, status in ((FileNotFoundError(), 503), (ValueError("日期沒有行情"), 422)):
            with patch.object(sc, "report", side_effect=error), self.assertRaises(HTTPException) as caught:
                api.overview()
            self.assertEqual(caught.exception.status_code, status)

    def test_shared_ai_detector_is_thursday_only(self):
        # Guard in the actual shared implementation, before theme or sales loading.
        self.assertEqual(sc.fw.engine2_rows(self.b, pd.DataFrame(), 359), [])


if __name__ == "__main__":
    unittest.main()
