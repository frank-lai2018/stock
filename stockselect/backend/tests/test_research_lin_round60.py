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

import research_lin_round60 as q
import research_lin_round60_audit as own
import research_lin_round60_html as h
from research_lin_round29_sim import book
from test_research_lin_round52 import market, numbers
from test_research_lin_round53 import Report

r52, r57, r58, r59, b43 = q.r52, q.r57, q.r58, q.r59, q.b43
DAYS = [("2017-23", "2017-01-01", "2017-05-01"), ("2024-26", "2017-05-01", "2017-09-01"), (q.FULL, "2017-01-01", "2017-09-01")]
NAN = float("nan")


def sales(seed, ids=None, holes=.03):
    """Monthly revenue on both bases, as it was printed and as it was printed again a year later; a jump where consolidated figures begin."""
    rng, months, ids = np.random.default_rng(seed), pd.date_range("2009-12-01", "2017-12-01", freq="MS"), list(ids if ids is not None else range(12))
    level = np.exp(np.cumsum(rng.normal(.004, .09, (len(months), len(ids))), axis=0))
    jump = rng.uniform(1, 1.8, len(ids))
    now = pd.DataFrame(np.where((months < b43.CHANGE)[:, None], level, level * jump), months, ids)
    ago = pd.DataFrame(np.where((months < b43.CHANGE)[:, None], level, level * jump), months, ids).shift(12)
    later = (months >= b43.CHANGE) & (months < b43.CHANGE + pd.DateOffset(months=12))
    ago.loc[later] = ago.loc[later] * jump * rng.uniform(.97, 1.03, (12, len(ids)))
    for f in (now, ago):
        f[pd.DataFrame(rng.random(f.shape) < holes, f.index, f.columns)] = NAN
    now[ids[0]] = now[ids[0]].where(months >= pd.Timestamp("2014-05-01"))                      # a company that starts to report late
    return now, ago


def lively(seed=2):
    """The random market of round 52 with revenue behind its marks, many candidates, a turnover around the thresholds and two stocks that did not trade for a whole week."""
    m, rng = SimpleNamespace(**vars(market(seed=seed))), np.random.default_rng(9)
    m.b = m.b.copy()
    for j, s in enumerate(m.ids):
        if j % 3 == 0:
            m.b[("amt", s)] = m.b[("amt", s)] * rng.uniform(8e6, 45e6) / m.b[("amt", s)].mean()
    monday = m.days[180] - pd.Timedelta(days=m.days[180].weekday())
    for s in m.ids[[14, 22]]:
        m.b.loc[monday:monday + pd.Timedelta(days=4), (slice(None), s)] = NAN
    m.above, m.bear, _ = b43.regime(m.b, m.tw, m.member)
    m.arrays, m.close = b43.g.market_arrays(m.b), m.b.c.ffill().to_numpy()
    now, ago = sales(5, ids=m.ids)
    m.high = b43.two_year_high_same_basis(now, ago).reindex([b43.g.sales_month(d) for d in m.days]).to_numpy(bool)
    m.y, m.y3 = np.abs(m.y) - 4, np.abs(m.y3) + 5
    return m, SimpleNamespace(now=now, ago=ago)


class Market(unittest.TestCase):
    """Marks of every choice for the lively market, in a folder of their own."""
    @classmethod
    def setUpClass(cls):
        cls.m, cls.sales = lively()
        cls.folder = tempfile.TemporaryDirectory()
        cls.small = SimpleNamespace(**r52.compact(cls.m, "skip"))
        cls.small.core, cls.small.seeded = np.arange(len(cls.m.ids)) % 2 == 0, np.arange(len(cls.m.ids)) % 6 == 0
        cls.patches = [patch.object(q, "CACHE", Path(cls.folder.name)), patch.object(b43, "market", lambda key, step: cls.m), patch.object(b43, "load", lambda key: SimpleNamespace(sales=cls.sales)),
                       patch.object(r57, "load", lambda who, key: cls.small), patch.object(r52, "stretches", lambda key: DAYS), patch.object(q, "LABEL", {q.FULL: 0})]
        for p in cls.patches:
            p.start()
            cls.addClassCleanup(p.stop)
        cls.addClassCleanup(cls.folder.cleanup)
        cls.addClassCleanup(q.marks.cache_clear)
        q.marks.cache_clear()
        assert q.prepare(q.FULL) == q.FULL


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes()).hexdigest(), "797b1294a551077e8e0244a6ecd5a02a32d1f230204ddf1d87d8319316d60565")

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        rows = dict(day="週一、二、三、**四**、五", weeks="8、10、**12**、15、18 週", line="30、40、**50**、60、70 日", amount="1,000 萬、1,500 萬、**2,000 萬**、3,000 萬、4,000 萬", growth="10%、15%、**20%**、25%、30%", traits="1、**2**、3", foreign="1、2、**3**、4、5 天",
                    high="12、18、**24**、30、36 個月", market="40、50、**60**、70、80 日", stop="10%、15%、**20%**、25%、30%", trail="10%、12%、**15%**、18%、22%", slots="6、8、**10**、12、15 檔")
        self.assertEqual(set(rows), set(q.NUMBERS))
        for name, words in rows.items():
            self.assertIn(f"| {words} |", text)
            if name != "day":                                                                       # what the table says is what is run
                figures = [int(x.strip("*萬檔週日天個月% ").replace(",", "")) // (100 if name == "amount" else 1) for x in words.split("、")]
                self.assertEqual(figures, list(q.NUMBERS[name]))
                self.assertEqual([k for k, x in enumerate(words.split("、")) if "**" in x], [q.NUMBERS[name].index(q.NOW[name])])
        self.assertEqual((q.NUMBERS["day"], q.NOW["day"]), ((0, 1, 2, 3, 4), 3))
        for words in ("**小改**：500 組", "**大改**：1,000 組", "200 種買進順序", "至少 24 個月", "九成以上", "七成五到九成", "不到七成五", "五成到九成", "前一段每年報酬最好的 100 組", "平均每年好 1 點以上", "做 1,000 次", "做 500 次", "不能超過 5%"):
            self.assertIn(words, text)
        self.assertEqual((q.SMALL, q.LARGE, q.N, q.MANY, q.LUCKY, q.SOME_LUCK, q.FIRM, q.HALF, q.BEST, q.WORTH, q.SHUFFLES, q.SPLITS, q.LEAST), (500, 1000, 200, 1000, 90, 75, 90, 50, 100, 1, 1000, 500, 24))
        self.assertEqual(q.TESTS, (("2012-16", "2017-26"), ("2017-23", "2024-26")))
        self.assertEqual(sum("只有研究基準" in x for x in text.splitlines() if x.startswith("| ")), len(q.ONLY_Q))


class SettingTest(unittest.TestCase):
    def test_small_and_large_changes(self):
        z = q.settings()
        self.assertEqual((z.n.tolist(), z.kind.value_counts().to_dict()), (list(range(1501)), dict(now=1, small=500, large=1000)))
        self.assertEqual({k: z[k][0] for k in q.NUMBERS}, q.NOW)
        for name, options in q.NUMBERS.items():
            small, large, at = z[z.kind == "small"][name], z[z.kind == "large"][name], options.index(q.NOW[name])
            near = [q.NOW[name]] if name == "traits" else list(options[at - 1:at + 2])
            self.assertEqual(sorted(small.unique()), near)
            self.assertEqual(sorted(large.unique()), list(options))
            for x, n in ((small, len(near)), (large, len(options))):                                 # each choice about as often as the others
                share = x.value_counts() / len(x)
                self.assertLess((share - 1 / n).abs().max(), .08)
        self.assertLess(z[z.kind == "large"][list(q.NUMBERS)].astype(float).corr().where(~np.eye(12, dtype=bool)).abs().max().max(), .12)      # drawn one by one
        self.assertEqual(z[list(q.NUMBERS)].drop_duplicates().shape[0], len(z))
        pd.testing.assert_frame_equal(z, q.settings())
        pd.testing.assert_frame_equal(z, q.read("settings"), check_dtype=False)

    def test_one_number_at_a_time(self):
        x = q.singles()
        self.assertEqual((len(x), len(set(x))), (4 * 11 + 2, 46))
        self.assertFalse(any(v == q.NOW[k] or v not in q.NUMBERS[k] for k, v in x))


class RecordTest(unittest.TestCase):
    def test_two_years_as_before(self):
        now, ago = sales(1)
        pd.testing.assert_frame_equal(q.record(now, ago, 24), b43.two_year_high_same_basis(now, ago))
        self.assertTrue(q.record(now, ago, 24).to_numpy()[24:].any(axis=1).mean() > .5)

    def test_other_spans_with_plain_loops(self):
        now, ago = sales(2)
        first, seen = own.month_number(2009, 12), {}
        for months in q.NUMBERS["high"]:
            got = q.record(now, ago, months).to_numpy()
            np.testing.assert_array_equal(got, own.records(now.to_numpy(), ago.to_numpy(), months, first))
            seen[months] = got
        for a, b in ((12, 18), (18, 24)):                                                           # a longer record is a harder one
            self.assertFalse((seen[b] & ~seen[a]).any())
        self.assertTrue((seen[36] != seen[24]).any() and (seen[30] != seen[36]).any())

    def test_short_histories(self):
        """Thirty and thirty-six months take what there is, but never less than two years, and only the last two years have to be complete."""
        months = pd.date_range("2015-01-01", periods=60, freq="MS")
        now = pd.DataFrame({"up": np.arange(60.) + 1, "late": np.r_[np.full(20, NAN), np.arange(40.) + 1], "peak": np.r_[500., np.arange(59.) + 1], "hole": np.arange(60.) + 1}, months)
        now.loc[months[30], "hole"] = NAN
        now["flat"] = 7.
        whole = now.reindex(pd.date_range("2009-12-01", months[-1], freq="MS"))
        got = {n: q.record(whole, whole.shift(12), n).loc[months] for n in (12, 24, 36)}
        self.assertEqual({k: int(got[36][k].to_numpy().argmax()) for k in now if k != "flat"}, dict(up=24, late=44, peak=37, hole=24))
        self.assertFalse(any(g["flat"].any() for g in got.values()))                                # as much as before is no record
        self.assertEqual(int(got[24]["peak"].to_numpy().argmax()), 25)
        self.assertEqual(int(got[12]["up"].to_numpy().argmax()), 12)
        self.assertEqual(np.flatnonzero(~got[36]["hole"].to_numpy()[24:] )[[0, -1]].tolist(), [6, 30])       # unknown itself, and as long as it is one of the last 24
        self.assertTrue(got[12]["hole"].iloc[43:].all() and not got[12]["hole"].iloc[30:43].any())


class MarkTest(Market):
    def test_todays_numbers_give_the_marks_on_file(self):
        for rule in q.STRATEGIES:
            x, y = q.market(rule, q.FULL, q.NOW), r52.official(self.small) if rule == "E2" else self.small
            for name in ("t", "pool", "breakout", "revenue", "pattern", "foreign", "high", "tier", "above", "bear"):
                np.testing.assert_array_equal(np.asarray(getattr(x, name)), np.asarray(getattr(y, name)), name)
            self.assertGreater((x.breakout & x.revenue & x.pattern).sum(), 30)

    def test_every_choice_by_hand(self):
        """Any number, any day of the week: a few hundred stocks and evenings, one by one."""
        m, rng = self.m, np.random.default_rng(3)
        b, high = m.b, {n: q.record(self.sales.now, self.sales.ago, n) for n in q.NUMBERS["high"]}
        for turn in range(12):
            x = {k: v[int(rng.integers(len(v)))] for k, v in q.NUMBERS.items()}
            z = q.market("Q", q.FULL, x)
            self.assertEqual(set(m.days[z.t].weekday), {x["day"]})
            self.assertEqual(z.t.tolist(), [i for i in range(m.t0, len(m.days) - 1) if m.days[i].weekday() == x["day"]])
            for _ in range(60):
                k, j = int(rng.integers(len(z.t))), int(rng.integers(len(m.ids)))
                i, s = int(z.t[k]), m.ids[j]
                day, c, monday = m.days[i], b.c[s], m.days[i] - pd.Timedelta(days=m.days[i].weekday())
                weeks = [b.h[s][monday - pd.Timedelta(weeks=n):monday - pd.Timedelta(weeks=n) + pd.Timedelta(days=6)].max() for n in range(1, x["weeks"] + 1)]
                line, top = c.iloc[i - x["line"] + 1:i + 1], np.array(weeks)
                known = line.notna().all() and np.isfinite(top).all()
                pool = bool(known and np.isfinite(c.iloc[i]) and b.amt[s].iloc[i - 19:i + 1].mean() >= 1e6 * x["amount"] and m.member[i, j] and m.arrays[3][i + 1, j])
                self.assertEqual(z.pool[k, j], pool)
                first = b.o[s][monday:day].dropna()
                self.assertEqual(z.breakout[k, j], pool and c.iloc[i] > line.mean() and c.iloc[i] > top.max() and c.iloc[i] > first.iloc[0])
                self.assertEqual(z.revenue[k, j], pool and m.y[i, j] > 0 and m.y3[i, j] >= x["growth"])
                bought = all(m.flow[i - n, j] > 0 for n in range(1, x["foreign"] + 1))
                self.assertEqual(z.tier[k, j], int(bought) + int(bought and high[x["high"]].loc[b43.g.sales_month(day), s]))
            np.testing.assert_array_equal(z.pattern, z.pool & (r52.quality(m, z.t, self.opening(z.t)) >= x["traits"]))
            for got, want in zip((z.above, z.bear), q.regime(b, m.tw, m.member, x["market"])):
                np.testing.assert_array_equal(got, want)

    def opening(self, t):
        return np.array([self.m.b.o.loc[d - pd.Timedelta(days=d.weekday()):d].bfill().iloc[0].to_numpy() for d in self.m.days[t]])

    def test_the_market(self):
        m = self.m
        for a, b in zip(q.regime(m.b, m.tw, m.member, 60), b43.regime(m.b, m.tw, m.member)):
            np.testing.assert_array_equal(a, b)
        liquid = [m.b.amt.iloc[max(0, k - 19):k + 1].mean(skipna=False) >= 20e6 if k >= 19 else pd.Series(False, m.ids) for k in range(len(m.days))]
        index = [1.]
        for k in range(1, len(m.days)):
            on = liquid[k - 1].to_numpy() & m.member[k] & m.b.c.iloc[k].notna().to_numpy() & m.b.c.iloc[k - 1].notna().to_numpy()
            index.append(index[-1] * (1 + ((m.b.c.iloc[k] / m.b.c.iloc[k - 1] - 1).to_numpy()[on].mean() if on.any() else 0)))
        for days in (40, 80):
            above, bear = q.regime(m.b, m.tw, m.member, days)
            np.testing.assert_array_equal(bear[days:], [m.tw.iloc[k] <= m.tw.iloc[k - days + 1:k + 1].mean() and index[k] <= np.mean(index[k - days + 1:k + 1]) for k in range(days, len(m.days))])
            i = np.arange(days, len(m.days))
            np.testing.assert_array_equal(above[i], [m.tw.iloc[k] > m.tw.iloc[k - days + 1:k + 1].mean() for k in i])
            self.assertFalse((bear & above).any())
            self.assertTrue(bear.any() and (above != b43.regime(m.b, m.tw, m.member)[0]).any())

    def test_a_week_without_trading(self):
        """A stock that did not trade for a week is unknown until that week is no longer looked at."""
        m, j = self.m, 14
        gone = np.flatnonzero(m.b.c[m.ids[j]].isna().to_numpy())[-1]
        week = lambda i: (m.days[i] - pd.Timedelta(days=m.days[i].weekday()) - (m.days[gone] - pd.Timedelta(days=m.days[gone].weekday()))).days // 7
        for weeks in (8, 18):
            z = q.market("Q", q.FULL, q.NOW | dict(line=30, weeks=weeks, amount=10))
            seen = {week(int(i)): bool(z.pool[k, j]) for k, i in enumerate(z.t) if week(int(i)) > 0}
            self.assertFalse(any(v for w, v in seen.items() if w <= weeks))
            self.assertTrue(any(v for w, v in seen.items() if weeks < w <= weeks + 3))

    def test_every_mark_counts(self):
        """With marks dealt at random, every condition of the pool and of the three rules is needed, none is forgotten."""
        rng, m = np.random.default_rng(11), self.m
        t = np.arange(m.t0, len(m.days) - 1)
        draw = lambda: rng.random((len(t), len(m.ids))) < .8
        x = q.NOW | dict(weeks=15, line=70, amount=30, growth=25, high=18, day=1, market=40)
        a = dict(t=t, base=draw(), rises=draw(), score=rng.integers(0, 5, (len(t), len(m.ids))), run=rng.integers(0, 6, (len(t), len(m.ids))), above_40=rng.random(len(m.days)) < .5, bear_40=rng.random(len(m.days)) < .5)
        a |= {k: draw() for k in ("amount_30", "line_known_70", "line_70", "weeks_known_15", "weeks_15", "growth_25", "high_18")}
        with patch.object(q, "marks", lambda key: a):
            z = q.market("Q", q.FULL, x)
        on = m.days[t].weekday == 1
        pool = a["base"] & a["amount_30"] & a["line_known_70"] & a["weeks_known_15"]
        for got, want in ((z.pool, pool), (z.breakout, pool & a["line_70"] & a["weeks_15"] & a["rises"]), (z.revenue, pool & a["growth_25"]), (z.pattern, pool & (a["score"] >= 2)), (z.tier, 1 * (a["run"] >= 3) + ((a["run"] >= 3) & a["high_18"]))):
            np.testing.assert_array_equal(got, want[on])
        np.testing.assert_array_equal(z.above, a["above_40"])
        np.testing.assert_array_equal(z.bear, a["bear_40"])

    def test_the_official_strategy_ignores_three_numbers(self):
        a, b = (q.run("E2", q.FULL, q.NOW | x, 6)[1] for x in ({}, dict(traits=3, foreign=5, high=12)))
        np.testing.assert_array_equal(a, b)
        self.assertFalse(np.array_equal(a, q.run("Q", q.FULL, q.NOW, 6)[1]))


class AccountTest(Market):
    def slow(self, z, x, count):
        """The way of the earlier rounds with this stop, this trailing exit and so many slots: first the path of every possible trade, then the books."""
        rows = [(int(z.t[k]), int(j), k) for k in range(len(z.t)) if z.above[z.t[k]] for j in np.flatnonzero(z.breakout[k] & z.revenue[k] & z.pattern[k])]
        t = pd.DataFrame(rows, columns=["i", "j", "k"])
        t["stock"], m = self.m.ids[t.j], self.m
        base = b43.r12.as_base(t[["i", "j", "stock"]], m.days, dict(zip(m.ids, m.names)))
        trades, paths = b43.r11.build_paths(base, m.arrays, m.close, bear_exit=z.bear, horizon=None, gain=None, loss=x["stop"] / 100, trail=x["trail"] / 100)
        trades, paths = b43.close_out(m, trades.assign(origin=m.origin[t.j]), paths)
        rank = np.column_stack([numbers(z, k, [j], count)[:, 0] + 2 * z.tier[k, j] for k, j in zip(t.k, t.j)])
        return book(trades, paths, rank, m.t0, len(m.days), x["slots"], np.ones(len(t), bool)), t, paths

    def test_other_stops_and_slots(self):
        """Any setting against the slower way, day by day; and the log holds the same trades."""
        rng, settings = np.random.default_rng(4), []
        for turn in range(8):
            x = {k: v[int(rng.integers(len(v)))] for k, v in q.NUMBERS.items()} | dict(slots=(3, 6)[turn % 2], growth=10, traits=1)
            z, log = q.market("Q", q.FULL, x), []
            equity, bought = r52.accounts(z, 127, 6, slots=x["slots"], numbers=numbers, loss=x["stop"] / 100, fall=x["trail"] / 100, log=log)
            (want, *_), t, paths = self.slow(z, x, 6)
            np.testing.assert_allclose(equity[:, self.m.t0:], np.asarray(want)[:, -(len(self.m.days) - self.m.t0):], atol=1e-10)
            sold, who, stock, day, ret = (np.concatenate(v) for v in zip(*log))
            self.assertEqual(len(ret), bought.sum())
            end = {(int(a) + 1, int(b)): p for a, b, p in zip(t.i, t.j, paths)}
            for d, s, v in zip(day, stock, ret):
                self.assertAlmostEqual(v, end[int(d), int(s)][-1] - 1, 10)
            open_ = sold == len(self.m.days)
            self.assertTrue(((sold >= day) & (sold <= len(self.m.days))).all())
            settings.append((round(equity[:, -1].sum(), 9), open_.sum()))
        self.assertEqual(len({a for a, _ in settings}), 8)
        self.assertGreater(sum(b for _, b in settings), 0)

    def test_what_every_stock_added(self):
        log = [(np.array([5]), np.array([0]), np.array([2]), np.array([1]), np.array([.5])), (np.array([6, 9]), np.array([1, 0]), np.array([2, 0]), np.array([1, 7]), np.array([-.1, .2]))]
        np.testing.assert_allclose(q.earned(log, 4, 8, 2), [1.25, 0, 2.5, 0])

    def test_a_setting(self):
        """What is kept of every setting, against an account of its own."""
        rows = [dict(n=4, kind="large") | q.NOW | dict(slots=6, stop=10, day=1), dict(n=9, kind="large") | q.NOW | dict(trail=22, growth=10, weeks=8)]
        with patch.object(q, "N", 7):
            for rule in q.STRATEGIES:
                got, name, key, grown, gained = q.trial((rule, q.FULL, rows))
                self.assertEqual((name, key, list(grown), list(gained), gained.index.tolist()), (rule, q.FULL, [4, 9], [4, 9], list(self.m.ids)))
                for x in rows:
                    z, log = q.market(rule, q.FULL, x), []
                    equity, bought = r52.accounts(z, 127, 7, slots=x["slots"], loss=x["stop"] / 100, fall=x["trail"] / 100, log=log)
                    want = r52.measure(z, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median()
                    pd.testing.assert_frame_equal(got[got.n == x["n"]].set_index("segment")[["cagr", "mdd", "entries"]], want)
                    pd.testing.assert_series_equal(grown[x["n"]], r52.quarters(z, equity), check_names=False)
                    hand = np.zeros(len(self.m.ids))
                    for part in log:
                        for s, v in zip(part[2], part[4]):
                            hand[s] += 100 * v / x["slots"] / 7
                    np.testing.assert_allclose(gained[x["n"]], hand)
                    self.assertGreater(np.abs(hand).sum(), 0)
                self.assertFalse(np.allclose(grown[4], grown[9]))

    def test_one_number_alone(self):
        with patch.object(q, "MANY", 5), patch.dict(q.NOW, slots=2):                                # so few slots that the order of buying matters
            got = q.alone(("Q", q.FULL, "amount", 10))
            z, equity, bought = q.run("Q", q.FULL, q.NOW | dict(amount=10), 5)
            self.assertEqual(len(np.unique(equity[:, -1])), 5)
            pd.testing.assert_frame_equal(got[["segment", "cagr", "mdd", "entries"]], r52.measure(z, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index())
            self.assertEqual((set(got.rule), set(got.number), set(got.value)), ({"Q"}, {"amount"}, {10}))
            today = q.alone(("Q", q.FULL, "now", 0))
            self.assertEqual(today.cagr.tolist(), r52.measure(*q.run("Q", q.FULL, q.NOW, 5)).groupby("segment").cagr.median().tolist())

    def test_counts(self):
        rows = [dict(n=3) | q.NOW, dict(n=8) | q.NOW | dict(market=40, day=0)]
        got = q.counted(("E2", q.FULL, rows)).set_index("n")
        for x in rows:
            z = q.market("E2", q.FULL, x)
            each = [sum(z.breakout[k] & z.revenue[k] & z.pattern[k]) for k in range(len(z.t)) if z.above[z.t[k]]]
            self.assertEqual((got.signals[x["n"]], got.evenings[x["n"]]), (sum(each), sum(v > 0 for v in each)))
            self.assertAlmostEqual(got.above[x["n"]], 100 * len(each) / len(z.t))

    def test_the_check(self):
        """Today's numbers and another growth of revenue agree with the files; a file with other numbers is noticed."""
        def file(shift):
            rows = [r52.measure(self.small, *r52.accounts(z, 127, 5)).assign(rule=rule, way=way) for rule in q.STRATEGIES for way, least in (("now", 20), ("ten", 10))
                    for z in [SimpleNamespace(**vars(r52.official(self.small) if rule == "E2" else self.small) | dict(revenue=self.small.pool & (self.m.y[self.small.t] > 0) & (self.m.y3[self.small.t] >= least)))]]
            d = pd.concat(rows)
            return d.assign(cagr=d.cagr + shift * (d.seed == 4))
        with patch.object(q, "MANY", 5), patch.object(r59, "growth", lambda who, key: (self.m.y[self.small.t], self.m.y3[self.small.t])):
            for shift in (0, .5):
                with patch.object(r59, "read", lambda name: file(shift)):
                    for rule in q.STRATEGIES:
                        for growth in (20, 10):
                            got = q.again((rule, q.FULL, growth))
                            self.assertEqual(got["marks"], 0)
                            self.assertAlmostEqual(got["gap"], shift, 9)


def table(rng, link=0.):
    """Results of 1,501 settings; link: how much of a good first span carries over."""
    z = q.settings()
    rows = []
    for rule in q.STRATEGIES:
        a, b = rng.normal(0, 1, (2, len(z)))
        for s, v in (("2012-16", a), ("2017-23", b), (q.FULL, link * a + rng.normal(0, 1, len(z))), ("2024-26", link * b + rng.normal(0, 1, len(z)))):
            rows.append(pd.DataFrame(dict(rule=rule, n=z.n, segment=s, cagr=20 + 3 * v, mdd=-25 + v, entries=300.)))
    return pd.concat(rows, ignore_index=True).merge(z[["n", "kind"]], on="n"), z


class AnswerTest(unittest.TestCase):
    ETF = pd.DataFrame(dict(segment=[*q.SPANS, q.FULL], cagr=[18., 19., 20., 21.], mdd=[-25., -25., -25., -24.])).set_index("segment")

    def test_edges(self):
        self.assertEqual([q.first_answer(v) for v in (100, 90, 89.9, 75, 74.9, 0)], ["剛好挑到好數字"] * 2 + ["有一點運氣"] * 2 + ["看不出運氣"] * 2)
        self.assertEqual([q.second_answer(v) for v in (100, 90, 89.9, 50, 49.9)], ["不靠特定數字"] * 2 + ["看數字"] * 2 + ["靠數字"])
        for gains, word in (((1, 1, 1, 1), "挑數字有用"), ((4, .1, .1, .1), "挑數字有用"), ((.9, .9, .9, .9), "沒有用"), ((5, 5, 5, 0), "沒有用"), ((9, 9, 9, -.1), "沒有用"), ((-.1, -.1, -.1, -.1), "反而更差"), ((-1, -1, -1, 0), "沒有用")):
            self.assertEqual(q.third_answer(gains), word)

    def test_a_tie_is_not_a_win(self):
        self.assertEqual(q.beaten([1, 2, 3, 4], 3), 50)
        self.assertEqual(q.beaten([1, 2, 3, 3 - 1e-12], 3), 50)

    def test_the_best_of_the_past(self):
        past, later = np.arange(10.), np.array([0, 0, 0, 0, 0, 0, 0, 5, 1, 4.])
        got = q.picked(past, later, 2)
        self.assertEqual((got["before"], got["after"], got["first"]), (8.5 - 4.5, 2.5 - 1., 80))
        self.assertAlmostEqual(got["place"], (80 + 70) / 2)

    def test_the_four_tests(self):
        """Each looks at its own two spans and at the large changes only."""
        for link, word in ((1., "挑數字有用"), (-1., "反而更差"), (0., "沒有用")):
            d, z = table(np.random.default_rng(1), link)
            d.loc[d.kind != "large", "cagr"] = 1000.
            c = q.chosen(d)
            self.assertEqual(list(zip(c.rule, c.past, c.later)), [(r, a, b) for r in q.STRATEGIES for a, b in q.TESTS])
            self.assertEqual(q.third_answer(list(c.after)), word)
            x = d[(d.rule == "E2") & (d.kind == "large")].pivot(index="n", columns="segment", values="cagr")
            top = x["2017-23"].nlargest(100).index
            self.assertAlmostEqual(c.after[3], x.loc[top, "2024-26"].mean() - x["2024-26"].mean())
            self.assertAlmostEqual(c.before[3], x.loc[top, "2017-23"].mean() - x["2017-23"].mean())
        f = q.shuffled(table(np.random.default_rng(1), 1.)[0], 40)
        self.assertEqual((len(f), f.set.tolist(), (f.answer == "挑數字有用").sum()), (40, list(range(40)), 0))        # without the link nothing is left
        self.assertGreater(f.average.std(), 0)
        self.assertLess(abs(f.average.mean()), .2)
        g = q.hindsight(d)
        self.assertEqual(list(zip(g.rule, g.later)), [(r, b) for r in q.STRATEGIES for _, b in q.TESTS])
        self.assertAlmostEqual(g.gain[3], x["2024-26"].nlargest(100).mean() - x["2024-26"].mean())

    def test_where_today_stands(self):
        d, z = table(np.random.default_rng(3))
        s = q.spread(d, self.ETF).set_index(["rule", "kind", "segment"])
        self.assertEqual(len(s), 16)
        for (rule, kind, p), v in s.iterrows():
            x = d[(d.rule == rule) & (d.segment == p)].set_index("n")
            a, y = x.loc[0], x[x.kind == kind]
            self.assertEqual((v.now, v.now_mdd, v.etf), (a.cagr, a.mdd, self.ETF.cagr[p]))
            self.assertAlmostEqual(v.place, 100 * sum(y.cagr < a.cagr) / len(y))
            self.assertAlmostEqual(v.ahead, 100 * sum(y.cagr > self.ETF.cagr[p]) / len(y))
            self.assertAlmostEqual(v.calmer, 100 * sum(y.mdd > self.ETF.mdd[p]) / len(y))
            np.testing.assert_allclose((v.middle, v.worst, v.best, v.deepest, v.low), (y.cagr.median(), y.cagr.min(), y.cagr.max(), y.mdd.min(), np.quantile(y.cagr, .05)))
        got = q.always(d, self.ETF)
        x = d[(d.rule == "Q") & (d.kind == "small")].pivot(index="n", columns="segment", values="cagr")
        self.assertAlmostEqual(got["Q", "small"], 100 * np.mean([(r["2012-16"] > 18) and (r["2017-23"] > 19) and (r["2024-26"] > 20) for _, r in x.iterrows()]))

    def test_what_a_number_does(self):
        """Returns that rise with the slots and nothing else: the slots explain all, and the table shows the steps."""
        d, z = table(np.random.default_rng(5))
        d = d.merge(z[["n", "slots", "traits"]], on="n")
        d["cagr"] = d.slots * 1. + np.where(d.rule == "Q", d.traits, 0)
        b, w = q.by_choice(d, z).set_index(["rule", "number", "value"]), q.weight(d, z).set_index(["rule", "number", "segment"])
        self.assertEqual([b.loc[("E2", "slots", v), q.FULL] for v in q.NUMBERS["slots"]], [6, 8, 10, 12, 15])
        self.assertAlmostEqual(w.explains["E2", "slots", q.FULL], 100)
        self.assertAlmostEqual(w.apart["E2", "slots", "2012-16"], 9)
        self.assertAlmostEqual(w.trend["E2", "slots", "2012-16"], np.polyfit(range(5), [6, 8, 10, 12, 15], 1)[0])
        self.assertLess(w.explains["E2", "weeks", q.FULL], 3)
        self.assertTrue(w.explains["Q", "slots", q.FULL] < 97 and w.explains["Q", "traits", q.FULL] > 2)
        self.assertFalse({k for r, k, _ in b.index if r == "E2"} & set(q.ONLY_Q))
        self.assertEqual(b.settings.groupby(["rule", "number"]).sum().unique().tolist(), [1000])
        self.assertEqual((len(b), len(w)), (58 + 58 - 13, (12 + 9) * 4))


    def test_choosing_with_numbers_held_fixed(self):
        """Only the day of the week carries over: free choice helps, choice inside one day does not."""
        rng, z = np.random.default_rng(6), q.settings()
        noise = lambda: rng.normal(0, 1, len(z))
        rows = [pd.DataFrame(dict(rule=rule, n=z.n, segment=s, cagr=3. * z.day + noise())) for rule in q.STRATEGIES for s in (*q.SPANS, q.FULL)]
        d = pd.concat(rows, ignore_index=True).merge(z[["n", "kind"]], on="n")
        h = q.held(d, z).set_index(["fixed", "rule", "past"])
        self.assertEqual((len(h), h.settings["free"].tolist()), (12, [100] * 4))
        self.assertTrue((h.after["free"] > 5).all() and (h.after["day"].abs() < .4).all() and (h.after["both"].abs() < .4).all())
        self.assertTrue((h.before["day"] > 1.4).all())
        c = q.chosen(d).set_index(["rule", "past"])
        np.testing.assert_allclose(h.after["free"].to_numpy(), c.after.to_numpy())
        got = q.inside(pd.Series([1., 2, 3, 4, 10, 20]), pd.Series([0., 1, 0, 5, 7, 3]), pd.Series([0, 0, 0, 0, 1, 1]), .5)
        self.assertEqual((got["settings"], got["before"], got["after"]), (3, (.5 + 1.5 + 5) / 3, (-1.5 + 3.5 - 2) / 3))

    def test_small_changes_by_day(self):
        d, z = table(np.random.default_rng(7))
        g = q.by_day(d, z, self.ETF).set_index(["rule", "day", "segment"])
        self.assertEqual(sorted({k for _, k, _ in g.index}), [2, 3, 4])
        x = d[(d.rule == "E2") & (d.segment == q.FULL)].set_index("n").cagr
        on = z.n[(z.kind == "small") & (z.day == 4)]
        r = g.loc[("E2", 4, q.FULL)]
        self.assertEqual((r.settings, r.middle), (len(on), x[on].median()))
        self.assertAlmostEqual(r.ahead, 100 * np.mean([x[k] > 21 for k in on]))
        self.assertAlmostEqual(r.place, 100 * np.mean([x[k] < x[0] for k in on]))


class YearTest(unittest.TestCase):
    def frame(self, seed=1):
        quarters = [f"{y}Q{k}" for y in range(2012, 2027) for k in (1, 2, 3, 4)]
        return pd.DataFrame(np.random.default_rng(seed).normal(.05, .05, (60, 40)), quarters, range(40))

    def test_random_halves(self):
        x = self.frame()
        got = q.halves(x, np.random.default_rng(2), 60, 4)
        self.assertEqual((len(got), set(got.years)), (60, {7, 8}))
        self.assertGreater(got.before.min(), 0)
        rng, y = np.random.default_rng(2), np.array([x.to_numpy()[4 * k:4 * k + 4].sum(axis=0) for k in range(15)])
        for n in range(3):                                                                          # the second half has nothing in common with the first
            a = rng.permutation(15) < 7 + rng.integers(2)
            top = np.argsort(-y[a].mean(axis=0))[:4]
            self.assertAlmostEqual(got.after[n], 100 * (y[~a].mean(axis=0)[top].mean() - y[~a].mean()))
            self.assertAlmostEqual(got.before[n], 100 * (y[a].mean(axis=0)[top].mean() - y[a].mean()))
        year = np.arange(15)[:, None] * 0. + np.arange(40)[None] / 100                              # one setting is always better than the other
        steady = pd.DataFrame(np.repeat(year, 4, axis=0) / 4, x.index, x.columns)
        got = q.halves(steady, np.random.default_rng(2), 20, 4)
        np.testing.assert_allclose(got.after, 100 * (np.mean([.36, .37, .38, .39]) - np.mean(np.arange(40) / 100)))
        np.testing.assert_allclose(got.after, got.before)

    def test_years(self):
        x = self.frame()
        got = q.years(x, np.arange(1, 40)).set_index("year")
        self.assertEqual(list(got.index), [str(y) for y in range(2012, 2027)])
        for y in ("2012", "2026"):
            v = x[[k.startswith(y) for k in x.index]].sum()
            self.assertAlmostEqual(got.now[y], 100 * (np.exp(v[0]) - 1))
            self.assertAlmostEqual(got.small[y], 100 * (np.exp(v[1:].mean()) - 1))
            self.assertAlmostEqual(got.extra[y], 100 * (v[0] - v[1:].mean()))
            self.assertAlmostEqual(got.place[y], 100 * sum(v[1:] < v[0]) / 39)

    def test_stocks(self):
        with tempfile.TemporaryDirectory() as d, patch.object(q, "CACHE", Path(d)), patch.object(q, "LABEL", {"a": 0, "b": 0}), patch.object(r57, "load", lambda who, key: SimpleNamespace(names=np.array(["x", "y", "z"]))):
            for k in "ab":
                pd.DataFrame([[1., 3, 5], [0, 0, 0], [0, 0, 2]], ["1", "2", "3"], [0, 1, 2]).mul(1 + (k == "b")).to_pickle(Path(d) / f"stocks_Q_{k}.pkl")
            got = q.stocks("Q", np.array([1, 2]))
        self.assertEqual(got[["account", "stock", "name", "now", "small", "extra"]].to_numpy().tolist(), [["a", "1", "x", 1, 4, -3], ["a", "3", "z", 0, 1, -1], ["b", "1", "x", 2, 8, -6], ["b", "3", "z", 0, 2, -2]])


class AuditTest(unittest.TestCase):
    def test_the_same_draws(self):
        z = q.settings()
        self.assertEqual([dict(kind=k) | x for k, x in own.drawn()], z.drop(columns="n").to_dict("records"))

    def test_a_trade_by_hand(self):
        """Stop, trailing exit, weak market and a day on which nothing can be sold."""
        def go(close, low=None, opening=None, sell=None, weak=None, stop=20, trail=15):
            c = np.array(close, float)[:, None]
            m = SimpleNamespace(days=range(len(c)), o=np.array(opening if opening is not None else close, float)[:, None], l=np.array(low if low is not None else close, float)[:, None], last=c,
                                sell=np.ones((len(c), 1), bool) if sell is None else np.array(sell, bool)[:, None], weak=np.zeros(len(c), bool) if weak is None else np.array(weak, bool), stop=np.array([-1]))
            v, ended = own.trade(m, 0, 0, stop, trail)
            return len(v), round(float(v[-1]), 4), ended
        after = lambda price: round(price * .999 / 100.1 - .006, 4)
        self.assertEqual(go([100, 100, 101, 102]), (3, after(102), False))
        self.assertEqual(go([100, 100, 95, 100], low=[100, 100, 70, 100]), (2, after(80.08), True))        # stopped inside the day
        self.assertEqual(go([100, 100, 95, 100], low=[100, 100, 85, 100], stop=10), (2, after(90.09), True))
        self.assertEqual(go([100, 100, 120, 101, 99]), (4, after(99), True))                               # 16% below the peak: out at the next open
        self.assertEqual(go([100, 100, 120, 101, 99], trail=18), (4, after(99), False))
        self.assertEqual(go([100, 100, 101, 102, 103], weak=[0, 0, 1, 0, 0]), (3, after(102), True))
        self.assertEqual(go([100, 100, 101, 102, 103], weak=[0, 0, 1, 0, 0], sell=[1, 1, 1, 0, 1]), (4, after(103), True))


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 17

    def test_choices_in_words(self):
        self.assertEqual([h.spelled(k, q.NOW[k]) for k in q.NUMBERS], ["週四", "12 週", "50 日", "2,000 萬元", "20%", "2 項", "3 天", "24 個月", "60 日", "20%", "15%", "10 檔"])
        self.assertEqual([h.listed("day", [2, 4]), h.listed("amount", [10, 40]), h.listed("stop", [15, 25]), h.listed("slots", [8, 12])], ["週三、五", "1,000、4,000 萬元", "15、25%", "8、12 檔"])
        self.assertEqual([h.spelled("day", v) for v in q.NUMBERS["day"]], ["週一", "週二", "週三", "週四", "週五"])      # the same days as those of the marks
        text = self.text()
        for line in ("| 每週哪一天看 | 週四 | 週三、五 | 週一、二、三、五 |", "| 要突破前幾週的高點 | 12 週 | 10、15 週 | 8、10、15、18 週 |", "| 四項型態符合幾項（只有研究基準） | 2 項 | 不動 | 1、3 項 |", "| 最多買幾檔 | 10 檔 | 8、12 檔 | 6、8、12、15 檔 |"):
            self.assertIn(line, text)
        self.assertEqual(text.count("（只有研究基準） |"), 3)

    def test_how_the_changes_are_spread(self):
        """Columns as high as their counts, all on one scale; today's setting is a solid line, 0050 a dashed one."""
        rows = [dict(rule=r, segment=s, kind="now", cagr=v + 1 * (s != q.FULL)) for r, v in (("Q", 31.), ("E2", 17.)) for s in (q.FULL, "2012-16")]
        for r, many in (("Q", [(10, 100), (11.9, 40), (12, 60), (37.9, 300)]), ("E2", [(20.5, 360), (24, 140)])):
            rows += [dict(rule=r, segment=q.FULL, kind="small", cagr=v) for v, c in many for _ in range(c)] + [dict(rule=r, segment=q.FULL, kind="large", cagr=15.)] * 9 + [dict(rule=r, segment="2012-16", kind="small", cagr=15.)] * 500
        text = h.spread(pd.DataFrame(rows), 21.2)
        bars = re.findall(r'<b( class=other)? style="height:([\d.]+)%" title="([^"]+)">(?:<span>(\d+)</span>)?</b>', text)
        self.assertEqual(len(bars), 28)
        self.assertEqual([(b[3], b[1]) for b in bars if b[3]], [("140", "28.0"), ("60", "12.0"), ("300", "60.0"), ("360", "72.0"), ("140", "28.0")])      # 360 fills 72% of the height
        self.assertEqual({b[1] for b in bars if not b[3]}, {"0.0"})
        self.assertEqual([k for k, b in enumerate(bars) if b[3]], [0, 1, 13, 14 + 5, 14 + 7])
        self.assertEqual([bars[0][2], bars[19][2], [bool(b[0]) for b in bars]], ["研究基準，每年 10% 到 12%：140 組", "正式策略，每年 20% 到 22%：360 組", [False] * 14 + [True] * 14])
        self.assertEqual(re.findall(r'<u class="etf left" style="left:([\d.]+)%"><small>([^<]+)</small></u><u( class=left)? style="left:([\d.]+)%"><small>([^<]+)</small></u>', text), [("40.0", "0050 21.2%", " class=left", "75.0", "現行 31.0%"), ("40.0", "0050 21.2%", "", "25.0", "現行 17.0%")])
        self.assertEqual(re.findall(r'<span style="left:([\d.]+)%">(\d+)%</span>', text)[:8], [("0.0", "10"), ("14.3", "14"), ("28.6", "18"), ("42.9", "22"), ("57.1", "26"), ("71.4", "30"), ("85.7", "34"), ("100.0", "38")])

    def test_which_number_matters(self):
        """Two bars a number, the largest difference first; the official rules leave out three numbers."""
        apart = {k: 1 + i / 2 for i, k in enumerate(q.NUMBERS)}
        w = pd.DataFrame([dict(rule=r, segment=s, number=k, apart=v + (.25 if r == "E2" else 0) + 99 * (s != q.FULL)) for r in q.STRATEGIES for k, v in apart.items() if r == "Q" or k not in q.ONLY_Q for s in (q.FULL, "2012-16")])
        b = pd.DataFrame([{"rule": r, "number": k, "value": v, q.FULL: 20. - 3 * i if r == "Q" else 10. + i} for r in q.STRATEGIES for k in q.NUMBERS for i, v in enumerate(q.NUMBERS[k])])
        text = h.matters(w, b)
        self.assertEqual(re.findall(r'<div class="pair"><span>([^<]+)</span>', text), [h.NAMES[k] for k in list(q.NUMBERS)[::-1]])
        bars = re.findall(r'<i( class=other)? title="([^"]+)"><b style="width:([\d.]+)%"></b>([\d.]+)</i>', text)
        self.assertEqual(len(bars), 12 + 9)
        self.assertEqual(bars[0], ("", "研究基準，最多買幾檔：最好是6 檔，每年 20.0%；最差是15 檔，每年 8.0%", "46.4", "6.5"))
        self.assertEqual(bars[1], (" class=other", "正式策略，最多買幾檔：最好是15 檔，每年 14.0%；最差是6 檔，每年 10.0%", "48.2", "6.8"))
        self.assertEqual(text.count("正式策略沒用到"), 3)

    def test_words_follow_the_numbers(self):
        """The most important sentences, worked out once more from the result of every setting."""
        text, z, d = self.text(), q.read("settings"), q.read("results")
        d = d.merge(z, on="n")
        wide = {(r, k): d[(d.rule == r) & (d.kind == k)].pivot(index="n", columns="segment", values="cagr") for r in q.STRATEGIES for k in ("now", "small", "large")}
        etf = r52.read("etf").set_index("segment").etf
        (now, small, large), (own_now, own_small, own_large) = ([wide[r, k][q.FULL] for k in ("now", "small", "large")] for r in q.STRATEGIES)
        now, own_now = now.item(), own_now.item()
        self.assertIn(f"排在中間的每年賺 {small.median():.1f}%；現行的 {now:.1f}% 贏過其中 {100 * (small < now).mean():.0f}%", text)
        self.assertIn(f"排在中間的每年 {own_small.median():.1f}%，現行的 {own_now:.1f}% 贏過 {100 * (own_small < own_now).mean():.0f}%", text)
        self.assertIn(f"0050 含息每年 {etf[q.FULL]:.1f}%", text)
        cells = lambda x: " | ".join(f"{x[k]:.1f}%" for k in (*q.SPANS, q.FULL))
        fall = lambda r, k: f"−{-d[(d.rule == r) & (d.kind == k) & (d.segment == q.FULL)].mdd.median():.1f}%"
        for r, name in q.STRATEGIES.items():
            for k, words in (("now", "現行"), ("small", "小改的中間"), ("large", "大改的中間")):
                self.assertIn(f"| {name}，{words} | {cells(wide[r, k].median())} | {fall(r, k)} |", text)
            ahead = [100 * (wide[r, k][q.FULL] > etf[q.FULL]).mean() for k in ("small", "large")] + [100 * np.mean([all(v[p] > etf[p] for p in q.SPANS) for _, v in wide[r, k].iterrows()]) for k in ("small", "large")]
            self.assertIn(f"| {name} | " + " | ".join(f"{v:.0f}%" for v in ahead) + " |", text)
            x = d[(d.rule == r) & (d.kind == "large") & (d.segment == q.FULL)]
            self.assertIn(f"| {name} | " + " | ".join(f"{v:.1f}%" for v in x.groupby("day").cagr.mean()) + " |", text)
            for past, later in q.TESTS:
                best = wide[r, "large"].sort_values(past, ascending=False).index[:100]
                before, after = (wide[r, "large"][p][best].mean() - wide[r, "large"][p].mean() for p in (past, later))
                self.assertRegex(text, rf"\| {name} \| {past.replace('-', '–')} \| {later.replace('-', '–')} \| {before:.1f} 點 \| {after:.1f} 點 \| \d\.\d 點 \|")
            for words, k, v in (("從", "trail", 10), ("升到", "trail", 22), ("", "stop", 10), ("", "stop", 20)):
                self.assertIn(f"{words} {x[x[k] == v].cagr.mean():.1f}%".strip(), text)
        for words in ("研究基準該期待每年兩成二，不是上一輪說的三成", "這輪不改規則", "以後測規則，改成在小改的 500 組數字上一起比", "這一段是看過結果後才查的", "這次幾乎都猜錯", "這是我的解讀，沒有另外驗證", "這些數字都是我們訂的，不是強哥說的"):
            self.assertIn(words, text)
        self.assertTrue(21.5 < small.median() < 22.5)                                              # "two and a bit" of ten

    def test_later_looks(self):
        """Sentences about the weekday and about the halves of the years."""
        text, z, d, half, x = self.text(), q.read("settings"), q.read("results"), q.read("halves"), q.read("alone")
        d = d[d.segment == q.FULL].merge(z, on="n")
        thursday = d[(d.kind == "small") & (d.day == 3)]
        a, b = (thursday[thursday.rule == r].cagr for r in q.STRATEGIES)
        self.assertIn(f"小改裡維持週四的有 {len(a)} 組，中間的研究基準每年 {a.median():.1f}%，正式策略 {b.median():.1f}%", text)
        m = half.groupby("rule")[["before", "after"]].mean()
        self.assertIn(f"做 {len(half) // 2} 次。挑的時候每年多 {m.before.min():.0f} 點左右，後來研究基準只多 {m.after['Q']:.1f} 點，正式策略 {m.after['E2']:.1f} 點", text)
        one = x[(x.rule == "Q") & (x.segment == q.FULL)]
        now = one[one.number == "now"].cagr.item()
        self.assertIn(f"研究基準只改一個數字，平均每年少 {now - one[one.number != 'now'].cagr.mean():.1f} 點", text)
        held = q.read("held")
        self.assertIn(f"把星期幾固定再挑，剩 {abs(held[held.fixed == 'day'].after.min()):.1f} 到 {held[held.fixed == 'day'].after.max():.1f} 點", text)
        self.assertIn(f"也固定，剩 {held[held.fixed == 'both'].after.min():.1f} 到 {held[held.fixed == 'both'].after.max():.1f} 點", text)


if __name__ == "__main__":
    unittest.main()
