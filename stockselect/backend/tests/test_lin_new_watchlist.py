import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from app.services.lin import lin_new_watchlist as nw
from app.services.lin import lin_screener as sc


def _make_bars_fixture(folder: Path, dates: pd.DatetimeIndex) -> None:
    """Write synthetic `bars.csv` and `sector.csv` covering 6 stocks (5 tech + 1 biotech) across `dates`."""
    n = len(dates)
    specs = [
        # (stock_id, industry, base_price, slope_20d, jump_5d, amt, vol_last, high_boost)
        ("3596", "通信網路業", 100.0, 0.35, 0.16, 80_000_000.0, 2_200_000.0, 0.00),
        ("6285", "通信網路業", 120.0, 0.30, 0.12, 95_000_000.0, 1_800_000.0, 0.02),
        ("5388", "通信網路業", 90.0, 0.05, 0.01, 45_000_000.0, 1_100_000.0, 0.15),
        ("3704", "通信網路業", 50.0, 0.04, -0.02, 35_000_000.0, 1_000_000.0, 0.20),
        ("2485", "通信網路業", 30.0, -0.05, -0.04, 28_000_000.0, 900_000.0, 0.25),
        ("6446", "生技醫療業", 500.0, 0.40, 0.18, 120_000_000.0, 3_500_000.0, 0.00),
        ("9999", "其他業", 25.0, 0.50, 0.25, 5_000_000.0, 200_000.0, 0.00),  # 低於 2,000 萬均額門檻
    ]
    bar_rows = []
    sec_rows = []
    for sid, ind, base, g20, g5, amt, vol_last, h_boost in specs:
        sec_rows.append(dict(stock_id=sid, industry=ind))
        prices = np.full(n, base, dtype=float)
        # Gradual move in last 20 bars up to index 69, then huge future move after index 69
        for k in range(50, 70):
            frac = (k - 50) / 19.0
            prices[k] = base * (1.0 + g20 * frac)
        for k in range(65, 70):
            frac = (k - 64) / 5.0
            prices[k] = prices[64] * (1.0 + g5 * frac)
        # Future bars (indices 70..n-1): invert ordering completely to detect any lookahead leak
        for k in range(70, n):
            prices[k] = base * (0.3 if g20 > 0 else 5.0)

        for idx, d in enumerate(dates):
            c = round(float(prices[idx]), 4)
            hi = round(c * (1.0 + (h_boost if idx == 40 else 0.01)), 4)
            lo = round(c * 0.98, 4)
            op = round(c * 0.99, 4)
            vol = vol_last if idx == 69 else 1_000_000.0
            bar_rows.append(
                dict(
                    trade_date=d.strftime("%Y-%m-%d"),
                    stock_id=sid,
                    adj_open=op,
                    adj_high=hi,
                    adj_low=lo,
                    adj_close=c,
                    amount=amt,
                    volume=vol,
                )
            )
    pd.DataFrame(bar_rows).to_csv(folder / "bars.csv", index=False)
    pd.DataFrame(sec_rows).to_csv(folder / "sector.csv", index=False)


class NewWatchlistTests(unittest.TestCase):
    def setUp(self):
        nw._load_full_market.cache_clear()
        self.dates = pd.bdate_range("2026-09-01", periods=80)
        self.as_of = self.dates[69]  # 70th trading day (index 69 >= 60); indices 70..79 are future days

    def test_point_in_time_exclusion_and_no_future_price_lookahead(self):
        names_map = {
            "3596": "智易", "6285": "啟碁", "5388": "中磊",
            "3704": "合勤控", "2485": "兆赫", "6446": "藥華藥", "9999": "冷門股",
        }
        # 5388 titled BEFORE as_of -> excluded on as_of
        # 3596 titled AFTER as_of -> STILL unseen on as_of, excluded later
        # 6285 disclosed slip ON as_of -> excluded on as_of
        # 6446 disclosed slip AFTER as_of -> STILL unseen on as_of (non-tech stock included!)
        fake_history = (
            [(self.dates[60], ("5388",)), (self.dates[72], ("3596",))],
            [(self.as_of, "6285"), (self.dates[71], "6446")],
        )
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(nw, "_cached_names", return_value=names_map), \
             patch.object(nw, "_cached_history", return_value=fake_history):
            folder = Path(tmp)
            _make_bars_fixture(folder, self.dates)

            res = nw.scan_new_stocks(self.as_of, folder)
            self.assertEqual(res["as_of"], self.as_of.date().isoformat())
            # 6 stocks meet 20M turnover (9999 is 5M -> filtered out); 5388 & 6285 excluded on as_of -> 4 unseen
            self.assertEqual(res["ready_count"], 6)
            self.assertEqual(res["unseen_count"], 4)

            leader = next(m for m in res["methods"] if m["id"] == "leader")
            picked = [r["stock"] for r in leader["rows"]]
            self.assertEqual(set(picked), {"3596", "3704", "2485", "6446"})
            self.assertNotIn("5388", picked)
            self.assertNotIn("6285", picked)
            self.assertNotIn("9999", picked)
            # Strongest unseen stocks on as_of (6446 biotech & 3596 networking) rank ahead of weak 2485,
            # proving future bars (indices 70..79 where 2485 jumped 5x and 6446/3596 crashed) were NOT used!
            self.assertIn(picked[0], {"6446", "3596"})
            self.assertEqual(picked[-1], "2485")
            # Peer excess for communication stocks (5 ready peers in 通信網路業) is computed, biotech (<3 peers) is None
            by_id = {r["stock"]: r for r in leader["rows"]}
            self.assertIsNotNone(by_id["3596"]["peer5_pct"])
            self.assertGreater(by_id["3596"]["peer5_pct"], 0.0)
            self.assertIsNone(by_id["6446"]["peer5_pct"])
            self.assertEqual(by_id["6446"]["peer5_rank"], 50.0)

            # Three days later, 3596 (titled at 72) and 6446 (slip shown at 71) become seen and drop out
            later = nw.scan_new_stocks(self.dates[73], folder)
            later_ids = [r["stock"] for r in later["methods"][0]["rows"]]
            self.assertNotIn("3596", later_ids)
            self.assertNotIn("6446", later_ids)
            json.dumps(res, allow_nan=False)

    def test_screener_preserves_original_rankings_and_isolates_watchlist_failure(self):
        dates = pd.bdate_range(end="2026-12-17", periods=120)
        b = pd.concat(
            {k: pd.DataFrame(100.0, index=dates, columns=["2330", "2383"]) for k in ("o", "h", "l", "c", "amt", "vol")},
            axis=1,
        )
        s = dict(
            y=np.zeros((120, 2)), y3=np.zeros((120, 2)), m_bal=np.ones((120, 2)),
            sector=np.array(["半導體業", "電子零組件業"]), name=np.array(["台積電", "台光電"]),
        )
        tw = pd.Series(np.linspace(100.0, 200.0, 120), index=dates)
        e2_rows = [
            dict(engine="E2", stock="2383", action="buy", reason="", yoy3=35.0, growth=True, seed=False),
            dict(engine="E2", stock="2330", action="buy", reason="", yoy3=42.0, growth=True, seed=True),
        ]

        with patch.object(sc.fw.data, "load", return_value=(b, s)), \
             patch.object(sc.fw.rg, "load_twse", return_value=tw), \
             patch.object(sc.fw, "engine1_rows", return_value=[]), \
             patch.object(sc.fw, "engine2_rows", return_value=[dict(r) for r in e2_rows]), \
             patch.object(sc.fq, "sales_history", return_value=None), \
             patch.object(sc.fq, "week_list", return_value=([], dict(foreign3_unknown=0))):
            ok_res = sc.scan("2026-12-17")
            self.assertEqual([x["id"] for x in ok_res["strategies"]], ["E1", "E2", "Q"])
            self.assertEqual([(r["engine"], r["stock"]) for r in ok_res["rows"]], [("E2", "2330"), ("E2", "2383")])
            self.assertIsNotNone(ok_res["new_watchlist"])

            with patch.object(sc.nw, "scan_new_stocks", side_effect=RuntimeError("boom")):
                err_res = sc.scan("2026-12-17")
            self.assertIsNone(err_res["new_watchlist"])
            self.assertEqual([(r["engine"], r["stock"]) for r in err_res["rows"]], [("E2", "2330"), ("E2", "2383")])
            self.assertIn("獨立新股觀察名單這次算不出來（RuntimeError），原策略不受影響", err_res["warnings"])

    def test_matches_research_unseen_matrix_when_local_cache_exists(self):
        unseen_npz = nw.ROOT / ".local" / "lin_dual" / "unseen.npz"
        bars_csv = sc.CACHE / "bars.csv"
        if not (unseen_npz.exists() and bars_csv.exists()):
            self.skipTest("Local research caches not present")
        with np.load(unseen_npz) as z:
            days = list(z["days"])
            target = "2026-12-18"
            if target not in days:
                self.skipTest("Target date not in unseen.npz")
            t = days.index(target)
            expected_unseen = int(z["pool"][t].sum())
            sc_leader = z["ranks"][t, :, [0, 5, 6, 7]].mean(axis=0)
            ix = np.flatnonzero(z["pool"][t])
            top10 = [str(z["ids"][j]) for j in ix[np.argsort(-sc_leader[ix])][:10]]

        actual = nw.scan_new_stocks(pd.Timestamp(target), sc.CACHE)
        self.assertEqual(actual["unseen_count"], expected_unseen)
        actual_top10 = [r["stock"] for r in actual["methods"][0]["rows"][:10]]
        self.assertEqual(actual_top10, top10)


if __name__ == "__main__":
    unittest.main()
