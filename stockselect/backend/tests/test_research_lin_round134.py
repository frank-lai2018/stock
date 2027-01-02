"""第 134 輪：波峰、期限、隔離、分母與核對紀錄。"""
import research  # noqa: F401
import inspect
import random
import unittest
from collections import Counter

import research_lin_round134 as m
import research_lin_round134_audit as a


def series(size, highs=None, lows=None, closes=None):
    return [(f'{i:03d}',95,(highs or {}).get(i,98),(lows or {}).get(i,90),
             (closes or {}).get(i,95)) for i in range(size)]


class PeakTests(unittest.TestCase):
    def test_prominence_both_sides(self):
        bars = series(16,{6:100},{0:35,2:67,9:85,11:40})
        result = m.describe(bars,6,2,26)
        self.assertEqual((result['left_low'],result['right_low'],result['strength']),(67,85,15))

    def test_confirmation(self):
        x = series(5,{2:100})
        self.assertIsNone(m.draw(x[:-1],'week')[0]['major'])
        self.assertEqual(m.draw(x,'week')[0]['major'],100)
        self.assertIsNone(m.draw(x,'day')[0]['major'])
        self.assertEqual(m.draw(series(8),'week')[0]['major_date'],'005')

    def test_expiry_boundary(self):
        for r,days in [(2,26),(5,60)]:
            bars = series(r+days+2,{r:100})
            self.assertEqual(m.describe(bars[:-1],r,r,days)['live'],1)
            self.assertEqual(m.describe(bars,r,r,days)['aged'],1)

    def test_break_and_grace(self):
        bars = series(10,{2:100,5:105,6:105,7:105},{},{5:101,6:102,7:103})
        self.assertEqual(m.describe(bars[:7],2,2,26)['held'],'')
        self.assertEqual(m.describe(bars[:9],2,2,26)['held'],'007')
        self.assertEqual(m.describe(bars[:9],2,2,26)['broken'],0)
        self.assertEqual(m.describe(bars,2,2,26)['broken'],1)

    def test_single_pierce_and_no_resurrection(self):
        x = series(16,{2:100,5:105,7:105},{},{5:103,7:103})
        self.assertEqual(m.describe(x,2,2,26)['live'],1)
        x = series(16,{2:100,5:105,6:105,11:100},{},{5:103,6:103})
        self.assertEqual(m.describe(x,2,2,26)['live'],0)
        self.assertEqual(m.describe(x,11,2,26)['live'],1)

    def test_no_fallback(self):
        bars = series(11,{2:100,5:104,6:105,7:106,8:107,9:108,10:109},
                      closes={5:102,6:103,7:104,8:105,9:106,10:107})
        pred,peaks = m.draw(bars,'week')
        self.assertEqual(pred['major'],100)
        self.assertIsNone(pred['live_major'])
        self.assertIsNone(pred['recent_live'])
        scores = m.score(pred | {'consensus':100},peaks,100)
        self.assertEqual((scores['live_major_hit'],scores['any_peak'],scores['any_live']),(0,1,0))

    def test_answer_isolation(self):
        self.assertEqual(list(inspect.signature(m.draw).parameters),['bars','period'])
        self.assertFalse({'level','verified_level','shown','purpose','stock'} & set(m.INPUTS))
        bars = series(15,{2:110,7:100})
        pred,peaks = m.draw(bars,'week')
        pred['consensus'] = 123
        copy = pred.copy()
        for label in (1,100,110,123,4000):
            m.score(pred,peaks,label)
            self.assertEqual(pred,copy)

    def test_cutoff(self):
        raw = {f'2026-04-{i:02d}':(90,100+i,85,96,96) for i in range(1,20)}
        meta = dict(verified_upto='2026-04-16',verified_adjusted='0',time_status='同日盤中',chart='day',
                    screen_open='90',screen_high='106',screen_low='88',screen_close='98')
        original = m.predict(raw,meta)
        raw['2026-04-19'] = (1,9000,1,1000,1000)
        raw['2026-04-16'] = (90,8000,20,2000,2000)
        self.assertEqual(m.predict(raw,meta),original)
        self.assertEqual(m.predict(raw,meta | dict(time_status='無法核實'))[0]['n'],0)

    def test_recompute(self):
        rng = random.Random(134)
        for n in [0,3,17,42,104,250]:
            bars = [(f'{i:03d}',100,rng.randint(110,130),rng.randint(60,94),rng.randint(95,109)) for i in range(n)]
            for period in ['week','day']:
                self.assertEqual(m.draw(bars,period),a.rebuild(bars,period=='week'))


class ResultsTest(unittest.TestCase):
    def test_saved(self):
        rows = m.prior.read(m.OUT/'lines.csv')
        peaks = m.prior.read(m.OUT/'peaks.csv')
        counts = Counter(p['case'] for p in peaks)
        valid = Counter(p['case'] for p in peaks if p['live']=='1')
        self.assertEqual(len(rows),63)
        for r in rows:
            self.assertEqual((int(r['peaks']),int(r['live_count'])),(counts[r['case']],valid[r['case']]))
            self.assertEqual(bool(r['live_major']),bool(valid[r['case']]))
            self.assertLessEqual(int(r['live_major_hit']),int(r['any_live']))
            self.assertLessEqual(int(r['any_live']),int(r['any_peak']))
        self.assertEqual([r['case'] for r in rows if not r['high']],['40'])
        self.assertEqual(len(m.prior.read(m.OUT/'summary.csv')),56)
        self.assertEqual([r['差異'] for r in m.prior.read(m.OUT/'audit.csv')],['0']*5)
