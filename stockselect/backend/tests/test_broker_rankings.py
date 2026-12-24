import csv
from datetime import date
import json
from pathlib import Path
import sys
import tempfile
from unittest import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import fetch_broker_rankings as rankings


DAY = date(2026, 12, 18)


def sample():
    price = {'股票代號': '6672', '股票名稱': '測試', '最近交易日期': str(DAY), '當盤成交價': '100'}
    pairs = []
    for rank in range(1, 16):
        pair = {}
        for side, code, sign in [('買', 'a', 1), ('賣', 'A', -1)]:
            lots = 16 - rank
            pair[side + '方'] = {
                '分點代號': f'9{rank:02d}{code}', '分點名稱': '測試分點',
                '買張': str(lots if sign > 0 else 0), '賣張': str(lots if sign < 0 else 0),
                '買均價': '100.50', '賣均價': '100.00',
                side + '超': str(lots * sign), side + '超排名': str(rank),
            }
        pairs.append(pair)
    dump = lambda value: json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    return ('此數據含鉅額交易<script>window.__NUXT__=(function(a,b){return {price:'
            + dump(price).replace('"6672"', 'a') + ',info:{},branchData:'
            + dump(pairs).replace('"100.50"', 'b') +
            r',updatedDate:"12\u002F18",updatedMsg:"",top15OB:120,top15OS:-120,maxOBS:15}}("6672","100.50"));</script>')


class BrokerRankingsTest(TestCase):
    def test_rankings_are_separate_idempotent_and_keep_ids(self):
        rows = rankings.parse(sample(), '6672', DAY, 100)
        with tempfile.TemporaryDirectory() as tmp:
            path = rankings.save(rows, Path(tmp))
            original = path.read_bytes()
            self.assertEqual(rankings.save(rows, Path(tmp)).read_bytes(), original)
            with path.open(encoding='utf-8-sig', newline='') as f:
                records = list(csv.DictReader(f))
            self.assertEqual(len(records), 30)
            self.assertEqual([records[i]['分點代號'] for i in (0, 15)], ['901a', '901A'])
            self.assertEqual(records[15]['買張'], '0')
            self.assertEqual(records[15]['買均價'], '100.50')
            self.assertIn('含鉅額', records[0]['資料範圍'])
            self.assertFalse((Path(tmp) / 'imports.sqlite3').exists())

    def test_mismatched_identity_date_scope_and_close(self):
        for before, after in [('6672', '2330'), ('12-18', '12-17'), ('F18', 'F17'),
                              ('此數據含鉅額交易', ''), ('"100"', '"101"')]:
            with self.subTest(before=before), self.assertRaises(ValueError):
                rankings.parse(sample().replace(before, after), '6672', DAY, 100)

    def test_new_quote_requires_correct_branch_date_and_reference(self):
        html = sample().replace('2026-12-18', '2026-12-21').replace(
            '"當盤成交價":"100"', '"參考價":"100","當盤成交價":"102"')
        self.assertEqual(rankings.net_lots(html, '6672', DAY, 100), 0)
        with self.assertRaises(ValueError):
            rankings.net_lots(html, '6672', DAY, 102)
        with self.assertRaises(rankings.RankingPending):
            rankings.net_lots(html.replace('F18', 'F17'), '6672', DAY, 100)

    def test_net_lots_accepts_a_short_side_but_not_a_wrong_total(self):
        self.assertEqual(rankings.net_lots(sample(), '6672', DAY, 100), 0)
        # 7786 於 2026-12-23 只有 12 家買超，頁面會缺少「買方」。排行匯入仍拒絕，合計可用。
        html = sample()
        for rank in (13, 14, 15):
            start = html.index('"買方":{"分點代號":"9%02da"' % rank)
            html = html[:start] + html[html.index('"賣方"', start):]
        short = html.replace('top15OB:120', 'top15OB:114')
        self.assertEqual(rankings.net_lots(short, '6672', DAY, 100), -6)
        with self.assertRaises(KeyError):
            rankings.parse(short, '6672', DAY, 100)
        for page, day, close in [(html, DAY, 100), (short, date(2026, 12, 17), 100), (short, DAY, 101),
                                 (short.replace('"賣超":', '"賣超張數":'), DAY, 100), ('<html>', DAY, 100)]:
            with self.subTest(day=day, close=close), self.assertRaises(ValueError):
                rankings.net_lots(page, '6672', day, close)

    def test_reject_damaged_data(self):
        for before, after in [('902a', '901a'), ('top15OS:-120', 'top15OS:-121'),
                              ('"買超":"15"', '"買超":"14"'), ('"買超排名":"1"', '"買超排名":"3"'),
                              ('"100.50"', '"NaN"'), ('"100.50"', 'unknown()'),
                              ('branchData:[', 'branchData:[],bad:[')]:
            with self.subTest(before=before), self.assertRaises(ValueError):
                rankings.parse(sample().replace(before, after), '6672', DAY, 100)
