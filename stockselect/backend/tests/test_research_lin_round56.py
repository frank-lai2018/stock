import research  # noqa: F401
import hashlib
import re
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_round56 as q
import research_lin_round56_html as h
from test_research_lin_round53 import Report

SPANS = [("2017-23", "2023-05-01", "2024-01-01"), ("2024-26", "2024-01-01", "2027-01-01"), (q.FULL, "2023-05-01", "2027-01-01")]


def frame(rows, days):
    """One column per stock, one list per stock; None is a day without a price."""
    return pd.DataFrame({k: pd.array(v, dtype=float) for k, v in rows.items()}, index=days).astype(float)


def small(seed=0, T=400, J=24):
    """Twenty-four stocks, six breakouts every Thursday, three of four of them above the high of a year, and what their trades earned."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2023-03-01", periods=T)
    price = 100 * np.exp(np.cumsum(rng.normal(0, .02, (T, J)), axis=0))
    rows, paths = [], []
    for i in np.flatnonzero(days.weekday == 3):
        if 30 <= i < T - 2:
            for j in np.sort(rng.choice(J, 6, replace=False)):
                z = min(i + 1 + int(rng.integers(5, 90)), T - 1)
                rows.append((i, i + 1, z, j, z < T - 1))
                paths.append(price[i + 1:z + 1, j] / price[i + 1, j] * .999 / 1.001 - .006)
    t = pd.DataFrame(rows, columns=["i", "entry", "exit", "j", "closed"])
    cleared = rng.choice([13, 30, 60, 120], len(t))
    t = t.assign(day=days[t.i], stock=[f"{1000 + j}" for j in t.j], name=[f"n{j}" for j in t.j], core=t.j < 16, seeded=(t.j < 6).astype(int), tier=rng.integers(0, 3, len(t)), q=rng.integers(1, 4, len(t)), origin="ours",
                 ret=[p[-1] - 1 for p in paths], cleared=cleared, never=(cleared == 13) & (rng.random(len(t)) < .3))
    t["year"] = (t.cleared >= 52) | t.never
    return SimpleNamespace(key=q.FULL, days=days, t0=25, now=t, paths_now=paths, turn=rng.random((1000, len(t))), ids=np.array([f"{1000 + j}" for j in range(J)]))


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes()).hexdigest(), "ae28c31b5b490ce4d94d126c019a9e207f52883141c0ba7c2ee1e37dace7f4ad")

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for part in ("前 52 個交易週", "**久盤突破**是 12 週以上", "買進後 60 個交易日內", "重抽 5,000 次", "1,000 種順序至少 75%", "沒有深超過 1 點", "做 200 次", "贏過其中 95%", "500 次「隨機留下一半公司」", "至少八成變好", "最深沒有超過 30%", "26 週、104 週"):
            self.assertIn(part, text)
        self.assertEqual((q.YEAR, q.LONG, q.AHEAD, q.DRAWS, q.N, q.SHARE, q.DEEPER, q.SETS, q.BEATEN, q.LISTS, q.MANY, q.FEW), (52, 12, 60, 5000, 1000, 75, 1, 200, 95, 500, 80, 100))
        self.assertEqual(q.QUESTIONS[:3], (("year", "ret"), ("long", "ran"), ("long", "ret")))


class PriceTest(unittest.TestCase):
    def test_older_prices_take_the_level_of_the_newer_ones(self):
        """Stock a was split two for one after the old data were taken: its old prices are halved. Stock b is new, c is gone."""
        old_days, new_days = pd.bdate_range("2020-01-06", periods=10), pd.bdate_range("2020-01-13", periods=10)
        old = pd.concat({f: frame(dict(a=[k + x for x in range(100, 110)], c=[50.] * 10), old_days) for f, k in (("h", 2), ("l", -2), ("c", 0))}, axis=1)
        new = pd.concat({f: frame(dict(a=[(k + x) / 2 for x in range(105, 115)], b=[None] * 3 + [7. + k] * 7), new_days) for f, k in (("h", 2), ("l", -2), ("c", 0))}, axis=1)
        x = q.joined(old, new)
        self.assertEqual((len(x), list(x.h.columns)), (15, ["a", "b"]))
        np.testing.assert_allclose(x.h.a, [(2 + k) / 2 for k in range(100, 115)])
        np.testing.assert_allclose(x.l.a, [(-2 + k) / 2 for k in range(100, 115)])
        self.assertTrue(x.h.b.iloc[:8].isna().all() and (x.h.b.iloc[8:] == 9).all())

    def test_the_first_shared_days_set_the_level(self):
        """After six shared days a dividend changes the ratio of the two; it has nothing to do with the days before."""
        old_days, new_days = pd.bdate_range("2020-01-06", periods=15), pd.bdate_range("2020-01-13", periods=15)
        old = pd.concat({f: frame(dict(a=[100.] * 15), old_days) for f in "hlc"}, axis=1)
        new = pd.concat({f: frame(dict(a=[50.] * 6 + [60.] * 9), new_days) for f in "hlc"}, axis=1)
        self.assertEqual(q.joined(old, new).h.a.tolist(), [50.] * 11 + [60.] * 9)

    def test_jumps_beyond_the_limit_are_no_gains(self):
        days = pd.bdate_range("2015-05-25", periods=12)                                   # the limit goes from 7% to 10% on June 1st, the sixth day
        rows = dict(plain=[100, 107, 100, 108, 100, 100, 110, 100, 100, 100, 100, 100], cut=[100, 100, 100, 50, 50, 50, 50, 50, 50, 50, 50, 50], twice=[100, 109, 109, 109, 109, 109, 109, 200, 200, 200, 200, 200],
                    listed=[None] * 5 + [10, 20, 30, 30, 45, 45, 60], paused=[80, None, None, 100, 100, 100, 100, 100, 100, 100, 100, 100])
        c = frame(rows, days)
        b, jumps = q.settled(pd.concat({f: c * (1. if f in "ohlc" else 10.) for f in q.b43.FIELDS}, axis=1))
        self.assertEqual(jumps.to_dict(), dict(plain=0, cut=1, twice=2, listed=1, paused=1))
        np.testing.assert_allclose(b.c.plain, c.plain)
        np.testing.assert_allclose(b.c.cut, 50)
        np.testing.assert_allclose(b.c.twice, 200)
        np.testing.assert_allclose(b.c.listed.dropna(), [10 * 60 / 45, 20 * 60 / 45, 40, 40, 60, 60, 60])          # its first five days are free of limits
        self.assertEqual(b.c.paused.tolist()[:1] + b.c.paused.tolist()[3:4], [100, 100])
        np.testing.assert_allclose(b.vol, c * 10)                                          # only prices move
        for f in "ohl":
            pd.testing.assert_frame_equal(b[f], b.c)

    def test_weeks_without_trading_do_not_exist(self):
        days = pd.bdate_range("2020-01-06", periods=20).difference(pd.bdate_range("2020-01-20", periods=5))
        early, new = (pd.concat({f: frame(dict(a=[x + k for x in v]), on) for f, k in dict(h=2, l=-2, c=0).items()}, axis=1) for v, on in ((range(15), days), (range(5, 15), days[5:])))
        market = SimpleNamespace(b=new)
        with patch.object(pd, "read_pickle", lambda p: early):
            q.weekly.cache_clear()
            self.addCleanup(q.weekly.cache_clear)
            high, low = q.weekly("2012-16", lambda key: market)
        self.assertEqual((high.a.tolist(), low.a.tolist()), ([6, 11, 16], [-2, 3, 8]))
        self.assertEqual([f"{d:%m%d}" for d in high.index], ["0112", "0119", "0202"])


class LineTest(unittest.TestCase):
    def one(self, highs, close, lows=None, year=52):
        x = pd.DataFrame(dict(a=np.array(highs, float)))
        y = pd.DataFrame(dict(a=np.array(lows if lows is not None else [h - 1 if h else np.nan for h in highs], float)))
        return q.lengths(x, y, [close], [len(highs)], [0], year).iloc[0].to_dict()

    def test_by_hand(self):
        self.assertEqual(self.one([30, 10, 12, 11, 10], 13), dict(cleared=4, never=False, record=5, base=3, depth=100 * (9 / 12 - 1)))          # the line is the 12 of three weeks ago
        self.assertEqual(self.one([5, 6, 7, 8, 9], 10), dict(cleared=5, never=True, record=5, base=1, depth=100 * (8 / 9 - 1)))                 # up every week
        self.assertEqual(self.one([5, 9, 7, 9, 8], 10)["base"], 2)                                                                              # the later of two equal highs
        self.assertEqual(self.one([5, 10, 7, 9, 8], 10), dict(cleared=3, never=False, record=5, base=2, depth=100 * (7 / 9 - 1)))               # as high as the close is not lower
        got = self.one([None, None, 9, None, 7], 10)
        self.assertEqual((got["cleared"], got["never"], got["record"], got["base"]), (3, True, 3, 3))                                          # weeks without a price, and before the listing

    def test_a_line_is_a_year_old_at_most(self):
        got = self.one([20, 9, 5, 5, 5, 6, 5, 5], 10, year=4)
        self.assertEqual((got["cleared"], got["base"]), (7, 3))                                                                                 # the 9 of seven weeks ago is out of sight

    def test_labels(self):
        """Seventy weeks: above the last 12, above a year, and a young stock that was never higher."""
        w = pd.date_range("2020-01-05", periods=70, freq="W-SUN")
        high = pd.DataFrame(dict(old=[50.] + [10.] * 69, year=[10.] * 40 + [20.] + [10.] * 29, young=[np.nan] * 50 + [10.] * 20), index=w)
        days = pd.DatetimeIndex([w[-1] - pd.Timedelta(days=3)])
        m = SimpleNamespace(days=days, b=pd.concat(dict(c=pd.DataFrame(dict(old=[15.], year=[15.], young=[15.]), index=days)), axis=1))
        t = pd.DataFrame(dict(i=0, j=[0, 1, 2], stock=["old", "year", "young"]))
        x = q.label(m, t, high, high - 1)
        self.assertEqual((x.cleared.tolist(), x.never.tolist(), x.year.tolist()), ([68, 28, 19], [False, False, True], [True, False, True]))
        self.assertEqual([q.kept(x, way).tolist() for way in ("now", "half", "year", "two", "other")], [[True] * 3, [True, True, True], [True, False, True], [False, False, True], [False, True, False]])

    def test_the_twelve_weeks_have_to_agree(self):
        w = pd.date_range("2020-01-05", periods=20, freq="W-SUN")
        high = pd.DataFrame(dict(a=[10.] * 15 + [30.] + [10.] * 4), index=w)
        days = pd.DatetimeIndex([w[-1] - pd.Timedelta(days=3)])
        m = SimpleNamespace(days=days, b=pd.concat(dict(c=pd.DataFrame(dict(a=[15.]), index=days)), axis=1))
        with self.assertRaises(AssertionError):
            q.label(m, pd.DataFrame(dict(i=[0], j=[0], stock=["a"])), high, high)

    def test_how_far_it_ran(self):
        close = np.array([[10., 10], [11, 9], [15, 8], [12, 30], [40, 7]])
        m = SimpleNamespace(days=pd.bdate_range("2024-01-01", periods=5), close=close, arrays=(close - 1,))
        t = pd.DataFrame(dict(entry=[1, 1, 3], j=[0, 1, 0]))
        np.testing.assert_allclose(q.ran(m, t, 3), [100 * (15 / 10.01 - 1), 100 * (30 / 8.008 - 1), np.nan])                                     # three sessions; the last one has only two


class EveningTest(unittest.TestCase):
    def table(self):
        day = pd.to_datetime(["2024-01-04"] * 3 + ["2024-01-11"] * 2 + ["2024-04-04"] * 3 + ["2024-04-11"] * 2)
        return pd.DataFrame(dict(day=day, market="electronics", year=[True, True, False, True, True, True, False, False, False, True], ret=[10., 20, 5, 1, 2, 9, 3, 6, 7, np.nan]))

    def test_by_hand(self):
        d = q.evenings(self.table(), "year", "ret")
        self.assertEqual((d.gap.tolist(), d.marked.tolist(), d.rest.tolist(), d.quarter.tolist()), ([10, 4.5], [2, 1], [1, 2], ["2024Q1", "2024Q2"]))      # an unknown return does not count, and then the evening has one kind only
        mean, low, high = q.interval(d)
        self.assertEqual((mean, low, high), (7.25, 4.5, 10))

    def test_quarters_are_drawn_whole(self):
        d = pd.DataFrame(dict(gap=[0., 0, 0, 8], quarter=["a", "a", "a", "b"]))
        mean, low, high = q.interval(d)
        self.assertEqual((mean, low, high), (2, 0, 8))
        pick = np.random.default_rng([56, 1]).integers(0, 2, (5000, 2)).sum(axis=1)
        want = np.quantile(np.choose(pick, [0, 2, 8]), [.025, .975])
        self.assertEqual((low, high), tuple(want))

    def test_the_range(self):
        """Eight quarters with different numbers of evenings, drawn again by hand."""
        rng = np.random.default_rng(3)
        size = [1, 2, 3, 4, 5, 6, 7, 8]
        d = pd.DataFrame(dict(gap=rng.normal(1, 3, 36), quarter=np.repeat(list("abcdefgh"), size)))
        parts = [d.gap[d.quarter == k].to_numpy() for k in "abcdefgh"]
        want = [np.concatenate([parts[k] for k in row]).mean() for row in np.random.default_rng([56, 1]).integers(0, 8, (5000, 8))]
        np.testing.assert_allclose(q.interval(d), [d.gap.mean(), *np.percentile(want, [2.5, 97.5])])

    def test_one_kind_only(self):
        x = self.table().assign(year=True)
        self.assertEqual(len(q.evenings(x, "year", "ret")), 0)

    def test_groups_by_age(self):
        t = pd.DataFrame(dict(market="others", base=[1, 3, 4, 11, 12, 25, 26, 52], depth=[-5, -5, -5, -5, -30, -31, -10, -60.], ret=[1., 3, 5, 7, 9, 11, 13, -4], ran=[50., 49, np.nan, 60, 1, 2, 3, 4], year=[True] * 6 + [False] * 2))
        t = t.assign(long=t.base >= 12)
        t["flat"] = t.long & (t.depth >= -30)
        x = q.by_age(t).set_index("group")
        self.assertEqual(x.breakouts.tolist(), [2, 2, 2, 2, 2, 2, 6, 2, 8])
        self.assertEqual(x.ret.tolist()[:6], [2, 6, 10, 4.5, 11, 3.5])
        self.assertEqual((x.surge["1–3 週"], x.surge["4–11 週"], x.win["全部"], x.ran["4–11 週"]), (50, 100, 87.5, 60))

    def test_compare(self):
        t = pd.concat([self.table().assign(market=k, long=lambda d: ~d.year, flat=lambda d: ~d.year, ran=lambda d: 2 * d.ret) for k in ("electronics", "others")])
        c = q.compare(t)
        self.assertEqual(len(c), 2 * 6 * 5)
        x = c.set_index(["market", "mark", "value", "period"])
        self.assertEqual((x.gap["electronics", "year", "ret", "全部"], x.gap["others", "long", "ran", "全部"], x.evenings["others", "year", "ret", "2024-26"], x.evenings["others", "year", "ret", "2012-16"]), (7.25, -14.5, 2, 0))


class AccountTest(unittest.TestCase):
    def setUp(self):
        self.m = small()
        for target, name, new in ((q, "load", lambda key: self.m), (q.b43, "spans_of", lambda key: SPANS), (q, "N", 40)):
            x = patch.object(target, name, new)
            x.start()
            self.addCleanup(x.stop)

    def by_hand(self, idx, first, n):
        m = self.m
        t = m.now.iloc[idx].reset_index(drop=True)
        return q.b43.book(t, [m.paths_now[k] for k in idx], 2 * first[idx] + m.turn[:n, idx], m.t0, len(m.days), 10, np.ones(len(idx), bool))[:2]

    def test_who_may_be_bought_and_who_first(self):
        t = self.m.now
        for rule, ok, first in (("E2", t.core, t.seeded), ("Q", t.q >= 2, t.tier)):
            self.assertEqual(q.allowed(t, rule).tolist(), ok.tolist())
            rows, years = q.main_accounts((q.FULL, rule, "year"))
            idx = np.flatnonzero(ok & t.year)
            eq, filled = self.by_hand(idx, first.to_numpy(), 40)
            for seg, a, z in SPANS:
                d = rows[rows.segment == seg].sort_values("seed")
                x = [q.b43.pf.seg_metrics(y, self.m.days, a, z) for y in eq]
                np.testing.assert_allclose(d.cagr, [v["cagr"] for v in x])
                np.testing.assert_allclose(d.mdd, [v["mdd"] for v in x])
                on = (self.m.days[t.entry.iloc[idx]] >= a) & (self.m.days[t.entry.iloc[idx]] < z)
                np.testing.assert_array_equal(d.entries, filled[:, on].sum(axis=1))
            self.assertEqual((set(rows.rule), set(rows.way), len(rows)), ({rule}, {"year"}, 120))
            np.testing.assert_allclose((1 + years.pivot(index="seed", columns="year", values="gain") / 100).prod(axis=1), eq[:, -1] / eq[:, self.m.t0 - 1])

    def test_random_deletions(self):
        m, t = self.m, self.m.now
        x = q.deleted((q.FULL, "E2", -1, 3))
        self.assertEqual(sorted(set(x.set)), [-1, 0, 1])
        idx = np.flatnonzero(t.core)
        real = q.r47.figures(m, self.by_hand(idx[t.year.to_numpy()[idx]], t.seeded.to_numpy(), 100)[0]).groupby("segment").median()
        np.testing.assert_allclose(x[x.set == -1].set_index("segment").cagr.loc[real.index], real.cagr)
        u = np.random.default_rng([56, 2, 1, list(q.LABEL).index(q.FULL), 1]).random(len(idx))
        keep = np.zeros(len(idx), bool)
        for i in set(t.i.iloc[idx]):
            at = np.flatnonzero(t.i.to_numpy()[idx] == i)
            keep[at[np.argsort(u[at])]] = t.year.to_numpy()[idx][at]
        self.assertTrue((pd.Series(keep).groupby(t.i.to_numpy()[idx]).sum() == t.iloc[idx].groupby("i").year.sum()).all())
        fake = q.r47.figures(m, self.by_hand(idx[keep], t.seeded.to_numpy(), 100)[0]).groupby("segment").median()
        np.testing.assert_allclose(x[x.set == 1].set_index("segment").cagr.loc[fake.index], fake.cagr)

    def test_lists(self):
        m, t = self.m, self.m.now
        half = q.listed(m, "Q", 7)
        turn = np.random.default_rng([56, 3, list(q.LABEL).index(q.FULL), 7]).permutation(24)[:12]
        self.assertEqual(half.tolist(), np.flatnonzero((t.q >= 2) & t.j.isin(turn)).tolist())
        with patch.object(q.r47, "signals_of", lambda m, kind, n: np.arange(n, len(t)) if kind == "random" else None):
            self.assertEqual(len(q.listed(m, "E2", 5)), len(t) - 5)
        x = q.lists((q.FULL, "Q", 7, 1)).set_index("segment")
        a, b = (q.r47.figures(m, self.by_hand(k, t.tier.to_numpy(), 100)[0]) for k in (half, half[t.year.to_numpy()[half]]))
        np.testing.assert_allclose(x.more.loc[list(q.PERIODS)[1:]], (b.cagr - a.cagr).groupby("segment").median().loc[list(q.PERIODS)[1:]])
        np.testing.assert_allclose(x.deeper[q.FULL], (b.mdd - a.mdd).loc[q.FULL].median())
        self.assertEqual((x.n.unique().tolist(), x.breakouts.iloc[0]), ([7], len(half)))


class AnswerTest(unittest.TestCase):
    def compared(self, **ranges):
        """Ranges of both groups: electronics, others."""
        rows = []
        for name, (mark, value) in dict(year=("year", "ret"), run=("long", "ran"), pay=("long", "ret")).items():
            for kind, (low, high) in zip(q.MARKETS, ranges.get(name, ((-1, 1), (-1, 1)))):
                rows += [dict(market=kind, mark=mark, value=value, period="全部", low=low, high=high), dict(market=kind, mark=mark, value=value, period="2024-26", low=5, high=6)]
        return pd.DataFrame(rows)

    def test_labels(self):
        up, down, none = (.1, 2), (-2, -.1), (-1, 1)
        for pair, want in (((up, up), "一年新高比較好"), ((up, none), "看不穩"), ((none, up), "看不穩"), ((up, down), "看不穩"), ((none, none), "看不出來"), ((down, none), "反而比較差"), ((none, down), "反而比較差"), ((down, down), "反而比較差")):
            self.assertEqual(q.answers(self.compared(year=pair))["year"], want, pair)
        for pair, run, pay in (((up, up), "說得對", "多賺"), ((down, down), "相反", "少賺"), ((up, down), "看不出來", "看不出來"), ((up, none), "看不出來", "看不出來"), ((none, down), "看不出來", "看不出來")):
            got = q.answers(self.compared(run=pair, pay=pair))
            self.assertEqual((got["runs"], got["pays"]), (run, pay), pair)

    def tables(self, better=80, more=(1, 1, 1), fall=(0, 0, 0), beaten=196, share=80, middle=(1, 1, 1)):
        p = pd.DataFrame([dict(rule=r, way="year", segment=s, better=better, more=a, mdd_gap=f) for r in q.RULES for s, a, f in zip((*q.PERIODS, q.FULL), (*more, 2), (*fall, -9))])
        w = pd.DataFrame([dict(rule=r, set=n, segment=q.FULL, cagr=10. if n < 0 else 5. if n < beaten else 15.) for r in q.RULES for n in range(-1, 200)])
        x = [dict(rule=r, n=n, segment=q.FULL, more=1. if n < share else -1.) for r in q.RULES for n in range(100)]
        x += [dict(rule=r, n=n, segment=s, more=a) for r in q.RULES for n in range(3) for s, a in zip(q.PERIODS, middle)]
        return p, w, pd.DataFrame(x)

    def test_gates(self):
        for change, want in ((dict(), [True] * 5), (dict(better=74.9), [False, True, True, True, True]), (dict(better=75), [True] * 5), (dict(more=(1, -.1, 1)), [True, False, True, True, True]), (dict(more=(0, 0, 0)), [True] * 5),
                             (dict(fall=(0, 0, -1.1)), [True, True, False, True, True]), (dict(fall=(-1, 0, 0)), [True] * 5), (dict(beaten=189), [True, True, True, False, True]), (dict(beaten=190), [True] * 5),
                             (dict(share=79), [True, True, True, True, False]), (dict(middle=(1, 1, -.1)), [True, True, True, True, False])):
            v = q.gates(*self.tables(**change))
            for rule in q.RULES:
                self.assertEqual(v[v.rule == rule].passed.tolist(), want, change)
            self.assertEqual(set(q.decision("一年新高比較好", v).values()), {"建議放進前瞻紀錄" if all(want) else "不改"})
            self.assertEqual(set(q.decision("看不穩", v).values()), {"不改"})

    def test_paired(self):
        rows = pd.DataFrame([dict(rule="Q", way=w, segment=q.FULL, seed=s, cagr=c, mdd=-m, entries=5) for w, v in dict(now=[(10, 20), (20, 30), (30, 10)], year=[(11, 25), (20, 31), (35, 12)]).items() for s, (c, m) in enumerate(v)])
        x = q.paired(rows).set_index("way")
        self.assertEqual((x.more["year"], round(x.better["year"], 1), x.mdd_gap["year"], x.cagr["year"], x.better["now"]), (1, 66.7, -5, 20, 0))


class AfterwardsTest(unittest.TestCase):
    """What was added after the results were known."""
    def test_purchases_that_changed(self):
        m = small()
        m.now = t = m.now.assign(base=1)
        with patch.object(q, "load", lambda key: m), patch.object(q, "N", 30):
            x = q.moved((q.FULL, "Q"))
        ok = np.flatnonzero(t.q >= 2)
        self.assertEqual(len(x), len(ok))
        counts = []
        for idx in (ok, ok[t.year.to_numpy()[ok]]):
            filled = q.b43.book(t.iloc[idx].reset_index(drop=True), [m.paths_now[k] for k in idx], 2 * t.tier.to_numpy()[idx] + m.turn[:30, idx], m.t0, len(m.days), 10, np.ones(len(idx), bool))[1]
            counts.append(pd.Series(filled.mean(axis=0), index=idx).reindex(ok, fill_value=0).to_numpy())
        np.testing.assert_allclose(x[["before", "after"]].to_numpy().T, counts)
        self.assertTrue((x.after[~x.year] == 0).all() and (x.after[x.year] - x.before[x.year] >= -1e-12).mean() > .5)
        np.testing.assert_allclose(x.effect, (counts[1] - counts[0]) * 100 * t.ret.to_numpy()[ok] / 10)

    def many(self, seed=0, days=90):
        """Ten breakouts on each of ninety Thursdays; yearly highs earn 5 more, and stock 0 has one giant."""
        rng = np.random.default_rng(seed)
        day = np.repeat(pd.date_range("2024-01-04", periods=days, freq="7D"), 10)
        t = pd.DataFrame(dict(market="others", day=day, stock=[f"{j}" for j in np.tile(np.arange(10), days)], year=rng.random(10 * days) < .7))
        t["ret"] = rng.normal(0, 10, len(t)) + 5 * t.year
        t.loc[0, ["year", "ret"]] = True, 900.
        return t

    def test_sturdy(self):
        t = self.many()
        fake = pd.DataFrame(dict(market="others", set=[-1, *range(100)], gap=[50, *np.linspace(-9.9, 9.9, 100)]))
        with patch.object(q, "read", lambda name: dict(noise=fake)[name]):
            x = q.sturdy(t).set_index("what")
        self.assertEqual(x.index.tolist(), ["原本", *(f"漲幅最多算 {k}%" for k in (100, 50, 30)), *(f"拿掉大贏家 {k} 檔" for k in (5, 10, 20)), "不算 2024 年", "不算 2025 年", "隨機標籤"])
        d = q.evenings(t, "year", "ret")
        self.assertAlmostEqual(x.gap["原本"], d.gap.mean())
        self.assertAlmostEqual(x.better["原本"], 100 * (d.gap > 0).mean())
        first = t[t.day == t.day[0]]
        cut = first.assign(ret=first.ret.clip(upper=100))
        gap = lambda y: y.ret[y.year].mean() - y.ret[~y.year].mean()
        self.assertAlmostEqual((x.gap["原本"] - x.gap["漲幅最多算 100%"]) * len(d), gap(first) - gap(cut))          # only the giant is above 100%
        self.assertEqual((x.evenings["拿掉大贏家 10 檔"], x.evenings["不算 2024 年"]), (0, q.evenings(t[t.day.dt.year == 2025], "year", "ret").shape[0]))
        self.assertAlmostEqual(x.gap["隨機標籤"], 0)
        self.assertEqual(x.better["隨機標籤"], 100 * np.mean(np.linspace(-9.9, 9.9, 100) >= x.gap["原本"]))
        kept = t[~t.stock.isin(t.groupby("stock").ret.max().nlargest(5).index)]
        self.assertEqual(kept.stock.nunique(), 5)
        self.assertAlmostEqual(x.gap["拿掉大贏家 5 檔"], q.evenings(kept, "year", "ret").gap.mean())

    def test_own_moves(self):
        days = pd.bdate_range("2024-01-01", periods=70)
        c = pd.DataFrame(dict(calm=100 * 1.01 ** (np.arange(70) % 2), wild=100 * 1.05 ** (np.arange(70) % 2), young=[np.nan] * 35 + [50.] * 35), index=days)
        market = SimpleNamespace(days=days, ids=c.columns, b=pd.concat(dict(c=c), axis=1))
        with patch.dict(q.MARKETS, others=lambda key: market):
            v = q.lively((q.FULL, "others"))
        self.assertEqual((len(v), set(v.account), set(v.market)), (210, {q.FULL}, {"others"}))
        last = v[v.day == days[-1]].set_index("stock").move
        self.assertAlmostEqual(last["calm"], np.std([1, 100 * (1 / 1.01 - 1)] * 30, ddof=1))
        self.assertAlmostEqual(last["wild"], np.std([5, 100 * (1 / 1.05 - 1)] * 30, ddof=1))
        self.assertTrue(np.isnan(last["young"]))                                                                   # 34 moves are too few
        day = days[[-1] * 3 + [-2] * 2]
        t = pd.DataFrame(dict(market="others", account=q.FULL, day=day, stock=["calm", "wild", "young", "calm", "wild"], ran=[10., 40, 7, 30, 10], long=[True, False, False, False, True], flat=False, year=[True, False, False, True, False]))
        x = q.by_nature(t, v).set_index("mark")
        own = lambda name, ran, d: ran / (v[(v.stock == name) & (v.day == d)].move.item() * 60 ** .5)
        a, b, c_, e = own("calm", 10, days[-1]), own("wild", 40, days[-1]), own("calm", 30, days[-2]), own("wild", 10, days[-2])
        self.assertAlmostEqual(x.gap["long"], ((a - b) + (e - c_)) / 2)
        self.assertAlmostEqual(x.own["long"], (a + e) / 2)
        self.assertEqual((x.evenings["long"], x.evenings["flat"]), (2, 0))

    def test_waiting_for_the_yearly_high(self):
        """Stock a makes it after three weeks at a price a fifth higher; b breaks out again, but not above a year; c only after half a year; d has too few data after it; e is a yearly high itself."""
        days = pd.bdate_range("2024-01-01", periods=260)
        o = pd.DataFrame({k: 100. for k in "abcde"}, index=days)
        d0, d3, d30, end = (pd.Timestamp(x) for x in ("2024-01-04", "2024-01-25", "2024-08-01", "2024-10-03"))
        o.loc[d3 + pd.Timedelta(days=1), "a"] = 120
        m = SimpleNamespace(days=days, ids=np.array(list("abcde")), arrays=(o.to_numpy(),))
        rows = [("a", d0, False, 30.), ("a", d3, True, 8.), ("a", d30, True, -50.), ("b", d0, False, -9.), ("b", d3, False, 4.), ("c", d0, False, 2.), ("c", d30, True, 5.), ("d", end, False, 1.), ("e", d0, True, 3.)]
        t = pd.DataFrame(rows, columns=["stock", "day", "year", "ret"]).assign(market="others", account=q.FULL, name="", q=[2, 2, 2, 1, 1, 2, 2, 2, 2], core=[True] * 5 + [False] * 4)
        x = q.waited(m, t.sample(frac=1, random_state=1)).set_index("stock").sort_index()
        self.assertEqual(x.index.tolist(), ["a", "b", "b", "c"])
        self.assertEqual((x.next["a"], x.weeks["a"], round(x.dearer["a"], 9), x.ret_next["a"], x.ret["a"]), (d3, 3, 20, 8, 30))
        self.assertTrue(x.next[["b", "c"]].isna().all() and x.ret_next[["b", "c"]].isna().all())
        s = q.by_waiting(x.reset_index()).set_index("group")
        self.assertEqual((s.breakouts.tolist(), s.made["全部"], s.never["全部"], s.now["全部"], s.later["全部"]), ([4, 2, 3], 25, -1, 30, 8))
        self.assertEqual((s.sum_now["全部"], s.sum_later["全部"]), (27 / 4, 2))
        self.assertEqual((s.made["研究基準能買的"], round(s.made["正式策略能買的"], 6)), (50, round(100 / 3, 6)))


class ReportTest(Report, unittest.TestCase):
    h, n = h, q

    def test_ranges(self):
        c = pd.DataFrame([dict(market=k, mark=m, value=v, period="全部", gap=g, low=a, high=b) for k, m, v, g, a, b in (("electronics", "year", "ret", 3., 0., 5.), ("others", "year", "ret", -1., -9 + 1.6, 0), ("electronics", "long", "ran", 3., 0., 5.), ("others", "long", "ran", 3., 0., 5.))]).set_index(["market", "mark", "value", "period"])
        text = h.ranges(c)
        self.assertEqual(re.findall(r'<s style="left:([\d.]+)%;width:calc\(([\d.]+)% - ([\d.]+)%\)"></s><em style="left:([\d.]+)%">', text), [("56.2", "87.5", "56.2", "75.0"), ("10.0", "56.2", "10.0", "50.0"), *[("56.2", "87.5", "56.2", "75.0")] * 2])
        self.assertEqual(re.findall(r"<b>([^<]+)</b>", text), ["+3.0（0.0 至 5.0）", "−1.0（−7.4 至 0.0）", "+3.0（0.0 至 5.0）", "+3.0（0.0 至 5.0）"])
        self.assertEqual((text.count('class="row less"'), text.count("<h4>")), (2, 2))

    def test_words_follow_the_numbers(self):
        """The most important sentences, looked up in the text once more."""
        text, c, g = self.text(), q.read("compared").set_index(["market", "mark", "value", "period"]), q.read("gates")
        self.assertEqual(set(g.decision), {"不改"})
        for kind in q.MARKETS:
            self.assertIn(h.signed(c.gap[kind, "year", "ret", "全部"]), text)
            self.assertLess(c.high[kind, "long", "ran", "全部"], 0)
        self.assertIn("以後不再測", text)
        self.assertEqual(text.count("✓"), int(g.passed.sum()))
        self.assertEqual(text.count("✗"), int((~g.passed).sum()))


if __name__ == "__main__":
    unittest.main()
