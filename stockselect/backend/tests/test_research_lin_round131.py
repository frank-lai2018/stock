"""趨勢線交會、退回與獨立核對。"""
import research  # noqa: F401
import random
import unittest

import research_lin_round131 as main
import research_lin_round131_audit as audit


class TrendTest(unittest.TestCase):
    def test_intersection_window(self):
        line = (0,5,100,2)
        self.assertIsNone(main.crossing(line,110,7,2))
        self.assertEqual(main.crossing(line,112,8,2),-2)
        self.assertEqual(main.crossing(line,120,8,2),2)
        self.assertIsNone(main.crossing(line,121,8,2))
        self.assertEqual(main.crossing((0,5,120,-2),104,8,2),0)

    def test_anchor_rules(self):
        bars = [('d',100,105,96,101)]*10
        self.assertEqual(main.trend(bars,[(1,95),(5,99)],2,True),(1,5,95,1))
        self.assertIsNone(main.trend(bars,[(1,95),(5,99),(8,98)],2,True))
        self.assertIsNone(main.trend(bars,[(1,95),(3,99)],2,True))
        self.assertIsNone(main.trend(bars,[(1,95),(5,103)],2,False))
        bars[3] = ('d',100,105,89,90)
        self.assertIsNone(main.trend(bars,[(1,95),(5,99)],2,True))

    def test_no_data(self):
        self.assertIsNone(main.draw([],'week')['trend'])

    def test_independent(self):
        rng = random.Random(131)
        for period in ('day','week'):
            for size in (5,26,60,104,250):
                bars = [(str(i),96,rng.randint(102,117),rng.randint(80,94),99) for i in range(size)]
                pred = main.draw(bars,period)
                for label in (.5,4100):
                    self.assertEqual(pred,audit.rebuild(bars,period=='week',label))

    def test_rows(self):
        rows = main.prior.read(main.OUT/'lines.csv')
        self.assertEqual(len(rows),63)
        self.assertEqual([r['case'] for r in rows if not r['trend']],['40'])
        for r in rows:
            self.assertEqual(r['trend'],r['pure'] or r['mixed'])
            self.assertEqual(bool(r['pure']),bool(r['rise_offset'] or r['fall_offset']))
            for side in ('rise','fall'):
                if r[side+'_offset']:
                    self.assertTrue(r[side+'_anchors'])
                    self.assertLessEqual(abs(float(r[side+'_offset'])),5 if r['chart']=='day' else 2)
        self.assertEqual(len(main.prior.read(main.OUT/'summary.csv')),36)
        self.assertEqual([x['差異'] for x in main.prior.read(main.OUT/'audit.csv')],['0']*4)
