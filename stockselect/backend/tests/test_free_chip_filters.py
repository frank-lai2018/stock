from datetime import date, timedelta
from unittest import TestCase
from app.services.decision import decision_combinations
from app.services.free_chip_filters import evaluate, LABELS


class FreeChipFiltersTest(TestCase):
    def rows(self):
        return [dict(trade_date=date(2026,12,18)-timedelta(days=n), volume=100000,
                     trust_net=3000, foreign_net=100, margin_balance=100,
                     short_balance_shares=1000, daytrade_volume_shares=30000) for n in range(21)]

    def test_thresholds_and_units(self):
        rows=self.rows()
        for code in ('trust_accumulation','foreign_buying','institution_sync','low_daytrade','low_margin_growth'):
            self.assertTrue(evaluate(code,rows)['passed'], code)
        rows[0]['daytrade_volume_shares']=40000
        self.assertFalse(evaluate('low_daytrade',rows)['passed'])
        rows[0]['margin_balance']=110
        self.assertFalse(evaluate('low_margin_growth',rows)['passed'])
        rows[0]['short_balance_shares']=900
        self.assertTrue(evaluate('short_covering',rows)['passed'])
        rows[0]['volume']=135000
        rows[0]['daytrade_volume_shares']=30000
        self.assertTrue(evaluate('effective_volume',rows)['passed'])

    def test_incomplete_and_invalid_data_never_pass(self):
        rows=self.rows()
        self.assertFalse(evaluate('effective_volume',rows[:20])['passed'])
        rows[2]['foreign_net']=None
        self.assertFalse(evaluate('foreign_buying',rows)['passed'])
        rows[0]['daytrade_volume_shares']=100001
        self.assertFalse(evaluate('low_daytrade',rows)['passed'])
        rows[5]['margin_balance']=0
        self.assertFalse(evaluate('low_margin_growth',rows)['passed'])
        self.assertFalse(evaluate('trust_accumulation',rows,as_of='2026-12-19')['passed'])

    def test_holder_window_requires_quality_and_declining_small_holder_count(self):
        weeks=[dict(data_date=(date(2026,11,13)+timedelta(days=i*7)).isoformat(),
                    quality_ok=True,big1000_pct=40+i,small_holders=500-i) for i in range(5)]
        self.assertTrue(evaluate('holders_retail',self.rows(),weeks,'2026-12-18')['passed'])
        weeks[-1]['quality_ok']=False
        self.assertFalse(evaluate('holders_retail',self.rows(),weeks,'2026-12-18')['passed'])

    def test_combinations_preserve_all_any_semantics(self):
        codes=['trust_accumulation','low_daytrade']
        item={'stock_id':'2330','close':100,'trend_template':True,
              'strategies':[{'key':'breakout','status':'priority','score':90}],
              'free_chip_checks':{'trust_accumulation':{'passed':True,'reason':'ok'},
                                  'low_daytrade':{'passed':False,'reason':'50%'}}}
        for logic,count in [('all',0),('any',1)]:
            out=decision_combinations.filter_scan({'items':[item]},codes,logic,'breakout')
            self.assertEqual(len(out['items']),count)
        self.assertEqual(len(decision_combinations.parse_conditions(','.join(LABELS))),8)


class MarketActivityParserTest(TestCase):
    def test_date_and_schema_are_checked(self):
        import sys
        from pathlib import Path
        sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
        from update_market_activity import parse
        payload={'date':'20261217','tables':[{'fields':['證券代號','當日沖銷交易成交股數'],
                  'data':[['0050','1,000'],['2330','--']]}]}
        self.assertEqual(parse(payload,'2026-12-17','daytrade'),[('0050',1000)])
        flat={'date':'20261217','title':'信用額度總量管制餘額表','fields':['代號']+['x']*14,
              'data':[['2330']+['0']*11+['5,000']+['0']*2]}
        self.assertEqual(parse(flat,'2026-12-17','short'),[('2330',5000)])
        with self.assertRaises(ValueError): parse(payload,'2026-12-18','daytrade')
        with self.assertRaises(ValueError): parse(payload,'2026-12-17','short')
