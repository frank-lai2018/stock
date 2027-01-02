import research  # noqa: F401
import csv
import hashlib
import itertools
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_round62 as q
import research_lin_round62_html as h
from test_research_lin_round53 import Report
from test_research_lin_round61 import Both

r52, r60, r61 = q.r52, q.r60, q.r61
FULL = q.FULL
QUARTERS = [f"{y}Q{k}" for y in range(2012, 2027) for k in range(1, 5)]


def world(sets=40, seed=1, effect=None, noise=.01):
    """Log growth by quarter of accounts under every combination, and the sets with their orders. effect: what each rule adds a quarter."""
    rng = np.random.default_rng(seed)
    z = pd.DataFrame(dict(n=range(1, sets + 1), order=["".join(map(str, rng.permutation(7))) for _ in range(sets)]))
    effect = np.zeros(7) if effect is None else np.asarray(effect, float)
    t = {(n, on): .01 + sum(effect[k] for k in range(7) if on >> k & 1) + rng.normal(0, noise, len(QUARTERS)) for n, o in zip(z.n, z.order) for on in q.steps(o)}
    return pd.DataFrame(t, index=QUARTERS), z


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(), "a0866bd37729a65c0f32cd6b53effb8075fdf01b900bea73575e30a5e90b7e98")

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for words in ("每種帳戶 200 種買進順序", "改成 30、40、50 天平均分配", "週一到週五各 100 組", "共 8 個帳戶", "做 1,000 次", "共 60 季", "至少 75% 的組變好", "淺至少 1 點", "8 種搭配、兩群、兩段"):
            self.assertIn(words, text)
        self.assertEqual((q.N, q.HOLDS, q.FAKES, len(q.settings()), len(q.steps("0123456")), len(QUARTERS), len(q.SOME)), (200, (30, 40, 50), 1000, 500, 8, 60, 8))
        self.assertEqual((r52.SHARE, r52.SHALLOW, r52.LEVEL, r52.SAME, q.GOOD), (75, 1, .01, 1, ("站得住", "可能有用")))
        self.assertEqual(q.WHO, dict(electronics="電子股", others="非電子股"))
        table = [x for x in text.splitlines() if x.startswith("| ")]
        for label in ("站得住", "可能有用", "幫倒忙", "看不出來", "怎麼換都有用"):
            self.assertTrue(any(x.startswith(f"| {label} |") for x in table), label)


class NumbersTest(unittest.TestCase):
    def test_sets_of_numbers(self):
        z, old = q.settings(), r61.settings().reset_index(drop=True)
        self.assertEqual((len(z), z.n.tolist()), (500, list(range(1, 501))))
        same = [c for c in old if c != "day"]
        pd.testing.assert_frame_equal(z[same], old[same])
        self.assertEqual((set(z.day), set(z.hold)), (set(range(5)), {30, 40, 50}))
        self.assertTrue((z.day.value_counts() == 100).all() and z.hold.value_counts().between(166, 167).all() and (z.groupby("day").hold.nunique() == 3).all())
        self.assertTrue(all(sorted(o) == list("0123456") for o in z.order))
        self.assertGreater(z.order.nunique(), 470)
        for k in "0123456":                                                                       # every rule comes at every place about equally often
            self.assertTrue(pd.Series([o.index(k) for o in z.order]).value_counts().between(45, 100).all())
        pd.testing.assert_frame_equal(z, q.settings())

    def test_one_rule_more_each_time(self):
        self.assertEqual(q.steps("3012456"), [0, 8, 9, 11, 15, 31, 63, 127])
        self.assertEqual(q.steps("6543210"), [0, 64, 96, 112, 120, 124, 126, 127])
        self.assertTrue(all(isinstance(v, int) for v in q.steps("0123456")))


class AccountTest(Both):
    def test_the_draw(self):
        """A stock has its number whatever else is asked for; other evenings, other numbers."""
        z = r61.market("Q", FULL, r60.NOW, "daily")
        a, b = q.lots(z, 3, np.array([0, 4, 7]), 6), q.lots(z, 3, np.array([4]), 6)
        self.assertEqual((a.shape, b.shape), ((6, 3), (6, 1)))
        np.testing.assert_array_equal(a[:, 1], b[:, 0])
        self.assertTrue((a != q.lots(z, 4, np.array([0, 4, 7]), 6)).all() and 0 <= a.min() < a.max() < 1)
        self.assertEqual(len(np.unique(a)), a.size)

    def test_a_trial(self):
        """Every account on the way from no rule to all seven, against accounts of their own; and the regression of the same evenings."""
        rows = [dict(n=4, order="3012456") | r60.NOW | dict(slots=3, stop=10, day=1, hold=30), dict(n=9, order="6543210") | r60.NOW | dict(trail=22, growth=10, weeks=8, slots=2, day=4, hold=50)]
        with patch.object(q, "N", 7), patch.object(q.played, "__defaults__", (7, q.lots)):
            for who, name in q.MARKET.items():
                got, w, key, grown, looks = q.trial((who, FULL, rows, None))
                self.assertEqual((w, key, len(got)), (who, FULL, 2 * 8 * 3))
                self.assertEqual(sorted(grown), sorted((x["n"], on) for x in rows for on in q.steps(x["order"])))
                for x in rows:
                    z = r61.market(name, FULL, x, r61.DAYS[x["day"]])
                    for on in q.steps(x["order"]):
                        equity, bought = r52.accounts(z, on, 7, slots=x["slots"], hold=x["hold"], loss=x["stop"] / 100, fall=x["trail"] / 100, numbers=q.lots)
                        mine = got[(got.n == x["n"]) & (got.on == on)].set_index("segment")
                        pd.testing.assert_frame_equal(mine[["cagr", "mdd", "entries"]], r52.measure(z, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median())
                        pd.testing.assert_series_equal(grown[x["n"], on], r52.quarters(z, equity), check_names=False)
                    pd.testing.assert_frame_equal(looks[looks.n == x["n"]].drop(columns=["who", "n"]).reset_index(drop=True), r52.evenings(z, hold=x["hold"]))
                only = q.trial((who, FULL, rows, [5, 127]))
                self.assertIsNone(only[4])
                self.assertEqual(list(only[3]), [(4, 5), (4, 127), (9, 5), (9, 127)])
                pd.testing.assert_series_equal(only[3][4, 127], grown[4, 127])


    def test_known_results(self):
        """Today's numbers on Thursdays against the stored growth of the earlier rounds; a changed number is noticed."""
        self.assertEqual(q.MARKET, dict(electronics="Q", others="others"))
        for who, name in q.MARKET.items():
            z = r61.market(name, FULL, r60.NOW, "thu")
            with patch.object(r52, "N", 5):
                mine = r52.quarters(z, r52.accounts(z, 95, 5)[0])
                early = pd.Series(9., [f"2010Q{k}" for k in range(1, 5)])                           # quarters of the other account are not compared
                for shift in (0, .25):
                    with patch.object(q.r57, "quarters_of", lambda w: {95: pd.concat([early, mine + shift * (np.arange(len(mine)) == 3)]), 0: mine + 7} if w == who else None):
                        got = q.again((who, FULL, 95))
                    self.assertEqual((got["who"], got["account"], got["on"]), (who, FULL, 95))
                    self.assertAlmostEqual(got["gap"], shift)

    def test_parts(self):
        """Every set of numbers once for both groups and both spans, the longer span first."""
        a = q.parts(40)
        self.assertEqual(len(a), 2 * 2 * 13)
        self.assertEqual([(x[1], x[0]) for x in a[::13]], [(FULL, "electronics"), (FULL, "others"), ("2012-16", "electronics"), ("2012-16", "others")])
        for k in range(4):
            self.assertEqual([r["n"] for x in a[13 * k:13 * k + 13] for r in x[2]], list(range(1, 501)))
        self.assertTrue(all(x[3] is None for x in a) and all(x[3] == [5] for x in q.parts(40, [5])))

    def test_the_usual_coefficient(self):
        """All sets together, sorted by day; a quarter is one draw however many sets it holds."""
        rng = np.random.default_rng(3)
        days = pd.bdate_range("2012-01-05", "2026-12-10", freq="W-THU")
        x = pd.concat([pd.DataFrame({r: rng.normal(.5, 2, len(days)) for r in r52.PICK}).assign(day=days, stocks=9, together=0., market=1., who="others", n=n) for n in (1, 2)], ignore_index=True)
        with tempfile.TemporaryDirectory() as d, patch.object(q, "CACHE", Path(d)):
            x.to_pickle(Path(d) / "evenings_others.pkl")
            got = q.usual("others").set_index(["key", "period"])
        self.assertEqual(set(got.who), {"others"})
        for r in r52.PICK:
            a = r52.r41.interval(x[r], x.day, r52.LEVEL)
            np.testing.assert_allclose(got.loc[(r, "全部"), ["value", "low", "high"]].astype(float), [a["gap"], a["low"], a["high"]])
            self.assertEqual(got.loc[(r, "全部"), "quarters"], 60)
            self.assertAlmostEqual(got.loc[(r, "2012-16"), "value"], x[r][x.day < "2017"].mean())


class GainTest(unittest.TestCase):
    def test_gain_of_every_rule(self):
        t, z = world(5)
        g = q.gains(t, z)
        self.assertEqual(sorted(g), sorted(itertools.product(q.RULES, z.n)))
        for n, o in zip(z.n, z.order):
            for k, r in enumerate(q.RULES):
                before = sum(1 << int(v) for v in o[:o.index(str(k))])
                np.testing.assert_allclose(g[r, n], t[n, before | 1 << k] - t[n, before])
            np.testing.assert_allclose(g.xs(n, axis=1, level=1).sum(axis=1), t[n, 127] - t[n, 0])      # the seven together are the whole difference

    def test_an_order_and_its_reverse_give_the_shares_of_round_52(self):
        """As long as rules only work together two by two, an order and its reverse give half of what they add together to each: the shares of round 52, over all orders."""
        rng, on = np.random.default_rng(3), np.array([[s >> k & 1 for k in range(7)] for s in range(128)], float)
        pair = lambda size, *n: rng.normal(0, size, (*n, 7)) @ on.T + np.einsum("...ij,ki,kj->...k", np.triu(rng.normal(0, size, (*n, 7, 7)), 1), on, on)
        base = .02 + pair(.01, len(QUARTERS))
        z = pd.DataFrame(dict(n=[1, 2, 3, 4], order=["3012456", "6542103", "0561234", "4321650"]))
        t = pd.DataFrame({(n, s): base[:, s] for n, o in zip(z.n, z.order) for s in q.steps(o)}, index=QUARTERS)
        g = q.gains(t, z)
        np.testing.assert_allclose(np.array([g[r].mean(axis=1) for r in q.RULES]), r52.shares(base.T), atol=1e-12)
        fall = {s: -30 + pair(2) for s in ("2012-16", FULL)}
        d = pd.DataFrame([dict(segment=s, n=n, on=on, mdd=fall[s][on]) for s in fall for n, o in zip(z.n, z.order) for on in q.steps(o)])
        single = pd.DataFrame(dict(value=1., low=.5, high=2.), index=list(r52.PICK))
        got, want = q.verdict(t, d, single, z), r52.verdict(pd.DataFrame(base, QUARTERS), pd.DataFrame(fall), single)
        for c in ("gain", "low", "high", "gain_2012-16", "gain_2017-23", "gain_2024-26", "fall_2012-16", f"fall_{FULL}", "stock", "stock_low", "stock_high"):
            np.testing.assert_allclose(got[c].astype(float), want[c].astype(float), atol=1e-9, err_msg=c)
        self.assertEqual((got.key.tolist(), got.label.tolist(), got.calmer.tolist()), (want.key.tolist(), want.label.tolist(), want.calmer.tolist()))

    def test_labels_and_shares(self):
        """A rule that always adds, one that always costs, one that adds only in some sets, and four that do nothing."""
        t, z = world(200, seed=5, effect=[.02, -.02, 0, 0, 0, 0, 0], noise=.002)
        some = z.n[z.n % 10 < 7]                                                                 # the third rule helps in seven of ten sets
        for n, o in zip(z.n, z.order):
            for on in q.steps(o):
                if on & 4:
                    t[n, on] += .02 if n in set(some) else -.02
        d = pd.DataFrame([dict(segment=s, n=n, on=on, mdd=-30 + 2 * bool(on & 8) + .5 * bool(on & 16) + 2 * bool(on & 32) * (s == FULL)) for s in ("2012-16", FULL) for n, o in zip(z.n, z.order) for on in q.steps(o)])
        single = pd.DataFrame(dict(value=0., low=-1., high=1.), index=list(r52.PICK))
        v = q.verdict(t, d, single, z).set_index("key")
        self.assertEqual((v.verdict["breakout"], v.verdict["revenue"], v.verdict["pattern"]), ("站得住", "幫倒忙", "看不出來"))
        self.assertEqual((v.better["breakout"], v.better["revenue"], v.better["pattern"]), (100, 0, 70))
        self.assertEqual({r for r in q.RULES if v.calmer[r]}, {"order"})                             # half a point is not enough, nor one span
        np.testing.assert_allclose([v["fall_2012-16"]["order"], v[f"fall_{FULL}"]["above"], v["fall_2012-16"]["weak"], v[f"fall_{FULL}"]["weak"]], [2, .5, 0, 2], atol=1e-9)
        self.assertEqual(q.verdict(t, d, single.assign(low=.1), z).set_index("key").verdict["pattern"], "看不出來")    # a sure gain stock by stock does not replace the share of sets
        weak = q.gains(t, z)["breakout"].mean(axis=1)
        t2 = t.copy()                                                                             # the same gain every year, but it swings so much from quarter to quarter that the accounts leave room for luck
        for n, o in zip(z.n, z.order):
            for on in q.steps(o):
                if on & 1:
                    t2[n, on] += np.tile([.15, -.15, .15, -.15], 15) - .016
        a, b = (q.verdict(t2, d, single.assign(low=x), z).set_index("key").loc["breakout"] for x in (-1., .1))
        self.assertTrue(a.low < 0 < a.gain and weak.min() > 0)
        self.assertEqual((a.verdict, b.verdict), ("可能有用", "站得住"))
        full, none = (4 * t.xs(on, axis=1, level=1).mean(axis=None) for on in (127, 0))
        self.assertAlmostEqual(v.gain["breakout"], r52.points(.08, full, none), delta=.3)

    def test_both_groups(self):
        pairs = {("站得住", "可能有用"): "怎麼換都有用", ("可能有用", "可能有用"): "怎麼換都有用", ("站得住", "看不出來"): "只在電子股有用", ("幫倒忙", "站得住"): "只在非電子股有用", ("看不出來", "幫倒忙"): "看不出來", ("幫倒忙", "幫倒忙"): "幫倒忙", ("看不出來", "看不出來"): "看不出來"}
        for (a, b), want in pairs.items():
            self.assertEqual(q.together(a, b), want)

    def test_the_short_version(self):
        """Rules stay if they pass in both groups or soften the falls in both; not if they do one thing here and the other there."""
        row = lambda who, **k: [dict(who=who, key=r, verdict=k.get(r, ("看不出來", False))[0], calmer=k.get(r, ("看不出來", False))[1]) for r in q.RULES]
        v = pd.DataFrame(row("electronics", breakout=("站得住", True), revenue=("可能有用", False), pattern=("站得住", False), weak=("看不出來", True), above=("看不出來", True))
                         + row("others", breakout=("可能有用", False), revenue=("站得住", False), pattern=("看不出來", True), weak=("幫倒忙", True), above=("看不出來", False)))
        self.assertEqual(q.kept(v), ["breakout", "revenue", "weak"])

    def test_against_all_seven(self):
        rng = np.random.default_rng(4)
        d = pd.DataFrame([dict(who=w, n=n, segment=p, on=on, cagr=rng.normal(15, 3), mdd=rng.normal(-30, 3), entries=rng.integers(50, 90)) for w in q.WHO for n in range(30) for p in (*q.SPANS, FULL) for on in (0, 5, 127)])
        got = q.compared(d, d[d.on == 5]).set_index(["who", "segment"])
        self.assertEqual(len(got), 8)
        for (who, p), r in got.iterrows():
            a, b = (d[(d.who == who) & (d.segment == p) & (d.on == on)].set_index("n") for on in (5, 127))
            np.testing.assert_allclose(r[["cagr", "cagr_all", "mdd", "mdd_all", "change", "deeper", "more", "better"]].astype(float), [a.cagr.median(), b.cagr.median(), a.mdd.median(), b.mdd.median(), (a.cagr - b.cagr).median(), (a.mdd - b.mdd).median(), (a.entries - b.entries).median(), 100 * (a.cagr > b.cagr).mean()])
        t = pd.DataFrame([dict(segment=p, change=-1., deeper=-1.) for p in (*q.SPANS, FULL)])
        self.assertTrue(q.enough(t))
        self.assertFalse(q.enough(t.assign(change=[-1, -1.01, 0, 0])) or q.enough(t.assign(deeper=[-1.01, 0, 0, 0])))
        etf = pd.DataFrame(dict(cagr=[14., 15, 16, 15]), index=[*q.SPANS, FULL])
        w = q.whole(d, etf).set_index(["who", "segment"])
        for (who, p), r in w.iterrows():
            a, b = (d[(d.who == who) & (d.segment == p) & (d.on == on)].set_index("n") for on in (0, 127))
            np.testing.assert_allclose(r[["none", "all", "none_mdd", "all_mdd", "better", "ahead", "none_ahead"]].astype(float), [a.cagr.median(), b.cagr.median(), a.mdd.median(), b.mdd.median(), 100 * (b.cagr > a.cagr).mean(), 100 * (b.cagr > etf.cagr[p]).mean(), 100 * (a.cagr > etf.cagr[p]).mean()])

    def test_by_the_day_on_which_the_accounts_look(self):
        t, z = world(30)
        z = z.assign(day=z.n % 5)
        g, got = q.gains(t, z), q.by_day(t, z).set_index("key")
        for r in q.RULES:
            for day in range(5):
                self.assertAlmostEqual(got.loc[r, day], 400 * np.mean([g[r, n].mean() for n in z.n[z.day == day]]))


    def test_by_the_rules_that_were_on_before(self):
        """Set by set with loops; over all places the points are those of the verdict."""
        t, z = world(30, effect=(.004, 0, 0, .002, 0, -.003, .001))
        rng = np.random.default_rng(4)
        d = pd.DataFrame([dict(n=n, on=on, segment=p, mdd=-20 - 20 * rng.random()) for n, o in zip(z.n, z.order) for on in q.steps(o) for p in ("2012-16", FULL)])
        got, value = q.by_place(t, d, z), d[d.segment == FULL].set_index(["n", "on"]).mdd
        self.assertEqual(list(dict.fromkeys(got.key)), list(q.RULES))
        none, full = (np.mean([4 * t[n, on].mean() for n in z.n]) for on in (0, 127))
        turn, seen = 100 * (np.exp(full) - np.exp(none)) / (full - none), 0
        for k, r in enumerate(q.RULES):
            for before in range(7):
                some = [(n, sum(1 << int(x) for x in o[:before])) for n, o in zip(z.n, z.order) if o[before] == str(k)]
                line = got[(got.key == r) & (got.before == before)]
                self.assertEqual((len(line), line.sets.sum()), (min(1, len(some)), len(some)))
                if some:
                    self.assertAlmostEqual(line.gain.item(), turn * np.mean([4 * (t[n, on | 1 << k] - t[n, on]).mean() for n, on in some]))
                    self.assertAlmostEqual(line.fall.item(), np.mean([value[n, on | 1 << k] - value[n, on] for n, on in some]))
                    seen += 1
            mine = got[got.key == r]
            self.assertAlmostEqual((mine.gain * mine.sets).sum() / 30, turn * 4 * q.gains(t, z)[r].mean().mean())
        self.assertGreater(seen, 40)


class FakeTest(unittest.TestCase):
    def looks(self, seed=2):
        rng = np.random.default_rng(seed)
        days = pd.bdate_range("2012-01-05", "2026-12-10", freq="W-THU").repeat(3)
        x = pd.DataFrame({r: rng.normal(.3, 3, len(days)) for r in r52.PICK})
        x.loc[rng.random(len(x)) < .1, "breakout"] = np.nan
        return x.assign(day=days)

    def test_the_low_end(self):
        x = self.looks().dropna()
        a = r52.r41.interval(x.revenue, x.day, r52.LEVEL)
        g = x.groupby(x.day.dt.to_period("Q").astype(str)).revenue.agg(["sum", "count"])
        mean, low = q.low_end(np.stack([g["sum"], -g["sum"]]), g["count"].to_numpy(float))
        np.testing.assert_allclose([mean[0], low[0], mean[1]], [a["gap"], a["low"], -a["gap"]])
        self.assertAlmostEqual(low[1], -a["high"])

    def test_labels_of_worlds_without_rules(self):
        """The world as it is gives the labels of the summary; turned round, what helped harms."""
        t, z = world(60, seed=6, effect=[.01, -.01, .002, 0, 0, .004, 0], noise=.01)
        x = self.looks()
        single = pd.DataFrame({r: r52.r41.interval(x[r].dropna(), x.day[x[r].notna()], r52.LEVEL) for r in r52.PICK}).T.rename(columns=dict(gap="value"))
        d = pd.DataFrame([dict(segment=s, n=n, on=on, mdd=-30.) for s in ("2012-16", FULL) for n, o in zip(z.n, z.order) for on in q.steps(o)])
        got = q.fake_labels(t, x, z, np.stack([np.ones(60, int), -np.ones(60, int)]))
        self.assertEqual(got.iloc[0].to_dict(), q.verdict(t, d, single, z).set_index("key").verdict.to_dict())
        self.assertEqual((got.breakout.tolist(), got.revenue.tolist()), (["站得住", "幫倒忙"], ["幫倒忙", "站得住"]))
        rng = np.random.default_rng(8)
        many = q.fake_labels(*world(60, seed=9)[:1], x, world(60, seed=9)[1], rng.choice([-1, 1], (400, 60)))
        self.assertLess(many.isin(q.GOOD).mean().max(), .12)

    def test_single_stocks_in_these_worlds(self):
        """A rule that is steady stock by stock is sure as long as its quarters keep their signs, and no longer once some are turned; where the accounts swing it is sure only because of the stocks."""
        t, z = world(40, seed=3, noise=.0005)
        for n, o in zip(z.n, z.order):
            for on in q.steps(o):
                t[n, on] += .01 * bool(on & 4) + (.004 + np.tile([.15, -.15], 30)) * bool(on & 8)
        rng = np.random.default_rng(5)
        x = self.looks().assign(pattern=lambda d: 1 + rng.normal(0, .1, len(d)), order=lambda d: 1 + rng.normal(0, .1, len(d)))
        turned = np.where(np.isin(np.arange(60) % 12, (1, 3, 5, 8, 10)), -1, 1)                       # 25 of 60, fewer than half in every period
        got = q.fake_labels(t, x, z, np.stack([np.ones(60, int), turned]))
        self.assertEqual((got.pattern.tolist(), got.order[0]), (["站得住", "可能有用"], "站得住"))
        self.assertEqual(q.fake_labels(t, x.assign(order=x.order - 1), z, np.ones((1, 60), int)).order[0], "可能有用")


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 12

    def test_what_every_rule_adds(self):
        """Two dots and two ranges a rule on one scale, the rule that adds most to electronics first; hollow dots did not pass."""
        gain = dict(zip(q.RULES, (3., 7, 1, 5, -2, -4, 2)))
        v = pd.DataFrame([dict(who=w, key=r, gain=g / (1 + (w == "others")), low=g - 5, high=g + 6, better=80. - 10 * (w == "others"), verdict="站得住" if g > 4 else "可能有用" if g > 2 and w == "electronics" else "看不出來") for w in q.WHO for r, g in gain.items()])
        text = h.worth(v, dict.fromkeys(q.RULES, "看不出來") | dict(revenue="怎麼換都有用"))
        rows = re.findall(r'<div class="row" title="([^"]+)"><span>([^<]+)</span><i>(.*?)</i><b>(.*?)</b></div>', text)
        order = sorted(gain, key=lambda r: -gain[r])
        self.assertEqual([x[1] for x in rows], [h.RULE[r] for r in order])
        at = lambda x: f"{100 * (x + 12) / 28:.1f}"
        for (title, _, marks, numbers), r in zip(rows, order):
            g = gain[r]
            dots = re.findall(r'<em class="([^"]*)" style="left:([\d.]+)%"></em>', marks)
            self.assertEqual(dots, [("" if g > 2 else " no", at(g)), ("other" if g > 4 else "other no", at(g / 2))])
            bars = re.findall(r'<s class="(\w*)" style="left:([\d.]+)%;width:calc\(([\d.]+)% - ([\d.]+)%\)"></s>', marks)
            self.assertEqual(bars, [(k, at(g - 5), at(g + 6), at(g - 5)) for k in ("", "other")])
            self.assertEqual(marks.count("<u"), len(h.TICKS))
            self.assertEqual(re.findall(r"<span>([^<]+)</span>", numbers), [f"電子 {g:+.1f}".replace("-", "−"), f"非電子 {g / 2:+.1f}".replace("-", "−")])
        self.assertEqual(rows[0][0], "營收要成長（怎麼換都有用）：電子股每年 +7.0 點，範圍 2.0 至 13.0，80% 的組變好，站得住；非電子股每年 +3.5 點，範圍 2.0 至 13.0，70% 的組變好，站得住")
        self.assertEqual(re.findall(r'<small style="left:([\d.]+)%">([^<]+)</small>', text), [(at(x), s) for x, s in zip(h.TICKS, ("−10", "−5", "0", "+5", "+10", "+15"))])
        with self.assertRaises(AssertionError):                                                    # nothing may fall off the edge
            h.worth(v.assign(high=v.high + 8), dict.fromkeys(q.RULES, ""))

    def test_tables(self):
        gain = dict(zip(q.RULES, (3., 7, 1, 5, -2, -4, 2)))
        v = pd.DataFrame([dict(who=w, key=r, gain=g + 10 * (w == "others"), better=60 + g + 20 * (w == "others"), verdict=f"{w} {r}") for w in q.WHO for r, g in gain.items()])
        rows = h.rule_rows(v, {r: f"答 {r}" for r in q.RULES})
        self.assertEqual([r[0] for r in rows], [h.RULE[k] for k in sorted(gain, key=lambda k: -gain[k])])
        self.assertEqual((rows[0], rows[-1]), (["營收要成長", "答 revenue", "+7.0 點", "67%", "+17.0 點", "87%"], ["大盤轉弱全部賣", "答 weak", "−4.0 點", "56%", "+6.0 點", "76%"]))
        a = pd.DataFrame([dict(key=r, verdict_electronics=f"52 {r}", verdict_others=f"57 {r}") for r in q.RULES])
        self.assertEqual(h.label_rows(v, a)[1], ["法人和營收創高的先買", "52 order", "electronics order", "57 order", "others order"])
        etf = pd.DataFrame(dict(cagr=[10., 11, 12, 13], mdd=[-1., -2, -3, -4]), index=h.SPANS)
        w = pd.DataFrame([dict(who=who, segment=p, none=k + 10 * i, all=k + 10 * i + 5, none_mdd=-k - 20., all_mdd=-k - 10., none_ahead=k * 3., ahead=k * 7.) for i, who in enumerate(q.WHO) for k, p in enumerate(h.SPANS)])
        self.assertEqual(h.whole_rows(w, etf), [["電子股，隨便買", "0.0%", "1.0%", "2.0%", "3.0%", "−23.0%", "9%"], ["電子股，七條全用", "5.0%", "6.0%", "7.0%", "8.0%", "−13.0%", "21%"], ["非電子股，隨便買", "10.0%", "11.0%", "12.0%", "13.0%", "−23.0%", "9%"],
                                                ["非電子股，七條全用", "15.0%", "16.0%", "17.0%", "18.0%", "−13.0%", "21%"], ["0050 含息", "10.0%", "11.0%", "12.0%", "13.0%", "−4.0%", "—"]])
        s = pd.DataFrame([dict(who=who, segment=p, cagr=20. + k, cagr_all=22.5 + i, change=-2.4 - i, deeper=.3, better=40.4 + k) for i, who in enumerate(q.WHO) for k, p in enumerate(h.SPANS)])
        rows = h.short_rows(s)
        self.assertEqual((len(rows), rows[0], rows[7]), (8, ["電子股，2012–16", "22.5%", "20.0%", "−2.4 點", "+0.3 點", "40%"], ["非電子股，2017–26", "23.5%", "23.0%", "−3.4 點", "+0.3 點", "43%"]))

    def saved(self, name, *keys):
        """A saved table as a dictionary of lines, read without the programs of this round."""
        with open(q.OUT / f"{name}.csv", encoding="utf-8-sig", newline="") as file:
            return {tuple(r[k] for k in keys) if len(keys) > 1 else r[keys[0]]: r for r in csv.DictReader(file)}

    def test_rules_in_words(self):
        """What the report says about the seven rules, cell by cell."""
        text, v, a, f = self.text(), self.saved("verdict", "who", "key"), self.saved("answers", "key"), self.saved("fake", "key")
        place, day = self.saved("by_place", "who", "key", "before"), self.saved("by_day", "who", "key")
        one = lambda x: f"{float(x):.1f}".replace("-", "−")
        plus = lambda x: f"{float(x):+.1f}".replace("-", "−")
        E, O = "electronics", "others"
        words = dict(breakout="只買突破的", revenue="營收要成長", pattern="型態要強", order="法人和營收創高的先買", above="加權在季線上才買", weak="大盤轉弱全部賣", trail="沒跌就續抱")
        self.assertIn(f"電子股每年多賺 {one(v[E, 'breakout']['gain'])} 點，非電子股多 {one(v[O, 'breakout']['gain'])} 點", text)
        self.assertIn(f"電子股淺 {one(v[E, 'trail']['fall_2017-26'])} 點，非電子股淺 {one(v[O, 'trail']['fall_2017-26'])} 點。多賺的部分，電子股只有 {float(v[E, 'trail']['better']):.0f}% 的組變好", text)
        self.assertIn(f"大盤轉弱全部賣淺 {one(v[E, 'weak']['fall_2017-26'])} 點，季線上才買淺 {one(v[E, 'above']['fall_2017-26'])} 點", text)
        for k, name in words.items():
            sure = [v[who, k]["verdict"] in ("站得住", "可能有用") for who in (E, O)]
            answer = {(True, True): "怎麼換都有用", (True, False): "只在電子股有用", (False, True): "只在非電子股有用", (False, False): "看不出來"}[tuple(sure)]
            self.assertIn(f"| {name} | {answer} | " + " | ".join(f"{plus(v[who, k]['gain'])} 點 | {float(v[who, k]['better']):.0f}%" for who in (E, O)) + " |", text)
            self.assertIn(f"| {name} | {a[k]['verdict_electronics']} | {v[E, k]['verdict']} | {a[k]['verdict_others']} | {v[O, k]['verdict']} |", text)
        r = v[E, "revenue"]
        self.assertIn(f"多賺的範圍從 {one(r['low'])} 到 {one(r['high'])} 點，包含零。一檔一檔比才清楚：有成長的多漲 {one(r['stock'])} 點，範圍 {one(r['stock_low'])} 到 {one(r['stock_high'])}", text)
        self.assertIn(f"剛好 {float(v[O, 'order']['better']):.0f}% 的組變好", text)
        self.assertEqual(sum(float(day[who, k][str(d)]) > 0 for who in (E, O) for k in ("breakout", "revenue", "order", "trail") for d in range(5)), 40)
        self.assertIn("突破、營收、先買的順序、續抱，兩群、五天都是正的", text)
        self.assertIn("突破從每年 {} 點剩 {} 點，先買的順序從 {} 剩 {}，續抱從 {} 剩 {}".format(*[one(x) for k in ("breakout", "order", "trail") for x in (a[k]["gain_electronics"], v[E, k]["gain"])]), text)
        first, last = place[E, "weak", "0"], place[E, "weak", "6"]
        self.assertIn(f"電子股第一個加它，每年少 {one(-float(first['gain']))} 點；其他六條都有了才加，差不多打平（每年多 {one(last['gain'])} 點），最大回檔還是淺 {one(last['fall'])} 點", text)
        self.assertIn(f"它有 {one(f['weak']['both'])}% 的機會被誤判", text)
        self.assertIn(f"其他六條最高 {max(float(r['both']) for k, r in f.items() if k != 'weak'):.1f}%", text)
        for sentence in ("換掉我們訂的數字，三條規則還是有用", "現行做法不改", "這是看過結果才查的", "這是我的解讀，沒有另外驗證", "略高於事前訂的 5%", "不是 500 次獨立的檢驗", "這輪量不到挑規則的運氣", "研究先停在這一輪"):
            self.assertIn(sentence, text)

    def test_accounts_in_words(self):
        """All seven rules, none and the short version, once more from every set of numbers."""
        text, etf = self.text(), r52.read("etf").set_index("segment").etf
        d, s = (pd.read_csv(q.OUT / f"{n}.csv", encoding="utf-8-sig") for n in ("results", "short_results"))
        at = lambda x, who, p, on: x[(x.who == who) & (x.segment == p) & (x.on == on)].sort_values("n")
        plus = lambda x: f"{x:+.1f}".replace("-", "−")
        rate = lambda x: f"{x:.1f}%".replace("-", "−")
        spans, less = ("2012-16", "2017-23", "2024-26", "2017-26"), s.on.iloc[0]
        self.assertEqual((s.on.nunique(), less), (1, 1 + 2 + 8 + 16 + 64))                          # breakout, revenue, order, above, trail
        for who, name in (("electronics", "電子股"), ("others", "非電子股")):
            for on, words in ((0, "隨便買"), (127, "七條全用")):
                full = at(d, who, "2017-26", on)
                self.assertIn(f"| {name}，{words} | " + " | ".join(rate(np.median(at(d, who, p, on).cagr)) for p in spans) + f" | {rate(np.median(full.mdd))} | {100 * np.mean(full.cagr > etf['2017-26']):.0f}% |", text)
            for p in spans:
                a, b = at(s, who, p, less), at(d, who, p, 127)
                gap, deeper = a.cagr.to_numpy() - b.cagr.to_numpy(), a.mdd.to_numpy() - b.mdd.to_numpy()
                self.assertIn(f"| {name}，{p.replace('-', '–')} | {rate(np.median(b.cagr))} | {rate(np.median(a.cagr))} | {plus(np.median(gap))} 點 | {plus(np.median(deeper))} 點 | {100 * np.mean(gap > 1e-9):.0f}% |", text)
                if p == "2017-26" and who == "electronics":
                    self.assertIn(f"拿掉型態和大盤轉弱全部賣，電子股每年少 {-np.median(gap):.1f} 點，最大回檔深 {-np.median(deeper):.1f} 點", text)
                    self.assertIn(f"2017 到 2026 年每年少 {-np.median(gap):.1f} 點，最大回檔深 {-np.median(deeper):.1f} 點。事前訂的上限都是 1 點", text)
        better = np.mean(at(d, "electronics", "2017-26", 127).cagr.to_numpy() > at(d, "electronics", "2017-26", 0).cagr.to_numpy())
        self.assertIn(f"電子股有 {100 * better:.0f}% 的組變好，非電子股是全部", text)
        ahead = {(who, p): np.mean(at(d, who, p, 127).cagr > etf[p]) for who in q.WHO for p in spans}
        self.assertIn(f"2017 到 2026 年有 {100 * ahead['electronics', '2017-26']:.0f}% 的組贏過它；只看 2024 年以後，0050 每年 {rate(etf['2024-26'])}，只剩 {100 * ahead['electronics', '2024-26']:.0f}% 的組贏過", text)
        self.assertIn(f"500 組只有 {500 * ahead['others', '2017-26']:.0f} 組贏過", text)
        gap = {p: np.median(at(s, "others", p, less).cagr.to_numpy() - at(d, "others", p, 127).cagr.to_numpy()) for p in spans}
        self.assertIn(f"整段每年多 {gap['2017-26']:.1f} 點，但 2024 年以後每年少 {-gap['2024-26']:.1f} 點", text)
        self.assertIn("精簡版留五條：兩群都過關的，加上兩群都能讓回檔變淺的。拿掉的是「型態要強」和「大盤轉弱全部賣」", text)


if __name__ == "__main__":
    unittest.main()
