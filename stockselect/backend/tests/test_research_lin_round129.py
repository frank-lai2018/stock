"""跨波峰群聚、時點與獨立核對的回歸測試。"""
import research  # noqa: F401
import inspect
import random
import unittest

import research_lin_round129 as main
import research_lin_round129_audit as audit


class PeakTest(unittest.TestCase):
    def test_single_peak_is_not_two_votes(self):
        self.assertEqual(main.cluster([(2, 100, 99.5)], 'mixed', 99), (None, []))
        self.assertEqual(main.cluster([(1, 100, 100), (4, 101, 101)], 'mixed', 100),
                         (101, [1, 4]))

    def test_body_agreement_and_window(self):
        peaks = [(3, 106, 100), (8, 111, 100)]
        self.assertEqual(main.cluster(peaks, 'mixed', 110), (100, [3, 8]))
        self.assertEqual(main.cluster(peaks, 'tips', 110), (None, []))
        self.assertEqual(main.cluster(peaks, 'edges', 110), (100, [3, 8]))
        self.assertEqual(main.cluster(peaks+[(12, 120, 118), (16, 120, 117)], 'mixed', 100),
                         (120, [12, 16]))

    def test_plateau_and_no_future_confirmation(self):
        bars = [(str(i), 10, h, 8, 10) for i,h in enumerate([11,12,19,19,19,13,14,30])]
        out = main.draw(bars,'week')
        self.assertEqual(out['mixed_n'],0)
        self.assertEqual(out['high'],19)
        self.assertEqual(out['edges'],10)
        self.assertEqual(out['mixed'],19)
        self.assertIsNone(main.draw(bars[:4],'week')['high'])

    def test_empty(self):
        pred = main.draw([],'day')
        self.assertEqual(pred['dates'],'')
        for method in main.METHODS:
            self.assertIsNone(pred[method])
            self.assertEqual(main.evaluate(pred,111)[method+'_hit'],0)

    def test_label_and_independent_implementation(self):
        self.assertEqual(list(inspect.signature(main.draw).parameters), ['bars','period'])
        rng = random.Random(129)
        for period in ('week','day'):
            for size in (6, 25, 61, 104, 250):
                bars = [(str(i),rng.randint(95,105),rng.randint(106,112),
                         rng.randint(90,94),rng.randint(95,105)) for i in range(size)]
                pred = main.draw(bars,period)
                copy = dict(pred)
                for price in (1,100,35000):
                    main.evaluate(pred,price)
                    self.assertEqual(pred,copy)
                    self.assertEqual(pred,audit.rebuild(bars,period=='week',price))

    def test_screen_last_and_cutoff(self):
        data = {'2026-05-06': (91,120,90,114,114),'2026-05-07': (115,125,110,123,123)}
        bars = main.prior.chart(data,'2026-05-06','week')
        screen = main.prior.with_screen_last(bars,dict(screen_open='91',screen_high='97',
                                                      screen_low='90',screen_close='94'))
        self.assertEqual(screen,[('2026-05-06',91,97,90,94)])
        self.assertEqual(bars[0][-1],114)
        self.assertEqual(main.prior.chart(data,'2026-05-05','day'),[])

    def test_saved(self):
        rows = main.prior.read(main.OUT / 'lines.csv')
        self.assertEqual(len(rows),126)
        for regime in ('screen','end'):
            part = [r for r in rows if r['regime']==regime]
            self.assertEqual(len(part),63)
            self.assertEqual(sum(r['purpose']=='底部壓力' for r in part),35)
            self.assertEqual([r['case'] for r in part if not r['mixed']],['40'])
            for r in part:
                self.assertTrue(all(d <= r['upto'] for d in r['dates'].split('|')))
                self.assertEqual(len(r['dates'].split()) and len(r['dates'].split('|')),int(r['mixed_n']))
        self.assertEqual(len(main.prior.read(main.OUT/'summary.csv')),84)
        self.assertEqual([r['差異'] for r in main.prior.read(main.OUT/'audit.csv')], ['0']*4)
        with self.assertRaises(ValueError):
            audit.compare({'high':'1'}, {'high':2})
