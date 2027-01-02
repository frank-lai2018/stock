import research  # noqa: F401
import hashlib
import re
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_round59 as q
import research_lin_round59_html as h
from test_research_lin_round52 import market, small, slowly
from test_research_lin_round53 import Report

r52, r57, r58 = q.r52, q.r57, q.r58
DAYS = [("a", "2017-01-01", "2017-05-01"), ("b", "2017-01-01", "2017-09-01")]
NAN = float("nan")


def lively():
    """The small market of round 52 with many more candidates, half of its stocks on the list, and growth of revenue that fits its marks."""
    m, rng = SimpleNamespace(**vars(small())), np.random.default_rng(8)                         # a copy: the small market itself stays as it is
    draw = lambda share: m.pool & (rng.random(m.pool.shape) < share)
    m.breakout, m.pattern = draw(.4), draw(.7)
    last, three = rng.normal(12, 20, m.pool.shape), rng.normal(14, 20, m.pool.shape)
    last[rng.random(m.pool.shape) < .04], three[rng.random(m.pool.shape) < .06] = NAN, NAN
    m.revenue = m.pool & (last > 0) & (three >= 20)
    m.core, m.seeded, m.above = np.arange(len(m.ids)) % 2 == 0, np.arange(len(m.ids)) % 8 == 0, np.ones_like(m.above)
    return m, last, three


class Market(unittest.TestCase):
    """Every group of companies and every key is the lively market."""
    def setUp(self):
        self.m, self.last, self.three = lively()
        known = np.isfinite(self.last) & np.isfinite(self.three)
        self.some, self.much = known & (self.last > 0) & (self.three > 0) & (self.three < 20), known & (self.last > 0) & (self.three >= 20)
        self.known, self.any = known, self.some | self.much
        for p in (patch.object(r57, "load", lambda who, key: self.m), patch.object(q, "growth", lambda who, key: (self.last, self.three)), patch.object(r52, "stretches", lambda key: DAYS)):
            p.start()
            self.addCleanup(p.stop)


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes()).hexdigest(), "149ad5e2140d4b35af8f2ff4be0e1d8045eaf201e5982b3ab8d9202f7d4ac596")

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for words in ("近三個月合計多不到 20%", "40 個交易日後開盤賣", "99% 範圍整段大於零", "64 種搭配", "各 300 個帳戶", "60 季各算一次抽樣，看 95% 範圍", "1,000 種順序至少 75%", "沒有深超過 1 點", "做 200 次，各用 100 種順序", "贏過其中 95%",
                      "500 份隨機名單", "500 次「隨機留下一半公司」", "名單和第五十八輪相同，各 100 種順序", "至少八成變好", "門檻 0%、10%、20%、30%、50%，和完全不看營收", "0–10%、10–20%、20–30%、30–50%、50–100%、100% 以上", "抱 20 天、60 天", "八種搭配", "兩群各做 200 次", "每群不能超過 5%"):
            self.assertIn(words, text)
        self.assertEqual((q.N, q.MANY, q.FEW, q.SETS, q.LISTS, q.LEVEL, q.RANGE, q.HOLD, len(q.SOME)), (300, 1000, 100, 200, 500, .01, .05, 40, 8))
        self.assertEqual((r58.SHARE, r58.BEATEN, r58.LISTED, r58.DEEPER), (75, 95, 80, 1))
        self.assertEqual((q.FORMS, q.EDGES, len(q.NINE)), (dict(none=None, low=0, ten=10, now=20, thirty=30, fifty=50), (10, 20, 30, 50, 100), 9))
        self.assertEqual(q.VIEWS, dict(main={}, hold20=dict(hold=20), hold60=dict(hold=60), below=dict(above=False)))


class GrowthTest(unittest.TestCase):
    LAST = np.array([[5., 5, 5, 5, 0, -1, 5, NAN, 5, -1, 5, 5]])
    THREE = np.array([[.1, 19.9, 20, 100, 30, 30, 0, 30, NAN, -5, 10, 9.99]])

    def cached(self):
        q.growth.cache_clear()
        self.addCleanup(q.growth.cache_clear)

    def test_thresholds(self):
        """Exactly no growth is no growth; exactly 20% is enough for 20%; a missing month never counts as growth."""
        with patch.object(q, "growth", lambda who, key: (self.LAST, self.THREE)):
            at = lambda least: np.flatnonzero(q.grown("others", "k", least)[0]).tolist()
            self.assertEqual({k: at(v) for k, v in q.FORMS.items()}, dict(none=list(range(12)), low=[0, 1, 2, 3, 10, 11], ten=[1, 2, 3, 10], now=[2, 3], thirty=[3], fifty=[3]))
            np.testing.assert_array_equal(q.kinds("others", "k"), [[1, 1, 2, 2, 0, 0, 0, NAN, NAN, 0, 1, 1]])

    def test_nine_steps(self):
        name = lambda n: "unknown" if n < 0 else q.NINE[n]
        self.assertEqual([name(n) for n in q.nine(self.LAST, self.THREE)[0]], ["g0", "g10", "g20", "g100", "quarter", "quarter", "month", "unknown", "unknown", "shrinks", "g10", "g0"])
        self.assertEqual([name(n) for n in q.nine(np.full(5, 1.), np.array([29.99, 30, 49.99, 50, 99.99]))], ["g20", "g30", "g30", "g50", "g50"])

    def raw(self, m, last, three):
        """A full market whose Thursdays carry this growth; on all other days there is nonsense."""
        y, y3 = np.full((len(m.days), len(m.ids)), 777.), np.full((len(m.days), len(m.ids)), 777.)
        y[m.t], y3[m.t] = last, three
        return SimpleNamespace(ids=pd.Index(m.ids), days=m.days, y=y, y3=y3)

    def test_prepare(self):
        """What is written is the growth on the Thursdays, and electronics that are still listed read the file of all electronics."""
        self.cached()
        m, last, three = lively()
        with tempfile.TemporaryDirectory() as d, patch.object(q, "CACHE", Path(d)), patch.object(q, "LABEL", {q.FULL: 0}), patch.object(r57, "load", lambda who, key: m):
            with patch.object(q, "raw", lambda who, key: self.raw(m, last + (who == "others"), three)):
                m.revenue = m.pool & (last > 0) & (three >= 20)
                with self.assertRaises(AssertionError):                                          # the growth of the others does not fit the marks on file
                    q.prepare()
            q.growth.cache_clear()
            with patch.object(q, "raw", lambda who, key: self.raw(m, last, three if who == "electronics" else np.where(three < 0, three - 1, three))):
                got = q.prepare()
            self.assertEqual((got.who.tolist(), got.account.tolist()), (["electronics", "others"], [q.FULL] * 2))
            for who in q.GROUPS:
                a, b = q.growth(who, q.FULL)
                np.testing.assert_array_equal(a, last)
                np.testing.assert_array_equal(b, three - (three < 0) if who == "others" else three)
            q.growth.cache_clear()

    def test_the_full_market_of_a_group(self):
        with patch.object(r57, "outside", lambda key: ("outside", key)), patch.object(q.b43, "market", lambda key, step: (step, key)):
            self.assertEqual({who: q.raw(who, "k") for who in q.GROUPS}, dict(electronics=("revenue", "k"), others=("outside", "k"), survivors=("revenue", "k")))


class CountTest(Market):
    def test_counts(self):
        """The table of the design by hand, with some evenings below the season line."""
        m = self.m
        m.above = small().above
        for who in ("electronics", "others"):
            got = q.counted(who, q.FULL)
            n = m.pool.sum()
            for name, on in (("unknown", ~self.known), ("some", self.some), ("much", self.much)):
                self.assertAlmostEqual(got[name], 100 * (m.pool & on).sum() / n)
            self.assertAlmostEqual(got["pool"], n / len(m.t))
            for rule in q.STRATEGIES:
                cells = [(k, j) for k, i in enumerate(m.t) for j in range(len(m.ids)) if m.above[i] and m.pool[k, j] and m.breakout[k, j] and (m.pattern[k, j] if rule == "Q" else m.core[j] and who == "electronics")]
                self.assertEqual([got[f"{rule}_{x}"] for x in ("all", "some", "much")], [len(cells), sum(self.some[c] for c in cells), sum(self.much[c] for c in cells)])
        self.assertTrue(0 < got["Q_some"] < got["Q_all"] and not m.above[m.t].all())


class AccountTest(Market):
    def test_the_looser_rule_in_any_combination(self):
        got = q.job(("others", q.FULL, 43, 5))
        x = SimpleNamespace(**vars(self.m) | dict(revenue=self.m.pool & self.any))
        equity, bought = r52.accounts(x, 43, 5)
        pd.testing.assert_frame_equal(got["rows"], r52.measure(x, equity, bought))
        pd.testing.assert_series_equal(got["quarters"], r52.quarters(x, equity))
        self.assertFalse(np.array_equal(equity, r52.accounts(self.m, 43, 5)[0]))
        for least in q.FORMS.values():
            self.assertFalse((q.loosened(self.m, "others", least).revenue & ~self.m.pool).any())      # only what is in the pool

    def test_every_threshold(self):
        seen = set()
        for rule in q.STRATEGIES:
            for way, least in q.FORMS.items():
                with patch.object(q, "MANY", 4):
                    got = q.trial((rule, q.FULL, way))
                on = np.ones(self.m.pool.shape, bool) if least is None else self.known & (self.last > 0) & (self.three >= max(least, 1e-300))
                z = SimpleNamespace(**vars(r52.official(self.m) if rule == "E2" else self.m) | dict(revenue=self.m.pool & on))
                pd.testing.assert_frame_equal(got.drop(columns=["rule", "way"]), r52.measure(z, *r52.accounts(z, 127, 4)))
                self.assertEqual((set(got.rule), set(got.way)), ({rule}, {way}))
                seen.add(round(got.cagr.sum(), 9))
        self.assertEqual(len(seen), 12)

    def test_random_additions_keep_the_number(self):
        """As many as the looser rule lets in, from stocks that meet everything else and whose growth is known to be below 20%."""
        x, m = q.kinds("electronics", q.FULL), self.m
        keep, moved = q.dealt(m, x, np.random.default_rng(1)), 0
        for k in range(len(m.t)):
            others = m.pool[k] & m.breakout[k] & m.pattern[k]
            self.assertEqual(keep[k].sum(), (others & self.some[k]).sum())
            self.assertFalse((keep[k] & ~(others & self.known[k] & ~self.much[k])).any())
            moved += (keep[k] & ~self.some[k]).sum()
        self.assertGreater(moved, 20)
        self.assertFalse(np.array_equal(keep, q.dealt(m, x, np.random.default_rng(2))))

    def test_the_real_rule_among_the_random_ones(self):
        with patch.object(q, "FEW", 5):
            x = q.added(("E2", q.FULL, -1, 3)).set_index(["set", "segment"])
            again = q.added(("E2", q.FULL, 1, 1)).set_index(["set", "segment"])
            other = q.added(("Q", q.FULL, 1, 1)).set_index(["set", "segment"])
        z = q.loosened(r52.official(self.m), "electronics", 0)
        want = r52.measure(z, *r52.accounts(z, q.ALL, 5)).groupby("segment")[["cagr", "mdd", "entries"]].median()
        np.testing.assert_allclose(x.loc[(-1, "b"), ["cagr", "mdd", "entries"]].to_numpy(float), want.loc["b"].to_numpy(float))
        self.assertEqual((sorted({k for k, _ in x.index}), len({round(x.cagr[k, "b"], 9) for k in (-1, 0, 1)})), ([-1, 0, 1], 3))
        self.assertEqual(x.cagr[1, "b"], again.cagr[1, "b"])                                       # every set has its own numbers, wherever it is worked out
        rng = np.random.default_rng([59, 2, 0, 1, 1])
        z = SimpleNamespace(**vars(self.m) | dict(revenue=self.m.revenue | q.dealt(self.m, q.kinds("electronics", q.FULL), rng)))
        self.assertAlmostEqual(other.cagr[1, "b"], r52.measure(z, *r52.accounts(z, q.ALL, 5)).query("segment == 'b'").cagr.median())
        self.assertEqual(set(x.way), {"low"})

    def test_other_lists(self):
        """The lists of round 58; both thresholds on the same list, ordering by ordering."""
        for rule in q.STRATEGIES:
            with patch.object(q, "FEW", 5):
                x = q.lists((rule, q.FULL, 2, 2)).set_index(["n", "segment"])
            on = r58.listed(self.m, rule, 3)
            base = r52.official(SimpleNamespace(**vars(self.m) | dict(core=on))) if rule == "E2" else SimpleNamespace(**vars(self.m) | {k: getattr(self.m, k) & on for k in ("pool", "breakout", "revenue", "pattern")})
            loose = SimpleNamespace(**vars(base) | dict(revenue=base.pool & self.any))
            a, b = (r52.measure(z, *r52.accounts(z, 127, 5)).set_index(["segment", "seed"]) for z in (base, loose))
            for name, want in dict(now=a.cagr, then=b.cagr, more=b.cagr - a.cagr, deeper=b.mdd - a.mdd).items():
                self.assertAlmostEqual(x[name][3, "b"], want["b"].median(), msg=(rule, name))
            self.assertEqual((x.companies[3, "a"], len(x), set(x.way)), (on.sum(), 4, {"low"}))
            self.assertNotEqual(x.more[3, "b"], 0)

    def test_every_trade_of_an_account(self):
        """Against the slow way of round 52: which orderings make a trade, what it earns, how much its revenue had grown, and how much of the money is in stocks."""
        big, size = market(), {}
        same = patch("test_research_lin_round52.numbers", r52.luck)                               # the slow way draws the same numbers
        with patch.object(q.b43, "market", lambda key, step: big), patch.object(q.b43, "spans_of", lambda key: DAYS), patch.object(r58, "MANY", 6), same:
            for rule in q.STRATEGIES:
                for way in ("now", "low", "none"):
                    t, part = q.traded((rule, q.FULL, way))
                    z = q.loosened(r58.market(rule, q.FULL), "electronics", q.FORMS[way])
                    (equity, filled, held, _, _), slow = slowly(big, z, 127, 6, 10, 40)
                    mine = t.set_index(["day", "stock"])
                    want = pd.DataFrame(dict(day=big.days[slow.i], stock=slow.stock, ret=100 * slow.ret, taken=filled.mean(axis=0))).set_index(["day", "stock"]).loc[mine.index]
                    np.testing.assert_allclose(mine[["ret", "taken"]], want, atol=1e-9)
                    self.assertEqual((len(mine), set(t.rule), set(t.way), set(t.account)), (len(slow), {rule}, {way}, {q.FULL}))
                    for r in part.itertuples():
                        a, b = big.days.searchsorted(pd.to_datetime(dict((n, (s, e)) for n, s, e in DAYS)[r.segment]))
                        self.assertAlmostEqual(r.invested, 100 * np.mean([held[k, d] / equity[k, d] for k in range(6) for d in range(a, b)]))
                    week, column = {big.days[i]: k for k, i in enumerate(self.m.t)}, {str(s): j for j, s in enumerate(self.m.ids)}
                    cells = [(week[d], column[s]) for d, s in zip(t.day, t.stock)]
                    np.testing.assert_array_equal(t["last"], [self.last[c] for c in cells])
                    np.testing.assert_array_equal(t.three, [self.three[c] for c in cells])
                    size[rule, way] = len(t)
        self.assertTrue(all(size[r, "now"] < size[r, "low"] < size[r, "none"] for r in q.STRATEGIES))


class StockTest(Market):
    def setUp(self):
        super().setUp()
        self.m.above = small().above                                                            # some evenings are below the season line

    def test_every_evening_by_hand(self):
        m, r, n = self.m, r52.afterwards(self.m, 40), 0
        got, steps = q.evenings("others", q.FULL), q.nine(self.last, self.three)
        for k, i in enumerate(m.t):
            if not m.above[i] or i + 41 >= len(m.days):
                continue
            row, j = got.iloc[n], [s for s in range(len(m.ids)) if m.pool[k, s] and self.known[k, s]]
            n += 1
            self.assertEqual((row.day, row.stocks), (m.days[i + 1], len(j)))
            y = r[k, j]
            for s, name in enumerate(q.NINE):
                on = steps[k, j] == s
                np.testing.assert_allclose(row[name], y[on].mean() - y.mean() if on.any() else NAN)
            columns = np.column_stack([m.breakout[k, j], self.some[k, j], self.much[k, j], m.pattern[k, j], m.tier[k, j]]).astype(float)
            fine = [c for c in range(5) if (columns[:, c] > 0).sum() >= 3 and (columns[:, c] == 0).sum() >= 3]
            b = np.linalg.lstsq(np.column_stack([np.ones(len(j)), columns[:, fine]]), y, rcond=None)[0]
            np.testing.assert_allclose(row[list(np.array(q.PICKS)[fine])].to_numpy(float), b[1:], atol=1e-8)
            self.assertTrue(row[[p for c, p in enumerate(q.PICKS) if c not in fine]].isna().all())
            np.testing.assert_allclose(row.more, row.much - row.some)
            self.assertAlmostEqual(row.market, y.mean())
        self.assertEqual(n, len(got))
        self.assertGreaterEqual(n, 10)
        self.assertGreater(got.more.notna().sum(), 5)

    def test_views(self):
        got = {tag: q.looked(("others", q.FULL, tag)) for tag in q.VIEWS}
        for tag, want in dict(main=q.evenings("others", q.FULL), hold20=q.evenings("others", q.FULL, 20), hold60=q.evenings("others", q.FULL, 60), below=q.evenings("others", q.FULL, above=False)).items():
            pd.testing.assert_frame_equal(got[tag].drop(columns=["who", "what"]), want)
            self.assertEqual((set(got[tag].who), set(got[tag].what)), ({"others"}, {tag}))
        self.assertEqual(len({round(x.market.sum(), 6) for x in got.values()}), 4)
        self.assertFalse(set(got["main"].day) & set(got["below"].day))

    def test_random_marks(self):
        a, b, again, real = q.evenings("others", q.FULL, seed=1), q.evenings("others", q.FULL, seed=2), q.evenings("others", q.FULL, seed=1), q.evenings("others", q.FULL)
        pd.testing.assert_frame_equal(a, again)
        for x in (a, b):
            self.assertFalse(np.allclose(x.some.fillna(0), real.some.fillna(0)))
            pd.testing.assert_series_equal(x.stocks, real.stocks)
        k = next(k for k, i in enumerate(self.m.t) if self.m.above[i])
        j, rng = np.flatnonzero(self.m.pool[k] & self.known[k]), np.random.default_rng([59, 4, 1])
        v = rng.permutation(np.where(self.much, 2., np.where(self.some, 1., 0.))[k, j])
        c = r52.coefficients(np.column_stack([self.m.breakout[k, j], v == 1, v == 2, self.m.pattern[k, j], self.m.tier[k, j]]).astype(float), r52.afterwards(self.m, 40)[k, j])
        np.testing.assert_allclose(a.some.iloc[0], c[1])
        with patch.object(q, "LABEL", dict(k=0)):
            f = q.fakes(("others", 1, 2))
        self.assertEqual((f["set"].tolist(), set(f.key), set(f.who), set(f.period)), ([1, 2], {"some"}, {"others"}, {"全部"}))
        self.assertAlmostEqual(f.value.iloc[1], b.some.mean())

    def test_every_breakout(self):
        """All of them above the season line, whatever the revenue did, with the results of the slow way."""
        big, m = market(), self.m
        with patch.object(q, "raw", lambda who, key: big):
            got = q.breakouts(("others", q.FULL)).set_index(["day", "stock"])
            tech = q.breakouts(("electronics", q.FULL))
        slow = slowly(big, m, r52.bits("breakout", "above", "weak", "trail"), 2, 10, 40)[1]
        want = pd.DataFrame(dict(day=big.days[slow.i], stock=slow.stock, ret=100 * slow.ret)).set_index(["day", "stock"]).ret
        self.assertEqual((len(got), set(got.index)), (len(want), set(want.index)))
        np.testing.assert_allclose(got.ret, want.loc[got.index], atol=1e-9)
        week, column = {big.days[i]: k for k, i in enumerate(m.t)}, {str(s): j for j, s in enumerate(m.ids)}
        cells = [(week[d], column[s]) for d, s in got.index]
        for name, x in dict(last=self.last, three=self.three, strong=m.pattern).items():
            np.testing.assert_array_equal(got[name], [x[c] for c in cells])
        self.assertEqual((got.core.any(), tech.core.tolist(), set(got.market), set(got.account)), (False, [bool(m.core[column[s]]) for s in tech.stock], {"others"}, {q.FULL}))
        self.assertEqual(got.name.tolist(), [f"股{s}" for _, s in got.index])

    def test_steps_of_growth(self):
        rows = [("electronics", True, True, 5., 25., 10.), ("electronics", True, False, 5., 29., 130.), ("electronics", False, True, 5., 25., -20.), ("electronics", True, True, -5., -5., 100.), ("electronics", True, True, NAN, 5., 999.), ("others", True, False, 5., 150., 7.), ("others", False, False, 5., 150., 9.)]
        got = q.by_step(pd.DataFrame(rows, columns=["market", "strong", "core", "last", "three", "ret"])).set_index(["market", "group", "step"])
        line = lambda *k: got.loc[k].tolist()
        self.assertEqual({k: line(*k) for k in got.index}, {("electronics", "all", "shrinks"): [1, 100, 100, 1], ("electronics", "all", "g20"): [3, 40, 10, 1], ("electronics", "Q", "shrinks"): [1, 100, 100, 1], ("electronics", "Q", "g20"): [2, 70, 70, 1],
                                                             ("electronics", "E2", "shrinks"): [1, 100, 100, 1], ("electronics", "E2", "g20"): [2, -5, -5, 0], ("others", "all", "g100"): [2, 8, 8, 0], ("others", "Q", "g100"): [1, 7, 7, 0]})


class AnswerTest(unittest.TestCase):
    def test_labels(self):
        for periods, low, high, want in (((1, 2, .1), .1, 3, "站得住"), ((1, 2, .1), 0, 3, "可能有用"), ((1, 2, .1), -1, 3, "可能有用"), ((1, 2, 0), .1, 3, "看不出來"), ((1, -2, 3), .1, 3, "看不出來"),
                                         ((-1, -2, -.1), -3, -.1, "反而差"), ((-1, -2, -.1), -3, .1, "看不出來"), ((-1, -2, 0), -3, -.1, "看不出來")):
            self.assertEqual(q.label(periods, low, high), want, (periods, low, high))

    def test_first_question(self):
        for a, b, some, more in (("站得住", "可能有用", "小幅成長也有用", "成長越多越好"), ("可能有用", "站得住", "小幅成長也有用", "成長越多越好"), ("站得住", "站得住", "小幅成長也有用", "成長越多越好"), ("可能有用", "可能有用", "看不出來", "看不出來"),
                                 ("站得住", "看不出來", "只在一群有用", "只在一群越多越好"), ("反而差", "可能有用", "只在一群有用", "只在一群越多越好"), ("反而差", "反而差", "看不出來", "反而越多越差"), ("反而差", "看不出來", "看不出來", "看不出來"), ("看不出來", "看不出來", "看不出來", "看不出來")):
            self.assertEqual((q.first_answer("some", a, b), q.first_answer("more", a, b)), (some, more), (a, b))

    def test_second_question(self):
        row = lambda gap, low, high: dict(gap=gap, low=low, high=high)
        sure, more, less, bad = row(2, 1, 3), row(1, -1, 3), row(-1, -3, 1), row(-2, -3, -1)
        for a, b, want in ((sure, more, "放寬比較好"), (more, sure, "放寬比較好"), (more, more, "分不出高下"), (sure, less, "分不出高下"), (bad, less, "放寬比較差"), (less, bad, "放寬比較差"), (less, less, "分不出高下"), (bad, more, "分不出高下")):
            self.assertEqual(q.second_answer(a, b), want, (a, b))

    def stocks(self, some=(1., 1., 1.), more=(1., 1., 1.), wide=.5):
        """The table of ranges: main decides, hold20 says the opposite."""
        rows = []
        for who in q.GROUPS:
            for what, sign in (("hold20", -1), ("main", 1)):
                for key, x in (("some", some), ("more", more)):
                    rows += [dict(who=who, what=what, key=key, period=p, value=sign * v, low=sign * v - wide, high=sign * v + wide) for p, v in zip((*q.SPANS, "全部"), (*x, np.mean(x)))]
        return pd.DataFrame(rows)

    def test_labels_from_the_table(self):
        got = q.labels(self.stocks((1, 2, 3), (.1, .2, .3))).set_index(["who", "key"])
        self.assertEqual((len(got), set(got.label.xs("some", level="key")), set(got.label.xs("more", level="key"))), (6, {"站得住"}, {"可能有用"}))
        self.assertEqual(got.loc[("others", "some")].drop("label").tolist(), [2, 1.5, 2.5, 1, 2, 3])
        for bad in range(3):                                                                       # every period counts
            self.assertEqual(set(q.labels(self.stocks([5 - 5.1 * (k == bad) for k in range(3)])).query("key == 'some'").label), {"看不出來"})

    def quarterly(self, revenue, shake=0.):
        """Quarterly growth of all 128 combinations: every rule adds .1% a quarter, the revenue its own amount in each of the three periods."""
        quarters = [f"{y}Q{k}" for y in range(2012, 2027) for k in range(1, 5)]
        era = pd.Series(r52.span_of(quarters)).map({p: n for n, p in enumerate(q.SPANS)}).to_numpy()
        on = np.array([[s >> k & 1 for k in range(7)] for s in range(128)])
        add = np.full((7, 60), .001)
        add[1] = np.array(revenue)[era] + shake * np.where(np.arange(60) % 2, 1, -1)
        return pd.DataFrame(.01 + (on @ add).T, index=pd.Index(quarters, name="quarter"))

    def looser(self, revenue, shake=0.):
        x = self.quarterly(revenue, shake)
        return x[[c for c in x if c & 2]]

    def test_what_the_rule_brings(self):
        now, low = self.quarterly((.004,) * 3), self.looser((.005, .006, .007), .002)
        got = q.against(now, low)
        full, none = 4 * now[127].mean(), 4 * now[0].mean()
        turn = lambda v: 100 * 4 * v * (np.exp(full) - np.exp(none)) / (full - none)
        eras = np.repeat([0 if y < 2017 else 1 if y < 2024 else 2 for y in range(2012, 2027)], 4)
        d = np.array([.001, .002, .003])[eras] + .002 * np.where(np.arange(60) % 2, 1, -1)
        half = r52.r41.p.quantile(59, .05) * np.sqrt(((d - d.mean()) ** 2).sum() * 60 / 59) / 60
        want = dict(low_brings=turn(.004 + d.mean()), now_brings=turn(.004), gap=turn(d.mean()), low=turn(d.mean() - half), high=turn(d.mean() + half), better=100, **{f"gap_{p}": turn(d[eras == n].mean()) for n, p in enumerate(q.SPANS)})
        self.assertEqual(set(got), set(want))
        for k, v in want.items():
            self.assertAlmostEqual(got[k], v, msg=k)
        worse = q.against(now, self.looser((.003,) * 3))
        self.assertTrue(worse["gap"] < 0 and worse["better"] == 0)
        with self.assertRaises(AssertionError):                                                    # combinations without a revenue rule have no looser form
            q.against(now, self.quarterly((.004,) * 3))

    def accounts(self, more, deeper=0.):
        """All thresholds of both rule sets; the looser one gains `more` over the present rules in every ordering, by period."""
        rows = []
        for rule in q.STRATEGIES:
            for way in q.FORMS:
                for seg in (*q.SPANS, q.FULL):
                    rows.append(pd.DataFrame(dict(rule=rule, way=way, segment=seg, seed=range(20), cagr=np.linspace(10, 20, 20) + (more[seg] if way == "low" else 0), mdd=-30. - (deeper if way == "low" else 0), entries=5)))
        return pd.concat(rows)

    def tables(self, more=1., deeper=0., beaten=190, share=400, worst=.1):
        w = pd.DataFrame([dict(rule=rule, way="low", segment=q.FULL, set=n, cagr=50. if n < 0 else 40. if n < beaten else 60.) for rule in q.STRATEGIES for n in range(-1, 200)])
        x = pd.DataFrame([dict(rule=rule, way="low", segment=s, n=n, more=(1. if n < share else -1.) if s == q.FULL else worst) for rule in q.STRATEGIES for s in (*q.SPANS, q.FULL) for n in range(500)])
        return self.accounts({s: more for s in (*q.SPANS, q.FULL)}, deeper), w, x

    def summary(self, stocks, tables, low):
        """What is worked out from the files, with the present rules at .1% a quarter."""
        now = self.quarterly((.001,) * 3)
        with tempfile.TemporaryDirectory() as d, patch.object(q, "OUT", Path(d)), patch.object(r57, "quarters_of", lambda who: now):
            for who in q.GROUPS:
                q.save(low.reset_index(), f"quarters_{who}")
            for name, x in zip(("stocks", "accounts_all", "added", "lists"), (stocks, *tables)):
                q.save(x, name)
            q.summarize()
            return {k: q.read(k) for k in ("labels", "against", "accounts", "gates", "answers")}

    def test_from_the_files(self):
        good = self.summary(self.stocks(), self.tables(), self.looser((.003,) * 3))
        self.assertEqual(good["answers"].iloc[0].tolist(), ["小幅成長也有用", "成長越多越好", "放寬比較好", "建議放進前瞻紀錄", "建議放進前瞻紀錄"])
        self.assertEqual([len(good[k]) for k in ("labels", "against", "accounts", "gates")], [6, 3, 48, 10])
        self.assertTrue(good["gates"].passed.all() and set(good["gates"].decision) == {"建議放進前瞻紀錄"} and set(good["gates"].way) == {"low"})
        self.assertEqual(good["gates"].gate.tolist()[:5], ["多數順序賺更多", "三個時期都沒有少賺", "回檔沒有變深", "不是只因為買得多", "換名單也有用"])
        for change, gate in ((dict(more=-.1), {"多數順序賺更多", "三個時期都沒有少賺"}), (dict(deeper=1.01), {"回檔沒有變深"}), (dict(beaten=189), {"不是只因為買得多"}), (dict(share=399), {"換名單也有用"}), (dict(worst=-.01), {"換名單也有用"})):
            bad = self.summary(self.stocks(), self.tables(**change), self.looser((.003,) * 3))["gates"]
            self.assertEqual((set(bad[~bad.passed].gate), set(bad.decision)), (gate, {"不改"}), change)
        self.assertTrue(self.summary(self.stocks(), self.tables(deeper=1.), self.looser((.003,) * 3))["gates"].passed.all())
        stocks = self.stocks((1., -1., 1.), (-1., -1., -1.))
        other = self.summary(stocks, self.tables(), self.looser((.0005,) * 3))
        self.assertEqual(other["answers"].iloc[0].tolist(), ["看不出來", "反而越多越差", "放寬比較差", "不改", "不改"])
        stocks.loc[stocks.who == "others", "low"] = stocks.value - 5
        stocks.loc[stocks.who == "others", "high"] = stocks.value + 5
        self.assertEqual(self.summary(stocks, self.tables(), self.looser((.0011,) * 3, .002))["answers"].iloc[0].tolist(), ["看不出來", "看不出來", "分不出高下", "不改", "不改"])

    def test_decision(self):
        g = pd.DataFrame([dict(rule=rule, gate=k, passed=not (rule == "Q" and k == 3)) for rule in q.STRATEGIES for k in range(5)])
        self.assertEqual(q.decision("小幅成長也有用", g), dict(Q="不改", E2="建議放進前瞻紀錄"))
        self.assertEqual(q.decision("只在一群有用", g), dict(Q="不改", E2="不改"))


class KnownTest(Market):
    def test_the_check_sees_a_difference(self):
        want = r52.quarters(self.m, r52.accounts(self.m, 47, 4)[0])
        for shift in (0, .1):
            with patch.object(q, "N", 4), patch.object(r57, "quarters_of", lambda who: pd.DataFrame({47: want + shift})):
                self.assertAlmostEqual(q.again(("others", q.FULL, 47))["gap"], shift)

    def test_a_rule_that_knows_the_future(self):
        with patch.object(q, "FEW", 5):
            x = q.foresight(q.FULL)
        self.assertGreater(x["stock"], 5)
        self.assertGreater(x["cagr"], 0)

    def test_check_counts_false_alarms(self):
        """A range that leaves out zero on either side is an alarm."""
        fake = lambda case: pd.DataFrame(dict(who=case[0], set=range(case[1], case[1] + case[2]), key="some", value=.5, low=[.1 if n == 3 else -1. for n in range(case[1], case[1] + case[2])], high=[-.1 if n == 15 else 1. for n in range(case[1], case[1] + case[2])]))
        with tempfile.TemporaryDirectory() as d, patch.object(q, "OUT", Path(d)), patch.object(q, "ProcessPoolExecutor", ThreadPoolExecutor), patch.object(q, "SETS", 20), patch.object(q, "fakes", fake), patch.object(q, "again", lambda case: dict(who=case[0], account=case[1], on=case[2], gap=0.)), patch.object(q, "foresight", lambda key: dict(account=key, stock=9., cagr=9.)):
            x, y, z = q.check(2)
            self.assertEqual(q.read("fake").out.sum(), 4)
        self.assertEqual((len(x), len(y), z.sets.tolist(), z.out.tolist()), (32, 2, [20, 20], [2, 2]))

    def test_everything_is_saved(self):
        """The whole run with tiny stand-ins: every job once, every table with all its lines."""
        quarters = {k: pd.Series([1., 2.], index=[f"{k[:4]}Q1", f"{k[:4]}Q2"]) for k in q.LABEL}
        jobs = []

        def job(case):
            jobs.append(case)
            return dict(case=case, rows=pd.DataFrame(dict(segment=case[1], cagr=[1., 3, 2], mdd=-1., entries=4)), quarters=quarters[case[1]] * case[2])
        trade = lambda case: (pd.DataFrame(dict(rule=case[0], account=case[1], way=case[2], day=pd.Timestamp("2020-01-02"), stock=["1", "2"], name="n", ret=[10., 40.], last=1., three=1., taken=[.5, .25])), pd.DataFrame([dict(rule=case[0], way=case[2], segment=case[1], invested=50.)]))
        block = lambda n: lambda case: pd.DataFrame([dict(rule=case[0], segment=case[1], way="low", **{n: k}) for k in range(case[2], case[2] + case[3])])
        views = lambda case: pd.DataFrame(dict(day=pd.to_datetime(["2013-01-03", "2014-01-03", "2018-01-03", "2025-01-03"]), stocks=5, some=[1., 2, 3, 4], market=0., who=case[0], what=case[2]))
        points = lambda case: pd.DataFrame([dict(market=case[0], account=case[1], strong=True, core=False, last=5., three=25., ret=1.)])
        with tempfile.TemporaryDirectory() as d, patch.object(q, "OUT", Path(d)), patch.object(q, "ProcessPoolExecutor", ThreadPoolExecutor), patch.object(q, "job", job), patch.object(q, "trial", lambda case: pd.DataFrame([dict(rule=case[0], account=case[1], way=case[2])])), \
                patch.object(q, "added", block("set")), patch.object(q, "lists", block("n")), patch.object(q, "looked", views), patch.object(q, "breakouts", points), patch.object(q, "traded", trade):
            q.everything(2)
            x = {f.stem: q.read(f.stem) for f in Path(d).glob("*.csv")}
        self.assertEqual(len(jobs), 3 * 2 * 64)
        self.assertEqual({on for _, _, on, _ in jobs}, {on for on in range(128) if on & 2})
        self.assertEqual({k: len(v) for k, v in x.items() if not k.startswith(("quarters", "middle"))}, dict(accounts_all=24, added=4 * 201, lists=4 * 500, stocks=9 * 4, breakouts=4, by_step=4, invested=24, trades=16, each=24))
        self.assertEqual((sorted(x["added"].set.unique())[:2], x["lists"].n.max(), set(x["trades"].way)), ([-1, 0], 499, {"now", "low"}))
        self.assertEqual(x["each"].iloc[0][["taken", "gain", "each"]].tolist(), [.75, 15, 20])
        for who in q.GROUPS:
            t = x[f"quarters_{who}"].set_index("quarter")
            self.assertEqual((t.shape, list(t.index), t["47"].tolist()), ((4, 64), ["2012Q1", "2012Q2", "2017Q1", "2017Q2"], [47, 94, 47, 94]))
            self.assertEqual((len(x[f"middle_{who}"]), set(x[f"middle_{who}"].cagr)), (128, {2}))
        self.assertEqual(x["stocks"].query("period == '全部' and what == 'main'").value.tolist(), [2.5] * 3)


class AfterTest(Market):
    """What was added after the results were known."""
    def test_every_threshold_in_steps_of_five(self):
        self.assertEqual(q.FIVES, (0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50))
        with patch.object(q, "MANY", 4):
            for rule, least in (("Q", 0), ("E2", 35)):
                got = q.finer((rule, q.FULL, least)).set_index("segment")
                on = self.known & (self.last > 0) & (self.three > 0 if least == 0 else self.three >= least)
                z = SimpleNamespace(**vars(r52.official(self.m) if rule == "E2" else self.m) | dict(revenue=self.m.pool & on))
                want = r52.measure(z, *r52.accounts(z, 127, 4)).groupby("segment")[["cagr", "mdd", "entries"]].median()
                np.testing.assert_allclose(got[["cagr", "mdd", "entries"]].to_numpy(float), want.to_numpy(float))
                self.assertEqual((set(got.rule), set(got.least)), ({rule}, {least}))

    def trades(self):
        row = lambda way, stock, taken, ret: dict(rule="Q", account="k", way=way, day=pd.Timestamp("2020-01-02"), stock=stock, name=f"n{stock}", ret=ret, last=1., three=15., taken=taken)
        return pd.DataFrame([row("now", "a", .8, 50.), row("low", "a", .3, 50.), row("low", "b", .5, -20.), row("now", "c", 1., 30.), row("low", "c", 1., 30.)])

    def test_what_changes_from_trade_to_trade(self):
        got = q.moves(self.trades()).set_index("stock")
        np.testing.assert_allclose(got[["now", "low"]], [[.8, .3], [0, .5], [1, 1]])
        np.testing.assert_allclose(got.effect, [-2.5, -1, 0], atol=1e-12)                         # half of the accounts do without a tenth of 50%; half of them lose a tenth of 20%
        self.assertEqual((got.name.tolist(), got.three.tolist()), (["na", "nb", "nc"], [15] * 3))

    def test_both_tables_are_saved(self):
        jobs = []

        def finer(case):
            jobs.append(case)
            return pd.DataFrame([dict(segment=case[1], cagr=1., mdd=-1., entries=1, rule=case[0], least=case[2])])
        with tempfile.TemporaryDirectory() as d, patch.object(q, "OUT", Path(d)), patch.object(q, "ProcessPoolExecutor", ThreadPoolExecutor), patch.object(q, "finer", finer):
            q.save(self.trades(), "trades")
            q.after(2)
            self.assertEqual((len(q.read("every_five")), q.read("moves").effect.tolist()), (44, [-2.5, -1, 0]))
        self.assertEqual(set(jobs), {(r, k, v) for r in q.STRATEGIES for k in q.LABEL for v in q.FIVES})


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 15

    def test_nine_steps_in_the_picture(self):
        """Every step has two dots and two ranges; a dot is hollow if its range includes zero."""
        rows = [dict(who=who, what="main", key=k, value=v, low=v - w, high=v + w) for who, w in (("electronics", .7), ("others", .28)) for k, v in zip(h.STEPS, (-1.48, -.36, 0, .2, .48, .76, 1.04, 1.32, 1.6))]
        text = h.steps(pd.DataFrame(rows).set_index(["who", "what", "key"]))
        marks = re.findall(r'<s class="(\w*)" style="left:([\d.]+)%;width:calc\(([\d.]+)% - ([\d.]+)%\)"></s><em class="([^"]*)" style="left:([\d.]+)%">', text)
        self.assertEqual(len(marks), 18)
        self.assertEqual(marks[:4], [("", "7.5", "32.5", "7.5", "", "20.0"), ("other", "15.0", "25.0", "15.0", "other", "20.0"), ("", "27.5", "52.5", "27.5", " no", "40.0"), ("other", "35.0", "45.0", "35.0", "other", "40.0")])
        self.assertEqual([m[4] for m in marks[4:]], [" no", "other no", " no", "other no", " no", "other", "", "other", "", "other", "", "other", "", "other"])
        self.assertEqual(re.findall(r"<b><span>([^<]+)</span><span>([^<]+)</span></b>", text)[:2], [("電子 −1.5", "非電子 −1.5"), ("電子 −0.4", "非電子 −0.4")])
        self.assertEqual(re.findall(r'<div class="row" title="([^：]+)：', text), list(h.STEPS.values()))
        self.assertEqual(tuple(h.STEPS), q.NINE)

    def test_thresholds_in_the_picture(self):
        """One bar per threshold, as high as its return; only today's 20% is dark, and 0050 is a line."""
        x = pd.DataFrame([dict(rule=r, segment=s, least=v, cagr=(v / 2 + 10 if r == "Q" else 20) + 99 * (s != q.FULL)) for r in q.STRATEGIES for s in (q.FULL, "2012-16") for v in q.FIVES])
        text = h.thresholds(x, 22.)
        bars = re.findall(r'<b( class=now)? style="height:([\d.]+)%" title="([^"]+)"><span>(\d+)</span></b>', text)
        self.assertEqual([b[1] for b in bars], [f"{100 * (v / 2 + 10) / 40:.1f}" for v in q.FIVES] + ["50.0"] * 11)
        self.assertEqual([k for k, b in enumerate(bars) if b[0]], [4, 15])
        self.assertEqual((bars[4][2], bars[4][3]), ("研究基準，至少成長 20%：每年 20.0%", "20"))
        self.assertEqual(re.findall(r'<u style="bottom:([\d.]+)%">', text), ["55.0"] * 2)
        self.assertEqual(re.findall(r"<span class=now>(\d+)%</span>", text), ["20", "20"])

    def test_words_follow_the_numbers(self):
        """The most important sentences, looked up in the text once more."""
        text, s, p, g, c = self.text(), q.read("stocks").query("period == '全部' and what == 'main'").set_index(["who", "key"]).value, q.read("accounts").set_index(["rule", "way", "segment"]), q.read("gates"), q.read("against").set_index("who")
        for key, sign, words in (("some", 1, "它們比沒成長的多漲：電子股 {:.1f} 點，非電子股 {:.1f} 點"), ("shrinks", -1, "比同一天的候選股少漲：電子股 {:.1f} 點，非電子股 {:.1f} 點"), ("more", 1, "再多漲：電子股 {:.1f} 點，看不出差別；非電子股 {:.1f} 點，可能有用")):
            self.assertIn(words.format(sign * s["electronics", key], sign * s["others", key]), text)
        self.assertIn(f"研究基準每年少 {-p.more['Q', 'low', q.FULL]:.1f} 點，正式策略多 {p.more['E2', 'low', q.FULL]:.1f} 點", text)
        for r, name in q.STRATEGIES.items():
            for w, form in h.FORMS.items():
                cells = [f"{p.cagr[r, w, k]:.1f}%" for k in (*q.SPANS, q.FULL)]
                self.assertIn(f"| {name}，{form} | " + " | ".join(cells) + f" | −{-p.mdd[r, w, q.FULL]:.1f}% |", text)
        for who, name in h.WHO.items():
            self.assertIn(f"| {name} | {c.now_brings[who]:.1f} 點 | {c.low_brings[who]:.1f} 點 | −{-c.gap[who]:.1f}（", text)
        ticks = re.findall(r"[✓✗]", text)
        self.assertEqual((len(ticks), ticks.count("✓")), (10, int(g.passed.sum())))
        for name, x in g.groupby("gate"):
            line = next(z for z in text.splitlines() if z.startswith(f"| {name} |"))
            self.assertEqual([c == "✓" for c in re.findall(r"[✓✗]", line)], x.passed.tolist(), name)
        for words in ("兩套規則都不改", "以後不再測營收門檻", "這一段是看過結果後才查的", "這是參考，沒有寫進規則", "原因又猜錯", "這個數字是我們訂的"):
            self.assertIn(words, text)

    def test_reasons(self):
        """The result per breakout and the luck of today's threshold, worked out from the files once more."""
        text, b, x = self.text(), q.read("breakouts"), q.read("every_five")
        b = b[(b.market == "electronics") & (b.account == q.FULL) & b.strong]
        step = q.nine(b["last"].to_numpy(), b.three.to_numpy())
        for on, words in ((np.isin(step, [3, 4]), "成長不到 20% 的每筆平均賺 {:.1f}%"), (step > 4, "20% 以上的賺 {:.1f}%")):
            self.assertIn(words.format(b[on].ret.mean()), text)
        for rule in q.STRATEGIES:
            d = x[(x.rule == rule) & (x.segment == q.FULL)].set_index("least").cagr
            rest = d.drop(20)
            self.assertIn(f"{rest.min():.1f}% 到 {rest.max():.1f}%", text)
            if rule == "Q":
                more = {k: v[20] - v.drop(20).mean() for k, v in ((k, x[(x.rule == rule) & (x.segment == k)].set_index("least").cagr) for k in q.SPANS)}
                self.assertIn(f"它在那幾年每年多 {more['2017-23']:.1f} 點，2012 到 2016 年少 {-more['2012-16']:.1f} 點，2024 年以後多 {more['2024-26']:.1f} 點", text)
                self.assertEqual(d.idxmax(), 20)
                self.assertIn(f"20% 每年賺 {d[20]:.1f}%，是 11 種裡最高的；其他 10 種是 {rest.min():.1f}% 到 {rest.max():.1f}%，平均 {sum(rest) / 10:.1f}%", text)
                self.assertIn(f"其他 10 種平均每年 {sum(rest) / 10:.0f}%", text)
        p = q.read("accounts").set_index(["rule", "way", "segment"]).cagr
        for r in q.STRATEGIES:                                                                     # both runs of the same thresholds agree
            for way, least in q.FORMS.items():
                if least is not None:
                    self.assertAlmostEqual(p[r, way, q.FULL], x[(x.rule == r) & (x.segment == q.FULL) & (x.least == least)].cagr.item(), 6)


if __name__ == "__main__":
    unittest.main()
