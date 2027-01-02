import research  # noqa: F401
import hashlib
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_round20 as r20
import research_lin_round53 as n
import research_lin_round53_html as h
from test_research_lin_round52 import after_a_holiday, market


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((n.OUT / "design.md").read_bytes()).hexdigest(), "280291e4e8bfe346658a8d7bf951689252edfb505815cd78d9c911a8d5407059")

    def test_the_numbers_of_the_design(self):
        text = (n.OUT / "design.md").read_text(encoding="utf-8")
        for part in ("要重新判定的共 37 項", "500 份隨機名單", "每份 100 種順序", "1,000 種買進順序", "做 200 次", "贏過 95%", "最多放滿", "現金不計利息"):
            self.assertIn(part, text)
        self.assertEqual((n.r47.DRAWN["random"], n.r47.FEW, n.r44.N, n.SETS), (500, 100, 1000, 200))


class SignalTest(unittest.TestCase):
    def test_the_old_way_is_round_20(self):
        for m in (market(), after_a_holiday()[0]):
            old = r20.signals(m.b, m.tw, m.t0)
            pd.testing.assert_frame_equal(n.signals(m.b, m.tw, m.t0, "blank"), old)
            self.assertGreater(len(old), 40)

    def test_the_old_way_is_round_20_in_every_corner(self):
        """Many short markets that end on a Thursday, with stocks that trade just enough or not quite, and an index close to its line."""
        found = 0
        for seed in range(12):
            m = market(T=242 + 5 * (seed % 3) - 1, seed=seed)
            last = np.flatnonzero(m.days.weekday == 3)[-1] + 1
            b, rng = m.b.iloc[:last].copy(), np.random.default_rng(seed)
            b["amt"] = b.amt.to_numpy() * np.geomspace(.03, 1, b.amt.shape[1])[::-1]
            b.loc[b.index[-1], "c"] = (b.h.max() * 1.05).to_numpy()                         # everything breaks out on the very last day
            tw = pd.Series(8000 * np.exp(np.cumsum(rng.normal(0, .004, last))), b.index)
            old = r20.signals(b, tw, m.t0)
            pd.testing.assert_frame_equal(n.signals(b, tw, m.t0, "blank"), old)
            found += len(old)
        self.assertGreater(found, 100)

    def test_the_correction_only_adds_the_twelve_weeks_after_the_holiday(self):
        m, monday = after_a_holiday()
        old, new = r20.signals(m.b, m.tw, m.t0), n.signals(m.b, m.tw, m.t0)
        inside = lambda x: (m.days[x.i] > monday) & (m.days[x.i] < monday + pd.Timedelta(weeks=13))
        self.assertEqual((inside(old).sum(), inside(new).sum() > 0), (0, True))
        pd.testing.assert_frame_equal(new[~inside(new)].reset_index(drop=True), old)
        for i, j in zip(new.i, new.j):                                                     # by hand: above every price of the last twelve weeks in which anything was traded
            week = m.days.to_period("W-SUN")
            before = [w for w in week.unique() if w < week[i]][-12:]
            self.assertGreater(m.b.c.iloc[i, j], m.b.h.iloc[np.isin(week, before), j].max())
        plain = market()
        for closed in ("skip", "calendar"):
            pd.testing.assert_frame_equal(n.signals(plain.b, plain.tw, plain.t0, closed), r20.signals(plain.b, plain.tw, plain.t0))


class WorldTest(unittest.TestCase):
    def state(self):
        return [(k, getattr(v, "OUT", None), getattr(v, "CACHE", None), getattr(v, "ProcessPoolExecutor", None)) for k, v in n.ROUNDS.items()] + [r20.signals, n.r46.fetch]

    def test_everything_comes_back(self):
        before = self.state()
        with self.assertRaises(ZeroDivisionError):
            with n.world("skip") as root:
                self.assertEqual(root, n.ROOT / "skip")
                self.assertIs(n.b43.r, r20)
                self.assertEqual(r20.signals.keywords, dict(closed="skip"))
                for k, v in n.ROUNDS.items():
                    self.assertEqual(v.OUT, root / "out" / f"lin_round{k}")
                    if hasattr(v, "CACHE"):
                        self.assertEqual(v.CACHE, root / f"lin_round{k}")
                    if hasattr(v, "ProcessPoolExecutor"):
                        self.assertEqual(v.ProcessPoolExecutor.keywords, dict(initializer=n.enter, initargs=("skip",)))
                self.assertEqual((n.r46.fetch.func, n.r46.fetch.args), (n.highs_and_lows, (n.r46.OUT,)))
                raise ZeroDivisionError
        self.assertEqual(self.state(), before)
        self.assertEqual(n.b43.fetch.CACHE, n.b43.CACHE)                                   # downloads are read where they always were

    def test_nothing_is_kept_in_memory(self):
        with patch.object(n.b43.load, "cache_clear") as a, patch.object(n.r47.load, "cache_clear") as b:
            with n.world("blank"):
                self.assertEqual((a.call_count, b.call_count), (1, 1))
            self.assertEqual((a.call_count, b.call_count), (2, 2))

    def test_index_prices_are_copied(self):
        with tempfile.TemporaryDirectory() as folder:
            n.highs_and_lows(Path(folder))
            self.assertEqual((Path(folder) / "taiex.csv").read_bytes(), (n.OUT.parent / "lin_round46" / "taiex.csv").read_bytes())


class JudgementTest(unittest.TestCase):
    def test_what_the_older_rounds_said(self):
        a = n.answers(n.OUT.parent)
        self.assertEqual((len(a), a["round"].value_counts().to_dict()), (37, {45: 12, 46: 10, 44: 7, 43: 6, 47: 1, 48: 1}))
        self.assertEqual(a[a.holds].what.tolist(), ["研究基準沒有虛胖", "倖存者偏差不明顯", "研究基準 2017–26 贏 0050", "研究基準 2012–16 贏 0050", "研究基準回檔比 0050 淺", "研究基準看大盤出場有用"])
        self.assertTrue(a.what.is_unique)

    def test_every_table_counts(self):
        """One changed table changes exactly its own judgement."""
        old = n.answers(n.OUT.parent)
        change = [(43, "verdict", dict(grade="severe"), 1), (43, "verdict", dict(bias_shown=True), 1), (43, "verdict", dict(wide30_after=True), 1), (43, "verdict", dict(shallower_after=False), 1),
                  (43, "verdict", dict(beats_etf_2017_26_after=False), 1), (43, "verdict", dict(beats_etf_2012_16_after=False), 1), (44, "useful", dict(answer="insurance"), 1),
                  (44, "verdict", dict(passed=True), 6), (45, "verdict", dict(passed=True), 12), (46, "verdict", dict(passed=True), 10), (47, "verdict", dict(passed=True), 1), (48, "verdict", dict(passed=True), 1)]
        read = n.table
        for k, name, new, count in change:
            with patch.object(n, "table", lambda f, r, t: read(f, r, t).assign(**new) if (r, t) == (k, name) else read(f, r, t)):
                got = n.answers(n.OUT.parent)
            moved = got.holds != old.holds
            self.assertEqual((moved.sum(), set(got["round"][moved])), (count, {k}), (k, name, new))
        one = lambda f, r, t: read(f, r, t).assign(passed=[True, True, True, False]) if r == 47 else read(f, r, t)
        with patch.object(n, "table", one):
            self.assertFalse(n.answers(n.OUT.parent).set_index("what").holds["隨機名單看頸線出場比較好"])      # three of four are not enough

    def test_only_both_ways_change_a_judgement(self):
        what = list("abcdefgh")
        frame = lambda *x: pd.DataFrame(dict(round=1, what=what, holds=np.array(x, bool)))
        got = n.judged(frame(0, 0, 0, 0, 1, 1, 1, 1), frame(0, 0, 1, 1, 0, 0, 1, 1), frame(0, 1, 0, 1, 0, 1, 0, 1))
        self.assertEqual(got.result.tolist(), ["照舊", "照舊", "看不穩，維持原結論", "改判", "改判", "看不穩，維持原結論", "照舊", "照舊"])

    def test_conditions(self):
        c = n.conditions(n.OUT.parent)
        self.assertEqual(c.groupby("round").size().to_dict(), {44: 24, 45: 48, 46: 40, 47: 4, 48: 5})
        v = n.table(n.OUT.parent, 46, "verdict").set_index(["rule", "way"])
        x = c[c["round"] == 46].set_index(["rule", "way", "condition"]).holds
        self.assertTrue(all(x[(*k, q)] == v.loc[k, q] for k in v.index for q in ("returns", "drawdown", "single", "sharp")))

    def test_gap(self):
        a = pd.DataFrame(dict(x=[1., 2, np.nan], y=["p", None, "q"], z=[1, 2, 3], w=[True, False, True]))
        self.assertEqual(n.gap(a, a.copy()), 0)
        self.assertAlmostEqual(n.gap(a, a.assign(x=[1., 2.5, np.nan])), .5)
        for bad in (a.assign(y=["p", "r", "q"]), a.assign(x=[1., np.nan, 2]), a.assign(w=[True, True, True]), a.iloc[:2], a[["y", "x", "z", "w"]]):
            with self.assertRaises(AssertionError):
                n.gap(a, bad)


class PriceTest(unittest.TestCase):
    def test_deepest_fall(self):
        np.testing.assert_allclose(n.falls(np.array([[1., 2, 1, 3, 2.4], [1, .9, 1.2, 1.3, 1.4], [1, 1.1, 1.2, 1.3, 1.4]])), [-.5, -.1, 0])

    def test_half_the_money(self):
        daily = np.array([[.10, -.20], [.10, -.20]])
        np.testing.assert_allclose(n.mixed(daily, np.array([.5, 0.])), [[1, 1.05, 1.05 * .9], [1, 1, 1]])
        share, path = n.diluted(np.array([[1, 1.1, .88]]), np.array([-.10]))
        np.testing.assert_allclose((share[0], path[0, -1]), (.5, 1.05 * .9), atol=1e-6)

    def test_as_deep_and_no_deeper(self):
        rng = np.random.default_rng(3)
        free = np.column_stack([np.ones(40), np.cumprod(1 + rng.normal(.0008, .015, (40, 700)), axis=1)])
        depth = n.falls(free) * rng.uniform(.3, 1.3, 40)
        share, path = n.diluted(free, depth)
        cut = n.falls(free) < depth
        self.assertTrue(5 < cut.sum() < 35)
        np.testing.assert_allclose(n.falls(path)[cut], depth[cut], atol=1e-7)
        self.assertTrue((share[cut] < 1).all() and (share[~cut] == 1).all())                # nothing is borrowed to fall deeper
        np.testing.assert_allclose(path[~cut], free[~cut])

    def test_every_period_by_hand(self):
        m = SimpleNamespace(key=n.FULL, days=pd.bdate_range("2016-06-01", "2026-12-18"))
        rng = np.random.default_rng(4)
        sold, free = [np.cumprod(1 + rng.normal(.0005, s, (3, len(m.days))), axis=1) for s in (.008, .012)]
        d = n.price(m, sold, free)
        self.assertEqual(d.groupby("segment").size().to_dict(), {"2017-23": 3, "2024-26": 3, "2017-26": 3})
        for (seg, a, z) in n.b43.spans_of(n.FULL):
            for s in range(3):
                got = d[(d.segment == seg) & (d.seed == s)].iloc[0]
                for path, name in ((sold, "now"), (free, "none")):
                    want = n.b43.pf.seg_metrics(path[s], m.days, a, z)
                    self.assertAlmostEqual(got[name], want["cagr"])
                    self.assertAlmostEqual(got[name + "_mdd"], want["mdd"])
                self.assertAlmostEqual(got.less_mdd, max(got.now_mdd, got.none_mdd), places=5)
                on = (m.days >= a) & (m.days < z)
                step = 1 + got.share / 100 * (free[s] / np.r_[np.nan, free[s][:-1]] - 1)[on]
                before = m.days[~on & (m.days < a)][-1]
                self.assertAlmostEqual(got.less, 100 * (step.prod() ** (365.25 / (m.days[on][-1] - before).days) - 1))
                self.assertAlmostEqual(got.change, got.now - got.none)
                self.assertAlmostEqual(got.shallower, got.now_mdd - got.none_mdd)
                self.assertAlmostEqual(got.saved, got.now - got.less)


class DecisionTest(unittest.TestCase):
    def test_kinds(self):
        calm, one_deeper = dict.fromkeys(n.PERIODS, 1.), dict.fromkeys(n.PERIODS, 1.) | {"2017-23": -.1}
        self.assertEqual(n.kind_of(.1, calm, -5), "有用")
        self.assertEqual(n.kind_of(0, dict.fromkeys(n.PERIODS, 0.), -5), "有用")
        self.assertEqual(n.kind_of(-.1, calm, .1), "划算的保險")
        self.assertEqual(n.kind_of(-.1, calm, 0), "不划算的保險")
        self.assertEqual(n.kind_of(5, one_deeper, 5), "沒有用")

    def test_both_lists_have_to_agree(self):
        kinds = ("有用", "划算的保險", "沒有用", "不划算的保險")
        got = [[n.decision(a, b) for b in kinds] for a in kinds]
        keep, drop, same = "留著", "建議拿掉", "看不出來，維持現狀"
        self.assertEqual(got, [[keep, keep, same, same], [keep, keep, same, same], [same, same, drop, drop], [same, same, drop, drop]])

    def table(self):
        rows = []
        for kind, lists in (("official", 1), ("random", 3)):
            for seg in (*n.PERIODS, n.FULL):
                for k in range(lists):
                    rows.append(dict(kind=kind, n=k, segment=seg, now=20. + k + 7 * (k > 1), none=22. + 3 * (seg == "2012-16"), less=19. + 2 * k + 6 * (k > 1), now_mdd=-20. - k - 5 * (k > 1), none_mdd=-21.5, share=90.))
        d = pd.DataFrame(rows)
        return d.assign(change=d.now - d.none, shallower=d.now_mdd - d.none_mdd, saved=d.now - d.less)

    def test_middle_list(self):
        s = n.middles(self.table()).set_index(["kind", "segment"])
        r = s.loc[("random", n.FULL)]
        self.assertEqual((r.lists, r.now, r.change, r.shallower, r.saved), (3, 21, -1, .5, 0))
        np.testing.assert_allclose((r.richer, r.calmer, r.cheap), (100 / 3, 200 / 3, 100 / 3))

    def test_the_whole_decision(self):
        dates = pd.DataFrame(dict(segment=n.FULL, set=[-1, 0, 1, 2, 3], cagr=[10., 9, 9, 10, 11]))
        v = n.decided(n.middles(self.table()), pd.concat([dates, dates.assign(segment="2017-23", cagr=99.)])).iloc[0]
        self.assertEqual((v.official, v.random, v.decision, v.dates_beaten, bool(v.timing)), ("划算的保險", "不划算的保險", "看不出來，維持現狀", 50, False))
        x = self.table()
        x.loc[x.segment != n.FULL, "change"] = 1.                                          # only the return of 2017–26 counts
        self.assertEqual(n.decided(n.middles(x), dates).official[0], "划算的保險")
        x = self.table()
        x.loc[(x.kind == "random") & (x.segment == "2012-16"), "shallower"] = -1.
        self.assertEqual(n.decided(n.middles(x), dates).random[0], "沒有用")
        x = self.table().assign(change=1.)
        v = n.decided(n.middles(x), dates.assign(cagr=[10., 9, 9, 9, 9])).iloc[0]
        self.assertEqual((v.decision, bool(v.timing)), ("留著", True))


class Report:
    """What every report has to satisfy; h is the program that writes it, n the one with the results."""
    h = n = None
    links = 9

    def text(self, kind=".md"):
        return self.h.REPORT.with_suffix(kind).read_text(encoding="utf8")

    def test_matches_the_saved_results(self):
        """The report is what the saved results give; its own checks run on the way."""
        with tempfile.TemporaryDirectory() as folder:
            self.h.render(Path(folder) / "again")
            for kind in (".md", ".html"):
                self.assertEqual((Path(folder) / ("again" + kind)).read_text(encoding="utf8"), self.text(kind))
        self.assertNotIn("<section", self.text(".html"))          # the shared style hides sections

    def test_links_exist(self):
        links = [x for x in re.findall(r"\]\(([^)]+)\)", self.text()) if not x.startswith("https://www.youtube.com/watch?v=")]
        self.assertGreater(len(links), self.links)
        for x in links:
            self.assertTrue((self.h.REPORT.parent / x).exists(), x)

    def test_audit(self):
        audit = self.n.read("audit")
        self.assertTrue(audit.same.all())
        self.assertRegex(self.text(), rf"另寫一套(程式)?從股價重算，{len(audit):,} 項全部相符")


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, n, 20

    def test_judgements(self):
        """Counted from the saved judgements by hand."""
        j = n.read("judgements")
        for k, title in h.WHAT.items():
            x = j[j["round"] == k]
            self.assertRegex(self.text(), rf"\| \[第 {k} 輪\]\(lin_round{k}_2026\d+\.md\) \| {title} \| {len(x)} \| {sum(r == '照舊' for r in x.result)} \|")
        self.assertEqual((len(j), sum(j.result == "照舊")), (37, 35))
        self.assertIn("37 項舊結論有 35 項不變", self.text())

    def test_three_ways(self):
        row = lambda kind, now, none, less, a, b, share: dict(kind=kind, segment=n.FULL, now=now, none=none, less=less, now_mdd=a, none_mdd=b, share=share)
        text = h.three(pd.DataFrame([row("official", 15., 24., 12., -20., -30., 66.), row("random", 9., 6., 3., -10., -36., 28.)]).set_index(["kind", "segment"]))
        self.assertEqual(re.findall(r"</em>([^<]+)</p>", text), ["15.0%", "−20.0%", "24.0%", "−30.0%", "12.0%", "−20.0%", "9.0%", "−10.0%", "6.0%", "−36.0%", "3.0%", "−10.0%"])
        self.assertEqual(re.findall(r"width:([\d.]+)%", text), ["31.0", "31.0", "49.6", "46.5", "24.8", "31.0", "18.6", "15.5", "12.4", "55.8", "6.2", "15.5"])      # 62% is a 30% return or a 40% fall
        self.assertEqual(re.findall(r"只放 (\d+)% 的錢</span>", text), ["66", "28"])

    def test_years(self):
        text = h.by_year(pd.DataFrame([dict(year=2020, now=10., none=3., change=7.), dict(year=2021, now=1., none=36., change=-35.)]))
        self.assertEqual(re.findall(r'<em class="(\w+)" style="left:([\d.]+)%;width:([\d.]+)%">', text), [("more", "50.00", "9.00"), ("less", "5.00", "45.00")])
        self.assertEqual(re.findall(r"<b>([^<]+)</b>", text), ["+7.0", "−35.0"])


if __name__ == "__main__":
    unittest.main()
