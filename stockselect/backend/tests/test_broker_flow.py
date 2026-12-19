from datetime import date
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import broker_flow as b, auth
from app.main import app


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
            with patch('app.routers.broker_flow.db.query',return_value=[{'volume':400,'market':'上市'}]), TestClient(app) as client:
                self.assertEqual(client.post('/api/broker-flow/import',json=body).status_code,422)
        finally:app.dependency_overrides.clear()
