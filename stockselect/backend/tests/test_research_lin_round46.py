import research  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_round46 as q


def on(n, *d):
    return np.isin(np.arange(n), d)


class MarketTest(unittest.TestCase):
    def test_neckline_by_hand(self):
        low = np.random.default_rng(1).normal(100, 9, 300)
        for lo, hi in ((120, 20), (60, 10)):
            x = q.neckline(low, lo, hi)
            self.assertTrue(np.isnan(x[:lo]).all())
            for t in range(lo, 300):
                self.assertEqual(x[t], min(low[t - lo:t - hi + 1]))
        np.testing.assert_array_equal(q.neckline(low), q.neckline(low, 120, 20))

    def test_rebound(self):
        tw = np.array([9., 8, 7, 6, 7, 6, 5, 4, 9, 9, 8, 7, 7, 6, 5, 4, 3, 2, 1, .9, .8, .7, .6, .5, 9])
        broken = on(25, 1, 2, 3, 4, 5, 6, 7, 10, *range(11, 24))
        # first rising close on day 4; the second break has none, so ten sessions after day 10; day 12 did not rise
        np.testing.assert_array_equal(q.rebound(tw, broken), on(25, 4, 5, 6, 7, 20, 21, 22, 23))
        np.testing.assert_array_equal(q.rebound(tw, broken, wait=2), on(25, 3, 4, 5, 6, 7, *range(12, 24)))
        self.assertFalse(q.rebound(tw, on(25, 2, 3)).any())                          # regained before anything rose
        self.assertFalse(q.rebound(tw, on(25, *range(10, 20))).any())                # nine sessions after the break, then regained
        self.assertTrue(q.rebound(np.arange(5.), on(5, 0, 1)).tolist() == [False, True, False, False, False])

    def test_waiting_for_the_same_line(self):
        nan = np.nan
        tw = np.array([5., 4, 4, 6, 7, 8, 3, 9, 9])
        line = np.array([nan, 5, 3, 3, 3, 3, 4, 8, 10])
        #  broken at 5; above 3 is not enough, 6 is; 3 breaks 4; 9 is above 4 again; 9 is below 10
        self.assertEqual(q.waiting(tw, line).tolist(), [False, True, True, False, False, False, True, False, True])
        self.assertEqual(q.waiting(np.array([4., 5, 5.1]), np.array([5., 1, 1])).tolist(), [True, True, False])      # on the line is not above it
        self.assertEqual(q.waiting(np.array([5., 4.9]), np.array([5., 5])).tolist(), [False, True])                     # and not below it
        self.assertEqual(q.waiting(np.array([4., 6]), np.array([5., 7])).tolist(), [True, True])                       # regained and lost again the same day

    def test_regimes(self):
        rng = np.random.default_rng(0)
        tw = 100 * np.cumprod(1 + rng.normal(0, .012, 400))
        eq = 100 * np.cumprod(1 + rng.normal(0, .012, 400))
        low = tw * (1 - abs(rng.normal(0, .01, 400)))
        w = q.regimes(tw, eq, low)
        self.assertEqual(list(w), [*q.WAYS, *q.DRAWN])
        for t in range(130, 400):
            above, line = tw[t] > tw[t - 59:t + 1].mean(), min(low[t - 120:t - 19])
            self.assertEqual([w[k][0][t] for k in ("now", "none", "neck", "bounce", "close", "near", "late")], [above] * 7)
            self.assertEqual(w["now"][1][t], not above and not eq[t] > eq[t - 59:t + 1].mean())
            self.assertEqual((w["neck"][1][t], w["switch"][1][t], w["regain"][1][t]), (tw[t] < line,) * 3)
            self.assertEqual(w["switch"][0][t], not tw[t] < line)
            self.assertEqual(w["close"][1][t], tw[t] < min(tw[t - 120:t - 19]))
            self.assertEqual((w["near"][1][t], w["late"][1][t]), (tw[t] < min(low[t - 60:t - 9]), tw[t] < min(low[t - 120:t - 9])))
        self.assertFalse(w["none"][1].any())
        line = q.neckline(low)
        np.testing.assert_array_equal(w["regain"][0], w["now"][0] & ~q.waiting(tw, line))
        np.testing.assert_array_equal(w["bounce"][1], q.rebound(tw, tw < line))
        self.assertTrue(w["neck"][1].any() and w["bounce"][1].any() and (w["regain"][0] != w["now"][0]).any())
        for name, x in q.regimes(np.r_[tw[:300], tw[300:] * .5], np.r_[eq[:300], eq[300:] * 2], np.r_[low[:300], low[300:] * .1]).items():
            for a, b in zip(x, w[name]):
                np.testing.assert_array_equal(a[:300], b[:300], name)                 # later prices change nothing before


class Market(unittest.TestCase):
    """Five trades; the account is the sum of the returns, minus a hundredth for every session held."""
    def setUp(self):
        n = 30
        self.o = np.column_stack([100 + 3. * np.arange(n), 100 - 2. * np.arange(n), 100 + 5. * np.sin(np.arange(n)), 60 + 1. * np.arange(n)])
        rows = [(0, 1, 29, 0, False), (3, 4, 20, 1, True), (5, 6, 15, 2, True), (9, 10, 25, 3, True), (12, 13, 29, 1, False)]
        t = pd.DataFrame(rows, columns=["i", "entry", "exit", "j", "closed"]).assign(stock=["1", "2", "3", "4", "2"], q=[2, 2, 1, 3, 2], core=[True, False, True, True, True], tier=[0, 1, 2, 0, 1], seeded=[1, 0, 0, 1, 0], origin="ours", k=range(5))
        paths = [(self.o[e:z + 1, j] + .5) * .999 / (self.o[e, j] * 1.001) - .006 for _, e, z, j, _ in rows]
        t["ret"] = [x[-1] - 1 for x in paths]
        self.m = SimpleNamespace(key=q.FULL, t0=1, days=pd.bdate_range("2020-01-01", periods=n), arrays=(self.o,), close=self.o + .5, tw=1000. + np.arange(n), eq=None, last=np.full(4, n - 1),
                                 can=np.tile(np.arange(n)[:, None], (1, 4)), t=t, paths=paths, luck=np.arange(q.N * 5).reshape(q.N, 5) / 1e6)
        yes, no = np.ones(n, bool), np.zeros(n, bool)
        up = ~on(n, 7, 8, 9, 10, 17, 18)
        self.m.ways = dict(now=(up, on(n, 8, 9, 18)), none=(up, no), neck=(up, on(n, 10)), switch=(~on(n, 10), on(n, 10)), regain=(up & ~on(n, 11, 12), on(n, 10)), bounce=(yes, on(n, 11)))
        self.calls = []

        def measure(m, t, legs, u, slots=10):
            self.assertEqual([len(x) for x in legs], list(t.exit - t.entry + 1))
            self.calls.append((list(t.k), list(t.exit), slots, u.shape))
            value = 100 * (sum(x[-1] - 1 for x in legs) - .01 * (t.exit - t.entry).sum())
            return pd.DataFrame([dict(segment=s, seed=k, cagr=value + k, mdd=-1.) for s in ("2017-23", q.FULL) for k in range(3)]), np.array([[1.], [2], [9]]) * np.ones(n), None
        for target, name, new in ((q.b43, "measure", measure), (q, "load", lambda key: self.m)):
            x = patch.object(target, name, new)
            x.start()
            self.addCleanup(x.stop)

    def total(self, **exits):
        """The account of the trades given as k0=exit, k1=None (its own end) and so on."""
        out = 0
        for k, d in exits.items():
            t = self.m.t.iloc[int(k[1:])]
            e, z = t.entry, t.exit if d is None else d
            out += (self.m.paths[t.k][-1] if d is None else self.o[d, t.j] * .999 / (self.o[e, t.j] * 1.001) - .006) - 1 - .01 * (z - e)
        return 100 * out


class AccountTest(Market):
    def test_run(self):
        s, legs = q.run(self.m, *self.m.ways["now"], "Q")
        self.assertEqual((list(s.k), list(s.exit)), ([0, 1, 4], [9, 9, 19]))          # the third has too little quality, the fourth was signalled below the line
        self.assertEqual([len(x) for x in legs], list(s.exit - s.entry + 1))
        self.assertEqual(list(s.layer), [0, 1, 1])
        s, _ = q.run(self.m, *self.m.ways["switch"], "Q")
        self.assertEqual((list(s.k), list(s.exit)), ([0, 1, 3, 4], [11, 11, 11, 29]))
        s, _ = q.run(self.m, *self.m.ways["regain"], "E2")
        self.assertEqual((list(s.k), list(s.exit), list(s.layer)), ([0, 2], [11, 11], [1, 0]))

    def test_order(self):
        s, _ = q.run(self.m, *self.m.ways["now"], "Q")
        u = q.order(self.m, s, 7)
        np.testing.assert_allclose(u, 2 * np.array([0, 1, 1]) + self.m.luck[:7][:, [0, 1, 4]])

    def test_accounts(self):
        with tempfile.TemporaryDirectory() as d, patch.object(q, "CACHE", Path(d)):
            q.accounts((q.FULL, "neck"))
            got = pd.read_pickle(Path(d) / f"done_{q.FULL}_neck.pkl")
        self.assertEqual([c[:2] for c in self.calls], [([0, 1, 4], [11, 11, 29])] * 3 + [([0, 2, 4], [11, 11, 29])] * 3)
        self.assertEqual([c[2:] for c in self.calls], [(10, (1000, 3)), (5, (200, 3)), (20, (200, 3))] * 2)
        x = got["rows"].drop_duplicates(["rule", "setting"])
        self.assertEqual([tuple(r) for r in x[["rule", "setting"]].to_numpy()], [(r, s) for r in q.RULES for s in ("main", "slots5", "slots20")])
        self.assertEqual((set(got["rows"].way), list(got["curves"]["E2"])), ({"neck"}, [2.] * 30))

    def test_episodes(self):
        self.assertEqual([tuple(map(int, x)) for x in q.episodes(self.m, *self.m.ways["neck"])], [(7, 10), (17, 18)])
        self.assertEqual([tuple(map(int, x)) for x in q.episodes(self.m, *self.m.ways["regain"])], [(7, 12), (17, 18)])
        self.assertEqual([tuple(map(int, x)) for x in q.episodes(self.m, *self.m.ways["bounce"])], [(7, 11), (17, 18)])

    def test_one_episode_with_the_season_line(self):
        got = q.put_back((q.FULL, "Q", "neck"))
        got = got[got.segment == q.FULL].set_index("spell").change
        day = lambda t: str(self.m.days[t].date())
        self.assertEqual(list(got.index), ["", day(7), day(17)])
        now = self.total(k0=9, k1=9, k4=19)
        self.assertAlmostEqual(got[""], self.total(k0=11, k1=11, k4=None) - now)
        self.assertAlmostEqual(got[day(7)], self.total(k0=9, k1=9, k4=None) - now)
        self.assertAlmostEqual(got[day(17)], self.total(k0=11, k1=11, k4=19) - now)
        got = q.put_back((q.FULL, "Q", "switch"))                                     # what may be bought is put back as well
        got = got[got.segment == q.FULL].set_index("spell")
        self.assertAlmostEqual(got.change[""], self.total(k0=11, k1=11, k3=11, k4=None) - now)
        self.assertAlmostEqual(got.change[day(7)], self.total(k0=9, k1=9, k4=None) - now)
        self.assertEqual((set(got.rule), set(got.way)), ({"Q"}, {"switch"}))

    def test_other_dates(self):
        self.m.days = pd.bdate_range("2020-01-01", periods=30)
        seen = []

        def shifted(sell, t0, by):
            seen.append((list(np.flatnonzero(sell)), t0, by))
            return on(30, 14)
        with patch.object(q.p, "shifted", shifted), patch.object(q.np.random, "default_rng", lambda s: SimpleNamespace(integers=lambda a, b: s[1] + 100)):
            got = q.dates((q.FULL, "Q", "neck", -1, 3))
        self.assertEqual(seen, [([10], 1, 0), ([10], 1, 100), ([10], 1, 101)])
        x = got[got.segment == q.FULL]
        self.assertEqual((list(x.set), list(x.moved)), ([-1, 0, 1], [0, 100, 101]))
        self.assertAlmostEqual(x.cagr.iloc[0], self.total(k0=15, k1=15, k4=15) + 1)
        self.assertEqual((set(x.rule), set(x.way)), ({"Q"}, {"neck"}))

    def test_moved_far_enough_and_inside_the_span(self):
        asked = []

        def rng(s):
            return SimpleNamespace(integers=lambda a, b: asked.append((s, a, b)) or a)
        self.m.days = pd.bdate_range("2020-01-01", periods=500)
        with patch.object(q.np.random, "default_rng", rng), patch.object(q, "account", lambda *a: pd.DataFrame(dict(segment=["x"], cagr=[1.], mdd=[1.]))), patch.object(q.p, "shifted", lambda *a: None):
            q.dates((q.FULL, "Q", "neck", 4, 1))
        self.assertEqual(asked, [([q.SEED, 4], 20, 479)])

    def test_sale_and_new_purchases_apart(self):
        got = q.split((q.FULL, "Q"))
        got = got[got.segment == q.FULL].set_index(["way", "step"])
        value = lambda k, d: self.total(**{f"k{k}": d})
        none = value(0, None) + value(1, None) + value(4, None)
        parked = value(0, 11) + value(1, 11) + value(4, None) - 18 - 9                 # the money waits 18 and 9 more sessions
        self.assertAlmostEqual(got.cagr_before[("neck", "sale")], none + 1)
        self.assertAlmostEqual(got.change[("neck", "sale")], parked - none)
        self.assertAlmostEqual(got.change[("neck", "reuse")], 27)
        self.assertEqual(set(got.index), {(w, k) for w in ("now", "neck") for k in ("sale", "reuse")})


class DescribeTest(Market):
    def test_states(self):
        self.m.ways["neck"] = (self.m.ways["neck"][0], on(30, 9, 10, 12))
        x = q.states(q.FULL)
        a = x[x.rule == "Q"].set_index("stock").sort_values("i")
        self.assertEqual(list(a.state), ["above", "above", "broken", "above"])         # above the season line comes first, whatever the neckline
        self.assertEqual(list(x[x.rule == "E2"].stock), ["1", "3", "4", "2"])
        self.m.ways["neck"] = (self.m.ways["neck"][0], on(30, 10))
        x = q.states(q.FULL)
        self.assertEqual(list(x[x.rule == "Q"].state), ["above", "above", "held", "above"])
        np.testing.assert_allclose(x[x.rule == "Q"].ret, [self.m.paths[k][-1] - 1 for k in (0, 1, 3, 4)])
        self.assertEqual(list(x[x.rule == "Q"].day), list(self.m.days[[0, 3, 9, 12]]))

    def test_every_thursday_has_one_vote(self):
        d = pd.to_datetime(["2016-01-07", "2016-01-07", "2016-01-14", "2017-01-05", "2025-01-02"])
        x = q.by_state(pd.DataFrame(dict(rule="Q", state="held", day=d, ret=[.1, .5, -.1, .5, 0]))).set_index("segment")
        self.assertEqual((x.trades["2012-16"], x.weeks["2012-16"], x.trades["2012-26"], x.weeks["2012-26"]), (3, 2, 5, 4))
        self.assertAlmostEqual(x["mean"]["2012-16"], 50 / 3)
        self.assertAlmostEqual(x.middle["2012-16"], 10)
        self.assertAlmostEqual(x.won["2012-16"], 200 / 3)
        self.assertAlmostEqual(x.week_mean["2012-16"], 10)
        self.assertAlmostEqual(x.week_won["2012-16"], 50)
        self.assertEqual((x["mean"]["2017-23"], x.won["2024-26"]), (50, 0))

    def test_breaks(self):
        self.m.low = np.zeros(30)
        self.m.ways["neck"] = (None, on(30, 1, 9, 10, 13))
        with patch.object(q, "neckline", lambda low: np.arange(30.)):
            x = q.breaks(q.FULL)
        self.assertEqual((list(x.close), list(x.line), list(x.days)), ([1001, 1009, 1013], [1, 9, 13], [1, 2, 1]))
        self.assertTrue(np.isnan(x.earlier[0]) and np.isnan(x.earlier[2]))             # not weak yet, and not weak any more, by the season-line rule
        self.assertEqual((x.earlier[1], x.season_close[1], x.season_day[1]), (1, 1008, self.m.days[8].date()))
        self.assertAlmostEqual(x.after_20[1], 100 * (1029 / 1009 - 1))
        self.assertTrue(np.isnan(x.after_60).all())


class AgainTest(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(7)
        self.close = 50 * np.cumprod(1 + rng.normal(0, .02, (220, 5)), axis=0)
        self.low = self.close * (1 - abs(rng.normal(0, .02, (220, 5))))
        self.low[rng.random((220, 5)) < .1] = np.nan                                  # days without a trade
        self.index = 100 * np.cumprod(1 + rng.normal(0, .01, 220))

    def test_by_hand(self):
        when = np.arange(220) % 2 == 0
        w = q.weak_by_low(self.close, self.low, self.index, when)
        self.assertTrue(w[:120].all() and w[~when].all())
        seen = set()
        for t in range(120, 220, 2):
            ref = min(range(t - 120, t - 19), key=lambda d: self.index[d])
            for j in range(5):
                own = [self.low[d, j] for d in range(max(0, ref - 3), ref + 4) if self.low[d, j] == self.low[d, j]]
                strong = bool(own) and min(self.close[ref + 4:t + 1, j]) > min(own)
                self.assertEqual(w[t, j], not strong)
                seen.add(strong)
        self.assertEqual(seen, {True, False})

    def test_which_days_belong_to_the_low(self):
        index = np.full(200, 50.)
        index[100] = 40                                                               # the low of the market
        low, close = np.full((200, 5), 9.), np.full((200, 5), 10.)
        close[120] = 6                                                                # later every stock closes at 6
        low[97, 0] = low[103, 1] = 5                                                  # three sessions before and after still count
        low[96, 2] = low[104, 3] = 5
        low[102, 4] = close[102, 4] = 5                                               # a close at the very low of those days is not a break
        self.assertEqual(list(q.weak_by_low(close, low, index, on(200, 150))[150]), [False, False, True, True, False])

    def test_unknown_and_equal_are_weak(self):
        flat = np.full((220, 2), 7.)
        self.assertTrue(q.weak_by_low(flat, flat, self.index, np.ones(220, bool)).all())
        self.assertTrue(q.weak_by_low(self.close, np.full((220, 5), np.nan), self.index, np.ones(220, bool)).all())

    def test_recheck_goes_through_round_45(self):
        m = SimpleNamespace(weak={}, close=1, arrays=(0, 0, 2), sell=dict(now=3))
        calls = []
        with (patch.object(q.q45, "load", lambda key: m), patch.object(q, "load", lambda key: SimpleNamespace(low=9)), patch.object(q, "weak_by_low", lambda *a: calls.append(a) or "flags"),
              patch.object(q.q45, "draws", lambda c: ("draws", c)), patch.object(q.q45, "put_back", lambda c: ("single", c)), patch.object(q.q45, "flags", lambda m, w: (m.weak[w], w)),
              patch.object(q.q45, "decisions", lambda m, f: ("plan", f)), patch.object(q.q45, "run", lambda m, plan, rule: calls.append((plan, rule)) or ("s", "legs")), patch.object(q.p, "ranks", lambda s, n: n),
              patch.object(q.b43, "measure", lambda m, s, legs, u: (pd.DataFrame(dict(cagr=[u])),)), tempfile.TemporaryDirectory() as d, patch.object(q, "CACHE", Path(d))):
            q.again.cache_clear()
            self.assertEqual(q.recheck(("k", "Q", 5, 67)), ("draws", ("k", "Q", "low", 5, 67)))
            self.assertEqual(q.recheck(("k", "E2", 0, 0)), ("single", ("k", "E2", "low")))
            got = pd.read_pickle(Path(d) / "done_k_low_E2.pkl")
            q.again.cache_clear()
        self.assertEqual(calls, [(1, 2, 9, 3), (("plan", ("flags", "low")), "E2")])
        self.assertEqual(got.iloc[0].to_dict(), dict(cagr=1000, rule="E2", way="low", setting="main"))

    def test_later_asks_round_45(self):
        with patch.object(q, "again", lambda key: ("m", key)), patch.object(q.q45, "aftermath", lambda *a: a):
            self.assertEqual(q.later("k"), ("k", ("low",), ("m", "k")))

    def test_leaders_by_hand(self):
        size, start = 420, 130
        rng = np.random.default_rng(3)
        tw = 100 * np.cumprod(1 + rng.normal(-.001, .012, size))
        index = tw * (1 - abs(rng.normal(0, .01, size)))
        c = 50 * np.cumprod(1 + rng.normal(0, .015, (size, 7)), axis=0)
        low = c * (1 - abs(rng.normal(0, .015, (size, 7))))
        c[:, 0] = low[:, 0] = 7                                                        # never above its own low
        c[::3, 1] = np.nan                                                            # not traded every third day
        c[:, 2] = low[:, 2] = np.nan
        c[start - 1:, 2] = low[start - 1:, 2] = 5                                     # listed after the market's first low
        amount = np.full((size, 7), 2e7)
        amount[:, 5] = 1.9e7                                                          # too small
        member = np.ones((size, 7), bool)
        member[250:, 6] = False
        days = pd.bdate_range("2020-01-01", periods=size)
        frame = lambda x: pd.DataFrame(x, index=days)
        m = SimpleNamespace(b=SimpleNamespace(c=frame(c), amt=frame(amount)), tw=pd.Series(tw, index=days), t0=start, days=days, member=member, ids=list("abcdefg"),
                            close=frame(c).ffill().to_numpy(), arrays=(0, 0, low))
        seen = []

        def outcomes(ev, arrays, dates, rule):
            self.assertTrue(arrays is m.arrays and dates is days)
            seen.append(ev)
            return ev.assign(net=ev.j + rule[0] * (ev.group == "held"))
        with patch.object(q.b43, "market", lambda key, step: m if step == q.b43.STEPS[-1] else None), patch.object(q, "load", lambda key: SimpleNamespace(low=index)), patch.object(q.r13, "outcomes", outcomes):
            got = q.leaders("k").set_index(["way", "horizon", "event"])
        rows, groups = 0, {"held": 0, "broken": 0}
        for way, lows, line in (("close", c, tw), ("low", low, index)):
            below = [t >= start and tw[t] < min(line[t - 120:t - 19]) for t in range(size)]
            last = -99
            for t in range(start, size):
                if not below[t] or below[t - 1] or t - last < 40:
                    continue
                last, ref, sides = t, min(range(t - 120, t - 19), key=lambda d: line[d]), {"held": [], "broken": []}
                for j in range(7):
                    own = [x for x in lows[max(0, ref - 3):ref + 4, j] if x == x]
                    if own and c[t, j] == c[t, j] and member[t, j] and j != 5:
                        sides["held" if min(x for x in c[ref + 4:t + 1, j] if x == x) > min(own) else "broken"].append(j)
                for h in (20, 60):
                    x, rows = got.loc[(way, h, days[t])], rows + 1
                    for side, js in sides.items():
                        self.assertEqual(0 if np.isnan(x[f"size_{side}"]) else x[f"size_{side}"], len(js), (way, t, side))
                    if all(sides.values()):
                        self.assertAlmostEqual(x.gap, h + np.mean(sides["held"]) - np.mean(sides["broken"]))
                for side, js in sides.items():
                    groups[side] += len(js)
        self.assertEqual((rows, len(seen)), (len(got), 4))
        self.assertTrue(rows >= 12 and min(groups.values()) > 5, (rows, groups))
        # forty sessions apart is far enough, and only breaks that were used count
        with (patch.object(q.b43, "market", lambda key, step: m), patch.object(q, "load", lambda key: SimpleNamespace(low=index)), patch.object(q.r13, "outcomes", outcomes),
              patch.object(q.p, "spells", lambda flag, first: [(d, d) for d in (150, 189, 190, 229)])):
            self.assertEqual(set(q.leaders("k").event), {days[150], days[190]})


if __name__ == "__main__":
    unittest.main()
