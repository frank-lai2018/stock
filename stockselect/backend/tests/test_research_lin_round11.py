import research  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

import research_lin_round11 as r11
import research_lin_round11_html as r11_html


def make_bars(closes_1d, highs_1d=None, lows_1d=None, opens_1d=None):
    n = len(closes_1d)
    dates = pd.bdate_range("2024-01-01", periods=n)
    c = pd.DataFrame({"S0": closes_1d}, index=dates, dtype=float)
    o = pd.DataFrame({"S0": opens_1d if opens_1d is not None else closes_1d}, index=dates, dtype=float)
    h = pd.DataFrame({"S0": highs_1d if highs_1d is not None else c["S0"] * 1.01}, index=dates, dtype=float)
    l = pd.DataFrame({"S0": lows_1d if lows_1d is not None else c["S0"] * 0.99}, index=dates, dtype=float)
    amt = pd.DataFrame({"S0": 30_000_000.0}, index=dates, dtype=float)
    vol = pd.DataFrame({"S0": 1000.0}, index=dates, dtype=float)
    return pd.concat(dict(o=o, h=h, l=l, c=c, amt=amt, vol=vol), axis=1)


class Round11Tests(unittest.TestCase):
    def test_trailing_stop_lets_winner_run_past_20pct_and_exits_next_open_without_lookahead(self):
        # Signal i=0 -> entry first=1 at open 100.
        # Stock climbs to 130, 160, 200 (+100%!), then closes at 168 on day 5 (16% drop from peak 200 >= 15% trail).
        # Must NOT exit on day 5; MUST exit at open of day 6 (165).
        closes = [100.0, 105.0, 130.0, 160.0, 200.0, 168.0, 160.0, 155.0]
        opens  = [100.0, 100.0, 106.0, 131.0, 162.0, 195.0, 165.0, 158.0]
        highs  = [101.0, 106.0, 132.0, 162.0, 202.0, 196.0, 166.0, 159.0]
        lows   = [ 99.0,  99.0, 105.0, 129.0, 160.0, 167.0, 159.0, 154.0]
        b = make_bars(closes, highs, lows, opens)
        arrays = r11.g.market_arrays(b)
        res = r11.outcome_swing(arrays, b.c.to_numpy(), 0, 0, horizon=None, gain=None, loss=0.20, trail=0.15)
        self.assertEqual(res["status"], "closed")
        self.assertEqual(res["entry_i"], 1)
        self.assertEqual(res["exit_i"], 6)
        self.assertEqual(res["reason"], "trail_exit")
        expected_net = 100.0 * (165.0 * 0.999 / (100.0 * 1.001) - 1.0 - 0.006)
        self.assertAlmostEqual(res["net"], expected_net, places=9)

    def test_ma_exit_triggers_on_close_below_ma_and_defers_if_limit_down_locked(self):
        # 25 sessions: stock rises above MA20, then closes below MA20 on day 22;
        # day 23 is locked limit-down, so exit defers to day 24 open.
        closes = [100.0] * 21 + [110.0, 95.0, 85.5, 82.0]
        opens  = [100.0] * 21 + [105.0, 108.0, 85.5, 83.0]
        highs  = [101.0] * 21 + [112.0, 109.0, 85.5, 84.0]
        lows   = [ 99.0] * 21 + [104.0,  94.0, 85.5, 81.0]
        b = make_bars(closes, highs, lows, opens)
        arrays = r11.g.market_arrays(b)
        self.assertFalse(arrays[4][23, 0])  # day 23 is locked limit-down
        ma20 = b.c.rolling(20, min_periods=20).mean().to_numpy()
        res = r11.outcome_swing(arrays, b.c.to_numpy(), 20, 0, horizon=None, gain=None, loss=0.30, ma_arr=ma20)
        self.assertEqual(res["entry_i"], 21)
        self.assertEqual(res["exit_i"], 24)
        self.assertEqual(res["reason"], "ma_exit")
        expected_net = 100.0 * (83.0 * 0.999 / (105.0 * 1.001) - 1.0 - 0.006)
        self.assertAlmostEqual(res["net"], expected_net, places=9)

    def test_initial_hard_stop_still_protects_intraday_when_target_is_uncapped(self):
        closes = [100.0, 95.0, 78.0, 75.0]
        opens  = [100.0, 100.0, 94.0, 76.0]
        highs  = [101.0, 101.0, 95.0, 77.0]
        lows   = [ 99.0,  94.0, 77.0, 74.0]
        b = make_bars(closes, highs, lows, opens)
        arrays = r11.g.market_arrays(b)
        res = r11.outcome_swing(arrays, b.c.to_numpy(), 0, 0, horizon=None, gain=None, loss=0.20, trail=0.20)
        self.assertEqual(res["exit_i"], 2)
        self.assertEqual(res["reason"], "stop")
        stop_px = 100.0 * 1.001 * 0.80
        expected_net = 100.0 * (stop_px * 0.999 / (100.0 * 1.001) - 1.0 - 0.006)
        self.assertAlmostEqual(res["net"], expected_net, places=9)

    def test_dual_level_verdict_checks_parent_upgrade_separately_from_core(self):
        rows = []
        cfg = {
            "core":      {"2012-16": (10, -15), "2017-23": (12.0, -28.5), "2024-26": (27.8, -25.4), "2017-26": (16.4, -28.5)},
            "X_dual60":  {"2012-16": (9.5, -15),"2017-23": (12.7, -24.4), "2024-26": (36.7, -20.6), "2017-26": (19.3, -24.8)},
            "X_dd10":    {"2012-16": (8.7, -15),"2017-23": (13.0, -25.2), "2024-26": (33.6, -20.6), "2017-26": (18.9, -25.4)},
            "C_dual60":  {"2012-16": (9.0, -14),"2017-23": (13.2, -23.0), "2024-26": (37.5, -19.5), "2017-26": (20.1, -23.0)},
            "C_dd10":    {"2012-16": (8.5, -14),"2017-23": (12.8, -24.0), "2024-26": (34.0, -20.0), "2017-26": (19.1, -24.0)},
            "T_nocap60": {"2012-16": (9.5, -15),"2017-23": (13.0, -25.5), "2024-26": (40.0, -21.0), "2017-26": (22.0, -25.5)},
            "T_trail15": {"2012-16": (9.0, -15),"2017-23": (11.5, -24.0), "2024-26": (30.0, -20.0), "2017-26": (17.0, -24.0)},
            "T_trail20": {"2012-16": (9.0, -15),"2017-23": (13.5, -24.5), "2024-26": (42.0, -20.0), "2017-26": (22.5, -24.5)},
            "T_ma20":    {"2012-16": (8.0, -15),"2017-23": (11.0, -23.0), "2024-26": (26.0, -19.0), "2017-26": (15.5, -23.0)},
            "T_ma50":    {"2012-16": (9.0, -15),"2017-23": (12.8, -24.8), "2024-26": (38.0, -20.5), "2017-26": (20.0, -24.8)},
        }
        for v, segs in cfg.items():
            for seg, (cagr, mdd) in segs.items():
                for seed in range(5):
                    rows.append(dict(segment=seg, variant=v, seed=seed, cagr=cagr, mdd=mdd,
                                     total=100.0, sharpe=1.0, calmar=cagr / abs(mdd),
                                     trades=40, avg_hold=30.0, invested_pct=50.0))
        bench_df = pd.DataFrame([dict(segment="2017-26", cagr=21.29)])
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(r11, "OUT", Path(tmp)):
                r11.summarize(pd.DataFrame(rows), bench_df)
                ver = pd.read_csv(Path(tmp) / "verdict.csv").set_index("variant")
        # C_dual60 beats X_dual60 on all 4 gates -> passed=True
        self.assertTrue(bool(ver.loc["C_dual60", "passed"]))
        # C_dd10 beats core on all 4 gates (pass_core=True), but lags X_dd10 in 2017-23 (12.8 < 13.0) -> passed=False
        self.assertTrue(bool(ver.loc["C_dd10", "pass_core"]))
        self.assertFalse(bool(ver.loc["C_dd10", "passed"]))
        # T_nocap60 beats 0050 and passes vs core, but MDD -25.5 deeper than X_dual60 -24.8 -> passed=False, pass_core=True, beat_0050=True
        self.assertTrue(bool(ver.loc["T_nocap60", "beat_0050"]))
        self.assertTrue(bool(ver.loc["T_nocap60", "pass_core"]))
        self.assertFalse(bool(ver.loc["T_nocap60", "passed"]))
        # T_trail20 beats X_dual60 on all 4 gates AND beats 0050 -> passed=True, beat_0050=True
        self.assertTrue(bool(ver.loc["T_trail20", "passed"]))
        self.assertTrue(bool(ver.loc["T_trail20", "beat_0050"]))

    def test_saved_round11_outputs_reproduce_round10_and_render_html(self):
        ver = pd.read_csv(r11.OUT / "verdict.csv").set_index("variant")
        acc = pd.read_csv(r11.OUT / "accounts.csv")
        r10_acc = pd.read_csv(r11.r10.OUT / "accounts.csv")
        self.assertEqual(set(ver[ver.passed].index), {"C_dd10", "T_trail15"})
        self.assertEqual(set(ver[ver.beat_0050].index), {"T_nocap60", "T_trail15", "T_trail20", "T_ma50"})
        for base in ("core", "X_dual60", "X_dd10"):
            c11 = acc[acc.variant == base].set_index("segment")
            c10 = r10_acc[r10_acc.variant == base].set_index("segment")
            np.testing.assert_allclose(c11.loc[c10.index, "cagr"], c10["cagr"], atol=1e-6)
            np.testing.assert_allclose(c11.loc[c10.index, "mdd"], c10["mdd"], atol=1e-6)
        html_panel = r11_html.compare()
        self.assertIn("T_trail15", html_panel)
        self.assertTrue(r11_html.REPORT.with_suffix(".html").exists())


if __name__ == "__main__":
    unittest.main()
