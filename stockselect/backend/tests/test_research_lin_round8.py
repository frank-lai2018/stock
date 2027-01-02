import research  # noqa: F401
import unittest
import numpy as np
import pandas as pd

import research_lin_round8 as r


class TimingTests(unittest.TestCase):
    def setUp(self):
        self.mt = pd.DataFrame(dict(mkt_dd=-.10, eq_idx=100.), index=pd.bdate_range("2025-01-01", periods=55))
        self.raw = pd.DataFrame(dict(engine=["E1","E1","E2","E1","E1"], i=[2,2,3,21,45]))

    def test_distinct_prior_dates_excludes_today_and_expires(self):
        gates = r.gates(self.mt,self.raw)
        self.assertEqual(gates.previous_days.iat[21],1)
        self.assertTrue(gates.S2.iat[22])
        self.assertFalse(gates.S2.iat[23])
        self.assertEqual(gates.previous_days.iat[45],0)

    def test_five_days_reset_and_three_percent_boundary(self):
        self.mt.iloc[20,0] = -.0999
        self.mt.iloc[22,1] = 103.
        self.mt.iloc[23,1] = 102.99
        x = r.gates(self.mt,self.raw)
        self.assertFalse(x.D5.iat[24])
        self.assertTrue(x.D5.iat[25])
        self.assertTrue(x.R3.iat[22])
        self.assertFalse(x.R3.iat[23])

    def test_future_changes_do_not_change_prior_gates(self):
        self.mt.iloc[31:,1] = .01
        x = r.gates(self.mt,self.raw)
        y = r.gates(self.mt.iloc[:31],self.raw[self.raw.i < 31])
        pd.testing.assert_frame_equal(x.iloc[:31],y)

    def test_full_window_excludes_early_exits_near_end_and_delayed_sales(self):
        c = pd.DataFrame(dict(i=[8,9,8,8,8], entry=[9,10,9,9,9],
                              exit=[69,12,70,68,30], closed=[True,True,True,False,True]))
        self.assertEqual(r.eligible(c,8,70).tolist(),[True,False,False,False,True])

    def test_filter_preserves_ai_and_matching_paths(self):
        c = pd.DataFrame(dict(engine=["E1","E2","E1"], S2=[False,False,True], prio=[0,1,0]))
        acc = dict(c=c, paths=["a","b","c"])
        selected, paths = r.subset(acc,"S2","mix")
        self.assertEqual(paths,["b","c"])
        self.assertEqual(selected.engine.tolist(),["E2","E1"])
        self.assertEqual(r.subset(acc,"S2","solo")[1],["c"])
        self.assertEqual(r.subset(acc,"E2","E2")[1],["b"])
        self.assertTrue(r.paired_order(c,7).prio.idxmax()==1)

    def test_pass_criteria_reject_a_weak_recent_period_or_deeper_drawdown(self):
        rows = []
        for seg,*_ in r.pf.SEGMENTS:
            rows.append(dict(segment=seg, rule="E2", mode="E2", cagr=10, mdd=-20))
            rows.append(dict(segment=seg, rule="0050", mode="bench", cagr=12, mdd=-30))
            for rule in r.FILTERS:
                rows.append(dict(segment=seg, rule=rule, mode="mix",
                            cagr=9 if seg=="2024-26" and rule=="R3" else 11,
                            mdd=-21 if rule=="S2" else -20))
        self.assertEqual(r.verdict(pd.DataFrame(rows)).passed.tolist(),[True,False,False])
