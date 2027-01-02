import research  # noqa: F401
import hashlib
import itertools
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_round61 as q
import research_lin_round61_audit as own
import research_lin_round61_html as h
from test_research_lin_round53 import Report
from test_research_lin_round60 import DAYS, Market, lively, sales

r60, r52, r57, b43 = q.r60, q.r52, q.r57, q.b43
FULL, NAN = q.FULL, float("nan")
SPAN = {"2012-16": 2012, "2017-23": 2017, "2024-26": 2024, FULL: 2017}


class Both(Market):
    """The lively market as electronics and another one as the companies outside, each with its own marks."""
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.m2, _ = lively(seed=7)
        cls.m2.tw, cls.m2.above, cls.m2.bear = cls.m.tw, cls.m.above, cls.m.bear                    # the same TAIEX, and the exit of electronics
        cls.sales2 = SimpleNamespace(**dict(zip(("now", "ago"), sales(8, ids=cls.m2.ids))))
        cls.m2.high = b43.two_year_high_same_basis(cls.sales2.now, cls.sales2.ago).reindex([b43.g.sales_month(d) for d in cls.m2.days]).to_numpy(bool)
        cls.small2 = SimpleNamespace(**r52.compact(cls.m2, "skip"))
        cls.folder2 = tempfile.TemporaryDirectory()
        rows = [dict(stock=s, month=month, tech=False, revenue=cls.sales2.now[s][month], last_year=cls.sales2.ago[s][month]) for s in cls.m2.ids for month in cls.sales2.now.index]
        rows += [dict(stock=cls.m2.ids[0], month=pd.Timestamp("2018-03-01"), tech=True, revenue=5., last_year=5.), dict(stock="nobody", month=pd.Timestamp("2016-01-01"), tech=False, revenue=7., last_year=7.)]
        for p in (patch.object(q, "CACHE", Path(cls.folder2.name)), patch.object(r57, "outside", lambda key: cls.m2), patch.object(b43.fetch, "archive", lambda: pd.DataFrame(rows)),
                  patch.object(r57, "load", lambda who, key: cls.small2 if who == "others" else cls.small), patch.object(q, "LABEL", {FULL: 0})):
            p.start()
            cls.addClassCleanup(p.stop)
        cls.addClassCleanup(cls.folder2.cleanup)
        cls.addClassCleanup(q.marks.cache_clear)
        q.marks.cache_clear()
        assert q.prepare(FULL) == FULL


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes()).hexdigest(), "2f8793a83366f1808368273e5ab116debf5ad7aa87e7336cda822df9cf405886")

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for words in ("每次 200 種買進順序", "做 100,000 次", "都不到 5%", "至少七成五", "都沒有深過 1 點", "抱 40 個交易日", "1、5、20、40、60 個交易日", "來自前十檔", "打亂 1,000 次", "同一組數字五天各跑一次的平均"):
            self.assertIn(words, text)
        self.assertEqual((q.N, q.MANY, q.ROUNDS, q.FAKES, q.SURE, q.SHARE, q.DEEPER, q.HOLD, q.HOLDS, q.MOST), (200, 1000, 100_000, 1000, .05, 75, 1, 40, (1, 5, 20, 40, 60), 10))
        self.assertEqual((q.WAYS, q.DAYS), (dict(mon=0, tue=1, wed=2, thu=3, fri=4, daily=None), ("mon", "tue", "wed", "thu", "fri")))
        self.assertEqual(q.WHO, dict(Q="研究基準", E2="正式策略", others="非電子股"))
        table = [x for x in text.splitlines() if x.startswith("| ")]
        for gate in q.gates(*small_world())["gate"].unique():
            self.assertTrue(any(x.startswith(f"| {gate} |") for x in table), gate)

    def test_settings(self):
        z = q.settings()
        self.assertEqual((len(z), z.n.tolist()), (500, list(range(1, 501))))
        a = r60.settings()
        pd.testing.assert_frame_equal(z.reset_index(drop=True), a[a.kind == "small"].drop(columns="kind").reset_index(drop=True), check_dtype=False)


class MarketTest(Both):
    def test_revenue_outside(self):
        """Months labelled electronics and companies that are not looked at stay out; nothing below or at zero counts."""
        got = q.sales(self.m2)
        self.assertEqual((list(got.now), list(got.ago)), (list(self.m2.ids), list(self.m2.ids)))
        self.assertEqual((got.now.index[0], got.now.index[-1]), (self.sales2.now.index[0], self.sales2.now.index[-1]))
        for a, b in ((got.now, self.sales2.now), (got.ago, self.sales2.ago)):
            np.testing.assert_allclose(a.to_numpy(float), b.to_numpy(float))
        with patch.object(b43.fetch, "archive", lambda: pd.DataFrame([dict(stock=self.m2.ids[0], month=pd.Timestamp(f"2015-0{k}-01"), tech=False, revenue=v, last_year=1.) for k, v in ((1, 3.), (2, 0.), (4, -2.))])):
            self.assertEqual(q.sales(self.m2).now[self.m2.ids[0]].fillna(-1).tolist(), [3, -1, -1, -1])

    def test_marks_outside(self):
        """Their own marks, but the market rules are those of electronics."""
        a, want, inside = q.marks("others", FULL), r60.seen(self.m2, self.sales2), r60.marks(FULL)
        self.assertEqual(set(a), set(want))
        for k in want:
            np.testing.assert_array_equal(a[k], inside[k] if k.startswith(("above_", "bear_")) else want[k], k)
        self.assertFalse(np.array_equal(want["bear_60"], inside["bear_60"]))
        self.assertIs(q.marks("Q", FULL), inside)
        self.assertIs(q.marks("E2", FULL), inside)

    def test_six_ways_to_look(self):
        x = r60.NOW | dict(day=1, weeks=8, amount=10, market=40)
        for who, m in (("Q", self.m), ("E2", self.m), ("others", self.m2)):
            day = m.days[np.arange(m.t0, len(m.days) - 1)].weekday
            every = q.market(who, FULL, x, "daily")
            self.assertEqual(every.t.tolist(), list(range(m.t0, len(m.days) - 1)))
            for way, k in q.WAYS.items():
                z = q.market(who, FULL, x, way)
                on = np.ones(len(day), bool) if way == "daily" else day == k
                self.assertEqual(z.t.tolist(), every.t[on].tolist())
                for name in ("pool", "breakout", "revenue", "pattern", "tier"):
                    np.testing.assert_array_equal(getattr(z, name), np.asarray(getattr(every, name))[on])
                if who != "others" and way != "daily":
                    y = r60.market(who, FULL, x | dict(day=k))
                    for name in ("t", "pool", "breakout", "revenue", "pattern", "tier", "above", "bear"):
                        np.testing.assert_array_equal(np.asarray(getattr(z, name)), np.asarray(getattr(y, name)))
            self.assertGreater(q.wanted(every).sum(), 30)
        a, b = (q.market(w, FULL, x, "thu") for w in ("Q", "others"))
        self.assertTrue((a.above == b.above).all() and (a.bear == b.bear).all() and a.pool.shape == b.pool.shape and (a.breakout != b.breakout).any())
        self.assertTrue(np.array_equal(b.o, self.small2.o, equal_nan=True))

    def test_saturdays(self):
        """A Saturday on which the exchange opened belongs to no single weekday, but to every evening."""
        days, seen = pd.DatetimeIndex(["2017-02-17", "2017-02-18", "2017-02-20", "2017-02-23", "2017-02-24"]), {}
        with patch.object(r57, "load", lambda who, key: SimpleNamespace(days=days)), patch.object(q, "marks", lambda who, key: dict(t=np.arange(5))), patch.object(r60, "view", lambda m, a, x, on: on.tolist()):
            seen = {way: q.market("Q", FULL, r60.NOW, way) for way in q.WAYS}
        self.assertEqual(seen, dict(mon=[False, False, True, False, False], tue=[False] * 5, wed=[False] * 5, thu=[False, False, False, True, False], fri=[True, False, False, False, True], daily=[True] * 5))

    def test_what_is_wanted(self):
        z = q.market("E2", FULL, r60.NOW, "daily")
        got = q.wanted(z)
        for k in range(0, len(z.t), 7):
            for j in range(len(z.ids)):
                self.assertEqual(got[k, j], bool(z.above[z.t[k]] and z.breakout[k, j] and z.revenue[k, j] and self.small.core[j]))


class AccountTest(Both):
    def test_slots_in_use(self):
        """Two accounts of three slots over ten days: a stock of four days, one of a day and one that is still held for five."""
        log = [(np.array([7]), np.array([0]), np.array([2]), np.array([3]), np.array([.5])), (np.array([5, 10]), np.array([1, 0]), np.array([2, 0]), np.array([4, 5]), np.array([-.1, .2]))]
        self.assertAlmostEqual(q.in_use(log, 3, 2, 10), 100 * (4 + 1 + 5) / 60)

    def test_a_trial(self):
        """What is kept of some settings in all six ways, against accounts of their own."""
        rows = [dict(n=4) | r60.NOW | dict(slots=3, stop=10), dict(n=9) | r60.NOW | dict(trail=22, growth=10, weeks=8, slots=2)]
        with patch.object(q, "N", 7):
            for who in q.WHO:
                got, name, key, grown, gained, count = q.trial((who, FULL, rows))
                self.assertEqual((name, key, count, list(gained)), (who, FULL, 2, list(q.WAYS)))
                self.assertEqual(sorted(grown), sorted(itertools.product(q.WAYS, (4, 9))))
                for way in q.WAYS:
                    hand = np.zeros(len(self.m.ids))
                    for x in rows:
                        z, log = q.market(who, FULL, x, way), []
                        equity, bought = r52.accounts(z, 127, 7, slots=x["slots"], loss=x["stop"] / 100, fall=x["trail"] / 100, log=log)
                        mine = got[(got.way == way) & (got.n == x["n"])].set_index("segment")
                        pd.testing.assert_frame_equal(mine[["cagr", "mdd", "entries"]], r52.measure(z, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median())
                        pd.testing.assert_series_equal(grown[way, x["n"]], r52.quarters(z, equity), check_names=False)
                        each = [int((z.breakout[k] & z.revenue[k] & z.pattern[k]).sum()) for k in range(len(z.t)) if z.above[z.t[k]]]
                        self.assertEqual((set(mine.signals), set(mine.evenings), set(mine.account), set(mine.who)), ({sum(each)}, {sum(v > 0 for v in each)}, {FULL}, {who}))
                        used = sum((part[0] - part[3]).sum() for part in log)
                        np.testing.assert_allclose(mine.filled, 100 * used / (x["slots"] * 7 * (len(z.days) - z.t0)))
                        self.assertTrue((mine.filled > 5).all() and (mine.filled < 100).all())
                        for part in log:
                            for s, v in zip(part[2], part[4]):
                                hand[s] += 100 * v / x["slots"] / 7
                    np.testing.assert_allclose(gained[way], hand)
                self.assertGreater(got[got.way == "daily"].signals.min(), got[got.way == "thu"].signals.max())

    def test_known_results(self):
        """The accounts outside electronics against a file, and a changed mark or number is noticed."""
        z = q.market("others", FULL, r60.NOW, "thu")
        with patch.object(q, "MANY", 5):
            rows = r52.measure(z, *r60.played(z, r60.NOW, 5)).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index().assign(who="others", on=127)
            for shift in (0, .5):
                file = pd.concat([rows.assign(mdd=rows.mdd + shift), rows.assign(who="both", cagr=0), rows.assign(on=0, cagr=0)])
                with patch.object(r57, "read", lambda name: file):
                    self.assertEqual(q.again(FULL) | dict(gap=0), dict(account=FULL, marks=0, gap=0))
                    self.assertAlmostEqual(q.again(FULL)["gap"], shift)
            other = SimpleNamespace(**vars(self.small2) | dict(revenue=~self.small2.revenue))
            with patch.object(r57, "read", lambda name: rows), patch.object(r57, "load", lambda who, key: other if who == "others" else self.small):
                self.assertEqual(q.again(FULL)["marks"], self.small2.revenue.size)

    def test_the_same_day_as_round_60(self):
        z = q.settings()
        spans = list(SPAN)
        value = lambda who, n, p: n + 10 * spans.index(p) + 100 * (who == "E2")
        old = pd.DataFrame([dict(rule=w, n=n, segment=p, cagr=value(w, n, p), mdd=-n, entries=2 * n) for w in ("Q", "E2") for n in z.n for p in spans])
        new = pd.DataFrame([dict(who=w, way=way, n=n, segment=p, cagr=value(w, n, p) + 1000 * (way != q.DAYS[d]), mdd=-n, entries=2 * n) for w in q.WHO for way in q.WAYS for n, d in zip(z.n, z.day) for p in spans])
        with patch.object(q, "settings", lambda: z), patch.object(r60, "read", lambda name: old):
            with patch.object(q, "read", lambda name: new):
                self.assertEqual(q.same_day().to_dict("list"), dict(who=["E2", "Q"], runs=[2000, 2000], gap=[0, 0]))
            wrong = new.assign(entries=new.entries + 3 * ((new.who == "Q") & (new.n == 77)))
            with patch.object(q, "read", lambda name: wrong):
                self.assertEqual(q.same_day().gap.tolist(), [0, 3])


def table(years=4, seed=1):
    """Growth and evenings by year and weekday, drawn at random."""
    rng = np.random.default_rng(seed)
    count = rng.integers(3, 40, (years, 5)).astype(float)
    return rng.normal(10, 8, (years, 5)), rng.normal(1, 2, (years, 5)) * count, count


class AnswerTest(unittest.TestCase):
    def test_leads_against_every_combination(self):
        v, total, count = table()
        for c in range(5):
            self.assertAlmostEqual(q.lead(v, c), np.mean([row[c] - np.delete(row, c).mean() for row in v]))
            rest = np.delete(total, c, axis=1).sum() / np.delete(count, c, axis=1).sum()
            self.assertAlmostEqual(q.gap(total, count, c), total[:, c].sum() / count[:, c].sum() - rest)
        self.assertEqual(q.lead(v), q.lead(v, 3))
        self.assertEqual(q.gap(total, count), q.gap(total, count, 3))
        all_ = list(itertools.product(range(5), repeat=4))
        a = np.array([np.mean([row[c] - np.delete(row, c).mean() for row, c in zip(v, z)]) for z in all_])
        b = np.array([own.lead_of(total, count, z) for z in all_])
        rng = np.random.default_rng(3)
        for exact, luck in ((a, q.leads(v, rng)), (b, q.gaps(total, count, rng))):
            self.assertEqual(len(luck), 100_000)
            for x in np.quantile(exact, (.05, .3, .5, .8, .97)):
                self.assertAlmostEqual(q.chance(x, luck), (exact >= x - 1e-9).mean(), delta=.008)
            self.assertAlmostEqual(luck.min(), exact.min())
            self.assertAlmostEqual(luck.max(), exact.max())

    def test_the_best_of_five(self):
        """Two years: all 120 orders of the names in the second against the first."""
        v = table(2, seed=5)[0]
        one = (5 * v - v.sum(axis=1, keepdims=True)) / 4
        exact = np.array([(one[0] + one[1][list(z)]).max() / 2 for z in itertools.permutations(range(5))])
        luck = q.best_leads(v, np.random.default_rng(4), rounds=40_000)
        self.assertEqual(len(luck), 40_000)
        for x in np.quantile(exact, (.1, .5, .9)):
            self.assertAlmostEqual(q.chance(x, luck), (exact >= x - 1e-9).mean(), delta=.012)
        self.assertGreater(luck.mean(), q.leads(v, np.random.default_rng(4), 40_000).mean() + 1)

    def test_the_best_of_five_stock_by_stock(self):
        """The same for sums and counts of the evenings; turned round it is the worst of the five."""
        _, total, count = table(2, seed=5)
        orders = [list(z) for z in itertools.permutations(range(5))]
        def five(a, n):
            return [(sum(a[:, c]) / sum(n[:, c])) - (a.sum() - sum(a[:, c])) / (n.sum() - sum(n[:, c])) for c in range(5)]
        exact = [five(np.stack([total[0], total[1][z]]), np.stack([count[0], count[1][z]])) for z in orders]
        for sign, pick in ((1, max), (-1, min)):
            values = np.array([sign * pick(v) for v in exact])
            luck = q.best_gaps(sign * total, count, np.random.default_rng(4), rounds=40_000)
            self.assertEqual(len(luck), 40_000)
            for x in np.quantile(values, (.1, .5, .9)):
                self.assertAlmostEqual(q.chance(x, luck), (values >= x - 1e-9).mean(), delta=.012)

    def test_a_weekday_that_is_really_better(self):
        rng = np.random.default_rng(6)
        v = rng.normal(10, 3, (15, 5))
        luck = q.leads(v + 9 * (np.arange(5) == 3), rng)
        self.assertLess(q.chance(q.lead(v + 9 * (np.arange(5) == 3)), luck), .001)
        self.assertEqual(q.chance(5., np.array([4., 5., 5. - 1e-13, 6.])), .75)
        self.assertEqual(q.able(np.arange(100.), 0.), .05)
        self.assertAlmostEqual(q.able(np.arange(100.), 20.), .25)
        self.assertEqual(q.able(np.arange(100.), 200.), 1)

    def test_the_first_answer(self):
        for case, want in (((1, 1, .04, .049), "真的比較好"), ((1, 1, .05, .01), "看不出來"), ((1, 1, .01, .3), "看不出來"), ((1, -1, .01, .9), "看不出來"), ((1, -1, .01, .02), "看不出來"), ((-1, 1, .02, .01), "看不出來"), ((-1, -.1, .8, .7), "反而比較差"), ((0, 0, .5, .5), "看不出來")):
            self.assertEqual(q.first_answer(*case), want, case)

    def test_worlds_without_a_difference(self):
        """The names are dealt once a year and hold for both tests; the answers follow from the two chances."""
        v, total, count = table(15, seed=2)
        rng = np.random.default_rng(1)
        luck, lucks = q.leads(v, rng, 20_000), q.gaps(total, count, rng, 20_000)
        got = q.fake_answers(v, total, count, luck, lucks, np.random.default_rng(9), 400)
        deal = np.random.default_rng(9).integers(5, size=(400, 15))
        for k in (0, 7, 399):
            self.assertAlmostEqual(got.accounts[k], np.mean([v[y, c] - np.delete(v[y], c).mean() for y, c in enumerate(deal[k])]))
            self.assertAlmostEqual(got.stocks[k], own.lead_of(total, count, deal[k]))
            self.assertEqual((got.p_accounts[k], got.p_stocks[k]), (q.chance(got.accounts[k], luck), q.chance(got.stocks[k], lucks)))
        self.assertEqual(got.answer.tolist(), [q.first_answer(r.accounts, r.stocks, r.p_accounts, r.p_stocks) for r in got.itertuples()])
        self.assertAlmostEqual((got.p_accounts < .05).mean(), .05, delta=.035)
        self.assertAlmostEqual((got.p_stocks < .05).mean(), .05, delta=.035)
        same = q.fake_answers(v, v * 7, np.full(v.shape, 7.), luck, q.gaps(v * 7, np.full(v.shape, 7.), rng, 20_000), np.random.default_rng(9), 400)
        np.testing.assert_allclose(same.accounts, same.stocks)                                      # the same numbers in both tests: the same names
        self.assertAlmostEqual((same.answer == "真的比較好").mean(), .05, delta=.035)

    def test_exact_chance_of_the_audit(self):
        v = table(6, seed=8)[0]
        every = np.array([np.mean([v[y][c] - np.delete(v[y], c).mean() for y, c in enumerate(z)]) for z in itertools.product(range(5), repeat=6)])
        for x in np.quantile(every, (.1, .6, .95)):
            self.assertAlmostEqual(own.exact(v.tolist(), x), (every >= x - 1e-10).mean(), 10)
        self.assertAlmostEqual(own.ahead(v.tolist(), 3), q.lead(v))


class StockTest(Both):
    def by_hand(self, m, z, k, j, hold):
        """Percent from the next open to the first open `hold` days later at which the stock can be sold."""
        i = int(z.t[k]) + 1
        d = i + hold
        while d < len(m.days) and not z.sell[d, j]:
            d += 1
        return 100 * ((z.o[d, j] if d < len(m.days) else z.close[-1, j]) / z.o[i, j] - 1)

    def test_after_every_evening(self):
        for who, m in (("Q", self.m), ("others", self.m2)):
            got, z = q.looks((who, FULL)), q.market(who, FULL, r60.NOW, "daily")
            self.assertEqual((set(got.hold), set(got.who), set(got.account)), ({1, 5, 20, 40, 60}, {who}, {FULL}))
            self.assertTrue((got.weekday == got.day.dt.weekday).all())
            self.assertGreater(len(got), 100)
            row = got.set_index(["day", "hold"])
            seen = 0
            for k in range(0, len(z.t), 5):
                day = m.days[z.t[k]]
                on = np.flatnonzero(z.breakout[k] & z.revenue[k] & z.pattern[k]) if z.above[z.t[k]] else []
                for hold in q.HOLDS:
                    if len(on) and z.t[k] + 1 + hold < len(m.days):
                        r = row.loc[(day, hold)]
                        pool = np.mean([self.by_hand(m, z, k, j, hold) for j in np.flatnonzero(z.pool[k])])
                        self.assertEqual(r.stocks, len(on))
                        self.assertAlmostEqual(r["pool"], pool)
                        self.assertAlmostEqual(r.gap, np.mean([self.by_hand(m, z, k, j, hold) for j in on]) - pool)
                        seen += 1
                    else:
                        self.assertNotIn((day, hold), row.index)
            self.assertGreater(seen, 40)

    def test_waiting_for_thursday(self):
        for who, m in (("E2", self.m), ("others", self.m2)):
            got, z, want = q.waited((who, FULL)), q.market(who, FULL, r60.NOW, "daily"), []
            on = z.breakout & z.revenue & z.pattern & z.above[z.t][:, None]
            at = {m.days[i]: k for k, i in enumerate(z.t)}
            for monday in sorted({d - pd.Timedelta(days=d.weekday()) for d in at}):
                k = at.get(monday + pd.Timedelta(days=3))
                early = [at[monday + pd.Timedelta(days=n)] for n in range(3) if monday + pd.Timedelta(days=n) in at]
                if k is None or z.t[k] + 41 >= len(m.days):
                    continue
                for j in range(len(m.ids)):
                    first = [f for f in early if on[f, j]]
                    if first:
                        f, back = first[0], lambda e, s: self.by_hand(m, z, e, s, 40)
                        mean = lambda e: np.mean([back(e, s) for s in np.flatnonzero(z.pool[e])])
                        both = [z.o[z.t[k] + 1, s] / z.o[z.t[f] + 1, s] for s in np.flatnonzero(z.pool[f] & z.pool[k])]
                        want.append((m.days[z.t[f]], m.ids[j], on[k, j], back(f, j) - mean(f), back(k, j) - mean(k) if on[k, j] else NAN, 100 * (z.o[z.t[k] + 1, j] / z.o[z.t[f] + 1, j] - np.mean(both))))
            want = pd.DataFrame(want, columns=["day", "stock", "still", "early", "late", "moved"])
            self.assertGreater(len(want), 12)
            self.assertEqual(set(want.still), {True, False})
            a, b = (x.sort_values(["day", "stock"]).reset_index(drop=True)[list(want)] for x in (got, want))
            pd.testing.assert_frame_equal(a, b, check_dtype=False)

    def test_worth_waiting(self):
        rng = np.random.default_rng(2)
        w = pd.DataFrame(dict(who=np.repeat(["Q", "others"], 300), day=np.tile(pd.date_range("2015-01-05", periods=300, freq="5D"), 2), still=rng.random(600) < .6, early=rng.normal(size=600), late=rng.normal(2, 1, 600), moved=rng.normal(1, 1, 600)))
        w.loc[~w.still, "late"], w.loc[5, "moved"] = NAN, NAN
        got = q.worth(w).set_index(["who", "group", "what"])
        self.assertEqual(sorted(got.index), sorted((who, *k) for who in ("Q", "others") for k in (("still", "early"), ("still", "late"), ("still", "moved"), ("gone", "early"), ("gone", "moved"), ("all", "early"))))
        for who, group, what in got.index:
            x = w[(w.who == who) & ((group == "all") | (w.still == (group == "still")))].dropna(subset=[what])
            part = (x[what] - x[what].mean()).groupby(x.day.dt.to_period("Q")).sum()
            half = own.critical(len(part) - 1, .01) * np.sqrt((part ** 2).sum() * len(part) / (len(part) - 1)) / len(x)
            r = got.loc[(who, group, what)]
            np.testing.assert_allclose([r.trades, r.value, r.low, r.high], [len(x), x[what].mean(), x[what].mean() - half, x[what].mean() + half], rtol=1e-6)

    def test_tables_by_weekday(self):
        x = pd.DataFrame([dict(who="Q", day=pd.Timestamp(d), hold=h, stocks=n, gap=g, pool=p) for d, h, n, g, p in (("2015-01-05", 40, 2, 1., 4.), ("2015-01-12", 40, 1, 3., 2.), ("2015-01-08", 40, 5, -2., 0.), ("2016-01-07", 40, 1, 6., 1.), ("2016-01-07", 5, 1, 9., 1.), ("2016-01-30", 40, 1, 50., 0.))])
        x["weekday"] = x.day.dt.weekday
        total, count = q.tables_of(x, 40)
        np.testing.assert_array_equal(total, [[4, 0, 0, -2, 0], [0, 0, 0, 6, 0]])
        np.testing.assert_array_equal(count, [[2, 0, 0, 1, 0], [0, 0, 0, 1, 0]])
        got = q.by_weekday(x).set_index(["who", "hold", "weekday"])
        self.assertEqual(sorted(got.index), [("Q", 5, 3), ("Q", 40, 0), ("Q", 40, 3)])
        self.assertEqual(got.loc[("Q", 40, 0)].tolist(), [2, 3, 2, 3])
        self.assertEqual(got.loc[("Q", 40, 3)].tolist(), [2, 6, 2, .5])


def small_world(better=.8, gain=2., deep=0., other=1., yearly=(3., 2., 4., 1., 2., 3., 2., 1., 2., 3., -1., 2., 1., 2., 1.)):
    """Differences by setting and yearly growth in which every evening is better by known amounts."""
    n = 100
    sign = np.where(np.arange(n) < better * n, 1, -1)
    a = pd.DataFrame([dict(who=w, n=k, segment=p, cagr=(gain if w != "others" else other) * (sign[k] if p == FULL else 1), mdd=deep, entries=5) for w in q.WHO for k in range(n) for p in SPAN])
    y = pd.concat([pd.DataFrame(dict(zip(q.DAYS, ([10., 12, 8, 14, 11],) * 5)) | dict(daily=11.)).head(0)] + [pd.DataFrame([dict(zip(q.DAYS, (10., 12, 8, 14, 11))) | dict(year=str(2012 + k), daily=11 + v, who=w) for k, v in enumerate(yearly)]) for w in q.WHO])
    return a, y


class SecondTest(unittest.TestCase):
    def test_against_the_average_of_the_five(self):
        rng = np.random.default_rng(3)
        d = pd.DataFrame([dict(who=w, way=way, n=n, segment=p, cagr=rng.normal(), mdd=rng.normal(), entries=rng.normal()) for w in q.WHO for way in q.WAYS for n in (3, 8) for p in SPAN])
        got = q.against(d).set_index(["who", "n", "segment"])
        self.assertEqual(len(got), 3 * 2 * 4)
        for key, r in got.iterrows():
            x = d[(d.who == key[0]) & (d.n == key[1]) & (d.segment == key[2])].set_index("way")
            for k in ("cagr", "mdd", "entries"):
                self.assertAlmostEqual(r[k], x[k]["daily"] - sum(x[k][w] for w in q.DAYS) / 5)
                self.assertAlmostEqual(q.against(d, ["thu"]).set_index(["who", "n", "segment"])[k][key], x[k]["daily"] - x[k]["thu"])
        a = pd.DataFrame([dict(who=w, n=n, segment=p, cagr=v + (w == "Q"), mdd=-v, entries=2 * v) for w in q.WHO for p in SPAN for n, v in enumerate((-3., -.5, 0., 2.))])
        m = q.middles(a).set_index(["who", "segment"])
        self.assertEqual(len(m), 12)
        self.assertEqual((m.loc[("Q", FULL)].tolist(), m.loc[("E2", "2012-16")].tolist()), ([.75, .25, -.5, 75], [-.25, .25, -.5, 25]))

    def test_signs(self):
        v = np.random.default_rng(4).normal(.5, 1, 9)
        exact = np.mean([sum(s * x for s, x in zip(z, v)) >= sum(v) - 1e-9 for z in itertools.product((1, -1), repeat=9)])
        self.assertAlmostEqual(q.flipped(v), exact)
        self.assertEqual(q.flipped([1., 1, 1, 1]), 1 / 16)
        self.assertEqual(q.flipped([0., 0]), 1)
        self.assertGreater(q.flipped([-1., -2, 1]), .5)

    def test_every_gate(self):
        """Each condition fails by itself just beyond its line and holds on it."""
        a, y = small_world()
        got = q.gates(a, y)
        self.assertEqual(got.who.tolist(), ["Q"] * 5 + ["E2"] * 5)
        self.assertTrue(got.passed.all())
        self.assertEqual(got.value[:3].tolist(), [80, 2, 0])
        self.assertAlmostEqual(got.value[3], 100 * q.flipped(y[y.who == "Q"].daily - 11))
        self.assertEqual(got.value[4], 1)
        def failed(**k):
            g = q.gates(*small_world(**k))
            return sorted(set(g.gate[~g.passed]))
        self.assertEqual(failed(better=.75), [])
        self.assertEqual(failed(better=.74), ["大多數數字都賺更多"])
        self.assertEqual(failed(gain=0.), ["三個時期都沒有少賺", "大多數數字都賺更多"][1:])               # nothing lost, but nobody is better
        self.assertEqual(failed(gain=-.01), sorted(["大多數數字都賺更多", "三個時期都沒有少賺"]))
        self.assertEqual(failed(deep=-1.), [])
        self.assertEqual(failed(deep=-1.01), ["回檔沒有變深"])
        self.assertEqual(failed(other=0.), ["換一群股票也有用"])
        self.assertEqual(failed(yearly=(3., -2, 4, -4, 2, -3, 2, -1, 2, 3, -1, -2, 1, 2, 1)), ["不是碰巧"])
        self.assertEqual(failed(yearly=(1.,) * 4 + (0.,) * 11), ["不是碰巧"])                         # one in sixteen
        self.assertEqual(failed(yearly=(1.,) * 5 + (0.,) * 10), [])                                  # one in thirty-two

    def test_one_period_is_enough_to_fail(self):
        a, y = small_world()
        a.loc[(a.who == "Q") & (a.segment == "2017-23"), "cagr"] = -.5
        a.loc[(a.who == "others") & (a.segment == "2012-16"), "cagr"] = -.2
        a.loc[(a.who == "E2") & (a.segment == "2024-26"), "mdd"] = -3
        y.loc[y.who == "E2", "daily"] = 11 + np.where(np.arange(15) % 2, 1, -1)
        g = q.gates(a, y).set_index(["who", "gate"])
        self.assertEqual({k for k, ok in g.passed.items() if not ok}, {("Q", "三個時期都沒有少賺"), ("Q", "換一群股票也有用"), ("E2", "換一群股票也有用"), ("E2", "回檔沒有變深"), ("E2", "不是碰巧")})
        self.assertEqual((g.value["Q", "三個時期都沒有少賺"], g.value["E2", "回檔沒有變深"], g.value["E2", "換一群股票也有用"]), (-.5, -3, -.2))
        a.loc[(a.who == "others") & (a.segment != "2012-16"), "cagr"] = -9                          # the other two periods outside electronics do not count
        a.loc[(a.who == "others") & a.segment.isin(["2012-16", FULL]), "cagr"] = .1
        self.assertTrue(q.gates(a, y).set_index(["who", "gate"]).passed["E2", "換一群股票也有用"])

    def test_decision(self):
        self.assertEqual([q.decision(a, b) for a in ("真的比較好", "看不出來", "反而比較差") for b in (True, False)], ["維持週四", "維持週四", "改成每天看", "不改，看哪天都可以", "改成每天看", "不改，看哪天都可以"])


class SummaryTest(unittest.TestCase):
    def results(self):
        rng = np.random.default_rng(5)
        return pd.DataFrame([dict(who=w, way=way, n=n, account="2012-16" if p == "2012-16" else FULL, segment=p, cagr=rng.normal(15, 6), mdd=rng.normal(-30, 5), entries=rng.integers(50, 90), signals=n * 10 + len(way) + 100 * (p == "2012-16"), evenings=n, filled=50. + n)
                             for w in q.WHO for way in q.WAYS for n in range(20) for p in SPAN])

    def test_the_middle_of_every_way(self):
        d, etf = self.results(), pd.DataFrame(dict(cagr=[14., 16, 15, 13], mdd=[-30.] * 4), index=list(SPAN))
        got = q.by_way(d, etf).set_index(["who", "way", "segment"])
        self.assertEqual(len(got), 3 * 7 * 4)
        for (who, way, p), r in got.iterrows():
            x = d[(d.who == who) & (d.segment == p) & (d.way.isin(q.DAYS) if way == "week" else d.way == way)]
            self.assertEqual(len(x), 100 if way == "week" else 20)
            np.testing.assert_allclose(r[["cagr", "mdd", "entries", "low", "high", "ahead", "calmer"]].astype(float), [x.cagr.median(), x.mdd.median(), x.entries.median(), x.cagr.quantile(.05), x.cagr.quantile(.95), 100 * np.mean(x.cagr > etf.cagr[p]), 100 * np.mean(x.mdd > -30)])

    def test_chances(self):
        got = q.chances(self.results()).set_index(["who", "way", "account"])
        self.assertEqual(len(got), 3 * 6 * 2)
        self.assertEqual(got.loc[("Q", "thu", FULL)].tolist(), [95 + 3, 9.5, 59.5])
        self.assertEqual(got.loc[("E2", "daily", "2012-16")].tolist(), [195 + 5, 9.5, 59.5])

    def test_growth_by_year(self):
        rng, index = np.random.default_rng(6), [f"{y}Q{k}" for y in (2012, 2013) for k in range(1, 5)]
        with tempfile.TemporaryDirectory() as d, patch.object(q, "CACHE", Path(d)), patch.object(q, "LABEL", {"a": 0, "b": 0}):
            g = {}
            for who in q.WHO:
                for k, shift in (("a", 0), ("b", 5)):
                    g[who, k] = pd.DataFrame(rng.normal(.02, .1, (8, 18)), [f"{int(i[:4]) + shift}{i[4:]}" for i in index], pd.MultiIndex.from_product([q.WAYS, (1, 2, 3)]))
                    g[who, k].to_pickle(Path(d) / f"quarters_{who}_{k}.pkl")
            got = q.yearly()
        self.assertEqual((got.who.value_counts().to_dict(), got[got.who == "Q"].year.tolist()), (dict(Q=4, E2=4, others=4), ["2012", "2013", "2017", "2018"]))
        r = got[(got.who == "E2") & (got.year == "2018")].iloc[0]
        for way in q.WAYS:
            self.assertAlmostEqual(r[way], 100 * np.mean([sum(g["E2", "b"][way, n][f"2018Q{k}"] for k in range(1, 5)) for n in (1, 2, 3)]))

    def test_the_largest_stocks(self):
        with tempfile.TemporaryDirectory() as d, patch.object(q, "CACHE", Path(d)), patch.object(q, "LABEL", {"a": 0, "b": 0}), patch.object(r57, "load", lambda who, key: SimpleNamespace(ids=["1", "2", "3"], names=np.array(["old", "two", "three"] if key == "a" else ["new", "two", "three"]))):
            for who in ("Q", "E2"):
                for k in "ab":
                    pd.DataFrame([[1., 1, 1, 5, 1, 7], [0, 0, 4, 1, 0, 7], [0, 0, 0, 0, 0, 7]], ["1", "2", "3"], list(q.WAYS)).to_pickle(Path(d) / f"stocks_{who}_{k}.pkl")
            got = q.largest()
        self.assertEqual(got.to_numpy().tolist(), [[w, *r] for w in ("Q", "E2") for r in (["1", "new", 10, 2, 8], ["2", "two", 2, 2, 0])])

    def test_the_whole_first_question(self):
        """A weekday that is better outside electronics is found; electronics only lends the size of the lead that the test should see."""
        rng = np.random.default_rng(7)
        y = pd.concat([pd.DataFrame(rng.normal(10, 4, (15, 6)) + np.array([0, 0, 0, 12 if who == "others" else 1, 0, 0]), columns=list(q.WAYS)).assign(year=[str(k) for k in range(2012, 2027)], who=who) for who in q.WHO])
        days = pd.bdate_range("2012-01-02", "2026-12-18")
        x = pd.concat([pd.DataFrame(dict(who=who, day=days, weekday=days.weekday, hold=40, stocks=1, gap=rng.normal(0, 5, len(days)) + (2 * (days.weekday == 3) if who == "others" else 0), pool=0.)) for who in q.WHO])
        t, (v, total, count, luck, lucks) = q.first_question(y, x)
        t = t.set_index("who")
        self.assertEqual((t.answer.others, t.best.others, t.best_stock.others), ("真的比較好", "thu", "thu"))
        self.assertAlmostEqual(t.accounts.others, q.lead(y[y.who == "others"][list(q.DAYS)]))
        self.assertAlmostEqual(t.stocks.others, x[(x.who == "others") & (x.weekday == 3)].gap.mean() - x[(x.who == "others") & (x.weekday != 3)].gap.mean())
        np.testing.assert_allclose(t.loc["others", ["low_accounts", "high_accounts", "low_stocks", "high_stocks"]].astype(float), [*np.quantile(luck, (.05, .95)), *np.quantile(lucks, (.05, .95))])
        self.assertAlmostEqual(t.able_accounts.others, q.able(luck, t.accounts.Q))
        self.assertAlmostEqual(t.able_stocks.others, q.able(lucks, t.stocks.Q))
        self.assertTrue(t.able_accounts[["Q", "E2"]].isna().all() and (t.answer[["Q", "E2"]] == "").all())
        self.assertGreater(t.p_best.others, t.p_accounts.others - 1e-9)
        self.assertTrue(t.p_best.others < .001 and t.p_best.E2 > .02)
        np.testing.assert_array_equal(v, y[y.who == "others"][list(q.DAYS)])
        self.assertEqual(count.sum(), len(days))
        flat, _ = q.first_question(y.assign(thu=y.tue), x)
        self.assertEqual(flat.set_index("who").answer.others, "看不出來")

    def test_every_weekday(self):
        """Mondays are made worse in one group: that shows in all three looks, and in the chance of the worst day, not of the best."""
        rng = np.random.default_rng(8)
        y = pd.concat([pd.DataFrame(rng.normal(10, 4, (15, 6)) - np.array([9 * (who == "E2"), 0, 0, 0, 0, 0]), columns=list(q.WAYS)).assign(year=[str(k) for k in range(2012, 2027)], who=who) for who in q.WHO])
        days = pd.bdate_range("2012-01-02", "2026-12-18")
        x = pd.concat([pd.DataFrame(dict(who=who, day=days, weekday=days.weekday, hold=hold, stocks=1, gap=rng.normal(0, 5, len(days)) - (3 * (days.weekday == 0) if who == "E2" else 0), pool=0.)) for who in q.WHO for hold in (1, 5, 40)])
        with patch.object(q, "ROUNDS", 20_000), patch.object(q.best_leads, "__defaults__", (20_000, 10_000)), patch.object(q.best_gaps, "__defaults__", (20_000, 10_000)):
            t = q.every_weekday(y, x).set_index(["who", "what"])
        self.assertEqual(list(t.index), [(w, k) for w in q.WHO for k in ("accounts", "after 1", "after 40")])
        for (who, what), r in t.iterrows():
            if what == "accounts":
                v = y[y.who == who]
                want = [(v[d] - v[[c for c in q.DAYS if c != d]].mean(axis=1)).mean() for d in q.DAYS]
            else:
                v = x[(x.who == who) & (x.hold == int(what.split()[1]))]
                want = [v[v.weekday == k].gap.mean() - v[v.weekday != k].gap.mean() for k in range(5)]
            np.testing.assert_allclose(r[list(q.DAYS)].astype(float), want)
            self.assertTrue(r.p_worst < .001 if who == "E2" else r.p_worst > .01, (who, what))
        self.assertTrue((t.p_best["E2"] > 5 * t.p_worst["E2"]).all())

    def test_the_chance_of_the_best_and_of_the_worst_day(self):
        """One weekday of every year stands far out, so luck makes a good best day more easily than an equally bad worst one: both chances against plain loops."""
        rng = np.random.default_rng(36)
        v = rng.normal(0, 1, (15, 5)) + 30 * (np.arange(5) == rng.integers(5, size=(15, 1)))
        y = pd.DataFrame(v, columns=list(q.DAYS)).assign(year=[str(k) for k in range(2012, 2027)])
        days = pd.bdate_range("2012-01-02", "2026-12-18")
        x = pd.concat([pd.DataFrame(dict(day=days, weekday=days.weekday, hold=hold, stocks=1, gap=v[days.year - 2012, days.weekday] + rng.normal(0, 1, len(days)), pool=0.)) for hold in (1, 40)])
        with patch.object(q, "WHO", dict(Q="")), patch.object(q.best_leads, "__defaults__", (20_000, 10_000)), patch.object(q.best_gaps, "__defaults__", (20_000, 10_000)):
            t = q.every_weekday(y.assign(who="Q"), x.assign(who="Q")).set_index("what")
        for what in t.index:
            if what == "accounts":
                total, count = v, np.ones(v.shape)
            else:
                g = x[x.hold == int(what.split()[1])]
                g = g.groupby([g.day.dt.year, "weekday"]).gap
                total, count = g.sum().unstack().to_numpy(), g.count().unstack().to_numpy()
            def five(order):
                a, n = (np.array([row[o] for row, o in zip(m, order)]).sum(axis=0) for m in (total, count))
                return a / n - (a.sum() - a) / (n.sum() - n)
            real, luck = five([np.arange(5)] * 15), np.array([five([rng.permutation(5) for _ in range(15)]) for _ in range(3000)])
            best, worst = (luck.max(axis=1) >= real.max() - 1e-9).mean(), (luck.min(axis=1) <= real.min() + 1e-9).mean()
            np.testing.assert_allclose([t.p_best[what], t.p_worst[what]], [best, worst], atol=.04)
            self.assertGreater((luck.max(axis=1) >= -real.min()).mean() - worst, .08)                     # the other end would give another chance

    def test_his_days(self):
        s = pd.DataFrame([("2026-12-14", "1", "buy"), ("2026-12-14", "2", "add"), ("2026-12-14", "2", "buy"), ("2026-12-17", "1", "buy"), ("2026-12-18", "1", "out"), ("2026-12-18", "3", "half")], columns=["day", "stock", "act"])
        with tempfile.TemporaryDirectory() as d, patch.object(q, "OUT", Path(d) / "lin_round61"):
            (Path(d) / "lin_round49").mkdir()
            s.to_csv(Path(d) / "lin_round49" / "slips.csv", index=False)
            got = q.his_days()
        self.assertEqual((got.slips.tolist(), got.days.tolist()), ([2, 0, 0, 1, 0], [1, 0, 0, 1, 0]))


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 12

    def test_what_every_way_earned(self):
        """Eighteen columns on one scale, Thursday in dark, 0050 as a line at its own height; other stretches and the five days together stay out."""
        value = {(who, way): 10. + 3 * i + k for i, who in enumerate(q.WHO) for k, way in enumerate(q.WAYS)}
        b = pd.DataFrame([dict(who=w, way=way, segment=p, cagr=v + 50 * (p != FULL)) for (w, way), v in value.items() for p in SPAN] + [dict(who=w, way="week", segment=p, cagr=99.) for w in q.WHO for p in SPAN])
        text = h.ways(b, 20.)
        bars = re.findall(r'<b( class=now)? style="height:([\d.]+)%" title="([^"]+)"><span>([\d.]+)</span></b>', text)
        self.assertEqual([(x[1], x[3]) for x in bars], [(f"{100 * v / (1.12 * 21):.1f}", f"{v:.1f}") for v in value.values()])
        self.assertEqual([k for k, x in enumerate(bars) if x[0]], [3, 9, 15])
        self.assertEqual((bars[0][2], bars[11][2]), ("研究基準，週一：每年 10.0%，0050 是 20.0%", "正式策略，每天看：每年 18.0%，0050 是 20.0%"))
        self.assertEqual(re.findall(r'<u style="bottom:([\d.]+)%">', text), ["85.0"] * 3)
        self.assertEqual(re.findall(r"<h4>([^<]+)</h4>", text), list(q.WHO.values()))
        self.assertEqual(re.sub(r"<[^>]+>", " ", re.findall(r'<div class="under">(.*?)</div>', text)[0]).split(), ["一", "二", "三", "四", "五", "每天看"])
        self.assertIn('style="bottom:89.3%"', h.ways(b, 60.))                                       # a high line still fits

    def test_lead_and_luck(self):
        """A dot for the lead of Thursday, a band for luck; only a dot beyond the band is filled."""
        f = pd.DataFrame(dict(who=list(q.WHO), accounts=[8., 2., -1.], p_accounts=[.004, .2, .7], low_accounts=[-4., -3., -2.], high_accounts=[4., 3., 2.], stocks=[.3, -.2, .9], p_stocks=[.3, .6, .01], low_stocks=[-.6, -.5, -.7], high_stocks=[.6, .5, .7])).set_index("who")
        text = h.luck(f)
        dots = re.findall(r'<s style="left:([\d.]+)%;width:calc\(([\d.]+)% - ([\d.]+)%\)"></s><em( class=no)? style="left:([\d.]+)%"></em></i><b>([^<]+)</b>', text)
        self.assertEqual([(d[3], d[5]) for d in dots], [("", "+8.0"), (" class=no", "+2.0"), (" class=no", "−1.0"), (" class=no", "+0.3"), (" class=no", "−0.2"), ("", "+0.9")])
        self.assertTrue(all(d[0] == d[2] and abs(float(d[0]) + float(d[1]) - 100) < .11 for d in dots))                 # the bands are symmetric here
        scale = [(float(d[4]) - 50) / v for d, v in zip(dots, (8, 2, -1, .3, -.2, .9))]
        np.testing.assert_allclose(scale[:3], scale[0], rtol=.02)                                   # one scale in each half, zero in the middle
        np.testing.assert_allclose(scale[3:], scale[5], rtol=.02)
        self.assertTrue(all(0 < float(v) < 100 for d in dots for v in (d[0], d[1], d[4])))
        self.assertIn('title="研究基準：每年多 +8.00 點，靠運氣有 0.4% 的機會做到；十次有九次落在 −4.00 到 4.00"', text)
        ticks = [re.findall(r'<small style="left:([\d.]+)%">([^<]+)</small>', x) for x in re.findall(r'<div class="row head">(.*?)</div>', text)]
        self.assertEqual([[v for _, v in x] for x in ticks], [["−8", "−6", "−4", "−2", "0", "+2", "+4", "+6", "+8"], ["−1.00", "−0.75", "−0.50", "−0.25", "0", "+0.25", "+0.50", "+0.75", "+1.00"]])
        self.assertEqual(dict(map(reversed, ticks[0]))["+8"], dots[0][4])


    def test_conditions_in_words(self):
        found = dict(zip(("大多數數字都賺更多", "三個時期都沒有少賺", "回檔沒有變深", "不是碰巧", "換一群股票也有用"), ((67.8, -1.04), (-.98, 5.), (-2.1, -.4), (36.7, .21), (3.2, .8))))
        g = pd.DataFrame([dict(who=w, gate=k, value=v[i], passed=(w == "E2") != (k == "換一群股票也有用")) for i, w in enumerate(("Q", "E2")) for k, v in found.items()])
        g.loc[(g.who == "E2") & (g.gate == "大多數數字都賺更多"), "value"] = 99.6
        self.assertEqual(h.gate_rows(g), [["至少 75% 的組數賺更多，2017–26", "68%，沒過", "100%，過"], ["三個時期都沒有少賺", "最差的每年少 1.0 點，沒過", "最差的每年多 5.0 點，過"], ["最大回檔沒有深過 1 點", "深 2.1 點，沒過", "深 0.4 點，過"],
                                          ["靠運氣的機會不到 5%", "37%，沒過", "0.2%，過"], ["換成非電子股也多賺", "每年至少多 3.2 點，過", "每年至少多 0.8 點，沒過"]])
        self.assertEqual([h.odds(v) for v in (.0034, .0149, .0996, .1, .184, .926)], ["0.3%", "1.5%", "10.0%", "10%", "18%", "93%"])

    def test_words_follow_the_numbers(self):
        """The most important sentences, worked out once more from every setting, year and evening."""
        text, d, y, x, c = self.text(), q.read("results"), q.read("years"), q.read("looks", parse_dates=["day"]), q.read("largest")
        etf, five, rest = r52.read("etf").set_index("segment").etf[FULL], list(q.DAYS), [k for k in q.DAYS if k != "thu"]
        wide = {(k, p): d[d.segment == p].pivot(index=["who", "n"], columns="way", values=k) for k in ("cagr", "mdd", "entries") for p in SPAN}
        full, plus = wide["cagr", FULL], lambda v: f"{v:+.1f}".replace("-", "−")
        ahead = {w: np.mean([r.thu - (r.mon + r.tue + r.wed + r.fri) / 4 for r in y[y.who == w].itertuples()]) for w in q.WHO}
        luck = {w: own.exact(y[y.who == w][five].to_numpy().tolist(), ahead[w]) for w in q.WHO}
        self.assertIn(f"非電子股週四每年只比其他四天多 {ahead['others']:.1f} 點，靠運氣有 {100 * luck['others']:.0f}% 的機會做到。電子股多 {ahead['Q']:.1f} 和 {ahead['E2']:.1f} 點", text)
        late = x[(x.hold == 40) & (x.weekday < 5)]
        for w, name in dict(Q="研究基準", E2="正式策略", others="非電子股（用來判定）").items():
            v = late[late.who == w]
            gap = v[v.weekday == 3].gap.mean() - v[v.weekday != 3].gap.mean()
            row = re.search(rf"\| {name} \| \{plus(ahead[w])} 點 \| ([\d.]+)% \| \{plus(gap)} 點 \| \d\d% \|", text)
            self.assertAlmostEqual(float(row[1]), 100 * luck[w], delta=.6 if luck[w] > .1 else .11)          # drawn in the program, counted out here
        differ = {(k, p): v.daily - v[five].mean(axis=1) for (k, p), v in wide.items()}
        straight = {k: (wide[k, FULL].daily - wide[k, FULL].thu)[["Q", "E2"]] for k in ("cagr", "mdd")}
        deepest = {w: -min(differ["mdd", p][w].median() for p in q.SPANS) for w in ("Q", "E2")}
        self.assertIn(f"正式策略過四關，但最大回檔多跌 {deepest['E2']:.1f} 點，超過事前訂的 1 點", text)
        self.assertIn(f"每年只多 {straight['cagr']['E2'].median():.1f} 點，最大回檔卻深 {-straight['mdd']['E2'].median():.1f} 點", text)
        self.assertIn(f"每天看有 {100 * (straight['cagr']['E2'] > 0).mean():.0f}% 的組數比週四好", text)
        self.assertIn(f"| 至少 75% 的組數賺更多，2017–26 | {100 * (differ['cagr', FULL]['Q'] > 0).mean():.0f}%，沒過 | {100 * (differ['cagr', FULL]['E2'] > 0).mean():.0f}%，過 |", text)
        self.assertIn(f"| 最大回檔沒有深過 1 點 | 深 {deepest['Q']:.1f} 點，沒過 | 深 {deepest['E2']:.1f} 點，沒過 |", text)
        more = np.median(wide["entries", FULL].daily["Q"]) / np.median(wide["entries", FULL].thu["Q"])
        self.assertIn(f"每天看多買了 {100 * more - 100:.0f}%，每年卻比現在的週四少 {-straight['cagr']['Q'].median():.1f} 點", text)
        together = {w: np.median(full.loc[w][five].to_numpy()) for w in q.WHO}
        self.assertIn(f"研究基準每年 {together['Q']:.1f}%，正式策略 {together['E2']:.1f}%，0050 含息 {etf:.1f}%", text)
        self.assertIn(f"正式策略每年大約 {together['E2']:.0f}%，不是上一輪說的 23%", text)
        for w, name in q.WHO.items():
            three = [full.loc[w].thu.to_numpy(), full.loc[w][five].to_numpy(), full.loc[w].daily.to_numpy()]
            self.assertIn(f"| {name}，每年報酬 | " + " | ".join(f"{np.median(v):.1f}%" for v in three) + " |", text)
            self.assertIn(f"| {name}，贏過 0050 的組數 | " + " | ".join(f"{100 * np.mean(v > etf):.0f}%" for v in three) + " |", text)
        kept = [c[c.who == w].extra for w in ("Q", "E2")]
        self.assertIn("拿掉差最多的十檔，只剩 {:.0f}%（研究基準）和 {:.0f}%（正式策略）".format(*[100 * v.sort_values()[:-10].sum() / v.sum() for v in kept]), text)
        start = x[(x.hold == 1) & (x.weekday < 5)]
        first = {(w, k): v[v.weekday == k].gap.mean() - v[v.weekday != k].gap.mean() for w, v in start.groupby("who") for k in (0, 3)}
        self.assertIn(f"第一天比其他天多漲 {first['Q', 3]:.1f} 和 {first['E2', 3]:.1f} 點", text)
        self.assertIn(f"第一天就比其他天少漲 {min(-first[w, 0] for w in q.WHO):.1f} 到 {max(-first[w, 0] for w in q.WHO):.1f} 點", text)

    def test_waiting_in_words(self):
        """Stocks that qualify early, once more from the single stocks."""
        text, w = self.text(), q.read("waited")
        plus = lambda v: f"{v:+.1f}".replace("-", "−")
        a = {k: v for k, v in w.groupby("who")}
        stay, gone = a["Q"][a["Q"].still], a["Q"][~a["Q"].still]
        share = 100 * len(stay) / len(a["Q"])
        for line in (f"| 到週四還合格 | {share:.0f}% | {plus(stay.early.mean())} 點 | {plus(stay.late.mean())} 點 |", f"| 到週四掉回去 | {100 - share:.0f}% | {plus(gone.early.mean())} 點 | 不買 |", f"| 合起來 | 100% | {plus(a['Q'].early.mean())} 點 | {plus(stay.late.mean())} 點 |"):
            self.assertIn(line, text)
        self.assertIn(f"還合格的已經多漲 {stay.moved.mean():.1f} 點", text)
        self.assertIn("正式策略是 {:.1f} 比 {:.1f} 點，非電子股是 {:.1f} 比 {:.1f} 點".format(*[v for k in ("E2", "others") for v in (a[k].early.mean(), a[k][a[k].still].late.mean())]), text)
        s = pd.read_csv(q.OUT.parent / "lin_round49" / "slips.csv", encoding="utf-8-sig", dtype=dict(stock=str), parse_dates=["day"])
        s = s[s.act.isin(["buy", "add"])].groupby(["day", "stock"]).size().reset_index()
        many = [int((s.day.dt.weekday == k).sum()) for k in range(5)]
        self.assertIn(f"買進的有 {many[0]} 筆在週一，週四 {many[3]} 筆，週五 {many[4]} 筆", text)
        for words in ("週四比較好，換一群股票就看不出來", "規則不改，照舊每週四看", "週四多賺的可能只是運氣", "這是看過結果才注意到的", "這是我的解讀，沒有另外驗證", "事前寫的結論是「看哪天都可以」，看過結果後，週一要除外", "看不出來不等於沒有", "不是獨立的檢驗"):
            self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
