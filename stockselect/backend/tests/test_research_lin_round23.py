import research  # noqa: F401
import unittest
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round23 as s
from research_lin_round23_diagnostics import matched_subset


class Features(unittest.TestCase):
    def test_thursday_and_no_future(self):
        dates=pd.bdate_range(end="2026-12-18",periods=150)
        c=pd.DataFrame({"A":np.full(len(dates),10.)},index=dates)
        c.iloc[-7]=12
        c.iloc[-2]=15
        b=SimpleNamespace(index=dates,c=c,h=c.copy())
        for future in (9,1000):
            b.h.iloc[-1]=future
            prior,repeat=s.previous_breaks(b,np.array([148]),np.array([0]))
            self.assertEqual((prior.item(),repeat.item()),(1,1))

    def test_unavailable_history(self):
        dates=pd.bdate_range(end="2026-12-18",periods=90)
        c=pd.DataFrame({"A":np.arange(len(dates),dtype=float)},index=dates)
        b=SimpleNamespace(index=dates,c=c,h=c)
        prev,_=s.previous_breaks(b,np.array([88]),np.array([0]))
        self.assertTrue(np.isnan(prev.item()))

    def test_range_uses_longest_full_window(self):
        v=np.full((5,120),100.)
        v[0,-21]=131
        v[1,-20]=131
        v[2,-61]=131
        v[3,0]=130
        v[4,0]=np.nan
        np.testing.assert_equal(s.range_class(v),np.array([20,0,60,120,np.nan]))

    def test_ma_cross(self):
        m=np.full((5,11),119.)
        m[0,0]=99
        m[2,-1]=120
        m[3,-1]=100
        m[4,0]=np.nan
        labels,fresh,wide=s.ma_class(m,np.full_like(m,110),np.full_like(m,100))
        self.assertEqual(labels.tolist(),["fresh","old","old_wide","other","unknown"])
        np.testing.assert_equal(fresh,np.array([1,0,0,0,np.nan]))
        np.testing.assert_equal(wide,np.array([0,0,1,0,np.nan]))

    def test_volume_cutoffs(self):
        self.assertEqual(s.volume_band(np.array([.99,1,2,3,np.nan])).tolist(),
                         ["dry","moderate","strong","burst","unknown"])

    def test_missing_flow(self):
        score=s.heat_score(np.array([30.,30.,29.]),np.ones(3),np.ones(3),np.array([-1.,np.nan,0.]))
        np.testing.assert_equal(score,np.array([4,np.nan,2]))

    def test_no_tier_crossing(self):
        x=pd.DataFrame(dict(tier=[0,0,1,1,2,2],hot=[0,1,0,1,0,1]))
        for rule in s.RULES:
            name,_=s.RULES[rule]
            if name:
                x[name]=x.hot
            ix,rank=s.select(x,rule)
            tiers=x.tier.to_numpy()[ix]
            for k in [0,1]:
                self.assertTrue(rank[tiers==k].max()+1<=rank[tiers==k+1].min())
        ix,_=s.select(x,"DropHot")
        self.assertEqual(ix.tolist(),[0,2,4])

    def test_random_reductions_preserve_each_stratum(self):
        d=np.repeat([1,2],6)
        t=np.tile([0,1,2,0,1,2],2)
        keep=np.arange(len(t))%3!=1
        for seed in range(5):
            ix=matched_subset(d,t,keep,seed)
            np.testing.assert_equal(np.sort((3*d+t)[ix]),np.sort((3*d+t)[keep]))

    def test_matching_uses_equal_dates(self):
        df=pd.DataFrame(dict(day=[1,1,1,1,2,2,3],tier=[1,1,0,0,0,0,1],first120=True,
                             flag=[1,0,1,0,1,0,0],hit=[100,0,0,0,0,100,0],loss=0))
        res=s.contrast(df,"flag")
        self.assertEqual(res["days"],2)
        self.assertEqual(res["matched_hit"],-25.)


class Outputs(unittest.TestCase):
    def load(self,name):
        return pd.read_csv(s.OUT/(name+".csv"))

    def test_replication(self):
        x=self.load("seeds")
        s.check(x)
        self.assertEqual(len(x),14400)
        pd.testing.assert_frame_equal(s.compare(x),self.load("accounts"),rtol=0,atol=1e-7)

    def test_gates(self):
        g=s.verdict(self.load("accounts"))
        self.assertFalse(g.passed.any())
        self.assertEqual(g[g.variant=="LateBurst"].failed.item(),"periods")

    def test_fixed_cohort(self):
        ep=self.load("episodes")
        self.assertEqual(len(ep),4248)
        self.assertEqual(ep.net20_path.notna().sum(),3876)
        self.assertEqual((ep.net120>=1).sum(),57)
        self.assertEqual((ep.net20_path<=-.10).sum(),813)

    def test_events(self):
        d=self.load("events")
        for k in (*s.GROUPS,"calendar_stage"):
            self.assertEqual(d[(d.segment==s.ALL)&(d.feature==k)].n.sum(),3876)
        verdict=self.load("event_verdict").set_index("feature")
        self.assertEqual(verdict.loc["hot","loss"],"higher")
        self.assertEqual(verdict.loc["moderate","hit"],"higher")

    def test_diagnostics(self):
        d=self.load("diagnostics")
        self.assertEqual(len(d),28)
        a=self.load("accounts")
        for v,other in [("Layer","Layer"),("LateBurst","Late3"),("DropHot","DropHot")]:
            x=a[(a["mode"]=="regular")&(a.variant==v)].set_index("segment")
            y=d[d.variant==other].set_index("segment").loc[x.index]
            np.testing.assert_allclose(x.cagr,y.cagr,atol=1e-8)

    def test_reports(self):
        for ext in ("html","md"):
            doc=(s.OUT.parent/("lin_round23_20261222."+ext)).read_text(encoding="utf8")
            self.assertNotIn("nan%",doc)
            for label in ["2026-12-18","30.35","29.14","22.88","過熱","爆量"]:
                self.assertIn(label,doc)
