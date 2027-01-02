import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from app.services.lin import lin_familiar_watchlist as fam
from app.services.lin import lin_forward_board as fb
from app.services.lin import lin_new_watchlist as nw
from app.services.lin import lin_screener as sc
from app.services.lin import lin_weekly_warmup as ww
from test_lin_new_watchlist import _make_bars_fixture


class ScreenerExtrasTests(unittest.TestCase):
    def setUp(self):
        nw._load_full_market.cache_clear()
        fam._cached_sales_metrics.cache_clear()
        fb._cached_board.cache_clear()

    def test_familiar_and_new_watchlists_form_disjoint_partition_without_lookahead(self):
        dates = pd.bdate_range("2026-09-01", periods=80)
        as_of = dates[69]
        names_map = {
            "3596": "智易", "6285": "啟碁", "5388": "中磊",
            "3704": "合勤控", "2485": "兆赫", "6446": "藥華藥", "9999": "冷門股",
        }
        # 25 shows before/on as_of: 5388 in 3 recent shows, 3704 only in older show (>20 shows ago),
        # 6285 via disclosed slip on as_of, 3596 only titled AFTER as_of.
        shows = [(dates[10], ("3704",))]
        for idx in range(40, 62):
            codes = ("5388",) if idx in (58, 60, 61) else ("2330",)
            shows.append((dates[idx], codes))
        shows.append((dates[72], ("3596",)))  # future title -> must NOT appear on as_of
        slips = [(as_of, "6285"), (dates[73], "6446")]

        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(nw, "_cached_names", return_value=names_map), \
             patch.object(nw, "_cached_history", return_value=(shows, slips)):
            folder = Path(tmp)
            _make_bars_fixture(folder, dates)

            unseen = nw.scan_new_stocks(as_of, folder)
            familiar = fam.scan_familiar_stocks(as_of, folder)

            # 6 ready stocks partitioned into 3 seen (5388, 3704, 6285) + 3 unseen (3596, 2485, 6446)
            self.assertEqual(unseen["ready_count"], 6)
            self.assertEqual(familiar["seen_ready_count"] + unseen["unseen_count"], unseen["ready_count"])

            seen_ids = {r["stock"] for r in familiar["methods"][1]["rows"]}
            unseen_ids = {r["stock"] for r in unseen["methods"][0]["rows"]}
            self.assertEqual(seen_ids, {"5388", "3704", "6285"})
            self.assertEqual(unseen_ids, {"3596", "2485", "6446"})
            self.assertTrue(seen_ids.isdisjoint(unseen_ids))

            # Pocket (last 20 shows) includes 5388 (named 3 times) and excludes 3704 (named >20 shows ago) & 6285 (slip only)
            pocket_rows = familiar["methods"][0]["rows"]
            self.assertEqual([r["stock"] for r in pocket_rows], ["5388"])
            self.assertEqual(pocket_rows[0]["named20"], 3)
            json.dumps(familiar, allow_nan=False)

    def test_weekly_warmup_handles_midweek_and_thursday_candidates(self):
        # 90 business days ending on Thursday 2026-12-17
        dates = pd.bdate_range(end="2026-12-17", periods=90)
        cols = ["A_ABOVE", "B_NEAR", "C_FAR"]
        base_c = pd.DataFrame(100.0, index=dates, columns=cols)
        base_h = pd.DataFrame(102.0, index=dates, columns=cols)  # 12w high = 102.0
        base_l = pd.DataFrame(98.0, index=dates, columns=cols)
        base_o = pd.DataFrame(99.5, index=dates, columns=cols)
        base_amt = pd.DataFrame(50_000_000.0, index=dates, columns=cols)
        base_vol = pd.DataFrame(1_000_000.0, index=dates, columns=cols)

        # Current week (Mon 12/14 .. Thu 12/17):
        # A_ABOVE closes at 105 (> 102, red week); B_NEAR closes at 100 (-1.96% below 102, > MA50 ~100? boost slightly so > MA50)
        base_c.iloc[:85] = 95.0
        base_o.iloc[:85] = 94.5
        base_l.iloc[:85] = 93.0
        base_h.iloc[:85] = 102.0

        for d in dates[-4:]:
            base_o.loc[d] = [100.0, 98.5, 88.0]
            base_c.loc[d] = [105.0, 100.0, 89.0]  # C_FAR is below MA50 & -12.7% from 102
            base_h.loc[d] = [105.5, 100.5, 89.5]
            base_l.loc[d] = [99.5, 98.0, 87.5]

        b = pd.concat(dict(o=base_o, h=base_h, l=base_l, c=base_c, amt=base_amt, vol=base_vol), axis=1)
        s = dict(
            y=np.full((90, 3), 25.0),
            y3=np.full((90, 3), 40.0),
            f_net=np.full((90, 3), 100.0),
            sector=np.array(["半導體業", "通信網路業", "光電業"]),
            name=np.array(["暫過股", "接近股", "太遠股"]),
        )
        tw = pd.Series(np.linspace(20000.0, 22000.0, 90), index=dates)

        with tempfile.TemporaryDirectory() as tmp:
            # Wednesday 2026-12-16 (index -2): both A_ABOVE (stage='above') and B_NEAR (stage='near') appear!
            b_wed = b.iloc[:-1]
            s_wed = {k: v[:-1] if isinstance(v, np.ndarray) and v.ndim == 2 else v for k, v in s.items()}
            wed = ww.scan_weekly_warmup(b_wed, s_wed, tw.iloc[:-1], Path(tmp))
            self.assertFalse(wed["is_thursday"])
            self.assertEqual(wed["above_count"], 1)
            self.assertEqual(wed["near_count"], 1)
            self.assertEqual([(r["stock"], r["stage"]) for r in wed["rows"]], [("A_ABOVE", "above"), ("B_NEAR", "near")])

            # Thursday 2026-12-17: A_ABOVE is now an official Thursday breakout, so warmup only keeps B_NEAR!
            thu = ww.scan_weekly_warmup(b, s, tw, Path(tmp))
            self.assertTrue(thu["is_thursday"])
            self.assertEqual([(r["stock"], r["stage"]) for r in thu["rows"]], [("B_NEAR", "near")])

    def test_forward_board_handles_empty_and_populated_ledgers(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            empty = fb.report(out)
            self.assertIsNone(empty["as_of"])
            self.assertEqual(empty["dual_rows"], [])
            self.assertFalse(empty["q_tracking"]["started"])

            pd.DataFrame([
                dict(signal_day="2026-12-24", recorded_at="2026-12-24T21:30:00+08:00", genuine=True, tw=38040.0, tw_above60=False),
            ]).to_csv(out / "market_log.csv", index=False)
            pd.DataFrame([
                dict(
                    signal_day="2026-12-17", genuine=True, engine="E2", stock="3029", name="零壹", sector="資訊服務業",
                    action="buy", reason="", status="closed", buy=150.0, exit_reason="trail_exit",
                    net=18.5, held="", mark="", entry_day="2026-12-18", exit_day="2026-12-24", as_of="2026-12-24",
                ),
            ]).to_csv(out / "forward_eval.csv", index=False)
            pd.DataFrame([
                dict(signal_day="2026-12-24", genuine=True, tw_above60=True, breakouts=10, sales_ok=6, qualified=2),
            ]).to_csv(out / "q_weeks.csv", index=False)
            pd.DataFrame([
                dict(
                    signal_day="2026-12-24", stock="2383", name="台光電", tier=2, action="buy", genuine=True,
                    status="held", entry_day="2026-12-25", hit30_day="2026-12-30",
                    base_status="closed", base_exit_day="2026-12-31", base_net=22.0,
                    wide_status="closed", wide_exit_day="2027-01-05", wide_net=28.5, as_of="2027-01-05",
                ),
            ]).to_csv(out / "q_eval.csv", index=False)
            (out / "q_latest.md").write_text(
                "| 帳戶 | 進場筆數 | 累積報酬 | 九成落在 | 最大回檔 |\n"
                "|---|---:|---:|---|---:|\n"
                "| 研究基準・15% 停利 | 5 | +12.4% | +9.0% 至 +15.1% | -4.2% |\n"
                "| 0050 含息 | — | +6.1% | — | -5.0% |\n",
                encoding="utf-8",
            )
            fb._cached_board.cache_clear()
            populated = fb.report(out)
            self.assertEqual(populated["as_of"], "2027-01-05")
            self.assertEqual(len(populated["dual_summary"]), 1)
            self.assertEqual(populated["dual_summary"][0]["win_rate_pct"], 100.0)
            self.assertTrue(populated["q_tracking"]["started"])
            self.assertEqual(populated["q_tracking"]["closed_both_count"], 1)
            self.assertEqual(populated["q_tracking"]["hit30_count"], 1)
            self.assertEqual(populated["q_tracking"]["wide_gap_pts"], 6.5)
            self.assertEqual(len(populated["q_tracking"]["accounts"]), 2)
            json.dumps(populated, allow_nan=False)

    def test_screener_isolates_errors_in_all_three_auxiliary_sections(self):
        dates = pd.bdate_range(end="2026-12-17", periods=120)
        b = pd.concat({k: pd.DataFrame(100.0, index=dates, columns=["2330"]) for k in ("o", "h", "l", "c", "amt", "vol")}, axis=1)
        s = dict(y=np.zeros((120, 1)), y3=np.zeros((120, 1)), m_bal=np.ones((120, 1)), sector=np.array(["半導體業"]), name=np.array(["台積電"]))
        tw = pd.Series(np.linspace(100.0, 200.0, 120), index=dates)
        official = [dict(engine="E2", stock="2330", action="buy", reason="", yoy3=30.0, growth=True, seed=True)]

        with patch.object(sc.fw.data, "load", return_value=(b, s)), \
             patch.object(sc.fw.rg, "load_twse", return_value=tw), \
             patch.object(sc.fw, "engine1_rows", return_value=[]), \
             patch.object(sc.fw, "engine2_rows", return_value=official), \
             patch.object(sc.fq, "sales_history", return_value=None), \
             patch.object(sc.fq, "week_list", return_value=([], dict(foreign3_unknown=0))), \
             patch.object(sc.nw, "scan_new_stocks", side_effect=ValueError("bad new")), \
             patch.object(sc.fam, "scan_familiar_stocks", side_effect=KeyError("bad fam")), \
             patch.object(sc.ww, "scan_weekly_warmup", side_effect=RuntimeError("bad ww")):
            res = sc.scan("2026-12-17")

        self.assertEqual([r["stock"] for r in res["rows"]], ["2330"])
        self.assertIsNone(res["new_watchlist"])
        self.assertIsNone(res["familiar_watchlist"])
        self.assertIsNone(res["weekly_warmup"])
        for msg in (
            "獨立新股觀察名單這次算不出來（ValueError），原策略不受影響",
            "熟股口袋觀察名單這次算不出來（KeyError），原策略不受影響",
            "週間突破預熱名單這次算不出來（RuntimeError），原策略不受影響",
        ):
            self.assertIn(msg, res["warnings"])


if __name__ == "__main__":
    unittest.main()
