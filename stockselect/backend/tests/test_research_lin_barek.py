import research  # noqa: F401
import unittest
import pandas as pd

from research_lin_barek import spindles, weekly, OUT, TECH_INDUSTRIES
from research_lin_barek_summary import attach
from research_lin_barek_pullback import pool, paired
from research_lin_barek_profit import profit
from research_lin_barek_level import levels
from research_lin_barek_location import classify


def bars(o,h,l,c):
    dates = pd.bdate_range('2021-01-04',periods=len(o))
    df = pd.DataFrame(dict(o=o,h=h,l=l,c=c,vol=100,amt=30000000),index=dates)
    df.columns = pd.MultiIndex.from_product([df.columns,['X']])
    return df


class TestBareK(unittest.TestCase):
    def test_reclaim_is_not_intraday_hold(self):
        b = bars([11,11,11,10,9,10],[12,12,12,11,11,11],[9,9,9,9,8,7],[11,11,11,10,10,9])
        pair, held = spindles(b)
        self.assertTrue(pair.iloc[-1,0])
        self.assertFalse(held.iloc[-1,0])
        b.iloc[-1,b.columns.get_loc(('h','X'))] = 7
        self.assertFalse(spindles(b)[0].iloc[-1,0])

    def test_current_week_high_excluded(self):
        b = bars([9]*64,[10]*60+[19]*4,[8]*64,[9]*64)
        top, opening = weekly(b)
        self.assertEqual(top.iloc[-1,0],10)
        self.assertEqual(opening.iloc[-1,0],9)
        self.assertTrue(pd.isna(top.iloc[59,0]))

    def test_pullback_needs_growth_and_volume(self):
        b = bars([10]*22,[11]*22,[8]*22,[10]*21+[9])
        m = pd.DataFrame({'X':[21,21]},index=pd.to_datetime(['2020-11-01','2020-12-01']))
        idx = pd.Series([100]*21+[95],index=b.index)
        self.assertFalse(pool(b,(m,m),idx).iloc[-1,0])
        b.iloc[-1,b.columns.get_loc(('vol','X'))] = 99
        self.assertTrue(pool(b,(m,m),idx).iloc[-1,0])
        self.assertFalse(pool(b,(m,m*0),idx).iloc[-1,0])
        idx.iloc[10] = float('nan')
        self.assertFalse(pool(b,(m,m),idx).iloc[-1,0])

    def test_snapshot_coverage(self):
        t = pd.read_csv(OUT/'lin_barek_cases.csv',dtype={'stock':str})
        chips = pd.read_csv(OUT/'lin_barek_chips.csv',dtype=str)
        self.assertTrue(t.industry.isin(TECH_INDUSTRIES).all())
        self.assertEqual(len(attach(t,chips)),len(t))
        with self.assertRaises(ValueError):
            attach(t,chips.iloc[:-4])
        a = t[t.kind=='pre']
        self.assertEqual(len(a),3)
        self.assertTrue((a.margin_down.eq(1) & a.foreign_buy.eq(1) & a.volume_ratio.lt(1)).all())

    def test_old_low_is_fixed_before_touch(self):
        b = bars([10]*121,[11]*121,[9]*119+[7,7],[10]*119+[8,8])
        ref,touch,recovered = levels(b)
        self.assertEqual(ref.iloc[-1,0],9)
        self.assertTrue(touch.iloc[-1,0])
        self.assertFalse(recovered.iloc[-1,0])

    def test_eps_lag_and_missing(self):
        z = pd.DataFrame({'stock':['s']*4, 'day':['2017-01-01','2017-04-01','2026-09-30','2026-10-01']})
        p = profit(z,{'s':'10'+'1'*37})
        self.assertEqual(p.iloc[:3].tolist(),[1,0,1])
        self.assertTrue(pd.isna(p.iloc[3]))

    def test_date_matching(self):
        rows = []
        for year in ('2021','2024'):
            for d,m,r in [('01-01',0,3),('01-01',1,7),('01-02',0,100)]:
                rows.append((year+'-'+d,m,r))
        x = paired(pd.DataFrame(rows,columns=['day','match','net']))
        self.assertEqual(x.delta.tolist(),[4,4])

    def test_pullback_trades(self):
        t = pd.read_csv(OUT/'lin_barek_pull_trades.csv')
        self.assertFalse(t.duplicated(['stock','day']).any())
        self.assertTrue((t.entry > t.day).all())
        self.assertTrue((t.exit > t.entry).all())
        self.assertFalse((t.day < t.groupby('stock').exit.shift()).any())
        self.assertTrue(t.loc[t.match.eq(1),['foreign_buy','margin_down']].eq('1').all().all())

    def test_position_uses_only_completed_bars(self):
        b = bars([10]*61,[15]*60+[100],[8]*61,[9]*61)
        small,wick,pos = classify(b)
        self.assertTrue(small.iloc[-1,0] and wick.iloc[-1,0])
        self.assertAlmostEqual(pos.iloc[-1,0],1/7)

    def test_candidate_denominators(self):
        t = pd.read_csv(OUT/'lin_barek_case_pool.csv',dtype=str)
        self.assertEqual(t.groupby('day').size().tolist(),[189,273,238])
        picks = t[t.margin_down.eq('1') & t.foreign_buy.eq('1')]
        self.assertEqual(picks.groupby('day').size().tolist(),[98,78,75])
        self.assertTrue({('2026-12-01','6173'),('2026-12-11','3529'),
                         ('2026-12-14','3661')}.issubset(set(zip(picks.day,picks.stock))))
