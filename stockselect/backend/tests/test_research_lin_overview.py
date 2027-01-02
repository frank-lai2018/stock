import research  # noqa: F401
import csv
import re
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_overview as o
from research_lin_round62_audit import TODAY, company, seen, trade


class TradesTest(unittest.TestCase):
    def test_counted_once_for_every_account(self):
        t = pd.DataFrame(dict(ret=[50., -10, 20, 0], held=[40, 5, 30, 7], accounts=[1, 5, 3, 1]))
        got = o.counted(t)
        self.assertEqual({k: round(float(v), 6) for k, v in got.items()}, dict(trades=10 / o.N, win=40, gain=27.5, loss=round(-50 / 6, 6), mean=6, held=6, best=round(100 * 50 / 110, 6)))

    def test_saved_statistics(self):
        """The saved table, worked out once more from the single trades with plain lists."""
        s, t = o.read("signals", dtype=dict(stock=str)), o.read("trades").set_index(["who", "segment"])
        self.assertEqual(len(t), 4)
        for (who, key), g in s.groupby(["who", "segment"]):
            ret = sorted((r for r, n in zip(g.ret, g.accounts) for _ in range(n)), reverse=True)
            won, lost = [r for r in ret if r > 0], [r for r in ret if r <= 0]
            want = dict(trades=len(ret) / 200, win=100 * len(won) / len(ret), gain=sum(won) / len(won), loss=sum(lost) / len(lost), mean=sum(ret) / len(ret), best=100 * sum(ret[:len(ret) // 10]) / sum(won))
            for k, v in want.items():
                self.assertAlmostEqual(t.loc[(who, key), k], v, places=5, msg=f"{who} {key} {k}")
            self.assertTrue(g.accounts.between(1, 200).all() and not g.duplicated(["stock", "bought"]).any())

    def test_every_trade_from_the_prices(self):
        """Purchase, sale and return of every saved trade, followed day by day with the second program of round 62."""
        s = o.read("signals", dtype=dict(stock=str), parse_dates=["bought", "sold"])
        for key, g in s.groupby("segment"):
            m = seen(company("Q", key), TODAY | dict(day=3))
            day, stock = {d: k for k, d in enumerate(m.days)}, {str(v): k for k, v in enumerate(m.ids)}
            wrong = []
            each = g.drop_duplicates(["stock", "bought"])
            self.assertGreater(len(each), 400)
            for r in each.itertuples():
                i = day[r.bought] - 1
                self.assertEqual(m.days[i].weekday(), 3)
                path, ended = trade(m, i, stock[r.stock], TODAY, True, True)
                if not ended or m.days[i + len(path)] != r.sold or len(path) - 1 != r.held or abs(100 * (path[-1] - 1) - r.ret) > 1e-6:
                    wrong.append((r.stock, r.bought, r.ret, 100 * (path[-1] - 1)))
            self.assertEqual(wrong, [], key)
            self.assertEqual(g.groupby(["stock", "bought"]).ret.agg(lambda v: v.max() - v.min()).max(), 0)          # both rule sets sell a stock the same way


class PageTest(unittest.TestCase):
    def text(self, kind=".md"):
        return o.REPORT.with_suffix(kind).read_text(encoding="utf8")

    def saved(self, path, *keys):
        with open(o.OUT.parent / path, encoding="utf-8-sig", newline="") as file:
            return {tuple(r[k] for k in keys): r for r in csv.DictReader(file)}

    def test_matches_the_saved_results(self):
        with tempfile.TemporaryDirectory() as folder:
            o.page(Path(folder) / "again")
            for kind in (".md", ".html"):
                self.assertEqual((Path(folder) / ("again" + kind)).read_text(encoding="utf8"), self.text(kind))
        self.assertNotIn("<section", self.text(".html"))

    def test_links_exist(self):
        links = re.findall(r"\]\(([^)]+)\)", self.text())
        self.assertGreater(len(links), 20)
        for x in links:
            self.assertTrue((o.REPORT.parent / x).exists(), x)
        for n, x in re.findall(r"\[(\d+)\]\(lin_round(\d+)_", self.text()):
            self.assertEqual(n, x)

    def test_bars(self):
        """One bar a row on one scale; a number that would hide the line of 0050 stands behind it."""
        text = o.bars([("甲", 10.2, -48.2, True), ("乙", 19.3, -28.9, False), ("丙", 22.4, -30.6, False)], 21.3, -34.)
        rows = re.findall(r'<span>([^<]+)</span><i( class=plain)? title="([^"]+)"><u style="left:([\d.]+)%"></u><b style="width:([\d.]+)%"></b><em( style="margin-left:calc\(([\d.]+)% \+ 8px\)")?>([^<]+)</em></i>', text)
        self.assertEqual([(r[0], bool(r[1]), r[3], r[4], r[6], r[7]) for r in rows], [("甲", True, "62.6", "30.0", "", "10%　最多跌 48%"), ("乙", False, "62.6", "56.8", "5.9", "19%　最多跌 29%"), ("丙", False, "62.6", "65.9", "", "22%　最多跌 31%")])
        self.assertEqual(rows[1][2], "乙：每年大約 19%，最多跌 29%")
        self.assertIn('<small style="left:62.6%">0050 含息 21%，最多跌 34%</small>', text)
        with self.assertRaises(AssertionError):
            o.bars([("甲", 25., -48., True)], 21.3, -34.)

    def test_numbers_in_words(self):
        """Every number on the page, looked up again in the saved tables."""
        text, F = self.text(), "2017-26"
        v, a = self.saved("lin_round62/verdict.csv", "who", "key"), self.saved("lin_round62/answers.csv", "key")
        w, s = self.saved("lin_round62/whole.csv", "who", "segment"), self.saved("lin_round62/short.csv", "who", "segment")
        way, one, t = self.saved("lin_round61/by_way.csv", "who", "way", "segment"), self.saved("lin_round60/alone.csv", "rule", "number", "segment"), self.saved("lin_overview/trades.csv", "who", "segment")
        etf = {k[0]: r for k, r in self.saved("lin_round52/etf.csv", "segment").items()}
        E, O = "electronics", "others"
        for name, r, x, y in (("隨便買電子股", w[E, F], "none", "none_mdd"), ("研究基準", way["Q", "week", F], "cagr", "mdd"), ("正式策略", way["E2", "week", F], "cagr", "mdd"), ("同一套規則，換成非電子股", w[O, F], "all", "all_mdd"), ("0050 含息", etf[F], "etf", "etf_mdd")):
            self.assertIn(f"| {name} | {float(r[x]):.0f}% | −{-float(r[y]):.0f}% |", text)
        self.assertIn(f"研究基準是每年 {float(one['Q', 'now', F]['cagr']):.0f}%，正式策略是 {float(one['E2', 'now', F]['cagr']):.0f}%", text)
        sure = lambda k: a[(k,)]["answer"] == "怎麼換都有用"
        gain, fall = (lambda k: f"{float(v[E, k]['gain']):.1f}"), (lambda k: f"{float(v[E, k]['fall_2017-26']):.1f}")
        for line, k in (("| 2. 突破 | 收盤高過前 12 週最高價，當週收紅 |", "breakout"), ("| 3. 營收成長 | 最近一個月比去年同月多，近三個月合計多 20% 以上 |", "revenue"), ("| 5. 先買誰 | 外資連買三天又營收創兩年新高的最先，其次是外資連買三天的 |", "order")):
            self.assertTrue(sure(k))
            self.assertIn(f"{line} **怎麼換都有用**，每年多 {gain(k)} 點 |", text)
        self.assertEqual(text.count("**怎麼換都有用**"), sum(sure(k) for k, in a))
        self.assertIn(f"大盤跌時比大盤強 | 看不出來，每年只多 {gain('pattern')} 點 |", text)
        self.assertIn(f"| 1. 看大盤 | 加權在季線（60 日線）上才買 | 看不出多賺；最大回檔淺 {fall('above')} 點 |", text)
        self.assertIn(f"| 6. 續抱 | 跌 20% 停損；收盤比買進後最高的收盤價低 15%，隔天賣 | 最大回檔淺 {fall('trail')} 點；多賺只在非電子股過關 |", text)
        self.assertIn(f"| 7. 全部賣 | 加權和電子股平均都跌破季線，隔天全賣 | 看不出多賺；最大回檔淺 {fall('weak')} 點 |", text)
        self.assertIn(f"拿掉第 4 和第 7 條，每年少 {-float(s[E, F]['change']):.1f} 點，最大回檔深 {-float(s[E, F]['deeper']):.1f} 點", text)
        self.assertEqual(s[E, F]["rules"], "breakout、revenue、order、above、trail")
        for who in ("Q", "E2"):                                                                      # the same words fit both rule sets
            r = {k: float(t[who, F][k]) for k in ("win", "gain", "loss", "best")}
            self.assertTrue(4 < r["win"] / 10 < 5 and abs(r["best"] - 200 / 3) < 2)
            self.assertIn(f"賺的平均 {r['gain']:.0f}%，賠的平均 {-r['loss']:.0f}%", text)
        self.assertIn(f"2017 到 2026 年只有 {float(w[E, F]['ahead']):.0f}% 的組贏過它；2024 年以後只有 {float(w[E, '2024-26']['ahead']):.0f}%", text)
        self.assertIn(f"換成非電子股，每年只剩大約 {float(w[O, F]['all']):.0f}%", text)
        self.assertIn(f"正式策略的 {float(way['E2', 'week', F]['cagr']):.0f}% 可能還偏高", text)

    def test_his_stocks_before_he_says_so(self):
        """Counted again from the places his purchases had on the list of the evening before."""
        d, text = o.r74.read("tests"), self.text()
        d = d[(d.kind == "slip") & (d.way == "no_chips")]
        for name, x in (("全部", d), ("近 20 場標過的", d[d.named]), ("更早以前標過的", d[d.ever & ~d.named]), ("從沒標過的", d[~d.ever])):
            self.assertIn(f"| {name} | {100 * (x.position <= 20).mean():.0f}%", text)

    def test_numbers_of_the_rules(self):
        """The rules on the page are those of the programs."""
        now, text = o.r61.NOW, self.text()
        self.assertEqual((now["weeks"], now["growth"], now["stop"], now["trail"], now["slots"], now["market"], now["line"], now["amount"], now["traits"], now["foreign"], now["high"]), (12, 20, 20, 15, 10, 60, 50, 20, 2, 3, 24))
        for words in ("每檔一成資金，最多十檔，一次買足", "20 日平均成交金額 2,000 萬以上的電子股，收盤要在 50 日線上", "四項至少兩項", "200 檔 AI 名單"):
            self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
