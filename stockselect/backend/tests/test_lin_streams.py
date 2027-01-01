from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app.services.lin import lin_streams as ls, lin_stream_replay as replay


def shows(*stock_lists):
    return [dict(day=date(2026, 1, i), published=datetime(2026, 1, i, 20, tzinfo=ls.TZ),
                 stocks=stocks) for i, stocks in enumerate(stock_lists, start=1)]


def price(day, p):
    return dict(trade_date=day, raw_open=p, raw_high=p+1, raw_low=p-1, raw_close=p,
                open=p, high=p+1, low=p-1, close=p, volume=1000, amount=100000)


class ArchiveTests(TestCase):
    def test_abbreviated_name_is_episode_specific(self):
        item = next(s for s in ls.seed() if s.video == "zFIHwoGrQM8")
        self.assertIn("東捷", item.tags)
        item = item.model_copy(update={"tags": ["東捷"]})
        other = item.model_copy(update={"video": "12345678901"})
        valid, warnings = ls.resolve([item, other], {"6697": "東捷資訊", "8064": "東捷"})
        self.assertFalse(warnings)
        self.assertEqual([r["stocks"] for r in valid], [["6697"], ["8064"]])
        self.assertFalse(ls.resolve([item], {"8064": "東捷"})[0])

    def test_feed_filter(self):
        xml = f"""<feed><channelId>{ls.CHANNEL}</channelId>
        <entry><videoId>12345678901</videoId><published>2026-01-01T12:00:00Z</published>
        <title>#聯亞#中華資 #聯亞 #世芯 2026/01/01 亞洲投顧 林柏錦</title></entry>
        <entry><title>2026/01/02 其他節目</title></entry></feed>"""
        items = ls.parse_feed(xml)
        valid, warnings = ls.resolve(items, {"3081": "聯亞", "7765": "中華資安", "3661": "世芯-KY"})
        self.assertEqual(valid[0]["stocks"], ["3081", "3661", "7765"])
        self.assertFalse(warnings)
        self.assertFalse(ls.resolve(items, {"3081": "聯亞"})[0])
        with self.assertRaises(ValueError):
            ls.parse_feed(xml.replace(ls.CHANNEL, "elsewhere"))

    def test_idempotent_and_immutable(self):
        item = ls.seed()[0].model_copy(update={"day": date(2020, 1, 1),
            "published": datetime(2020, 1, 1, tzinfo=ls.TZ)})
        with TemporaryDirectory() as folder, patch("app.repositories.lin.STREAMS", Path(folder)/"temp.db"), \
                patch.object(ls, "seed", return_value=[]):
            self.assertEqual(ls.save([item])["added"], 1)
            self.assertEqual(ls.save([item])["added"], 0)
            edited = item.model_copy(update={"tags": ["聯亞"]})
            self.assertEqual(ls.save([edited])["changed"], [item.video])
            self.assertEqual(ls.archive(), [item])

    def test_anonymous_not_backdated(self):
        items = ls.seed()
        events = ls.events(items)
        first = next(x for x in events if x["stock"] == "7717" and x["day"].day == 7)
        self.assertEqual(first["known"], date(2026, 12, 9))
        self.assertNotIn("萊德光電", next(s for s in items if s.day == first["day"]).tags)


class ReplayTests(TestCase):
    def setUp(self):
        self.days = [date(2026, 1, i) for i in range(1, 9)]
        self.history = {d: price(d, 100+i) for i, d in enumerate(self.days)}
        self.shows = shows(["A"], ["B"], ["A"], ["B"], ["A"], ["A"])

    def replay(self, threshold):
        return replay.compare(self.shows, {"B":self.history}, self.days, threshold, {})

    def test_censoring_and_reappearance(self):
        single, double = self.replay(1), self.replay(2)
        self.assertEqual(single["rows"][0]["status"], "起點不明")
        self.assertEqual(single["closed"], 2)
        self.assertEqual(double["closed"], 1)
        row = next(r for r in double["rows"] if r["stock"]=="B")
        self.assertEqual((row["entry"], row["exit"]), (self.days[2], self.days[6]))
        self.assertAlmostEqual(row["net"], (106*.999/(102*1.001)-1-.006)*100)

    def test_no_forced_exit(self):
        self.shows = self.shows[:3]
        case = self.replay(2)
        self.assertIsNone(case["win_rate"])
        self.assertEqual(case["rows"][1]["status"], "待確認")

    def test_missing_open_does_not_change_entry_day(self):
        del self.history[self.days[2]]
        self.assertEqual(self.replay(1)["rows"][1]["status"], "進場略過")

    def test_exit_delay(self):
        del self.history[self.days[6]]
        self.assertEqual(self.replay(2)["rows"][1]["exit"], self.days[7])

    def test_publication_and_absent_program(self):
        self.shows[1]["published"] = datetime(2026, 1, 3, 10, tzinfo=ls.TZ)
        self.assertEqual(replay.next_open(self.shows[1], self.days), 3)
        self.shows[2]["day"] += timedelta(days=4)
        row = ls.episodes_of_interest(self.shows[:3], 2)[1]
        self.assertIsNone(row["removed"])

    def test_weekly_neckline_not_future_high(self):
        d = date(2026, 1, 5)
        bars = [price(d+timedelta(weeks=i), p) for i, p in
                enumerate([90, 80, 60, 68, 88, 99, 80, 62, 74, 82, 110, 101])]
        bars[-1]["low"] = 98
        self.assertEqual(replay.weekly_retest(bars), 100)
        bars[-2]["close"] = 99
        self.assertIsNone(replay.weekly_retest(bars))

    def test_excludes_day_of_tag(self):
        days = [date(2026, 1, 1)+timedelta(days=i) for i in range(20)]
        bars = {d: price(d, 50) for d in days}
        seen = []
        with patch.object(replay, "weekly_retest", side_effect=lambda b: seen.append(b[-1]["trade_date"])):
            replay.before_tag(bars, days[16], days)
        self.assertEqual(seen, days[11:16])
