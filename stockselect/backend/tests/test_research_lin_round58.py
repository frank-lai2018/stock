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

import research_lin_round58 as q
import research_lin_round58_fetch as fetch
import research_lin_round58_html as h
from test_research_lin_round52 import market, small, slowly
from test_research_lin_round53 import Report

r52, r57 = q.r52, q.r57
DAYS = [("a", "2017-01-01", "2017-05-01"), ("b", "2017-01-01", "2017-09-01")]


def part(text):
    return pd.Period(text)


def lively():
    """The small market of round 52 with many more candidates, half of its stocks on the list."""
    m, rng = SimpleNamespace(**vars(small())), np.random.default_rng(8)                         # a copy: the small market itself stays as it is
    draw = lambda share: m.pool & (rng.random(m.pool.shape) < share)
    m.breakout, m.revenue, m.pattern = draw(.4), draw(.6), draw(.7)
    m.core, m.seeded, m.above = np.arange(len(m.ids)) % 2 == 0, np.arange(len(m.ids)) % 8 == 0, np.ones_like(m.above)
    return m


def table(values, quarters, stocks):
    """Quarters by stocks from {(quarter, stock): value}."""
    x = pd.DataFrame(np.nan, index=quarters, columns=stocks)
    for (quarter, stock), v in values.items():
        x.loc[part(quarter), stock] = v
    return x


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes()).hexdigest(), "6f09d0b0c43115ca6a6163dc8dbea26912fc1bdfc292be93453c3f8db330dc8e")

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for words in ("兩個都比去年同一季高", "變成 256 種", "每種組合 300 個帳戶", "99% 範圍整段大於零", "60 季各算一次抽樣，95% 範圍", "1,000 種順序至少 75%", "沒有深超過 1 點", "做 200 次", "贏過其中 95%", "500 份隨機名單", "500 次「隨機留下一半公司」", "各 100 種順序", "至少八成變好",
                      "期限過後四週內", "1 個百分點以上", "底池前三分之一", "八種組合", "兩群各做 200 次", "每群不能超過 5%"):
            self.assertIn(words, text)
        self.assertEqual((q.N, q.MANY, q.SETS, q.LISTS, q.FEW, q.SHARE, q.BEATEN, q.LISTED, q.DEEPER, q.LEVEL, q.RANGE, q.NEW, len(q.SOME), 2 ** len(q.RULES)), (300, 1000, 200, 500, 100, 75, 95, 80, 1, .01, .05, 28, 8, 256))
        self.assertEqual((q.RULES[:7], q.RULES[7], q.MARGIN, q.GOOD), (r52.RULES, "margin", 128, ("站得住", "可能有用")))


class PageTest(unittest.TestCase):
    PAGE = """<table><tr class=h><th>公司<br>代號</th><th>公司名稱</th><th>營業收入</th><th>營業成本</th><th>營業毛利(毛損)</th><th>營業淨利(淨損)</th></tr>
      <tr><td>1101</td><td>甲 &amp; 乙</td><td align=right> 1,000 </td><td>800</td><td>200</td><td>-50</td></tr><tr><td>1102</td><td>丙</td><td>--</td><td>1</td><td>2</td><td>3</td></tr><tr><td>合計</td><td></td><td>9</td><td>9</td><td>9</td><td>9</td></tr><tr><td>1103</td><td>少一格</td></tr></table>
      <table><tr><th>公司代號</th><th>公司名稱</th><th>利息淨收益</th><th>營業費用</th></tr><tr><td>2801</td><td>某銀</td><td>5</td><td>6</td></tr></table>"""

    def test_reports_before_2013(self):
        """A bank has a report without a gross profit: it is there, but its figures are unknown."""
        got = fetch.parse_page(self.PAGE, "t51sb13")
        self.assertEqual([g[0] for g in got], ["1101", "1102", "2801"])
        self.assertEqual(got[0][1:], (1000, 200, -50))
        self.assertTrue(np.isnan(got[1][1]) and got[1][2:] == (2, 3) and np.isnan(got[2][1:]).all())
        self.assertEqual(fetch.companies(self.PAGE), 4)

    def test_margins_since_2013(self):
        page = "<tr><td>公司代號</td><td>公司名稱</td><td>營業收入<br>(百萬元)</td><td>毛利率(%)<br>(營業毛利)/(營業收入)</td><td>營業利益率(%)</td></tr><tr><td>2330</td><td>台積電</td><td>1,234.56</td><td>47.10</td><td>-3.5</td></tr>"
        self.assertEqual(fetch.parse_page(page, "t163sb06"), [("2330", 1234.56, 47.1, -3.5)])

    def test_every_page(self):
        jobs = fetch.jobs()
        self.assertEqual((len(jobs), len(set(jobs)), jobs[-1]), (158, 158, ("t163sb06", "otc", 115, 3)))
        self.assertEqual({(t, y) for t, _, y, _ in jobs if t != "t163sb06"}, {(t, y) for t in ("t51sb13", "t51sb08") for y in (99, 100, 101)})
        self.assertNotIn(("t163sb06", "sii", 115, 4), jobs)


class MarginTest(unittest.TestCase):
    def rows(self, stock, year, *figures):
        return [dict(stock=stock, year=year, season=s, revenue=a, gross=b, operating=c) for s, a, b, c in figures]

    def test_quarters_from_the_year_so_far(self):
        x = pd.DataFrame(self.rows("a", 2011, (1, 100, 10, 5), (2, 250, 40, 10), (3, 400, 40, 8), (4, 600, 100, 20)) + self.rows("b", 2011, (1, 7, 1, 1), (3, 9, 2, 2), (4, 10, 3, 3)) + self.rows("b", 2011, (1, 8, 4, 4)))
        got = q.singles(x).set_index(["stock", "season"])[list(q.PARTS)]
        self.assertEqual(got.loc["a"].to_numpy().tolist(), [[100, 10, 5], [150, 30, 5], [150, 0, -2], [200, 60, 12]])
        self.assertEqual(got.loc[("b", 1)].tolist(), [8, 4, 4])                                # the later entry counts
        self.assertTrue(got.loc[("b", 2)].isna().all() and got.loc[("b", 3)].isna().all())     # without the second quarter nothing is known about the third
        self.assertEqual(got.loc[("b", 4)].tolist(), [1, 1, 1])
        self.assertEqual(set(q.singles(x).quarter), {part(f"2011Q{k}") for k in range(1, 5)})

    def test_no_margin_without_revenue(self):
        x = pd.DataFrame([("a", "2015Q1", 200., 50., -10.), ("b", "2015Q1", 0., 5., 1.), ("c", "2015Q1", -3., 5., 1.), ("d", "2015Q1", 10., np.nan, 1.)], columns=["stock", "quarter", *q.PARTS])
        gross, operating = q.ratios(x)
        self.assertEqual((gross.loc["2015Q1", "a"], operating.loc["2015Q1", "a"], list(gross.columns)), (25, -5, ["a", "d"]))
        self.assertTrue(np.isnan(gross.loc["2015Q1", "d"]) and operating.loc["2015Q1", "d"] == 10)

    def files(self):
        """Every company shows one way in which two quarters can or cannot be compared."""
        quarters, stocks = pd.period_range("2010Q1", "2015Q4", freq="Q"), ["both", "alone", "part", "mixed", "gone", "filed", "half", "new"]
        a, b = ("2010Q1", "2011Q1")
        group = {(a, "both"): 10, (b, "both"): 13, (b, "part"): 90, (b, "mixed"): 50, (a, "half"): 1, (b, "half"): 2, ("2012Q1", "both"): 20, ("2012Q4", "both"): 25}
        alone = {(a, "alone"): 5, (b, "alone"): 4, (a, "both"): 70, (b, "both"): 1, (a, "part"): 30, (b, "part"): 31, (a, "mixed"): 40, (a, "half"): 6, (b, "half"): 9, ("2012Q1", "alone"): 8, ("2012Q1", "filed"): 8, ("2012Q4", "alone"): 7}
        since = {("2013Q1", s): 28 for s in ("both", "alone", "filed", "new")} | {("2014Q1", s): 30 for s in ("both", "new")}
        before, gone = {(a, "gone"): 10, (b, "gone"): 12, ("2012Q1", "gone"): 5}, {("2013Q1", "gone"): 40, ("2014Q1", "gone"): 44}
        s = {k: [table(v, quarters, stocks), table(v, quarters, stocks) * 2] for k, v in dict(group=group, alone=alone, since=since, gone_before=before, gone=gone).items()}
        s["group"][1].loc[part(a), "half"] = np.nan                                            # its operating margin is missing in the consolidated report
        s["group"].append(table({("2012Q3", "filed"): 1, ("2012Q1", "both"): 1}, quarters, stocks))
        return s

    def test_always_on_one_basis(self):
        gross, operating = q.change(self.files())
        at = lambda quarter: gross.loc[part(quarter)].dropna().to_dict()
        self.assertEqual(at("2011Q1"), dict(both=3, alone=-1, part=1, gone=2, half=3))         # part and half fall back on the company alone, mixed has no pair
        self.assertEqual(at("2013Q1"), dict(both=8, alone=20))                                 # filed once published a consolidated report, new has no year before, gone only had the company alone
        self.assertEqual(at("2014Q1"), dict(both=2, new=2, gone=4))
        self.assertEqual(at("2012Q1"), dict(both=7, alone=4, gone=-7))
        self.assertEqual(int(gross.notna().sum().sum()), 5 + 3 + 2 + 3)
        pd.testing.assert_frame_equal(operating, 2 * gross)

    def test_against_the_quarter_before(self):
        gross, _ = q.change(self.files(), 1)
        self.assertEqual(gross.loc[part("2013Q1")].dropna().to_dict(), dict(both=3, alone=21))
        self.assertEqual(int(gross.notna().sum().sum()), 2)

    def test_sources(self):
        official = pd.DataFrame([dict(table=t, stock=s, year=2012, season=k, revenue=100. * k, gross=g * k, operating=o * k) for t, s, g, o in ((q.GROUP, "a", 30., 10.), (q.ALONE, "a", 50., 20.), (q.ALONE, "b", 40., 5.), ("t163sb06", "a", 1., 1.), (q.GROUP, "bank", np.nan, np.nan)) for k in range(1, 5)])
        base = pd.DataFrame([("a", "2012-12-31", 10., 5., 5.), ("a", "2013-03-31", 10., 4., 2.), ("b", "2013-06-30", 10., 1., -1.)], columns=["stock", "quarter", *q.PARTS])
        gone = pd.DataFrame([("z", "2012-12-31", 10., 5., 5.), ("z", "2013-03-31", 10., 4., 2.)], columns=["stock", "quarter", "Revenue", "GrossProfit", "OperatingIncome"])
        with patch.object(pd, "read_pickle", lambda p: dict(official=official, database=base, delisted=gone)[Path(p).stem]):
            s = q.sources()
        self.assertEqual({k: len(v) for k, v in s.items()}, dict(group=3, alone=2, since=2, gone_before=2, gone=2))
        cell = lambda name, k, quarter, stock: s[name][k].loc[part(quarter), stock]
        self.assertEqual([cell("group", k, "2012Q3", "a") for k in (0, 1)] + [cell("alone", 0, "2012Q3", "a"), cell("alone", 1, "2012Q2", "b")], [30, 10, 50, 5])
        self.assertTrue(np.isnan(cell("since", 0, "2012Q4", "a")) and cell("since", 0, "2013Q1", "a") == 40 and cell("since", 1, "2013Q2", "b") == -10)      # the database only from 2013 on
        self.assertTrue(cell("gone_before", 0, "2012Q4", "z") == 50 and np.isnan(cell("gone_before", 0, "2013Q1", "z")) and cell("gone", 0, "2013Q1", "z") == 40 and np.isnan(cell("gone", 0, "2012Q4", "z")))
        self.assertTrue(cell("group", 2, "2012Q1", "bank") > 0 and np.isnan(cell("group", 0, "2012Q1", "bank")) and np.isnan(cell("group", 2, "2012Q1", "b")))
        self.assertTrue(all(x.shape == s["group"][0].shape and x.columns.equals(s["group"][0].columns) for v in s.values() for x in v))

    def test_known_after_the_last_day(self):
        self.assertEqual([f"{q.deadline(part(k)):%Y-%m-%d}" for k in ("2012Q1", "2012Q2", "2012Q3", "2012Q4", "2013Q1", "2013Q2", "2026Q3")], ["2012-05-15", "2012-09-13", "2012-11-14", "2013-03-31", "2013-05-15", "2013-08-14", "2026-11-14"])
        quarters = pd.period_range("2016Q1", "2017Q4", freq="Q")
        at, age = q.newest(pd.to_datetime(["2017-03-31", "2017-04-01", "2017-05-15", "2017-05-16", "2017-08-10", "2017-12-28"]), quarters)
        self.assertEqual([str(quarters[k]) for k in at], ["2016Q3", "2016Q4", "2016Q4", "2017Q1", "2017Q1", "2017Q3"])      # on the last day itself nothing is known yet
        self.assertEqual(age.tolist(), [137, 1, 45, 1, 87, 44])
        with self.assertRaises(AssertionError):
            q.newest(pd.to_datetime(["2016-05-15"]), quarters)

    def test_ways_to_say_that_margins_rise(self):
        quarters = pd.period_range("2013Q1", "2014Q4", freq="Q")
        g = pd.DataFrame(dict(a=[10., 10, 10, 10, 12, 9, 11, 10.5], b=[1., 1, 1, 1, 1, 1, 1, np.nan]), index=quarters)
        o = pd.DataFrame(dict(a=[5., 5, 5, 5, 6, 6, 5.5, 5.4], b=[1., 1, 1, 1, 1, 2, 1, 1]), index=quarters)
        empty = pd.DataFrame(np.nan, index=pd.period_range("2010Q1", "2014Q4", freq="Q"), columns=["a", "b"])
        s = dict(group=(empty, empty, empty), alone=(empty, empty), gone_before=(empty, empty), since=(g.reindex(empty.index), o.reindex(empty.index)), gone=(empty, empty))
        with patch.object(q, "sources", lambda: s):
            x = q.looks()
        line = lambda name, stock="a": x[name].loc["2014Q1":"2014Q4", stock].tolist()
        self.assertEqual({k: line(k) for k in ("main", "gross", "operating", "point", "quarter")}, dict(main=[1, 0, 1, 1], gross=[1, 0, 1, 1], operating=[1, 1, 1, 1], point=[1, 0, 0, 0], quarter=[1, 0, 0, 0]))
        self.assertTrue(np.isnan(line("twice")[0]) and line("twice")[1:] == [0, 0, 1])
        self.assertTrue(line("main", "b")[:3] == [0, 0, 0] and np.isnan(line("main", "b")[3]) and np.isnan(line("gross", "b")[3]))      # no higher is not higher; one missing figure makes both unknown
        self.assertEqual(line("level"), [12, 9, 11, 10.5])
        self.assertTrue(x["main"].loc[:"2013Q4"].isna().all().all())

    def test_marks_of_every_evening(self):
        """Six stocks in another order than in the table; the level is measured against the pool of the evening."""
        ids = np.array(["f", "e", "d", "c", "b", "a"])
        days = pd.bdate_range("2017-05-01", "2017-06-30")
        t = np.flatnonzero(days.weekday == 3)
        pool = np.ones((len(t), 6), bool)
        pool[:, 0] = False
        m = SimpleNamespace(days=days, t=t, ids=ids, pool=pool)
        quarters = pd.period_range("2016Q3", "2017Q1", freq="Q")
        main = pd.DataFrame([[1, 0, np.nan, 1, 0], [1, 1, 1, 0, 0], [0, 1, np.nan, 1, 1.]], quarters, list("abcde"))
        level = pd.DataFrame([[1, 2, 3, 4, np.nan]] * 3, quarters, list("abcde"), dtype=float).assign(f=0.)
        with tempfile.TemporaryDirectory() as d, patch.object(q, "CACHE", Path(d)), patch.object(q, "LABEL", dict(k=0)), patch.object(q, "looks", lambda: dict(main=main, level=level)), patch.object(r57, "load", lambda who, key: m):
            q.prepare()
            with np.load(Path(d) / "marks_others_k.npz") as f:
                x = {k: f[k] for k in f.files}
        for k, i in enumerate(t):
            row = 2 if days[i] > pd.Timestamp("2017-05-15") else 1
            np.testing.assert_array_equal(x["main"][k], [np.nan, *main.iloc[row][["e", "d", "c", "b", "a"]]])
            self.assertEqual(x["age"][k], (days[i] - (pd.Timestamp("2017-05-15") if row == 2 else pd.Timestamp("2017-03-31"))).days)
        np.testing.assert_array_equal(x["level"][0], [0, np.nan, 1, 0, 0, 0])                      # above 3, the limit of the highest third of 1 to 4; f is not in the pool


    def test_marks_are_read_from_the_right_file(self):
        """Electronics that are still listed have the marks of all electronics."""
        with tempfile.TemporaryDirectory() as d, patch.object(q, "CACHE", Path(d)):
            for who, x in (("electronics", [[1., 0, np.nan]]), ("others", [[0., 1, 1]])):
                np.savez(Path(d) / f"marks_{who}_k.npz", main=np.array(x), age=np.array([3]))
            q.marks.cache_clear()
            self.addCleanup(q.marks.cache_clear)
            self.assertEqual({who: q.rising(who, "k").tolist() for who in q.GROUPS}, dict(electronics=[[True, False, False]], others=[[False, True, True]], survivors=[[True, False, False]]))
            self.assertEqual(q.marks("others", "k")["age"].tolist(), [3])


class AccountTest(unittest.TestCase):
    def setUp(self):
        self.m = lively()
        self.up = np.random.default_rng(5).random(self.m.pool.shape) < .6
        for p in (patch.object(r57, "load", lambda who, key: self.m), patch.object(q, "rising", lambda who, key: self.up), patch.object(r52, "stretches", lambda key: DAYS)):
            p.start()
            self.addCleanup(p.stop)

    def test_the_eighth_rule(self):
        got = q.job(("electronics", q.FULL, 41, 5))
        x = r57.narrowed(self.m, self.up)
        equity, bought = r52.accounts(x, 41, 5)
        pd.testing.assert_frame_equal(got["rows"], r52.measure(x, equity, bought))
        pd.testing.assert_series_equal(got["quarters"], r52.quarters(x, equity))
        self.assertFalse(np.array_equal(equity, r52.accounts(self.m, 41, 5)[0]))

    def test_three_forms(self):
        for rule in q.STRATEGIES:
            m = q.market(rule, q.FULL)
            choice = m.core if rule == "E2" else m.pattern
            (a, i), (b, j), (c, k) = (q.changed(m, self.up, way) for way in q.WAYS)
            self.assertIs(a, m)
            for n in range(len(m.t)):
                base = m.pool[n] & m.breakout[n] & (choice if rule == "E2" else choice[n])
                np.testing.assert_array_equal(r52.chosen(a, n, i), base & m.revenue[n])
                np.testing.assert_array_equal(r52.chosen(b, n, j), base & m.revenue[n] & self.up[n])
                np.testing.assert_array_equal(r52.chosen(c, n, k), base & self.up[n])
            self.assertEqual((i, j, k), (127, 127, 125))
        with patch.object(q, "MANY", 6):
            x = q.trial(("E2", q.FULL, "swap"))
        want = r57.narrowed(r52.official(self.m), self.up)
        pd.testing.assert_frame_equal(x.drop(columns=["rule", "way"]), r52.measure(want, *r52.accounts(want, 125, 6)))
        self.assertEqual((set(x.rule), set(x.way)), ({"E2"}, {"swap"}))

    def test_random_deletions_keep_the_number(self):
        for on in (q.ALL, 125):
            keep = q.dealt(self.m, self.up, on, np.random.default_rng(1))
            moved = 0
            for k in range(len(self.m.t)):
                c = r52.chosen(self.m, k, on)
                self.assertEqual((keep[k] & c).sum(), (self.up[k] & c).sum())
                self.assertFalse((keep[k] & ~c).any())
                moved += (keep[k] & c & ~self.up[k]).sum()
            self.assertGreater(moved, 5)
        np.testing.assert_array_equal(q.dealt(self.m, np.ones_like(self.up), q.ALL, np.random.default_rng(1)), np.array([r52.chosen(self.m, k, q.ALL) for k in range(len(self.m.t))]))

    def test_the_real_rule_among_the_random_ones(self):
        with patch.object(q, "FEW", 5):
            x = q.deleted(("Q", q.FULL, "add", -1, 3)).set_index(["set", "segment"])
            again = q.deleted(("Q", q.FULL, "add", 1, 1)).set_index(["set", "segment"])
        m = r57.narrowed(self.m, self.up)
        want = r52.measure(m, *r52.accounts(m, q.ALL, 5)).groupby("segment").cagr.median()
        self.assertAlmostEqual(x.cagr[-1, "b"], want["b"])
        self.assertEqual((sorted({k for k, _ in x.index}), len({round(x.cagr[k, "b"], 9) for k in (-1, 0, 1)})), ([-1, 0, 1], 3))
        self.assertEqual(x.cagr[1, "b"], again.cagr[1, "b"])                                       # every set has its own numbers, wherever it is worked out
        with patch.object(q, "FEW", 5):
            y = q.deleted(("E2", q.FULL, "swap", -1, 2)).set_index(["set", "segment"])
        m = r57.narrowed(r52.official(self.m), self.up)
        want = r52.measure(m, *r52.accounts(m, 125, 5)).groupby("segment")[["cagr", "entries"]].median()
        np.testing.assert_allclose(y.loc[(-1, "b"), ["cagr", "entries"]].to_numpy(float), want.loc["b"].to_numpy(float))
        self.assertNotAlmostEqual(y.cagr[0, "b"], y.cagr[-1, "b"])

    def test_other_lists(self):
        m = self.m
        signals = (m.breakout & m.revenue & m.above[m.t][:, None]).sum(axis=0)
        for n in range(4):
            on = q.listed(m, "E2", n)
            turn = np.random.default_rng([58, 3, 1, 1, n]).permutation(len(m.ids))
            last = next(j for j in turn[::-1] if on[j])
            self.assertGreaterEqual(signals[on].sum(), signals[m.core].sum())
            self.assertLess(signals[on].sum() - signals[last], signals[m.core].sum())
            self.assertEqual(q.listed(m, "Q", n).sum(), len(m.ids) // 2)
        self.assertFalse(np.array_equal(q.listed(m, "Q", 1), q.listed(m, "Q", 2)))
        with patch.object(q, "FEW", 5):
            x = q.lists(("E2", q.FULL, 2, 1)).set_index(["way", "segment"])
            y = q.lists(("Q", q.FULL, 2, 1)).set_index(["way", "segment"])
        on = q.listed(m, "E2", 2)
        base = SimpleNamespace(**vars(m) | dict(core=on))
        base = r52.official(base)
        a, b = (r52.measure(z, *r52.accounts(z, bit, 5)).set_index(["segment", "seed"]) for z, bit in ((base, 127), (r57.narrowed(base, self.up), 125)))
        self.assertAlmostEqual(x.more["swap", "b"], (b.cagr - a.cagr)["b"].median())
        self.assertAlmostEqual(x.deeper["swap", "b"], (b.mdd - a.mdd)["b"].median())
        self.assertEqual((x.companies["add", "a"], y.companies["add", "a"], len(x), len(y)), (on.sum(), len(m.ids) // 2, 4, 4))
        half = r57.narrowed(m, np.broadcast_to(q.listed(m, "Q", 2), m.pool.shape))
        a, b = (r52.measure(z, *r52.accounts(z, 127, 5)).set_index(["segment", "seed"]) for z in (half, r57.narrowed(half, self.up)))
        self.assertAlmostEqual(y.more["add", "b"], (b.cagr - a.cagr)["b"].median())


class StockTest(unittest.TestCase):
    def setUp(self):
        self.m = lively()
        self.m.above = small().above
        rng = np.random.default_rng(6)
        self.x = np.where(rng.random(self.m.pool.shape) < .1, np.nan, (rng.random(self.m.pool.shape) < .5).astype(float))

    def test_every_evening_by_hand(self):
        m, x = self.m, self.x
        got, r, n = q.evenings(m, x), r52.afterwards(m, 40), 0
        for k, i in enumerate(m.t):
            if not m.above[i] or i + 41 >= len(m.days):
                continue
            row, j = got.iloc[n], [s for s in range(len(m.ids)) if m.pool[k, s] and x[k, s] == x[k, s]]
            n += 1
            self.assertEqual((row.day, row.stocks), (m.days[i + 1], len(j)))
            y, up, sold = r[k, j], x[k, j] == 1, m.revenue[k, j]
            part = lambda on: y[on].mean() - y.mean() if on.any() else np.nan
            for name, on in (("both", up & sold), ("only_revenue", ~up & sold), ("only_margin", up & ~sold), ("neither", ~up & ~sold)):
                np.testing.assert_allclose(row[name], part(on))
            np.testing.assert_allclose(row.gap, y[up].mean() - y[~up].mean())
            columns = np.column_stack([m.breakout[k, j], sold, m.pattern[k, j], m.tier[k, j], up]).astype(float)
            fine = [c for c in range(5) if (columns[:, c] > 0).sum() >= 3 and (columns[:, c] == 0).sum() >= 3]
            b = np.linalg.lstsq(np.column_stack([np.ones(len(j)), columns[:, fine]]), y, rcond=None)[0]
            np.testing.assert_allclose(row[list(np.array(q.PICKS)[fine])].to_numpy(float), b[1:], atol=1e-8)
            self.assertAlmostEqual(row.market, y.mean())
        self.assertEqual(n, len(got))
        self.assertGreaterEqual(n, 10)

    def test_random_marks(self):
        m, x = self.m, self.x
        a, b, again = (q.evenings(m, x, seed=s) for s in (1, 2, 1))
        pd.testing.assert_frame_equal(a, again)
        self.assertFalse(np.allclose(a.margin.fillna(0), b.margin.fillna(0)))
        pd.testing.assert_series_equal(a.stocks, q.evenings(m, x).stocks)
        with patch.object(q, "LABEL", dict(k=0)), patch.object(r57, "load", lambda who, key: m), patch.object(q, "marks", lambda who, key: dict(main=x)):
            f = q.fakes(("others", 1, 2))
        self.assertEqual((f["set"].tolist(), set(f.key), set(f.who)), ([1, 2], {"margin"}, {"others"}))
        self.assertAlmostEqual(f.value.iloc[1], b.margin.mean())

    def test_views(self):
        m, x = self.m, self.x
        age = np.arange(len(m.t)) * 7 % 90
        with patch.object(r57, "load", lambda who, key: m), patch.object(q, "marks", lambda who, key: {k: x if k != "gross" else 1 - x for k in ("main", "quarter", "twice", "gross", "operating", "point", "level")} | dict(age=age)):
            got = {tag: q.looked(("others", q.FULL, tag)).drop(columns=["who", "what"]) for tag in q.VIEWS}
        pd.testing.assert_frame_equal(got["main"], q.evenings(m, x))
        pd.testing.assert_frame_equal(got["hold20"], q.evenings(m, x, 20))
        pd.testing.assert_frame_equal(got["hold60"], q.evenings(m, x, 60))
        pd.testing.assert_frame_equal(got["below"], q.evenings(m, x, above=False))
        np.testing.assert_allclose(got["gross"].gap, -got["main"].gap)
        pd.testing.assert_frame_equal(pd.concat([got["new"], got["old"]]).sort_values("day").reset_index(drop=True), got["main"])
        late = {m.days[i + 1] for k, i in enumerate(m.t) if age[k] > 28}
        self.assertTrue(set(got["old"].day) <= late and not set(got["new"].day) & late and len(got["new"]) > 2)


class ShareTest(unittest.TestCase):
    def test_seven_rules_as_in_round_52(self):
        v = np.random.default_rng(1).normal(size=(128, 3))
        np.testing.assert_allclose(q.shares(v), r52.shares(v))
        np.testing.assert_allclose(q.contexts(v[:, 0]), r52.contexts(v[:, 0]))

    def test_eight_rules(self):
        gain = np.array([1, 2, 3, 4, 5, 6, 7, 8.])
        v = np.array([sum(gain[k] for k in range(8) if s >> k & 1) for s in range(256)])
        np.testing.assert_allclose(q.shares(v), gain)
        self.assertEqual(q.contexts(v).shape, (8, 128))
        w = np.random.default_rng(2).normal(size=256)
        self.assertAlmostEqual(q.shares(w).sum(), w[255] - w[0])
        for k in (1, 7):
            np.testing.assert_allclose(sorted(q.contexts(w)[k]), sorted(w[s | 1 << k] - w[s] for s in range(256) if not s >> k & 1))
        both = np.array([10. * (s >> 7 & 1 and s >> 1 & 1) for s in range(256)])                   # two rules that only work together share what they bring
        np.testing.assert_allclose(q.shares(both), [0, 5, 0, 0, 0, 0, 0, 5])

    def quarterly(self, gains, shake=0.):
        """Quarterly growth of all combinations: every rule adds its own amount per quarter in the three periods."""
        quarters = [f"{y}Q{k}" for y in range(2012, 2027) for k in range(1, 5)]
        era = pd.Series(r52.span_of(quarters)).map({p: n for n, p in enumerate(q.SPANS)}).to_numpy()
        on = np.array([[s >> k & 1 for k in range(len(gains))] for s in range(2 ** len(gains))])
        add = np.array([[g[e] for e in era] for g in gains]) + shake * np.where(np.arange(60) % 2, 1, -1)
        return pd.DataFrame(.01 + (on @ add).T, index=pd.Index(quarters, name="quarter"))

    def test_one_line_per_rule(self):
        single = pd.DataFrame(dict(value=1., low=[-1., -1, -1, -1, .5], high=2.), index=list(q.PICKS))
        flat = (.001,) * 3
        t = self.quarterly([flat] * 7 + [(.002, .003, .004)])
        v = q.verdict(t, single).set_index("key")
        self.assertEqual((v.verdict["margin"], v.contexts["margin"], list(v.index)), ("站得住", 100, list(q.RULES)))
        self.assertAlmostEqual(v.gain.sum(), 100 * (np.exp(4 * t[255].mean()) - np.exp(4 * t[0].mean())))      # the eight shares add up to the whole difference
        self.assertTrue(v.gain["margin"] > v["gain"]["revenue"] > 0 and v["gain_2024-26"]["margin"] > v["gain_2012-16"]["margin"])
        v = q.verdict(self.quarterly([flat] * 7 + [(-.002, -.003, -.004)]), single).set_index("key")
        self.assertEqual((v.verdict["margin"], v.contexts["margin"]), ("幫倒忙", 0))
        v = q.verdict(self.quarterly([flat] * 7 + [(.002, -.003, .004)]), single).set_index("key")
        self.assertEqual(v.verdict["margin"], "看不出來")
        wide = self.quarterly([flat] * 7 + [(.002, .002, .002)], .05)                               # the accounts swing too much, but the stocks one by one are sure
        self.assertEqual(q.verdict(wide, single).set_index("key").verdict["margin"], "站得住")
        self.assertEqual(q.verdict(wide, single.assign(low=-1.)).set_index("key").verdict["margin"], "可能有用")

    def test_the_other_seven_do_not_change_if_the_eighth_does_nothing(self):
        t = pd.DataFrame(np.random.default_rng(4).normal(.01, .01, (60, 128)), index=self.quarterly([(0,) * 3]).index)
        single = pd.DataFrame(dict(value=1., low=-1., high=2.), index=list(q.PICKS))
        fall = pd.DataFrame(0., index=range(128), columns=["2012-16", q.FULL])
        a = q.verdict(pd.concat([t, t.rename(columns=lambda c: c + 128)], axis=1), single).set_index("key")
        b = r52.verdict(t, fall, single.drop("margin")).set_index("key")
        same = ["gain", "low", "high", "contexts", *(f"gain_{p}" for p in q.SPANS)]
        np.testing.assert_allclose(a.loc[list(q.SEVEN), same].to_numpy(float), b[same].to_numpy(float))
        self.assertEqual(a.verdict[list(q.SEVEN)].tolist(), b.verdict.tolist())
        self.assertAlmostEqual(a.gain["margin"], 0)

    def test_margins_against_revenue(self):
        flat = (.001,) * 3
        gains = [flat] * 8
        gains[1], gains[7] = (.004,) * 3, (.001, .002, .003)
        t = self.quarterly(gains)
        a = q.against(t)
        full, none = 4 * t[255].mean(), 4 * t[0].mean()
        want = 4 * np.mean([(.001 if y < 2017 else .002 if y < 2024 else .003) - .004 for y in range(2012, 2027)])
        self.assertAlmostEqual(a["gap"], 100 * want * (np.exp(full) - np.exp(none)) / (full - none))
        self.assertTrue(a["low"] < a["gap"] < a["high"] < 0)
        wide = np.array(gains[7])[[0 if y < 2017 else 1 if y < 2024 else 2 for y in range(2012, 2027) for _ in range(4)]] - .004
        half = r52.r41.p.quantile(59, .05) * np.sqrt(((wide - wide.mean()) ** 2).sum() * 60 / 59) / 60
        self.assertAlmostEqual(a["high"] - a["gap"], 400 * half * (np.exp(full) - np.exp(none)) / (full - none))


class AnswerTest(unittest.TestCase):
    def test_first_question(self):
        for a, b, want in (("站得住", "可能有用", "有用"), ("可能有用", "可能有用", "有用"), ("站得住", "看不出來", "只在一群有用"), ("幫倒忙", "可能有用", "只在一群有用"), ("幫倒忙", "幫倒忙", "幫倒忙"), ("幫倒忙", "看不出來", "看不出來"), ("看不出來", "看不出來", "看不出來")):
            self.assertEqual(q.first_answer(a, b), want, (a, b))

    def test_second_question(self):
        row = lambda gap, low, high: dict(gap=gap, low=low, high=high)
        sure, more, less, bad = row(2, 1, 3), row(1, -1, 3), row(-1, -3, 1), row(-2, -3, -1)
        for a, b, want in ((sure, more, "毛利率比較有用"), (more, sure, "毛利率比較有用"), (more, more, "分不出高下"), (sure, less, "分不出高下"), (bad, less, "月營收比較有用"), (less, bad, "月營收比較有用"), (less, less, "分不出高下"), (bad, more, "分不出高下")):
            self.assertEqual(q.second_answer(a, b), want, (a, b))

    def accounts(self, more, deeper=0.):
        """Two forms of both rule sets; more: gain of the form over the present rules per ordering, by period."""
        rows = []
        for rule in q.STRATEGIES:
            for way in q.WAYS:
                for seg in (*q.SPANS, q.FULL):
                    now = np.linspace(10, 20, 20)
                    rows.append(pd.DataFrame(dict(rule=rule, way=way, segment=seg, seed=range(20), cagr=now + (0 if way == "now" else more[seg]), mdd=-30. - (0 if way == "now" else deeper), entries=5)))
        return pd.concat(rows)

    def test_paired(self):
        more = {s: np.r_[np.full(15, 1.), np.full(5, -3.)] for s in (*q.SPANS, q.FULL)}
        p = q.paired(self.accounts(more, 2.)).set_index(["rule", "way", "segment"])
        x = p.loc[("Q", "add", q.FULL)]
        self.assertEqual((x.more, x.better, x.mdd_gap, x.mdd, x.entries), (1, 75, -2, -32, 5))
        self.assertAlmostEqual(x.cagr, np.median(np.linspace(10, 20, 20) + more[q.FULL]))
        self.assertEqual(p.loc[("E2", "now", q.FULL), ["more", "better", "mdd_gap"]].tolist(), [0, 0, 0])

    def tables(self, more=1., deeper=0., beaten=190, share=400, worst=.1):
        p = q.paired(self.accounts({s: more for s in (*q.SPANS, q.FULL)}, deeper))
        w = pd.DataFrame([dict(rule=rule, way=way, segment=q.FULL, set=n, cagr=50. if n < 0 else 40. if n < beaten else 60.) for rule in q.STRATEGIES for way in ("add", "swap") for n in range(-1, 200)])
        x = pd.DataFrame([dict(rule=rule, way=way, segment=s, n=n, more=(1. if n < share else -1.) if s == q.FULL else worst) for rule in q.STRATEGIES for way in ("add", "swap") for s in (*q.SPANS, q.FULL) for n in range(500)])
        return p, w, x

    def test_the_five_gates(self):
        good = q.gates(*self.tables())
        self.assertTrue(good.passed.all() and len(good) == 20)
        for change, gate in ((dict(more=-.1), {"多數順序賺更多", "三個時期都沒有少賺"}), (dict(deeper=1.01), {"回檔沒有變深"}), (dict(beaten=189), {"不是碰巧"}), (dict(share=399), {"換名單也有用"}), (dict(worst=-.01), {"換名單也有用"})):
            g = q.gates(*self.tables(**change))
            self.assertEqual(set(g[~g.passed].gate), gate, change)
        self.assertTrue(q.gates(*self.tables(deeper=1.)).passed.all())
        p, w, x = self.tables()
        p.loc[(p.rule == "Q") & (p.way == "add") & (p.segment == "2017-23"), "more"] = -.5
        g = q.gates(p, w, x)
        self.assertEqual(g[~g.passed][["rule", "way", "gate"]].values.tolist(), [["Q", "add", "三個時期都沒有少賺"]])
        self.assertEqual(q.decision("有用", g), {("Q", "add"): "不改", ("Q", "swap"): "建議放進前瞻紀錄", ("E2", "add"): "建議放進前瞻紀錄", ("E2", "swap"): "建議放進前瞻紀錄"})
        self.assertEqual(set(q.decision("只在一群有用", good).values()), {"不改"})

    def test_from_the_files(self):
        """Tables as they are saved, read back: the margins bring twice as much as every other rule."""
        t = ShareTest().quarterly([(.001,) * 3] * 7 + [(.002,) * 3], .05)                              # the accounts swing: only the stocks one by one are sure
        stocks = pd.DataFrame([dict(who=w, what=k, key=r, period="全部", value=1., low=low, high=2.) for w in q.GROUPS for k, low in (("hold20", -1.), ("main", .1)) for r in q.PICKS])
        p, w, x = self.tables()
        with tempfile.TemporaryDirectory() as d, patch.object(q, "OUT", Path(d)), patch.object(r57, "quarters_of", lambda who: t[list(range(128))]):
            for who in q.GROUPS:
                q.save(t[list(range(128, 256))].rename(columns=lambda c: c - 128).reset_index(), f"quarters_{who}")
            q.save(stocks, "stocks")
            q.save(self.accounts({s: 1. for s in (*q.SPANS, q.FULL)}), "accounts_all")
            q.save(w, "deleted")
            q.save(x, "lists")
            v, c, p, g, a = q.summarize()
            self.assertEqual(q.read("gates").decision.unique().tolist(), ["建議放進前瞻紀錄"])
        self.assertEqual(a.iloc[0].tolist(), ["有用", "毛利率比較有用", "站得住", "站得住", "站得住"])
        self.assertEqual((len(v), len(c), len(p), len(g)), (24, 3, 24, 20))
        np.testing.assert_allclose(v[v.key == "margin"].gain / v[v.key == "trail"].gain.to_numpy(), 2, rtol=1e-6)


class KnownTest(unittest.TestCase):
    def test_against_the_official_table(self):
        """Two companies over two years: the figures agree, except for one quarter of the second one, in which it seems to rise in one source only."""
        own, site = [], []
        for s, shift in (("a", 0), ("b", 1)):
            for y in (2013, 2014):
                total = np.zeros(3)
                for k in (1, 2, 3):
                    x = np.array([100., 20 + 2 * (y == 2014), 10 + (y == 2014)])
                    own.append((s, pd.Timestamp(y, 3 * k, 28), *x))
                    total += x
                    wrong = 5 * shift * (y == 2014 and k == 3)
                    site.append(("t163sb06", s, y, k, total[0] / 1000, 100 * total[1] / total[0] - wrong, 100 * total[2] / total[0]))
        own.append(("c", pd.Timestamp("2014-06-30"), 100., 20., 10.))                                # its first quarter is missing: nothing can be said about the year so far
        site.append(("t163sb06", "c", 2014, 2, 1., 20., 10.))
        files = dict(official=pd.DataFrame(site, columns=["table", "stock", "year", "season", *q.PARTS]), database=pd.DataFrame(own, columns=["stock", "quarter", *q.PARTS]))
        with patch.object(pd, "read_pickle", lambda p: files[Path(p).stem]):
            x = q.agreement().iloc[0]
        self.assertEqual((x.quarters, x.companies, x.compared), (12, 2, 6))
        self.assertAlmostEqual(x.equal, 100 * 11 / 12)
        self.assertAlmostEqual(x.close, 100 * 11 / 12)
        self.assertAlmostEqual(x.same_rise, 100 * 5 / 6)

    def test_before_2013(self):
        site = pd.DataFrame([(q.ALONE, "a", 2011, k, 100. * k, 20. * k, 10. * k) for k in (1, 2)] + [(q.GROUP, "a", 2011, 1, 1., 1., 1.)], columns=["table", "stock", "year", "season", *q.PARTS])
        own = pd.DataFrame([("a", pd.Timestamp("2011-03-31"), 100., 20., 10.), ("a", pd.Timestamp("2011-06-30"), 100., 20.4, 10.)], columns=["stock", "quarter", *q.PARTS])
        with patch.object(pd, "read_pickle", lambda p: dict(official=site, database=own)[Path(p).stem]):
            x = q.before_2013().iloc[0]
        self.assertEqual((x.quarters, x.companies, x.equal, x.close), (2, 1, 50, 100))

    def test_counts(self):
        m = small()
        x = np.where(np.arange(len(m.ids)) % 5 == 0, np.nan, np.arange(len(m.ids)) % 2)
        x = np.tile(x, (len(m.t), 1)).astype(float)
        with patch.object(r57, "load", lambda who, key: m), patch.object(q, "marks", lambda who, key: dict(main=x)):
            got = q.counted(("others", "k"))
        year = np.array([m.days[i].year for i in m.t])
        for row in got.itertuples():
            cells = [(k, j) for k in np.flatnonzero(year == row.year) for j in np.flatnonzero(m.pool[k])]
            known, up = [c for c in cells if c[1] % 5], [c for c in cells if c[1] % 5 and c[1] % 2]
            three = [c for c in cells if m.breakout[c] and m.revenue[c] and m.pattern[c] and m.above[m.t[c[0]]]]
            self.assertAlmostEqual(row.pool, len(cells) / (year == row.year).sum())
            self.assertAlmostEqual(row.known, 100 * len(known) / len(cells))
            self.assertAlmostEqual(row.up, 100 * len(up) / len(known))
            self.assertAlmostEqual(row.up_with_revenue, 100 * sum(bool(m.revenue[c]) for c in up) / sum(bool(m.revenue[c]) for c in known))
            self.assertEqual((row.breakouts, row.breakouts_known, row.breakouts_up), (len(three), len(set(three) & set(known)), len(set(three) & set(up))))
        self.assertEqual(len(got), len(set(year)))

    def test_the_check_sees_a_difference(self):
        m = small()
        want = r52.quarters(m, r52.accounts(m, 44, 4)[0])
        for shift in (0, .1):
            stored = pd.DataFrame({44: want + shift})
            with patch.object(q, "N", 4), patch.object(r57, "load", lambda who, key: m), patch.object(r57, "quarters_of", lambda who: stored):
                self.assertAlmostEqual(q.again(("others", "k", 44))["gap"], shift)

    def test_a_rule_that_knows_the_future(self):
        m = small()
        with patch.object(q, "FEW", 5), patch.object(r57, "load", lambda who, key: m), patch.object(r52, "stretches", lambda key: DAYS):
            x = q.foresight("k")
        self.assertGreater(x["stock"], 5)
        self.assertGreater(x["cagr"], 0)


class AfterTest(unittest.TestCase):
    """What was added after the results were known."""
    def setUp(self):
        self.m = lively()
        self.m.above = small().above                                                            # some evenings are below the season line
        rng = np.random.default_rng(6)
        self.x = np.where(rng.random(self.m.pool.shape) < .1, np.nan, (rng.random(self.m.pool.shape) < .6).astype(float))
        for p in (patch.object(q, "LABEL", {q.FULL: 0}), patch.object(r57, "load", lambda who, key: self.m), patch.object(q, "marks", lambda who, key: dict(main=self.x if who == "electronics" else 1 - self.x))):
            p.start()
            self.addCleanup(p.stop)

    def saved(self, drop=0):
        """The breakouts as round 56 has them."""
        m = self.m
        cells = [(who, k, j) for who in ("electronics", "others") for k in range(len(m.t)) for j in range(len(m.ids)) if m.breakout[k, j] and m.revenue[k, j] and m.above[m.t[k]]]
        return pd.DataFrame([dict(market=who, account=q.FULL, day=m.days[m.t[k]], stock=str(m.ids[j]), name=f"n{j}", q=j % 5, core=bool(m.core[j]), ret=float(k - j), ran=1.) for who, k, j in cells[drop:]])

    def test_breakouts_know_their_margins(self):
        m = self.m
        with patch.object(q.r56, "read", lambda name, **k: self.saved()):
            got = q.breakouts()
        week, column = {m.days[i]: k for k, i in enumerate(m.t)}, {str(s): j for j, s in enumerate(m.ids)}
        self.assertEqual(len(got), len(self.saved()))
        for r in got.itertuples():
            want = self.x[week[r.day], column[r.stock]]
            np.testing.assert_equal(r.up, want if r.market == "electronics" else 1 - want)
            self.assertEqual(r.name, f"n{column[r.stock]}")
        self.assertTrue(got.up.isna().any() and (got.up == 1).any() and (got.up == 0).any())
        with patch.object(q.r56, "read", lambda name, **k: self.saved(1)), self.assertRaises(AssertionError):      # a breakout that round 56 does not know
            q.breakouts()

    def test_with_and_without_rising_margins(self):
        """Three evenings: both kinds on the first two, only one kind on the last."""
        a, b, c = pd.to_datetime(["2020-01-02", "2020-05-07", "2020-09-03"])
        rows = [(a, 1, 10., 3, True), (a, 1, 30., 1, False), (a, 0, 5., 3, True), (b, 1, 100., 3, True), (b, 0, -20., 3, False), (b, 0, 0., 2, True), (c, 1, 400., 3, True), (c, np.nan, 999., 3, True)]
        t = pd.DataFrame([dict(market=w, day=d, up=u, ret=r, q=s, core=k) for w in ("electronics", "others") for d, u, r, s, k in rows])
        got = q.by_margin(t).set_index(["market", "group", "up"])
        self.assertEqual(sorted({k[:2] for k in got.index}), [("electronics", "E2"), ("electronics", "Q"), ("electronics", "all"), ("others", "Q"), ("others", "all")])
        line = lambda *k: got.loc[k, ["breakouts", "ret", "middle", "doubled", "evenings", "gap"]].tolist()
        self.assertEqual(line("electronics", "all", 1), [4, 135, 65, 2, 2, (15 + 110) / 2])        # 20 against 5, and 100 against -10; the unknown one is nowhere
        self.assertEqual(line("electronics", "all", 0), [3, -5, 0, 0, 2, 62.5])
        self.assertEqual(line("electronics", "Q", 1), [3, 170, 100, 2, 2, (5 + 110) / 2])
        self.assertEqual(line("electronics", "E2", 0), [2, 2.5, 2.5, 0, 2, (5 + 100) / 2])
        want = r52.r41.interval(pd.Series([15., 110.]), pd.DatetimeIndex([a, b]), .05)
        self.assertEqual(got.loc[("others", "all", 0), ["low", "high"]].tolist(), [want["low"], want["high"]])

    def test_every_trade_of_an_account(self):
        """Against the slow way of round 52: which orderings make a trade, what it earns, and how much of the money is in stocks."""
        big, lo = market(), {}
        same = patch("test_research_lin_round52.numbers", r52.luck)                               # the slow way draws the same numbers
        with patch.object(q.b43, "market", lambda key, step: big), patch.object(q.b43, "spans_of", lambda key: DAYS), patch.object(q, "MANY", 6), same:
            for rule in q.STRATEGIES:
                for way in q.WAYS:
                    t, part = q.traded((rule, q.FULL, way))
                    z, on = q.changed(q.market(rule, q.FULL), self.x == 1, way)
                    (equity, filled, held, _, _), slow = slowly(big, z, on, 6, 10, 40)
                    mine = t.set_index(["day", "stock"])
                    want = pd.DataFrame(dict(day=big.days[slow.i], stock=slow.stock, ret=100 * slow.ret, taken=filled.mean(axis=0))).set_index(["day", "stock"]).loc[mine.index]
                    np.testing.assert_allclose(mine[["ret", "taken"]], want, atol=1e-9)
                    self.assertEqual((len(mine), set(t.rule), set(t.way), set(t.account)), (len(slow), {rule}, {way}, {q.FULL}))
                    for r in part.itertuples():
                        a, b = big.days.searchsorted(pd.to_datetime(dict((n, (s, e)) for n, s, e in DAYS)[r.segment]))
                        self.assertAlmostEqual(r.invested, 100 * np.mean([held[k, d] / equity[k, d] for k in range(6) for d in range(a, b)]))
                    week, column = {big.days[i]: k for k, i in enumerate(self.m.t)}, {str(s): j for j, s in enumerate(self.m.ids)}
                    cells = [(week[d], column[s]) for d, s in zip(t.day, t.stock)]
                    np.testing.assert_array_equal(t.up, [self.x[c] for c in cells])
                    self.assertEqual(t.revenue.tolist(), [self.m.revenue[c] for c in cells])
                    lo[rule, way] = part.invested.min()
            self.assertGreater(min(lo.values()), 5)
            with patch.object(r52, "accounts", lambda m, on, n: (np.ones((n, len(m.days))), None)), self.assertRaises(AssertionError):      # not the accounts of the main run
                q.traded(("Q", q.FULL, "now"))

    def test_what_changes_from_trade_to_trade(self):
        row = lambda way, stock, taken, ret: dict(rule="Q", account="k", way=way, day=pd.Timestamp("2020-01-02"), stock=stock, name=f"n{stock}", ret=ret, up=1., revenue=True, taken=taken)
        t = pd.DataFrame([row("now", "a", .8, 50.), row("add", "a", .3, 50.), row("swap", "b", .5, -20.), row("now", "c", 1., 30.), row("add", "c", 1., 30.), row("swap", "c", .9, 30.)])
        got = q.moves(t).set_index("stock")
        np.testing.assert_allclose(got[["now", "add", "swap"]], [[.8, .3, 0], [0, 0, .5], [1, 1, .9]])
        np.testing.assert_allclose(got.add_effect, [-2.5, 0, 0], atol=1e-12)                      # half of the accounts do without a tenth of 50%
        np.testing.assert_allclose(got.swap_effect, [-4, -1, -.3])
        self.assertEqual(got.name.tolist(), ["na", "nb", "nc"])

    def test_year_by_year(self):
        def traded(case):
            rule, key, way = case
            y = 2020 if way == "now" else 2021
            return pd.DataFrame([dict(rule=rule, account=key, way=way, day=pd.Timestamp(year, 1, 2), stock=s, name="n", ret=10. * (rule == "Q") + 10, up=1., revenue=True, taken=.5) for year in (y, 2022) for s in "ab"]), pd.DataFrame([dict(rule=rule, way=way, segment=key, invested=50.)])
        with tempfile.TemporaryDirectory() as d, patch.object(q, "OUT", Path(d)), patch.object(q, "ProcessPoolExecutor", ThreadPoolExecutor), patch.object(q, "breakouts", self.saved_margins), patch.object(q, "traded", traded):
            q.after(2)
            y, i, b, x = (q.read(n) for n in ("effects", "invested", "by_margin", "trades"))
        self.assertEqual(y.values.tolist(), [["E2", 2020, -1, -1], ["E2", 2021, 1, 1], ["E2", 2022, 0, 0], ["Q", 2020, -2, -2], ["Q", 2021, 2, 2], ["Q", 2022, 0, 0]])
        self.assertEqual((len(i), len(b), len(x)), (6, 10, 12))                                     # two trades a year, each made by half of the accounts

    def saved_margins(self):
        with patch.object(q.r56, "read", lambda name, **k: self.saved()):
            return self.real()

    real = staticmethod(q.breakouts)


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 14

    def test_four_kinds(self):
        """Every kind has two dots and two ranges; a dot is hollow if its range includes zero."""
        rows = [dict(who=who, what="main", key=k, value=v, low=v - w, high=v + w) for who, w in (("electronics", 1.), ("others", .5)) for k, v in zip(h.KINDS, (2.25, .75, 0., -.75))]
        text = h.kinds(pd.DataFrame(rows).set_index(["who", "what", "key"]))
        marks = re.findall(r'<s class="(\w*)" style="left:([\d.]+)%;width:calc\(([\d.]+)% - ([\d.]+)%\)"></s><em class="([^"]*)" style="left:([\d.]+)%">', text)
        self.assertEqual(marks, [("", "59.1", "95.5", "59.1", "", "77.3"), ("other", "68.2", "86.4", "68.2", "other", "77.3"), ("", "31.8", "68.2", "31.8", " no", "50.0"), ("other", "40.9", "59.1", "40.9", "other", "50.0"),
                                 ("", "18.2", "54.5", "18.2", " no", "36.4"), ("other", "27.3", "45.5", "27.3", "other no", "36.4"), ("", "4.5", "40.9", "4.5", " no", "22.7"), ("other", "13.6", "31.8", "13.6", "other", "22.7")])
        self.assertEqual(re.findall(r"<b><span>([^<]+)</span><span>([^<]+)</span></b>", text), [("電子 +2.2", "非電子 +2.2"), ("電子 +0.8", "非電子 +0.8"), ("電子 +0.0", "非電子 +0.0"), ("電子 −0.8", "非電子 −0.8")])
        self.assertEqual(re.findall(r'<div class="row" title="([^：]+)：', text), list(h.KINDS.values()))
        self.assertIn('<u class=zero style="left:36.4%"></u>', text)

    def test_words_follow_the_numbers(self):
        """The most important sentences, looked up in the text once more."""
        text, s, v, p, g = self.text(), q.read("stocks").query("period == '全部' and what == 'main'").set_index(["who", "key"]), q.read("verdict").set_index(["who", "key"]), q.read("accounts").set_index(["rule", "way", "segment"]), q.read("gates")
        for k, words in (("margin", "毛利率和營益率都上升的，電子股和非電子股平均多漲 {:.1f} 點和 {:.1f} 點"), ("revenue", "月營收成長的多漲 {:.1f} 點和 {:.1f} 點")):
            self.assertIn(words.format(s.value["electronics", k], s.value["others", k]), text)
        self.assertIn(f"平均少漲 {-s.value['electronics', 'neither']:.1f} 到 {-s.value['others', 'neither']:.1f} 點", text)
        self.assertIn(f"平均每年只多 {v.gain['electronics', 'margin']:.1f} 點（電子股）和 {v.gain['others', 'margin']:.1f} 點（非電子股）", text)
        for r, name in q.STRATEGIES.items():
            for w, form in h.FORMS.items():
                cells = [f"{p.cagr[r, w, k]:.1f}%" for k in (*q.SPANS, q.FULL)]
                self.assertIn(f"| {name}，{form} | " + " | ".join(cells) + f" | −{-p.mdd[r, w, q.FULL]:.1f}% |", text)
        ticks = re.findall(r"[✓✗]", text)
        self.assertEqual((len(ticks), ticks.count("✓")), (20, int(g.passed.sum())))
        for name, x in g.groupby("gate"):
            line = next(z for z in text.splitlines() if z.startswith(f"| {name} |"))
            self.assertEqual([c == "✓" for c in re.findall(r"[✓✗]", line)], x.passed.tolist(), name)
        for words in ("強哥說對一半", "兩套規則都不改", "以後不再拿毛利率、營益率當買進條件測", "這一段是看過結果後才查的", "這是參考，沒有寫進規則", "三題都猜對，但原因猜錯", "資料庫到 2012 年只有母公司單獨的報表"):
            self.assertIn(words, text)

    def test_reasons(self):
        """Purchases, their average result and the money in stocks, added up from the single trades once more."""
        text, x, i = self.text(), q.read("trades"), q.read("invested").set_index(["rule", "way", "segment"]).invested
        for r, name in q.STRATEGIES.items():
            d = x[(x.rule == r) & (x.account == q.FULL)]
            for w in ("now", "add"):
                count = sum(d[w])
                self.assertIn(f"| {name}，{h.FORMS[w]} | {sum(a * b for a, b in zip(d[w], d.ret)) / count:.1f}% | {count:.0f} | {i[r, w, q.FULL]:.0f}% |", text)
        b = q.read("breakouts")
        b = b[b.market == "electronics"]
        for up, words in ((0, "沒有一起上升的，每筆平均還是賺 {:.1f}%"), (1, "一起上升的是 {:.1f}%")):
            self.assertIn(words.format(b[b.up == up].ret.mean()), text)
        self.assertIn(f"一起上升的有 {(b[b.up == 1].ret >= 100).sum()} 筆，沒有的也有 {(b[b.up == 0].ret >= 100).sum()} 筆", text)


if __name__ == "__main__":
    unittest.main()
