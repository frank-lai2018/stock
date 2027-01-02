import research  # noqa: F401
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_forward as fw
import research_lin_forward_q as q
import research_lin_round20 as r20

g = fw.g
DAYS = pd.bdate_range("2025-01-01", "2026-06-25")
LAST = DAYS.get_loc(pd.Timestamp("2026-06-11"))            # 登錄日（週四），之後還有兩週行情供對帳
IDS = ["1101", "1102", "1103", "1104", "1105"]
#       創高連買  缺外資   只連買   營收只增一成  控盤只有一項


def bars(o, h, l, c, vol, dates=DAYS, ids=IDS):
    parts = {k: pd.DataFrame(v, index=dates, columns=ids) for k, v in zip(("o", "h", "l", "c", "vol"), (o, h, l, c, vol))}
    parts["amt"] = pd.DataFrame(5e7, index=dates, columns=ids)
    return pd.concat({k: parts[k] for k in ("o", "h", "l", "c", "amt", "vol")}, axis=1)


def market(up=True):
    """加權指數漲跌交錯；up=False 時最後落在季線下。"""
    step = np.where(np.arange(len(DAYS)) % 2, .006, -.003) if up else np.where(np.arange(len(DAYS)) % 2, .003, -.006)
    return pd.Series(20000 * np.cumprod(1 + step), index=DAYS)


def world(breakout=True):
    """五檔長期緩漲的股票，登錄日同時帶量突破，之後每天再漲 1%；第五檔另外弄壞三個控盤條件。"""
    n = len(IDS)
    c = np.repeat((100 + .01 * np.arange(len(DAYS)))[:, None], n, axis=1)
    vol = np.full_like(c, 1000.)
    down = np.r_[False, np.diff(market().to_numpy()) < 0]
    c[:, 4] = 100 + np.where(down, -4., 0.)                # 大盤跌的日子跌更多，突破前也有長黑
    vol[down, 4] = 3000.                                   # 下跌量較大
    if breakout:
        c[LAST:] = 112. * 1.01 ** np.arange(len(DAYS) - LAST)[:, None]
        vol[LAST] = 2500.
    o = np.vstack([c[:1], c[:-1]])
    h, l = np.maximum(o, c) * 1.002, np.minimum(o, c) * .998
    b = bars(o, h, l, c, vol)
    months = pd.date_range("2022-01-01", "2026-05-01", freq="MS")
    k = np.arange(len(months))
    grow = 100 * 2 ** (k / 12)
    peak = np.where(k >= len(k) - 12, 130., 100.)
    peak[-8] = 400.                                        # 近月年增三成，但不是 24 個月新高
    table = {"1101": grow, "1102": grow, "1103": peak, "1104": np.where(k >= len(k) - 12, 110., 100.), "1105": grow}
    sales = pd.concat([pd.DataFrame(dict(stock_id=s, revenue_month=months, revenue=v,
                                         available_date=months + pd.DateOffset(months=1, days=9))) for s, v in table.items()])
    y, y3 = [x.reindex(index=[g.sales_month(d) for d in DAYS], columns=IDS).to_numpy(copy=True)
             for x in g.growth_table(sales)]
    f = np.full((len(DAYS), n), 5000.)
    f[LAST - 3, 1] = np.nan                                # 往前第三天缺資料
    f[LAST, 2] = f[LAST - 4, 0] = -1.                      # 當天與往前第四天都不該影響
    s = dict(y=y, y3=y3, f_net=f, name=np.array([f"股{i}" for i in range(n)]), sector=np.array(["半導體業"] * n))
    return b, s, sales


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        for module, names in ((q, ("LOG", "WEEKS", "EVAL", "LATEST")), (fw, ("LOG",))):
            for name in names:
                p = patch.object(module, name, self.out / getattr(module, name).name)
                p.start()
                self.addCleanup(p.stop)
        pd.DataFrame(columns=fw.LOG_COLS).to_csv(fw.LOG, index=False, encoding="utf-8-sig")
        p = patch.object(q, "ETF", self.out / "0050.csv")
        p.start()
        self.addCleanup(p.stop)
        pd.DataFrame(dict(date=DAYS, adj_close=np.linspace(100, 110, len(DAYS)))).to_csv(q.ETF, index=False)

    def run_at(self, b, s, sales, twse, action, upto=None, **kw):
        """upto 只給到那一天為止的行情，模擬當晚的快取。"""
        if upto is not None:
            b, twse = b.iloc[:upto + 1], twse.iloc[:upto + 1]
            s = {k: v[:upto + 1] if v.ndim == 2 else v for k, v in s.items()}
        sales.to_csv(self.out / "sales.csv", index=False)
        with patch.object(fw.data, "load", return_value=(b, s)), patch.object(fw.rg, "load_twse", return_value=twse), \
                patch("builtins.print"):
            return action(folder=self.out, **kw)

    def scan(self, *args, now=datetime(2026, 6, 11, 21, 50, tzinfo=fw.TZ), upto=LAST, **kw):
        return self.run_at(*args, q.scan, upto=upto, now=now, **kw)


class TestWeeklyList(Case):
    def test_layers_and_filters(self):
        self.assertEqual(self.scan(*world(), market()), 3)
        log, week = pd.read_csv(q.LOG, dtype={"stock": str}), pd.read_csv(q.WEEKS).iloc[0]
        self.assertEqual(list(zip(log.stock, log.tier)), [("1101", 2), ("1103", 1), ("1102", 0)])
        self.assertEqual(set(log.action), {"buy"})
        self.assertTrue(log.genuine.all())
        self.assertTrue(pd.isna(log.foreign3[2]) and log.high24[2] == True)       # 缺外資資料留空白，不當成沒連買  # noqa: E712
        self.assertEqual(log.high24.astype(bool).tolist(), [True, False, True])
        self.assertEqual((week.breakouts, week.sales_ok, week.qualified, week.foreign3_unknown), (5, 4, 3, 1))
        x = q.signals(*world()[:2], market(), self.history(world()[2]), LAST)
        x = x[x.i == LAST].reset_index(drop=True)
        self.assertEqual(x.q.tolist(), [4, 4, 4, 4, 1])                          # 第五檔只差一項，門檻放寬就會混進來
        self.assertAlmostEqual(x.yoy3[3], 10)

    def test_a_closed_week_does_not_hide_the_breakouts(self):
        b, s, sales = world()
        keep = (DAYS < "2026-04-20") | (DAYS > "2026-04-24")                     # 像農曆年那樣整週休市
        b, twse = b[keep], market()[keep]
        s = {k: v[keep] if v.ndim == 2 else v for k, v in s.items()}
        self.assertEqual(self.scan(b, s, sales, twse, upto=LAST - 5), 3)
        self.assertEqual(pd.read_csv(q.WEEKS).breakouts.tolist(), [5])
        found = lambda **kw: q.signals(b.iloc[:LAST - 4], s, twse, self.history(sales), LAST - 5, **kw).stock.tolist()
        self.assertEqual(found(), IDS)
        self.assertEqual(found(closed="blank"), [])                              # 當初回測的算法

    def test_the_list_names_the_shapes_and_matches_the_record(self):
        b, s, sales = world()
        rows, week = q.week_list(b, s, LAST, market(), self.history(sales))      # 給了之後的行情也不能偷看
        self.assertEqual([(r["stock"], r["tier"], r["shapes"]) for r in rows],
                         [(k, t, "帶量長紅、上漲日量大、突破前沒長黑、大盤跌時抗跌") for k, t in (("1101", 2), ("1103", 1), ("1102", 0))])
        x = q.signals(b, s, market(), self.history(sales), LAST)
        self.assertEqual(x[(x.i == LAST) & (x.stock == "1105")].shapes.tolist(), ["帶量長紅"])
        self.scan(*world(), market())
        log = pd.read_csv(q.LOG, dtype={"stock": str})
        for k in ("stock", "action", "tier", "q", "close", "ext_pct", "vol_ratio", "yoy", "yoy3"):
            self.assertEqual(log[k].tolist(), [r[k] for r in rows], k)
        kept = pd.read_csv(q.WEEKS).iloc[0]
        self.assertEqual({k: kept[k] for k in week if k != "twse_last"}, {k: v for k, v in week.items() if k != "twse_last"})

    def test_below_season_line_is_recorded_but_not_bought(self):
        self.scan(*world(), market(up=False))
        log = pd.read_csv(q.LOG)
        self.assertEqual((set(log.action), set(log.reason)), ({"skip"}, {"加權在季線下"}))
        res = self.run_at(*world(), market(up=False), q.evaluate)
        self.assertEqual([np.median(f) for _, _, f in res["accounts"][:3]], [0, 0, 0])
        self.assertEqual(set(res["ev"].status), {"held"})                        # 沒買，但照樣對帳

    def test_recorded_list_is_bought_the_next_day(self):
        self.scan(*world(), market())
        res = self.run_at(*world(), market(), q.evaluate)
        self.assertEqual([np.median(f) for _, _, f in res["accounts"][:3]], [3, 3, 0])
        self.assertEqual((res["dates"][res["start"]], set(res["ev"].entry_day)), (DAYS[LAST], {"2026-06-12"}))
        c = world()[0].c.iloc[-1, 0]
        gain = c * .999 / (112 * 1.001) - .006 - 1
        self.assertAlmostEqual(res["ev"].base_net[0], 100 * gain, places=2)
        total, _ = q.performance(res["accounts"][0][1], res["start"])
        self.assertAlmostEqual(total[0], 100 * 3 * gain / 10, places=9)           # 三檔各佔一成
        self.assertAlmostEqual(q.performance(res["accounts"][3][1], res["start"])[0][0],
                               100 * (110 / np.linspace(100, 110, len(DAYS))[LAST] - 1), places=9)
        q.write_latest(res)
        text = q.LATEST.read_text(encoding="utf-8")
        self.assertIn("| 研究基準・15% 停利 | 3 |", text)
        self.assertNotIn("nan", text)

    def test_engine_two_is_compared_from_the_same_start(self):
        rows = [("2026-06-04", "E2", "1101", "buy", True), ("2026-06-11", "E2", "1102", "buy", True),
                ("2026-06-11", "E2", "1103", "skip", True), ("2026-06-11", "E1", "1104", "buy", True),
                ("2026-06-18", "E2", "1105", "buy", False)]
        pd.DataFrame(rows, columns=["signal_day", "engine", "stock", "action", "genuine"]).to_csv(fw.LOG, index=False)
        self.scan(*world(), market())
        res = self.run_at(*world(), market(), q.evaluate)
        self.assertEqual(np.median(res["accounts"][2][2]), 1)                     # 起點之前、跳過、底部名單、補登都不算

    def test_other_weekdays_record_nothing(self):
        b, s, sales = world()
        self.assertIsNone(self.scan(b, s, sales, market(), upto=LAST - 1))
        self.assertFalse(q.WEEKS.exists() or q.LOG.exists())

    def test_week_without_any_breakout_still_leaves_a_record_and_report(self):
        world_ = world(breakout=False)
        self.assertEqual(self.scan(*world_, market()), 0)
        self.assertEqual(pd.read_csv(q.WEEKS).qualified.tolist(), [0])
        q.write_latest(self.run_at(*world_, market(), q.evaluate))
        self.assertIn("還沒有合格名單", q.LATEST.read_text(encoding="utf-8"))
        empty = r20.signals(world_[0], market(), LAST - 1)
        self.assertEqual([str(empty[c].dtype)[:3] for c in "ij"], ["int", "int"])

    def test_recorded_week_is_never_changed(self):
        self.scan(*world(), market())
        before = q.LOG.read_bytes(), q.WEEKS.read_bytes()
        b, s, sales = world()
        s["y"][:, 3] = s["y3"][:, 3] = 50.                  # 事後修正讓第四檔也合格
        self.assertIsNone(self.scan(b, s, sales, market(up=False)))
        self.assertEqual((q.LOG.read_bytes(), q.WEEKS.read_bytes()), before)

    def test_late_records_do_not_count(self):
        self.scan(*world(), market(), now=datetime(2026, 6, 12, 9, 0, tzinfo=fw.TZ))
        self.assertFalse(pd.read_csv(q.LOG).genuine.any())
        res = self.run_at(*world(), market(), q.evaluate)
        self.assertEqual(res["accounts"], [])
        q.write_latest(res)
        self.assertIn("補登，不計入前瞻樣本", q.LATEST.read_text(encoding="utf-8"))
        q.write_latest(self.run_at(*world(), market(), q.evaluate, upto=LAST))
        self.assertIn("待隔日開盤", q.LATEST.read_text(encoding="utf-8"))

    def test_backfilled_week_does_not_replace_the_latest_one_in_the_report(self):
        self.scan(*world(), market())
        self.scan(*world(), market(), asof="2026-06-04")
        self.assertEqual(pd.read_csv(q.WEEKS).signal_day.tolist(), ["2026-06-11", "2026-06-04"])
        self.assertEqual(pd.read_csv(q.WEEKS).genuine.tolist(), [True, False])
        res = self.run_at(*world(), market(), q.evaluate)
        q.write_latest(res)
        self.assertIn("## 最近一次週四名單：2026-06-11（前瞻登錄）", q.LATEST.read_text(encoding="utf-8"))
        self.assertEqual(res["dates"][res["start"]], DAYS[LAST])

    def test_later_prices_cannot_change_an_earlier_list(self):
        b, s, sales = world()
        early = LAST - 5
        b.loc[DAYS[early], [("c", "1101"), ("h", "1101")]] = 111.
        b.loc[DAYS[early], ("vol", "1101")] = 2500.
        whole = q.signals(b, s, market(), self.history(sales), early)
        cut = {k: v[:early + 1] if v.ndim == 2 else v for k, v in s.items()}
        alone = q.signals(b.iloc[:early + 1], cut, market().iloc[:early + 1], self.history(sales), early)
        self.assertEqual(alone.stock.tolist(), ["1101"])
        pd.testing.assert_frame_equal(whole[whole.i == early].reset_index(drop=True), alone)

    def history(self, sales):
        sales.to_csv(self.out / "sales.csv", index=False)
        return q.sales_history(self.out)


def one_stock(close, opens=None):
    c = np.asarray(close, float)[:, None]
    o = np.vstack([c[:1], c[:-1]]) if opens is None else np.asarray(opens, float)[:, None]
    return bars(o, np.maximum(o, c) * 1.001, np.minimum(o, c) * .999, c, np.full_like(c, 1000.), DAYS[:len(c)], ["1101"])


class TestExits(unittest.TestCase):
    def settle(self, b, bear=None, action="buy", day=0):
        log = pd.DataFrame(dict(signal_day=[b.index[day].date().isoformat()], stock=["1101"], action=[action]))
        return q.settle(log, b, np.zeros(len(b), bool) if bear is None else bear)

    def test_wider_stop_only_after_thirty_percent(self):
        # 100 買進，收 135 後回落 16%：15% 停利隔天賣，放寬者續抱；再跌到 21% 才賣
        out, _ = self.settle(one_stock([100, 100, 120, 135, 113.4, 113.4, 106.6, 106.6, 106.6]))
        r = out.iloc[0]
        self.assertEqual((r.hit30_day, r.base_exit_day, r.wide_exit_day), (DAYS[3], DAYS[5], DAYS[7]))
        self.assertAlmostEqual(r.base_net, 100 * (113.4 * .999 / 100.1 - 1.006), places=9)
        self.assertAlmostEqual(r.wide_net, 100 * (106.6 * .999 / 100.1 - 1.006), places=9)
        # 最高只到 +28%：兩種停利相同
        r = self.settle(one_stock([100, 100, 120, 129, 108, 108, 108]))[0].iloc[0]
        self.assertTrue(pd.isna(r.hit30_day))
        self.assertEqual((r.base_exit_day, r.base_net), (r.wide_exit_day, r.wide_net))

    def test_latest_close_and_open_positions(self):
        out, legs = self.settle(one_stock([100, 100, 120, 135]))
        r = out.iloc[0]
        self.assertEqual((r.base_status, r.wide_status, r.hit30_day), ("open", "open", DAYS[3]))    # 今天收盤才滿三成也算
        self.assertEqual([len(p) for p in legs[0]], [3, 3])
        self.assertAlmostEqual(r.base_net, 100 * (135 * .999 / 100.1 - 1.006), places=9)
        # 最後一天開盤才賣掉，而且賣價等於收盤價：仍是已出場
        r = self.settle(one_stock([100, 100, 120, 100, 100]))[0].iloc[0]
        self.assertEqual((r.base_status, r.base_exit_day), ("closed", DAYS[4]))
        self.assertEqual(self.settle(one_stock([100, 100]), day=1)[0].status[0], "pending")

    def test_season_line_defence_only_for_bought_rows(self):
        b, bear = one_stock([100.] * 6), np.array([0, 0, 1, 0, 0, 0], bool)
        self.assertEqual(self.settle(b, bear)[0].base_exit_day[0], DAYS[3])
        self.assertEqual(self.settle(b, bear, "skip")[0].base_status[0], "open")

    def test_same_result_as_the_official_engine(self):
        rng = np.random.default_rng(37)
        reasons = set()
        for _ in range(60):
            c = 100 * np.exp(np.cumsum(rng.normal(.002, .04, 120)))
            b = one_stock(c, np.r_[c[0], c[:-1] * np.exp(rng.normal(0, .01, 119))])
            bear = rng.random(120) < .01
            r = self.settle(b, bear)[0].iloc[0]
            ref = fw.forward_outcome(g.market_arrays(b), b.c.to_numpy(), 0, 0, fw.E2_RULE, bear_exit=bear, trail=fw.E2_TRAIL)
            self.assertEqual(r.base_status, ref["status"])
            self.assertAlmostEqual(r.base_net, ref.get("net", ref.get("mark")), places=9)
            if ref["status"] == "closed":
                self.assertEqual(r.base_exit_day, b.index[ref["exit_i"]])
            reasons.add(ref.get("reason"))
        self.assertTrue({"trail_exit", "bear_exit"} <= reasons and reasons & {"stop", "gap_stop"}, reasons)


class TestAccount(unittest.TestCase):
    def test_matches_a_plain_simulation(self):
        rng = np.random.default_rng(5)
        days, n = 80, 40
        out = pd.DataFrame(dict(status="held", j=rng.integers(0, 12, n), entry=np.sort(rng.integers(11, 60, n))))
        out.loc[[3, 9], "status"] = "untradable"
        legs = [[np.r_[1 + np.cumsum(rng.normal(0, .03, rng.integers(2, 20)))]] for _ in range(n)]
        tier, use = rng.integers(0, 3, n), rng.random(n) < .9
        with patch.object(q, "SLOTS", 4), patch.object(q, "ORDERS", 6):
            eq, filled = q.account(out, legs, 0, tier, use, 10, days)
        crowded = 0
        for seed in range(6):
            u, cash, held, prev, count = np.random.default_rng(seed).random(n), 1., {}, 1., 0
            for d in range(11, days):
                ids = [k for k in range(n) if use[k] and out.status[k] == "held" and out.entry[k] == d]
                for k in sorted(ids, key=lambda k: -(2 * tier[k] + u[k])):
                    if len(held) >= 4 or cash < prev / 8 or out.j[k] in [out.j[h] for h in held]:
                        crowded += 1
                        continue
                    held[k] = min(prev / 4, cash)
                    cash -= held[k]
                    count += 1
                value = 0.
                for k in list(held):
                    age = d - out.entry[k]
                    if age == len(legs[k][0]) - 1:
                        cash += held.pop(k) * legs[k][0][age]
                    else:
                        value += held[k] * legs[k][0][age]
                prev = cash + value
                self.assertAlmostEqual(eq[seed, d], prev, places=10)
            self.assertEqual(filled[seed], count)
        self.assertGreater(crowded, 20)

    def test_new_rows_do_not_reshuffle_old_ones(self):
        out = pd.DataFrame(dict(status="held", j=[0, 1, 2, 3], entry=[2, 2, 2, 9]))
        legs = [[np.array([1., 1. + k / 10])] for k in range(4)]
        with patch.object(q, "SLOTS", 1), patch.object(q, "ORDERS", 30):
            short, _ = q.account(out.iloc[:3], legs[:3], 0, np.zeros(3), np.ones(3, bool), 1, 12)
            longer, _ = q.account(out, legs, 0, np.zeros(4), np.ones(4, bool), 1, 12)
        np.testing.assert_array_equal(short[:, :9], longer[:, :9])
        self.assertEqual(len(np.unique(short[:, 5])), 3)

    def test_performance_starts_from_the_first_recorded_close(self):
        total, dd = q.performance(np.array([5., 1., 1.2, .9, 1.1]), 1)
        self.assertAlmostEqual(total[0], 10)
        self.assertAlmostEqual(dd[0], -25)


CACHE = q.r27.CACHE / "2012-16_regular.pkl"


@unittest.skipUnless(CACHE.exists() and fw.data.CACHE.exists(), "這台電腦沒有歷史回測快取")
class TestAgainstResearch(unittest.TestCase):
    """2012–16 年的回測名單、層級與兩種停利，必須由前瞻程式原樣重現。"""
    def test_lists_layers_and_exits(self):
        dates, t0, old, paths, _, alts = pd.read_pickle(CACHE)
        b, s = fw.data.load("old")
        twse = fw.rg.load_twse()
        x = q.signals(b, s, twse, q.r21.sales_history(), t0, closed="blank")     # 當初的回測在整週休市後 12 週沒有突破
        i, j = x.i.to_numpy(int), x.j.to_numpy(int)
        x = x[x.on & x.sales_ok & (x.q >= 2) & g.market_arrays(b)[3][np.minimum(i + 1, len(b) - 1), j]]
        key = ["i", "stock"]
        x, old = x.sort_values(key).reset_index(drop=True), old.sort_values(key)
        self.assertEqual((x.i.tolist(), x.stock.tolist(), x.tier.tolist(), x.q.tolist()),
                         (old.i.tolist(), old.stock.tolist(), old.tier.tolist(), old.q.tolist()))
        pick = np.random.default_rng(37).choice(len(old), 250, replace=False)
        log = pd.DataFrame(dict(signal_day=dates[old.i.to_numpy()[pick]].strftime("%Y-%m-%d"), stock=old.stock.to_numpy()[pick],
                                action="buy"))
        _, legs = q.settle(log, b, fw.dual_below_ma60(b, s, twse))
        changed = 0
        for (base, wide), k in zip(legs, old.index[pick]):
            want = alts[(30, k)][2] if (30, k) in alts else paths[k]
            np.testing.assert_allclose(base, paths[k], rtol=0, atol=1e-10)
            np.testing.assert_allclose(wide, want, rtol=0, atol=1e-10)
            changed += len(base) != len(wide)
        self.assertGreater(changed, 10)


@unittest.skipUnless(fw.data.CACHE.exists(), "這台電腦沒有歷史回測快取")
class TestClosedWeeks(unittest.TestCase):
    def test_the_fix_only_adds_breakouts_in_the_weeks_after_a_closure(self):
        b, _ = fw.data.load("old")
        always = pd.Series(np.arange(len(b), dtype=float), index=b.index)
        old, new = (r20.signals(b, always, 60, closed=k)[["i", "stock"]] for k in ("blank", "skip"))
        both = new.merge(old, how="outer", indicator=True)
        self.assertEqual(set(both._merge), {"both", "left_only"})                # 只會多出名單，不會少
        weeks = b.index.to_series().resample("W-SUN").count()
        shut, added = weeks.index[weeks == 0], b.index[both.i[both._merge == "left_only"].unique()]
        self.assertGreater(len(added), 20)
        self.assertLessEqual(max(min((d - w).days for w in shut if w < d) for d in added), 12 * 7)


class TestNightlyOrder(unittest.TestCase):
    def test_official_records_are_finished_before_the_research_list(self):
        steps = []
        with patch("app.services.lin.lin_prediction_daily.daily", side_effect=lambda d: steps.append(("predictions", d))), \
                patch.object(fw, "refresh"), patch.object(fw, "scan", side_effect=lambda a: steps.append("scan") or ({"signal_day": "2026-12-24"}, None)), \
                patch.object(fw, "evaluate", side_effect=lambda: steps.append("evaluate")), \
                patch.object(fw, "write_latest", side_effect=lambda *a: steps.append("report")), \
                patch.object(q, "daily", side_effect=lambda a: steps.append(("research", a))), patch("builtins.print"):
            fw.main(["scan", "--asof", "2026-12-17"])
            fw.main(["daily"])
        self.assertEqual(steps, ["scan", "evaluate", "report", ("research", "2026-12-17"),
                                 "scan", "evaluate", "report", ("research", None), ("predictions", "2026-12-24")])

    def test_failure_is_reported_after_the_official_records(self):
        done = []
        with patch.object(fw, "refresh"), patch.object(fw, "scan", return_value=({}, None)), patch.object(fw, "evaluate"), \
                patch.object(fw, "write_latest", side_effect=lambda *a: done.append(True)), \
                patch.object(q, "daily", side_effect=ValueError("壞資料")), patch("builtins.print"), patch("traceback.print_exc"):
            with self.assertRaises(SystemExit) as error:
                fw.main(["daily"])
        self.assertEqual(done, [True])
        self.assertIn("雙引擎前瞻紀錄已完成", str(error.exception.code))


if __name__ == "__main__":
    unittest.main()
