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

import research_lin_round57 as q
import research_lin_round57_html as h
from test_research_lin_round52 import small
from test_research_lin_round53 import Report

r52 = q.r52


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes()).hexdigest(), "5cf890cef87f94c3a58ebec5a37e5e15b18b7f64201911469ccb1d18e3ea8f5b")

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for part in ("兩種各 300 個帳戶", "t 分配 95% 範圍", "三個時期都是正的，而且範圍整段大於零", "五條裡至少四條是「站得住」或「可能有用」", "五條裡最多一條過", "128 種組合", "拿掉航運股再看一次", "做 200 次", "至少 100 筆才單獨列出", "八種組合", "各 1,000 個帳戶"):
            self.assertIn(part, text)
        self.assertEqual((q.N, q.MANY, q.SETS, q.WHOLE, q.MOST, q.LEAST, q.FEWEST, len(q.SOME), 2 ** len(q.RULES), q.SEA), (300, 1000, 200, .05, 4, 1, 100, 8, 128, "航運業"))

    def test_everything_promised_is_run(self):
        c = q.cases()
        self.assertEqual(len(c), len(set(c)))
        self.assertEqual({(who, n): len({s for w, _, s, k in c if (w, k) == (who, n)}) for who, _, _, n in c}, {("others", 1000): 11, ("own", 1000): 2, ("both", 1000): 2, ("others", 300): 128, ("no_sea", 300): 128, ("survivors", 300): 128})
        self.assertEqual({k for _, k, _, _ in c}, set(q.LABEL))
        self.assertEqual(len(c), 2 * (11 + 4 + 3 * 128))


class MarketTest(unittest.TestCase):
    def test_who_belongs_outside_electronics(self):
        """Stock 1 leaves the group, stock 2 is in the official file from March on, stock 3 is an electronics company, 8 has no prices, 9 is in no file; revenue is known from the 16th of the next month."""
        days = pd.bdate_range("2024-02-01", "2024-05-31")
        ids = pd.Index(["1", "2", "3", "9"], name="stock")
        months = pd.date_range("2011-01-01", "2024-04-01", freq="MS")
        rows = [dict(month=m, stock=s, industry=i, revenue=v, last_year=50., tech=s == "3") for s, i in (("1", "鋼鐵工業"), ("2", "航運業"), ("3", "半導體業"), ("8", "航運業")) for n, m in enumerate(months)
                for v in [(100. + n if m != pd.Timestamp("2024-01-01") else 60.) if s == "1" else 100.]
                if not (s == "1" and m > pd.Timestamp("2024-02-01")) and not (s == "2" and m < pd.Timestamp("2024-03-01"))]
        T, J = len(days), 4
        full = lambda k: np.tile(np.arange(J, dtype=float), (T, 1)) + k
        b = pd.concat({f: pd.DataFrame(full(k), days, ids) for k, f in enumerate(q.b43.FIELDS)}, axis=1)
        m = SimpleNamespace(key=q.FULL, days=days, ids=ids, b=b, names=np.array(list("abcd")), origin=np.full(4, "ours"), last=np.arange(4), y=full(10), y3=full(20), silent=np.zeros((T, J), bool), close=full(3), arrays=[full(30 + k) for k in range(5)], member=None, flow=None, high=None)
        with patch.object(q.r56, "others", lambda key: m), patch.object(q.b43.fetch, "archive", lambda: pd.DataFrame(rows)), patch.object(q, "foreign", lambda key, frame: frame.c.to_numpy() * 7):
            x = q.outside(q.FULL)
        self.assertEqual((x.ids.tolist(), x.names.tolist(), x.last.tolist()), (["1", "2"], ["a", "b"], [0, 1]))
        inside = pd.DataFrame(x.member, days, x.ids)
        self.assertEqual([inside["1"][d] for d in ("2024-02-15", "2024-03-15", "2024-04-15", "2024-04-16")], [True, True, True, False])          # its last figures, for February, are the latest ones until April 15th
        self.assertEqual([inside["2"][d] for d in ("2024-03-15", "2024-04-15", "2024-04-16")], [False, False, True])
        np.testing.assert_array_equal(x.y, full(10)[:, :2])
        np.testing.assert_array_equal(x.y3, full(20)[:, :2])
        np.testing.assert_array_equal(x.close, full(3)[:, :2])
        np.testing.assert_array_equal(x.arrays[4], full(34)[:, :2])
        np.testing.assert_array_equal(x.flow, 7 * full(3)[:, :2])
        high = pd.DataFrame(x.high, days, x.ids)
        self.assertEqual([bool(high["1"][d]) for d in ("2024-02-15", "2024-02-16", "2024-03-15", "2024-03-20")], [True, False, False, True])   # its revenue grows every month, except in January
        self.assertFalse(high["2"].any())
        self.assertEqual((x.industry["1"].iloc[days.get_loc("2024-03-20")], x.industry["2"].iloc[days.get_loc("2024-05-20")]), ("鋼鐵工業", "航運業"))

    def test_foreign_buying_is_read_once(self):
        frame = pd.concat({f: pd.DataFrame(np.ones((3, 2)), pd.bdate_range("2024-01-01", periods=3), ["1", "2"]) for f in "oc"}, axis=1)
        calls = []

        def slow(cache, labels):
            calls.append(labels)
            np.savez(cache / f"{labels[0]}_chips.npz", f_net=np.full((3, pd.read_pickle(cache / f"{labels[0]}.pkl").c.shape[1]), 5.))
        with tempfile.TemporaryDirectory() as d, patch.object(q, "CACHE", Path(d)), patch.object(q.chips, "prepare_chips", slow):
            for x in (frame, frame, frame.loc[:, frame.columns.get_level_values(1) == "1"]):
                np.testing.assert_array_equal(q.foreign("k", x), np.full(x.c.shape, 5.))
        self.assertEqual(calls, [("k.frame",)] * 2)                                      # again only when the companies are others

    def test_two_halves_make_the_whole(self):
        m = small()
        part = lambda on: SimpleNamespace(**{k: (v[..., on] if np.ndim(v) and np.shape(v)[-1] == len(m.ids) and k not in ("days", "above", "bear", "t") else v) for k, v in vars(m).items()})
        J = len(m.ids)
        a, b = part(np.arange(0, 25)), part(np.arange(25, J))
        x = q.together(a, b)
        for on in (0, 41, q.ALL):
            np.testing.assert_array_equal(r52.accounts(x, on, 7)[0], r52.accounts(m, on, 7)[0])
        with self.assertRaises(AssertionError):
            q.together(a, a)

    def test_narrowed(self):
        m = small()
        keep = np.random.default_rng(1).random(m.pool.shape) < .6
        x = q.narrowed(m, keep)
        for k in range(len(m.t)):
            for on in (0, 3, 7, q.ALL):
                np.testing.assert_array_equal(r52.chosen(x, k, on), r52.chosen(m, k, on) & keep[k])
        self.assertTrue((x.tier == m.tier).all() and (m.pool & ~keep).any())

    def test_groups(self):
        m = small()
        e = SimpleNamespace(**vars(m) | dict(ids=np.array([f"9{s}" for s in m.ids])))
        ship = np.where(np.arange(len(m.ids)) % 3 == 0, "航運業", "其他")
        file = vars(m) | dict(industry=np.tile(ship, (len(m.t), 1)), own=~m.bear, absent=e.ids[:4])
        q.load.cache_clear()
        self.addCleanup(q.load.cache_clear)
        with patch.object(pd, "read_pickle", lambda p: dict(file)), patch.object(r52, "load", lambda name: e if name == "k_filled" else None):
            got = {who: q.load.__wrapped__(who, "k") for who in ("electronics", "survivors", "others", "no_sea", "own", "both")}
        self.assertIs(got["electronics"], e)
        self.assertTrue(not got["survivors"].pool[:, :4].any() and (got["survivors"].pool[:, 4:] == m.pool[:, 4:]).all())
        self.assertTrue(not got["no_sea"].pool[:, ::3].any() and (got["no_sea"].pool[:, ship == "其他"] == m.pool[:, ship == "其他"]).all())
        self.assertTrue((got["own"].bear == ~m.bear).all() and (got["others"].bear == m.bear).all() and (got["both"].bear == m.bear).all())
        self.assertEqual(got["both"].pool.shape[1], 2 * len(m.ids))


class LookTest(unittest.TestCase):
    def setUp(self):
        m = small()
        m = SimpleNamespace(**vars(m) | dict(industry=np.tile(np.where(np.arange(len(m.ids)) < 20, "金融業", "金融保險"), (len(m.t), 1))))
        x = patch.object(q, "load", lambda who, key: m)
        x.start()
        self.addCleanup(x.stop)
        self.m = m

    def test_accounts(self):
        with patch.object(r52, "stretches", lambda key: [("a", "2017-01-01", "2017-05-01"), ("b", "2017-01-01", "2017-09-01")]):
            got = q.job(("others", q.FULL, 41, 5))
            equity, bought = r52.accounts(self.m, 41, 5)
            pd.testing.assert_frame_equal(got["rows"], r52.measure(self.m, equity, bought))
        pd.testing.assert_series_equal(got["quarters"], r52.quarters(self.m, equity))

    def test_ways_to_look(self):
        a, b, c = (q.looked(("others", q.FULL, tag)) for tag in ("main", "hold20", "split"))
        pd.testing.assert_frame_equal(a.drop(columns=["who", "what"]), r52.evenings(self.m))
        pd.testing.assert_frame_equal(b.drop(columns=["who", "what"]), r52.evenings(self.m, 20))
        self.assertTrue("foreign" in c and "order" not in c)
        x = q.lines_of(pd.concat([a, b]))
        self.assertEqual((set(x.what), set(x.who)), ({"main", "hold20"}, {"others"}))
        want = r52.lines(a.drop(columns=["who", "what"]))
        np.testing.assert_allclose(x[x.what == "main"].value, want.value)

    def test_random_marks(self):
        with patch.object(q, "LABEL", dict(k=0)):
            x = q.fakes((3, 2))
        self.assertEqual((x["set"].tolist(), set(x.key)), ([3, 4], {"revenue"}))
        d = r52.evenings(self.m, seed=4)
        self.assertAlmostEqual(x.value.iloc[1], d.revenue.mean())

    def test_industries(self):
        m, t = self.m, q.by_industry(q.FULL)
        n = 0
        r = r52.afterwards(m, 40)
        for k, i in enumerate(m.t):
            if m.above[i] and i + 41 < len(m.days):
                for j in np.flatnonzero(m.pool[k] & m.breakout[k] & m.revenue[k] & m.pattern[k]):
                    row = t.iloc[n]
                    self.assertEqual((row.day, row.stock, row.industry), (m.days[i + 1], m.ids[j], m.industry[k, j]))
                    self.assertAlmostEqual(row.ret, r[k, j])
                    self.assertAlmostEqual(row["pool"], r[k, m.pool[k]].mean())
                    n += 1
        self.assertEqual(n, len(t))
        self.assertGreater(n, 5)

    def test_small_industries_together(self):
        t = pd.DataFrame(dict(industry=["金融業"] * 60 + ["金融保險"] * 40 + ["航運業"] * 99 + ["水泥工業"] * 2, ret=[1.] * 100 + [5.] * 99 + [-9.] * 2, pool=2.))
        x = q.industries(t).set_index("industry")
        self.assertEqual(x.breakouts.to_dict(), {"全部": 201, "其餘小類合計": 101, "金融保險": 100})
        self.assertEqual((x.gap["金融保險"], x.better["金融保險"], round(x.gap["其餘小類合計"], 6)), (-1, 0, round((99 * 3 - 22) / 101, 6)))


class AnswerTest(unittest.TestCase):
    def table(self, gain, shake=.0, base=.01):
        """Quarterly growth of all 128 combinations; only nothing and everything matter here. gain: per quarter in the three periods."""
        quarters = [f"{y}Q{k}" for y in range(2012, 2027) for k in range(1, 5)]
        where = r52.span_of(quarters)
        extra = np.array([dict(zip(q.SPANS, gain))[p] for p in where]) + shake * np.where(np.arange(60) % 2, 1, -1)
        t = pd.DataFrame(np.full((60, 128), base), index=pd.Index(quarters, name="quarter"))
        t[q.ALL] = base + extra
        return t

    def test_the_whole_set(self):
        for gain, shake, want in (((.02, .02, .02), .01, "有用"), ((.02, .02, .02), .5, "看不出來"), ((.05, .05, -.001), .001, "看不出來"), ((-.02, -.02, -.02), .001, "沒有用"), ((.01, -.02, .01), .001, "沒有用")):
            a = q.advantage(self.table(gain, shake))
            self.assertEqual(a["label"], want, gain)
        a = q.advantage(self.table((.02, .02, .02)))
        self.assertAlmostEqual(a["gain"], 100 * (np.exp(4 * .03) - np.exp(4 * .01)))
        self.assertAlmostEqual(a["gain_2017-23"], a["gain"])
        self.assertAlmostEqual(a["low"], a["gain"])
        wide = q.advantage(self.table((.02, .02, .02), .05))
        half = r52.r41.p.quantile(59, .05) * .05 * np.sqrt(1 / 59)
        self.assertAlmostEqual(wide["gain"] - wide["low"], 400 * half * (np.exp(.12) - np.exp(.04)) / .08)

    def test_conclusion(self):
        before = dict.fromkeys(q.RULES, "站得住") | dict(above="看不出來", weak="看不出來")
        labels = lambda n, word="可能有用": pd.Series(dict.fromkeys(q.RULES, "看不出來") | dict.fromkeys(["breakout", "revenue", "pattern", "order", "trail"][:n], word) | dict(above="站得住", weak="站得住"))
        for first, n, want in (("有用", 5, "規則本身有用"), ("有用", 4, "規則本身有用"), ("有用", 3, "只有一部分換產業也有用"), ("看不出來", 5, "只有一部分換產業也有用"), ("看不出來", 2, "只有一部分換產業也有用"), ("有用", 1, "離開電子股就沒用"), ("沒有用", 5, "離開電子股就沒用"), ("沒有用", 0, "離開電子股就沒用")):
            word, kept = q.conclusion(first, labels(n), before)
            self.assertEqual((word, len(kept)), (want, n), (first, n))
        self.assertEqual(q.conclusion("有用", labels(5, "幫倒忙"), before), ("離開電子股就沒用", []))
        self.assertEqual(len(q.conclusion("有用", labels(4, "站得住"), before)[1]), 4)

    def test_from_the_files(self):
        """Tables as they are saved, read back: every rule adds the same in every setting, so all of them hold, with ranges of no width."""
        size = np.array([bin(s).count("1") for s in range(128)])
        t = self.table((0, 0, 0))
        t.loc[:, :] = .01 + .002 * size
        middle = pd.DataFrame([dict(on=s, segment=p, cagr=0., mdd=-50. + 2 * size[s], entries=1) for s in range(128) for p in ("2012-16", "2017-23", "2024-26", q.FULL)])
        stocks = pd.DataFrame([dict(who=w, what="main", key=k, period="全部", value=1., low=-1., high=2.) for w in q.GROUPS for k in q.RULES[:4]])
        trades = pd.DataFrame(dict(day="2024-01-01", stock="1101", industry="水泥工業", ret=[1.] * 3, pool=0.))
        real = r52.read
        with tempfile.TemporaryDirectory() as d, patch.object(q, "OUT", Path(d)), patch.object(r52, "read", lambda name, **k: t.reset_index().set_index("quarter") if name == "quarters_filled" else real(name, **k)):
            for who in q.GROUPS:
                q.save(t.reset_index(), f"quarters_{who}")
                q.save(middle, f"middle_{who}")
            q.save(stocks, "stocks")
            q.save(trades, "breakouts")
            w, v, a = q.summarize()
        self.assertEqual((set(w.label), set(v.verdict), a["conclusion"][0], a["kept"][0].count("、")), ({"有用"}, {"站得住"}, "規則本身有用", 4))
        self.assertEqual((len(v), len(w)), (21, 4))
        np.testing.assert_allclose(v["fall_2012-16"], 2)
        np.testing.assert_allclose(v.gain, w.gain[0] / 7)

    def test_against_round_52(self):
        """The comparison sees a difference in one quarter or one median."""
        table, middle = r52.read("quarters_filled", index_col="quarter"), r52.read("factorial_filled").set_index(["on", "segment"])
        spans = {"2012-16": ["2012-16"], q.FULL: ["2017-23", "2024-26", q.FULL]}

        def answer(case, shift=0., other=0.):
            _, key, on, _ = case
            years = table.index[[(k < "2017") == (key == "2012-16") for k in table.index]]
            rows = pd.concat([pd.DataFrame(dict(segment=s, seed=[0], **{c: float(middle.loc[(on, s), c]) + other * (c == "mdd") for c in ("cagr", "mdd", "entries")})) for s in spans[key]])
            return dict(case=case, rows=rows, quarters=table[str(on)].loc[years] + shift)

        class Same:
            def __init__(self, workers): pass
            def __enter__(self): return self
            def __exit__(self, *a): return False
            map = staticmethod(map)
        for shift, other in ((0, 0), (.1, 0), (0, .2)):
            with patch.object(q, "ProcessPoolExecutor", Same), patch.object(q, "job", lambda case: answer(case, shift, other)):
                x = q.check(1)
            self.assertEqual(len(x), 16)
            np.testing.assert_allclose(x.growth, shift, atol=1e-12)
            np.testing.assert_allclose(x.medians, other, atol=1e-12)


class AfterwardsTest(unittest.TestCase):
    def test_settings(self):
        """Counted one setting at a time, with and without the breakout rule."""
        t = pd.DataFrame(np.random.default_rng(3).normal(size=(6, 128)))
        x, mean = q.settings(t).set_index(["key", "breakouts_only"]), t.mean()
        self.assertEqual(len(x), 12)
        for k, r in enumerate(q.RULES[1:], 1):
            for first in (True, False):
                d = [400 * (mean[s | 1 << k] - mean[s]) for s in range(128) if not s >> k & 1 and bool(s & 1) == first]
                self.assertEqual((x.settings[r, first], x.better[r, first]), (len(d), sum(v > 0 for v in d)))
                self.assertAlmostEqual(x.gain[r, first], sum(d) / len(d))

    def test_every_group(self):
        t = {who: pd.DataFrame(np.random.default_rng(n).normal(size=(4, 128))) for n, who in enumerate(("electronics", *q.GROUPS))}
        with tempfile.TemporaryDirectory() as d, patch.object(q, "OUT", Path(d)), patch.object(q, "quarters_of", lambda who: t[who]):
            x = q.after()
            self.assertEqual(len(q.read("settings")), len(x))
        for who, table in t.items():
            pd.testing.assert_frame_equal(x[x.who == who].drop(columns="who").reset_index(drop=True), q.settings(table))


class ReportTest(Report, unittest.TestCase):
    h, n = h, q

    def test_earned(self):
        text = h.earned([("甲", 10., True), ("乙", 30., False)], 20.)
        self.assertEqual(re.findall(r'<i( class=plain)? title="(.)：每年 ([^，]+)，0050 是 20.0%"><u style="left:50.0%"></u><b style="width:([\d.]+)%"></b><em>([^<]+)</em>', text), [(" class=plain", "甲", "10.0%", "25.0", "10.0%"), ("", "乙", "30.0%", "75.0", "30.0%")])

    def test_worth(self):
        row = lambda g, a, b, v: dict(gain=g, low=a, high=b, verdict=v)
        e = pd.DataFrame([row(2., -5., 9., "看不出來"), row(9., 2., 15.9, "站得住")], ["weak", "breakout"])
        o = pd.DataFrame([row(-5., -11.9, 2., "幫倒忙"), row(2., -5., 9., "可能有用")], ["weak", "breakout"])
        text = h.worth(e, o)
        marks = re.findall(r'<s class="(\w*)" style="left:([\d.]+)%;width:calc\(([\d.]+)% - ([\d.]+)%\)"></s><em class="([^"]*)" style="left:([\d.]+)%">', text)
        self.assertEqual(marks, [("", "50.0", "99.6", "50.0", "", "75.0"), ("other", "25.0", "75.0", "25.0", "other", "50.0"), ("", "25.0", "75.0", "25.0", " no", "50.0"), ("other", "0.4", "50.0", "0.4", "other no", "25.0")])       # the better rule first
        self.assertEqual(re.findall(r"<b><span>([^<]+)</span><span>([^<]+)</span></b>", text), [("電子 +9.0", "非電子 +2.0"), ("電子 +2.0", "非電子 −5.0")])

    def test_words_follow_the_numbers(self):
        """The most important sentences, looked up in the text once more."""
        text, v = self.text(), q.read("verdict").query("who == 'others'").set_index("key")
        a, w = q.read("accounts").set_index(["who", "on", "segment"]), q.read("whole").set_index("who")
        self.assertIn(f"多賺 {w.gain['others']:.1f} 點（95% 範圍 {w.low['others']:.1f} 至 {w.high['others']:.1f}）", text)
        self.assertIn(f"2017 到 2026 年每年賺 {a.cagr['others', q.ALL, q.FULL]:.1f}%", text)
        for word, rules in (("兩群都有用", ("breakout", "revenue", "trail")), ("只在電子股驗過", ("pattern", "order")), ("兩群都看不出來", ("above", "weak"))):
            for r in rules:
                self.assertRegex(text, rf"\| {h.RULE[r]} \|.*\| {word} \|")
                self.assertEqual(v.verdict[r] in q.GOOD, word == "兩群都有用")
        for part in ("規則不改", "我的推論", "這是看過結果才查的", "以後不再拿來做變化題", "693 家，2017 年以後 927 家"):
            self.assertIn(part, text)

    def test_number_of_companies(self):
        for key, count in (("2012-16", 693), (q.FULL, 927)):
            if (q.CACHE / f"others_{key}.pkl").exists():
                self.assertEqual(len(pd.read_pickle(q.CACHE / f"others_{key}.pkl")["ids"]), count)


if __name__ == "__main__":
    unittest.main()
