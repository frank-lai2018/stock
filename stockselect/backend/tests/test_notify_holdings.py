"""持股診斷自成一則：內容、什麼時候發，以及兩份日報不再放持股。"""
import io
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime
from unittest.mock import patch

import notify_holdings as nh
from app import db
from app.services.decision import decision_digest as dg
from app.strategies import lin_bojin
from test_decision_digest import response as breakout_response
from test_lin_notifications import response as lin_response

TODAY = date(2026, 12, 29)
AUTH = ("fake-token-for-unit-tests", "U" + "a" * 32)
LONG = ["今日盤中已觸及8%停損參考 12345.67；請核對實際委託", "收盤已低於50日均線；套用本規則為次交易日開盤出場",
        "日K呈一價跌停，可能無法成交，需確認委託", "已達第1234個交易日；本規則第60日收盤到期，請核對未平倉紀錄"]


def lot(stock="1101", *alerts, name="甲", day="2026-12-01", shares=1000.0, stop=92.0):
    return dict(stock_id=stock, name=name, buy_date=day, shares=shares, buy_price=100.0, holding_days=20, alerts=list(alerts), incomplete=False, stop=stop)


def hit(stop):
    return f"今日盤中已觸及8%停損參考 {stop:.2f}；請核對實際委託"


class TextTest(unittest.TestCase):
    def test_every_purchase_with_a_reminder(self):
        lines = dg.render_holdings([lot("1101", "收盤已低於50日均線"), lot("1102"), lot("1103", "甲原因", "乙原因", shares=44)], TODAY).split("\n")
        self.assertEqual(lines[:11], ["🩺 持股診斷 2026-12-29", "", "手上 3 檔、3 筆買進，2 筆有提醒：", "",
                                      "1101 甲｜2026-12-01買進、1,000股", "• 收盤已低於50日均線", "",
                                      "1103 甲｜2026-12-01買進、44股", "• 甲原因", "• 乙原因", ""])
        text = "\n".join(lines)
        for words in ("8%停損", "50日線後次日開盤出", "第60個交易日收盤到期", "只供參考", "「強哥規則賣出提醒」是不同的規則", "無盤中即時監控"):
            self.assertIn(words, text)
        self.assertNotIn("1102", text)
        self.assertNotIn("另有", text)

    def test_nothing_to_remind(self):
        text = dg.render_holdings([lot("1101"), lot("1102")], TODAY)
        self.assertIn("手上 2 檔、2 筆買進，都沒有碰到出場條件。\n\n規則：", text)
        self.assertNotIn("1101", text)

    def test_the_same_reminders_of_one_day_are_one_paragraph(self):
        low = "收盤已低於50日均線"
        lots = [lot("1101", hit(156.86), low, stop=156.86), lot("1101", hit(157.78), low, stop=157.78, shares=500.0), lot("1101", hit(156.86), low, stop=156.86),
                lot("1101", low, stop=90.0),                                                    # 同一天但沒碰到停損
                lot("1101", hit(156.86), low, stop=156.86, day="2026-12-02"),                   # 不同天
                lot("1102", hit(156.86), low, stop=156.86, name="乙"),                          # 不同檔
                lot("1103", "買進日或當日行情不足，出場條件無法完整檢查", name="丙", stop=None)]        # 沒有停損價
        text = dg.render_holdings(lots, TODAY)
        self.assertIn("手上 3 檔、7 筆買進，7 筆有提醒（同一天買的併在一起）：", text)
        self.assertEqual(text.split("\n\n")[2:-1], [
            "1101 甲｜2026-12-01買進、2,500股\n• 今日盤中已觸及8%停損參考 156.86、157.78；請核對實際委託\n• 收盤已低於50日均線",
            "1101 甲｜2026-12-01買進、1,000股\n• 收盤已低於50日均線",
            "1101 甲｜2026-12-02買進、1,000股\n• 今日盤中已觸及8%停損參考 156.86；請核對實際委託\n• 收盤已低於50日均線",
            "1102 乙｜2026-12-01買進、1,000股\n• 今日盤中已觸及8%停損參考 156.86；請核對實際委託\n• 收盤已低於50日均線",
            "1103 丙｜2026-12-01買進、1,000股\n• 買進日或當日行情不足，出場條件無法完整檢查"])

    def test_a_long_list_stays_within_one_message(self):
        many = [lot(str(1101 + i), *LONG, name="名字很長的公司") for i in range(40) for _ in range(2)]
        text = dg.render_holdings(many, TODAY)
        self.assertIn("手上 40 檔、80 筆買進，80 筆有提醒", text)
        self.assertIn("1125 名字很長的公司", text)
        self.assertNotIn("1126 名字很長的公司", text)
        self.assertIn("\n\n另有 30 筆，請至交易帳查看。\n\n規則：", text)
        self.assertLess(len(text.encode("utf-16-le")) // 2, 4500)
        self.assertNotIn("其餘內容", text)
        self.assertNotIn("另有", dg.render_holdings(many[:50], TODAY))

    def test_daily_reports_leave_the_holdings_out(self):
        for gate, response in (("breakout", breakout_response(TODAY)), (lin_bojin.KEY, lin_response())):
            with self.subTest(gate):
                text = dg.render_digest({"response": response, "holding_checks": [lot("9999", "收盤已低於50日均線")]})     # 舊快照也不會放進來
                for words in ("9999", "交易帳", "持股檢查", "出場檢查", "筆提醒"):
                    self.assertNotIn(words, text)
                self.assertIn("已持股納入限制" if gate == "breakout" else "既有持股納入限制", text)                          # 部位試算仍會看持股


class LedgerTest(unittest.TestCase):
    def test_only_the_owners_trades_up_to_that_day(self):
        asked = []

        def query(sql, params=None):
            asked.append((" ".join(sql.split()), params))
            return [{"t": "trade_log"}] if "to_regclass" in sql else []
        with patch.object(db, "query", side_effect=query):
            self.assertEqual(dg.load_holding_checks(TODAY), [])
        sql, params = asked[-1]
        self.assertIn("LEFT JOIN app_user u ON u.id=t.user_id WHERE (t.user_id IS NULL OR u.role='admin') AND t.trade_date<=%(d)s ORDER BY t.trade_date,t.id", sql)
        self.assertEqual(params, {"d": TODAY})


class SendTest(unittest.TestCase):
    def run_main(self, *args, checks=None, error=None, latest=TODAY, closed=None, auth=AUTH, failure=None):
        """回傳 (結束碼, 送出的 (識別, 內容), 畫面上的字)；self.asked 是查了哪一天。"""
        sent, out, self.asked = [], io.StringIO(), []

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, 29, 21, 50, tzinfo=tz)

        def send(key, text, auth):
            if failure:
                raise failure
            sent.append((key, text))
            return dict(message="已接受")

        def query(sql, params=None):
            self.asked.append(params["d"])
            return [{"d": latest}]

        def load(day):
            self.asked.append(day)
            if error:
                raise error
            return [lot("1101", "收盤已低於50日均線")] if checks is None else checks
        with patch.object(nh, "datetime", Clock), patch.object(nh.line_notify, "credentials", return_value=auth), patch.object(db, "query", side_effect=query), \
             patch.object(dg, "load_holding_checks", side_effect=load), patch.object(nh.notification_calendar, "closed_reason", return_value=closed), \
             patch.object(nh.line_notify, "send_once", side_effect=send), patch.dict(os.environ), redirect_stdout(out), redirect_stderr(out):
            code = nh.main(list(args))
            self.dsn = os.environ.get("DATABASE_URL")
        return code, sent, out.getvalue()

    def test_its_own_message_every_trading_day(self):
        code, sent, _ = self.run_main("--dsn", "postgresql://test@localhost/test", "--date", "2026-12-29")
        self.assertEqual((code, sent), (0, [("holdings/2026-12-29", dg.render_holdings([lot("1101", "收盤已低於50日均線")], TODAY))]))
        self.assertEqual((self.asked, self.dsn), ([TODAY, TODAY], "postgresql://test@localhost/test"))
        self.assertEqual(self.run_main()[1], sent)                                       # 識別相同，重跑由 send_once 擋下
        code, sent, _ = self.run_main(checks=[lot("1101")])
        self.assertEqual((code, len(sent)), (0, 1))                                      # 有持股就發，沒有提醒也說一聲
        self.assertIn("都沒有碰到出場條件", sent[0][1])

    def test_stays_silent(self):
        for name, args, kw, words in (("no holdings", (), dict(checks=[]), "沒有還沒賣的股票"), ("no credentials", (), dict(auth=None), "未設定 LINE"),
                                      ("another day", ("--date", "2026-12-28"), {}, "略過 LINE 推播"), ("preview", ("--dry-run",), dict(auth=None), "🩺 持股診斷 2026-12-29"),
                                      ("closed", (), dict(latest=date(2026, 12, 28), closed="國定假日"), "國定假日，今天不發")):
            with self.subTest(name):
                code, sent, shown = self.run_main(*args, **kw)
                self.assertEqual((code, sent), (0, []))
                self.assertIn(words, shown)

    def test_old_prices_are_never_sent_as_today(self):
        for latest in (date(2026, 12, 28), None):
            code, sent, shown = self.run_main(latest=latest)
            self.assertEqual((code, sent, self.asked), (2, [], [TODAY]))                 # 2：nightly 標成失敗；日報已另外告警，不再多發一則
            self.assertIn("行情還沒有更新到今天", shown)

    def test_preview_of_a_past_day(self):
        code, sent, shown = self.run_main("--dry-run", "--date", "2026-12-24", latest=date(2026, 12, 24))
        self.assertEqual((code, sent, self.asked), (0, [], [date(2026, 12, 24)] * 2))
        self.assertIn("🩺 持股診斷 2026-12-24", shown)

    def test_errors_do_not_reveal_settings(self):
        code, sent, shown = self.run_main(error=RuntimeError("postgresql://me:secret@host"))
        self.assertEqual((code, sent), (1, []))
        self.assertIn("RuntimeError", shown)
        self.assertNotIn("secret", shown)
        code, _, shown = self.run_main(failure=nh.line_notify.NotificationError("額度用完"))
        self.assertEqual(code, 1)
        self.assertIn("額度用完", shown)


if __name__ == "__main__":
    unittest.main()
