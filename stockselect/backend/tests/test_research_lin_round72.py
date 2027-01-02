import research  # noqa: F401
import csv
import hashlib
import unittest

import numpy as np
import pandas as pd

import research_lin_round72 as q
import research_lin_round72_audit as audit
import research_lin_round72_html as h
from test_research_lin_round53 import Report

SEAL = "7cd53543d92f53dbaf3fe4b5b7f7c18d01cffbc44b756a6d13e47cbe923baad4"


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(), SEAL)

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for phrase in ("近 5 個交易日外資賣超合計", "之前 240 個交易日最低的 5%", "連續第三天買超", "往前 20 個交易日內", "相差 1 個百分點以內；不到 10 天時，改用最接近的 10 天", "重複 10,000 次", "每句的門檻設 3%", "N 取 10、20、40", "1,000 個假世界", "至少 75% 變好"):
            self.assertIn(phrase, text)
        self.assertEqual((q.SUM, q.LAST, q.LOWEST, q.TURN, q.RECENT, q.CLOSE, q.FEWEST, q.DRAWS, q.SURE, q.LENGTHS, q.WORLDS, len(q.CLAIMS)), (5, 240, .05, 3, 20, 1, 10, 10000, .03, (10, 20, 40), 1000, 3))

    def test_settings(self):
        z, old = q.settings(), q.r62.settings()
        pd.testing.assert_frame_equal(z[old.columns], old)
        self.assertTrue(z.length.value_counts().between(166, 167).all() and set(z.length) == set(q.LENGTHS))


class SignalTest(unittest.TestCase):
    def made(self, net):
        n = len(net)
        return pd.DataFrame(dict(open=100., close=100., money=1000., net=np.array(net, float)), pd.bdate_range("2015-01-01", periods=n, name="date"))

    def test_the_data_agree(self):
        s = q.same_source()
        self.assertEqual((s.missing.sum(), s.differ.sum(), s.days.iloc[1]), (0, 0, 40))

    def test_selling_like_mad_and_turning(self):
        rng = np.random.default_rng(1)
        net = list(rng.normal(0, 10, 300)) + [-200.] * 3 + [5., 6, 7, 8, -1, 5, 6, 7]
        s = q.signals(self.made(net))
        self.assertTrue(s.mad.iloc[300:307].all())                          # five days that hold at least one of the big ones
        self.assertTrue(s.record.iloc[300] and not s.record.iloc[301:].any())
        self.assertEqual((np.flatnonzero(s.turn)[-2:]).tolist(), [305, 310])        # the third day in a row and not the fourth
        self.assertFalse(q.signals(self.made([1.] * 300 + [5., 6, 7])).turn.any())       # nobody had sold

    def test_same_days_as_the_check(self):
        s, (at, five, one) = q.signals(q.market()), audit.found()
        for name in q.CLAIMS:
            self.assertEqual(np.flatnonzero(s[name]).tolist(), at[name])
        np.testing.assert_allclose(s.share, five)
        np.testing.assert_allclose(s.one, one)


class ClaimTest(unittest.TestCase):
    def test_comparable_days(self):
        years, past = np.repeat([2001, 2002], 30), np.r_[np.linspace(-3, 3, 30), np.linspace(-30, 30, 30)]
        fine = np.ones(60, bool)
        fine[3] = False
        near, few = q.pool_of([0, 31], past, fine, years)
        self.assertEqual(near.tolist()[:4], [0, 1, 2, 4])
        self.assertTrue(len(few) == 10 and set(few) == set(range(30, 40)))      # nothing within a point: the ten closest
        self.assertTrue(all(abs(past[near] - past[0]) <= 3))

    def test_a_planted_difference_is_found(self):
        o = q.market()
        events, pools, v = q.asked(o, "mad")
        for more, want in ((4., "說對了"), (-4., "說反了"), (0., "看不出來")):
            x = np.random.default_rng(5).normal(0, 5, len(v))
            x[events] += more
            *_, above, below = q.against(events, pools, x, np.random.default_rng(6))
            self.assertEqual(q.judged(above, below), want)

    def test_every_event_is_compared_within_its_year(self):
        o = q.market()
        for name in q.CLAIMS:
            events, pools, v = q.asked(o, name)
            self.assertTrue(all((o.index[p].year == o.index[i].year).all() and i in p and len(p) >= 10 for i, p in zip(events, pools)))
            self.assertTrue(np.isfinite(v[events]).all() and (np.diff(events) > 20).all())


class MarkTest(unittest.TestCase):
    def test_days_behind(self):
        f = np.array([0, 1, 0, 0, 0, 0, 1, 1, 0, 0], bool)
        self.assertEqual(np.flatnonzero(q.after(f, 3)).tolist(), [1, 2, 3, 6, 7, 8, 9])
        self.assertEqual(np.flatnonzero(q.after(f, 1)).tolist(), [1, 6, 7])

    def test_moved_together(self):
        o = q.market()
        years, s = o.index.year.to_numpy(), q.signals(o)
        for name in q.RULES:
            f = s[name].to_numpy()
            for n in (0, 17, 499):
                m = q.moved(f, years, n)
                self.assertEqual(np.flatnonzero(m).tolist(), audit.pushed(audit.found()[0][name], n))
                self.assertEqual([m[years == y].sum() for y in np.unique(years)], [f[years == y].sum() for y in np.unique(years)])
                self.assertFalse((m == f).all())
            for length in q.LENGTHS:
                self.assertEqual({d for d, on in zip(o.index, q.after(f, length)) if on}, audit.marked(audit.found()[0][name], length))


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
            r = claims[k]
            row = next(x for x in text.splitlines() if x.startswith(f"| {name} |"))
            self.assertIn(f"| {r['up']}／{r['times']} | {sign(r['mean'])}% | {sign(r['usual'])}% |", row)
            self.assertIn(r["answer"], row)


if __name__ == "__main__":
    unittest.main()
