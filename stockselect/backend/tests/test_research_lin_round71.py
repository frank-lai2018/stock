import research  # noqa: F401
import csv
import hashlib
import unittest

import numpy as np
import pandas as pd

import research_lin_round71 as q
import research_lin_round71_audit as audit
import research_lin_round71_html as h
from test_research_lin_round53 import Report

SEAL = "b3c3f2b6e0aaed60e5b5187e3f01c9f7bc2fbf94c95033e16d9642594ecd4219"


def made_up(n=2600, seed=1, day=.01, bonus=0.):
    """A random index with candles; after every pile line it climbs by `bonus` a day for twenty days."""
    rng = np.random.default_rng(seed)
    days, rows, close, left = pd.bdate_range("2005-01-03", periods=n, name="date"), [], 100., 0
    lows = []
    for _ in days:
        o = close * np.exp(rng.normal(0, day / 4))
        c = o * np.exp(rng.normal(.0001, day) + (bonus if left else 0))
        hi, lo = max(o, c) * np.exp(abs(rng.normal(0, day / 2))), min(o, c) * np.exp(-abs(rng.normal(0, day)))
        under, over = min(o, c) - lo, hi - max(o, c)
        pile = len(lows) >= 10 and lo < min(lows[-10:]) and under / close >= .01 and under >= .45 * (hi - lo) and under > over
        left = 20 if pile else max(0, left - 1)
        rows.append((o, hi, lo, c))
        lows.append(lo)
        close = c
    return pd.DataFrame(rows, days, ["open", "high", "low", "close"])


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(), SEAL)

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for phrase in ("低於前 10 個交易日的最低點", "至少是前一天收盤的 1%", "至少占當天高低差的 45%", "往前 5 到 60 個交易日", "低於前三個月的最低點", "重複 10,000 次", "每句的門檻設 2%", "N 取 20、40、60", "1,000 個假世界", "至少 75% 變好"):
            self.assertIn(phrase, text)
        self.assertEqual((q.BACK, q.SIZE, q.PART, q.TWICE, q.SLOWER["month"][1:], q.DRAWS, q.SURE, q.LENGTHS, q.WORLDS, len(q.CLAIMS)), (10, 1, .45, (5, 60), (3, 3), 10000, .02, (20, 40, 60), 1000, 5))

    def test_settings(self):
        z, old = q.settings(), q.r62.settings()
        pd.testing.assert_frame_equal(z[old.columns], old)
        self.assertTrue(z.length.value_counts().between(166, 167).all() and set(z.length) == set(q.LENGTHS))


class CandleTest(unittest.TestCase):
    def test_the_index_is_the_same_everywhere(self):
        s = q.same_source().set_index("source")
        self.assertEqual((s.missing.sum(), s.differ.sum()), (0, 0))
        self.assertGreater(s.days["證交所開高低收"], 220)

    def test_the_four_days_he_named(self):
        m = q.marks(q.candles())
        self.assertTrue(m.pile[q.NAMED].all())
        self.assertFalse(m.pile[pd.Timestamp("2026-10-13")])

    def test_one_candle(self):
        o = pd.DataFrame([[100., 101, 99, 100]] * 10 + [[98., 98.5, 95, 97.5]], pd.bdate_range("2020-01-01", periods=11), ["open", "high", "low", "close"])
        self.assertTrue(q.marks(o).pile.iloc[-1])
        for column, value in (("low", 99.), ("close", 95.5), ("high", 100.7)):            # no new low, closed near the low, longer upper shadow
            x = o.copy()
            x.loc[x.index[-1], column] = value
            self.assertFalse(q.marks(x).pile.iloc[-1], column)

    def test_same_days_as_the_check(self):
        o, x = q.candles(), audit.raw()
        m = q.marks(o)
        self.assertEqual((np.flatnonzero(m.new).tolist(), np.flatnonzero(m.pile).tolist()), audit.shapes(x))
        for name, (freq, back, size) in q.SLOWER.items():
            s, mine = q.slower(o, freq), audit.grouped(name)
            np.testing.assert_array_equal(s.to_numpy(), np.array([v[1:] for v in mine]))
            self.assertEqual(np.flatnonzero(q.marks(s, back, size).pile).tolist(), audit.shapes(mine, back, size)[1])

    def test_counted_once(self):
        at = [3, 10, 23, 24, 45, 100]
        self.assertEqual(q.firsts(at).tolist(), [3, 24, 45, 100])
        self.assertEqual(q.firsts(at).tolist(), audit.first_only(at))
        self.assertEqual(q.second_one(np.array([3, 7, 8, 63, 64]), np.array([3])).tolist(), [8, 63])


class ClaimTest(unittest.TestCase):
    def test_a_rise_is_found_and_none_is_not(self):
        """In a made-up index that climbs after every pile line; and with a planted difference in either direction."""
        self.assertEqual(q.claims(made_up(5000, bonus=.006)).set_index("claim").answer["rise"], "說對了")
        self.assertEqual(q.claims(made_up(5000)).set_index("claim").answer["rise"], "看不出來")
        events, pools, v, _, _ = q.questions(made_up(5000, seed=4))["rise"]
        for more, want in ((3., "說對了"), (-3., "說反了"), (0., "看不出來")):
            x = np.random.default_rng(5).normal(0, 5, len(v))
            x[events] += more
            *_, above, below = q.against(events, pools, x, None, np.random.default_rng(6))
            self.assertEqual(q.judged(above, below), want)

    def test_the_floor_is_compared_at_the_same_distance(self):
        o = made_up(seed=3)
        events, pools, v, room, _ = q.questions(o)["holds"]
        actual, mean, usual, *_ = q.against(events, pools, v, room, np.random.default_rng(1), 100)
        c, low = o.close.to_numpy(), o.low.to_numpy()
        self.assertEqual(actual.tolist(), [100. * (c[i + 1:i + 21].min() >= low[i]) for i in events])
        self.assertAlmostEqual(usual, np.mean([np.mean([100. * (c[j + 1:j + 21].min() / c[j] >= low[i] / c[i] - 1e-11) for j in p]) for i, p in zip(events, pools)]))
        self.assertTrue(all(o.index[p].year.unique().tolist() == [o.index[i].year] for i, p in zip(events, pools)))


class FloorTest(unittest.TestCase):
    def test_until_it_closes_below_the_low(self):
        o = pd.DataFrame(dict(low=[9., 5, 6, 7, 4, 6, 6, 6], close=[10., 8, 7, 5, 4.9, 8, 9, 9]), pd.bdate_range("2020-01-01", periods=8))
        self.assertEqual(q.floors(o, [1], 20).tolist(), [False, True, True, True, False, False, False, False])
        self.assertEqual(q.floors(o, [1], 2).tolist(), [False, True, True] + [False] * 5)
        self.assertEqual(q.floors(o, [1, 6], 20).tolist(), [False, True, True, True, False, False, True, True])

    def test_same_as_the_check(self):
        o, x = q.candles(), audit.raw()
        piles = np.flatnonzero(q.marks(o).pile)
        for length in q.LENGTHS:
            self.assertEqual({d for d, on in zip(o.index, q.floors(o, piles, length)) if on}, audit.standing(x, piles, length))
        for n in (0, 17, 499):
            other = q.random_days(o, n)
            self.assertEqual(other.tolist(), audit.in_place(x, n))
            self.assertFalse(set(other) & set(piles))
            a, b = (pd.Series(o.index[k].year).value_counts() for k in (other, piles))
            self.assertTrue((a.reindex(b.index, fill_value=0) <= b).all() and a.sum() >= b.sum() - 6)


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 14

    def saved(self, name, *keys):
        with open(q.OUT / f"{name}.csv", encoding="utf-8-sig", newline="") as file:
            return {tuple(r[k] for k in keys) if len(keys) > 1 else r[keys[0]]: r for r in csv.DictReader(file)}

    def test_report_numbers_match_csv(self):
        text, sign = self.text(), lambda v: f"{float(v):+.1f}".replace("-", "−")
        against, gates, claims = self.saved("against", "way", "base", "who", "segment"), self.saved("gates", "rule", "who", "gate"), self.saved("claims", "claim")
        for rule in q.RULES:
            for who, title in h.WHO_NAME.items():
                r = against[rule, "now", who, q.FULL]
                row = next(x for x in text.splitlines() if x.startswith(f"| {title}，{q.WAYS[rule]} |"))
                self.assertIn(f"{sign(r['cagr'])} 點 | {sign(r['mdd'])} 點 | {float(r['better']):.0f}% |", row)
            for who in ("Q", "E2"):
                self.assertIn(f"{sum(v['passed'] == 'True' for k, v in gates.items() if k[:2] == (rule, who))}／6", text)
        for k, name in q.CLAIMS.items():
            r, plain = claims[k], lambda v: f"{float(v):.0f}%" if k == "holds" else f"{sign(v)}%"
            row = next(x for x in text.splitlines() if x.startswith(f"| {name} |"))
            self.assertIn(f"| {r['times']} | {plain(r['mean'])} | {plain(r['usual'])} |", row)
            self.assertIn(r["answer"], row)


if __name__ == "__main__":
    unittest.main()
