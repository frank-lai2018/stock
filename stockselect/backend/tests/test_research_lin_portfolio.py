import research  # noqa: F401
import unittest

import numpy as np
import pandas as pd

import research_lin_forward as fw
import research_lin_growth as g
import research_lin_portfolio as pf


def table(rows):
    """rows: (engine, j, prio, entry, exit, path)。回傳 run_account 需要的表與路徑清單。"""
    c = pd.DataFrame([dict(engine=e, i=s - 1, j=j, prio=p, entry=s, exit=x, closed=True, ret=path[-1] - 1,
                           robust=(j % 2 == 0))
                      for e, j, p, s, x, path in rows])
    return c, [np.asarray(r[5], float) for r in rows]


def run(rows, T=10, slots=2, mode="random", seed=0, engines=("E1", "E2")):
    c, paths = table(rows)
    return pf.run_account(c, paths, T, slots, np.random.default_rng(seed), mode, engines)


class TestAccount(unittest.TestCase):
    def test_equity_math_and_slot_size(self):
        eq, fills = run([("E1", 0, 0, 2, 3, [1.1, 1.2])], slots=2)
        self.assertEqual([round(a, 10) for _, _, a in fills], [0.5])
        np.testing.assert_allclose(eq, [1, 1, 1.05, 1.1, 1.1, 1.1, 1.1, 1.1, 1.1, 1.1])

    def test_slot_limit_and_research_rank(self):
        rows = [("E1", 0, 0, 1, 5, [1.0] * 5), ("E1", 1, 3, 1, 5, [1.0] * 5), ("E1", 2, 1, 1, 5, [1.0] * 5)]
        for seed in range(20):
            _, fills = run(rows, slots=2, mode="rank", seed=seed)
            self.assertEqual(sorted(ci for ci, _, _ in fills), [1, 2])      # 優先序 3、1 勝過 0
        picked = {tuple(sorted(ci for ci, _, _ in run(rows, slots=2, seed=s)[1])) for s in range(30)}
        self.assertGreater(len(picked), 1)                                # 隨機挑選會換組合

    def test_freed_slot_only_usable_next_day(self):
        rows = [("E1", 0, 0, 1, 3, [1.0, 1.0, 1.0]),
                ("E2", 1, 0, 3, 6, [1.0] * 4),      # 第 3 天與出場同日，空位尚未釋出
                ("E2", 2, 0, 4, 6, [1.0] * 3)]
        _, fills = run(rows, slots=1)
        self.assertEqual([(ci, t) for ci, t, _ in fills], [(0, 1), (2, 4)])

    def test_same_stock_not_bought_twice_while_held(self):
        rows = [("E1", 7, 0, 1, 4, [1.0] * 4), ("E2", 7, 0, 2, 5, [1.0] * 4), ("E2", 7, 0, 5, 6, [1.0] * 2)]
        _, fills = run(rows, slots=5)
        self.assertEqual([ci for ci, _, _ in fills], [0, 2])

    def test_half_slot_minimum_and_engine_filter(self):
        # 單格帳戶：第一筆用掉全部現金，第二筆在第 2 天現金為 0（不足半格）不買
        rows = [("E1", 0, 0, 1, 3, [1.0, 1.0, 1.0]), ("E1", 1, 0, 2, 4, [1.0] * 3)]
        _, fills = run(rows, slots=1)
        self.assertEqual([ci for ci, _, _ in fills], [0])
        _, fills = run(rows, slots=1, engines=("E2",))
        self.assertEqual(fills, [])

    def test_robust_engine_one_variant(self):
        # j 為偶數者標為穩健版訊號；E1r 只收這些引擎一訊號，引擎二不受影響
        rows = [("E1", 0, 0, 1, 3, [1.0] * 3), ("E1", 1, 0, 1, 3, [1.0] * 3), ("E2", 3, 0, 1, 3, [1.0] * 3)]
        c, _ = table(rows)
        self.assertEqual(pf.engine_mask(c, ("E1r",)).tolist(), [True, False, False])
        self.assertEqual(pf.engine_mask(c, ("E1r", "E2")).tolist(), [True, False, True])
        _, fills = run(rows, slots=5, engines=("E1r", "E2"))
        self.assertEqual(sorted(ci for ci, _, _ in fills), [0, 2])

    def test_e1_cap_reserves_slots_for_e2_and_releases_after_exit_day(self):
        rows = [
            ("E1", 0, 3, 1, 3, [1.0, 1.0, 1.0]),   # 第 1 天買進第 1 檔 E1，第 3 天收盤出場
            ("E1", 1, 2, 1, 4, [1.0] * 4),         # 同日第 2 檔 E1 因上限 1 檔被跳過
            ("E2", 2, 0, 1, 4, [1.0] * 4),         # 同日 E2 仍可使用剩餘空位與資金
            ("E1", 3, 3, 3, 5, [1.0] * 3),         # 第 3 天開盤舊 E1 尚未出場，仍受上限阻擋
            ("E1", 4, 3, 4, 5, [1.0] * 2),         # 第 4 天開盤額度釋出，可再買 E1
        ]
        c, paths = table(rows)
        _, fills = pf.run_account(c, paths, 7, 3, np.random.default_rng(0), "rank", e1_cap=1)
        self.assertEqual([(ci, t) for ci, t, _ in fills], [(0, 1), (2, 1), (4, 4)])
        _, only_e2 = pf.run_account(c, paths, 7, 3, np.random.default_rng(0), "rank", e1_cap=0)
        self.assertEqual([(ci, t) for ci, t, _ in only_e2], [(2, 1)])

    def test_seg_metrics(self):
        dates = pd.bdate_range("2020-01-01", periods=5)
        eq = np.array([1.0, 1.2, 0.9, 1.0, 1.1])
        m = pf.seg_metrics(eq, dates, "2020-01-02", "2021-01-01")
        self.assertAlmostEqual(m["total"], 10.0)
        self.assertAlmostEqual(m["mdd"], (0.9 / 1.2 - 1) * 100)
        self.assertEqual(pf.worst_drawdown(eq, dates)["recover"], "")


class TestPaths(unittest.TestCase):
    def test_paths_match_backtest_outcome(self):
        rng = np.random.default_rng(7)
        c = 100 * np.exp(np.cumsum(rng.normal(0, 0.04, (120, 2)), axis=0))
        dates = pd.bdate_range("2020-01-01", periods=120)
        ids = ["A", "B"]
        o = np.vstack([c[:1], c[:-1]])
        parts = {"o": o, "h": np.maximum(o, c) * 1.01, "l": np.minimum(o, c) * 0.99, "c": c}
        b = pd.concat({k: pd.DataFrame(v, index=dates, columns=ids) for k, v in parts.items()}
                      | {"amt": pd.DataFrame(3e7, index=dates, columns=ids),
                         "vol": pd.DataFrame(1e3, index=dates, columns=ids)}, axis=1)
        arrays, close = g.market_arrays(b), b.c.to_numpy()
        cands = pd.DataFrame(dict(engine="E1", i=[5, 30, 119], j=[0, 1, 0], prio=0))
        t, paths = pf.trade_paths(cands, arrays, close)
        self.assertEqual(len(t), 2)                                        # 最後一天的訊號尚無法進場
        for r, p in zip(t.itertuples(), paths):
            ref = fw.forward_outcome(arrays, close, r.i, r.j)
            self.assertEqual(len(p), r.exit - r.entry + 1)
            if ref["status"] == "closed":
                self.assertAlmostEqual(p[-1], 1 + ref["net"] / 100)
            else:
                self.assertEqual(r.exit, 119)
                self.assertAlmostEqual((p[-1] - 1) * 100, ref["mark"])


if __name__ == "__main__":
    unittest.main()
