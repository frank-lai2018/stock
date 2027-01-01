import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

import notify_lin_exits as nx
from app.services.lin import lin_exits

DAYS = [date(2026, 12, 24), date(2026, 12, 28), date(2026, 12, 29)]
TODAY = DAYS[-1]
AUTH = ("fake-token-for-unit-tests", "U" + "a" * 32)


def held(stock, since=None, day=date(2026, 12, 1), why="收 85，比買價 100 低 15.0%", lists=(), shares=1000., last=TODAY):
    return dict(user=1, stock=stock, name="甲" + stock, day=day, shares=shares, state="sell" if since else "hold", since=since, why=why if since else "", lists=list(lists), notes=[], last_day=last)


def checked(*rows, as_of=TODAY, market=TODAY, days=DAYS):
    return dict(version=lin_exits.VERSION, as_of=as_of, days=list(days), market=dict(checked=market, weak=False), rows=list(rows), not_checked=[])


class TextTest(unittest.TestCase):
    def test_what_to_sell_tomorrow(self):
        a, b = held("1101", TODAY, shares=3000.), held("1101", TODAY, day=date(2026, 12, 3), lists=["12/24 正式策略"])
        c = held("1102", TODAY, why="加權和電子股平均都在季線下")
        lines = nx.render(checked(a, b, c), [a, b, c], []).split("\n")
        self.assertEqual(lines[:5], ["🔔 強哥規則賣出提醒 2026-12-29", "", "【下一個交易日開盤賣】",
                                     "・甲1101 1101｜12/01、12/03 買 4,000 股｜收 85，比買價 100 低 15.0%｜12/24 正式策略名單",
                                     "・甲1102 1102｜12/01 買 1,000 股｜加權和電子股平均都在季線下"])
        text = "\n".join(lines)
        for words in ("買價的八成", "低 15%", "都在季線下，任何一條成立就賣", "盤中不會提醒", "賣了請記到交易帳", "週四名單上的", "不是投資建議"):
            self.assertIn(words, text)
        self.assertNotIn("前幾天", text)
        self.assertNotIn("更早", text)
        self.assertNotIn("寫了名單的", nx.render(checked(c), [c], []))

    def test_reminded_again_and_long_overdue(self):
        a, b, c = held("1101", DAYS[1]), held("1102", date(2026, 5, 19), day=date(2025, 12, 30)), held("1102", date(2025, 12, 31), day=date(2025, 12, 30))
        text = nx.render(checked(a, b, c), [a], [b, c])
        self.assertIn("【前幾天就該賣，交易帳上還沒賣】\n・甲1101 1101｜12/01 買 1,000 股｜12/28 收 85，比買價 100 低 15.0%", text)
        self.assertNotIn("下一個交易日開盤賣", text)
        self.assertIn("更早就該賣、還在交易帳上的有 1 檔：甲1102（2025/12/31 起）", text)

    def test_first_message_and_warnings(self):
        text = nx.render(checked(held("1101"), held("1101"), held("1102")), [], [], first=True, warnings=["大盤沒有檢查"])
        self.assertIn("檢查交易帳上的 2 檔股票，有新的該賣才會通知", text)
        self.assertIn("⚠️ 大盤沒有檢查", text)

    def test_a_bad_day_for_many_stocks_fits(self):
        rows = [held(str(1100 + k), TODAY) for k in range(40)]
        text = nx.render(checked(*rows), rows, [])
        self.assertEqual(text, nx.line_notify.fit_text(text))


class MissingTest(unittest.TestCase):
    def test_market_data_too_old(self):
        self.assertEqual(nx.missing(checked(held("1101"))), (False, []))
        self.assertEqual(nx.missing(checked(held("1101"), market=DAYS[0])), (True, ["大盤轉弱這一條今晚沒有檢查，資料只到 12/24"]))
        self.assertEqual(nx.missing(checked(held("1101"), market=None)), (True, ["大盤轉弱這一條今晚沒有檢查，資料讀不到"]))
        self.assertEqual(nx.missing(checked(held("1101", TODAY), market=None)), (False, []))          # 已經該賣，不必再說

    def test_a_halted_stock_is_told_once(self):
        self.assertEqual(nx.missing(checked(held("1101", last=DAYS[1]), held("1102"))), (False, ["今天沒有行情，沒有檢查：甲1101 1101"]))
        self.assertEqual(nx.missing(checked(held("1101", last=DAYS[0]))), (False, []))
        self.assertEqual(nx.missing(checked(held("1101", TODAY, last=DAYS[1]))), (False, []))


class SendTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.memory = Path(folder.name) / "inside" / "lin_exits.json"

    def remember(self, start=date(2026, 12, 1), **told):
        nx.remember(self.memory, start, told)

    def saved(self):
        return json.loads(self.memory.read_text(encoding="utf-8")) if self.memory.exists() else None

    def run_main(self, *args, data=None, error=None, today=TODAY, closed=None, auth=AUTH, status="accepted", failure=None):
        """回傳 (結束碼, 送出的 (識別, 內容), 畫面上的字)。"""
        sent, asked, now, out = [], [], datetime.fromisoformat(f"{today}T21:50:00+08:00"), io.StringIO()

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return now

        def send(key, text, auth):
            if failure:
                raise failure
            sent.append((key, text))
            return dict(status=status, message="已接受")
        with patch.object(nx, "datetime", Clock), patch.object(nx, "MEMORY", self.memory), patch.object(nx.line_notify, "credentials", return_value=auth), \
             patch.object(lin_exits, "report", side_effect=lambda **q: asked.append(q) or (copy.deepcopy(data or checked()) if error is None else (_ for _ in ()).throw(error))), \
             patch.object(nx.notification_calendar, "closed_reason", return_value=closed), patch.object(nx.line_notify, "send_once", side_effect=send), \
             redirect_stdout(out), redirect_stderr(out):
            code = nx.main(list(args))
        self.asked = asked
        return code, sent, out.getvalue()

    def test_first_evening_lists_what_is_overdue_and_only_once(self):
        data = checked(held("1101", date(2026, 5, 19)), held("1102"))
        code, sent, _ = self.run_main(data=data)
        self.assertEqual((code, len(sent), sent[0][0]), (0, 1, "exits/2026-12-29/lin/lin-exits-v1"))
        self.assertIn("從今天起", sent[0][1])
        self.assertIn("甲1101（05/19 起）", sent[0][1])
        self.assertEqual(self.saved(), dict(start="2026-12-24", told={}))
        self.assertEqual(self.asked, [dict(until=TODAY)])                          # 沒有指定使用者：只看管理者的交易帳
        code, sent, shown = self.run_main(data=data)
        self.assertEqual((code, sent), (0, []))
        self.assertIn("沒有新的該賣", shown)

    def test_reminds_three_evenings_and_stops(self):
        self.remember()
        data = checked(held("1101", TODAY))
        for count in (1, 2, 3):
            self.assertEqual(len(self.run_main(data=data)[1]), 1)
            self.assertEqual(self.saved(), dict(start="2026-12-01", told={"1/1101/2026-12-01/2026-12-29": count}))
        self.assertEqual(self.run_main(data=data)[1], [])

    def test_stops_when_the_sale_is_recorded(self):
        self.remember()
        self.run_main(data=checked(held("1101", TODAY), held("1102", TODAY)))
        code, sent, _ = self.run_main(data=checked(held("1102", TODAY)))
        self.assertNotIn("1101", sent[0][1])
        self.assertEqual(self.saved()["told"], {"1/1102/2026-12-01/2026-12-29": 2})
        self.assertEqual(self.run_main(data=checked())[1], [])

    def test_nights_without_the_computer_are_made_up(self):
        self.remember()
        late = checked(held("1101", date(2026, 12, 15)))
        self.assertIn("【前幾天就該賣，交易帳上還沒賣】\n・甲1101 1101｜12/01 買 1,000 股｜12/15 收 85", self.run_main(data=late)[1][0][1])
        self.remember(start=date(2026, 12, 16))
        self.assertEqual(self.run_main(data=late)[1], [])                          # 開始提醒以前的不補

    def test_overdue_stocks_are_named_when_there_is_something_new(self):
        self.remember(**{"1/1103/2026-12-01/2026-12-10": 3})
        text = self.run_main(data=checked(held("1101", TODAY), held("1102", date(2026, 5, 19)), held("1103", date(2026, 12, 10))))[1][0][1]
        self.assertIn("更早就該賣、還在交易帳上的有 2 檔：甲1102（05/19 起）、甲1103（12/10 起）", text)

    def test_nothing_is_remembered_unless_line_accepted_it(self):
        self.remember()
        before = self.saved()
        for q in (dict(status="duplicate"), dict(status="busy"), dict(failure=nx.line_notify.NotificationError("額度用完"))):
            self.run_main(data=checked(held("1101", TODAY)), **q)
            self.assertEqual(self.saved(), before)
        self.assertEqual(self.run_main(data=checked(held("1101", TODAY)), failure=nx.line_notify.NotificationError("額度用完"))[0], 1)

    def test_a_damaged_memory_starts_again(self):
        self.memory.parent.mkdir(parents=True)
        for broken in ("", "[]", '{"start": "x", "told": {}}', '{"start": "2026-12-01"}'):
            self.memory.write_text(broken, encoding="utf-8")
            self.assertIn("從今天起", self.run_main(data=checked(held("1101")))[1][0][1], broken)

    def test_prices_of_today_are_missing(self):
        self.remember()
        before = self.saved()
        old = checked(held("1101", DAYS[1]), as_of=DAYS[1])
        code, sent, _ = self.run_main(data=old)
        self.assertEqual((code, sent[0][0]), (2, "exits-failure/2026-12-29/lin"))
        self.assertIn("行情還沒有更新到今天，今晚沒有檢查", sent[0][1])
        self.assertNotIn("1101", sent[0][1])
        self.assertEqual(self.saved(), before)
        self.assertEqual(self.run_main(data=old, closed="元旦")[:2], (0, []))

    def test_market_check_is_missing(self):
        self.remember()
        code, sent, _ = self.run_main(data=checked(held("1101"), held("1102", TODAY), market=DAYS[1]))
        self.assertEqual((code, sent[0][0]), (2, "exits-partial/2026-12-29/lin/lin-exits-v1"))
        self.assertIn("甲1102", sent[0][1])
        self.assertIn("⚠️ 大盤轉弱這一條今晚沒有檢查，資料只到 12/28", sent[0][1])
        self.assertEqual(list(self.saved()["told"].values()), [1])

    def test_a_halted_stock_is_no_failure(self):
        self.remember()
        code, sent, _ = self.run_main(data=checked(held("1101", last=DAYS[1])))
        self.assertEqual((code, sent[0][0]), (0, "exits/2026-12-29/lin/lin-exits-v1"))
        self.assertIn("⚠️ 今天沒有行情，沒有檢查：甲1101 1101", sent[0][1])

    def test_quiet_when_there_is_nothing_to_check_or_to_say(self):
        self.assertEqual(self.run_main(data=checked())[:2], (0, []))
        self.assertIsNone(self.saved())
        self.remember()
        self.assertEqual(self.run_main(data=checked(held("1101")))[:2], (0, []))
        self.assertEqual(self.run_main(auth=None)[:2], (0, []))
        self.assertEqual(self.asked, [])

    def test_only_today_is_sent(self):
        for day in ("2026-12-28", "2026-12-30"):
            self.assertEqual(self.run_main("--date", day, data=checked(held("1101", TODAY)))[:2], (0, []))
        self.assertEqual(len(self.run_main("--date", str(TODAY), data=checked(held("1101", TODAY)))[1]), 1)

    def test_preview_sends_and_remembers_nothing(self):
        code, sent, shown = self.run_main("--dry-run", data=checked(held("1101", TODAY)), auth=None)
        self.assertEqual((code, sent, self.saved()), (0, [], None))
        self.assertIn("[預覽：未推播]\n🔔 強哥規則賣出提醒 2026-12-29", shown)
        self.remember(start=TODAY)
        past = checked(held("1101", DAYS[1]), as_of=DAYS[1], days=DAYS[:2], market=DAYS[1])
        code, _, shown = self.run_main("--dry-run", "--date", "2026-12-28", data=past)       # 看過去的某一天，不受提醒紀錄影響
        self.assertIn("【下一個交易日開盤賣】\n・甲1101", shown)
        self.assertNotIn("從今天起", shown)
        self.assertEqual(self.saved(), dict(start="2026-12-29", told={}))

    def test_errors_do_not_show_what_went_wrong_inside(self):
        code, sent, shown = self.run_main(error=RuntimeError("postgresql://me:secret@host"))
        self.assertEqual((code, sent), (1, []))
        self.assertIn("RuntimeError", shown)
        self.assertNotIn("secret", shown)

    def test_uses_the_connection_it_is_given(self):
        with patch.dict(nx.os.environ, {}, clear=False):
            self.run_main("--dsn", "postgresql://test@localhost/test", data=checked())
            self.assertEqual(nx.os.environ["DATABASE_URL"], "postgresql://test@localhost/test")


if __name__ == "__main__":
    unittest.main()
