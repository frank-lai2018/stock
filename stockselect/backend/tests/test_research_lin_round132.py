"""多週期截止日與共識測試。"""
import research  # noqa: F401
import unittest

import research_lin_round132 as m
import research_lin_round132_audit as audit


class ConsensusTest(unittest.TestCase):
    def test_vote(self):
        self.assertEqual(m.vote(dict(day=100,week=101,month=99),'week'),(100,3,'day'))
        self.assertEqual(m.vote(dict(day=100,week=100,month=None),'day'),(100,2,'day'))
        self.assertEqual(m.vote(dict(day=100,week=110,month=None),'week'),(None,0,''))
        self.assertEqual(m.vote(dict(day=95,week=101,month=101),'day'),(101,2,'week'))

    def test_calendar_and_cutoff(self):
        raw = {'2026-12-30':(90,100,88,99,99),'2026-12-31':(99,129,91,126,126),
               '2027-01-01':(130,199,110,185,185)}
        v = dict(verified_upto='2026-12-31',verified_adjusted='0',time_status='同日盤中',
                 chart='day',screen_open='99',screen_high='106',screen_low='95',screen_close='101')
        chart = m.charts(raw,v)
        self.assertEqual(chart['month'],[('2026-12-31',90,106,88,101)])
        self.assertEqual(chart['week'],chart['month'])
        self.assertEqual(chart,audit.frames(raw,v))
        v.update(chart='week',screen_open='90',screen_low='88')
        chart = m.charts(raw,v)
        self.assertEqual(chart['month'][0][0],'2026-12-30')
        self.assertEqual(chart['day'][-1][0],'2026-12-30')
        self.assertEqual(chart['week'][-1][2],106)
        self.assertEqual(chart,audit.frames(raw,v))
        v.update(verified_upto='')
        self.assertFalse(any(m.charts(raw,v).values()))

    def test_saved(self):
        rows = m.prior.read(m.OUT/'lines.csv')
        self.assertEqual(len(rows),63)
        self.assertEqual([x['case'] for x in rows if not x['consensus']],['40'])
        for x in rows:
            for p in m.PERIODS:
                self.assertLessEqual(x[p+'_end'],x['upto'])
            if x['chart']=='week' and '盤中' in x['status']:
                self.assertLess(x['day_end'],x['upto'])
                self.assertLess(x['month_end'],x['upto'])
            self.assertEqual(x['consensus'],x['pure'] or x['source'])
            self.assertEqual(bool(x['pure']),int(x['votes'])>=2)
        self.assertEqual(len(m.prior.read(m.OUT/'summary.csv')),42)
        self.assertEqual([x['差異'] for x in m.prior.read(m.OUT/'audit.csv')],['0']*4)
