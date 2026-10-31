from datetime import date
import tempfile
import unittest
from unittest.mock import patch
from app import strategy_lab as lab,ledger

class StrategyLabTest(unittest.TestCase):
    def test_read_does_not_create_storage_and_revision_is_append_only(self):
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'new'
            with lab.connect(directory=path) as conn:
                self.assertIsNone(conn)
            self.assertFalse(path.exists())
            self.assertEqual(lab.archive('official','6672',{'eps':1},directory=path),1)
            self.assertEqual(lab.archive('official','6672',{'eps':1},directory=path),0)
            self.assertEqual(lab.archive('official','6672',{'eps':2},directory=path),1)
            with lab.connect(directory=path) as conn:
                rows=conn.execute('SELECT * FROM evidence ORDER BY id').fetchall()
                self.assertEqual(len(rows),2)
                self.assertIsNone(rows[0]['published_at'])

    def test_disposal_respects_observation_and_period_dates(self):
        record={'stock_id':'6672','source':'https://openapi.twse.com.tw/v1/announcement/punish',
                'observed_at':'2026-10-28T20:00:00+08:00','payload':{'DispositionPeriod':'115/10/28～115/11/03','Detail':'每2分鐘撮合'}}
        with patch.object(lab,'evidence',return_value=[record]):
            self.assertEqual(lab.restrictions([{'stock_id':'6672'}],'2026-10-27')[0]['trading_restrictions']['status'],'unknown')
            self.assertEqual(lab.restrictions([{'stock_id':'6672'}],'2026-10-29')[0]['trading_restrictions']['status'],'disposal')
            self.assertEqual(lab.restrictions([{'stock_id':'6672'}],'2026-11-04')[0]['trading_restrictions']['status'],'unknown')

    def test_fifo_preserves_original_trade_id_for_strategy_attribution(self):
        txns=[{'id':1,'action':'buy','trade_date':date(2026,10,1),'shares':100,'price':10},
              {'id':2,'action':'buy','trade_date':date(2026,10,2),'shares':100,'price':12},
              {'id':3,'action':'sell','trade_date':date(2026,10,3),'shares':150,'price':11}]
        closed=ledger.build(txns)['closed']
        self.assertEqual([x['buy_trade_id'] for x in closed],[1,2])
        self.assertEqual([x['sell_trade_id'] for x in closed],[3,3])

    def test_diagnostic_never_reconstructs_missing_history_with_current_data(self):
        with patch('app.decision_snapshots.exists',return_value=True),patch('app.db.query',return_value=[]),patch.object(lab,'evidence',return_value=[]):
            r=lab.diagnose('6672',date(2026,8,19))
            self.assertEqual(r['status'],'unavailable')
            self.assertFalse(r['scans'])

    def test_paper_does_not_invent_forward_snapshots(self):
        with patch('app.decision_snapshots.exists',return_value=True),patch('app.db.query',return_value=[]):
            with self.assertRaisesRegex(ValueError,'前向快照'):
                lab.paper_update()

    def test_disposal_records_are_not_hidden_by_recent_financial_versions(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(lab,'LOCAL',folder):
            lab.archive('https://openapi.twse.com.tw/v1/announcement/punish','6672',{'DispositionPeriod':'1151028~1151103'})
            for i in range(205):
                lab.archive('financial','2330',{'revision':i})
            self.assertEqual(len(lab.evidence(disposal=True)),1)
            self.assertEqual(lab.evidence('6672')[0]['stock_id'],'6672')

    def test_publication_rejects_nonofficial_and_future_claims(self):
        from app.routers.strategy_lab import Publication,publication
        from fastapi import HTTPException
        from datetime import datetime,timedelta
        for source,stamp in [('https://twse.com.tw.evil.example/a',datetime.now(lab.TAIPEI)),
                             ('https://mops.twse.com.tw/a',datetime.now(lab.TAIPEI)+timedelta(days=1))]:
            with patch.object(lab,'archive') as save,self.assertRaises(HTTPException):
                publication(Publication(stock_id='6672',source=source,published_at=stamp,title='測試'))
            save.assert_not_called()
