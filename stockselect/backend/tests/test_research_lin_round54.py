import research  # noqa: F401
import hashlib
import re
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_round54 as q
import research_lin_round54_html as h
from test_research_lin_round53 import Report


def small(seed=0, T=400, J=24, start="2023-03-01"):
    """Twenty-four stocks, about six candidates every Thursday, and what their trades earned."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range(start, periods=T)
    price = 100 * np.exp(np.cumsum(rng.normal(0, .02, (T, J)), axis=0))
    rows, paths = [], []
    for i in np.flatnonzero(days.weekday == 3):
        if 30 <= i < T - 2:
            for j in np.sort(rng.choice(J, 6, replace=False)):
                z = min(i + 1 + int(rng.integers(5, 90)), T - 1)
                rows.append((i, i + 1, z, j, z < T - 1))
                paths.append(price[i + 1:z + 1, j] / price[i + 1, j] * .999 / 1.001 - .006)
    t = pd.DataFrame(rows, columns=["i", "entry", "exit", "j", "closed"])
    t = t.assign(day=days[t.i], stock=[f"{1000 + j}" for j in t.j], name=[f"n{j}" for j in t.j], core=t.j < 16, seeded=(t.j < 6).astype(int), tier=rng.integers(0, 3, len(t)), origin="ours",
                 ret=[p[-1] - 1 for p in paths], high=(rng.random(len(t)) < .4).astype(int))
    return SimpleNamespace(key=q.FULL, days=days, t0=25, now=t, paths_now=paths, turn=rng.random((1000, len(t))), official=np.flatnonzero(t.core))


SPANS = [("2017-23", "2023-05-01", "2024-01-01"), ("2024-26", "2024-01-01", "2027-01-01"), (q.FULL, "2023-05-01", "2027-01-01")]


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes()).hexdigest(), "df4022eba5be61000c26a0b3bc3e6110a435b52b65d6d120e738120b12a148df")

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for part in ("做 200 次", "贏過其中 95%", "那 500 份隨機名單，每份 100 種順序", "至少八成名單", "1,000 種順序", "至少 75% 的順序", "深超過 1 點"):
            self.assertIn(part, text)
        self.assertEqual((q.SETS, q.BEATEN, q.LISTS, q.FEW, q.MANY, q.N, q.SHARE, q.DEEPER), (200, 95, 500, 100, 80, 1000, 75, 1))


class OrderTest(unittest.TestCase):
    def test_who_comes_first(self):
        """core and high, only core, only high, neither."""
        core, high, tier = np.array([1, 1, 0, 0]), np.array([1, 0, 1, 0]), np.array([0, 2, 1, 0])
        first = {how: [list(np.flatnonzero(x == v)) for v in sorted(set(x), reverse=True)] for how, x in q.layers(core, high, tier).items()}
        self.assertEqual(first, dict(now=[[0, 1], [2, 3]], high=[[0], [2], [1], [3]], reverse=[[1], [3], [0], [2]], core=[[0], [1], [2], [3]], only=[[0, 2], [1, 3]], none=[[0, 1, 2, 3]], three=[[1], [2], [0, 3]]))
        self.assertEqual(list(first), list(q.ORDERS))
        x = q.layers(core.astype(bool), high.astype(bool), tier)                             # true and false count as one and zero
        self.assertTrue(all((x[k] == v).all() for k, v in q.layers(core, high, tier).items()))

    def test_labels_are_dealt_within_an_evening(self):
        rng = np.random.default_rng(1)
        evening = rng.permutation(np.repeat([3, 8, 13, 18], [1, 4, 9, 6]))
        label = (rng.random(20) < .5).astype(int)
        seen, place = [], np.flatnonzero(evening == 13)
        for n in range(400):
            x = q.dealt(evening, label, np.random.default_rng(n))
            for e in (3, 8, 13, 18):
                self.assertEqual(x[evening == e].sum(), label[evening == e].sum())
            seen.append(x[place])
        share = np.mean(seen, axis=0)
        self.assertLess(np.abs(share - label[place].mean()).max(), .09)                      # every candidate of the evening gets one equally often
        self.assertGreater(len({tuple(x) for x in seen}), 50)

    def test_labels_are_dealt_by_hand(self):
        rng = SimpleNamespace(random=lambda n: np.array([.9, .1, .5, .2, .8]))
        got = q.dealt(np.array([2, 1, 2, 1, 2]), np.array([10, 20, 30, 40, 50]), rng)
        self.assertEqual(list(got), [50, 20, 10, 40, 30])                                    # evening 2: lowest number .5, then .8, then .9


class AccountTest(unittest.TestCase):
    def setUp(self):
        self.m = small()
        for target, name, new in ((q, "load", lambda key: self.m), (q.b43, "spans_of", lambda key: SPANS), (q, "N", 60), (q, "FEW", 20)):
            x = patch.object(target, name, new)
            x.start()
            self.addCleanup(x.stop)

    def test_layers_come_before_the_drawn_numbers(self):
        """By hand: walk through every evening of every account."""
        m, idx = self.m, self.m.official
        t = m.now.iloc[idx].reset_index(drop=True)
        layer = q.layers(t.seeded, t.high, t.tier)["high"]
        eq, filled = q.book(m, idx, layer, 5)
        u, passed = m.turn[:5, idx], 0
        for n in range(5):
            held = {}
            for e, d in t.groupby("entry", sort=True):
                held = {j: z for j, z in held.items() if z >= e}                              # sold during an earlier session
                free = 10 - len(held)
                queue = sorted(d.index, key=lambda k: (-layer[k], -u[n, k]))
                for k in queue:
                    if free and t.j[k] not in held and filled[n, k]:
                        held[t.j[k]], free = t.exit[k], free - 1
                    elif free and t.j[k] not in held:
                        self.fail((n, k))                                                    # there was room for it, and nothing before it was left out
                    else:
                        self.assertFalse(filled[n, k])
                        passed += 1
        self.assertGreater(passed, 50)

    def test_main_accounts(self):
        rows, years, taken = q.main_accounts((q.FULL, "high"))
        t = self.m.now.iloc[self.m.official]
        eq, filled = q.book(self.m, self.m.official, 2 * t.high + t.seeded, 60)
        self.assertEqual((len(rows), set(rows.order)), (180, {"high"}))
        for seg, a, z in SPANS:
            d = rows[rows.segment == seg].sort_values("seed")
            x = [q.b43.pf.seg_metrics(y, self.m.days, a, z) for y in eq]
            np.testing.assert_allclose(d.cagr, [v["cagr"] for v in x])
            np.testing.assert_allclose(d.mdd, [v["mdd"] for v in x])
            bought = self.m.days[t.entry]
            np.testing.assert_array_equal(d.entries, filled[:, (bought >= a) & (bought < z)].sum(axis=1))
        np.testing.assert_allclose(taken.taken, filled.mean(axis=0))
        self.assertEqual((list(taken.stock), list(taken.high)), (list(t.stock), list(t.high)))
        whole = years.pivot(index="seed", columns="year", values="gain")
        np.testing.assert_allclose((1 + whole / 100).prod(axis=1), eq[:, -1] / eq[:, self.m.t0 - 1])      # the years together are the whole account
        self.assertEqual(list(whole.columns), [2023, 2024])

    def test_entry_day_decides_the_period(self):
        """Signal on the last Thursday of the old period, bought on the first day of the new one."""
        m = self.m
        m.now, m.paths_now = m.now.iloc[:1].assign(j=1, core=True, i=100, entry=101, exit=105, day=m.days[100]), [np.ones(5)]
        m.turn, m.official = m.turn[:, :1], np.array([0])
        spans = [("2017-23", str(m.days[50].date()), str(m.days[101].date())), ("2024-26", str(m.days[101].date()), "2027-01-01")]
        with patch.object(q.b43, "spans_of", lambda key: spans):
            rows = q.main_accounts((q.FULL, "now"))[0]
        self.assertEqual(rows.groupby("segment").entries.max().to_dict(), {"2017-23": 0, "2024-26": 1})

    def test_wrong_labels(self):
        m = self.m
        x = q.wrong_labels((q.FULL, -1, 4))
        t = m.now.iloc[m.official]
        self.assertEqual((sorted(set(x.set)), len(x)), ([-1, 0, 1, 2], 12))
        self.assertEqual(x[x.set < 0].moved.max(), 0)
        self.assertGreater(x[x.set >= 0].moved.min(), 20)
        real = q.r47.figures(m, q.book(m, m.official, 2 * t.high + t.seeded, 20)[0]).groupby("segment").median()
        np.testing.assert_allclose(x[x.set < 0].set_index("segment").cagr, real.cagr)
        for n in range(3):
            label = q.dealt(t.i.to_numpy(), t.high.to_numpy(), np.random.default_rng([54, 1, n]))
            other = q.r47.figures(m, q.book(m, m.official, 2 * label + t.seeded, 20)[0]).groupby("segment").median()
            np.testing.assert_allclose(x[x.set == n].set_index("segment")[["cagr", "mdd"]], other[["cagr", "mdd"]])
        self.assertEqual(x[x.set >= 0].groupby("segment").cagr.nunique().min(), 3)

    def test_lists(self):
        m = self.m
        picks = {0: np.flatnonzero(m.now.j != 3), 1: np.flatnonzero(m.now.j % 5 > 0)}
        with patch.object(q.r47, "signals_of", lambda m, kind, n: picks[n]):
            x = q.lists((q.FULL, "random", 0, 2))
        for n, idx in picks.items():
            t = m.now.iloc[idx]
            a, b = (q.r47.figures(m, q.book(m, idx, layer, 20)[0]) for layer in (0 * t.high, t.high))           # core stocks play no part here
            d = x[x.n == n].set_index("segment")
            for seg in d.index:
                self.assertAlmostEqual(d.more[seg], (b.cagr - a.cagr)[seg].median())
                self.assertAlmostEqual(d.deeper[seg], (b.mdd - a.mdd)[seg].median())
                self.assertAlmostEqual(d.none[seg], a.cagr[seg].median())
                self.assertAlmostEqual(d.only_mdd[seg], b.mdd[seg].median())
            self.assertEqual((d.signals.iloc[0], d.highs.iloc[0]), (len(idx), t.high.sum()))
        self.assertGreater((x.more.abs() > .1).sum(), 3)

    def test_extremes(self):
        got = q.extremes(q.FULL)
        self.assertEqual(list(got.segment), ["2017-23", q.FULL, "2024-26"])
        self.assertGreater(got.known.min(), 5)
        self.assertEqual(got.same.max(), 0)
        with patch.object(q, "book", lambda m, idx, layer, n, real=q.book: real(m, idx, 0 * layer, n)):
            self.assertEqual(q.extremes(q.FULL).known.abs().max(), 0)                                 # a program that forgets the layers is found


class StockTest(unittest.TestCase):
    def test_evenings_by_hand(self):
        day = pd.to_datetime(["2020-01-02"] * 3 + ["2020-01-09"] * 2 + ["2020-04-02"] * 2)
        t = pd.DataFrame(dict(day=day, high=[1, 0, 0, 0, 0, 1, 0], ret=[.10, .02, .04, .5, .6, -.03, .01]))
        d = q.evenings(t)
        self.assertEqual((list(d.day), list(d.quarter)), ([day[0], day[5]], ["2020Q1", "2020Q2"]))   # an evening without a revenue high says nothing
        np.testing.assert_allclose(d.gap, [7, -4])
        self.assertEqual((list(d.with_high), list(d.without)), ([1, 1], [2, 1]))

    def test_interval(self):
        rng = np.random.default_rng(3)
        d = pd.DataFrame(dict(quarter=np.repeat([f"q{k}" for k in range(40)], 6), gap=np.repeat(rng.normal(1, 3, 40), 6) + rng.normal(0, .1, 240)))
        mean, low, high = q.interval(d)
        self.assertAlmostEqual(mean, d.gap.mean())
        means = d.groupby("quarter").gap.mean()
        self.assertAlmostEqual(high - low, 2 * 1.96 * means.std() / 40 ** .5, delta=.25)     # whole quarters, not 240 separate evenings
        self.assertTrue(low < mean < high)
        same = pd.DataFrame(dict(quarter=np.repeat(["a", "b", "c"], [1, 5, 20]), gap=2.))      # quarters of different length: the average stays an average
        np.testing.assert_allclose(q.interval(same), [2, 2, 2])

    def test_one_by_one(self):
        t = small().now
        with patch.object(q.b43.pf, "SEGMENTS", [s for s in q.b43.pf.SEGMENTS if s[0] != "2012-16"]):
            x = q.one_by_one(t).set_index("period")
        self.assertEqual(list(x.index), ["全部", "2017-23", "2024-26", q.FULL])
        d = q.evenings(t[t.day < "2024"])
        self.assertAlmostEqual(x.gap["2017-23"], d.gap.mean())
        self.assertEqual((x.evenings["2017-23"], x.with_high["2017-23"], x.quarters["2017-23"]), (len(d), d.with_high.sum(), d.quarter.nunique()))
        self.assertEqual(x.evenings["全部"], x.evenings["2017-23"] + x.evenings["2024-26"])
        self.assertAlmostEqual(x.better["全部"], 100 * (q.evenings(t).gap > 0).mean())

    def test_swapped(self):
        keys = dict(account=q.FULL, day="2020-01-02", stock=["1", "2", "3"], name=["a", "b", "c"], high=[1, 0, 1], seeded=[0, 1, 1], ret=[.2, -.1, .3])
        t = pd.concat([pd.DataFrame(keys).assign(order="now", taken=[.1, .9, .5]), pd.DataFrame(keys).assign(order="high", taken=[.8, .2, .6]), pd.DataFrame(keys).assign(order="none", taken=0.)])
        s, x = q.swapped(t)
        s = s.set_index("what")
        np.testing.assert_allclose(s.purchases, [.8, .7])
        np.testing.assert_allclose(s.average, [100 * (.7 * .2 + .1 * .3) / .8, -10])
        np.testing.assert_allclose(s.highs, [100, 0])
        np.testing.assert_allclose(s.core, [12.5, 100])
        self.assertEqual(list(x.stock), ["3", "2", "1"])
        np.testing.assert_allclose(x.effect, [3, 7, 14])


def orders(more=2., reverse=-1., by=None, mdd=0.):
    """Accounts of five orderings: the present order, revenue first, and the other way round."""
    rows = []
    for seg in (*q.PERIODS, q.FULL):
        for how, gain, fall in (("now", 0, 0), ("high", (by or {}).get(seg, more), mdd), ("reverse", reverse, 0)):
            rows += [dict(order=how, segment=seg, seed=s, cagr=20 + s + gain, mdd=-20 - s + fall, entries=100 + s) for s in range(5)]
    return pd.DataFrame(rows)


def labels(beaten=200):
    return pd.concat([pd.DataFrame(dict(segment=seg, set=np.arange(-1, 200), cagr=np.r_[10., np.where(np.arange(200) < (beaten if seg == q.FULL else 0), 9., 11.)])) for seg in (*q.PERIODS, q.FULL)])


def random_lists(better=500, by=None):
    return pd.concat([pd.DataFrame(dict(kind=kind, segment=seg, n=np.arange(500), more=np.where(np.arange(500) < (better if kind == "random" else 0), 1., -1.) if seg == q.FULL else (by or {}).get(seg, 1.) if kind == "random" else -5.))
                      for seg in (*q.PERIODS, q.FULL) for kind in ("random", "amount")])


class AnswerTest(unittest.TestCase):
    def test_paired_by_ordering(self):
        rows = orders()
        rows.loc[(rows.order == "high") & (rows.segment == q.FULL), "cagr"] = [21, 20, 23, 30, 24]           # against 20 to 24
        rows.loc[(rows.order == "high") & (rows.segment == q.FULL), "mdd"] = [-20, -20, -20, -20, -40]       # against -20 to -24
        p = q.paired(rows.sample(frac=1, random_state=1)).set_index(["order", "segment"]).loc[("high", q.FULL)]
        np.testing.assert_allclose(p[["cagr", "more", "better", "mdd", "shallower", "mdd_gap", "entries"]].astype(float), [23, 1, 60, -20, 1, 2, 102])

    def test_all_gates_pass(self):
        v = q.verdict(q.paired(orders()), labels(), random_lists())
        self.assertEqual((len(v), v.passed.all(), list(v.question)), (5, True, [1, 1, 2, 2, 2]))
        self.assertEqual(q.decision(v), "建議放進前瞻紀錄")

    def test_every_gate_on_its_edge(self):
        edge = [(dict(w=labels(190)), dict(w=labels(189)), 0), (dict(x=random_lists(400)), dict(x=random_lists(399)), 1), (dict(x=random_lists(by={"2017-23": 0.})), dict(x=random_lists(by={"2017-23": -.01})), 1),
                (dict(p=orders(reverse=-.01)), dict(p=orders(reverse=0.)), 2), (dict(p=orders(by={"2012-16": 0.})), dict(p=orders(by={"2012-16": -.01})), 3), (dict(p=orders(mdd=-1.)), dict(p=orders(mdd=-1.01)), 4)]
        base = dict(p=orders(), w=labels(), x=random_lists())
        for good, bad, gate in edge:
            for case, passes in ((good, True), (bad, False)):
                a = base | case
                v = q.verdict(q.paired(a["p"]), a["w"], a["x"])
                self.assertEqual(list(v.passed), [k != gate or passes for k in range(5)], (gate, passes))
                self.assertEqual(q.decision(v), "建議放進前瞻紀錄" if passes else "不改，買進順序不再測" if gate < 2 else "不改，記為線索")

    def test_three_quarters_of_the_orderings(self):
        rows = orders()
        at = (rows.order == "high") & (rows.segment == q.FULL)
        for gains, passes in (([1, 1, 1, 1, -9], True), ([1, 1, 1, -9, -9], False), ([1, 1, 1, 0, 0], False)):
            rows.loc[at, "cagr"] = 20 + np.arange(5) + gains
            self.assertEqual(q.verdict(q.paired(rows), labels(), random_lists()).passed[2], passes, gains)


class ReportTest(Report, unittest.TestCase):
    h, n = h, q

    def test_every_order_has_a_name(self):
        self.assertEqual(set(h.NAMES), set(q.ORDERS))
        p = q.read("orders").set_index(["order", "segment"])
        for k, name in h.NAMES.items():
            self.assertIn(f"| {name} | {p.cagr[(k, '2012-16')]:.1f}% |", self.text())

    def test_histogram(self):
        """200 dealt labels: 120 in one bar, 48 to the right of the real one."""
        fake = [22.2] * 32 + [24.1] * 120 + [26.9] * 48
        text = h.histogram(pd.DataFrame([dict(set=k, cagr=c) for k, c in enumerate(fake)] + [dict(set=-1, cagr=25.)]))
        self.assertEqual([round(float(x)) for x in re.findall(r"height:([\d.]+)%", text)], [0, 0, 0, 27, 0, 0, 0, 100, 0, 0, 0, 0, 40, 0, 0])
        self.assertIn('<u style="left:60.00%"', text)                 # 25 between 20.5 and 28
        self.assertIn('<small style="left:46.67%">24%</small>', text)
        self.assertIn('title="每年 24.0% 到 24.5%：120 次"', text)


if __name__ == "__main__":
    unittest.main()
