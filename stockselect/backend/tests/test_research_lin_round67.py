import research  # noqa: F401
import csv
import hashlib
import unittest
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round67 as q
import research_lin_round67_audit as audit
import research_lin_round67_html as h
from test_research_lin_round53 import Report
from test_research_lin_round61 import Both

SEAL = "9658eb5a9c385fa2f675b23d513adc6f2d0900d17867d6a460c45fabab9a6365"


def walk(n=1500, seed=3, drift=.0004):
    rng = np.random.default_rng(seed)
    return pd.Series(100 * np.exp(np.cumsum(rng.normal(drift, .012, n))), pd.bdate_range("2000-01-03", periods=n))


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(), SEAL)

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for phrase in ("取 220、240、260 日", "取 1、5、20 天", "60 個交易日", "低一成以上", "至少錯開 240 天", "前 20 個交易日都不是這種狀態", "之後 20、60、120 個交易日", "1,000 個錯開的假世界", "至少 75% 變好"):
            self.assertIn(phrase, text)
        self.assertEqual((q.LINES, q.BACKS, q.YEAR, q.SEASON, q.AHEAD, q.FALL, q.APART, q.CALM, q.LATER, q.FAKES), ((220, 240, 260), (1, 5, 20), 240, 60, 60, .10, 240, 20, (20, 60, 120), 1000))

    def test_settings(self):
        z, old = q.settings(), q.r62.settings()
        pd.testing.assert_frame_equal(z[old.columns], old)
        self.assertTrue(z.groupby(["line_days", "back"]).size().between(55, 56).all())
        self.assertEqual(len(z.groupby(["line_days", "back"])), 9)
        pd.testing.assert_frame_equal(z, q.settings())


class IndexTest(unittest.TestCase):
    def test_the_line_rises_when_the_index_is_higher_than_a_year_ago(self):
        x = walk()
        up = q.rising(x, 240, 1)
        np.testing.assert_array_equal(up.to_numpy()[240:], x.to_numpy()[240:] > x.to_numpy()[:-240])
        self.assertFalse(up.iloc[:240].any())
        five = q.rising(x, 220, 5)
        for i in (300, 700, 1499):
            self.assertEqual(five.iloc[i], x.iloc[i - 219:i + 1].mean() > x.iloc[i - 224:i - 4].mean())

    def test_outcomes_do_not_look_at_the_day_itself(self):
        x = pd.Series([100., 95, 89, 120, 130, 131], pd.bdate_range("2020-01-01", periods=6))
        later, fell = q.outcomes(x, days=3, fall=.10)
        np.testing.assert_allclose(later.iloc[:3], [20, 100 * (130 / 95 - 1), 100 * (131 / 89 - 1)])
        self.assertEqual(fell.iloc[:3].tolist(), [1, 0, 0])                 # 89 is 11% below 100, but not 10% below 95
        self.assertTrue(later.iloc[3:].isna().all() and fell.iloc[3:].isna().all())

    def test_turned_axes_one_by_one(self):
        rng = np.random.default_rng(4)
        n = 700
        v, below, up = rng.normal(size=n), rng.random(n) < .4, np.repeat(rng.random(70) < .6, 10)
        got = q.turned(v, below, up, apart=240)
        want = [q.gap(v, below, np.roll(up, s)) for s in range(240, n - 239)]
        turned = [q.gap(v, below, np.roll(up, -s)) for s in range(240, n - 239)]
        self.assertTrue(np.allclose(got, want) or np.allclose(got, turned))
        np.testing.assert_allclose(sorted(got), sorted(audit.shifted_gaps(v, below, up)), atol=1e-9)

    def test_a_true_claim_is_seen_and_a_false_one_is_not(self):
        n = 6000
        rng, state = np.random.default_rng(8), np.repeat(np.random.default_rng(9).random(60) < .5, 100)
        below = rng.random(n) < .5
        for effect, answer in ((3., "說對了"), (-3., "說反了")):
            v = rng.normal(size=n) + effect * state
            self.assertEqual(q.judged(q.gap(v, below, state), q.turned(v, below, state))[1], answer)
        v = np.repeat(rng.normal(size=60), 100)
        self.assertEqual(q.judged(0., np.array([-1., 1.]))[1], "看不出來")
        self.assertIn(q.judged(q.gap(v, below, state), q.turned(v, below, state))[1], ("看不出來", "說對了", "說反了"))

    def test_episodes(self):
        x = walk(900, 5)
        e = q.episodes(x)
        below, up = x < x.rolling(60).mean(), q.rising(x, 240, 1)
        self.assertGreater(len(e), 1)
        for r in e.itertuples():
            i = x.index.get_loc(r.day)
            self.assertTrue(below.iloc[i] and up.iloc[i])
            self.assertFalse((below & up).iloc[i - 20:i].any())


class MarketTest(unittest.TestCase):
    def market(self):
        flags = np.array([[a, b, u] for a in (0, 1) for b in (0, 1) for u in (0, 1) if not (a and b)], bool)
        return SimpleNamespace(above=flags[:, 0].copy(), bear=flags[:, 1].copy()), flags[:, 2]

    def test_what_the_line_changes(self):
        m, up = self.market()                                              # season line, both below, annual line: 000 001 010 011 100 101
        want = dict(both=([0, 1, 0, 1, 1, 1], [0, 0, 1, 0, 0, 0]), buy=([0, 1, 0, 0, 1, 1], [0, 0, 1, 1, 0, 0]), hold=([0, 0, 0, 0, 1, 1], [0, 0, 1, 0, 0, 0]),
                    both_blind=([1] * 6, [0] * 6), buy_blind=([1, 1, 0, 0, 1, 1], [0, 0, 1, 1, 0, 0]), hold_blind=([0, 0, 0, 0, 1, 1], [0] * 6))
        for way, (above, bear) in want.items():
            z = q.seen_as(m, way, up)
            self.assertEqual((z.above.astype(int).tolist(), z.bear.astype(int).tolist()), (above, bear), way)
        self.assertEqual((m.above.sum(), m.bear.sum()), (2, 2))            # the market itself is left alone

    def test_the_check_changes_the_same_days(self):
        m, up = self.market()
        days = list(pd.bdate_range("2020-01-01", periods=6))
        for way in (*q.RULES, *(f"{r}_blind" for r in q.RULES)):
            mine, z = audit.changed(SimpleNamespace(days=days, above=m.above.copy(), weak=m.bear.copy()), way, dict(zip(days, up))), q.seen_as(m, way, up)
            np.testing.assert_array_equal(mine.above, z.above)
            np.testing.assert_array_equal(mine.weak, z.bear)

    def test_no_day_is_seen_too_early(self):
        """Changing the last closes must not change the annual line before."""
        x = walk()
        y = x.copy()
        y.iloc[-50:] *= .5
        for line in q.LINES:
            for back in q.BACKS:
                np.testing.assert_array_equal(q.rising(x, line, back).iloc[:-50], q.rising(y, line, back).iloc[:-50])


class EngineTest(Both):
    def test_side_by_side_gives_the_accounts_one_by_one(self):
        """Every version of the market must give exactly what the old engine gives for it alone."""
        r61, seen = q.r61, 0
        for who in ("Q", "E2"):
            xs = [r61.NOW | dict(hold=40, slots=slots, stop=stop, trail=trail) for slots, stop, trail in ((3, 10, 10), (6, 20, 15))]
            zs = [r61.market(who, q.FULL, x, "wed") for x in xs]
            lots = q.shared_lots(zs, 20)
            up = np.random.default_rng(6).random(len(zs[0].days)) < .5
            for x, z in zip(xs, zs):
                ms = [q.seen_as(z, way, up) for way in q.ways(who)]
                equity, bought = q.side_by_side(ms, x, lots, 20)
                for g, m in enumerate(ms):
                    old = q.r52.accounts(m, q.ALL, 20, slots=x["slots"], hold=x["hold"], loss=x["stop"] / 100, fall=x["trail"] / 100, numbers=q.r62.lots)
                    np.testing.assert_array_equal(equity[g], old[0])
                    np.testing.assert_array_equal(bought[g], old[1])
                    seen += int(old[1].sum())
        self.assertGreater(seen, 100)


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 14

    def saved(self, name, *keys):
        with open(q.OUT / f"{name}.csv", encoding="utf-8-sig", newline="") as file:
            return {tuple(r[k] for k in keys) if len(keys) > 1 else r[keys[0]]: r for r in csv.DictReader(file)}

    def test_report_numbers_match_csv(self):
        text, sign = self.text(), lambda v: f"{float(v):+.1f}".replace("-", "−")
        against, gates = self.saved("against", "way", "base", "who", "segment"), self.saved("gates", "rule", "who", "gate")
        for rule in q.RULES:
            for who, title in h.WHO_NAME.items():
                r = against[rule, "now", who, "2017-26"]
                self.assertRegex(text, rf"\| {title}，{q.WAYS[rule]} \|[^\n]*{sign(r['cagr'])} 點 \| {sign(r['mdd'])} 點 \| {float(r['better']):.0f}% \|".replace("+", r"\+"))
            for who in ("Q", "E2"):
                many = sum(v["passed"] == "True" for k, v in gates.items() if k[:2] == (rule, who))
                self.assertIn(f"{many}／6", text)
        e = pd.read_csv(q.OUT / "episodes.csv", encoding="utf-8-sig")
        done = e[e.after_60.notna()]
        self.assertIn(f"{int((done.after_60 > 0).sum())} 次漲", text)
        self.assertIn(f"{len(done)} 次", text)


if __name__ == "__main__":
    unittest.main()
