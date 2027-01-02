import research  # noqa: F401
import hashlib
import unittest
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round126 as q
import research_lin_round126_accounts as w


class SignalTest(unittest.TestCase):
    def index(self, T=300):
        days = pd.bdate_range("2020-01-01", periods=T)
        x = pd.DataFrame(dict(open=100., high=101., low=99., close=100.5, net=-1000. + 10 * (np.arange(T) % 2)), days)
        return x.assign(top=101., today=0.)

    def test_record(self):
        x = self.index()
        x.loc[x.index[250], "net"], x.loc[x.index[260], "net"], x.loc[x.index[100], "net"] = -1500, -1500, -9999
        got = np.flatnonzero(q.signals(x).record)
        self.assertEqual(got.tolist(), [])                                       # -9999 is still among the 240 days before
        x.loc[x.index[100], "net"] = -1000
        self.assertEqual(np.flatnonzero(q.signals(x).record).tolist(), [250])    # equal to a former record is not a new one
        self.assertFalse(q.signals(x.assign(net=x.net + 5000)).record.any())      # fewer contracts long is no short record

    def test_warning_needs_four_days(self):
        x = self.index()
        x.loc[x.index[200:204], "net"] = [-1100, -1200, -1300, -1400]
        x.loc[x.index[[202, 203]], "close"] = 99.5
        self.assertEqual(np.flatnonzero(q.signals(x).warning).tolist(), [203])
        self.assertFalse(q.signals(x.assign(top=103.)).warning.any())             # more than 3% below the highest price

    def test_covered(self):
        x = self.index()
        x.loc[x.index[280], ["close", "today", "net"]] = [98., -2.5, -500]
        x.loc[x.index[285], ["close", "today", "net"]] = [98., -.9, 0]            # not a large fall
        self.assertEqual(np.flatnonzero(q.signals(x).covered).tolist(), [280])

    def test_verdicts(self):
        self.assertEqual([q.judged("record", *v) for v in ((.99, .01), (.01, .99), (.5, .5))], ["說反了", "沒有被推翻", "沒有被推翻"])
        self.assertEqual([q.judged("warning", *v) for v in ((.99, .01), (.01, .99), (.5, .5))], ["說對了", "說反了", "看不出來"])
        self.assertEqual([q.judged("covered", *v) for v in ((.99, .01), (.01, .99), (.5, .5))], ["說反了", "說對了", "看不出來"])

    def test_his_numbers(self):
        got = q.checks(q.market())
        self.assertTrue((got.value == got.wanted).all())


class RuleTest(unittest.TestCase):
    def test_moved_keeps_the_number_of_days(self):
        years = np.repeat([2020, 2021], 50)
        flags = np.zeros(100, bool)
        flags[[3, 4, 5, 70]] = True
        got = w.moved(flags, years, 9)
        self.assertEqual((got[:50].sum(), got[50:].sum()), (3, 1))
        self.assertTrue((got == w.moved(flags, years, 9)).all() and (got != flags).any())

    def test_versions(self):
        x = q.market()
        days = x.index[-400:]
        T, yes = len(days), np.ones((len(days), 3), bool)
        z = SimpleNamespace(days=days, t=np.arange(T), t0=0, above=np.ones(T, bool), bear=np.zeros(T, bool), breakout=yes, revenue=yes, pattern=yes)
        ms, n = w.versions(z, 10, 5)
        on = w.alarms(days, 10)
        record = np.flatnonzero(q.signals(x).record.to_numpy()[-400:])
        want = np.zeros(T, bool)
        for i in np.r_[record, np.flatnonzero(q.signals(x).record.to_numpy()[-409:-400]) - 9]:
            want[max(i, 0):i + 10] = True
        self.assertTrue((on == want).all() and on.any())
        self.assertTrue((ms["alarm"].above == ~on).all() and (ms["alarm"].bear == on).all())
        self.assertTrue((ms["pause"].above == ~on).all() and not ms["pause"].bear.any() and z.above.all())
        self.assertEqual(n, dict(evenings=T, fewer=int(on.sum()), sell_days=0, more_sell_days=int(on.sum())))

    def test_lengths(self):
        z = w.settings()
        self.assertEqual(z.length.value_counts().sort_index().tolist(), [167, 167, 166])


class DesignTest(unittest.TestCase):
    def test_designs_are_the_committed_ones(self):
        for name, seal in (("design", "8f18b8fdf42cc70b37a3ef70eaaa9546775522ede4d796c18376e7b6ccca1f65"), ("design_accounts", "83c0644e950ee7aacbc73b2e9aa6fae4ddc96993aabf75cf9acf9962f07c41db")):
            text = (q.OUT / f"{name}.md").read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(hashlib.sha256(text).hexdigest(), seal)


class SavedResultsTest(unittest.TestCase):
    def test_record_details_use_all_twenty_events(self):
        detail = q.read("record_details", parse_dates=["day"])
        pd.testing.assert_frame_equal(detail, q.record_details(q.market()), atol=1e-7, rtol=1e-10)
        row = q.read("claims").set_index("claim").loc["record"]
        self.assertEqual(len(detail), row.times)
        self.assertAlmostEqual(detail.observed.mean(), row["mean"], places=7)
        self.assertAlmostEqual(detail.usual.mean(), row.usual, places=7)
        self.assertTrue((detail.observations >= 10).all())
        self.assertTrue(detail.day.is_unique)
        np.testing.assert_allclose(detail.gap, detail.observed - detail.usual, atol=2e-8)
        self.assertEqual(set(detail.nsmallest(2, "observed").day.dt.strftime("%Y-%m-%d")), {"2026-07-01", "2026-10-15"})

    def test_full_matrix_and_gates(self):
        d = q.read("results")
        self.assertEqual(len(d), 30000)
        self.assertFalse(d.duplicated(["who", "n", "way", "segment"]).any())
        self.assertEqual(set(d.way), set(w.WAYS))
        self.assertTrue((d.groupby(["who", "segment", "way"]).n.nunique() == 500).all())
        self.assertEqual(len(d.groupby(["who", "segment", "way"])), 60)
        self.assertTrue((d.groupby("n").length.nunique() == 1).all())
        self.assertEqual(d.drop_duplicates("n").length.value_counts().sort_index().tolist(), [167, 167, 166])
        same = q.read("same_as_before")
        self.assertEqual(same.runs.sum(), 6000)
        self.assertTrue((same[["cagr", "mdd", "entries"]] == 0).all().all())
        g = q.read("gates")
        self.assertEqual(len(g), 24)
        pd.testing.assert_frame_equal(g, w.gates(d, q.read("years")), atol=1e-6)
        audit = q.read("audit")
        self.assertGreater(len(audit), 2000)
        self.assertTrue(audit.same.all())

    def test_excluding_last_year(self):
        y = q.read("years")
        by_year = q.read("by_year").set_index(["who", "year"])
        for who in w.WHO:
            earlier = y[(y.who == who) & (y.year < 2026)]
            self.assertEqual(len(earlier), 14)
            for rule in w.RULES:
                self.assertAlmostEqual(by_year.loc[(who, "不含 2026"), rule], (earlier[rule] - earlier.now).mean(), places=7)

    def test_report(self):
        import re
        import tempfile
        from pathlib import Path
        import research_lin_round126_html as page
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "round126"
            page.render(target)
            for ext in (".html", ".md"):
                saved = page.REPORT.with_suffix(ext).read_text(encoding="utf8")
                self.assertEqual(saved, target.with_suffix(ext).read_text(encoding="utf8"))
                self.assertNotIn("nan%", saved)
            links = re.findall(r"\]\(([^)]+)\)", saved)
            self.assertEqual(len(links), 19)
            for link in links:
                self.assertTrue((page.REPORT.parent / link).is_file(), link)
            self.assertEqual(target.with_suffix(".html").read_text(encoding="utf8").count('class="year"'), 20)


if __name__ == "__main__":
    unittest.main()
