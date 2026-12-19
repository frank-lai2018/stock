from copy import deepcopy
from datetime import date
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from app import decision_center as dc, decision_combinations, decision_digest as dg, entry_conditions
from app import lin_bojin as lin, pullback_shadow as shadow, strategy_policy
from test_lin_bojin import base


def fixtures():
    return json.loads((Path(__file__).parent / "fixtures" / "pullback_shadow_cases.json").read_text(encoding="utf-8"))


def case(sid="7717"):
    c = next(c for c in fixtures() if c["stock_id"] == sid)
    bars = [{**b, "trade_date": date.fromisoformat(b["trade_date"])} for b in c["bars"]]
    index = next(i for i, b in enumerate(bars) if str(b["trade_date"]) == c["signal_date"])
    return c, bars, index


def source(bars, rs=99, eps=2.34):
    strategy = lin.analyze(bars, rs)
    return {"as_of": str(bars[-1]["trade_date"]), "scanned": 1, "data_health": {"healthy": True}, "items": [
        dc._candidate({"stock_id": "7717", "name": "萊德光電-KY", "industry": "通信網路業", "rs_rating": rs,
                       "eps": eps, "amt20": 600_000_000, "raw_close": bars[-1]["raw_close"],
                       "price_factor": bars[-1]["close"] / bars[-1]["raw_close"]}, [strategy], bars[-1]["close"])]}


class PullbackShadowTests(TestCase):
    def test_7717_seed_and_exact_next_day_turn_are_frozen_without_orders(self):
        c, bars, i = case()
        before = deepcopy(bars)
        pending = shadow.observation(bars[:i + 1], 99, market_calendar=c["market_calendar"])
        self.assertEqual(pending["stage"], "pending")
        self.assertEqual((pending["signal_date"], pending["signal_high"], pending["signal_low"]), ("2026-12-07", 665, 600))
        self.assertEqual(pending["lower_shadow_pct"], 86.15)
        self.assertAlmostEqual(pending["volume_ratio"], .376)
        self.assertFalse(pending["turned"])
        turned = shadow.observation(bars[:i + 2], 99, market_calendar=c["market_calendar"])
        self.assertEqual((turned["stage"], turned["confirmation_date"]), ("turned", "2026-12-08"))
        self.assertEqual((turned["signal_high"], turned["signal_low"]), (665, 600))
        self.assertEqual(turned["structure_risk_pct"], 13.67)
        self.assertTrue(turned["exceeds_risk_reference"])
        self.assertIn("不配置", turned["confirmation"])
        self.assertEqual(bars, before)

    def test_other_real_history_includes_success_and_failed_confirmation(self):
        for saved in fixtures():
            c, bars, i = case(saved["stock_id"])
            observed = shadow.observation(bars[:i + 1], c["rs"][c["signal_date"]], market_calendar=c["market_calendar"])
            self.assertIsNotNone(observed)
            next_date = str(bars[i + 1]["trade_date"])
            following = shadow.observation(bars[:i + 2], c["rs"][next_date], market_calendar=c["market_calendar"])
            if c["expected_next_day"] == "turned":
                self.assertIsNotNone(following)
                self.assertEqual(following["confirmation_date"], next_date)
            else:
                self.assertTrue(following is None or following["signal_date"] != c["signal_date"])

    def test_future_bars_cannot_change_signal_day_and_late_turn_is_rejected(self):
        _, bars, i = case()
        original = shadow.observation(bars[:i + 1], 99)
        changed = deepcopy(bars)
        changed[i + 1].update(open=643, high=705, low=643, close=660)  # 隔日盤中過高，收盤未過665。
        changed[i + 2].update(open=670, high=720, low=666, close=715)  # 再下一天強漲不能補認。
        self.assertIsNone(shadow.observation(changed[:i + 2], 99))
        self.assertIsNone(shadow.observation(changed[:i + 3], 99))
        self.assertEqual(shadow.observation(changed[:i + 1], 99), original)

    def test_touching_signal_low_falling_back_or_expiry_ends_observation(self):
        _, bars, i = case()
        for position, values in ((i + 1, {"low": 600}), (i + 2, {"low": 599}), (i + 2, {"close": 665})):
            changed = deepcopy(bars)
            changed[position].update(values)
            with self.subTest(position=position, values=values):
                observed = shadow.observation(changed[:position + 1], 99)
                self.assertTrue(observed is None or observed["signal_date"] != "2026-12-07")
        self.assertIsNotNone(shadow.observation(bars[:i + 4], 99))
        self.assertIsNone(shadow.observation(bars[:i + 5], 99))

    def test_suspension_cannot_turn_a_later_bar_into_next_market_day(self):
        c, bars, i = case()
        altered = deepcopy(bars)
        altered[i + 2].update(open=670, high=720, low=666, close=715)
        del altered[i + 1]
        self.assertIsNone(shadow.observation(altered[:i + 2], 99, market_calendar=c["market_calendar"]))

    def test_low_rs_heavy_volume_short_shadow_no_rally_and_excessive_pullback_fail(self):
        _, bars, i = case()
        data = bars[:i + 1]
        for rs in (None, 69, float("nan")):
            self.assertIsNone(shadow.observation(data, rs))
        for values in ({"volume": 4_000_000}, {"low": 650}, {"low": 500}, {"high": 800}, {"open": 600}, {"high": 600, "low": 600}):
            changed = deepcopy(data)
            changed[-1].update(values)
            with self.subTest(values=values):
                self.assertIsNone(shadow.seed(changed))
        no_rally = deepcopy(data)
        peak = max(range(len(no_rally) - 11, len(no_rally) - 1), key=lambda j: (no_rally[j]["high"], j))
        prior = no_rally[peak - 20]
        prior["close"] = no_rally[peak]["close"] / 1.1
        prior["high"] = max(prior["high"], prior["close"])
        self.assertIsNone(shadow.seed(no_rally))

    def test_adjusted_prices_and_current_rs_do_not_backfill_past_eligibility(self):
        c, bars, i = case()
        doubled = deepcopy(bars[:i + 2])
        for b in doubled:
            for key in ("open", "high", "low", "close"):
                b[key] *= 2
        strategy = lin.analyze(doubled, 99)
        observed = next(o for o in strategy["lin_bojin"]["observations"] if o["type"] == shadow.PATTERN)
        self.assertEqual((observed["signal_high"], observed["signal_low"]), (665, 600))
        self.assertIsNone(shadow.observation(bars[:i + 1], 69))
        self.assertEqual(shadow.observation(bars[:i + 2], 99)["stage"], "turned")

    def test_observation_never_allocates_in_either_market_and_formats_without_pressure_band(self):
        _, bars, i = case()
        for end in (i + 1, i + 2):
            for above in (True, False, None):
                scan = source(bars[:end])
                result = dg.build_response(scan, strategy_policy.empty_holdings(), {"above": above}, gate=lin.KEY)
                item = result["items"][0]
                self.assertFalse(item["selected"])
                self.assertFalse(item["momentum_ok"])
                self.assertFalse(item["position_plan"]["valid"])
                self.assertEqual(item["position_plan"]["suggested_shares"], 0)
                self.assertEqual(result["market_blocked"], above is not True)
                self.assertFalse(decision_combinations._check(item, lin.KEY, item["raw_close"])["passed"])
                self.assertIsNone(item["entry_conditions"][0]["trigger_high"])
                self.assertIn("縮量長下影", dg.render_digest({"response": result, "holding_checks": []}))

    def test_eps_and_liquidity_notification_guards_are_preserved(self):
        _, bars, i = case()
        scan = source(bars[:i + 1], eps=0)
        result = dc.build_decision_response(scan, [], strategy_policy.empty_holdings(), gate=lin.KEY, market={"above": True})
        lin.attach(result, scan)
        self.assertEqual(lin.observation_items(result), [])
        self.assertEqual(result["items"][0]["position_plan"]["suggested_shares"], 0)
        scan = source(bars[:i + 1])
        scan["items"][0]["amt20"] = 19_999_999
        result = dg.build_response(scan, strategy_policy.empty_holdings(), {"above": True}, gate=lin.KEY)
        self.assertEqual(lin.observation_items(result), [])

    def test_existing_breakout_score_rules_and_allocation_are_not_relabelled(self):
        from validate_pullback_shadow import core
        original = lin.analyze(base(), 90)
        _, bars, i = case()
        observation = shadow.observation(bars[:i + 1], 99)
        with patch.object(shadow, "observation", return_value=observation):
            updated = lin.analyze(base(), 90)
        self.assertEqual(core(original), core(updated))
        self.assertEqual((updated["stage"], updated["status"]), ("first", "priority"))

    def test_existing_observations_keep_priority_and_shadow_still_shows(self):
        _, bars, i = case()
        weekly = dict(eligible=True, type="challenge", label="放量挑戰週線壓力", volume_ratio=2,
                      extension_pct=-1, pressure_band=dict(low=665, high=670, touch_count=2))
        with patch.object(lin.weekly_resistance, "observation", return_value=weekly):
            result = dg.build_response(source(bars[:i + 1]), strategy_policy.empty_holdings(), {"above": True}, gate=lin.KEY)
        item = result["items"][0]
        self.assertEqual(item["lin_bojin"]["observation"]["type"], "challenge")
        self.assertIn(shadow.PATTERN, [o["type"] for o in item["lin_bojin"]["observations"]])
        self.assertIn("縮量長下影", dg.render_digest({"response": result, "holding_checks": []}))
