from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app import main_cost as m, decision_combinations as combo


def history(n=26):
    return m.fifo([(str(date(2026, 1, 1) + timedelta(days=i)), 100, 1, Decimal(100), False)
                   for i in range(n)])


class MainCostTest(TestCase):
    def test_fifo_and_excess_sell(self):
        rows = m.fifo([(str(i), 100, q, Decimal(p), False)
                       for i, (q,p) in enumerate([(2,100),(3,150),(-3,0),(-9,0),(2,80)])])
        self.assertEqual([r['cost'] for r in rows], [100,130,150,None,80])
        self.assertEqual(rows[3]['excess_sell'], 7)

    def test_gaps_bad_price_and_actions(self):
        bars = [dict(trade_date=str(i), volume=10, amount=1000, low=98, high=102, close=100)
                for i in range(8)]
        bars[2]['amount'] = 10
        bars[4]['amount'] = 10
        series = {str(i): [100, -1 if i == 2 else 2] for i in range(8) if i != 1}
        points = m.reconcile(series, bars, {'6'})
        self.assertEqual([p['days'] for p in points], [1,1,2,1,1,2])
        bars[-1]['close'] = 101
        with self.assertRaises(ValueError):
            m.reconcile(series, bars, set())

    def test_conditions_and_no_crossover_from_unknown(self):
        self.assertIsNone(m.summarize(history(19))['cost'])
        points = history()
        points[-1]['close'] = 105
        points[-6]['cost'] = 95
        data = m.summarize(points)
        for code in m.LABELS:
            self.assertTrue(combo._check({'main_cost': data}, code, 105)['passed'])
            self.assertFalse(combo._check({}, code, 105)['passed'])
        points[-2]['cost'] = None
        for code in ('main_cost_cross', 'main_cost_rising'):
            self.assertFalse(m.check(m.summarize(points), code)['passed'])

    def test_stale_and_adjusted_week(self):
        data = history()
        with patch.object(m,'read',return_value={'2330': data}):
            bars = m.add_to_chart('2330', [dict(trade_date='2026-01-19', last_day='2026-01-23',
                                                   raw_price=100, close=80)])
            self.assertEqual(bars[0]['main_cost'],80)
        with patch.object(m,'read',return_value={'2330': m.summarize(data)}):
            scan = m.attach_scan(dict(as_of='2026-01-27',items=[dict(stock_id='2330',raw_close=100)]))
            self.assertNotIn('cost',scan['items'][0]['main_cost'])

    def test_keep_latest_and_tracking(self):
        with TemporaryDirectory() as root:
            path = Path(root)/'db'
            m.write('2330',history(23),path,tracked=True)
            m.write('2330',history(25),path)
            m.write('2330',history(24),path)
            row = m.read(path=path)['2330']
            self.assertTrue(row['tracked'])
            self.assertEqual(row['days'],25)
