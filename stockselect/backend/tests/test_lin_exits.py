import research  # noqa: F401
import importlib.util
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_forward as fw
from app.services.lin import lin_exits as x

D = [date(2026, 12, 1) + timedelta(k) for k in range(60)]       # 測試用的交易日，不管週末


def trade(k, action, stock, day, shares, price, user=1):
    return dict(id=k, user_id=user, stock_id=stock, action=action, trade_date=day, shares=shares, price=price, fee=None, tax=None)


def bars(closes, lows=None, factors=None, first=0):
    """還原收盤價、還原最低價（預設等於收盤）與還原倍數；原始價＝還原價／倍數。"""
    lows, factors = lows or closes, factors or [1.] * len(closes)
    return [dict(trade_date=D[first + k], low=lo, close=c, raw_low=lo / f, raw_high=1.2 * c / f, raw_close=c / f) for k, (c, lo, f) in enumerate(zip(closes, lows, factors))]


def bought(price, day=D[0], shares=1000.):
    return dict(user=1, stock="1101", day=day, shares=shares, price=price)


class LedgerTest(unittest.TestCase):
    def test_purchases_of_one_day_are_one_line_with_the_average_price(self):
        got = x.positions([trade(1, "buy", "1101", D[0], 1000, 10), trade(2, "buy", "1101", D[0], 3000, 14), trade(3, "buy", "1101", D[2], 500, 20)])
        self.assertEqual([(p["day"], p["shares"], p["price"]) for p in got], [(D[0], 4000, 13), (D[2], 500, 20)])

    def test_sales_take_the_oldest_shares_first(self):
        got = x.positions([trade(1, "buy", "1101", D[0], 1000, 10), trade(2, "buy", "1101", D[0], 1000, 20), trade(3, "buy", "1101", D[5], 1000, 30), trade(4, "sell", "1101", D[6], 1500, 25)])
        self.assertEqual([(p["day"], p["shares"], p["price"]) for p in got], [(D[0], 500, 20), (D[5], 1000, 30)])
        self.assertEqual(x.positions([trade(1, "buy", "1101", D[0], 1000, 10), trade(2, "sell", "1101", D[1], 1000, 12)]), [])

    def test_shares_received_for_nothing_belong_to_the_oldest_purchase(self):
        got = x.positions([trade(1, "buy", "1101", D[0], 1000, 10), trade(2, "buy", "1101", D[3], 1000, 12), trade(3, "buy", "1101", D[4], 100, 0)])
        self.assertEqual([(p["day"], p["shares"], p["price"]) for p in got], [(D[0], 1100, 10), (D[3], 1000, 12)])
        alone = x.positions([trade(1, "buy", "1101", D[4], 100, 0)])
        self.assertEqual([(p["day"], p["shares"], p["price"]) for p in alone], [(D[4], 100, None)])
        self.assertEqual(x.check(alone[0], bars([10] * 9))["state"], "unknown")

    def test_two_people_are_never_mixed(self):
        got = x.positions([trade(1, "buy", "1101", D[0], 1000, 10, user=1), trade(2, "sell", "1101", D[1], 1000, 12, user=2), trade(3, "buy", "1101", D[2], 200, 13, user=2)])
        self.assertEqual([(p["user"], p["day"], p["shares"]) for p in got], [(1, D[0], 1000), (2, D[2], 200)])


class RuleTest(unittest.TestCase):
    def test_numbers_are_those_of_the_official_strategy(self):
        self.assertEqual((x.STOP, x.FALL), (.20, .15))
        self.assertEqual((x.STOP, x.FALL), (fw.E2_RULE[2], fw.E2_TRAIL))

    def test_falls_fifteen_percent_from_the_highest_close(self):
        got = x.check(bought(100.), bars([100, 120, 110, 102.01, 102, 130], lows=[95, 100, 90, 95, 95, 120]))
        self.assertEqual((got["state"], got["since"], got["reasons"]), ("sell", D[4], ["fall"]))      # 漲回來也算數
        self.assertEqual(got["why"], "收 102，比買進後最高的收盤價 120 低 15.0%")
        still = x.check(bought(100.), bars([100, 120, 110, 102.01], lows=[95, 100, 90, 95]))
        self.assertEqual((still["state"], still["since"], still["why"]), ("hold", None, ""))
        self.assertEqual((still["peak"], still["peak_day"], still["sell_close"], still["sell_low"]), (120, D[1], 102, 80))
        self.assertAlmostEqual(still["room_pct"], 100 * (102 / 102.01 - 1))

    def test_never_rose_is_compared_with_the_price_paid(self):
        got = x.check(bought(100.), bars([98, 90, 85]))
        self.assertEqual((got["since"], got["why"], got["peak_day"]), (D[2], "收 85，比買價 100 低 15.0%", None))
        self.assertEqual(x.check(bought(100.), bars([98, 90, 85.1]))["state"], "hold")

    def test_twenty_percent_counts_during_the_day(self):
        got = x.check(bought(100.), bars([100, 95, 99], lows=[99, 80, 98]))
        self.assertEqual((got["since"], got["reasons"], got["why"]), (D[1], ["stop"], "盤中最低 80，碰到停損價 80"))
        self.assertEqual(x.check(bought(100.), bars([100, 95, 99], lows=[99, 80.05, 98]))["state"], "hold")

    def test_weak_market(self):
        got = x.check(bought(100.), bars([100, 101, 102]), {D[1]})
        self.assertEqual((got["since"], got["reasons"], got["why"]), (D[1], ["market"], "加權和電子股平均都在季線下"))
        before = x.check(bought(100., day=D[2]), bars([100, 101, 102]), {D[1]})
        self.assertEqual(before["state"], "hold")
        halted = [b for b in bars([100, 101, 102, 103]) if b["trade_date"] != D[1]]                       # 大盤轉弱那天停牌
        self.assertEqual((x.check(bought(100.), halted, {D[1]})["since"], x.check(bought(100.), halted, {D[1]})["reasons"]), (D[2], ["market"]))

    def test_all_reasons_of_the_first_day_are_told(self):
        got = x.check(bought(100.), bars([100, 80], lows=[99, 79]), {D[1], D[2]})
        self.assertEqual((got["since"], got["reasons"]), (D[1], ["stop", "fall", "market"]))
        self.assertEqual(got["why"], "盤中最低 79，碰到停損價 80；收 80，比買價 100 低 20.0%；加權和電子股平均都在季線下")

    def test_a_dividend_is_no_loss_and_prices_are_those_of_today(self):
        # 原始價 110 除權息後變 88，還原價都是 44，沒有跌；還原價和看得到的價格一直不同
        got = x.check(bought(100.), bars([40, 44, 44, 42], factors=[.4, .4, .5, .5]))
        self.assertEqual(got["state"], "hold")
        self.assertEqual((got["close"], round(got["peak"], 6), got["sell_close"], got["sell_low"], round(got["gain_pct"], 6)), (84, 88, 74.8, 64, 5))
        late = x.check(bought(100.), bars([40, 44, 37.4, 45], factors=[.4, .4, .4, .5]))
        self.assertEqual(late["why"], "收 93.5，比買進後最高的收盤價 110 低 15.0%")            # 用那一天看得到的價格說

    def test_selling_prices_can_be_traded(self):
        self.assertEqual([x.tradable(v) for v in (3990.75, 3990., 1080.47, 499.99, 126.65, 74.8, 49.97, 9.999)], [3990, 3990, 1080, 499.5, 126.5, 74.8, 49.95, 9.99])
        got = x.check(bought(152.38), bars([152, 121.5], lows=[151, 121.5]))
        self.assertEqual((got["sell_close"], got["sell_low"], got["why"]), (129.5, 121.5, "盤中最低 121.5，碰到停損價 121.5；收 121.5，比買價 152.38 低 20.3%"))

    def test_days_before_the_purchase_do_not_count(self):
        got = x.check(bought(100., day=D[3]), bars([500, 500, 60, 100, 101]), {D[0], D[2]})
        self.assertEqual((got["state"], got["peak"], got["last_day"]), ("hold", 101, D[4]))

    def test_strange_records_are_pointed_out(self):
        self.assertEqual(x.check(bought(100.), bars([100, 101]))["notes"], [])
        self.assertEqual(x.check(bought(10.), bars([100, 101]))["notes"], ["買價不在當天的高低價之間，請核對"])
        self.assertEqual(x.check(bought(100.), bars([100, 101], first=1))["notes"], ["買進日沒有行情，請核對日期"])
        self.assertEqual(x.check(bought(100., day=D[9]), bars([100, 101]))["state"], "waiting")

    def test_days_without_prices_are_left_out(self):
        rows = bars([100, 101, 102, 103])
        rows[1]["low"], rows[2]["raw_close"], rows[3]["raw_low"] = None, None, None
        got = x.check(bought(100.), rows)
        self.assertEqual((got["state"], got["last_day"], got["close"]), ("hold", D[0], 100))

    def test_same_days_as_the_forward_record(self):
        """幾百條隨機走勢，和每晚前瞻對帳的函式比：停損在碰到的當天，其餘在賣出的前一天晚上。"""
        rng, T, n = np.random.default_rng(3), len(D), 500
        move = np.where(rng.random((T, n)) < .02, rng.uniform(-.25, .1, (T, n)), rng.normal(0, .03, (T, n)))
        close = 100 * np.exp(np.cumsum(move, axis=0))
        opening = np.vstack([close[:1], close[:-1] * (1 + rng.normal(0, .01, (T - 1, n)))])
        close[1] = opening[1] * 1.01                                 # 買進當天收在買價上面，兩邊的「最高收盤價」才會從同一天算起
        low, high = np.minimum(opening, close) * (1 - rng.uniform(0, .02, (T, n))), np.maximum(opening, close)
        factor = np.cumprod(np.where(rng.random((T, n)) < .03, rng.uniform(1.01, 1.1, (T, n)), 1.), axis=0)
        yes, seen = np.ones((T, n), bool), {}
        for j in range(n):
            weak = np.isin(np.arange(T), [0, 15, 40] if j % 2 else [])    # 一半的股票遇到大盤轉弱
            theirs = fw.forward_outcome((opening, high, low, yes, yes), close, 0, j, rule=fw.E2_RULE, bear_exit=weak, trail=fw.E2_TRAIL)
            rows = [dict(trade_date=D[k], low=low[k, j], close=close[k, j], raw_low=low[k, j] / factor[k, j], raw_high=high[k, j] / factor[k, j], raw_close=close[k, j] / factor[k, j]) for k in range(T)]
            mine = x.check(bought(opening[1, j] * 1.001 / factor[1, j], day=D[1]), rows, {D[k] for k in np.flatnonzero(weak)})
            why = theirs.get("reason", "open").replace("gap_", "")
            seen[why] = seen.get(why, 0) + 1
            if why == "open":
                self.assertTrue(mine["state"] == "hold" or (mine["since"] == D[-1] and "stop" not in mine["reasons"]))
            elif why == "stop":
                self.assertEqual((mine["since"], mine["reasons"][0]), (D[theirs["exit_i"]], "stop"))
            else:
                self.assertEqual(mine["since"], D[theirs["exit_i"] - 1])
                self.assertIn(dict(trail_exit="fall", bear_exit="market")[why], mine["reasons"])
                self.assertNotIn("stop", mine["reasons"])
        self.assertEqual(set(seen), {"open", "stop", "trail_exit", "bear_exit"})
        self.assertGreater(min(seen.values()), 10)


class ListTest(unittest.TestCase):
    def test_only_the_last_thursday_before_the_purchase(self):
        lists = {"1101": {(D[0], "E2"), (D[0], "Q"), (D[7], "Q")}, "2202": {(D[0], "Q")}}
        self.assertEqual(x.on_list(bought(1., day=D[0]), lists), [])                  # 名單晚上才出來
        self.assertEqual(x.on_list(bought(1., day=D[1]), lists), ["12/01 正式策略", "12/01 研究基準"])
        self.assertEqual(x.on_list(bought(1., day=D[7]), lists), ["12/01 正式策略", "12/01 研究基準"])
        self.assertEqual(x.on_list(bought(1., day=D[8]), lists), ["12/08 研究基準"])
        self.assertEqual(x.on_list(bought(1., day=D[15]), lists), [])

    def test_reads_both_logs(self):
        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder) / "a.csv", Path(folder) / "b.csv"
            pd.DataFrame(dict(signal_day=["2026-12-24"] * 2, engine=["E1", "E2"], stock=["0101", "0102"])).to_csv(a, index=False, encoding="utf-8-sig")
            with patch.object(x.fw, "LOG", a), patch.object(x.fq, "LOG", b):
                self.assertEqual(x.published(), {"0102": {(date(2026, 12, 24), "E2")}})
                pd.DataFrame(dict(signal_day=["2026-12-24"], stock=["0102"])).to_csv(b, index=False, encoding="utf-8-sig")
                self.assertEqual(x.published(), {"0102": {(date(2026, 12, 24), "E2"), (date(2026, 12, 24), "Q")}})


class MarketTest(unittest.TestCase):
    def test_weak_days_and_the_last_day_that_was_checked(self):
        index = pd.to_datetime(D[:4])
        twse = pd.Series(1., index[:3])
        with patch.object(x.lin_screener, "fingerprint", return_value="one"), patch.object(x.fw.data, "load", return_value=(SimpleNamespace(c=pd.DataFrame(index=index)), {})), \
             patch.object(x.fw.rg, "load_twse", return_value=twse), patch.object(x.fw, "dual_below_ma60", return_value=np.array([True, False, True, False])):
            self.assertEqual(x.weak_days(), (frozenset({D[0], D[2]}), D[2]))
        with patch.object(x.lin_screener, "fingerprint", return_value="two"), patch.object(x.fw.data, "load", side_effect=FileNotFoundError):
            self.assertEqual(x.weak_days(), (frozenset(), None))


class ReportTest(unittest.TestCase):
    def ask(self, trades, prices, last=D[9], weak=(frozenset(), D[9]), lists=None, exists=True, **q):
        """整份檢查；回傳結果與問過資料庫的句子。"""
        asked = []

        def query(sql, params=None):
            asked.append((sql, params))
            if "to_regclass" in sql:
                return [{"t": "trade_log" if exists else None}]
            if "FROM trade_log" in sql:
                return [t for t in trades if params["until"] is None or t["trade_date"] <= params["until"]]
            if "max(trade_date)" in sql:
                return [{"d": min(last, params["until"] or last)}]
            if "FROM stock " in sql:
                return [dict(stock_id=s, name="甲" + s, security_type="etf" if s.startswith("00") else "stock") for s in params["ids"] if s != "9999"]
            return [dict(b, stock_id=s) for s in params["ids"] for b in prices.get(s, []) if params["since"] <= b["trade_date"] <= params["as_of"]]
        with patch("app.db.query", side_effect=query), patch.object(x, "weak_days", return_value=weak), patch.object(x, "published", return_value=lists or {}):
            return x.report(**q), asked

    def test_order_names_lists_and_funds(self):
        flat, falling = bars([100] * 10), bars([100] * 5 + [80] * 5)
        trades = [trade(1, "buy", "1101", D[0], 1000, 100), trade(2, "buy", "1102", D[0], 1000, 100), trade(3, "buy", "1103", D[1], 1000, 100),
                  trade(4, "buy", "0050", D[0], 10, 100), trade(5, "buy", "1104", D[9], 1000, 100), trade(6, "buy", "9999", D[0], 1000, 100), trade(7, "buy", "1105", D[0], 1000, 100)]
        near = bars([100] * 9 + [90])
        got, _ = self.ask(trades, {"1101": flat, "1102": falling, "1103": near, "1104": flat, "1105": bars([100, 80] + [80] * 8)}, lists={"1103": {(D[0], "Q")}}, weak=(frozenset(), D[8]))
        self.assertEqual([(r["stock"], r["state"]) for r in got["rows"]], [("1102", "sell"), ("1105", "sell"), ("1103", "hold"), ("1101", "hold"), ("1104", "hold"), ("9999", "unknown")])
        self.assertEqual([r["lists"] for r in got["rows"] if r["stock"] == "1103"], [["12/01 研究基準"]])
        self.assertEqual((got["rows"][0]["name"], got["rows"][-1]["name"], got["not_checked"]), ("甲1102", "9999", ["甲0050 0050"]))
        self.assertEqual((got["as_of"], got["days"], got["market"]), (D[9], D[7:10], dict(checked=D[8], weak=False)))
        self.assertEqual(got["rows"][-1]["notes"], ["找不到買進日之後的行情"])

    def test_weak_market_reaches_every_stock(self):
        got, _ = self.ask([trade(1, "buy", "1101", D[0], 1000, 100)], {"1101": bars([100] * 10)}, weak=(frozenset({D[9]}), D[9]))
        self.assertEqual((got["rows"][0]["since"], got["market"]), (D[9], dict(checked=D[9], weak=True)))

    def test_a_stock_without_todays_price_is_pointed_out(self):
        got, _ = self.ask([trade(1, "buy", "1101", D[0], 1000, 100)], {"1101": bars([100] * 9)})
        self.assertEqual((got["rows"][0]["state"], got["rows"][0]["notes"], got["days"]), ("hold", ["12/09 之後沒有行情"], D[7:10]))

    def test_bought_today_waits_for_tonight(self):
        got, _ = self.ask([trade(1, "buy", "1101", D[10], 1000, 100)], {"1101": bars([100] * 10)})
        self.assertEqual((got["rows"][0]["state"], got["rows"][0]["notes"]), ("waiting", []))

    def test_looking_back_leaves_later_days_out(self):
        trades = [trade(1, "buy", "1101", D[0], 1000, 100), trade(2, "sell", "1101", D[7], 1000, 80)]
        got, _ = self.ask(trades, {"1101": bars([100] * 5 + [80] * 5)}, until=D[4])
        self.assertEqual((got["as_of"], got["rows"][0]["state"]), (D[4], "hold"))
        self.assertEqual(self.ask(trades, {"1101": bars([100] * 5 + [80] * 5)}, until=D[6].isoformat())[0]["rows"][0]["since"], D[5])
        self.assertEqual(self.ask(trades, {})[0]["rows"], [])

    def test_everyone_sees_only_their_own_and_line_only_the_owners(self):
        for q, who, user in ((dict(user_id=7), "WHERE t.user_id = %(user)s ", 7), ({}, "WHERE (t.user_id IS NULL OR u.role = 'admin') ", None)):
            _, asked = self.ask([], {}, **q)
            sql, params = next((s, p) for s, p in asked if "FROM trade_log" in s)
            self.assertIn(who, sql)
            self.assertIn("t.trade_date <= %(until)s", sql)
            self.assertEqual(params["user"], user)
        self.assertTrue(all(s.lstrip().startswith("SELECT") for s, _ in asked))

    def test_without_a_ledger(self):
        got, asked = self.ask([trade(1, "buy", "1101", D[0], 1000, 100)], {}, exists=False)
        self.assertEqual(got["rows"], [])
        self.assertFalse(any("FROM trade_log" in s for s, _ in asked))


@unittest.skipUnless(importlib.util.find_spec("fastapi"), "網頁套件沒有安裝")
class PageTest(unittest.TestCase):
    def test_needs_a_login_and_shows_only_the_own_ledger(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from app import auth
        from app.routers import lin_screener as router
        app = FastAPI()
        app.include_router(router.router)
        found = dict(as_of=D[9], days=[D[9]], market=dict(checked=D[9], weak=False), rows=[dict(stock="1101", since=D[5])], not_checked=[])
        with patch.object(x, "report", return_value=found) as report, patch.object(auth, "get_session_user", side_effect=lambda token: dict(id=7, role="user") if token == "good" else None):
            visitor = TestClient(app)
            self.assertEqual(visitor.get("/api/lin-screener/holdings").status_code, 401)
            report.assert_not_called()
            member = TestClient(app, cookies={auth.config.AUTH_COOKIE_NAME: "good"})
            answer = member.get("/api/lin-screener/holdings")
        self.assertEqual((answer.status_code, answer.json()["rows"]), (200, [dict(stock="1101", since="2026-12-06")]))
        report.assert_called_once_with(7)


if __name__ == "__main__":
    unittest.main()
