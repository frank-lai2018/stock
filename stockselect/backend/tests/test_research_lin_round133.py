"""公開日、嚴格穿越、回測失敗順序與資料截尾。"""
import research  # noqa: F401
import random
import unittest

import research_lin_round133 as main
import research_lin_round133_audit as audit


def simulate(path, missing=()):
    days = [f'2026-01-{i:02d}' for i in range(1,len(path)+1)]
    data = {d:(c,c-2,c) for d,c in zip(days,path) if d not in missing}
    return main.observe(data,days,days[0],days[0],100)


class EventTest(unittest.TestCase):
    def test_already_above_and_reentry(self):
        x = simulate([110,112,101,102,101,98,100,101,104,104,100])
        self.assertEqual(x['already'],1)
        self.assertEqual(x['breakout'],'2026-01-04')
        self.assertEqual(x['retest'],'2026-01-05')
        self.assertEqual(x['failure'],'2026-01-06')
        self.assertEqual(x['breakout_pct'],round(100*(104/102-1),6))
        self.assertEqual(x['retest_pct'],round(100*(104/101-1),6))
        self.assertEqual(x['failure_pct'],round(100*(100/98-1),6))

    def test_no_retest_after_failure(self):
        x = simulate([100,102,99,98,101])
        self.assertEqual(x['failure'],'2026-01-04')
        self.assertFalse(x['retest'])
        self.assertIsNone(x['failure_pct'])

    def test_truncation(self):
        x = simulate([100]*10+[102,98,102],['2026-01-04'])
        self.assertEqual((x['available'],x['reason'],x['state']),(2,'缺日','觀察不足'))
        self.assertTrue(simulate([100]*10+[102])['breakout'])
        self.assertEqual(simulate([100]*11+[102])['state'],'未突破')
        self.assertEqual(simulate([104]*11)['state'],'未突破')

    def test_audit_paths(self):
        rng = random.Random(133)
        days = [f'2026-01-{i:02d}' for i in range(1,25)]
        for _ in range(50):
            closes = [rng.randint(95,105) for d in days]
            prices = dict(zip(days,closes))
            px = {d:(x,x-1,x) for d,x in prices.items()}
            bars = {d:dict(close=x,adj_close=x,adj_low=x-1) for d,x in prices.items()}
            for start in (days[0],days[4],days[-1]):
                self.assertEqual(main.observe(px,days,days[0],start,100),
                                 audit.classify(days,bars,100,days[0],start))

    def test_saved(self):
        rows = main.prior.read(main.OUT/'lines.csv')
        self.assertEqual(len(rows),63)
        for r in rows:
            self.assertGreaterEqual(r['start'],max(r['upto'],r['shown']))
            if r['breakout']:
                self.assertGreater(r['breakout'],r['start'])
            if r['failure'] and r['retest']:
                self.assertLess(r['retest'],r['failure'])
            if r['state']=='觀察不足':
                self.assertLess(int(r['available']),10)
        self.assertEqual(len(main.prior.read(main.OUT/'summary.csv')),12)
        self.assertEqual([x['差異'] for x in main.prior.read(main.OUT/'audit.csv')],['0']*4)
