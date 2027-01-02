import research  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

import research_lin_round10 as r10
import research_lin_round10_html as r10_html


def make_bars(closes_2d, amounts=30_000_000.0):
    dates = pd.bdate_range("2024-01-01", periods=len(closes_2d))
    cols = [f"S{k}" for k in range(closes_2d.shape[1])]
    c = pd.DataFrame(closes_2d, index=dates, columns=cols, dtype=float)
    o = c.copy()
    h = c * 1.02
    l = c * 0.98
    amt = pd.DataFrame(amounts, index=dates, columns=cols, dtype=float)
    vol = pd.DataFrame(1000.0, index=dates, columns=cols, dtype=float)
    return pd.concat(dict(o=o, h=h, l=l, c=c, amt=amt, vol=vol), axis=1)


class Round10Tests(unittest.TestCase):
    def test_outcome_bear_exit_executes_at_next_open_without_same_day_lookahead(self):
        # Signal day i=1 -> entry at first=2 open (100 * 1.001).
        # Bear exit triggers at close of day 3 -> must NOT exit on day 3, MUST exit at open of day 4 (95).
        c = np.array([[100.0], [100.0], [100.0], [98.0], [95.0], [90.0], [85.0]])
        b = make_bars(c)
        arrays = r10.g.market_arrays(b)
        bear = np.array([False, False, False, True, False, False, False])
        res = r10.outcome_with_bear_exit(arrays, b.c.to_numpy(), 1, 0, bear_exit=bear, rule=(60, 0.20, 0.20))
        self.assertEqual(res["status"], "closed")
        self.assertEqual(res["entry_i"], 2)
        self.assertEqual(res["exit_i"], 4)
        self.assertEqual(res["reason"], "bear_exit")
        expected_net = 100 * (95.0 * 0.999 / (100.0 * 1.001) - 1 - 0.006)
        self.assertAlmostEqual(res["net"], expected_net, places=9)

    def test_outcome_bear_exit_defers_when_next_session_is_limit_down_locked(self):
        # Bear exit triggers at close of day 2 -> wants to exit at day 3 open,
        # but day 3 is locked limit-down (h == l and c <= prev * 0.905), so must defer to day 4 open (83).
        c = np.array([[100.0], [100.0], [100.0], [90.0], [83.0], [84.0]])
        b = make_bars(c)
        # Force day 3 to be flat locked limit-down
        b.loc[b.index[3], ("o", "S0")] = 90.0
        b.loc[b.index[3], ("h", "S0")] = 90.0
        b.loc[b.index[3], ("l", "S0")] = 90.0
        arrays = r10.g.market_arrays(b)
        self.assertFalse(arrays[4][3, 0])  # day 3 is not sellable
        bear = np.array([False, False, True, False, False, False])  # even if day 3 recovers/clears flag, order is latched
        res = r10.outcome_with_bear_exit(arrays, b.c.to_numpy(), 1, 0, bear_exit=bear, rule=(60, 0.20, 0.20))
        self.assertEqual(res["exit_i"], 4)
        self.assertEqual(res["reason"], "bear_exit")
        expected_net = 100 * (83.0 * 0.999 / (100.0 * 1.001) - 1 - 0.006)
        self.assertAlmostEqual(res["net"], expected_net, places=9)

    def test_regime_flags_are_strictly_causal(self):
        rng = np.random.default_rng(42)
        prices = 100 * np.exp(np.cumsum(rng.normal(0.0005, 0.02, (280, 4)), axis=0))
        b = make_bars(prices)
        tw = pd.Series(15000 * np.exp(np.cumsum(rng.normal(0.0004, 0.012, 280))), index=b.index)
        mt_full = r10.pf.rg.market_regime_table(b, {}, tw)
        flags_full = r10.regime_flags(b, mt_full)

        # Mutate future after day 220 brutally and ensure days < 220 do not change.
        b2 = b.copy()
        b2.iloc[220:] *= 0.2
        tw2 = tw.copy()
        tw2.iloc[220:] *= 0.2
        mt_cut = r10.pf.rg.market_regime_table(b2, {}, tw2)
        flags_cut = r10.regime_flags(b2, mt_cut)
        pd.testing.assert_frame_equal(flags_full.iloc[:220], flags_cut.iloc[:220])

    def test_two_day_below_ma60_requires_consecutive_closes(self):
        prices = np.full((90, 2), 100.0)
        b = make_bars(prices)
        tw_vals = np.linspace(90.0, 110.0, 90)  # rising series so tw > tw_ma60 before day 70
        tw_vals[70] = 85.0   # 1st day below MA60
        tw_vals[71] = 115.0  # bounces back above MA60
        tw_vals[75] = 85.0   # 1st day below MA60
        tw_vals[76] = 84.0   # 2nd consecutive day below MA60
        tw = pd.Series(tw_vals, index=b.index)
        mt = r10.pf.rg.market_regime_table(b, {}, tw)
        flags = r10.regime_flags(b, mt)
        self.assertTrue(flags.X_ma60.iat[70])
        self.assertFalse(flags.X_ma60_2d.iat[70])
        self.assertFalse(flags.X_ma60_2d.iat[71])
        self.assertFalse(flags.X_ma60_2d.iat[75])
        self.assertTrue(flags.X_ma60_2d.iat[76])

    def test_verdict_requires_positive_full_cagr_nonnegative_subperiods_and_no_deeper_mdd(self):
        rows = []
        variants = {
            "core":   {"2012-16": (10, -15), "2017-23": (12, -28), "2024-26": (27, -25), "2017-26": (16.3, -28.5)},
            "pass_v": {"2012-16": (9, -14),  "2017-23": (12.5, -22), "2024-26": (27.1, -20), "2017-26": (17.0, -22.0)},
            "low_24": {"2012-16": (11, -12), "2017-23": (14.0, -18), "2024-26": (25.0, -18), "2017-26": (17.2, -18.0)},
            "low_all":{"2012-16": (11, -12), "2017-23": (12.1, -18), "2024-26": (27.0, -18), "2017-26": (16.1, -18.0)},
        }
        for v, segs in variants.items():
            for seg, (cagr, mdd) in segs.items():
                for seed in range(5):
                    rows.append(dict(
                        segment=seg, variant=v, seed=seed, cagr=cagr, mdd=mdd,
                        total=100.0, sharpe=1.0, calmar=cagr / abs(mdd),
                        trades=50, bear_exits=5, bear_exit_pct=10.0, invested_pct=50.0,
                    ))
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(r10, "OUT", Path(tmp)):
                r10.summarize(pd.DataFrame(rows))
                ver = pd.read_csv(Path(tmp) / "verdict.csv").set_index("variant")
        self.assertTrue(bool(ver.loc["pass_v", "passed"]))
        self.assertFalse(bool(ver.loc["low_24", "passed"]))
        self.assertFalse(bool(ver.loc["low_all", "passed"]))

    def test_saved_round10_outputs_reproduce_baseline_and_render_html(self):
        ver = pd.read_csv(r10.OUT / "verdict.csv")
        acc = pd.read_csv(r10.OUT / "accounts.csv")
        r9_acc = pd.read_csv(r10.r9.OUT / "accounts.csv")
        self.assertEqual(set(ver[ver.passed].variant), {"E_eq60", "X_dd10", "X_dual60"})
        c10 = acc[acc.variant == "core"].set_index("segment")
        c9 = r9_acc[r9_acc.variant == "core"].set_index("segment")
        np.testing.assert_allclose(c10.loc[c9.index, "cagr"], c9["cagr"], atol=1e-6)
        np.testing.assert_allclose(c10.loc[c9.index, "mdd"], c9["mdd"], atol=1e-6)
        html_panel = r10_html.compare()
        self.assertIn("X_dual60", html_panel)
        self.assertTrue(r10_html.REPORT.with_suffix(".html").exists())


if __name__ == "__main__":
    unittest.main()
