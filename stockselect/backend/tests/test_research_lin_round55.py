import research  # noqa: F401
import hashlib
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_round55 as q
import research_lin_round55_html as h
from test_research_lin_round53 import Report

SPANS = [("2017-23", "2023-05-01", "2024-01-01"), ("2024-26", "2024-01-01", "2027-01-01"), (q.FULL, "2023-05-01", "2027-01-01")]


def small(seed=0, T=400, J=24):
    """Twenty-four stocks with big moves, six candidates every Thursday, and a market that is weak a fifth of the time."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2023-03-01", periods=T)
    close = 100 * np.exp(np.cumsum(rng.normal(.002, .035, (T, J)), axis=0))
    o = np.vstack([close[:1], close[:-1] * np.exp(rng.normal(0, .005, (T - 1, J)))])
    weak = np.zeros(T, bool)
    for a in range(40, T - 5, 45):
        weak[a:a + int(rng.integers(2, 16))] = True
    rows, paths = [], []
    for i in np.flatnonzero(days.weekday == 3):
        if 30 <= i < T - 2 and not weak[i]:
            for j in np.sort(rng.choice(J, 6, replace=False)):
                z = min(i + 1 + int(rng.integers(5, 120)), T - 1)
                rows.append((i, i + 1, z, j, z < T - 1))
                x = close[i + 1:z + 1, j] * .999 / (o[i + 1, j] * 1.001) - .006
                if z < T - 1:
                    x[-1] = o[z, j] * .999 / (o[i + 1, j] * 1.001) - .006
                paths.append(x)
    t = pd.DataFrame(rows, columns=["i", "entry", "exit", "j", "closed"])
    t = t.assign(day=days[t.i], stock=[f"{1000 + j}" for j in t.j], name=[f"n{j}" for j in t.j], core=t.j < 16, seeded=(t.j < 6).astype(int), origin="ours", ret=[p[-1] - 1 for p in paths])
    w = SimpleNamespace(key=q.FULL, days=days, t0=25, t=t, paths=paths, arrays=(o,), close=close, can=np.tile(np.arange(T)[:, None], (1, J)), last=np.full(J, T - 1), sell=dict(now=weak))
    m = SimpleNamespace(key=q.FULL, days=days, t0=25, free=q.b43.close_out(w, t, paths), sold=dict(now=q.kept(w, np.inf)), turn=rng.random((1000, len(t))), luck=rng.random((1000, len(t))), members=None)
    return m, w


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes()).hexdigest(), "258e21a40a5c1a80116b23ed08d06faa9f44f5b2c71c4453c84bcc12acd1ae28")

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for part in ("500 份隨機名單，2017–26 年至少八成", "各 100 種", "1,000 種", "深超過 1 點", "10%、15%、25%、30%", "賺不到 20%", "分成五組"):
            self.assertIn(part, text)
        self.assertEqual((q.LISTS, q.MANY, q.FEW, q.N, q.DEEPER, q.OTHERS, q.MAIN, q.PARTS), (500, 80, 100, 1000, 1, (10, 15, 25, 30), 20, 5))
        self.assertEqual((q.r47.FEW, q.r47.TOP, q.r47.LOOK), (100, 150, 120))


class TradeTest(unittest.TestCase):
    def test_kept_by_hand(self):
        """Day by day: on a weak day a holding that would bring less than the mark is sold at the next open."""
        m, w = small()
        o, weak, sold = w.arrays[0], w.sell["now"], {}
        for gain in (*q.MARKS, 0, np.inf, -np.inf):
            t, paths = q.kept(w, gain)
            sold[gain] = 0
            for k, r in enumerate(w.t.itertuples()):
                end = r.exit
                for d in range(r.entry, min(r.exit, len(weak) - 1)):
                    if weak[d] and 100 * (w.close[d, r.j] * .999 / (o[r.entry, r.j] * 1.001) - .006 - 1) < gain:
                        end = d + 1
                        break
                self.assertEqual((t.exit[k], len(paths[k])), (end, end - r.entry + 1), (gain, k))
                if end < r.exit or r.closed:
                    self.assertAlmostEqual(t.ret[k], o[end, r.j] * .999 / (o[r.entry, r.j] * 1.001) - 1.006)
                np.testing.assert_allclose(paths[k][:-1], w.paths[k][:end - r.entry])
                sold[gain] += end < r.exit
        self.assertEqual(sold[-np.inf], 0)
        order = [sold[g] for g in (-np.inf, 0, *q.MARKS, np.inf)]
        self.assertTrue(all(a < b for a, b in zip(order, order[1:])), order)                     # the higher the mark, the more is sold

    def test_twenty_percent_is_the_rule_of_round_45(self):
        _, w = small(1)
        t, paths = q.b43.close_out(w, *q.r45.trim(w, q.r45.chosen(w, q.r45.decisions(w, q.r45.flags(w, "gain20")))))
        mine, legs = q.kept(w, 20)
        pd.testing.assert_frame_equal(mine, t)
        self.assertTrue(all((a == b).all() for a, b in zip(paths, legs)))

    def test_load(self):
        m, w = small()
        with patch.object(q.r47, "load", lambda key: m), patch.object(q.r45, "load", lambda key: w):
            q.load.cache_clear()
            self.addCleanup(q.load.cache_clear)
            got = q.load(q.FULL)
            self.assertEqual(list(got.kept), [10, 15, 20, 25, 30])
            pd.testing.assert_frame_equal(got.kept[25][0], q.kept(w, 25)[0])
            self.assertEqual(list(q.ways(got)), ["now", 10, 15, 20, 25, 30])
            q.load.cache_clear()
            w.t = w.t.assign(j=w.t.j[::-1].to_numpy())
            with self.assertRaises(AssertionError):
                q.load(q.FULL)


class AccountTest(unittest.TestCase):
    def setUp(self):
        self.m, self.w = small()
        self.m.kept = {g: q.kept(self.w, g) for g in q.MARKS}
        for target, name, new in ((q, "load", lambda key: self.m), (q.b43, "spans_of", lambda key: SPANS), (q, "N", 40), (q.r45, "load", lambda key: self.w)):
            x = patch.object(target, name, new)
            x.start()
            self.addCleanup(x.stop)

    def test_official(self):
        m = self.m
        rows, years, taken = q.official(q.FULL)
        idx = np.flatnonzero(m.free[0].core)
        self.assertEqual((list(dict.fromkeys(rows.way)), len(rows)), (["now", 10, 15, 20, 25, 30], 6 * 3 * 40))
        for way in ("now", 20, 30):
            t, paths = m.sold["now"] if way == "now" else m.kept[way]
            s = t.iloc[idx].reset_index(drop=True)
            eq, filled = q.b43.book(s, [paths[k] for k in idx], 2 * s.seeded.to_numpy() + m.turn[:40, idx], m.t0, len(m.days), 10, np.ones(len(idx), bool))[:2]
            for seg, a, z in SPANS:
                d = rows[(rows.way == way) & (rows.segment == seg)].sort_values("seed")
                x = [q.b43.pf.seg_metrics(y, m.days, a, z) for y in eq]
                np.testing.assert_allclose(d.cagr, [v["cagr"] for v in x])
                np.testing.assert_allclose(d.mdd, [v["mdd"] for v in x])
            whole = years[years.way == way].pivot(index="seed", columns="year", values="gain")
            np.testing.assert_allclose((1 + whole / 100).prod(axis=1), eq[:, -1] / eq[:, m.t0 - 1])
            np.testing.assert_allclose(taken[f"taken_{way}"], filled.mean(axis=0))
            np.testing.assert_allclose(taken[f"ret_{way}"], 100 * s.ret)
            self.assertEqual(list(taken[f"exit_{way}"]), list(m.days[s.exit]))
        self.assertEqual(list(taken.stock), list(m.free[0].stock[idx]))

    def test_lists(self):
        m = self.m
        picks = {3: np.flatnonzero(m.free[0].j % 2 == 0), 4: np.flatnonzero(m.free[0].j < 20)}
        with patch.object(q.r47, "signals_of", lambda m, kind, n: picks[n]):
            x = q.lists((q.FULL, "random", 3, 2))
        self.assertEqual((len(x), set(x.kind), sorted(set(x.n))), (2 * 5 * 3, {"random"}, [3, 4]))
        for n, idx in picks.items():
            now = q.r47.account(m, m.sold["now"], idx)
            for way in (15, 20):
                got, d = q.r47.account(m, m.kept[way], idx), x[(x.n == n) & (x.mark == way)].set_index("segment")
                for seg, a, z in SPANS:
                    self.assertAlmostEqual(d.more[seg], (got.cagr - now.cagr)[seg].median())
                    self.assertAlmostEqual(d.deeper[seg], (got.mdd - now.mdd)[seg].median())
                    self.assertAlmostEqual(d.now[seg], now.cagr[seg].median())
                    self.assertAlmostEqual(d.kept_mdd[seg], got.mdd[seg].median())
                    t = m.free[0].iloc[idx]
                    self.assertAlmostEqual(d.own[seg], 100 * t[(t.day >= a) & (t.day < z)].ret.mean())
        self.assertGreater((x.more.abs() > .1).sum(), 20)

    def test_check(self):
        m = self.m
        rows = q.official(q.FULL)[0]
        with tempfile.TemporaryDirectory() as d, patch.object(q.r45, "CACHE", Path(d)):
            for way, name in (("now", "now"), (20, "gain20")):
                x = rows[rows.way == way].drop(columns="way").assign(rule="E2", setting="main")
                pd.to_pickle(dict(rows=pd.concat([x, x.assign(rule="Q", cagr=0.), x.assign(setting="slots5", cagr=0.)])), Path(d) / f"done_{q.FULL}_{name}.pkl")
            got = q.check(q.FULL)
            self.assertEqual({k: v for k, v in got.items() if k != "account"}, dict(accounts_now=120, gap_now=0., accounts_20=120, gap_20=0., gap_all=0., gap_nothing=0.))
            x = pd.read_pickle(Path(d) / f"done_{q.FULL}_gain20.pkl")["rows"]
            pd.to_pickle(dict(rows=x.assign(cagr=x.cagr + 1e-3)), Path(d) / f"done_{q.FULL}_gain20.pkl")
            self.assertAlmostEqual(q.check(q.FULL)["gap_20"], 1e-3)
            m.sold["now"] = m.free
            with self.assertRaises(AssertionError):
                q.check(q.FULL)


def orders(**more):
    """The official strategy with five orderings; more: gain of a mark in the whole time."""
    rows = []
    for seg in (*q.PERIODS, q.FULL):
        for way in ("now", *q.MARKS):
            gain = 0 if way == "now" else more.get(f"m{way}", 1.) if seg == q.FULL else -3.
            rows += [dict(way=way, segment=seg, seed=s, cagr=20 + s + gain, mdd=-20 - s - (way != "now")) for s in range(5)]
    return pd.DataFrame(rows)


def drawn(better=400, by=None, amount=1., rise=1., deeper=0., mark=20):
    """Five hundred random lists and the two that could be chosen before; other marks look bad and must not count."""
    x = []
    for seg in (*q.PERIODS, q.FULL):
        gain = np.where(np.arange(500) < better, 1., -1.) if seg == q.FULL else np.full(500, (by or {}).get(seg, .5))
        x.append(pd.DataFrame(dict(kind="random", segment=seg, n=np.arange(500), more=gain, deeper=0. if seg == q.FULL else deeper, own=np.arange(500.))))
        x += [pd.DataFrame(dict(kind=kind, segment=seg, n=[0], more=v if seg == q.FULL else -7., deeper=-9., own=3.)) for kind, v in (("amount", amount), ("rise", rise), ("ai", .25))]
    d = pd.concat(x).assign(now=20., now_mdd=-20.)
    d = d.assign(kept=d.now + d.more, kept_mdd=d.now_mdd + d.deeper)
    return pd.concat([d.assign(mark=mark), d.assign(mark=15, more=-5., deeper=-5.)], ignore_index=True)


class AnswerTest(unittest.TestCase):
    def test_paired_by_ordering(self):
        rows = orders()
        rows.loc[(rows.way == 20) & (rows.segment == q.FULL), "cagr"] = [21, 20, 23, 30, 24]                  # against 20 to 24
        rows.loc[(rows.way == 20) & (rows.segment == q.FULL), "mdd"] = [-20, -20, -20, -20, -40]              # against -20 to -24
        p = q.paired(rows.sample(frac=1, random_state=1))
        p = p[(p.way == 20) & (p.segment == q.FULL)].iloc[0]
        np.testing.assert_allclose(p[["cagr", "more", "better", "mdd", "deeper"]].astype(float), [23, 1, 60, -20, 1])

    def test_summary(self):
        s = q.summary(drawn(420)).set_index(["kind", "mark", "segment"])
        r = s.loc[("random", 20, q.FULL)]
        np.testing.assert_allclose(r[["lists", "better", "more", "low", "high", "own", "kept"]].astype(float), [500, 84, 1, -1, 1, 249.5, 21])
        self.assertEqual(s.lists[("amount", 20, q.FULL)], 1)

    def test_every_gate_on_its_edge(self):
        base = dict(p=orders(), x=drawn())
        v = q.verdict(q.paired(base["p"]), q.summary(base["x"]))
        self.assertEqual((v.passed.tolist(), q.decision(v)), ([True] * 5, "建議放進前瞻紀錄"))
        edge = [(dict(x=drawn(399)), 0), (dict(x=drawn(by={"2017-23": 0.})), 1), (dict(x=drawn(amount=0.)), 2), (dict(x=drawn(rise=-.1)), 2), (dict(x=drawn(deeper=-1.01)), 3), *((dict(p=orders(**{f"m{g}": 0.})), 4) for g in q.OTHERS)]
        for bad, gate in edge:
            a = base | bad
            v = q.verdict(q.paired(a["p"]), q.summary(a["x"]))
            self.assertEqual((v.passed.tolist(), q.decision(v)), ([k != gate for k in range(5)], "放掉，照舊全部賣"), (gate, bad.keys()))
        for good in (dict(x=drawn(deeper=-1.)), dict(p=orders(m20=-5.)), dict(x=drawn(by={"2012-16": .01}))):       # the mark of 20 itself is judged on other lists
            a = base | good
            self.assertTrue(q.verdict(q.paired(a["p"]), q.summary(a["x"])).passed.all())

    def test_the_file_reads_back(self):
        """Saved and read again, the ways are text; the answers stay the same."""
        with tempfile.TemporaryDirectory() as d, patch.object(q, "OUT", Path(d)):
            q.save(orders(m25=-1.), "official")
            q.save(drawn(), "lists")
            p, s, v, r, g, word = q.summarize()
        self.assertEqual((v.passed.tolist(), word), ([True, True, True, True, False], "放掉，照舊全部賣"))
        self.assertEqual(r.set_index("segment").beaten[q.FULL], 20)                                          # the AI list gains .25, and 100 of 500 lists gain less
        self.assertEqual((r.set_index("segment").official[q.FULL], r.set_index("segment").ai[q.FULL]), (1, .25))

    def test_groups(self):
        x = drawn(400)
        g = q.groups(x.sample(frac=1, random_state=2))
        self.assertEqual((list(g.group), list(g.lists)), ([1, 2, 3, 4, 5], [100] * 5))
        self.assertEqual((list(g.better), list(g.more)), ([100, 100, 100, 100, 0], [1, 1, 1, 1, -1]))        # the lists whose stocks earned most are the last hundred
        np.testing.assert_allclose(g.own, [49.5, 149.5, 249.5, 349.5, 449.5])

    def test_credit(self):
        t = pd.DataFrame(dict(day="2023-01-05", stock=["1", "2", "3", "4"], name=["a", "b", "c", "d"], account=q.FULL, taken_now=[.5, 1., .2, 1.], ret_now=[10., 5., 30., 94.842314], exit_now=pd.to_datetime(["2023-05-12", "2024-02-01", "2025-01-02", "2017-08-15"]), ret_20=[70., 5., -20., 94.842314 + 2e-14]))
        c = q.credit(t)
        self.assertEqual((list(c.stock), list(c.year)), (["3", "1"], [2025, 2023]))
        np.testing.assert_allclose(c.effect, [-1, 3])


class ReportTest(Report, unittest.TestCase):
    h, n = h, q

    def test_groups(self):
        text = h.parts(pd.DataFrame(dict(group=[1, 2, 3, 4, 5], own=[4., 5, 6, 7, 8], more=[-.6, -.3, 0., 1.5, 2.7], better=[20., 30, 50, 80, 95])))
        self.assertEqual(re.findall(r'<em class="(\w+)" style="left:([\d.]+)%;width:([\d.]+)%">', text),
                         [("less", "18.00", "12.00"), ("less", "24.00", "6.00"), ("more", "30.00", "0.00"), ("more", "30.00", "30.00"), ("more", "30.00", "54.00")])
        self.assertEqual(re.findall(r"<b>([^<]+)</b>", text), ["−0.6", "−0.3", "+0.0", "+1.5", "+2.7"])
        self.assertEqual(re.findall(r"<span>([^<]+)</span>", text), ["第 1 組（漲最少）", "第 2 組", "第 3 組", "第 4 組", "第 5 組（漲最多）"])


if __name__ == "__main__":
    unittest.main()
