import research  # noqa: F401
import csv
import hashlib
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_round63 as q
import research_lin_round63_html as h
from test_research_lin_round53 import Report
from test_research_lin_round60 import lively
from test_research_lin_round61 import Both

r52, r60, r61, r62 = q.r52, q.r60, q.r61, q.r62
FULL, NAN = q.FULL, float("nan")


def lots(m, seed=3, holes=.02):
    """Margin balances with many jumps around the lines of the design, some below 500 lots and some unknown."""
    rng = np.random.default_rng(seed)
    steps = rng.choice([1, 1, 1, 1.02, .97, 1.08, 1.1, 1.13, 1.25, .9, .88, .8], (len(m.days), len(m.ids)))
    level = np.clip(np.round(np.cumprod(steps, axis=0) * rng.integers(300, 4000, len(m.ids))), 100, 40000)
    return pd.DataFrame(np.where(rng.random(level.shape) < holes, NAN, level), m.days, m.ids)


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        for name, seal in (("design", "39ea765ce804ec4d0157f3b63b8f6567912189adf7d391c8a900575b24f9d67b"), ("addendum", "9bc357788bcdbc5cc74fea4880bae2427d3f29c5cbd5b720c90f301c0261d0b0")):
            self.assertEqual(hashlib.sha256((q.OUT / f"{name}.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(), seal)

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        table = [x for x in text.splitlines() if x.startswith("| ")]
        for c, words in zip(q.CLAIMS, ("融資一天增加 10% 以上，而且隔天開盤比前一天收盤高 | 隔天從開盤到收盤漲跌幾趴 | 比較差", "融資一天減少 10% 以上 | 隔天開盤起 20 個交易日漲跌幾趴 | 比較好",
                                       "融資 5 天增加 15% 以上，股價 5 天沒漲 | 隔天開盤起 20 個交易日漲跌幾趴 | 比較差", "融資一天增加 10% 以上 | 之後 5 天，平均每天漲或跌幾趴 | 比較大")):
            self.assertTrue(any(words in x for x in table), words)
        self.assertEqual(q.CLAIMS, dict(killed=("surged", 10, "day", -1), fly=("washed", 10, "after_20", 1), switch=("sour", 15, "after_20", -1), shaky=("surged", 10, "shake", 1)))
        self.assertEqual(q.SAMPLE, dict(killed="opened high", switch="not up"))
        for words in ("融資餘額至少 500 張", "以 −7、−4、−2、0、2、4、7、9.5% 分組", "0.5、1、1.5、2、3、5、8 倍分組", "−10、−5、0、5、10、20%", "−10、0、10、20、40%", "0.5、1、1.5、2、3 倍", "0.5、1、2、3、5、7% 分組", "不到 10 次的季不算", "99% 範圍",
                      "一天 7、10、15%", "5 天 10、15、20%", "最近 120 個交易日", "隨機打亂 1,000 次", "門檻換成 7、15、20%（第三句換成 10、20、30%）", "1、5、20、40 天的差距", "每次 200 種買進順序"):
            self.assertIn(words, text)
        self.assertEqual(q.BINS, dict(today=(-7, -4, -2, 0, 2, 4, 7, 9.5), times=(.5, 1, 1.5, 2, 3, 5, 8), week=(-10, -5, 0, 5, 10, 20), month=(-10, 0, 10, 20, 40), times5=(.5, 1, 1.5, 2, 3), gap=(.5, 1, 2, 3, 5, 7)))
        self.assertEqual((q.LEAST, q.FAKES, q.FEW, q.AFTER, q.SKIPS, q.SELLS, q.RECENT, r62.N, r52.LEVEL), (500, 1000, 10, (1, 5, 20, 40), (7, 10, 15), (10, 15, 20), 120, 200, .01))
        self.assertEqual(q.OTHER, dict(surged=(7, 15, 20), washed=(7, 15, 20), sour=(10, 20, 30)))
        self.assertEqual((r61.SHARE, r61.DEEPER, r61.SURE), (75, 1, .05))
        for gate in ("大多數數字都賺更多", "三個時期都沒有少賺", "回檔沒有變深", "不是碰巧", "換一群股票也有用", "贏過隨便挑"):
            self.assertTrue(any(x.startswith(f"| {gate} |") for x in table), gate)

    def test_settings(self):
        """The settings of round 62; every size of a surge about equally often, in the same way every time."""
        z, old = q.settings(), r62.settings()
        pd.testing.assert_frame_equal(z[old.columns], old)
        for name, sizes in (("skip", q.SKIPS), ("sell", q.SELLS)):
            self.assertEqual(sorted(z[name].unique()), list(sizes))
            self.assertTrue(z[name].value_counts().between(166, 167).all())
            self.assertTrue((z.groupby("day")[name].nunique() == 3).all())
        self.assertGreater(len(z.groupby(["skip", "sell"])), 8)
        pd.testing.assert_frame_equal(z, q.settings())


class EventTest(unittest.TestCase):
    def test_lines(self):
        """Exactly ten percent counts, a lot less does not; 500 lots count, 499 do not; an unknown balance is no event."""
        a = dict(now=np.array([[550., 549, 548.9, 1100, 450, 451, 600, NAN, 700]]), before=np.array([[500., 500, 499, 1000, 500, 500, NAN, 600, 499]]))
        ok, up = q.happened(a, "surged", 10)
        self.assertEqual(ok[0].tolist(), [True, True, False, True, True, True, False, False, False])
        self.assertEqual(up[0].tolist(), [True, False, False, True, False, False, False, False, False])
        self.assertEqual(q.happened(a, "washed", 10)[1][0].tolist(), [False, False, False, False, True, False, False, False, False])
        b = dict(now=np.array([[575., 574]]), before=np.array([[1., 1]]), week_before=np.array([[500., 500]]))
        self.assertEqual(q.happened(b, "sour", 15)[1][0].tolist(), [True, False])
        for p in (7, 10, 15, 20, 30):                                                              # no rounding trouble for any size
            base = np.arange(500., 3000)
            np.testing.assert_array_equal(q.happened(dict(now=np.ceil(base * (100 + p) / 100 - 1e-9), before=base), "surged", p)[1], True)
            np.testing.assert_array_equal(q.happened(dict(now=np.ceil(base * (100 + p) / 100 - 1e-9) - 1, before=base), "surged", p)[1], False)

    def test_ago(self):
        x = np.arange(12.).reshape(4, 3)
        np.testing.assert_array_equal(q.ago(x, 1), [[NAN] * 3, [0, 1, 2], [3, 4, 5], [6, 7, 8]])
        np.testing.assert_array_equal(q.ago(x, 3)[3], [0, 1, 2])

    def test_balances_of_both_sources(self):
        with tempfile.TemporaryDirectory() as d, patch.object(q, "CACHE", Path(d)):
            for name, s in (("database", "1101"), ("delisted", "9999")):
                pd.DataFrame(dict(stock=s, day=pd.to_datetime(["2020-01-02", "2020-01-03"]), balance=[5, 7])).to_pickle(Path(d) / f"{name}.pkl")
            w = q.balances()
        self.assertEqual((w.columns.tolist(), w["9999"].tolist(), w.index[0]), (["1101", "9999"], [5, 7], pd.Timestamp("2020-01-02")))


class CellTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m, _ = lively()
        cls.w = lots(cls.m)
        cls.x = q.cells(cls.m, cls.w)

    def test_every_figure_by_hand(self):
        """Some cells worked out from the prices, one figure after the other."""
        m, x, t = self.m, self.x, np.arange(self.m.t0, len(self.m.days) - 1)
        self.assertGreater(len(x), 1000)
        self.assertEqual(len(x), len(x.drop_duplicates(["k", "j"])))
        for r in x.iloc[np.random.default_rng(1).choice(len(x), 60, replace=False)].itertuples():
            i, s = t[r.k], m.ids[r.j]
            c, o, amt = m.b.c[s].ffill().to_numpy(), m.b.o[s].to_numpy(), np.nan_to_num(m.b.amt[s].to_numpy())
            self.assertEqual((r.quarter, m.member[i, r.j]), (str(m.days[i].to_period("Q")), True))
            close = lambda a, b: np.testing.assert_allclose(a, b, rtol=1e-9, atol=1e-9)
            close([r.now, r.before, r.week_before], [self.w[s].iloc[i], self.w[s].iloc[i - 1], self.w[s].iloc[i - 5]])
            close([r.today, r.week, r.month], [100 * (c[i] / c[i - k] - 1) for k in (1, 5, 20)])
            usual = amt[i - 20:i].mean()
            close([r.times, r.times5, r._12 if hasattr(r, "_12") else getattr(r, "size")], [amt[i] / usual, amt[i - 4:i + 1].mean() / amt[i - 24:i - 4].mean(), np.log(usual)])
            swing = [abs(100 * (c[d] / c[d - 1] - 1)) for d in range(i - 20, i)]
            close(r.swing, np.nanmean(swing))
            close([r.gap, r.day], [100 * (o[i + 1] / c[i] - 1), 100 * (m.b.c[s].iloc[i + 1] / o[i + 1] - 1)])
            self.assertEqual(r.below, 100. * (m.b.c[s].iloc[i + 1] < o[i + 1]))
            if i + 5 < len(c):
                close(r.shake, np.mean([abs(100 * (c[d] / c[d - 1] - 1)) for d in range(i + 1, i + 6)]))
            for h in q.AFTER:
                out = i + 1 + h
                if out < len(c):
                    sale = next((d for d in range(out, len(c)) if m.arrays[4][d, r.j]), None)
                    close(getattr(r, f"after_{h}"), 100 * ((c[-1] if sale is None else o[sale]) / o[i + 1] - 1))
                else:
                    self.assertTrue(np.isnan(getattr(r, f"after_{h}")))

    def test_who_is_looked_at(self):
        """Every traded stock on the list with enough turnover and a known past, whether or not it can be bought the next morning."""
        m, on = self.m, np.zeros((len(self.m.days) - 1 - self.m.t0, len(self.m.ids)), bool)
        on[self.x.k, self.x.j] = True
        t = np.arange(m.t0, len(m.days) - 1)
        want = np.zeros_like(on)
        for k, i in enumerate(t):
            for j, s in enumerate(m.ids):
                amt = m.b.amt[s].iloc[i - 19:i + 1]
                known = np.isfinite(m.b.c[s].ffill().iloc[i - 20]) if i >= 20 else False
                want[k, j] = m.member[i, j] and amt.notna().all() and amt.mean() >= 20e6 and np.isfinite(m.b.c[s].iloc[i]) and np.isfinite(m.b.o[s].iloc[i + 1]) and known and np.nan_to_num(m.b.amt[s].iloc[i - 24:i - 4]).mean() > 0
        np.testing.assert_array_equal(on, want)
        self.assertGreater(int((on & ~m.arrays[3][t + 1]).sum()), 0)                                 # some of them could not be bought

    def test_nothing_is_known_too_early(self):
        """Prices and balances of later days change what came after, never what was known."""
        m, cut = SimpleNamespace(**vars(self.m)), 150
        later = m.b.copy()
        later.iloc[cut + 1:] *= np.random.default_rng(5).uniform(.7, 1.3, (len(later) - cut - 1, later.shape[1]))
        m.b, m.arrays, m.close = later, q.b43.g.market_arrays(later), later.c.ffill().to_numpy()
        w = self.w.copy()
        w.iloc[cut + 1:] = 7
        a, b = (x[x.k + self.m.t0 == cut].set_index("j") for x in (self.x, q.cells(m, w)))
        both, known = a.index.intersection(b.index), ["now", "before", "week_before", "today", "week", "month", "times", "times5", "size", "swing"]
        self.assertGreater(len(both), 5)
        pd.testing.assert_frame_equal(a.loc[both, known], b.loc[both, known])
        self.assertTrue((a.loc[both, "day"] != b.loc[both, "day"]).any() and (a.loc[both, "gap"] != b.loc[both, "gap"]).any())

    def test_margin_of_all_days(self):
        a, c = q.margin(self.m, self.w), self.m.b.c.ffill().to_numpy()
        i, j = np.random.default_rng(2).integers(6, len(self.m.days), 40), np.random.default_rng(3).integers(0, len(self.m.ids), 40)
        v = self.w.to_numpy()
        np.testing.assert_array_equal(a["now"][i, j], v[i, j])
        np.testing.assert_array_equal(a["before"][i, j], v[i - 1, j])
        np.testing.assert_array_equal(a["week_before"][i, j], v[i - 5, j])
        np.testing.assert_array_equal(a["flat"][i, j], c[i, j] <= c[i - 5, j])
        self.assertFalse(a["flat"][:5].any())


def rows(n=1200, evenings=12, seed=4):
    """Made-up cells whose outcome depends on the controls in a way that is not a straight line."""
    rng = np.random.default_rng(seed)
    x = pd.DataFrame(dict(k=np.sort(rng.integers(0, evenings, n)) * 3, today=rng.normal(1, 4, n), times=rng.lognormal(0, .8, n), week=rng.normal(1, 8, n), month=rng.normal(3, 15, n), times5=rng.lognormal(0, .6, n),
                          size=rng.normal(18, 1.2, n), swing=rng.gamma(4, .5, n), gap=rng.gamma(1.5, 1.5, n)))
    x["flag"] = rng.random(n) < .04 + .3 * (x.today > 4) * (x.times > 1.5)
    x["y"] = np.digitize(x.today, q.BINS["today"]) ** 2 * .3 + 2. * np.digitize(x.times, q.BINS["times"]) + 1.5 * np.digitize(x.gap, q.BINS["gap"]) + (x.week > 5) * 3 - .8 * (x["size"] - 18) ** 2 + x.swing + (x.k % 5) * 4 + rng.normal(0, 1, n)
    return x


def plain(x, y, gap=False):
    """The same regression with a column for everything, solved in one go."""
    dummy = lambda v: (v[:, None] == np.unique(v)).astype(float)
    cut = lambda k: np.digitize(x[k], q.BINS[k])
    a = [x.flag.to_numpy(float)[:, None], dummy(x.k.to_numpy()), dummy(cut("today") * 100 + cut("times")), dummy(cut("week")), dummy(cut("month")), dummy(cut("times5"))]
    a += [np.column_stack([x["size"], x["size"] ** 2, x.swing, x.swing ** 2])] + ([dummy(cut("gap"))] if gap else [])
    return np.linalg.lstsq(np.hstack(a), y, rcond=None)[0][0]


class RegressionTest(unittest.TestCase):
    def solve(self, x, y, gap=False):
        evening = pd.factorize(x.k)[0]
        u, left = q.basis(x, evening, gap), q.within(np.asarray(y, float), evening)
        return float(q.effect(np.flatnonzero(x.flag)[None], left - u @ (u.T @ left), evening, u)[0]), u, evening

    def test_same_as_one_large_regression(self):
        for seed in range(4):
            x = rows(seed=seed)
            for gap in (False, True):
                got, u, evening = self.solve(x, x.y, gap)
                self.assertAlmostEqual(got, plain(x, x.y, gap), 7)
                np.testing.assert_allclose(u.T @ u, np.eye(u.shape[1]), atol=1e-8)
                np.testing.assert_allclose(np.stack([np.bincount(evening, c) for c in u.T]), 0, atol=1e-8)
            self.assertNotAlmostEqual(plain(x, x.y), plain(x, x.y, True), 3)

    def test_a_planted_effect(self):
        """What is added to the events comes out again; an outcome that is made of the controls and the evening alone gives nothing."""
        x = rows(3000)
        got, *_ = self.solve(x, x.y)
        more, *_ = self.solve(x, x.y + 2.5 * x.flag)
        self.assertAlmostEqual(more - got, 2.5)
        smooth = np.digitize(x.today, q.BINS["today"]) * 5. + x.k * 7 - x["size"] ** 2 + (x.week > 0) * 2
        self.assertAlmostEqual(self.solve(x, smooth)[0], 0, 6)
        raw = x.y[x.flag].mean() - x.y[~x.flag].mean()                                            # without the controls it would be far off
        self.assertGreater(abs(raw - got), 2)

    def test_within(self):
        e = np.array([0, 0, 1, 1, 1])
        np.testing.assert_allclose(q.within(np.array([1., 3, 2, 4, 9]), e), [-1, 1, -3, -1, 4])
        np.testing.assert_allclose(q.within(np.array([[1., 3, 2, 4, 9], [0, 0, 3, 3, 3]]).T, e).T, [[-1, 1, -3, -1, 4], [0] * 5])

    def test_events_are_dealt_within_their_group(self):
        """As many events in every group as before, at other places, every stock equally often."""
        rng = np.random.default_rng(6)
        cell, flag = rng.integers(0, 6, 90) * 10, rng.random(90) < .2
        flag[cell == 50] = False
        w = q.dealt(flag, cell, 3000, np.random.default_rng(1))
        self.assertEqual(w.shape, (3000, flag.sum()))
        for c in np.unique(cell):
            self.assertTrue(((cell[w] == c).sum(axis=1) == flag[cell == c].sum()).all())
        self.assertTrue((np.sort(w, axis=1)[:, 1:] > np.sort(w, axis=1)[:, :-1]).all())             # nobody twice
        often = np.bincount(w.ravel(), minlength=90) / 3000
        for c in np.unique(cell):
            np.testing.assert_allclose(often[cell == c], flag[cell == c].mean(), atol=.04)
        self.assertEqual(often[cell == 50].sum(), 0)

    def test_many_worlds_at_once(self):
        """The short way for many worlds gives the coefficient of every single one."""
        x = rows(800)
        evening = pd.factorize(x.k)[0]
        u, left = q.basis(x, evening, False), q.within(x.y.to_numpy(), evening)
        left = left - u @ (u.T @ left)
        cell = np.digitize(x.today, q.BINS["today"]) * 10 + np.digitize(x.times, q.BINS["times"])
        w = q.dealt(x.flag.to_numpy(), cell, 5, np.random.default_rng(2))
        many = q.effect(w, left, evening, u)
        for k in range(5):
            self.assertAlmostEqual(many[k], plain(x.assign(flag=np.isin(np.arange(len(x)), w[k])), x.y), 7)
        self.assertGreater(np.ptp(many), 0)


class StudyTest(unittest.TestCase):
    """The whole first part on made-up cells."""
    @classmethod
    def setUpClass(cls):
        rng, some = np.random.default_rng(8), []
        for n, quarter in enumerate(("2012Q1", "2012Q2", "2017Q1")):
            x = rows(2500, 20, seed=20 + n).drop(columns=["flag", "y"])
            x["gap"] -= 1.2
            now = rng.integers(520, 5000, len(x)).astype(float)
            x["now"], x["before"], x["week_before"] = now, np.round(now / rng.choice([1, 1, 1, 1.12, 1.3, .85, .7], len(x))), np.round(now / rng.choice([1, 1, 1.2, .9, 1.4], len(x)))
            for what in ("day", "shake", *(f"after_{h}" for h in q.AFTER)):
                x[what] = rng.normal(0, 1, len(x)) + x.today * .2
            x.loc[x.k > 45, "after_40"] = NAN
            some.append(x.assign(below=100. * (x.day < 0), quarter=quarter, j=np.arange(len(x)) % 125))
        cls.x = pd.concat(some, ignore_index=True)
        cls.x.loc[cls.x.quarter == "2017Q1", "before"] = np.where(cls.x[cls.x.quarter == "2017Q1"].now / cls.x[cls.x.quarter == "2017Q1"].before >= 1.1, cls.x[cls.x.quarter == "2017Q1"].now, cls.x[cls.x.quarter == "2017Q1"].before)
        with tempfile.TemporaryDirectory() as d, patch.object(q, "CACHE", Path(d)), patch.object(q, "FAKES", 200):
            cls.x.to_pickle(Path(d) / "cells_others_2017-26.pkl")
            cls.got, cls.luck = q.study(("others", FULL))
            cls.again = q.study(("others", FULL))

    def test_all_comparisons(self):
        want = {(c, kind, p, what) for c, kind, p, _, what, _ in q.comparisons()}
        self.assertEqual({tuple(r) for r in self.got[["name", "kind", "size", "what"]].itertuples(index=False)}, want)
        self.assertEqual(len(want), 33)
        self.assertEqual({c for c, *_, claim in q.comparisons() if claim}, set(q.CLAIMS))

    def test_against_one_large_regression(self):
        for r in self.got.itertuples():
            x = self.x[(self.x.quarter == r.quarter) & self.x[r.what].notna()]
            base = x.week_before if r.kind == "sour" else x.before
            x, base = x[base >= 500], base[base >= 500]
            if r.name in ("killed", "chance"):
                x = x[x.gap > 0]
            if r.kind == "sour":
                x = x[x.week <= 0]
            size = getattr(r, "size")
            ratio = 100 * x.now / base.loc[x.index]
            x = x.assign(flag=ratio <= 100 - size + 1e-9 if r.kind == "washed" else ratio >= 100 + size - 1e-9)
            self.assertEqual((r.events, r.stocks, r.who), (x.flag.sum(), len(x), "others"))
            self.assertAlmostEqual(r.value, plain(x, x[r.what], r.name in ("killed", "chance")), 6)
            self.assertAlmostEqual(r.mean, x[r.what][x.flag].mean(), 9)

    def test_too_few_events(self):
        """A quarter without ten events is left out, in the comparison and in the relabelled worlds."""
        self.assertEqual(set(self.got[self.got.name == "killed"].quarter), {"2012Q1", "2012Q2"})
        self.assertEqual(set(self.got[self.got.name == "switch"].quarter), {"2012Q1", "2012Q2", "2017Q1"})
        self.assertGreaterEqual(self.got.events.min(), q.FEW)
        self.assertEqual({(r["name"], r["quarter"]) for r in self.luck}, {(r.name, r.quarter) for r in self.got.itertuples() if (r.name, getattr(r, "size")) in {(c, v[1]) for c, v in q.CLAIMS.items()}})

    def test_relabelled_worlds(self):
        """They lie around nothing, are all different, and come out the same when they are run again."""
        for r, s in zip(self.luck, self.again[1]):
            v = r["value"]
            self.assertEqual((len(v), len(np.unique(v))), (200, 200))
            self.assertLess(abs(v.mean()), 4 * v.std() / np.sqrt(200) + .02)
            np.testing.assert_array_equal(v, s["value"])
        self.assertEqual(len({r["value"][0] for r in self.luck}), len(self.luck))


class LabelTest(unittest.TestCase):
    def test_spread(self):
        """t = 2.8609 for 19 degrees of freedom and 99%."""
        v = np.random.default_rng(3).normal(1, 2, 20)
        mean, low, high = q.spread(v)
        half = 2.860935 * v.std(ddof=1) / np.sqrt(20)
        np.testing.assert_allclose([mean, low, high], [v.mean(), v.mean() - half, v.mean() + half], rtol=1e-5)
        two = q.spread(np.column_stack([v, -v]))
        np.testing.assert_allclose([two[0][1], two[1][1], two[2][1]], [-mean, -high, -low])

    def test_side(self):
        for low, high, sign, want in ((.1, .5, 1, "對"), (.1, .5, -1, "反"), (-.5, -.1, 1, "反"), (-.5, -.1, -1, "對"), (-.1, .5, 1, "看不出來"), (-.1, .5, -1, "看不出來"), (0, .5, 1, "看不出來"), (-.5, 0, -1, "看不出來")):
            self.assertEqual(q.side(low, high, sign), want, (low, high, sign))

    def test_answer(self):
        a, b, c = "對", "反", "看不出來"
        want = {(a, a): "說對了", (b, b): "說反了", (a, c): "只在電子股對", (c, a): "只在非電子股對"}
        for x in (a, b, c):
            for y in (a, b, c):
                self.assertEqual(q.answer(x, y), want.get((x, y), "看不出來"))

    def test_summary_of_the_quarters(self):
        rng, out = np.random.default_rng(1), []
        names = [f"{y}Q{k}" for y in range(2012, 2027) for k in range(1, 5)]
        for who in q.GROUPS:
            for c, (kind, p, what, sign) in q.CLAIMS.items():
                for size, shift in ((p, -.5 if (who, c) != ("others", "fly") else 0.), (99, 3.)):
                    out.append(pd.DataFrame(dict(who=who, name=c, kind=kind, size=size, what=what, quarter=names, events=range(10, 70), stocks=500, value=rng.normal(shift, .3, 60), mean=rng.normal(1, .1, 60))))
        t = pd.concat(out, ignore_index=True)
        s = q.summed(t)
        self.assertEqual(len(s), 2 * 4 * 2 * 4)
        for r in s.itertuples():
            v = t[(t.who == r.who) & (t.name == r.name) & (t["size"] == getattr(r, "size"))]
            v = v if r.period == "全部" else v[[r.period == ("2012-16" if x < "2017" else "2017-23" if x < "2024" else "2024-26") for x in v.quarter]]
            self.assertEqual((r.quarters, r.events), (len(v), v.events.sum()))
            np.testing.assert_allclose([r.value, r.low, r.high], q.spread(v.value))
            np.testing.assert_allclose([r.mean, r.like], [v["mean"].mean(), (v["mean"] - v.value).mean()])
        j = q.judged(s)
        self.assertEqual((len(j), set(j["size"])), (8, {10, 15}))
        a = q.answers(j).set_index("claim")
        self.assertEqual(a.answer.to_dict(), dict(killed="說對了", fly="看不出來", switch="說對了", shaky="說反了"))
        self.assertEqual((a.electronics["fly"], a.others["fly"]), ("反", "看不出來"))

    def test_by_luck(self):
        """A claim that leans his way in every world, one that never does, and one that does so in half of the worlds of one group."""
        rng, luck = np.random.default_rng(2), []
        for who in q.GROUPS:
            for c, (*_, sign) in q.CLAIMS.items():
                for k in range(30):
                    shift = dict(killed=sign * np.ones(400), fly=-sign * np.ones(400), switch=np.where(np.arange(400) < (200 if who == "others" else 400), sign, -sign), shaky=np.zeros(400))[c]
                    luck.append(dict(who=who, name=c, quarter=k, value=shift + rng.normal(0, .5, 400)))
        t = q.by_luck(luck).set_index("claim")
        self.assertEqual(t.loc["killed"].tolist(), [100, 100, 100])
        self.assertEqual(t.loc["fly"].tolist(), [0, 0, 0])
        self.assertEqual(t.loc["switch"].tolist(), [100, 50, 50])
        self.assertLess(t.loc["shaky"].max(), 3)


class AccountTest(Both):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.own = tempfile.TemporaryDirectory()
        p = patch.object(q, "CACHE", Path(cls.own.name))
        p.start()
        cls.addClassCleanup(p.stop)
        cls.addClassCleanup(cls.own.cleanup)
        cls.w = pd.concat([lots(cls.m, 3), lots(cls.m2, 4)[[s for s in cls.m2.ids if s not in set(cls.m.ids)]]], axis=1)
        long = cls.w.rename_axis(index="day", columns="stock").stack().rename("balance").reset_index()
        long[long.stock.isin(cls.m.ids[:20])].to_pickle(Path(cls.own.name) / "database.pkl")
        long[~long.stock.isin(cls.m.ids[:20])].to_pickle(Path(cls.own.name) / "delisted.pkl")
        for who in q.GROUPS:
            assert q.prepare((who, FULL)) == (who, FULL)

    def test_prepare(self):
        """Marks of both groups are kept apart; the two rule sets of electronics share theirs."""
        for who, m in (("Q", self.m), ("E2", self.m), ("others", self.m2)):
            a = q.flags(who, FULL)
            self.assertEqual(a["ids"].tolist(), [str(s) for s in m.ids])
            want = q.margin(m, self.w)
            for k in ("now", "before", "week_before", "flat"):
                np.testing.assert_array_equal(a[k], want[k])
        x = pd.read_pickle(q.CACHE / f"cells_others_{FULL}.pkl")
        pd.testing.assert_frame_equal(x, q.cells(self.m2, self.w))

    def test_drawn(self):
        on, days = np.random.default_rng(1).random((50, 30)) < .4, self.m.days[:50]
        many = np.minimum(on.sum(axis=1), np.arange(50) % 5)
        a, b = q.drawn(on, many, days, 3, 1), q.drawn(on, many, days, 3, 2)
        np.testing.assert_array_equal(a.sum(axis=1), many)
        self.assertFalse((a & ~on).any() or (b & ~on).any())
        self.assertTrue((a != b).any())
        np.testing.assert_array_equal(a, q.drawn(on, many, days, 3, 1))
        total = sum(q.drawn(on, many, days, 3, n) for n in range(400))
        for d in (4, 9, 14):
            np.testing.assert_allclose(total[d][on[d]] / 400, many[d] / on[d].sum(), atol=.11)

    def test_left_out(self):
        for who, m in (("Q", self.m), ("others", self.m2)):
            z, a = r61.market(who, FULL, r60.NOW, "daily"), q.flags(who, FULL)
            on = r61.wanted(z)
            surged, some = q.left_out(z, a, 10, 7)
            self.assertGreater(surged.sum(), 5)
            for k, j in np.argwhere(on):
                now, before = self.w[m.ids[j]].iloc[z.t[k]], self.w[m.ids[j]].iloc[z.t[k] - 1]
                self.assertEqual(surged[k, j], bool(before >= 500 and now >= 1.1 * before - 1e-9))
            self.assertFalse((surged & ~on).any() or (some & ~on).any())
            np.testing.assert_array_equal(some.sum(axis=1), surged.sum(axis=1))
            self.assertTrue((some != surged).any())
            self.assertGreater(q.left_out(z, a, 7, 7)[0].sum(), surged.sum())

    def test_alarms(self):
        z, a = r61.market("Q", FULL, r60.NOW, "daily"), q.flags("Q", FULL)
        c, on = self.m.b.c.ffill().to_numpy(), r61.wanted(z)
        alarm, some = q.alarms(z, a, 15, 7)
        want, able = np.zeros(alarm.shape, bool), np.zeros(alarm.shape, bool)
        for d in range(5, len(self.m.days)):
            for j, s in enumerate(self.m.ids):
                fell = c[d, j] <= c[d - 5, j]
                want[d, j] = fell and self.w[s].iloc[d - 5] >= 500 and self.w[s].iloc[d] >= 1.15 * self.w[s].iloc[d - 5] - 1e-9
                able[d, j] = fell and on[(z.t <= d) & (z.t > d - 120), j].any()
        np.testing.assert_array_equal(alarm, want)
        self.assertFalse((some & ~able).any())
        np.testing.assert_array_equal(some.sum(axis=1), (want & able).sum(axis=1))
        self.assertTrue(some.sum() > 5 and (some != alarm).any() and (want & ~able).any())

    def test_a_stock_is_sold_on_the_morning_after(self):
        """An alarm sells what is held at the next open, not what is bought that morning; without one nothing changes."""
        z = r61.market("Q", FULL, r60.NOW, "daily")
        play = lambda alarm: (log := [], r52.accounts(z, q.ALL, 6, slots=3, loss=.9, fall=.9, log=log, alarm=alarm))
        plain_log, (equity, bought) = play(None)
        never, (same, _) = play(np.zeros((len(z.days), len(z.ids)), bool))
        np.testing.assert_array_equal(equity, same)
        always, (other, more) = play(np.ones((len(z.days), len(z.ids)), bool))
        sold, who, stock, day, _ = (np.concatenate([x[k] for x in always]) for k in range(5))
        done = sold < len(z.days)
        first = q.r52.first_sale(z.sell, len(z.days)) if hasattr(q.r52, "first_sale") else None
        self.assertTrue((sold[done] > day[done]).all())                                              # never on the day of the purchase
        if first is not None:
            np.testing.assert_array_equal(sold[done], first[day[done] + 1, stock[done]])               # and at the first open after it
        self.assertGreater(more.sum(), bought.sum())
        one = np.zeros((len(z.days), len(z.ids)), bool)                                              # one alarm for one stock on one evening
        a, b = (np.concatenate([x[k] for x in plain_log]) for k in (0, 3))
        s, w = (np.concatenate([x[k] for x in plain_log]) for k in (2, 1))
        pick = np.flatnonzero((a - b > 15) & z.sell[np.minimum(b + 8, len(z.days) - 1), s])[0]
        one[b[pick] + 7, s[pick]] = True
        changed, _ = play(one)
        x = pd.DataFrame({k: np.concatenate([r[i] for r in changed]) for i, k in enumerate(("sold", "who", "stock", "day"))})
        x = x[(x.who == w[pick]) & (x.stock == s[pick]) & (x.day == b[pick])]
        self.assertEqual(x.sold.tolist(), [b[pick] + 8])

    def test_by_alarm(self):
        alarm = np.zeros((10, 4), bool)
        alarm[3, 1] = alarm[5, 2] = True
        log = [(np.array([4, 4]), np.array([0, 1]), np.array([1, 2])), (np.array([6, 10]), np.array([0, 1]), np.array([2, 2]))]
        self.assertAlmostEqual(q.by_alarm(log, alarm), 200 / 3)                                    # the last one is still held

    def test_a_trial(self):
        """All ways of two settings, against accounts of their own."""
        cases = [dict(n=4, skip=7, sell=10) | r60.NOW | dict(slots=3, stop=10, day=1, hold=30), dict(n=9, skip=15, sell=20) | r60.NOW | dict(trail=22, growth=10, weeks=8, slots=2, day=4, hold=50)]
        with patch.object(r62, "N", 7):
            for who in q.WHO:
                got, w, key, grown = q.trial((who, FULL, cases, who == "E2"))
                ways = list(q.WAYS) if who == "E2" else list(q.WAYS)[1:]
                self.assertEqual((w, key, len(got), sorted(got.way.unique())), (who, FULL, 2 * len(ways) * 3, sorted(ways)))
                self.assertEqual(sorted(grown), sorted((way, x["n"]) for way in ways for x in cases))
                a = q.flags(who, FULL)
                for x in cases:
                    z = r61.market(who, FULL, x, r61.DAYS[x["day"]])
                    surged, some = q.left_out(z, a, x["skip"], x["n"])
                    alarm, any_day = q.alarms(z, a, x["sell"], x["n"])
                    for way in ways:
                        m = SimpleNamespace(**vars(z))
                        if way.startswith("skip"):
                            m.pool = z.pool & ~(surged if way == "skip" else some)
                            m.breakout = z.breakout & m.pool
                        log = []
                        equity, bought = r52.accounts(m, 127, 7, slots=x["slots"], hold=x["hold"], loss=x["stop"] / 100, fall=x["trail"] / 100, numbers=r62.lots, log=log, alarm=dict(sell=alarm, sell_random=any_day).get(way))
                        mine = got[(got.n == x["n"]) & (got.way == way)].set_index("segment")
                        pd.testing.assert_frame_equal(mine[["cagr", "mdd", "entries"]], r52.measure(z, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median())
                        pd.testing.assert_series_equal(grown[way, x["n"]], r52.quarters(z, equity), check_names=False)
                        self.assertEqual((mine.wanted.iloc[0], mine.out.iloc[0]), (r61.wanted(z).sum(), surged.sum() if way.startswith("skip") else 0))
                        self.assertAlmostEqual(mine.alarm.iloc[0], q.by_alarm(log, dict(sell=alarm, sell_random=any_day)[way]) if way.startswith("sell") else 0)

    def test_check(self):
        """Today's rules against the results of round 62; a changed number is noticed."""
        x = dict(n=4) | r60.NOW | dict(day=2, hold=40)
        with patch.object(r62, "N", 5):
            z = r61.market("others", FULL, x, "wed")
            mine = r52.measure(z, *q.played(z, x)).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index().assign(who="others", n=4, on=127)
            stored = pd.concat([mine, mine.assign(who="electronics", cagr=9), mine.assign(on=5, cagr=8), mine.assign(n=5, cagr=7)])
            for shift in (0, .5):
                with patch.object(r62, "read", lambda name: stored.assign(mdd=stored.mdd + shift * (stored.segment == "2024-26")) if name == "results" else None):
                    got = q.work(("others", FULL, [x], None))
                self.assertEqual((got["who"], got["account"], got["runs"]), ("others", FULL, 3))
                self.assertAlmostEqual(got["gap"], shift)

    def test_parts(self):
        """Every setting once for every rule set and span, today's rules only for E2, and ten settings again as a check."""
        a = q.parts(40)
        whole, some = [x for x in a if x[3] is not None], [x for x in a if x[3] is None]
        self.assertEqual(len(whole), 2 * 3 * 13)
        for who in q.WHO:
            for key in q.LABEL:
                self.assertEqual([r["n"] for x in whole if x[:2] == (who, key) for r in x[2]], list(range(1, 501)))
        self.assertEqual({x[0] for x in whole if x[3]}, {"E2"})
        self.assertEqual([(x[0], x[1], len(x[2])) for x in some], [(w, k, 10) for k in q.LABEL for w in ("Q", "others")])


def small_world(gain=None, sets=60, seed=2):
    """Results of all ways for made-up settings, and growth by year. gain: what a way adds in every stretch."""
    rng, gain, rows = np.random.default_rng(seed), gain or {}, []
    for who in q.WHO:
        for n in range(1, sets + 1):
            for p in ("2012-16", "2017-23", "2024-26", FULL):
                base, deep = rng.normal(20, 5), rng.normal(-30, 3)
                for way in q.WAYS:
                    g = gain.get((who, way, p), gain.get((way, p), gain.get(way, 0)))
                    rows.append(dict(who=who, way=way, n=n, segment=p, cagr=base + g + (rng.normal(0, .5) if way != "now" else 0), mdd=deep + gain.get(("deep", way), 0), entries=100 + 3 * len(way)))
    d = pd.DataFrame(rows)
    years = [str(y) for y in range(2012, 2027)]
    y = pd.concat([pd.DataFrame({way: 10 + gain.get(way, 0) * (1 + rng.normal(0, .3, 15)) + (0 if gain.get(way) else rng.normal(0, 1, 15)) * (way != "now") for way in q.WAYS}).assign(year=years, who=who) for who in q.WHO], ignore_index=True)
    return d, y


class GateTest(unittest.TestCase):
    def test_a_good_rule_passes(self):
        t = q.gates(*small_world(dict(skip=3, sell=3, skip_random=1)))
        self.assertEqual(len(t), 2 * 2 * 6)
        self.assertTrue(t.passed.all(), t)
        self.assertEqual(t.groupby(["rule", "who"]).gate.nunique().tolist(), [6] * 4)

    def test_every_gate_alone(self):
        """One condition is broken at a time; only that gate closes, and only for the rule set it belongs to."""
        good = dict(skip=3, sell=3)
        for broken, gate, who in ((dict(good, skip_random=5), "贏過隨便挑", ("Q", "E2")), (dict(good) | {("deep", "skip"): -1.2}, "回檔沒有變深", ("Q", "E2")), (dict(good) | {("others", "skip", "2012-16"): -1}, "換一群股票也有用", ("Q", "E2")),
                                  (dict(good) | {("Q", "skip", "2017-23"): -1}, "三個時期都沒有少賺", ("Q",)), (dict(good) | {("E2", "skip", FULL): -.3}, "大多數數字都賺更多", ("E2",))):
            t = q.gates(*small_world(broken))
            closed = {(r.rule, r.who, r.gate) for r in t[~t.passed].itertuples()}
            want = {("skip", w, gate) for w in who}
            self.assertTrue(want <= closed, (gate, closed))
            extra = {x for x in closed - want if x[2] != "贏過隨便挑"}                                   # the random twin is judged on the same stretch
            self.assertFalse(extra, (gate, extra))
            self.assertFalse(any(x[0] == "sell" for x in closed))
        d, y = small_world(good)
        y.loc[y.who == "Q", "skip"] = y[y.who == "Q"].now + np.where(np.arange(15) % 2, 5, -4.9)
        t = q.gates(d, y)
        self.assertEqual([(r.rule, r.who, r.gate) for r in t[~t.passed].itertuples()], [("skip", "Q", "不是碰巧")])

    def test_values(self):
        d, y = small_world(dict(skip=.2, sell=-1))
        t = q.gates(d, y).set_index(["rule", "who", "gate"]).value
        for rule in q.RULES:
            x = d.pivot(index=["who", "n", "segment"], columns="way", values="cagr")
            gap, twin = (x[rule] - x.now).unstack(), (x[rule] - x[f"{rule}_random"]).unstack()
            for who in ("Q", "E2"):
                self.assertAlmostEqual(t[rule, who, "大多數數字都賺更多"], 100 * (gap.loc[who][FULL] > 0).mean())
                self.assertAlmostEqual(t[rule, who, "三個時期都沒有少賺"], min(gap.loc[who][p].median() for p in q.SPANS))
                self.assertAlmostEqual(t[rule, who, "換一群股票也有用"], min(gap.loc["others"][p].median() for p in ("2012-16", FULL)))
                self.assertAlmostEqual(t[rule, who, "贏過隨便挑"], min(twin.loc[who][p].median() for p in ("2012-16", FULL)))
                g = y[y.who == who]
                self.assertAlmostEqual(t[rule, who, "不是碰巧"], 100 * r61.flipped(g[rule] - g.now))

    def test_middles(self):
        d, _ = small_world(dict(skip=2, sell=-1, sell_random=-3))
        t = q.middles(d).set_index(["way", "base", "who", "segment"])
        self.assertEqual(len(t), 6 * 3 * 4)
        x = d.pivot(index=["who", "n", "segment"], columns="way", values=["cagr", "entries"])
        for (way, base, who, p), r in t.iterrows():
            v = (x["cagr"][way] - x["cagr"][base]).xs((who, p), level=("who", "segment"))
            self.assertAlmostEqual(r.cagr, v.median())
            self.assertAlmostEqual(r.better, 100 * (v > 0).mean())
            self.assertEqual(r.entries, 3 * (len(way) - len(base)))

    def test_by_size_and_touched(self):
        d, _ = small_world()
        z = pd.DataFrame(dict(n=range(1, 61), skip=np.tile([7, 10, 15], 20), sell=np.repeat([10, 15, 20], 20)))
        d.loc[(d.way == "skip") & d.n.isin(z.n[z.skip == 15]), "cagr"] += 40
        t = q.by_size(d, z).set_index(["rule", "who", "segment", "size"]).cagr
        self.assertEqual(len(t), 2 * 3 * 4 * 3)
        self.assertGreater(t["skip", "Q", FULL, 15], 38)
        self.assertLess(abs(t["skip", "Q", FULL, 7]), 1)
        x = pd.DataFrame([dict(who="Q", way=way, n=n, account=k, segment=p, wanted=50 * n, out=n * 5 if way.startswith("skip") else 0, alarm=n * 1. if way.startswith("sell") else 0, cagr=1.) for way in q.WAYS for n in (1, 3) for k, ps in (("2012-16", ["2012-16"]), (FULL, [FULL, "2017-23"])) for p in ps])
        t = q.touched(x).set_index(["way", "account"])
        self.assertEqual((len(t), t.left["skip", FULL], t.alarm["sell", FULL], t.wanted["sell", "2012-16"], t.left["sell", FULL]), (8, 10, 2, 100, 0))

    def test_growth(self):
        """Today's rules of Q and outside electronics are taken from round 62, those of E2 from this round."""
        rng, names = np.random.default_rng(4), [f"{y}Q{k}" for y in range(2012, 2015) for k in range(1, 5)]
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b, patch.object(q, "CACHE", Path(a)), patch.object(r62, "CACHE", Path(b)):
            old, new = {}, {}
            for who in ("electronics", "others"):
                old[who] = pd.DataFrame(rng.normal(size=(12, 4)), names, pd.MultiIndex.from_product([[1, 2], [0, 127]]))
                old[who].to_pickle(Path(b) / f"quarters_{who}.pkl")
            for who in q.WHO:
                ways = [w for w in q.WAYS if who == "E2" or w != "now"]
                new[who] = pd.DataFrame(rng.normal(size=(12, 2 * len(ways))), names, pd.MultiIndex.from_product([ways, [1, 2]]))
                new[who].to_pickle(Path(a) / f"quarters_{who}.pkl")
            y = q.yearly()
        self.assertEqual((len(y), y.year.unique().tolist()), (9, ["2012", "2013", "2014"]))
        for who, source in (("Q", old["electronics"].xs(127, axis=1, level=1)), ("others", old["others"].xs(127, axis=1, level=1)), ("E2", new["E2"]["now"])):
            np.testing.assert_allclose(y[y.who == who].now, 100 * source.mean(axis=1).to_numpy().reshape(3, 4).sum(axis=1))
            np.testing.assert_allclose(y[y.who == who].sell_random, 100 * new[who]["sell_random"].mean(axis=1).to_numpy().reshape(3, 4).sum(axis=1))

    def test_old_accounts(self):
        t = pd.DataFrame([dict(segment=FULL, cagr=c, mdd=-1., entries=5, who=w, n=1, on=on) for w, on, c in (("electronics", 127, 1.), ("others", 127, 2.), ("electronics", 0, 3.))])
        with patch.object(r62, "read", lambda name: t):
            got = q.old_accounts()
        self.assertEqual(got[["who", "way", "cagr"]].to_numpy().tolist(), [["Q", "now", 1.], ["others", "now", 2.]])


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 15

    def saved(self, name, *keys):
        with open(q.OUT / f"{name}.csv", encoding="utf-8-sig", newline="") as file:
            return {tuple(r[k] for k in keys) if len(keys) > 1 else r[keys[0]]: r for r in csv.DictReader(file)}

    def test_picture_and_tables(self):
        claims = pd.DataFrame([
            dict(name=c, who=w, value=.2 if w == "electronics" else -.1, low=-.2, high=.5, side="對" if c == "shaky" else "看不出來")
            for c in q.CLAIMS for w in q.GROUPS
        ])
        answers = pd.DataFrame([dict(claim=c, answer="說對了" if c == "shaky" else "看不出來") for c in q.CLAIMS])
        fig = h.picture(claims, answers)
        self.assertEqual(fig.count('<div class="row"'), 4)
        self.assertIn("融資暴增，之後震盪變大（說對了）", fig)
        with self.assertRaises(AssertionError):
            h.picture(claims.assign(high=2.0), answers)
        rows = h.claim_rows(claims, answers)
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[3][1], "說對了")

    def test_report_numbers_match_csv(self):
        text = self.text()
        ans = self.saved("answers", "claim")
        claims = self.saved("claims", "name", "who")
        against = self.saved("against", "way", "base", "who", "segment")
        gates = pd.read_csv(q.OUT / "gates.csv", encoding="utf-8-sig")
        same62 = pd.read_csv(q.OUT / "same_as_62.csv", encoding="utf-8-sig")
        for c, label in h.SAY.items():
            e, o = claims[c, "electronics"], claims[c, "others"]
            e_str = f"{float(e['value']):+.2f}".replace("-", "−")
            o_str = f"{float(o['value']):+.2f}".replace("-", "−")
            self.assertIn(f"| {label} | {ans[c]['answer']} | {e_str} 點", text)
            self.assertIn(f"{o_str} 點", text)
        for who, title in h.WHO_NAME.items():
            for way in ("skip", "skip_random", "sell", "sell_random"):
                r = against[way, "now", who, "2017-26"]
                val = f"{float(r['cagr']):+.1f}".replace("-", "−")
                self.assertIn(f"| {title}，{q.WAYS[way]} |", text)
                self.assertIn(f"{val} 點", text)
        self.assertEqual(int(gates.passed.sum()), 1)
        self.assertIn("1／6", text)
        self.assertIn(f"跑 {int(same62.runs.sum())} 種情況和第六十二輪存檔完全相同", text)
        for phrase in ("融資暴增沒有必殺", "現行做法不改", "不是融資害的", "兩群都說反", "個股融資變化不再重測"):
            self.assertIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
