"""Deterministic checks on rounds 111-120 outputs, point-in-time signals, and observation costs."""
import research  # noqa: F401
import csv
from pathlib import Path
import re
import unittest

import numpy as np

from research_lin_round113 import positions
from research_lin_round115 import peak_counts
from research_lin_round116 import percentiles, order_fresh_day, pick_with_fresh
from research_lin_round119 import rolling_union, matched_length_top
from research_lin_round120 import leave_one_quarter_out

RESEARCH = Path(__file__).resolve().parents[1] / "research"


def read(n, file):
    path = RESEARCH / f"lin_round{n}" / (file + ".csv")
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


class WatchStudyTest(unittest.TestCase):
    def test_round111_distance_bands_and_boost_ceiling(self):
        events = read(111, "events")
        self.assertEqual(len(events), 102)
        for r in events:
            hit = int(r["hit"])
            boosted = int(r["boosted"])
            self.assertGreaterEqual(boosted, hit)
            if r["position"] == "":
                self.assertEqual(r["band"], "pool")
                self.assertEqual(hit, 0)
            else:
                gap = int(r["position"]) - int(r["seats"])
                self.assertEqual(int(r["gap"]), gap)
                expected = (
                    "hit" if gap <= 0 else
                    "near" if gap <= 2 else
                    "middle" if gap <= 5 else
                    "far" if gap <= 10 else
                    "deep"
                )
                self.assertEqual(r["band"], expected)
                self.assertEqual(hit, int(gap <= 0))
        summary = {r["group"]: r for r in read(111, "summary")}
        all_row = summary["全部"]
        self.assertEqual(
            [int(all_row[k]) for k in ("n", "hit", "near", "middle", "far", "deep", "pool", "boosted")],
            [102, 50, 2, 11, 8, 30, 1, 67],
        )
        self.assertEqual(int(summary["從沒標過"]["deep"]), 25)
        self.assertEqual(int(summary["從沒標過"]["boosted"]), 8)

    def test_round112_disjoint_merge_preserves_106_and_107(self):
        r106 = read(106, "events")
        r107 = read(107, "events")
        r112 = read(112, "events")
        for a, b, c in zip(r106, r107, r112, strict=True):
            f6, f7, f12 = int(a["fired"]), int(b["fired"]), int(c["fired"])
            self.assertFalse(f6 and f7)
            self.assertEqual(f12, int(bool(f6 or f7)))
            if c["group"] == "近期標過":
                self.assertEqual(c["hit"], c["fixed"])
            elif c["group"] == "較早標過":
                self.assertEqual(c["hit"], a["hit"])
            else:
                self.assertEqual(c["hit"], b["hit"])
        total = read(112, "summary")[0]
        self.assertEqual((int(total["hits"]), int(total["added"]), int(total["lost"])), (53, 3, 0))

    def test_round113_title_positions(self):
        pos = positions([[0, 1, 2], [0, 1, 2, 3], [4, 0, 1, 2, 3]], 5)
        self.assertEqual(pos[0].tolist(), [0, 0, 0, 0, 0])
        self.assertEqual(pos[1].tolist(), [0, 0, 0, 0, 0])
        self.assertEqual(pos[2].tolist(), [1, 1, 3, 3, 0])
        self.assertEqual(pos[3].tolist(), [1, 2, 3, 3, 1])
        self.assertEqual(len(read(113, "signals")), 298)
        for row in read(113, "opportunities"):
            self.assertAlmostEqual(
                float(row["per10000"]),
                round(10000 * int(row["eligible_buys"]) / int(row["opportunities"]), 2),
            )

    def test_round115_expanding_peak_has_no_lookahead(self):
        shows = [[0]] * 5 + [[1]] * 20 + [[0]] * 6
        w_early, p_early = peak_counts(shows[:10], 2)
        w_full, p_full = peak_counts(shows, 2)
        np.testing.assert_array_equal(w_early, w_full[: len(w_early)])
        np.testing.assert_array_equal(p_early, p_full[: len(p_early)])
        self.assertTrue((np.diff(p_full, axis=0) >= 0).all())
        self.assertEqual(int(w_full[-1, 0]), 6)
        self.assertEqual(int(p_full[-1, 1]), 20)
        signals = read(115, "signals")
        self.assertEqual(len(signals), 24)
        for r in signals:
            if int(r["fired"]):
                self.assertGreaterEqual(int(r["peak"]), 5)

    def test_round116_and_117_percentiles_tiebreak_and_dedup_refill(self):
        vals = np.array([[10.0, 20.0, 30.0, np.nan, 999.0]])
        mask = np.array([[True, True, True, True, False]])
        pct = percentiles(vals, mask)
        np.testing.assert_allclose(pct[0, :4], [0.0, 50.0, 100.0, 50.0])
        self.assertTrue(np.isnan(pct[0, 4]))

        # Tie-break: higher mean_pct first, then higher amount, then ascending stock code.
        ordered = order_fresh_day(
            mean_pct=np.array([80.0, 80.0, 80.0, 90.0]),
            amount=np.array([100.0, 200.0, 200.0, 50.0]),
            fresh_mask=np.array([True, True, True, True]),
            ids=np.array(["2330", "3008", "1101", "2454"]),
        )
        self.assertEqual(ordered.tolist(), [3, 2, 1, 0])

        # Round 117 deduplication and shortfall refill up to 20 seats.
        ranks = np.arange(1, 26, dtype=np.int16)
        kinds = np.array([0] * 11 + [1] * 4 + [2] * 10)  # recent has only 11 (<12), triggers 1 refill seat
        fresh_ix = np.flatnonzero(kinds == 2)
        alt_order = np.r_[fresh_ix[0], fresh_ix[1], fresh_ix[5], fresh_ix[6], fresh_ix[2:5], fresh_ix[7:]]
        picked = pick_with_fresh(ranks, kinds, alt_order, base_fresh=2, alt_fresh=2)
        self.assertEqual(len(picked), 20)
        self.assertEqual(len(set(picked)), 20)
        # Base fresh took fresh_ix[0], fresh_ix[1]; dedup alt_fresh must take fresh_ix[5], fresh_ix[6];
        # recent shortfall of 1 seat refills with next best unpicked by original rank (fresh_ix[2]).
        for expected_j in (fresh_ix[0], fresh_ix[1], fresh_ix[5], fresh_ix[6], fresh_ix[2]):
            self.assertIn(int(expected_j), set(picked.tolist()))
        self.assertEqual(len(read(116, "signals")), 33)

    def test_daily_and_slips_112_to_118(self):
        for n in range(112, 119):
            daily = read(n, "daily")
            lookup = {r["day"]: r["stocks"].split() for r in daily}
            self.assertEqual(len(lookup), 298)
            for r in daily:
                self.assertLess(r["evening"], r["day"])
                self.assertEqual(len(set(lookup[r["day"]])), 20)
                counts = tuple(int(r[k]) for k in ("recent", "older", "fresh"))
                self.assertEqual(sum(counts), 20)
                if n == 118:
                    self.assertEqual(r["quota"], "8/3/3")
                    self.assertGreaterEqual(counts[0], 8)
                    self.assertGreaterEqual(counts[1], 3)
                    self.assertGreaterEqual(counts[2], 3)
                else:
                    self.assertEqual(r["quota"], "12/4/4")
                    self.assertEqual(counts, (12, 4, 4))
            events = read(n, "events")
            self.assertEqual(len(events), 102)
            for r in events:
                self.assertEqual(r["stock"] in lookup[r["day"]], r["hit"] == "1")
            for s in read(n, "summary") + read(n, "quarters"):
                g = [r for r in events if s["group"] in ("全部", r["group"], r["quarter"])]
                self.assertEqual(int(s["hits"]), sum(int(r["hit"]) for r in g))
                self.assertEqual(int(s["hits"]) - int(s["fixed"]), int(s["added"]) - int(s["lost"]))
        seat_means = sum(float(r["mean_seats"]) for r in read(118, "signals"))
        self.assertAlmostEqual(seat_means, 20.0, places=2)

    def test_round119_five_evening_union_and_matched_length(self):
        mask = np.array([
            [True, False, False],
            [False, True, False],
            [False, False, True],
        ])
        u2 = rolling_union(mask, np.array([0, 1, 2]), window=2)
        self.assertEqual(u2.tolist(), [[False, False, False], [True, True, False], [False, True, True]])
        rank = np.array([[1, 2, 3], [3, 1, 2]])
        top = matched_length_top(rank, np.array([2, 1]), np.array([0, 1]))
        self.assertEqual(top.tolist(), [[True, True, False], [False, True, False]])

        daily = read(119, "daily")
        self.assertEqual(len(daily), 294)
        for r in daily:
            k = int(r["fixed5_stocks"])
            self.assertTrue(20 <= k <= 100)
            self.assertEqual(k, int(r["orig_matched_stocks"]))

        events = read(119, "events")
        self.assertEqual(len(events), 101)
        self.assertNotIn(("2025-10-02", "3450"), {(r["day"], r["stock"]) for r in events})
        for r in events:
            self.assertGreaterEqual(int(r["fixed5"]), int(r["fixed1"]))
            self.assertGreaterEqual(int(r["orig5"]), int(r["orig1"]))
            self.assertGreaterEqual(int(r["r112_5"]), int(r["r112_1"]))
            self.assertGreaterEqual(int(r["orig_matched"]), int(r["orig1"]))

        summary = {r["key"]: r for r in read(119, "summary")}
        self.assertEqual(summary["fixed5"]["stock_evenings"], summary["orig_matched"]["stock_evenings"])
        self.assertEqual(int(summary["fixed5"]["stock_evenings"]), sum(int(r["fixed5_stocks"]) for r in daily))
        for key, s in summary.items():
            hits = sum(int(r[key]) for r in events)
            self.assertEqual(int(s["hits"]), hits)
            self.assertEqual(hits, int(s["recent"]) + int(s["older"]) + int(s["fresh"]))
            self.assertAlmostEqual(float(s["per10000"]), round(10000 * hits / int(s["stock_evenings"]), 2))

    def test_round120_selection_and_leave_one_quarter_out(self):
        events = read(120, "events")
        self.assertEqual(len(events), 102)
        self.assertEqual({x["selected"] for x in events}, {"第 112 輪"})
        late = [x for x in events if x["day"] > "2026-06-30"]
        self.assertEqual(len(late), 33)
        self.assertTrue(all(x["fixed"] == x["hit"] for x in late))
        self.assertEqual(sum(int(x["hit"]) for x in late), 24)

        quarters = read(120, "quarters")
        self.assertEqual(sum(int(q["n"]) for q in quarters), 102)
        self.assertEqual([int(q["vs_fixed"]) for q in quarters], [2, 0, 1, 0, 0])

        # When holding out Q1, training on Q2 has regression (0 < 1) -> falls back to 固定觀察榜;
        # when holding out Q2, training on Q1 beats fixed (2 > 1) with no regression -> selects 第 112 輪.
        ref = [
            dict(quarter="Q1", group="近期標過", fixed=1, original=1, hit=1),
            dict(quarter="Q2", group="較早標過", fixed=1, original=1, hit=1),
        ]
        bad = {112: [dict(ref[0], hit=2), dict(ref[1], hit=0)]}
        loqo = leave_one_quarter_out(bad, ref)
        self.assertEqual([x["selected"] for x in loqo], ["固定觀察榜", "第 112 輪"])

    def test_reports_and_links_exist(self):
        overview_html = (RESEARCH / "lin_overview_20261225.html").read_text(encoding="utf8")
        overview_md = (RESEARCH / "lin_overview_20261225.md").read_text(encoding="utf8").split("## 十、")[1]
        for n in range(111, 121):
            name = f"lin_round{n}_20261227"
            md = RESEARCH / f"{name}.md"
            html = RESEARCH / f"{name}.html"
            self.assertTrue(md.exists(), str(md))
            self.assertTrue(html.exists(), str(html))
            self.assertIn(f'href="{name}.html"', overview_html)
            html_text = html.read_text(encoding="utf8")
            self.assertIn("<table>", html_text)
            self.assertNotIn("nan", re.sub(r"<style>.*?</style>", "", html_text, flags=re.S).lower())
            for target in re.findall(r'href="([^"]+)"', html_text):
                self.assertTrue((RESEARCH / target).is_file(), f"round {n} html: missing {target}")
            links = re.findall(r"\]\(([^)]+)\)", md.read_text(encoding="utf8"))
            self.assertGreaterEqual(len(links), 3)
            for rel in links:
                self.assertTrue((RESEARCH / rel).exists(), f"round {n} md: missing {rel}")
        for n in range(112, 119):
            events = read(n, "events")
            early = sum(int(x["hit"]) for x in events if x["day"] <= "2026-06-30")
            late = sum(int(x["hit"]) for x in events if x["day"] > "2026-06-30")
            self.assertRegex(overview_md, rf"\|\[{n}，[^\]]+\]\({name[:9]}[^\)]+\)\|{early}\|{late}\|{early + late}\|".replace(name[:9], f"lin_round{n}_"))


if __name__ == "__main__":
    unittest.main()
