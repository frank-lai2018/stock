import research  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_round47 as q


class ListTest(unittest.TestCase):
    def test_best(self):
        nan = np.nan
        value, yes = np.array([3., 9, nan, 5, 5, np.inf, 7]), np.ones(7, bool)
        self.assertEqual(list(q.best(value, yes, 3)), [1, 6, 3])                        # an infinite value is not a value; the first of two equals
        self.assertEqual(list(q.best(value, np.arange(7) != 1, 2)), [6, 3])
        self.assertEqual(list(q.best(value, yes, 99)), [1, 6, 3, 4, 0])                  # never more than are known
        self.assertEqual(len(q.best(np.arange(400.), np.ones(400, bool))), 150)

    def test_before_by_hand(self):
        rng = np.random.default_rng(5)
        days = pd.bdate_range("2016-05-02", "2018-12-31")
        size, k = len(days), 200
        amount = rng.lognormal(0, 1, (size, k))
        amount[rng.random((size, k)) < .1] = np.nan
        close = np.cumprod(1 + rng.normal(0, .02, (size, k)), axis=0)
        close[rng.random((size, k)) < .1] = np.nan
        member = rng.random((size, k)) < .95
        t0 = int(np.flatnonzero(days.year == 2017)[0])
        got = q.before(days, amount, close, member, t0)
        self.assertEqual(sorted(set(got.year)), [2017, 2018])
        for y in (2017, 2018):
            z = [n for n, d in enumerate(days) if d.year < y][-1]
            money = {j: sum(x for x in amount[z - 119:z + 1, j] if x == x) for j in range(k) if member[z, j]}
            rise = {j: close[z, j] / close[z - 119, j] for j in range(k) if member[z, j] and close[z, j] == close[z, j] and close[z - 119, j] == close[z - 119, j]}
            for kind, value in (("amount", money), ("rise", rise)):
                self.assertEqual(list(got[(got.kind == kind) & (got.year == y)].j), sorted(value, key=lambda j: -value[j])[:150], (kind, y))
        for x in (amount, close):
            x[t0:] = x[t0:][:, ::-1]
        member[t0:] = ~member[t0:]
        later = q.before(days, amount, close, member, t0)
        pd.testing.assert_frame_equal(later[later.year == 2017].reset_index(drop=True), got[got.year == 2017].reset_index(drop=True))     # the year itself is not looked at
        self.assertFalse(later[later.year == 2018].j.reset_index(drop=True).equals(got[got.year == 2018].j.reset_index(drop=True)))

    def test_winners(self):
        nan = np.nan
        close = np.array([[1, 1, 1, 1, 1.], [2, 10, nan, 4, 1], [2, 11, 5, nan, 9], [4, 12, 20, nan, 9]])
        member = np.ones((4, 5), bool)
        member[:, 4] = [True, True, False, False]
        member[-1, 2] = False  # a former member remains eligible
        with patch.object(q, "TOP", 150):
            self.assertEqual(list(q.winners(close, member, 2)), [2, 0, 1, 3])            # from the close before the account begins; the last known price counts
        self.assertEqual(list(q.winners(close, np.ones((4, 5), bool), 2)), [4, 2, 0, 1, 3])

    def test_draw(self):
        stock = np.array(["b", "a", "c", "a", "b", "a", "d"])                            # a 3, b 2, c 1, d 1
        order = lambda *x: SimpleNamespace(permutation=lambda n: np.array(x))
        self.assertEqual(list(q.draw(stock, 3, order(2, 1, 0, 3))), [0, 2, 4])           # c and b are enough
        self.assertEqual(list(q.draw(stock, 4, order(2, 1, 0, 3))), [0, 1, 2, 3, 4, 5])
        self.assertEqual(list(q.draw(stock, 1, order(0, 1, 2, 3))), [1, 3, 5])
        self.assertEqual(list(q.draw(stock, 7, order(3, 1, 0, 2))), list(range(7)))

    def test_signals_of_every_kind(self):
        rng = np.random.default_rng(2)
        size = 400
        t = pd.DataFrame(dict(j=rng.integers(0, 60, size), day=pd.to_datetime(rng.choice(["2017-03-02", "2018-03-01"], size))))
        t = t.assign(stock=[f"{1000 + j}" for j in t.j], core=t.j < 20)
        members = pd.DataFrame([("amount", 2017, 3), ("amount", 2018, 4), ("amount", 2018, 50), ("rise", 2017, 4), ("winners", 0, 7), ("winners", 0, 41)], columns=["kind", "year", "j"])
        m = SimpleNamespace(key=q.FULL, free=(t, None), members=members)
        year = t.day.dt.year
        by_hand = dict(ai=t.j < 20, all=t.j >= 0, winners=t.j.isin([7, 41]), amount=((year == 2017) & (t.j == 3)) | ((year == 2018) & t.j.isin([4, 50])), rise=(year == 2017) & (t.j == 4))
        for kind, x in by_hand.items():
            self.assertEqual(list(q.signals_of(m, kind)), list(np.flatnonzero(x)), kind)
            self.assertTrue(x.any())
        size_of, core, seen = t.groupby("j").size(), int((t.j < 20).sum()), set()
        for kind, target in dict(random=core, others=core, tenth=40, quarter=100, half=200).items():
            for n in range(4):
                x = q.signals_of(m, kind, n)
                js = set(t.j.iloc[x])
                self.assertEqual(len(x), size_of[list(js)].sum())                       # every signal of every stock that was drawn
                self.assertTrue(target <= len(x) < target + size_of.max(), (kind, n, len(x)))
                self.assertEqual(min(js) >= 20, kind == "others")
                np.testing.assert_array_equal(x, q.signals_of(m, kind, n))
                seen.add(tuple(x))
        self.assertEqual(len(seen), 20)
        with patch.dict(q.SHARE, dict(half=.25)):
            self.assertFalse(np.array_equal(q.signals_of(m, "quarter"), q.signals_of(m, "half")))
        other = SimpleNamespace(key="2012-16", free=m.free, members=members)
        self.assertFalse(np.array_equal(q.signals_of(m, "random", 0), q.signals_of(other, "random", 0)))


class MarketTest(unittest.TestCase):
    """Five trades in thirty sessions, with the real account."""
    def setUp(self):
        n = 30
        self.o = np.column_stack([100 + 3. * np.arange(n), 100 - 2. * np.arange(n), 100 + 5. * np.sin(np.arange(n)), 60 + 1. * np.arange(n)])
        rows = [(1, 2, 29, 0, False), (3, 4, 20, 1, True), (5, 6, 15, 2, True), (9, 10, 25, 3, True), (12, 13, 29, 1, False)]
        t = pd.DataFrame(rows, columns=["i", "entry", "exit", "j", "closed"]).assign(stock=["1", "2", "3", "4", "2"], core=[True, False, True, True, True], seeded=[1, 0, 0, 1, 0], origin="ours", reason="", k=range(5))
        paths = [(self.o[e:z + 1, j] + .5) * .999 / (self.o[e, j] * 1.001) - .006 for _, e, z, j, _ in rows]
        t["ret"] = [x[-1] - 1 for x in paths]
        days = pd.bdate_range("2023-12-12", periods=n)
        t["day"] = days[t.i]
        on = lambda *d: np.isin(np.arange(n), d)
        up = ~on(7, 8, 9, 10, 17, 18)
        self.raw = SimpleNamespace(key=q.FULL, t0=1, days=days, arrays=(self.o,), close=self.o + .5, last=np.full(4, n - 1), can=np.tile(np.arange(n)[:, None], (1, 4)), t=t, paths=paths,
                                   luck=np.random.default_rng(0).random((1000, 5)), ways=dict(now=(up, on(8, 9, 18)), neck=(up, on(10))))
        members = pd.DataFrame(dict(account=[q.FULL, "2012-16"], kind="amount", year=2023, j=[1, 2], stock=["2", "3"]))
        for target, name, new in ((q.q46, "load", lambda key: self.raw), (q, "read", lambda name, **k: members), (q.b43, "spans_of", lambda key: [("2017-23", "2023-12-13", "2024-01-01"), (q.FULL, "2023-12-13", "2027-01-01")])):
            x = patch.object(target, name, new)
            x.start()
            self.addCleanup(x.stop)
        q.load.cache_clear()
        self.addCleanup(q.load.cache_clear)
        self.m = q.load(q.FULL)

    def test_trades(self):
        m = self.m
        self.assertEqual(list(m.free[0].k), [0, 1, 2, 4])                                # the fourth was signalled below the season line
        self.assertEqual((list(m.free[0].exit), list(m.sold["now"][0].exit), list(m.sold["neck"][0].exit)), ([29, 20, 15, 29], [9, 9, 9, 19], [11, 11, 11, 29]))
        for way in q.WAYS:
            for k, (whole, sold, cash) in enumerate(zip(m.free[1], m.sold[way][1], m.cash[way][1])):
                self.assertEqual(len(cash), len(whole))
                np.testing.assert_array_equal(cash[:len(sold)], sold)
                self.assertTrue((cash[len(sold):] == sold[-1]).all())
                self.assertAlmostEqual(m.cash[way][0].ret[k], sold[-1] - 1)
        np.testing.assert_array_equal(m.turn, self.raw.luck[:, [0, 1, 2, 4]])
        self.assertEqual(list(m.members.j), [1])

    def test_ways_must_buy_alike(self):
        self.raw.ways["neck"] = (np.ones(30, bool), self.raw.ways["neck"][1])
        q.load.cache_clear()
        with self.assertRaises(AssertionError):
            q.load(q.FULL)

    def test_figures_are_the_old_ones(self):
        eq = np.cumprod(1 + np.random.default_rng(4).normal(0, .02, (6, 30)), axis=1)
        eq[:, 0] = 1
        got = q.figures(self.m, eq)
        for seg, a, z in q.b43.spans_of(q.FULL):
            for k in range(6):
                x = q.b43.pf.seg_metrics(eq[k], self.m.days, a, z)
                np.testing.assert_allclose(got.loc[(seg, k)], [x["cagr"], x["mdd"]], rtol=1e-12)

    def test_account_buys_only_the_list_in_its_order(self):
        calls = []

        def book(t, paths, ranks, t0, days, slots, keep):
            calls.append((list(t.k), [len(x) for x in paths], ranks, t0, days, slots, list(keep)))
            return (np.ones((len(ranks), days)),)
        with patch.object(q.b43, "book", book):
            got = q.account(self.m, self.m.sold["neck"], np.array([0, 2]), np.array([1, 0]), 7)
        k, size, ranks, t0, days, slots, keep = calls[0]
        self.assertEqual((k, size, t0, days, slots, keep), ([0, 2], [10, 6], 1, 30, 10, [True, True]))
        np.testing.assert_allclose(ranks, self.raw.luck[:7][:, [0, 2]] + [2, 0])
        self.assertEqual(len(got), 14)

    def test_compare_by_hand(self):
        idx = np.array([0, 1, 3])
        x = q.compare(self.m, idx).set_index("segment")
        value = {name: q.account(self.m, trades, idx) for name, trades in dict(none=self.m.free, now=self.m.sold["now"], neck=self.m.sold["neck"], now_cash=self.m.cash["now"], neck_cash=self.m.cash["neck"]).items()}
        for seg in x.index:
            v = {k: d.loc[seg] for k, d in value.items()}
            self.assertEqual(len(v["none"]), 100)
            for name, y in dict(more=v["neck"].cagr - v["now"].cagr, deeper=v["neck"].mdd - v["now"].mdd, now=v["now"].cagr, neck=v["neck"].cagr, none=v["none"].cagr, none_mdd=v["none"].mdd, now_mdd=v["now"].mdd,
                                neck_mdd=v["neck"].mdd, sale_now=v["now_cash"].cagr - v["none"].cagr, reuse_now=v["now"].cagr - v["now_cash"].cagr, sale_neck=v["neck_cash"].cagr - v["none"].cagr,
                                reuse_neck=v["neck"].cagr - v["neck_cash"].cagr).items():
                self.assertAlmostEqual(x.loc[seg, name], np.median(y), msg=name)
        self.assertGreater(abs(x.sale_now[q.FULL]), 1)
        t = self.m.free[0].iloc[idx]
        self.assertEqual((x.signals["2017-23"], x.stocks["2017-23"], x.signals[q.FULL], x.stocks[q.FULL]), (3, 2, 3, 2))
        self.assertAlmostEqual(x.own[q.FULL], 100 * t.ret.mean())
        self.assertNotIn("none", q.compare(self.m, idx, False))
        np.testing.assert_array_equal(q.compare(self.m, idx, False).more, x.more)

    def test_paired_median_with_outlier(self):
        idx = np.array([0, 1, 3])
        base = q.account(self.m, self.m.sold["now"], idx)
        neck = base.copy()
        neck.loc[(q.FULL, 0), "cagr"] += 100
        with patch.object(q, "account", side_effect=[base, neck]):
            x = q.compare(self.m, idx, False).set_index("segment")
        self.assertEqual(x.at[q.FULL, "more"], 0.)

    def test_signals_are_counted_in_their_period(self):
        self.m.free[0].loc[3, "day"] = pd.Timestamp("2024-01-01")                        # the first day of the next period
        with patch.object(q.b43, "spans_of", lambda key: [("2017-23", "2023-12-13", "2024-01-01"), ("2024-26", "2024-01-01", "2027-01-01")]):
            x = q.compare(self.m, np.array([0, 1, 3]), False).set_index("segment")
        self.assertEqual((list(x.signals), list(x.stocks)), ([2, 1], [2, 1]))
        self.assertAlmostEqual(x.own["2024-26"], 100 * self.m.free[0].ret[3])

    def test_work(self):
        with patch.object(q, "signals_of", lambda m, kind, n: np.arange(n + 1)):
            x = q.work((q.FULL, "random", 1, 2))
            self.assertEqual((sorted(set(x.n)), set(x.kind), list(x.signals)), ([1, 2], {"random"}, [2, 2, 3, 3]))
            self.assertIn("none", x)
            self.assertNotIn("none", q.work((q.FULL, "half", 0, 1)))

    def test_check_compares_with_round_46(self):
        idx = q.signals_of(self.m, "ai")
        with tempfile.TemporaryDirectory() as d, patch.object(q.q46, "CACHE", Path(d)), patch.dict(q.DRAWN, dict(random=3, half=1), clear=True):
            for way in q.WAYS:
                x = q.account(self.m, self.m.sold[way], idx, self.m.sold[way][0].seeded.to_numpy()[idx], 1000).reset_index()
                x = pd.concat([x.assign(rule="E2", setting="main"), x.assign(rule="Q", setting="main", cagr=0.), x.assign(rule="E2", setting="slots5", cagr=0.)])
                pd.to_pickle(dict(rows=x), Path(d) / f"done_{q.FULL}_{way}.pkl")
            with patch.object(q, "account", wraps=q.account) as actual:
                got = q.check(q.FULL)
            for call in actual.call_args_list:
                np.testing.assert_array_equal(call.args[3], self.m.free[0].seeded.to_numpy()[idx])
            self.assertEqual((list(got.what), list(got["size"])), (["official_now", "official_neck", "random", "half"], [3, 3, 3, 2]))
            real = q.signals_of
            for kind, wrong in (("random", [0, 1, 2]), ("random", [0, 2]), ("random", [0, 1, 2, 3]), ("half", [1])):      # half of the signals of a stock; too few; too many
                with patch.object(q, "signals_of", lambda m, k, n=0: np.array(wrong) if k == kind else real(m, k, n)):
                    if len(wrong) < 4:
                        with self.assertRaises(AssertionError, msg=wrong):
                            q.check(q.FULL)
                    else:
                        q.check(q.FULL)                                                  # up to one stock more than asked for is fine
            with patch.dict(q.DRAWN, dict(others=1)), patch.object(q, "signals_of", lambda m, k, n=0: np.arange(4) if k == "others" else real(m, k, n)), self.assertRaises(AssertionError):
                q.check(q.FULL)                                                          # a stock of the AI list among the others
            self.assertLess(got.gap.max(), 1e-9)
            x = pd.read_pickle(Path(d) / f"done_{q.FULL}_neck.pkl")
            x["rows"].loc[x["rows"].rule == "E2", "mdd"] += 1e-6
            pd.to_pickle(x, Path(d) / f"done_{q.FULL}_neck.pkl")
            with self.assertRaises(AssertionError):
                q.check(q.FULL)


class AnswerTest(unittest.TestCase):
    def rows(self, more, deeper=0., kind="random", segments=(*q.PERIODS, q.FULL)):
        return pd.DataFrame([dict(kind=kind, segment=s, n=n, more=v, deeper=deeper, own=n) for s in segments for n, v in enumerate(more)]).reindex(
            columns=["kind", "segment", "n", "more", "deeper", "own", "now", "neck", "none", "now_mdd", "neck_mdd", "none_mdd", "sale_now", "reuse_now", "sale_neck", "reuse_neck", "signals", "stocks"], fill_value=0.)

    def everything(self, more=(-1., 1, 2, 3, 4), ai=2.5, before=1., deeper=0.):
        return pd.concat([self.rows(more, deeper), self.rows([ai], kind="ai"), self.rows([before], kind="amount"), self.rows([before], kind="rise")], ignore_index=True)

    def test_summary(self):
        s = q.summary(self.everything()).set_index(["kind", "segment"])
        r = s.loc[("random", q.FULL)]
        self.assertEqual((r.lists, r.better, r.more, r.ai_beats), (5, 80, 2, 60))
        self.assertAlmostEqual(r.low, -.6)
        self.assertAlmostEqual(r.high, 3.8)
        self.assertTrue(np.isnan(s.loc[("ai", q.FULL), "ai_beats"]))
        self.assertEqual(list(dict.fromkeys(s.index.get_level_values(0))), ["ai", "amount", "rise", "random"])
        self.assertEqual(q.summary(self.everything(more=(0., 0, 0, 0, 1))).set_index(["kind", "segment"]).better[("random", q.FULL)], 20)      # equal is not better

    def answer(self, **k):
        return dict(q.verdict(q.summary(self.everything(**k)))[["what", "passed"]].itertuples(index=False))

    def test_every_gate_alone(self):
        self.assertEqual(self.answer(), dict(share=True, periods=True, before=True, drawdown=True))
        self.assertEqual(self.answer(more=(-1., -1, 1, 1, 1)), dict(share=False, periods=True, before=True, drawdown=True))
        self.assertEqual(self.answer(before=0.), dict(share=True, periods=True, before=False, drawdown=True))
        self.assertEqual(self.answer(deeper=-1.)["drawdown"], True)
        self.assertEqual(self.answer(deeper=-1.01)["drawdown"], False)
        for seg in q.PERIODS:
            x = self.everything()
            x.loc[(x.kind == "random") & (x.segment == seg), ["more", "deeper"]] = -5.
            self.assertEqual(dict(q.verdict(q.summary(x))[["what", "passed"]].itertuples(index=False)), dict(share=True, periods=False, before=True, drawdown=False), seg)
        for kind in q.BEFORE:
            x = self.everything()
            x.loc[(x.kind == kind) & (x.segment == q.FULL), "more"] = -.1
            v = q.verdict(q.summary(x)).set_index("what")
            self.assertEqual((v.passed["before"], v.value["before"]), (False, -.1), kind)
            x = self.everything()
            x.loc[(x.kind == kind) & (x.segment != q.FULL), "more"] = -.1                # single periods are not asked for
            self.assertTrue(q.verdict(q.summary(x)).passed.all())
        v = q.verdict(q.summary(self.everything())).set_index("what").value
        self.assertEqual(tuple(v), (80, 2, 1, 0))

    def test_groups(self):
        x = pd.concat([self.rows(range(10)), self.rows([99.] * 10, kind="half")], ignore_index=True)
        x["own"], x["now"] = -x.n, x.n * 2.
        x.loc[x.segment != q.FULL, "more"] = -7
        g = q.groups(x)
        self.assertEqual((list(g.group), list(g.lists), list(g.own), list(g.more), list(g.better)), ([1, 2, 3, 4, 5], [2] * 5, [-8.5, -6.5, -4.5, -2.5, -.5], [8.5, 6.5, 4.5, 2.5, .5], [100, 100, 100, 100, 50]))
        self.assertEqual(list(g.now), [17, 13, 9, 5, 1])


if __name__ == "__main__":
    unittest.main()
