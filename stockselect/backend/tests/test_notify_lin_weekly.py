import copy
import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from unittest.mock import patch

import notify_lin_weekly as nw

THURSDAY = "2026-12-31"
AUTH = ("fake-token-for-unit-tests", "U" + "a" * 32)


def page(above=True, bear_days=0, official=2, base=3):
    """網頁那一份資料裡，推播用得到的部分。"""
    e2 = [dict(engine="E2", stock=f"110{k}", name=f"正{k}", close=1234.56, yoy3=48.06, seed=k == 0, order=None) for k in range(official)]
    q = [dict(engine="Q", stock=f"220{k}", name=f"研{k}", close=50., yoy3=21., q=4 - k % 3, order=nw.screen.fq.TIER[2 - min(k, 2)]) for k in range(base)]
    return dict(as_of=THURSDAY, rows=e2 + q, strategies=[dict(id=k, state="運作中") for k in ("E1", "E2", "Q")],
                market=dict(above_ma60=above, taiex=38040.02, taiex_ma60=42644.99, bear_exit=bear_days > 0, bear_days=bear_days))


class TextTest(unittest.TestCase):
    def test_says_whether_the_market_allows_buying(self):
        lines = nw.render(page()).split("\n")
        self.assertEqual(lines[:3], ["📋 強哥週四名單 2026-12-31", "大盤：可以買 ✅", "加權 38,040，在季線 42,645 上面"])
        self.assertNotIn("不買", "\n".join(lines))
        lines = nw.render(page(above=False)).split("\n")
        self.assertEqual(lines[1:3], ["大盤：現在不要買 ⛔", "加權 38,040，在季線 42,645 下面，名單只做紀錄"])
        self.assertIn("【正式策略｜AI 硬體週線突破】2 檔（不買）", lines)
        self.assertIn("【研究基準｜電子股週線突破，觀察中】3 檔（不買）", lines)

    def test_sell_all_is_new_or_old(self):
        self.assertIn("今天剛成立，照這兩套買的，下一個交易日開盤全賣", nw.render(page(False, 1)))
        self.assertIn("已經 40 個交易日，照這兩套買的應該都賣掉了", nw.render(page(False, 40)))
        self.assertNotIn("加權和電子股平均都在季線下", nw.render(page(False)))

    def test_two_lists_with_buying_order_and_shapes(self):
        text = nw.render(page())
        self.assertIn("・★正0 1100｜收 1,234.6｜營收 +48%\n・正1 1101｜收 1,234.6｜營收 +48%\n", text)
        self.assertIn("先買順序一（外資連買＋營收創高）\n・研0 2200｜收 50.0｜營收 +21%｜型態 4/4\n"
                      "先買順序二（外資連買）\n・研1 2201｜收 50.0｜營收 +21%｜型態 3/4\n先買順序三\n・研2 2202｜", text)
        self.assertIn("★ 核心或受惠股", text)
        for words in ("每套最多十檔、每檔一成", "同一順序不分先後", "跌 20% 停損", "低 15%", "全賣", "買了請記到交易帳", "觀察", "不是投資建議"):
            self.assertIn(words, text)

    def test_empty_lists_and_a_failed_baseline(self):
        text = nw.render(page(official=0, base=0))
        self.assertIn("【正式策略｜AI 硬體週線突破】這週沒有", text)
        self.assertIn("【研究基準｜電子股週線突破，觀察中】這週沒有", text)
        self.assertNotIn("★", text)
        data = page(base=0)
        data["strategies"][2]["state"] = "這次算不出來"
        self.assertIn("觀察中】這次算不出來", nw.render(data))

    def test_a_busy_week_fits_in_one_message(self):
        text = nw.render(page(official=20, base=60))
        self.assertEqual(text, nw.line_notify.fit_text(text))
        self.assertEqual(text.count("先買順序三"), 1)


class SendTest(unittest.TestCase):
    def run_main(self, *args, data=None, error=None, today=THURSDAY, closed=None, auth=AUTH):
        """回傳 (結束碼, 送出的 (識別, 內容), 畫面上的字)。"""
        sent = []
        now = datetime.fromisoformat(today + "T21:50:00+08:00")

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return now
        out = io.StringIO()
        with patch.object(nw, "datetime", Clock), patch.object(nw.line_notify, "credentials", return_value=auth), \
             patch.object(nw.screen, "report", side_effect=error, return_value=data or page()), \
             patch.object(nw.notification_calendar, "closed_reason", return_value=closed), \
             patch.object(nw.line_notify, "send_once", side_effect=lambda key, text, auth: sent.append((key, text)) or dict(message="已接受")), \
             redirect_stdout(out), redirect_stderr(out):
            code = nw.main(list(args))
        return code, sent, out.getvalue()

    def test_sends_the_list_once_a_week(self):
        code, sent, _ = self.run_main("--date", THURSDAY)
        self.assertEqual((code, sent), (0, [(f"weekly/{THURSDAY}/lin/{nw.screen.VERSION}", nw.render(page()))]))
        self.assertEqual(self.run_main()[1], sent)                                # 識別相同，重跑由 send_once 擋下

    def test_stays_silent(self):
        for name, args, kw in (("not Thursday", (), dict(today="2026-12-30")), ("another day", ("--date", "2026-12-24"), {}),
                               ("no credentials", (), dict(auth=None)), ("preview", ("--dry-run",), {}),
                               ("closed", (), dict(error=ValueError("沒有行情"), closed="國定假日"))):
            with self.subTest(name):
                code, sent, _ = self.run_main(*args, **kw)
                self.assertEqual((code, sent), (0, []))
        code, _, shown = self.run_main("--dry-run", "--date", "2026-12-24", today="2026-12-26", auth=None)
        self.assertIn("強哥週四名單", shown)                                       # 預覽不看今天是哪一天，也不需要 LINE 設定

    def test_old_data_is_never_sent_as_this_weeks_list(self):
        stale = copy.deepcopy(page())
        stale["market"]["above_ma60"] = None
        for words, kw in (("行情還沒有更新到今天", dict(error=ValueError("沒有行情"))), ("行情還沒有更新到今天", dict(error=FileNotFoundError())),
                          ("加權指數還沒有更新到今天", dict(data=stale)), ("名單算不出來（KeyError）", dict(error=KeyError("x")))):
            with self.subTest(words):
                code, sent, _ = self.run_main(**kw)
                self.assertEqual(code, 2)
                self.assertEqual(sent[0][0], f"weekly-failure/{THURSDAY}/lin")
                self.assertIn(words, sent[0][1])
                self.assertNotIn("正式策略", sent[0][1])

    def test_errors_do_not_reveal_settings(self):
        with patch.object(nw, "render", side_effect=RuntimeError("secret")):
            code, sent, shown = self.run_main()
        self.assertEqual((code, sent), (1, []))
        self.assertIn("RuntimeError", shown)
        self.assertNotIn("secret", shown)


if __name__ == "__main__":
    unittest.main()
