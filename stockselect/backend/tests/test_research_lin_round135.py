"""第 135 輪：封存內容、標價隔離、評分與名單核對。"""
import research  # noqa: F401
import inspect
import unittest

import research_lin_round135 as m
import research_lin_round135_audit as a


class SealTests(unittest.TestCase):
    def test_prediction_never_receives_level(self):
        names = set(inspect.signature(m.predict).parameters)
        self.assertEqual(names,{'raw','stock','chart','end','adjusted','screen','intraday'})

    def test_sealed_close_matches_scored(self):
        sealed = {(r['stock'],r['chart'],r['upto']):r for r in m.r128.read(m.OUT/'sealed.csv') if r['adjusted']=='0'}
        lines = {r['case']:r for r in m.r128.read(m.OUT/'lines.csv')}
        for case in ('1','3'):
            r = lines[case]
            for k in m.METHODS:
                self.assertEqual(r[k+'_close'],sealed[r['stock'],r['chart'],r['upto']][k])

    def test_hits_and_counted(self):
        lines = m.r128.read(m.OUT/'lines.csv')
        main = [r for r in lines if r['counted']=='1']
        self.assertEqual([r['stock'] for r in main],['7765','2454','2345'])
        self.assertEqual([r['consensus_hit'] for r in main],['0','0','1'])
        for r in lines:
            if r['consensus']:
                self.assertEqual(int(abs(float(r['consensus'])/float(r['level'])-1)<=.01),int(r['consensus_hit']))

    def test_lists_are_complete(self):
        rows = m.r128.read(m.OUT/'lists.csv')
        for day in {r['day'] for r in rows}:
            for k in ('pocket','leader','no_chips'):
                ranks = [int(r['rank']) for r in rows if r['day']==day and r['list']==k]
                self.assertEqual(ranks,list(range(1,21)))
        self.assertEqual({r['day'] for r in rows if r['genuine']=='0'},{'2026-12-24'})

    def test_audit_zero(self):
        got = {r['item']:int(r['count']) for r in m.r128.read(m.OUT/'audit.csv')}
        self.assertEqual((got['不同'],got['週圖頭與行情不同'],got['名單不同']),(0,0,0))
        self.assertEqual(got['核對欄數'],50)

    def test_audit_lines_by_hand(self):
        bars = [(str(i),9,10,8,9) for i in range(9)]
        bars[3] = ('3',9,20,8,9)
        self.assertEqual(a.mixed(bars,2,26),9)     # 第 3、6 根都是波峰，實體上緣同為 9
        bars[3] = ('3',9,20,8,15)
        self.assertEqual(a.mixed(bars,2,26),10)    # 沒有共同價位，用最近前高
        self.assertEqual(a.consensus(dict(day=100,week=100.5,month=200),'day'),100.5)
        self.assertEqual(a.consensus(dict(day=100,week=150,month=200),'day'),100)


if __name__=='__main__':
    unittest.main()
