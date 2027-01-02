"""第 130 輪底部辨識測試。"""
import research  # noqa: F401
import unittest
import random

import research_lin_round130 as m
import research_lin_round130_audit as a


def series(lows):
    return [(str(i), x+1, x+12, x, x+1) for i,x in enumerate(lows)]


class StructureTest(unittest.TestCase):
    def test_types(self):
        for low,name in [(100,'W底'),(105,'W底'),(106,'N字底'),(94,'多重／不規則底')]:
            bars = series([120,109,100,107,110,112,108,low,112,120])
            out = m.draw(bars,'week')
            self.assertEqual(out['shape'],name)
            self.assertEqual(out['pure'],124)
            self.assertEqual(out['troughs'],'2|7')
            self.assertEqual(out['recovered'],0)
            self.assertEqual(out['right'],'9')
            self.assertEqual(out,a.rebuild(bars,True,100))

    def test_arc(self):
        bars = series([115,103,100,102,116])
        self.assertEqual(m.draw(bars,'week')['shape'],'圓弧／U底')
        self.assertEqual(m.draw(series([115,106,100,107,116]),'week')['shape'],'未分類')

    def test_empty_and_ties(self):
        self.assertIsNone(m.draw([],'week')['structure'])
        self.assertEqual(m.major(series([110,109,100,100,100,109,110]),'week'),[4])
        self.assertEqual(m.major(series([110,109,100,108,109,100,110,111]),'week'),[5])
        self.assertEqual(m.major(series([110,109,100,108,121,120,116,120,121]),'week'),[2])

    def test_random_comparison(self):
        rng = random.Random(130)
        for weekly in (True,False):
            for n in (4,15,45,99,160,250):
                bars = series([rng.randint(80,115) for _ in range(n)])
                out = m.draw(bars,'week' if weekly else 'day')
                self.assertEqual(out,a.rebuild(bars,weekly,0.5))
                self.assertEqual(out,a.rebuild(bars,weekly,1234))

    def test_saved(self):
        rows = m.prior.read(m.OUT/'lines.csv')
        self.assertEqual(len(rows),63)
        self.assertEqual([x['case'] for x in rows if not x['structure']],['40'])
        for x in rows:
            self.assertIn(x['shape'],m.SHAPES)
            if x['pure']:
                dates = x['troughs'].split('|')
                self.assertLess(x['left'],dates[0])
                self.assertLess(dates[-1],x['right'])
                self.assertLessEqual(x['right'],x['upto'])
            else:
                self.assertEqual(x['structure'],x['high'])
        self.assertEqual(len(m.prior.read(m.OUT/'summary.csv')),56)
        self.assertEqual([x['差異'] for x in m.prior.read(m.OUT/'audit.csv')],['0']*4)
