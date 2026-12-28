"""每日短線（ai_brook/brooks_research/nk_daily.py）：買賣規則、存檔時機、大盤條件與出錯時的處理。不連資料庫。"""
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

HOME = Path(__file__).resolve().parents[3] / "ai_brook" / "brooks_research"


def load(name):
    spec = importlib.util.spec_from_file_location(name, HOME / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


monthly, daily = load("monthly"), load("nk_daily")


def prices(n, **stocks):
    """n 個交易日的假股價，平常都是 100 元。stocks 為 {代號: {第幾天: (開, 高, 收)}}，值為 None 表示停牌。"""
    codes = sorted(stocks)
    O, H, C = (np.full((len(codes), n), 100.) for _ in range(3))
    can, stuck = np.ones_like(O, bool), np.zeros_like(O, bool)
    for i, code in enumerate(codes):
        for day, bar in stocks[code].items():
            if bar is None:
                can[i, day], stuck[i, day] = False, True
            else:
                O[i, day], H[i, day], C[i, day] = bar
    return SimpleNamespace(days=[f"d{k:02d}" for k in range(n)], O=O, H=H, C=C, raw=O, factor=np.ones_like(O), n=n, can=can, stuck=stuck)


def listed(*codes, allowed=True, base=None):
    return dict(allowed=allowed, base=list(base or codes), list=[dict(rank=k + 1, id=c, name=c) for k, c in enumerate(codes)])


def run(p, saved):
    with patch.object(daily, "panel", return_value=p):
        return daily.results(saved)


class ListTest(unittest.TestCase):
    """用假的資料表檢查當天名單的規則。A 到 C 條件相同，投信買超 A 最多。"""
    DAYS = [str(d.date()) for d in pd.bdate_range(end="2026-12-28", periods=260)]
    BUYING = dict(A=300., B=200., C=100.)

    def names(self, day="2026-12-28", halted=(), extra=(), loss=(), short=()):
        rows = [dict(id=s, name=s, d=d, c=100., h=100., raw=100., v=1000., a=5e7) for s in "ABC" for d in self.DAYS if (s, d) not in halted]
        inst = [dict(id=s, d=d, net=self.BUYING[s]) for s in "ABC" for d in self.DAYS[-8:] if (s, d) not in short] + [dict(id=s, d=d, net=v) for s, d, v in extra]
        months = [str(m.date()) for m in pd.date_range("2024-06-01", "2026-11-01", freq="MS")]
        tables = {"join stock": rows, "fundamentals_quarterly": [dict(id=s, p="2026-09-30", profit=-1. if s in loss else 1., eps=1.) for s in "ABC"],
                  "inst_trades": inst, "monthly_revenue": [dict(id=s, m=m, a="2026-12-10", v=1. + (k > 26)) for s in "ABC" for k, m in enumerate(months)]}

        def pull(sql, dtype=None):
            key = next(k for k in tables if k in sql)
            z = pd.DataFrame(tables[key])
            return z[z.d.isin(re.findall(r"\d{4}-\d\d-\d\d", sql))] if key == "inst_trades" else z

        with patch.dict(sys.modules, {"goal_snapshot": SimpleNamespace(pull=pull), "s1": SimpleNamespace(ELEC={"半導體業"})}):
            table, base = daily.ranked(day)
        return table.index.tolist(), base

    def test_order_and_profit(self):
        self.assertEqual(self.names(), (["A", "B", "C"], ["A", "B", "C"]))
        self.assertEqual(self.names(loss="A"), (["B", "C"], ["A", "B", "C"]))             # 虧損的不進名單，但仍算在同一天全部電子股

    def test_stock_halted_within_twenty_days_is_not_eligible(self):
        self.assertEqual(self.names(halted=[("A", self.DAYS[-20])])[1], ["B", "C"])
        self.assertEqual(self.names(halted=[("A", self.DAYS[-21])])[1], ["A", "B", "C"])

    def test_institution_rows_on_a_holiday_are_ignored(self):
        self.assertNotIn("2026-12-26", self.DAYS)
        self.assertEqual(self.names(extra=[("C", "2026-12-26", 9e9)])[0], ["A", "B", "C"])

    def test_no_list_until_the_data_is_complete(self):
        with self.assertRaisesRegex(daily.Missing, "法人資料"):
            self.names(short=[("A", "2026-12-28"), ("B", "2026-12-28")])
        with self.assertRaisesRegex(daily.Missing, "股價"):
            self.names(day="2026-12-29")


class RuleTest(unittest.TestCase):
    def test_target_is_eight_percent_after_cost(self):
        self.assertAlmostEqual(daily.TARGET, 1.0882, 4)
        self.assertAlmostEqual(daily.net(daily.TARGET), .08, 9)

    def test_sell_at_target_or_at_a_higher_open(self):
        p = prices(60, A={3: (100, 109, 104)}, B={2: (112, 113, 112)}, C={1: (100, 109, 100)})
        a, b, c = run(p, {"d00": listed("A", "B", "C")})
        self.assertEqual((a["state"], a["bought"], a["sold"], a["day"]), ("已停利", "d01", "d03", 3))
        self.assertAlmostEqual(a["net"], 8, 6)
        self.assertAlmostEqual(b["net"], daily.net(1.12) * 100, 6)                      # 開盤就跳過目標，用開盤價賣
        self.assertEqual((c["sold"], round(c["net"], 6)), ("d01", 8))                    # 買進當天就碰到

    def test_sell_at_the_open_after_forty_days(self):
        p = prices(60, A={41: (95, 95, 95)}, B={41: None, 42: (90, 90, 90)})
        a, b = run(p, {"d00": listed("A", "B")})
        self.assertEqual((a["state"], a["sold"], a["day"], a["full"]), ("到期賣出", "d41", 41, True))
        self.assertAlmostEqual(a["net"], daily.net(.95) * 100, 6)
        self.assertEqual((b["sold"], round(b["net"], 6)), ("d42", round(daily.net(.90) * 100, 6)))   # 到期那天停牌，隔天才賣得掉

    def test_same_stock_is_not_bought_twice_while_held(self):
        p = prices(60, A={3: (100, 109, 104)})
        got = run(p, {f"d{k:02d}": listed("A") for k in range(4)})
        self.assertEqual([r["signal"] for r in got], ["d00", "d03"])                     # 第 3 天賣出，當晚的名單可以再買

    def test_allowed_and_other_days_are_kept_apart(self):
        p = prices(60, A={})
        got = run(p, {"d00": listed("A"), "d01": listed("A", allowed=False), "d02": listed("A", allowed=False)})
        self.assertEqual([(r["signal"], r["allowed"]) for r in got], [("d00", True), ("d01", False)])

    def test_stock_locked_at_the_open_is_not_bought(self):
        p = prices(60, A={1: None, 3: (100, 109, 104)}, B={})
        a, b, again = run(p, {"d00": listed("A", "B"), "d01": listed("A")})
        self.assertEqual((a["state"], a["net"]), ("沒買到", None))
        self.assertEqual((again["signal"], again["bought"]), ("d01", "d02"))              # 沒買到不算抱著，隔天還能買
        self.assertEqual(b["all_net"], b["net"])                                         # 同一天平均也不算買不到的

    def test_only_the_top_five_are_bought(self):
        codes = list("ABCDEFG")
        self.assertEqual([r["id"] for r in run(prices(60, **{c: {} for c in codes}), {"d00": listed(*codes)})], codes[:5])

    def test_unfinished_trades_use_the_latest_close(self):
        a = run(prices(6, A={5: (97, 98, 97)}), {"d00": listed("A")})[0]
        self.assertEqual((a["state"], a["day"], a["sold"], a["full"]), ("持有中", 5, None, False))
        self.assertAlmostEqual(a["net"], daily.net(.97) * 100, 6)
        self.assertAlmostEqual(a["goal"], 100 * daily.TARGET, 6)
        self.assertEqual([run(prices(n, A={}), {"d00": listed("A")})[0]["state"] for n in (40, 41)], ["持有中", "明天開盤賣出"])   # 第 39 日與第 40 日
        wait = run(prices(1, A={}), {"d00": listed("A")})[0]
        self.assertEqual((wait["state"], wait["net"]), ("等待買進", None))

    def test_win_rate_waits_for_forty_days(self):
        """先賣掉的多半是賺的，沒滿 40 日的不能算進勝率。"""
        p = prices(45, A={3: (100, 109, 104)}, B={41: (90, 90, 90)}, C={12: (100, 109, 104)}, D={44: (99, 99, 99)})
        got = run(p, {"d00": listed("A", "B", base="AB"), "d10": listed("C", "D", base="CD")})
        s = daily.summary(got, True)
        self.assertEqual((s["count"], s["win"], s["rest"], s["rest_won"]), (2, 50.0, 2, 1))
        self.assertEqual(s["net"], round((8 + daily.net(.9) * 100) / 2, 1))
        self.assertEqual((s["all_win"], s["all_net"]), (50.0, s["net"]))
        self.assertEqual(daily.summary(got, False)["win"], None)


class KeepTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        holidays = {"2026-12-25", "2027-01-01"}
        s1 = SimpleNamespace(closed=lambda d: str(d.date()) in holidays)
        for p in (patch.object(daily, "KEEP", Path(folder.name) / "short"), patch.dict(sys.modules, {"s1": s1, "monthly": monthly})):
            p.start()
            self.addCleanup(p.stop)

    def store(self, day, now, **more):
        return daily.store(dict(signal=day, **more), datetime.fromisoformat(now))

    def test_saved_once_and_never_changed(self):
        self.assertEqual(self.store("2026-12-28", "2026-12-28 21:40", mark=1), "")
        self.assertEqual(self.store("2026-12-28", "2026-12-28 22:10", mark=2), "")
        saved = daily.load()
        self.assertEqual(list(saved), ["2026-12-28"])
        self.assertEqual((saved["2026-12-28"]["mark"], saved["2026-12-28"]["recorded"]), (1, "2026-12-28 21:40"))

    def test_list_made_after_the_next_open_is_not_saved(self):
        self.assertIn("來不及買", self.store("2026-12-28", "2026-12-29 09:00"))
        self.assertEqual(daily.load(), {})
        self.assertEqual(self.store("2026-12-31", "2027-01-03 06:30"), "")                # 元旦與週末休市，下一個開盤是 1 月 4 日
        self.assertEqual(daily.opening("2026-12-24"), datetime(2026, 12, 28, 9))

    def test_days_before_the_start_are_not_saved(self):
        self.assertIn("2026-12-28 開始", self.store("2026-12-24", "2026-12-24 21:40"))
        self.assertEqual(daily.load(), {})


class MarketTest(unittest.TestCase):
    INDEX = pd.Series([1., 2, 3, 4, 5], index=["2026-11-27", "2026-11-30", "2026-12-29", "2026-12-30", "2026-12-31"])

    def state(self, last, run, gap, month_end=False):
        """run、gap 為收完的月份的連續月數與距離上次長走勢結束的月數。"""
        used = []
        s1 = SimpleNamespace(months_end=lambda d: month_end, months_above=lambda s: pd.DataFrame(dict(run=[run], gap=[gap])),
                             verdict=lambda s, day: used.append(day) or (run < 20 and gap >= 10, "原因", None))
        with patch.dict(sys.modules, {"s1": s1, "monthly": monthly}):
            return daily.market(self.INDEX[self.INDEX.index <= last], last), used[0]

    def test_only_finished_months_count(self):
        m, day = self.state("2026-12-30", 19, 20)
        self.assertEqual((m["allowed"], day), (True, "2026-11-30"))
        self.assertIn("2026 年 12 月底收盤前有效", m["next"])
        m, day = self.state("2026-12-31", 20, 21, month_end=True)                         # 月底當天收盤後就更新
        self.assertEqual((m["allowed"], day), (False, "2026-12-31"))
        self.assertIn("最早 2027 年 11 月底", m["next"])

    def test_past_month_end_is_known_from_the_next_day(self):
        s1 = SimpleNamespace(months_end=lambda d: self.fail("已經有後面的日子，不必查休市表"), months_above=lambda s: pd.DataFrame(dict(run=[3], gap=[12])), verdict=lambda s, day: (True, day, None))
        with patch.dict(sys.modules, {"s1": s1, "monthly": monthly}):
            self.assertEqual(daily.market(self.INDEX, "2026-11-30")["reason"], "2026-11-30。")
            self.assertEqual(daily.market(self.INDEX, "2026-12-29")["reason"], "2026-11-30。")

    def test_what_may_change_at_the_next_month_end(self):
        with patch.dict(sys.modules, {"monthly": monthly}):
            self.assertIn("不論漲跌", daily.coming(19, "2026-11"))
            self.assertIn("如果收在 20 個月均線之下", daily.coming(16, "2026-11"))
            self.assertEqual(daily.coming(5, "2026-12"), "下次更新是 2027 年 1 月底收盤後。")


class NightlyTest(unittest.TestCase):
    def test_failure_keeps_the_last_result_and_the_monthly_part(self):
        broken = SimpleNamespace(snapshot=lambda index, save: 1 / 0)
        with patch.dict(sys.modules, {"nk_daily": broken}), patch("builtins.print"):
            got = monthly.short_term(None, True, dict(as_of="2026-12-28", days=1))
        self.assertEqual((got["as_of"], got["days"]), ("2026-12-28", 1))
        self.assertIn("沒有更新成功", got["warning"])

    def test_exit_code_tells_nightly_when_the_list_is_missing(self):
        page = dict(as_of="2026-12-28", market=dict(allowed=False, reason="x"), records=[], notes=[])
        with tempfile.TemporaryDirectory() as folder, patch("builtins.print"):
            path = Path(folder) / "latest.json"
            for warning, code in (("", 0), ("法人資料還沒到", 1)):
                with patch.object(monthly, "snapshot", return_value=dict(page, short=dict(warning=warning, days=3))):
                    self.assertEqual(monthly.main(["--out", str(path)]), code)
                self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["short"]["warning"], warning)
            self.assertEqual(monthly.previous(path)["days"], 3)
            path.write_text("{", encoding="utf-8")
            self.assertEqual(monthly.previous(path), {})

    def test_missing_data_still_updates_saved_results(self):
        index = pd.Series([38000.], index=["2026-12-29"])
        kept = {"2026-12-28": dict(listed("A"), signal="2026-12-28")}
        trades = [dict(signal="2026-12-28", id="A", name="A", rank=1, allowed=True, state="持有中", bought="2026-12-29", price=100., day=1, net=1.234, sold=None, goal=108.82, full=False, all_net=.5, all_win=60.)]
        for price_day, why in (("2026-12-29", "法人資料還沒進資料庫"), ("2026-12-30", "加權指數只更新到 2026-12-29")):
            with self.subTest(price_day), patch.object(daily, "market", return_value=dict(allowed=True, reason="", next="")), patch.object(daily, "newest", return_value=price_day), \
                 patch.object(daily, "ranked", side_effect=daily.Missing("2026-12-29 的法人資料還沒進資料庫")), patch.object(daily, "load", return_value=kept), \
                 patch.object(daily, "results", return_value=[dict(t) for t in trades]), patch.object(daily, "store") as store:
                got = daily.snapshot(index)
            store.assert_not_called()
            self.assertEqual((got["list"], got["days"]), ([], 1))
            self.assertIn(why, got["warning"])
            self.assertIn("沒有新名單", got["warning"])
            self.assertEqual((got["trades"][0]["net"], got["groups"][0]["rest"]), (1.2, 1))
            json.dumps(got, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
