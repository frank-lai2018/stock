from datetime import date, timedelta
from unittest import TestCase
from unittest.mock import patch

import backtest_factors
from app.repositories import filters
from app.services import wave_cost as wc
from app.services.decision import decision_combinations as combo


def make_bar(idx, price, *, adj_factor=1.0, volume=100_000, amount=None,
             trust_net=0, foreign_net=0, foreign_dealer_net=0, open_price=None, high=None, low=None):
    d = date(2025, 1, 1) + timedelta(days=idx)
    o = price if open_price is None else open_price
    h = max(o, price) if high is None else high
    l = min(o, price) if low is None else low
    amt = int(volume * price) if amount is None else amount
    return {
        "trade_date": d,
        "open": o, "high": h, "low": l, "close": price,
        "adj_open": o * adj_factor, "adj_high": h * adj_factor,
        "adj_low": l * adj_factor, "adj_close": price * adj_factor,
        "volume": volume, "amount": amt,
        "trust_net": trust_net, "foreign_net": foreign_net,
        "foreign_dealer_net": foreign_dealer_net,
    }


class WaveCostTest(TestCase):
    def test_fifo_buy_sell_clear_and_window_expiry(self):
        bars = [
            make_bar(0, 100.0, trust_net=2000),
            make_bar(1, 150.0, trust_net=3000),
            make_bar(2, 160.0, trust_net=-3000),   # 賣 3000：扣掉 day0 2000 + day1 1000 → 剩 2000 @ 150
            make_bar(3, 140.0, trust_net=-5000),   # 賣光歸零
            make_bar(4, 80.0, trust_net=2000),     # 重新建倉 @ 80
        ]
        pts = wc.compute_series(bars, fifo_window=3)
        self.assertAlmostEqual(pts[0]["trust_cost"], 100.0, places=4)
        self.assertAlmostEqual(pts[1]["trust_cost"], 130.0, places=4)
        self.assertAlmostEqual(pts[2]["trust_cost"], 150.0, places=4)
        self.assertIsNone(pts[3]["trust_cost"])
        self.assertAlmostEqual(pts[4]["trust_cost"], 80.0, places=4)

        # 超過 fifo_window=3 交易日的舊批次應自然滾出
        long_bars = [make_bar(0, 100.0, trust_net=5000)] + [make_bar(i, 120.0, trust_net=0) for i in range(1, 5)]
        out = wc.compute_series(long_bars, fifo_window=3)
        self.assertIsNotNone(out[2]["trust_cost"])
        self.assertIsNone(out[3]["trust_cost"])

    def test_cash_dividend_and_stock_split_are_exact(self):
        # 情境 1：除息 10 元（share_ratio=1），除息前 raw=100→adj=90，除息後 raw=90→adj=90
        div_bars = [
            make_bar(0, 100.0, adj_factor=0.9, trust_net=10_000),
            make_bar(1, 90.0, adj_factor=1.0, trust_net=0),
        ]
        pts = wc.compute_series(div_bars)
        self.assertAlmostEqual(pts[0]["trust_cost"], 100.0, places=4)
        self.assertAlmostEqual(pts[0]["trust_adj_cost"], 90.0, places=4)
        self.assertAlmostEqual(pts[1]["trust_cost"], 90.0, places=4)
        self.assertAlmostEqual(pts[1]["trust_adj_cost"], 90.0, places=4)

        # 情境 2：1 拆 2 股票分割（share_ratio=2.0）：day0 買 1000 股 @100(adj=50)，day1 賣 2000 股應完全歸零
        split_day = (date(2025, 1, 1) + timedelta(days=1)).isoformat()
        split_bars = [
            make_bar(0, 100.0, adj_factor=0.5, foreign_net=1000),
            make_bar(1, 50.0, adj_factor=1.0, foreign_net=-2000),
        ]
        s_pts = wc.compute_series(split_bars, {split_day: 2.0})
        self.assertAlmostEqual(s_pts[0]["foreign_cost"], 100.0, places=4)
        self.assertIsNone(s_pts[1]["foreign_cost"])
        self.assertEqual(s_pts[1]["foreign_lots"], 0.0)

        # 若 day1 只賣 1000 股，應剩 1000 股且成本 50
        split_bars[1]["foreign_net"] = -1000
        s_pts2 = wc.compute_series(split_bars, {split_day: 2.0})
        self.assertAlmostEqual(s_pts2[1]["foreign_cost"], 50.0, places=4)
        self.assertAlmostEqual(s_pts2[1]["foreign_lots"], 1.0, places=2)

    def test_causal_breakout_avwap_anchor_and_cooldown(self):
        # 60 天盤整在 100 元、量 100,000
        bars = [make_bar(i, 100.0, open_price=99.5, high=101.0, low=99.0, volume=100_000) for i in range(60)]
        # 第 60 天：帶量 2 倍長紅突破 101 → 設為錨點
        bars.append(make_bar(60, 106.0, open_price=101.0, high=106.0, low=101.0, volume=200_000))
        # 第 61 天：繼續噴出帶量創高 → 在 15 天冷卻期內，不重設錨點
        bars.append(make_bar(61, 112.0, open_price=106.5, high=112.0, low=106.5, volume=200_000))
        # 第 62 天：縮量回測 108
        bars.append(make_bar(62, 108.0, open_price=110.0, high=110.0, low=107.0, volume=100_000))

        pts = wc.compute_series(bars)
        self.assertIsNone(pts[59]["avwap"])
        anchor60 = pts[60]["date"]
        self.assertEqual(pts[60]["avwap_anchor_date"], anchor60)
        self.assertAlmostEqual(pts[60]["avwap"], 106.0, places=4)
        # 第 61 天沿用第 60 天錨點：(200k*106 + 200k*112) / 400k = 109
        self.assertEqual(pts[61]["avwap_anchor_date"], anchor60)
        self.assertAlmostEqual(pts[61]["avwap"], 109.0, places=4)
        self.assertEqual(pts[61]["avwap_days"], 2)
        # 第 62 天：(200k*106 + 200k*112 + 100k*108) / 500k = 108.8
        self.assertAlmostEqual(pts[62]["avwap"], 108.8, places=4)

        # 過了冷卻期後（16 天後）再次帶量創 60 日高 → 應切換至新波段錨點
        for k in range(63, 79):
            bars.append(make_bar(k, 109.0, open_price=108.5, high=111.0, low=108.0, volume=100_000))
        bars.append(make_bar(79, 116.0, open_price=110.0, high=116.0, low=110.0, volume=200_000))
        pts2 = wc.compute_series(bars)
        self.assertEqual(pts2[79]["avwap_anchor_date"], pts2[79]["date"])
        self.assertEqual(pts2[79]["avwap_days"], 1)

    def test_decision_combinations_and_screener_filters(self):
        self.assertEqual(len(combo.parse_conditions(",".join(wc.LABELS))), len(wc.LABELS))
        data = {
            "trust_cost": 100.0, "trust_gap_pct": 3.0, "trust_rising": True,
            "foreign_cost": 98.0, "foreign_gap_pct": 5.1, "foreign_rising": True,
            "avwap": 101.0, "avwap_anchor_date": "2026-12-01", "avwap_gap_pct": 2.0,
        }
        for code in wc.LABELS:
            self.assertTrue(combo._check({"wave_cost": data}, code, 103.0)["passed"], code)
            self.assertFalse(combo._check({}, code, 103.0)["passed"], code)

        # 成本未上行時 trust_cost_support 不可通過
        data["trust_rising"] = False
        self.assertFalse(wc.check(data, "trust_cost_support")["passed"])

        # 選股器白名單 SQL 組裝
        where, params = filters.build_where({
            "trust_above_cost": True,
            "trust_gap_max": 5,
            "foreign_above_cost": True,
            "avwap_above": True,
            "avwap_gap_max": 5,
        })
        self.assertIn("wave_cost_state", where)
        self.assertEqual(len(params), 5)

    def test_backtest_flags_have_no_lookahead_bias(self):
        bars = [make_bar(i, 100.0 + i * 0.2, open_price=99.5 + i * 0.2, trust_net=5000, foreign_net=5000)
                for i in range(70)]
        bars[60] = make_bar(60, 120.0, open_price=114.0, high=120.0, low=114.0, volume=300_000, trust_net=5000)
        bars[61] = make_bar(61, 122.0, open_price=120.0, high=123.0, low=119.5, volume=100_000, trust_net=5000)
        bars[62] = make_bar(62, 124.0, open_price=122.0, high=125.0, low=121.5, volume=100_000, trust_net=5000)
        sig_day = bars[62]["trade_date"]
        signals = {sig_day: [{"stock_id": "2330"}]}

        with patch.object(wc, "load_batch_bars", return_value={"2330": bars}), \
             patch.object(wc, "_load_share_ratios", return_value={}):
            flags1 = backtest_factors.wave_cost_flags(signals, sig_day, bars[-1]["trade_date"])

        # 竄改未來第 65 天的股價與法人 → 第 62 天的旗標必須完全不變
        mutated = [dict(b) for b in bars]
        mutated[65]["close"] = mutated[65]["adj_close"] = 10.0
        mutated[65]["trust_net"] = -999_999
        with patch.object(wc, "load_batch_bars", return_value={"2330": mutated}), \
             patch.object(wc, "_load_share_ratios", return_value={}):
            flags2 = backtest_factors.wave_cost_flags(signals, sig_day, bars[-1]["trade_date"])

        self.assertEqual(flags1, flags2)
        self.assertTrue(flags1["trust_cost"][sig_day]["2330"])
        self.assertTrue(flags1["avwap"][sig_day]["2330"])
