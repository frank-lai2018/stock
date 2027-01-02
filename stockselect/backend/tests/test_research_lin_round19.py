import research  # noqa: F401
import unittest

import numpy as np
import pandas as pd

import research_lin_round15 as r15
import research_lin_round19 as r19
import research_lin_round19_html as r19_html


def make_bars(n=45, price=100.0):
    dates = pd.bdate_range("2024-01-01", periods=n)
    cols = pd.MultiIndex.from_product([["o", "h", "l", "c", "amt", "vol"], ["2330"]])
    arr = np.column_stack([
        np.full(n, price),
        np.full(n, price + 2.0),
        np.full(n, price - 2.0),
        np.full(n, price + 1.0),
        np.full(n, 50e6),
        np.full(n, 1000.0),
    ])
    return pd.DataFrame(arr, index=dates, columns=cols)


class Round19Tests(unittest.TestCase):
    def test_weekly_attack_bar_never_leaks_friday(self):
        b = make_bars(20)
        # 2024-01-08 is Monday (idx 5), 2024-01-11 is Thursday (idx 8), 2024-01-12 is Friday (idx 9)
        b.iloc[5] = [np.nan, np.nan, np.nan, np.nan, 0.0, 0.0]  # Missing Monday
        b.iloc[6] = [100.0, 103.0, 96.0, 102.0, 50e6, 1000.0]   # Tuesday first valid open = 100, low = 96
        b.iloc[7] = [102.0, 108.0, 101.0, 106.0, 50e6, 1200.0]  # Wednesday high = 108
        b.iloc[8] = [106.0, 111.0, 105.0, 110.0, 50e6, 1800.0]  # Thursday signal close = 110, high = 111
        b.iloc[9] = [60.0, 199.0, 40.0, 50.0, 50e6, 9000.0]     # Extreme Friday must never leak
        sub = pd.DataFrame([dict(i=8, j=0)])
        atk = r19.attack_bars(b, "week", sub)
        self.assertEqual((atk["O"][0], atk["H"][0], atk["L"][0], atk["C"][0], atk["M"][0]),
                         (100.0, 111.0, 96.0, 110.0, 105.0))

    def test_pre_quality_strictly_causal_and_boundaries(self):
        b = make_bars(35)
        twse = np.linspace(1000.0, 1034.0, 35)
        # Create two market down days inside [i-19, i] where stock outperforms market
        i = 25
        twse[20] = twse[19] * 0.98
        twse[23] = twse[22] * 0.98
        # Rising lows in [i-5..i-1] = [20..24], small controlled bars, up-vol > 1.2 * down-vol
        for t in range(15, 25):
            if t % 2 == 0:
                b.iloc[t] = [100.0, 102.0, 99.0 + 0.2 * (t - 15), 101.0, 50e6, 1500.0]
            else:
                b.iloc[t] = [101.0, 101.5, 99.0 + 0.2 * (t - 15), 100.5, 50e6, 800.0]
        # Signal bar i=25: O=100, H=108, L=100, C=106 (pos=0.75, body=+6%), vol high
        b.iloc[i] = [100.0, 108.0, 100.0, 106.0, 80e6, 2000.0]
        ratio = (b.vol / b.vol.shift().rolling(20).mean()).to_numpy()
        sub = pd.DataFrame([dict(i=i, j=0)])
        atk = r19.attack_bars(b, "day", sub)
        pre1 = r19.pre_quality(b.o.to_numpy(), b.l.to_numpy(), b.c.to_numpy(),
                               b.vol.to_numpy(), ratio, twse, sub, atk)
        self.assertEqual(int(pre1["q_score"][0]), 4)

        # Mutate future bars i+1..end wildly; pre_quality must not change
        b2 = b.copy()
        b2.iloc[i + 1:] = np.nan
        twse2 = twse.copy()
        twse2[i + 1:] = 10.0
        ratio2 = (b2.vol / b2.vol.shift().rolling(20).mean()).to_numpy()
        pre2 = r19.pre_quality(b2.o.to_numpy(), b2.l.to_numpy(), b2.c.to_numpy(),
                               b2.vol.to_numpy(), ratio2, twse2, sub, atk)
        for k in ("qa", "qv", "qs", "qr", "q_score"):
            np.testing.assert_array_equal(pre1[k], pre2[k])

        # Disqualify QS with a >=3% black bar on i-2
        b3 = b.copy()
        prev_c = float(b3.c.iloc[i - 3, 0])
        b3.iloc[i - 2] = [prev_c * 1.01, prev_c * 1.01, prev_c * 0.97, prev_c * 0.975, 50e6, 800.0]
        pre3 = r19.pre_quality(b3.o.to_numpy(), b3.l.to_numpy(), b3.c.to_numpy(),
                               b3.vol.to_numpy(), ratio, twse, sub, atk)
        self.assertFalse(pre3["qs"][0])

    def test_h3_h5_exact_midpoint_and_missing(self):
        b = make_bars(20)
        b.iloc[2] = [100.0, 110.0, 99.0, 108.0, 50e6, 1500.0]  # M = 104
        for t in range(3, 8):
            b.iloc[t] = [104.5, 106.0, 103.5, 104.0, 50e6, 900.0]  # Exact close at M = 104
        sub = pd.DataFrame([dict(i=2, j=0)])
        atk = r19.attack_bars(b, "day", sub)
        ratio = np.ones((20, 1))
        liq = np.ones((20, 1), dtype=bool)
        twse = np.linspace(100.0, 119.0, 20)
        post = r19.scan_post(b.o.to_numpy(), b.h.to_numpy(), b.l.to_numpy(), b.c.to_numpy(),
                             b.vol.to_numpy(), ratio, liq, twse, sub, atk)
        self.assertTrue(post["h3"][0] and post["h5"][0])
        self.assertFalse(post["c3_below_m"][0])

        # Dip below M on i+4 breaks H5 while keeping H3 intact
        b.iloc[6, 3] = 103.9
        post2 = r19.scan_post(b.o.to_numpy(), b.h.to_numpy(), b.l.to_numpy(), b.c.to_numpy(),
                              b.vol.to_numpy(), ratio, liq, twse, sub, atk)
        self.assertTrue(post2["h3"][0])
        self.assertFalse(post2["h5"][0])

        # Missing quote on i+2 invalidates ok3 and ok5
        b.iloc[4, 3] = np.nan
        post3 = r19.scan_post(b.o.to_numpy(), b.h.to_numpy(), b.l.to_numpy(), b.c.to_numpy(),
                              b.vol.to_numpy(), ratio, liq, twse, sub, atk)
        self.assertFalse(post3["ok3"][0] or post3["ok5"][0])

    def test_vq_sc_and_rs_branches(self):
        b = make_bars(20)
        b.iloc[2] = [100.0, 110.0, 100.0, 108.0, 50e6, 1500.0]  # M=104, L=100
        # 5 small bars: 2 down on low vol, 3 up on higher vol, lows stepping up
        bars5 = [
            (107.5, 108.0, 104.0, 107.0, 600.0),   # i+1 down
            (107.0, 107.5, 104.2, 106.5, 500.0),   # i+2 down
            (106.5, 108.0, 104.5, 107.5, 1200.0),  # i+3 up
            (107.5, 109.0, 105.0, 108.5, 1300.0),  # i+4 up, low>=min(i+1..i+3)=104.0
            (108.5, 109.5, 105.5, 109.0, 1400.0),  # i+5 up
        ]
        for off, (o_, h_, l_, c_, v_) in enumerate(bars5, 1):
            b.iloc[2 + off] = [o_, h_, l_, c_, 50e6, v_]
        sub = pd.DataFrame([dict(i=2, j=0)])
        atk = r19.attack_bars(b, "day", sub)
        ratio = np.full((20, 1), 0.7)
        liq = np.ones((20, 1), dtype=bool)

        # Market monotonic up -> RS untested
        tw_up = np.linspace(100.0, 119.0, 20)
        p_untested = r19.scan_post(b.o.to_numpy(), b.h.to_numpy(), b.l.to_numpy(), b.c.to_numpy(),
                                   b.vol.to_numpy(), ratio, liq, tw_up, sub, atk)
        self.assertEqual((p_untested["vq"][0], p_untested["vq_kind"][0], p_untested["sc"][0],
                          p_untested["rs_state"][0], p_untested["ctrl"][0]),
                         (True, "mixed_good", True, "untested", 3))

        # Market drops on i+2 and stock holds M & beats 5d market -> RS pass
        tw_dip = tw_up.copy()
        tw_dip[4] = tw_dip[3] - 2.0
        tw_dip[7] = tw_dip[2] * 0.99
        p_pass = r19.scan_post(b.o.to_numpy(), b.h.to_numpy(), b.l.to_numpy(), b.c.to_numpy(),
                               b.vol.to_numpy(), ratio, liq, tw_dip, sub, atk)
        self.assertEqual(p_pass["rs_state"][0], "pass")

        # Pure pullback on shrink volume <= 0.8 -> shrink_rest (VQ True), heavy volume -> heavy_drop (VQ False)
        for off in range(1, 6):
            b.iloc[2 + off] = [108.0 - off * 0.5, 108.5, 104.5, 107.5 - off * 0.5, 50e6, 700.0]
        p_shrink = r19.scan_post(b.o.to_numpy(), b.h.to_numpy(), b.l.to_numpy(), b.c.to_numpy(),
                                 b.vol.to_numpy(), np.full((20, 1), 0.75), liq, tw_dip, sub, atk)
        self.assertEqual((p_shrink["vq"][0], p_shrink["vq_kind"][0]), (True, "shrink_rest"))
        p_heavy = r19.scan_post(b.o.to_numpy(), b.h.to_numpy(), b.l.to_numpy(), b.c.to_numpy(),
                                b.vol.to_numpy(), np.full((20, 1), 1.1), liq, tw_dip, sub, atk)
        self.assertEqual((p_heavy["vq"][0], p_heavy["vq_kind"][0]), (False, "heavy_drop"))

    def test_secondary_launch_c2_f2_runaway_and_first_chance(self):
        sub = pd.DataFrame([dict(i=1, j=0)])
        liq = np.ones((30, 1), dtype=bool)
        tw = np.linspace(100.0, 129.0, 30)

        # 1) Runaway without any pause <= H_a must NOT trigger A2
        b_run = make_bars(30)
        b_run.iloc[1] = [100.0, 108.0, 99.0, 107.0, 50e6, 1500.0]
        for t in range(2, 10):
            b_run.iloc[t] = [107.0 + t, 110.0 + t, 106.0 + t, 109.0 + t, 50e6, 2000.0]
        atk = r19.attack_bars(b_run, "day", sub)
        p_run = r19.scan_post(b_run.o.to_numpy(), b_run.h.to_numpy(), b_run.l.to_numpy(),
                              b_run.c.to_numpy(), b_run.vol.to_numpy(), np.full((30, 1), 1.5),
                              liq, tw, sub, atk)
        self.assertEqual(p_run["t2"][0], -1)

        # 2) Controlled pause holding M=103.5 and L=99, then red breakout with vol >= 1.2 -> C2
        b_c2 = make_bars(30)
        b_c2.iloc[1] = [100.0, 108.0, 99.0, 107.0, 50e6, 1500.0]
        b_c2.iloc[2] = [106.0, 109.0, 104.0, 105.0, 50e6, 800.0]   # Pause c<=108, new peak_h=109
        b_c2.iloc[3] = [105.0, 108.5, 104.5, 106.0, 50e6, 700.0]
        b_c2.iloc[4] = [107.0, 112.0, 106.5, 111.0, 50e6, 1600.0]  # Red c=111 > peak_h=109
        ratio = np.ones((30, 1))
        ratio[4, 0] = 1.25
        atk = r19.attack_bars(b_c2, "day", sub)
        p_c2 = r19.scan_post(b_c2.o.to_numpy(), b_c2.h.to_numpy(), b_c2.l.to_numpy(),
                             b_c2.c.to_numpy(), b_c2.vol.to_numpy(), ratio, liq, tw, sub, atk)
        self.assertEqual((p_c2["t2"][0], p_c2["kind2"][0]), (4, "C2"))

        # 3) Dip below L_a (to 97 > 0.8*106=84.8) before reclaiming -> F2
        b_f2 = b_c2.copy()
        b_f2.iloc[3] = [105.0, 106.0, 97.5, 102.0, 50e6, 700.0]
        p_f2 = r19.scan_post(b_f2.o.to_numpy(), b_f2.h.to_numpy(), b_f2.l.to_numpy(),
                             b_f2.c.to_numpy(), b_f2.vol.to_numpy(), ratio, liq, tw, sub, atk)
        self.assertEqual((p_f2["t2"][0], p_f2["kind2"][0]), (4, "F2"))

        # 4) First breakout close on low volume (<1.2) aborts and cannot pick day 5
        ratio_weak = ratio.copy()
        ratio_weak[4, 0] = 1.05
        ratio_weak[5, 0] = 2.0
        b_f2.iloc[5] = [111.0, 118.0, 110.0, 117.0, 50e6, 2500.0]
        p_miss = r19.scan_post(b_f2.o.to_numpy(), b_f2.h.to_numpy(), b_f2.l.to_numpy(),
                               b_f2.c.to_numpy(), b_f2.vol.to_numpy(), ratio_weak, liq, tw, sub, atk)
        self.assertEqual(p_miss["t2"][0], -1)

        # 5) Crash <= 0.80 * o[i+1] aborts A2
        b_crash = b_f2.copy()
        b_crash.iloc[3, 2] = 0.80 * b_crash.o.iloc[2, 0]
        p_crash = r19.scan_post(b_crash.o.to_numpy(), b_crash.h.to_numpy(), b_crash.l.to_numpy(),
                                b_crash.c.to_numpy(), b_crash.vol.to_numpy(), ratio, liq, tw, sub, atk)
        self.assertEqual(p_crash["t2"][0], -1)

    def test_truncate_on_signal_delay_and_precedence(self):
        o = np.full((12, 1), 100.0)
        o[2] = 105.0
        o[5] = 98.0
        o[7] = 94.0
        sell = np.ones((12, 1), dtype=bool)
        cal = r19.r18.next_sale(sell)
        sub = pd.DataFrame([dict(entry=2, exit=10, closed=True, j=0, reason="trail_exit")])
        base_paths = [np.ones(9)]

        # Signal at close 4 exits at open 5
        out, paths = r19.truncate_on_signal(sub, base_paths, np.array([4]), cal, o, "mid3")
        self.assertEqual((out.exit.iloc[0], out.reason.iloc[0]), (5, "mid3"))
        self.assertAlmostEqual(paths[0][-1], 98.0 * 0.999 / (105.0 * 1.001) - 0.006)
        self.assertEqual(len(paths[0]), 4)

        # Limit-down lock on days 5 and 6 delays sale to open 7
        sell_lock = sell.copy()
        sell_lock[5:7, 0] = False
        out_l, paths_l = r19.truncate_on_signal(sub, base_paths, np.array([4]),
                                                r19.r18.next_sale(sell_lock), o, "mid3")
        self.assertEqual(out_l.exit.iloc[0], 7)
        self.assertAlmostEqual(paths_l[0][-1], 94.0 * 0.999 / (105.0 * 1.001) - 0.006)

        # Same-day bear_exit at open 5 takes precedence; same-day intraday stop is preempted
        sub_bear = sub.assign(exit=5, reason="bear_exit")
        self.assertEqual(r19.truncate_on_signal(sub_bear, [np.ones(4)], np.array([4]), cal, o, "mid3")[0].reason.iloc[0],
                         "bear_exit")
        sub_stop = sub.assign(exit=5, reason="stop")
        self.assertEqual(r19.truncate_on_signal(sub_stop, [np.ones(4)], np.array([4]), cal, o, "mid3")[0].reason.iloc[0],
                         "mid3")

    def test_reentry_requires_prior_early_exit_and_non_bear(self):
        T = 15
        o, h, low, c = [np.full((T, 1), v) for v in (100.0, 105.0, 98.0, 102.0)]
        enter = np.ones((T, 1), dtype=bool)
        sell = np.ones((T, 1), dtype=bool)
        bear = np.zeros(T, dtype=bool)
        arrays = (o, h, low, enter, sell)
        sub = pd.DataFrame([
            dict(engine="E2", j=0, i=1, prio=1, r9_idx=0, entry=2, exit=5,
                 closed=True, reason="defense", stock="2330", q_score=3),
            dict(engine="E2", j=0, i=1, prio=1, r9_idx=1, entry=2, exit=9,
                 closed=True, reason="defense", stock="2330", q_score=3),
            dict(engine="E2", j=0, i=1, prio=1, r9_idx=2, entry=2, exit=5,
                 closed=True, reason="trail_exit", stock="2330", q_score=3),
        ])
        # Only row 0 has reason=="defense" and exit (5) <= t2 (7) -> re-enters at 8
        re_sub, re_paths = r19.build_secondary_rows(sub, np.array([7, 7, 7]), arrays, c, bear,
                                                    require_early=True, early_tag="defense")
        self.assertEqual(len(re_sub), 1)
        self.assertEqual((re_sub.entry.iloc[0], re_sub.r9_idx.iloc[0], bool(re_sub.is_reentry.iloc[0])),
                         (8, 0, True))
        self.assertEqual(len(re_paths), 1)

        # Bear regime on t2=7 blocks secondary entry
        bear[7] = True
        re_bear, _ = r19.build_secondary_rows(sub, np.array([7, 7, 7]), arrays, c, bear,
                                              require_early=True, early_tag="defense")
        self.assertTrue(re_bear.empty)

    def test_diff_t_stat_matches_paired_r15(self):
        cal = pd.bdate_range("2024-01-01", periods=60)
        days = cal[[2, 5, 6, 10, 15, 16, 22, 30, 35, 42]]
        rng = np.random.default_rng(42)
        a = rng.normal(0.03, 0.05, len(days))
        b = rng.normal(0.01, 0.04, len(days))
        t_two = r19.diff_t_stat(days, a, days, b, cal, hold=20)
        _, t_paired = r15.t_stats(a - b, cal.get_indexer(days), 20)
        self.assertAlmostEqual(t_two, t_paired, places=12)

    def test_account_decision_and_priority_hierarchy(self):
        g = pd.DataFrame(dict(segment=r19.SEGS, gain=[-1.5, 0.0, 1.8, 0.9], risk=[-1.0, 0.5, 0.2, 0.0]))
        self.assertTrue(r19.account_decision(g))
        g_bad = g.copy()
        g_bad.loc[1, "gain"] = -0.05
        self.assertFalse(r19.account_decision(g_bad))

        # Seed priority (1 vs 0) must never be overturned by Q_score (0..4) + U(0,1)
        rng = np.random.default_rng(7)
        u = rng.random(1000)
        low_tier_max = (10.0 * 0.0 + 4.0 + u).max()
        high_tier_min = (10.0 * 1.0 + 0.0 + u).min()
        self.assertLess(low_tier_max, high_tier_min)

    def test_period_boundary_no_cross(self):
        dates = pd.to_datetime(["2023-12-28", "2023-12-29", "2024-01-02", "2024-01-03"])
        self.assertTrue(r19.no_cross(dates, "2017-26", 0, 1))
        self.assertFalse(r19.no_cross(dates, "2017-26", 0, 2))
        self.assertTrue(r19.no_cross(dates, "2017-26", 2, 3))
        self.assertFalse(r19.no_cross(dates, "2017-26", 2, 4))

    def test_benchmarks_by_conf_uses_conf_day_liquidity_and_next_open(self):
        dates = pd.bdate_range("2024-01-01", periods=10)
        o = pd.DataFrame({"a": 100.0, "b": 100.0}, index=dates)
        o.loc[dates[1], ["a", "b"]] = [100.0, 100.0]
        o.loc[dates[6], ["a", "b"]] = [110.0, 150.0]  # +10% on a, +50% on b over 5 sessions from open[1]
        liq = pd.DataFrame({"a": True, "b": False}, index=dates)
        liq.iloc[1:, 1] = True  # b becomes liquid AFTER t_conf=0, must not enter t_conf=0 benchmark
        bench = r19.benchmarks_by_conf(o, liq, horizons=(5,))
        self.assertAlmostEqual(bench[5][0], 0.10)

    def test_reentry_deduplicates_same_entry_and_stock(self):
        T = 15
        o, h, low, c = [np.full((T, 1), v) for v in (100.0, 105.0, 98.0, 102.0)]
        arrays = (o, h, low, np.ones((T, 1), bool), np.ones((T, 1), bool))
        bear = np.zeros(T, bool)
        sub = pd.DataFrame([
            dict(engine="E2", j=0, i=1, prio=0, r9_idx=0, entry=2, exit=4,
                 closed=True, reason="mid3", stock="2330", q_score=2),
            dict(engine="E2", j=0, i=2, prio=1, r9_idx=1, entry=3, exit=5,
                 closed=True, reason="mid3", stock="2330", q_score=3),
        ])
        re_sub, re_paths = r19.build_secondary_rows(sub, np.array([7, 7]), arrays, c, bear,
                                                    require_early=True, early_tag="mid3")
        self.assertEqual(len(re_sub), 1)
        self.assertEqual(int(re_sub.prio.iloc[0]), 1)
        self.assertEqual(len(re_paths), 1)

    def test_report_outputs_and_links_consistent(self):
        acc, es, con, ev_v, ac_v, buy, adopt = r19_html.load()
        self.assertEqual(len(acc), 96)
        self.assertTrue((r19_html.REPORT.with_suffix(".html")).is_file())
        self.assertTrue((r19_html.REPORT.with_suffix(".md")).is_file())
        html_txt = r19_html.REPORT.with_suffix(".html").read_text(encoding="utf-8")
        md_txt = r19_html.REPORT.with_suffix(".md").read_text(encoding="utf-8")
        self.assertEqual(html_txt.count("<table>"), 8)
        import re
        links = re.findall(r"\]\((lin_round[^)]+)\)", md_txt)
        self.assertGreaterEqual(len(links), 13)
        for rel in links:
            self.assertTrue((r19.OUT.parent / rel).is_file(), rel)
        for csv_name in ("events_summary", "contrasts", "event_verdict", "diagnostics_sub",
                         "accounts", "account_verdict", "buyback_paired", "adopt",
                         "coverage", "week_episodes", "seeds"):
            self.assertTrue((r19.OUT / f"{csv_name}.csv").is_file(), csv_name)


if __name__ == "__main__":
    unittest.main()
