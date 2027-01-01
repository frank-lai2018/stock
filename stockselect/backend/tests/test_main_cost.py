from contextlib import nullcontext, redirect_stdout
from datetime import date, timedelta
from decimal import Decimal
import io
import os
from unittest import TestCase, skipUnless
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

from app import db
from app.services import main_cost as m
from app.services.decision import decision_combinations as combo
import update_main_cost as job


def history(n=26):
    return m.fifo([(str(date(2026, 1, 1) + timedelta(days=i)), 100, 1, Decimal(100), False)
                   for i in range(n)])


class MainCostTest(TestCase):
    def test_suspended_day_checked_before_removing(self):
        triples, details = [], []
        for i, day in enumerate(DAYS[:11]):
            t = int(m.datetime.combine(day, m.datetime.min.time(), m.TAIPEI).timestamp()) * 1000
            price, net = ('NaN', 0) if i == 8 else ('100', 3)
            triples.append(f'{{timestamp:{t},price:{price},num:{net}}}')
            details.append(f'<tr><td>{day}</td><td>{price}</td><td>{net}</td></tr>')
        body = ('<title>(6141)主力進出</title><script>window.__NUXT__=(function(a){return {netBuySells:['
                + ','.join(triples) + ']}}(0));</script><table>家數差 買賣超'
                + ''.join(reversed(details)) + '</table>')
        chart = m.parse_chart(body, '6141')
        self.assertEqual(len(chart), 10)
        self.assertNotIn(str(DAYS[8]), chart)
        with self.assertRaises(ValueError):
            m.parse_chart(body.replace('<td>NaN</td>', '<td>100</td>'), '6141')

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

@skipUnless(os.getenv('TEST_MAIN_COST_PG') == '1', '需明確啟用 PostgreSQL 暫存表測試')
class StoreTest(TestCase):
    def test_keep_latest_and_tracking(self):
        import psycopg2
        conn = psycopg2.connect(db.DATABASE_URL)
        self.addCleanup(conn.close)
        with patch.object(db, '_connection', side_effect=lambda: nullcontext(conn)):
            db.execute('SET search_path=pg_temp')
            db.execute(m.store.SCHEMA.replace('CREATE TABLE', 'CREATE TEMP TABLE'))
            m.store.ensure()
            for name, qty in [('cmoney', 2000), ('official_csv', 1599), ('nstock_top15', 1000)]:
                m.store.save_observations('2330', [(DAYS[0], name, qty, 100)])
            self.assertEqual(m.store.observations('2330', DAYS[0])[0]['net_shares'], 1599)
            for n in (23, 25, 25):
                points = history(n)
                for i, p in enumerate(points):
                    p.update(source='official_csv', net_shares=1599, inventory_shares=(i+1)*1599,
                             excess_sell_shares=0)
                m.store.write('2330', points, m.summarize(points), n == 23, m.MIN_DAYS)
            with self.assertRaises(ValueError):
                m.store.write('2330', points[:-1], m.summarize(points[:-1]), False, m.MIN_DAYS)
            row = m.read()['2330']
            self.assertTrue(row['tracked'])
            self.assertEqual(row['days'], 25)
            saved = m.read(['2330'], history=True)['2330']
            self.assertEqual(len(saved), 25)
            self.assertIsNone(saved[18]['cost'])
            self.assertEqual(saved[19]['cost'], 100)
            self.assertEqual(saved[0]['lots'], 1.599)


DAYS = [date(2026, 1, 1) + timedelta(days=i) for i in range(30)]


class TwoSourceTest(TestCase):
    """CMoney 晚公布時，由 nStock 補當日。以日期索引模擬兩邊各自公布到哪一天。"""

    def setUp(self):
        self.raw = {}
        self.points = []

    def night(self, today, cmoney, saved=(), error=None, **kw):
        def save(sid, rows):
            for d, source, qty, close in rows:
                d = date.fromisoformat(str(d))
                self.raw[d, source] = dict(trade_date=d, source=source, net_shares=qty, raw_close=close)

        def observations(sid, day):
            return [self.raw.get((d, 'cmoney')) or self.raw[d, 'nstock_top15']
                    for d in sorted({d for d, s in self.raw if d <= day})]

        def write(sid, points, summary, tracked, min_days):
            self.points = points
            return summary

        def bars(sid, day, start=None):
            return [dict(trade_date=d, volume=10, amount=1000, low=98, high=102, close=100)
                    for d in DAYS if (not start or str(start) <= str(d)) and d <= day]

        save('2330', [(DAYS[i], 'nstock_top15', 5000, 100) for i in saved])
        chart = {str(d): [100., 2] for d in DAYS[:cmoney + 1]}
        with (patch.object(db, 'query', return_value=[]), patch.object(m, 'urlopen', MagicMock()) as page,
              patch.object(m, 'parse_chart', return_value=chart),
              patch.object(m, 'latest_net', return_value=7, side_effect=error) as latest,
              patch.object(m.store, 'price_bars', side_effect=bars),
              patch.object(m.store, 'save_observations', side_effect=save),
              patch.object(m.store, 'sync_brokers'),
              patch.object(m.store, 'observations', side_effect=observations),
              patch.object(m.store, 'write', side_effect=write)):
            row = m.update('2330', DAYS[today], **kw)
        return row, page.called, latest.called

    def nets(self):
        return {p['date']: p['net'] for p in self.points}

    def test_today_is_filled_when_history_is_one_day_late(self):
        row, cmoney, nstock = self.night(25, cmoney=24)
        self.assertEqual((row['date'], row['days'], row['cost'], cmoney, nstock), (str(DAYS[25]), 26, 100., True, True))
        self.assertEqual(self.nets()[str(DAYS[25])], 7)
        # 隔天歷史已連續，只需要當日一次連線。
        row, cmoney, nstock = self.night(26, cmoney=24)
        self.assertEqual((row['days'], cmoney, nstock), (27, False, True))
        self.assertEqual(row['prev5'], 100.)

    def test_no_extra_request_when_history_is_on_time(self):
        row, cmoney, nstock = self.night(25, cmoney=25)
        self.assertEqual((row['days'], cmoney, nstock), (26, True, False))

    def test_two_day_delay_is_flagged_then_heals(self):
        row, *_ = self.night(25, cmoney=23)
        self.assertEqual((row['date'], row['cost'], row['missing']), (str(DAYS[25]), None, [str(DAYS[24])]))
        self.assertIn(f'來源尚缺 {DAYS[24]}', row['reason'])
        self.assertFalse(m.check(row, 'main_cost_above')['passed'])
        with patch.object(m, 'read', return_value={'2330': self.points}):
            bar = m.add_to_chart('2330', [dict(trade_date=str(DAYS[25]), raw_price=100, close=100)])[0]
        self.assertIsNone(bar['main_cost'])
        self.assertIn('來源尚缺', bar['cost_info']['reason'])
        # 來源補上缺的那天，先前存下的當日數字要保留，整段接回連續。
        row, cmoney, nstock = self.night(26, cmoney=24)
        self.assertEqual((row['days'], row['cost'], cmoney, nstock), (27, 100., True, True))
        self.assertNotIn('missing', row)
        self.assertEqual([self.nets()[str(DAYS[i])] for i in (24, 25, 26)], [2, 7, 7])

    def test_saved_rankings_replace_requests(self):
        row, _, nstock = self.night(25, cmoney=23, saved=(24, 25))
        self.assertEqual((row['days'], row['cost'], nstock), (26, 100., False))
        self.assertEqual([self.nets()[str(DAYS[i])] for i in (23, 24, 25)], [2, 5, 5])

    def test_same_day_rerun_keeps_value_and_published_history_wins(self):
        self.night(25, cmoney=24)
        row, cmoney, nstock = self.night(25, cmoney=24)
        self.assertEqual((row['days'], self.nets()[str(DAYS[25])], cmoney, nstock), (26, 7, False, False))
        self.night(25, cmoney=27, force=True)
        self.assertEqual(self.nets()[str(DAYS[25])], 2)
        self.assertEqual(max(self.nets()), str(DAYS[25]))

    def test_failure_keeps_old_estimate(self):
        self.night(25, cmoney=25)
        with self.assertRaises(ValueError):
            self.night(26, cmoney=25, error=ValueError('分點格式異常'))
        self.assertEqual(max(self.nets()), str(DAYS[25]))
        row, cmoney, nstock = self.night(26, cmoney=26, offline=True)
        self.assertEqual((row['date'], cmoney, nstock), (str(DAYS[25]), False, False))
        row, cmoney, nstock = self.night(26, cmoney=25, history_only=True)
        self.assertEqual((row['date'], cmoney, nstock), (str(DAYS[25]), True, False))


class NightlyJobTest(TestCase):
    def run_job(self, outcome, n=100, args=(), cache=None):
        """outcome(i) 回傳例外或摘要；回傳結束代碼、實際處理檔數與輸出。"""
        ids = [f'{1000 + i}' for i in range(n)]
        calls = []

        def update(sid, day, tracked=False, **kwargs):
            calls.append(sid)
            got = outcome(len(calls) - 1)
            if isinstance(got, Exception):
                raise got
            return {'date':str(day), **(got or dict(days=30, cost=100.))}

        def query(sql, params=None):
            return [{'d': DAYS[25]}] if 'max(trade_date)' in sql else [{'stock_id': sid} for sid in ids]
        out = io.StringIO()
        with (patch('sys.argv', ['update_main_cost.py', '--date', str(DAYS[25]), *args]), patch.object(db, 'query', side_effect=query),
              patch.object(m.store, 'ensure'), patch.object(job, 'targets', return_value=ids),
              patch.object(m, 'read', return_value=cache or {}),
              patch.object(m, 'update', side_effect=update), patch.object(job.time, 'sleep'), redirect_stdout(out)):
            return job.main(), len(calls), out.getvalue()

    def test_history_after_leaving_candidates(self):
        data = dict(date=str(DAYS[24]), requested_day=str(DAYS[24]), missing=[str(DAYS[23])])
        cache = {'1000': data, '9999': data, '7777': dict(data, requested_day=str(DAYS[0]))}
        self.assertEqual(job.retry_history(cache, {'1000'}, DAYS[25]), {'9999': DAYS[24]})
        code, calls, output = self.run_job(lambda i: None if i == 0 else dict(date=str(DAYS[24])),
                                           n=1, cache=cache)
        self.assertEqual((code, calls), (0, 2))
        self.assertIn('歷史缺口補齊 1/1', output)

    def test_a_few_unusable_stocks_do_not_fail_the_night(self):
        history_error = dict(days=1, cost=None, history_error='圖表核對未過')
        self.assertEqual(self.run_job(lambda i: history_error)[:2], (1, 100))
        bad = ValueError('最新行情不完整')
        self.assertEqual(self.run_job(lambda i: bad if i in (3, 50) else None)[:2], (0, 100))
        self.assertEqual(self.run_job(lambda i: bad if i % 15 == 0 else None)[:2], (1, 100))  # 7%
        self.assertEqual(self.run_job(lambda i: bad if i == 0 else None, n=3, args=['--stocks', '1000', '1001', '1002'])[0], 1)

    def test_unpublished_days_are_not_transport_failures(self):
        from fetch_broker_rankings import RankingPending
        self.assertEqual(self.run_job(lambda i: RankingPending('晚到'))[:2], (1, 100))
        stale = dict(date=str(DAYS[24]), days=25, cost=100.)
        self.assertEqual(self.run_job(lambda i: stale)[:2], (1, 100))

    def test_stops_when_the_source_refuses(self):
        self.assertEqual(self.run_job(lambda i: ValueError('x'))[:2], (1, 5))
        refused = HTTPError('https://example.test', 429, 'Too Many Requests', {}, None)
        self.addCleanup(refused.close)
        self.assertEqual(self.run_job(lambda i: refused if i == 2 else None)[:2], (1, 3))
        self.assertEqual(self.run_job(lambda i: refused if i == 98 else None)[:2], (1, 99))  # 只差兩檔也算失敗

    def test_waiting_stocks_are_reported_and_retried(self):
        code, _, text = self.run_job(lambda i: dict(days=1, cost=None, reason='來源尚缺', missing=['x']) if i < 8 else None)
        self.assertEqual(code, 0)
        self.assertIn('其中 8 檔缺前幾個交易日', text)
        today = str(DAYS[25])
        cache = {'1000': dict(date=today), '1001': dict(date=today, missing=['x']), '1002': dict(date='2026-01-02')}
        self.assertEqual(self.run_job(lambda i: None, n=4, cache=cache)[1], 3)
