import research  # noqa: F401
from contextlib import redirect_stdout
import io
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
import pandas as pd
import numpy as np
import research_lin_round26 as s
import research_lin_round26_sim as sim
import research_lin_round26_results as results
from research_lin_round26_diagnostics import nonoverlap,prices


def read(name):
    return pd.read_csv(s.OUT/(name+".csv"))


class Legs(unittest.TestCase):
    def setUp(self):
        self.op=np.array([100.,112,120,115,119,121])
        self.close=np.array([112.,126,111,120,123,121])
        self.lo=np.full(6,98.)
        self.buy=np.ones(6,bool)
        self.sell=np.ones(6,bool)
        self.bear=np.zeros(6,bool)
        self.path=self.close*.999/100.1-.006

    def create(self):
        return s.make_legs(self.path,self.op,self.close,self.lo,self.buy,self.sell,self.bear,7)

    def test_first_close_next_open(self):
        l=self.create()
        self.assertEqual(l["10"].entry,8)
        self.assertEqual(l["next"].entry,9)
        self.assertEqual(l["time"].entry,12)
        self.assertAlmostEqual(l["10"].hold[-1],121*.999/(112*1.001)-.006)

    def test_trigger_never_uses_terminal_value(self):
        self.assertIsNone(s.trigger(np.array([1.,1.09,1.30]),"10"))
        self.assertIsNone(s.trigger(np.ones(5),"time"))

    def test_second_leg_separate_day(self):
        self.path[0]=1.30
        l=self.create()
        self.assertGreater(l["next"].entry,l["10"].entry)

    def test_no_retry(self):
        self.buy[1]=False
        l=self.create()
        self.assertIsNone(l["10"])
        self.assertIsNone(l["next"])

    def test_bear_blocks_next_open(self):
        self.bear[0]=True
        self.assertIsNone(self.create()["10"])

    def test_previous_locked_stop_blocks(self):
        self.sell[0]=False
        self.lo[0]=78.
        self.assertIsNone(self.create()["10"])

    def test_gap_blocks(self):
        self.op[1]=75
        self.assertIsNone(self.create()["10"])

    def test_intraday_stop_after_purchase(self):
        self.path[1]=.8*.999-.006
        leg=s.make_legs(self.path[:2],self.op[:2],self.close[:2],np.array([100.,70.]),
                        self.buy[:2],self.sell[:2],self.bear[:2],7)["10"]
        self.assertEqual(leg.entry,leg.exit)
        self.assertAlmostEqual(leg.hold[-1],.80*100*.999/112-.006)

    def test_early_exit_uses_later_open(self):
        a=self.create()["10"]
        self.assertTrue(a.early)
        self.assertAlmostEqual(a.weak[-1],115*.999/(112*1.001)-.006)
        self.sell[3]=False
        b=self.create()["10"]
        self.assertAlmostEqual(b.weak[-1],119*.999/(112*1.001)-.006)
        self.assertEqual(len(b.weak),4)
        result,early=prices(b,self.op[1:],self.close[1:],self.sell[1:],.08)
        self.assertTrue(early)
        self.assertAlmostEqual(result,b.weak[-1])

    def test_future_price_cannot_change_fills(self):
        a=self.create()["10"]
        self.close[4:]=999.
        self.path[4:]=9.
        b=self.create()["10"]
        np.testing.assert_equal(a.weak,b.weak)
        self.assertEqual(a.entry,b.entry)

    def test_nonoverlap(self):
        a=pd.DataFrame(dict(stock=["a","a","b","a"],signal=[1,3,5,6],entry=[2,4,6,7],end=[4,8,9,10]))
        self.assertEqual(nonoverlap(a).tolist(),[True,False,True,True])


class Book(unittest.TestCase):
    def run_book(self,v,day=2):
        ds=pd.date_range("2018-01-01",periods=6)
        t=pd.DataFrame(dict(entry=[1,day],exit=[4,5],r9_idx=[0,1],j=[0,1],stock=["a","b"],
                            tier=[1,0],ret=[.20,.10],F3=[1,0]))
        paths=[np.array([1.12,1.15,1.19,1.2]),np.linspace(1,1.1,6-day)]
        leg=s.Leg(2,4,np.array([1.,1.,1.10]),np.array([1.,.96]))
        data=(ds,1,t,paths,2,[{"10":leg},{"10":None}])
        task=("case","regular",2,v)
        with tempfile.TemporaryDirectory() as temp,patch.object(s,"CACHE",Path(temp)),patch.object(s.r,"N",2),patch.object(
                s.r.pf,"SEGMENTS",[(s.FULL,"case","2018-01-02","2018-01-07")]),redirect_stdout(io.StringIO()):
            pd.to_pickle(data,s.CACHE/"case_regular.pkl")
            sim.simulate(task)
            a,b=pd.read_pickle(sim.cache(task))
            return a.iloc[0],b.iloc[0]

    def test_new_priority(self):
        a,b=self.run_book("CashHold")
        self.assertEqual(b.entries,2)
        self.assertEqual(b.missed,1)
        self.assertEqual(b.adds,0)
        self.assertAlmostEqual(a.total,15.)

    def test_add_priority(self):
        a,b=self.run_book("FirstWeak")
        self.assertEqual(b.adds,1)
        self.assertEqual(b.early,1)
        self.assertEqual(b.entries,1)
        self.assertAlmostEqual(a.total,9.)

    def test_reuse_day_after(self):
        self.assertEqual(self.run_book("FirstWeak",3)[1].entries,1)
        self.assertEqual(self.run_book("FirstWeak",4)[1].entries,2)

    def test_reserved_stays_locked(self):
        a,b=self.run_book("HalfWeak",3)
        self.assertEqual(b.entries,2)
        self.assertEqual(b.adds,1)
        self.assertAlmostEqual(a.total,6.5)


class Results(unittest.TestCase):
    def test_baseline(self):
        data=read("seeds")
        results.verify(data)
        self.assertEqual(len(data),s.r.N*8*len(s.RULES))
        self.assertEqual(len(sim.tasks()),78)

    def test_verdict(self):
        a=results.gates(read("accounts"))
        self.assertFalse(a.passed.any())
        self.assertEqual(len(a),15)
        pd.testing.assert_frame_equal(a,read("verdict"))

    def test_attribution(self):
        d=read("funding")
        np.testing.assert_allclose(d.gap,d.add_points+d.core_gap,atol=1e-8)
        a=read("activity")
        self.assertTrue(a.exposure.between(0,100).all())
        self.assertTrue((a.early<=a.adds).all())
        self.assertTrue(a[a.variant=="Layer"].adds.eq(0).all())

    def test_cash_totals(self):
        a=read("funding")
        a=a[a.key==s.FULL].set_index("variant")
        d=read("orders")
        b=d[(d.key==s.FULL)&(d.trigger=="10")]
        for v,k,z in [("CashHold","cash","missed"),("CashWeak","fundedweak","missedweak")]:
            self.assertAlmostEqual(a.at[v,"adds"],b[k].sum()/200)
            self.assertAlmostEqual(a.at[v,"missed"],b[z].sum()/200)
        self.assertTrue((b.before>=10-1e-8).all())
        self.assertEqual(len(b),1431)

    def test_trails(self):
        x=read("trails")
        a=x[x.key==s.FULL]
        self.assertEqual(a.hold.ge(100).sum(),20)
        self.assertEqual(a.ret8.ge(100).sum(),0)
        self.assertEqual(a.clean.sum(),875)
        self.assertAlmostEqual((a.ret8-a.hold).mean(),-3.27,places=2)
        g=read("orders")
        g=g[g.trigger=="10"]
        np.testing.assert_allclose(g.weak,x.ret8,atol=1e-8)

    def test_reports(self):
        report=s.OUT.parent/"lin_round26_20261222.html"
        text=report.read_text(encoding="utf8")
        controls=re.findall(r'<input id="(\w+)"',text)
        self.assertEqual(len(controls),13)
        for ident in controls:
            self.assertIn(f'for="{ident}"',text)
            self.assertIn(f'#{ident}:checked ~ #view{ident}',text)
            self.assertIn(f'id="view{ident}"',text)
        for link in re.findall(r'href="([^"]+)"',text):
            if not link.startswith("https:"):
                self.assertTrue((report.parent/link).is_file(),link)
        for body in (text,report.with_suffix(".md").read_text(encoding="utf8")):
            self.assertNotIn("nan%",body.lower())
            self.assertIn("1,431",body)
