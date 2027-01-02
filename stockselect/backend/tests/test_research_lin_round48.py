import research  # noqa: F401
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_round48 as q
import research_lin_round48_audit as audit

nan = np.nan


class ScoreTest(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(1)
        close = np.round(50 * np.cumprod(1 + rng.normal(.002, .01, (170, 6)), axis=0), 1)       # rounded, so equalling the old high does happen
        close[rng.random(close.shape) < .01] = nan
        close[:, 0] = np.arange(170) // 2 + 1.
        self.close = close

    def test_by_hand(self):
        got = q.scores(pd.DataFrame(self.close)).to_numpy()
        for i, j in np.ndindex(self.close.shape):
            np.testing.assert_equal(got[i, j], audit.direct_score(self.close[:, j], i), (i, j))
        self.assertTrue(np.isnan(got[:59]).all())                                               # forty closes come first, then twenty sessions
        self.assertEqual(got[100, 0], 10)                                                       # the same close as yesterday is not a new high
        self.assertGreater(len(np.unique(got[np.isfinite(got)])), 8)

    def test_later_prices_are_not_looked_at(self):
        before = q.scores(pd.DataFrame(self.close)).to_numpy()
        self.close[121:] = self.close[121:][::-1] * 3
        after = q.scores(pd.DataFrame(self.close)).to_numpy()
        np.testing.assert_equal(after[:121], before[:121])
        self.assertFalse(np.array_equal(after[121:], before[121:], equal_nan=True))


class LabelTest(unittest.TestCase):
    def test_a_label_of_the_next_month_is_not_used(self):
        rows = [("2021-11-01", "1", "tse", True, "old"), ("2021-12-01", "1", "value", True, "old"), ("2021-12-01", "2", "value", True, "from January"),
                ("2021-12-01", "3", "tse", True, "right"), ("2022-01-01", "2", "value", True, "from January"), ("2022-01-01", "4", "tse", False, "steel")]
        a = pd.DataFrame(rows, columns=["month", "stock", "market", "tech", "industry"])
        a["month"] = pd.to_datetime(a.month)
        with patch.object(q.b.fetch, "archive", lambda: a):
            got = q.labels()
        self.assertEqual([(m.strftime("%Y-%m"), s) for m, s in got.index], [("2021-11", "1"), ("2021-12", "1"), ("2021-12", "3"), ("2022-01", "2")])


class OrderTest(unittest.TestCase):
    def signals(self, n=400):
        rng = np.random.default_rng(3)
        t = pd.DataFrame(dict(day=pd.to_datetime(rng.choice(["2020-01-02", "2020-01-09", "2020-01-16"], n)), sector=rng.choice(["a", "b", "c", "d"], n, p=[.6, .3, .08, .02]),
                              layer=rng.integers(0, 3, n), highs=rng.integers(0, 6, n).astype(float), rise=rng.normal(0, .1, n), amount=rng.lognormal(0, 1, n)))
        t.loc[rng.random(n) < .1, "highs"] = nan
        t.loc[rng.random(n) < .1, "rise"] = nan
        t.loc[rng.random(n) < .05, "sector"] = None
        return t.assign(stock=[f"{k:04d}" for k in range(n)], size=t.groupby(["day", "sector"]).layer.transform("size"))

    def by_hand(self, t, luck, way):
        column, sign = ("highs", 1) if way == "highs" else ("highs", -1) if way == "reverse" else (way, 1)
        out = luck.copy()
        for k in range(len(luck)):
            groups = {}
            for n, r in enumerate(t.itertuples()):
                if r.sector is not None and r.sector == r.sector and r.size >= 3 and r.highs == r.highs and getattr(r, column) == getattr(r, column):
                    groups.setdefault((r.day, r.sector, r.layer), []).append(n)
            for places in groups.values():
                queue = sorted(places, key=lambda n: -luck[k, n])
                first = sorted(queue, key=lambda n: -sign * t[column].iat[n])                    # equal scores stay as they were
                for place, n in zip(queue, first):
                    out[k, n] = luck[k, place]
        return out

    def test_every_way_by_hand(self):
        t = self.signals()
        self.assertTrue(((t["size"] < 3) & t.sector.notna()).any())
        luck = np.random.default_rng(4).random((5, len(t)))
        for way in q.WAYS[1:]:
            got = q.reorder(t, luck, way)
            np.testing.assert_array_equal(got, self.by_hand(t, luck, way), way)
            np.testing.assert_array_equal(np.sort(got, axis=1), np.sort(luck, axis=1))
            still = ~q.eligible(t).to_numpy()
            np.testing.assert_array_equal(got[:, still], luck[:, still])                        # everybody else keeps his place in the queue
            self.assertFalse(np.array_equal(got, luck))
        self.assertIs(q.reorder(t, luck, "base"), luck)

    def test_hot_is_counted_again_without_the_big_winners(self):
        t = pd.DataFrame(dict(stock=list("abcde"), day=pd.Timestamp("2020-01-02"), sector=["x", "x", "x", "y", "y"], core=[True, True, False, True, True], q=[2, 3, 2, 1, 2], seeded=[0, 1, 0, 1, 0], tier=[2, 0, 1, 0, 1]))
        a, b, c = q.select(t, "Q"), q.select(t, "Q", ["b"]), q.select(t, "E2")
        self.assertEqual((list(a.stock), list(a["size"]), list(a.layer)), (list("abce"), [3, 3, 3, 1], [2, 0, 1, 1]))
        self.assertEqual((list(b.stock), list(b["size"])), (list("ace"), [2, 2, 1]))
        self.assertEqual((list(c.stock), list(c["size"]), list(c.layer)), (list("abde"), [2, 2, 2, 2], [0, 1, 1, 0]))


class SingleTest(unittest.TestCase):
    def test_events(self):
        rows = [("a", 0, 5, .10, True), ("b", 0, 5, .30, True), ("c", 0, 2, -.10, True), ("d", 0, 9, .90, False),       # the best one cannot be bought, so it does not count
                ("e", 1, 4, .50, True),                                                                                  # alone in its layer
                ("f", 2, 3, .10, True), ("g", 2, 3, .20, True)]                                                          # all the same
        t = pd.DataFrame(rows, columns=["stock", "layer", "highs", "ret", "fillable"]).assign(day=pd.Timestamp("2020-01-02"), sector="x", size=7)
        got = q.events(pd.concat([t, t.assign(sector="y", size=2), t.assign(sector=None)], ignore_index=True))
        self.assertEqual(got[["sector", "layer", "size", "best", "leaders", "peers"]].values.tolist(), [["x", 0, 3, 5, "a b", "c"]])
        np.testing.assert_allclose(got[["lead", "rest", "gap"]], [[20, -10, 30]])

    def test_groups_then_days_count_alike(self):
        g = pd.DataFrame([("2012-02-02", 10.), ("2012-02-02", 20.), ("2016-12-29", -5.), ("2017-01-01", 999.), ("2011-12-31", 999.)], columns=["day", "gap"])
        g = g.assign(day=pd.to_datetime(g.day), lead=g.gap, rest=0.)
        row, = q.comparison(g, "2012-16")
        self.assertEqual((row["segment"], row["groups"], row["days"], row["gap"], row["better"]), ("2012-16", 3, 2, 5, 50))
        self.assertEqual((row["low"], row["high"]), (-5, 15))

    def test_whole_quarters_are_drawn(self):
        daily = pd.Series([1., 9, 50, 2], index=pd.to_datetime(["2020-01-02", "2020-02-02", "2020-03-02", "2020-04-02"]))
        self.assertEqual(tuple(q.interval(daily)), (2, 20))                                     # never the single 50
        np.testing.assert_array_equal(q.interval(daily), q.interval(daily))


class AnswerTest(unittest.TestCase):
    def test_median_of_the_differences(self):
        index = pd.MultiIndex.from_product([["2017-26"], range(3)], names=["segment", "seed"])
        base = pd.DataFrame(dict(cagr=[1., 5, 9], mdd=[-10., -20, -30], entries=[5, 5, 5]), index=index)
        test = pd.DataFrame(dict(cagr=[9., 6, 2], mdd=[-12., -19, -30], entries=[6, 5, 4], switched=[3, 0, 5]), index=index)
        x = q.paired(base, test)
        self.assertEqual((list(x.gain), list(x.risk), list(x.extra)), ([8, 1, -7], [-2, 1, 0], [1, 0, -1]))
        s = q.summarize(x.reset_index().assign(rule="Q", setting="main", way="highs")).iloc[0]
        self.assertEqual((s.orders, s.cagr, s.gain, s.risk, s.switched), (3, 6, 1, 0, 3))        # the medians 6 and 5 differ by one here, but a swap shows it
        self.assertAlmostEqual(s.better, 200 / 3)
        self.assertAlmostEqual(s.unchanged, 100 / 3)
        self.assertEqual(q.summarize(q.paired(base, base).assign(switched=0).reset_index().assign(rule="Q", setting="main", way="base")).better[0], 0)

    def verdict(self, better=80., gain=1., reverse=-1., risk=0., exclude=1., low=.1, **periods):
        rows = [("main", "highs", s, better, periods.get(f"g{s[:4]}", gain), periods.get(f"r{s[:4]}", risk)) for s in (*q.b.PERIODS, q.b.FULL)]
        rows += [("main", "reverse", q.b.FULL, 0., reverse, 0.), ("exclude5", "highs", q.b.FULL, 0., exclude, 0.)]
        a = pd.DataFrame(rows, columns=["setting", "way", "segment", "better", "gain", "risk"]).assign(rule="Q")
        a = pd.concat([a.assign(rule="E2", better=0., gain=-9., risk=-9.), a])                   # the official strategy has no say
        s = pd.DataFrame([dict(rule="E2", segment=q.b.FULL, low=-9.), dict(rule="Q", segment="2012-16", low=-9.), dict(rule="Q", segment=q.b.FULL, low=low)])
        return dict(q.verdict(a, s)[["gate", "passed"]].itertuples(index=False))

    def test_every_gate_alone(self):
        good = dict(single=True, orders=True, periods=True, risk=True, exclude5=True)
        self.assertEqual(self.verdict(), good)
        self.assertEqual(self.verdict(better=75., risk=-1.), good)
        for wrong, gate in ((dict(low=0.), "single"), (dict(better=74.9), "orders"), (dict(reverse=0.), "orders"), (dict(exclude=0.), "exclude5"),
                            *((({f"g{s[:4]}": 0.}), "periods") for s in q.b.PERIODS), *((({f"r{s[:4]}": -1.01}), "risk") for s in q.b.PERIODS)):
            self.assertEqual(self.verdict(**wrong), good | {gate: False}, wrong)


class TitleTest(unittest.TestCase):
    def test_against_the_same_industry(self):
        ids = pd.Index([str(k) for k in range(1, 10)])
        days = pd.DatetimeIndex(["2026-10-07", "2026-10-08", "2026-10-12"])
        score = np.tile([5., 3, 5, 9, 1, 1, nan, 2, 4], (3, 1))
        score[[0, 2], 0] = 0                                                                    # the day before and the day after tell something else
        hot = np.ones((3, 9), bool)
        hot[:, 5] = False
        m = SimpleNamespace(c=score, days=days, ids=ids, name=pd.Series([f"n{k}" for k in ids]))
        f = SimpleNamespace(ready=np.ones((3, 9), bool), hot=hot)
        #      1 named; 2 lower; 3 the same; 4 named ten streams ago; 5 another industry; 6 did not surge; 7 no score; 8 named in the same title; 9 alone in its industry
        shows = [SimpleNamespace(day=pd.Timestamp("2026-09-01"), video="old", stocks=["4"] if k == 10 else []) for k in range(20)]
        shows.append(SimpleNamespace(day=pd.Timestamp("2026-10-08"), video="new", stocks=["1", "8", "9", "99"]))
        sector = ["pcb", "pcb", "pcb", "pcb", "chips", "pcb", "pcb", "chips", "lonely"]
        ind = pd.concat([pd.Series(x, index=pd.MultiIndex.from_product([[pd.Timestamp(month)], ids], names=["month", "stock"])) for month, x in (("2026-08-01", sector), ("2026-09-01", ["other"] * 9))])
        with patch.object(q.titles, "setup", lambda: (shows, m, f)), patch.object(q, "scores", lambda c: c):
            got = q.title_test(ind)
        self.assertEqual(got[["video", "stock", "name", "sector", "highs", "peers", "peer_mean"]].values.tolist(), [["new", "1", "n1", "pcb", 5, 2, 4]])
        np.testing.assert_allclose(got[["win", "first", "random"]], [[75, 50, 100 / 3]])


class RunTest(unittest.TestCase):
    """Fourteen breakouts of one industry on one day for ten places, with the real account."""
    def setUp(self):
        n, size = 14, 40
        days = pd.bdate_range("2016-11-21", periods=size)
        stocks = [f"{1000 + k}" for k in range(n)]
        ret = np.linspace(-.2, .5, n)
        t = pd.DataFrame(dict(stock=stocks, day=days[4], i=4, j=range(n), core=True, q=2, seeded=0, tier=0, sector="pcb", highs=np.arange(n, dtype=float), rise=np.arange(n)[::-1] / 10., amount=1., fillable=np.arange(n) != 13))
        full = t[t.fillable].assign(entry=5, exit=9, layer=0, ret=ret[:13], closed=True, origin="ours").reset_index(drop=True)
        legs = [np.linspace(1, 1 + r, 5) for r in full.ret]
        self.m = SimpleNamespace(key="2012-16", days=days, t0=1, ids=pd.Index(stocks))
        self.ret, self.full = ret, full
        spans = [("2012-16", "2016-11-22", "2017-01-01")]
        for target, name, new in ((q.b, "market", lambda *a: self.m), (q.b, "candidates", lambda m: (None, None)), (q, "signal_table", lambda *a: t), (q.b, "trades", lambda *a: (full, legs)), (q.b, "spans_of", lambda key: spans), (q, "N", 6)):
            x = patch.object(target, name, new)
            x.start()
            self.addCleanup(x.stop)
        self.old = pd.DataFrame(columns=["rule", "setting", "segment", "seed", "cagr", "mdd", "entries"])

    def run_it(self):
        with patch.object(q.b.pd, "read_pickle", lambda path: dict(rows=self.old)), patch("builtins.print"):
            return q.run("2012-16", None)

    def test_the_place_of_a_stock_that_cannot_be_bought(self):
        orders, groups, single, signals, checks = self.run_it()
        self.assertTrue(checks.empty)
        years = (pd.Timestamp("2016-12-30") - self.m.days[0]).days / 365.25                     # the last session of the period
        cagr = lambda picks: 100 * ((1 + .1 * self.ret[picks].sum()) ** (1 / years) - 1)
        x = orders[(orders.rule == "Q") & (orders.setting == "main")].set_index("way").cagr
        for way, picks in dict(highs=range(3, 13), reverse=range(10), rise=range(10)).items():
            np.testing.assert_allclose(x[way], cagr(list(picks)), err_msg=way)                  # the fourteenth is best and first in the queue, but nobody could buy it
        self.assertGreater(x["base"].std(), 0)
        np.testing.assert_array_equal(x["amount"], x["base"])                                    # all amounts alike: nothing moves
        self.assertEqual((list(groups.leaders.unique()), list(groups["size"].unique())), (["1012"], [13]))
        self.assertEqual(signals.fillable.sum(), 26)

    def test_a_difference_from_round_43_stops_everything(self):
        x = self.run_it()[0]
        x = x[(x.way == "base") & (x.rule == "Q") & (x.setting == "main")]
        self.old = x[["rule", "setting", "segment", "seed", "cagr", "mdd", "entries"]].reset_index(drop=True)
        self.assertEqual(self.run_it()[4].values.tolist(), [["2012-16", "Q", "main", 6, 0.]])
        self.old.loc[2, "mdd"] += 1e-6
        with self.assertRaises(AssertionError):
            self.run_it()


if __name__ == "__main__":
    unittest.main()
