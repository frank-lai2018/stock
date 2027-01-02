import research  # noqa: F401
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_neck as n
import research_lin_regime as rg


def frame(closes, start="2020-01-02", amt=3e7):
    """closes: {股票: 收盤陣列}。高低價為收盤 ±0.5%，成交額足以通過流動性門檻。"""
    ids = list(closes)
    T = len(next(iter(closes.values())))
    dates = pd.bdate_range(start, periods=T)
    parts = {k: pd.DataFrame({s: np.asarray(closes[s], float) * f for s in ids}, index=dates)
             for k, f in (("o", 1.0), ("h", 1.005), ("l", 0.995), ("c", 1.0))}
    parts["amt"] = pd.DataFrame(amt, index=dates, columns=ids)
    parts["vol"] = pd.DataFrame(1000.0, index=dates, columns=ids)
    return pd.concat(parts, axis=1)


def market_close():
    """70 日持平 -> 20 日每日跌 1%（低點在 89）-> 90、91 收漲 -> 92 收黑 -> 持平至 119。"""
    c = list(np.full(70, 100.0)) + list(100 * 0.99 ** np.arange(1, 21))
    c += [c[-1] * 1.02, c[-1] * 1.02 ** 2, c[-1] * 1.02 ** 2 * 0.99]
    return np.array(c + [c[-1]] * 27)


def margin():
    """A：1000 -> 第 100 日起 900（第 60 日缺一筆）；B：第 50 日才有資料 5000 -> 第 100 日起 4500。"""
    m = np.full((120, 2), np.nan)
    m[:, 0] = np.where(np.arange(120) < 100, 1000.0, 900.0)
    m[60, 0] = np.nan
    m[50:, 1] = np.where(np.arange(50, 120) < 100, 5000.0, 4500.0)
    return m


def spring_close(right_low=66.0):
    """左腳 70（第 139 日）-> 反彈頸線 84（第 154 日）-> 右腳下探 right_low（第 169 日）-> 漲到 90。"""
    seg = [np.full(80, 100.0),
           np.linspace(100, 70, 61)[1:],
           np.linspace(70, 84, 16)[1:],
           np.linspace(84, right_low, 16)[1:],
           np.linspace(right_low, 90, 21)[1:],
           np.full(30, 90.0)]
    return np.concatenate(seg)


def ohlc(c):
    return c.copy(), c * 1.005, c * 0.995, c


class TestMarketRegime(unittest.TestCase):
    def setUp(self):
        self.b = frame({"A": market_close(), "B": market_close()})
        self.tw = pd.Series(np.linspace(100, 220, 120), index=self.b.index)
        self.mt = rg.market_regime_table(self.b, {"m_bal": margin()}, self.tw)

    def test_pullback_and_rebound_flags(self):
        mt = self.mt
        self.assertAlmostEqual(mt.mkt_dd.iloc[89], 0.99 ** 20 - 1, places=9)
        self.assertEqual(mt.eq_up.iloc[88:94].tolist(), [False, False, True, True, False, False])
        # 第 90 日：10 日低點（89）才過 1 天，不算穩健止跌；第 91 日已過 2 天且收漲
        self.assertFalse(mt.eq_age2_up.iloc[90])
        self.assertTrue(mt.eq_age2_up.iloc[91])
        self.assertFalse(mt.eq_age2_up.iloc[92])
        self.assertFalse(mt.tw_above60.iloc[30])   # 季線樣本不足時不判為站上
        self.assertTrue(mt.tw_above60.iloc[100])

    def test_margin_index_uses_matched_stocks_only(self):
        mt = self.mt
        # B 在第 50 日才有資料，不可被當成融資暴增；A 第 60 日缺值以前值補
        self.assertAlmostEqual(mt.m_chg5.iloc[52], 0.0, places=12)
        self.assertAlmostEqual(mt.m_dd60.iloc[99], 0.0, places=12)
        self.assertAlmostEqual(mt.m_chg5.iloc[61], 0.0, places=12)
        self.assertAlmostEqual(mt.m_dd60.iloc[100], -0.10, places=12)
        self.assertAlmostEqual(mt.m_chg20.iloc[100], -0.10, places=12)

    def test_no_lookahead(self):
        c2 = market_close()
        c2[93:] *= 0.5
        m2 = margin()
        m2[93:] = 1.0
        tw2 = self.tw.copy()
        tw2.iloc[93:] = 1.0
        mt2 = rg.market_regime_table(frame({"A": c2, "B": c2}), {"m_bal": m2}, tw2)
        pd.testing.assert_frame_equal(self.mt.iloc[:93], mt2.iloc[:93])

    def test_without_margin_data(self):
        mt = rg.market_regime_table(self.b, {}, self.tw)
        self.assertTrue(mt.m_dd60.isna().all())
        self.assertTrue(mt.eq_up.iloc[90])


class TestDeferToUpDay(unittest.TestCase):
    def test_waits_for_market_up_day_and_respects_right_foot(self):
        dates = pd.bdate_range("2020-01-02", periods=10)
        up = np.array([False, False, False, True, False, False, False, False, True, False])
        low = np.full((10, 3), 50.0)
        low[1, 1] = 39.0     # 第二檔隔天就跌破右腳 40
        low[8, 2] = 39.0     # 第三檔在大盤收漲當天跌破右腳
        ev = pd.DataFrame(dict(i=[3, 0, 0, 4, 5], j=[0, 0, 1, 0, 2], L2=[40.0] * 5))
        out = rg.defer_to_up_day(ev, up, low, dates, max_wait=3)
        self.assertEqual(out.entered.tolist(), [True, True, False, False, False])
        self.assertEqual(out.waited.tolist(), [0, 3, -1, -1, -1])
        self.assertEqual(out.i.tolist(), [3, 3, 0, 4, 5])
        self.assertEqual(out.i0.tolist(), [3, 0, 0, 4, 5])
        self.assertEqual(list(out.day0), list(dates[[3, 0, 0, 4, 5]]))
        self.assertEqual(list(out.day), list(dates[[3, 3, 0, 4, 5]]))
        # 放寬等待天數後，第 4 日的訊號可等到第 8 日
        self.assertTrue(rg.defer_to_up_day(ev, up, low, dates, max_wait=4).entered.iloc[3])


class TestSpring(unittest.TestCase):
    def test_spring_events_in_order(self):
        o, h, l, c = ohlc(spring_close())
        pats = rg.spring_patterns(o, h, l, c)
        self.assertEqual(len(pats), 1)
        p1, pn, p2, r, pk, L1, N, L2, P, ev = pats[0]
        self.assertEqual((p1, pn, p2), (139, 154, 169))
        self.assertLess(L2, L1 * (1 - 0.005))
        self.assertGreaterEqual(L2, L1 * (1 - 0.15))
        # 站回日 r：第一次收盤回到 L1 之上，前一日仍在 L1 之下
        self.assertEqual(ev["spring_reclaim"], r)
        self.assertGreater(c[r], L1)
        self.assertLessEqual(c[r - 1], L1)
        self.assertLess(c[r], N)
        self.assertLess(ev["spring_reclaim"], ev["spring_trend"])
        self.assertLess(ev["spring_trend"], ev["spring_break"])
        self.assertLess(c[ev["spring_trend"]], N)
        self.assertGreater(c[ev["spring_break"]], N)
        self.assertLessEqual(c[ev["spring_break"] - 1], N)

    def test_reclaim_needs_no_future_bars(self):
        o, h, l, c = ohlc(spring_close())
        r = rg.spring_patterns(o, h, l, c)[0][3]
        cut = rg.spring_patterns(o[:r + 1], h[:r + 1], l[:r + 1], c[:r + 1])
        self.assertEqual(len(cut), 1)
        self.assertEqual(cut[0][9], {"spring_reclaim": r})

    def test_no_spring_without_undercut_or_when_too_deep(self):
        for right_low in (72.0, 55.0):     # 右腳守住左腳（屬 W 底）／跌破逾 15%（真破底）
            with self.subTest(right_low=right_low):
                self.assertEqual(rg.spring_patterns(*ohlc(spring_close(right_low))), [])


class TestWeeklyW(unittest.TestCase):
    PARAMS = ("LEFT", "RIGHT", "SPAN", "LOOKBACK", "DROP", "HEIGHT", "TOL", "LIFE")

    def daily_params(self):
        return tuple(getattr(n, k) for k in self.PARAMS)

    def weekly_frame(self, right_low=72.0):
        """週線 W 底：30 週持平 -> 20 週跌到左腳 70（第 49 週）-> 頸線 84（第 59 週）-> 右腳 right_low（第 69 週）-> 漲到 90。
        每根週 K 展開成週一到週五 5 個交易日，週 K 的高低收與設計一致。"""
        weeks = np.concatenate([np.full(30, 100.0),
                                np.linspace(100, 70, 21)[1:],
                                np.linspace(70, 84, 11)[1:],
                                np.linspace(84, right_low, 11)[1:],
                                np.linspace(right_low, 90, 16)[1:],
                                np.full(20, 90.0)])
        return frame({"X": np.repeat(weeks, 5)}, start="2020-01-06")

    def test_weekly_signal_on_completed_week_and_params_restored(self):
        before = self.daily_params()
        t = rg.detect_weekly_w(self.weekly_frame(), "2020-01-01")
        self.assertEqual(self.daily_params(), before)
        self.assertTrue((t.day.dt.weekday == 4).all())           # 只在週五（完整週 K）收盤後發訊號
        confirm = t[t.kind == "confirm"]
        self.assertEqual(len(confirm), 1)
        self.assertEqual(confirm.i.iloc[0], 71 * 5 + 4)           # 右腳第 69 週 + 右 2 週確認，取該週週五
        self.assertTrue({"trend", "break"} <= set(t.kind))

    def test_weekly_right_foot_below_left_is_rejected(self):
        t = rg.detect_weekly_w(self.weekly_frame(right_low=66.0), "2020-01-01")
        self.assertTrue(t.empty)
        self.assertEqual(t.i.dtype, np.int64)                     # 無訊號也能正常回傳

    def test_params_restored_on_error(self):
        before = self.daily_params()
        with patch.object(n, "w_patterns", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                rg.detect_weekly_w(self.weekly_frame(), "2020-01-01")
        self.assertEqual(self.daily_params(), before)


if __name__ == "__main__":
    unittest.main()
