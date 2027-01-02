import research  # noqa: F401
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_neck as n
import research_lin_neck_data as nd


def path(l2_level=72.0):
    """下跌 100->70，反彈到頸線 84，回到右腳 l2_level，再突破頸線、回測、續漲。"""
    seg = [np.linspace(100, 70, 61)[1:],      # 0..59 下跌, 低點在 59
           np.linspace(70, 84, 16)[1:],       # 60..74 左腳反彈
           np.linspace(84, l2_level, 16)[1:], # 75..89 右腳
           np.linspace(l2_level, 88, 21)[1:], # 90..109 右側上攻
           [86.5, 85.5, 86, 89, 92, 95, 98, 100, 101, 102]]
    c = np.concatenate([np.full(80, 100.0), *seg])
    h, l = c * 1.01, c * .99
    o = np.roll(c, 1)
    o[0] = c[0]
    return o, h, l, c


def frame(o, h, l, c):
    dates = pd.bdate_range("2020-01-02", periods=len(c))
    cols = {k: v for k, v in zip("o h l c".split(), (o, h, l, c))}
    cols.update(amt=np.full(len(c), 3e7), vol=np.full(len(c), 1000.0))
    df = pd.DataFrame(cols, index=dates)
    df.columns = pd.MultiIndex.from_product([df.columns, ["X"]])
    return df


class TestNeck(unittest.TestCase):
    def test_pivot_low_needs_right_bars(self):
        l = np.array([5, 4, 3, 2, 1, 2, 3, 4], float)
        self.assertEqual(list(n.pivot_lows(l, left=3, right=3)), [4])
        self.assertEqual(list(n.pivot_lows(l[:7], left=3, right=3)), [])

    def test_default_tol_requires_right_foot_not_below_left(self):
        self.assertEqual(n.TOL, 0.0)
        _, h_eq, l_eq, c_eq = path(l2_level=70.0)
        self.assertEqual(len(n.w_patterns(h_eq, l_eq, c_eq)), 1)
        _, h_low, l_low, c_low = path(l2_level=69.0)
        self.assertEqual(len(n.w_patterns(h_low, l_low, c_low)), 0)

    def test_w_bottom_and_signal_order(self):
        o, h, l, c = path()
        pats = n.w_patterns(h, l, c)
        self.assertEqual(len(pats), 1)
        p1, pn, p2, t0, pk, L1, N, L2, P = pats[0]
        self.assertEqual((p1, pn, p2, t0), (139, 154, 169, 172))
        self.assertGreaterEqual(L2, L1)
        ev, invalid, brk = n.scan_events(o, h, l, c, None, pats[0])
        self.assertLess(c[ev["confirm"]], N)
        self.assertLess(ev["confirm"], ev["half"])
        self.assertLessEqual(ev["trend"], ev["break"])
        self.assertGreater(c[ev["break"]], N)
        self.assertLessEqual(c[ev["break"] - 1], N)
        self.assertGreater(ev["retest"], ev["break"])
        self.assertLessEqual(l[ev["retest"]], N * 1.03)

    def test_events_do_not_use_later_bars(self):
        o, h, l, c = path()
        full, _, _ = n.scan_events(o, h, l, c, None, n.w_patterns(h, l, c)[0])
        for kind, day in full.items():
            k = day + 1
            pats = n.w_patterns(h[:k], l[:k], c[:k])
            cut, _, _ = n.scan_events(o[:k], h[:k], l[:k], c[:k], None, pats[0])
            self.assertEqual(cut.get(kind), day, kind)

    def test_second_foot_break_ends_pattern(self):
        o, h, l, c = path()
        c2 = c.copy()
        c2[175:] = 69          # 確認後跌破右腳
        h2, l2 = c2 * 1.01, c2 * .99
        pat = n.w_patterns(h2, l2, c2)[0]
        ev, invalid, brk = n.scan_events(o, h2, l2, c2, None, pat)
        self.assertIsNone(brk)
        self.assertEqual(invalid, 175)
        self.assertNotIn("break", ev)

    def test_detect_and_level_exit(self):
        o, h, l, c = path()
        b = frame(o, h, l, c)
        y = np.full((len(c), 1), 30.0)
        ev = n.detect(b, y, y, "2020-01-01")
        self.assertTrue({"confirm", "half", "break"} <= set(ev.kind))
        self.assertTrue(ev.growth.all())
        arrays = n.g.market_arrays(b)
        t = n.pattern_trades(ev[ev.kind.eq("confirm")], arrays, b.index, len(c), 20)
        self.assertIn(t.reason.iloc[0], {"target", "time", "censored", "gap_target"})

    def test_attach_chips_no_lookahead_and_missing_handling(self):
        o, h, l, c = path()
        b = frame(o, h, l, c)
        T = len(c)
        y = np.full((T, 1), 30.0)
        f_net = np.full((T, 1), 100.0)
        t_net = np.zeros((T, 1))
        m_bal = np.linspace(1000.0, 800.0, T).reshape(T, 1)
        ev = n.detect(b, y, y, "2020-01-01", chips=dict(f_net=f_net, t_net=t_net, m_bal=m_bal))
        tr = ev[ev.kind.eq("trend")].iloc[0]
        self.assertTrue(bool(tr.chip_valid))
        self.assertTrue(bool(tr.fm))
        self.assertTrue(bool(tr.fm20))
        # 修改訊號隔日之後的籌碼，不得改變訊號日判斷
        f_future = f_net.copy()
        m_future = m_bal.copy()
        f_future[int(tr.i) + 1:] = -999999.0
        m_future[int(tr.i) + 1:] = 999999.0
        ev2 = n.detect(b, y, y, "2020-01-01", chips=dict(f_net=f_future, t_net=t_net, m_bal=m_future))
        tr2 = ev2[ev2.kind.eq("trend")].iloc[0]
        self.assertEqual(tr.f5, tr2.f5)
        self.assertEqual(bool(tr.fm), bool(tr2.fm))
        # 五日窗口內缺一天外資資料時，chip_valid 與 fm 必須為 False
        f_gap = f_net.copy()
        f_gap[int(tr.i) - 2] = np.nan
        ev3 = n.detect(b, y, y, "2020-01-01", chips=dict(f_net=f_gap, t_net=t_net, m_bal=m_bal))
        tr3 = ev3[ev3.kind.eq("trend")].iloc[0]
        self.assertFalse(bool(tr3.chip_valid))
        self.assertFalse(bool(tr3.fm))

    def test_offline_chip_cache_matches_barek_snapshot(self):
        ref_path = Path(__file__).resolve().parent.parent / "research" / "lin_barek_pull_chips.csv"
        cache_path = nd.CACHE / "new_chips.npz"
        if not (ref_path.exists() and cache_path.exists()):
            self.skipTest("local chip cache or barek reference not present")
        b, s = nd.load("new")
        ca = n.chip_arrays(s)
        ref = pd.read_csv(ref_path, dtype=str)
        di = b.c.index.get_indexer(pd.to_datetime(ref["day"]))
        si = b.c.columns.get_indexer(ref["stock"])
        fb = np.where(np.isnan(ca["f5"][di, si]), "x", np.where(ca["f5"][di, si] > 0, "1", "0"))
        md = np.where(np.isnan(ca["m0"][di, si]) | np.isnan(ca["m5"][di, si]), "x",
                      np.where(ca["m0"][di, si] < ca["m5"][di, si], "1", "0"))
        self.assertTrue((md == ref["margin_down"]).all())
        valid_f = ref["foreign_buy"].isin(["0", "1"])
        self.assertTrue((fb[valid_f] == ref.loc[valid_f, "foreign_buy"]).all())

    def test_active_pattern_state(self):
        o, h, l, c = path()
        b = frame(o, h, l, c)
        early = n.active_patterns(b, asof=b.index[180])
        row = early[early.state.eq("right_side")].iloc[0]
        self.assertAlmostEqual(row.neck, h[154])
        self.assertTrue(row.above_trend)
        self.assertLess(row.close, row.neck)
        late = n.active_patterns(b, asof=b.index[188], recent=5)
        self.assertEqual(list(late.state), ["break"])

    def test_episode_split(self):
        days = pd.to_datetime(["2020-03-02", "2020-03-20", "2020-05-01", "2020-05-05"])
        self.assertEqual(list(n.episodes(days)), [0, 0, 1, 1])


if __name__ == "__main__":
    unittest.main()
