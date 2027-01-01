from datetime import date
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import auth
from app.main import app
from app.services import broker_flow as b


def sample(reverse=False):
    rows=['交易日期,2026/12/18','證券代碼,2330','序,證券商,成交單價,買進股數,賣出股數']
    for i in range(22):
        buy,sell=(200,0) if i<2 else (0,20)
        if reverse:buy,sell=sell,buy
        rows.append(f'{i+1},{1000+i}分點,100,{buy},{sell}')
    return '\n'.join(rows)


class BrokerFlowTest(TestCase):
    def test_full_branch_aggregation_and_direction(self):
        r=b.parse_csv(sample(),'2330','2026-12-18')
        self.assertEqual((r['signal'],r['branch_diff'],r['top15_net_shares']),('accumulation',-18,100))
        r=b.parse_csv(sample(True),'2330','2026-12-18')
        self.assertEqual((r['signal'],r['branch_diff'],r['top15_net_shares']),('distribution',18,-100))

    def test_reject_wrong_date_stock_incomplete_duplicate_and_nonfinite(self):
        for text,sid,day in [(sample(),'2330','2026-12-17'),(sample(),'6672','2026-12-18'),
                             (sample().rsplit('\n',1)[0],'2330','2026-12-18'),
                             (sample()+'\n1,1000分點,100,200,0','2330','2026-12-18'),
                             (sample().replace(',100,200,0',',NaN,200,0'),'2330','2026-12-18')]:
            with self.assertRaises(ValueError):b.parse_csv(text,sid,day)

    def test_side_by_side_and_case_sensitive_branch_codes(self):
        text='序,證券商,成交單價,買進股數,賣出股數,,序,證券商,成交單價,買進股數,賣出股數\n1,9A9v分點,10,100,0,,2,9A9V分點,10,0,100'
        self.assertEqual(b.parse_csv(text,'2330','2026-12-18')['branch_count'],2)

    def test_provenance_idempotence_volume_and_stale_data(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(b.latest(['2330'],'2026-12-18',d),{})
            self.assertFalse((Path(d)/'imports.sqlite3').exists())
            with self.assertRaises(ValueError):b.save(sample(),'2330','2026-12-18','twse',500,d)
            first=b.save(sample(),'2330','2026-12-18','twse',400,d)
            second=b.save(sample(),'2330','2026-12-18','twse',400,d)
            self.assertTrue(second['reused'])
            self.assertEqual(first['observed_at'],second['observed_at'])
            self.assertEqual(b.latest(['2330'],'2026-12-17',d),{})
            item={'broker_flow':first}
            self.assertTrue(b.check(item,'broker_accumulation','2026-12-18')['passed'])
            self.assertFalse(b.check(item,'broker_no_distribution','2026-12-19')['passed'])
            self.assertFalse(b.check({},'broker_no_distribution','2026-12-18')['passed'])

    def test_import_requires_admin_and_rejects_market_mismatch(self):
        body=dict(stock_id='2330',trade_date='2026-12-18',market='tpex',content=sample())
        with patch.object(auth,'optional_auth',return_value=None):
            # Override the actual dependency object captured by FastAPI.
            app.dependency_overrides[auth.optional_auth]=lambda:None
            try:
                with TestClient(app) as client:self.assertEqual(client.post('/api/broker-flow/import',json=body).status_code,401)
            finally:app.dependency_overrides.clear()
        app.dependency_overrides[auth.require_admin]=lambda:{'role':'admin'}
        try:
            with patch('app.repositories.broker_flow.db.query',return_value=[{'volume':400,'market':'上市'}]), TestClient(app) as client:
                self.assertEqual(client.post('/api/broker-flow/import',json=body).status_code,422)
        finally:app.dependency_overrides.clear()

    def test_tags_hints_auto_date_match_and_inbox_archival(self):
        # 1) 驗證檔名與標頭提示萃取
        self.assertEqual(b.extract_hints('', '2330.csv'), {'stock_id': '2330', 'trade_date': None})
        self.assertEqual(b.extract_hints('', '2330 (1).csv'), {'stock_id': '2330', 'trade_date': None})
        self.assertEqual(b.extract_hints('', '1151218_3265.csv'), {'stock_id': '3265', 'trade_date': date(2026, 12, 18)})
        self.assertEqual(b.extract_hints('', '2330_20261218.csv'), {'stock_id': '2330', 'trade_date': date(2026, 12, 18)})

        # 2) 無日期標頭的 TWSE CSV（含隔日沖 9268 凱基台北買超 + 八大官股 1040 臺銀賣超）→ 應由成交量+價位自動配對日期並歸檔
        twse_no_date = '\n'.join([
            '券商買賣證券日報表查詢系統',
            '序,證券商,成交單價,買進股數,賣出股數',
            '1,9268凱基-台北,100.0,300,0',
            '2,1040臺銀,100.0,0,200',
            '3,9800元大,100.0,0,100',
        ])
        with tempfile.TemporaryDirectory() as tmp:
            inbox = Path(tmp) / 'inbox'
            store = Path(tmp) / 'store'
            inbox.mkdir()
            (inbox / '2330.csv').write_bytes(twse_no_date.encode('cp950'))
            (inbox / '9999.csv').write_text('序,證券商,成交單價,買進股數,賣出股數\n1,9268凱基-台北,50,100,0\n2,1040臺銀,50,0,100', encoding='utf-8')

            def fake_query(sql, params=None):
                if 'FROM stock' in sql:
                    return [{'stock_id': params['s'], 'market': '上市'}] if params['s'] in ('2330', '9999') else []
                if 'FROM price_daily' in sql:
                    if params['s'] == '2330':
                        return [
                            {'trade_date': date(2026, 12, 18), 'volume': 300, 'low': 99.0, 'high': 101.0},
                            {'trade_date': date(2026, 12, 17), 'volume': 900, 'low': 95.0, 'high': 98.0},
                        ]
                    return [{'trade_date': date(2026, 12, 17), 'volume': 9999, 'low': 50.0, 'high': 52.0}]
                return []

            with patch.object(b.db, 'query', side_effect=fake_query):
                rep = b.scan_inbox(inbox, directory=store, persist_pg=False)

            self.assertEqual(rep['total'], 2)
            self.assertEqual(rep['imported'], 1)
            self.assertEqual(rep['waiting_price'], 1)
            self.assertEqual(rep['failed'], 0)
            # 2330.csv 應已移至 archived/2026-12-18/；9999.csv 待行情留在收件夾
            self.assertFalse((inbox / '2330.csv').exists())
            self.assertTrue((inbox / '9999.csv').exists())
            archived = list((inbox / 'archived' / '2026-12-18').glob('2330_*.csv'))
            self.assertEqual(len(archived), 1)
            r2330 = next(x for x in rep['results'] if x['file'] == '2330.csv')
            self.assertEqual(r2330['daytrade_buy_pct'], 100.0)
            self.assertAlmostEqual(r2330['gov_bank_net_lots'], -0.2, places=2)

        # 3) Top15 來源不可冒充完整官方 CSV 通過吃貨／倒貨篩選
        top15_item = {'broker_flow': {'trade_date': '2026-12-18', 'source': 'nstock_top15', 'signal': 'top15_only'}}
        self.assertFalse(b.check(top15_item, 'broker_accumulation', '2026-12-18')['passed'])

        # 4) /api/broker-flow/scan-inbox 需要管理員權限
        app.dependency_overrides[auth.optional_auth] = lambda: None
        try:
            with TestClient(app) as client:
                self.assertEqual(client.post('/api/broker-flow/scan-inbox').status_code, 401)
        finally:
            app.dependency_overrides.clear()
