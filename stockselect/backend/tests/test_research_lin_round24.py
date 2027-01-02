import research  # noqa: F401
import unittest
import re

import numpy as np
import pandas as pd
import research_lin_round24 as s
from research_lin_round24_reserve import reserve
from research_lin_round24_diagnostics import log_weight


def read(name):
    return pd.read_csv(s.OUT/(name+".csv"))


class TestFeatures(unittest.TestCase):
    def setUp(self):
        prior=np.ones((4,20))
        prior[1,0]=3
        prior[2,5]=np.nan
        self.f=s.at_close(np.array([100.,104,100,100]),np.array([105.,106,100,104]),
                          np.array([100.,100,100,99]),np.array([104.,103,100,104]),
                          np.full(4,100.),np.full(4,1000.),np.array([100.,-100,1001,np.nan]),
                          np.array([29.,30,31,30]),prior)
        self.g=s.at_three(np.array([[10.,10,10],[9.,10,11],[10.,11,9],[11.,11,11]]),
                          np.array([[60.,60,60],[10.,20,30],[70.,70,70],[60.,60,np.nan]]),
                          np.full(4,10.),np.full(4,100.),np.full(4,10.))

    def test_candle_edges(self):
        self.assertEqual(self.f["candle"].tolist(),["strong","shadow","flat","top"])
        self.assertTrue(np.isnan(self.f["S"][2]))

    def test_flow(self):
        self.assertEqual(self.f["flow"].tolist(),["buy","sell","missing","missing"])

    def test_position(self):
        self.assertEqual(self.f["position"].tolist(),["low_first","high_repeat","missing","high_first"])

    def test_all_three_closes(self):
        np.testing.assert_equal(self.g["KV"],[1.,0,0,np.nan])
        np.testing.assert_equal(self.g["F"],[0.,0,1,np.nan])

    def test_stagnation(self):
        np.testing.assert_equal(self.g["P"],[1.,0,0,np.nan])
        np.testing.assert_equal(self.g["U"],[0.,1,0,np.nan])


class TestExecution(unittest.TestCase):
    def setUp(self):
        self.t=pd.DataFrame(dict(engine="E2",entry=1,exit=2,ret=.1,prio=0.,j=range(4),
                                 stock=list("abcd"),r9_idx=range(4),tier=[1,1,1,0],burst=[1,0,1,1],
                                 can_delay=[True,False,False,True],K=[1,1,1,1],KV=[0,1,1,1],A=[0,1,0,1]))
        self.paths=[np.array([1.,1.1]) for _ in range(4)]
        self.waits={k:(4,5,.2,np.array([1.,1.2])) for k in [0,3]}

    def test_rank_never_changes_tiers(self):
        _,_,r,_=s.strategy(self.t,self.paths,self.waits,{},"EarlyA")
        np.testing.assert_equal(r,[2,2,2,1])

    def test_no_wait_for_nonburst(self):
        sub,_,_,c=s.strategy(self.t,self.paths,self.waits,{},"WaitKV")
        np.testing.assert_equal(sub.r9_idx.to_numpy(),[1,3])
        np.testing.assert_equal(sub.entry.to_numpy(),[1,4])
        np.testing.assert_equal(c,[False,True])

    def test_reservation_for_unfilled(self):
        sub,legs,_,blocked=reserve(self.t,self.paths,self.waits,(),9)
        np.testing.assert_equal(blocked,[False,False,True,False])
        np.testing.assert_equal(legs[2],np.ones(4))
        self.assertEqual(sub.ret.iat[2],0)
        self.assertEqual(sub.exit.iat[2],4)
        np.testing.assert_equal(legs[0],[1.,1.,1.,1.,1.2])
        np.testing.assert_equal(legs[1],self.paths[1])

    def test_end_of_data_and_exclusion(self):
        sub,legs,_,_=reserve(self.t,self.paths,{},["a","d"],3)
        self.assertEqual(sub.r9_idx.tolist(),[1,2])
        np.testing.assert_equal(legs[1],[1.,1.])

    def test_exit_wait_for_sellable(self):
        t=self.t.assign(F=1.,P=0.,exit=6)
        o=np.ones((7,4))
        sell=np.ones_like(o,dtype=bool)
        sell[4:6,0]=False
        sell[4:,2]=False
        out=s.exits(t,np.arange(4),(o,None,None,None,sell),[np.ones(6)]*4)
        self.assertEqual(out[0][1],6)
        self.assertNotIn(2,out)
        self.assertNotIn(1,out)
        self.assertEqual(out[3][1],4)

    def test_log_weights(self):
        self.assertEqual(log_weight(np.array([0.]))[0],1.)
        r=np.array([.4,0.,-.2])
        self.assertAlmostEqual(np.exp(log_weight(r)@r),np.prod(1+r))


class TestResearch(unittest.TestCase):
    def test_registered(self):
        d=read("seeds")
        self.assertEqual(len(d),19200)
        s.verify(d)
        self.assertFalse(read("verdict").passed.any())
        self.assertEqual(len(read("verdict")),15)
        self.assertEqual(read("verdict").iloc[0].failed,"periods")

    def test_events(self):
        x=read("episodes")
        self.assertEqual(len(x),1052)
        self.assertTrue((x.vol_ratio>=3).all())
        self.assertTrue((pd.to_datetime(x.day).dt.dayofweek==3).all())
        self.assertTrue((x.loc[x.d120.notna(),"can_delay"]).all())
        self.assertTrue((x.delay_day.notna()==x.can_delay).all())
        for key,n in [("now",963),("delay",933)]:
            block=s.event_frame(x,key)
            self.assertEqual(len(block),n)
            data=read("events")
            row=data[(data.clock==key)&(data.segment==s.ALL)&(data.test=="all")].iloc[0]
            for col,v in s.describe(block,key).items():
                self.assertAlmostEqual(row[col],v,places=7)

    def test_directions(self):
        d=read("contrasts")
        gates=read("event_verdict").set_index("test")
        for k,g in d.groupby("test"):
            for metric in ("hit","loss"):
                self.assertEqual(s.direction(g,metric),gates.at[k,metric])
        self.assertFalse(gates.hit.isin(["higher","lower"]).any())

    def test_reconcile_all_seeds(self):
        g=read("attribution").groupby("seed")
        x=read("seeds")
        block=x[(x["mode"]=="regular")&(x.segment==s.FULL)].pivot(index="seed",columns="variant",values="cagr")
        delta=block.Wait-block.Layer
        np.testing.assert_allclose(g.gain.sum(),delta,atol=1e-8)
        self.assertAlmostEqual(read("by_stock").gain.sum(),delta.mean(),places=7)
        for k in ["Wait","Layer"]:
            np.testing.assert_equal(g[k].sum().to_numpy(),x[(x["mode"]=="regular")&(x.segment==s.FULL)&
                                    (x.variant==k)].sort_values("seed").entries.to_numpy())

    def test_case(self):
        trace=read("trace_3680")
        self.assertTrue((trace.iloc[:,3:].sum(axis=1)==200).all())
        a=trace[trace.signal=="2019-07-11"].set_index("variant")
        self.assertEqual(a.at["Wait","full_before"],200)
        self.assertEqual(a.at["Layer","filled"],200)
        d=read("reserve_seeds")
        self.assertEqual(len(d),1200)
        x=d[(d["mode"]=="regular")&(d.segment==s.FULL)]
        self.assertEqual(x.focus.sum(),200)
        self.assertEqual((x.gainWait>0).sum(),193)
        self.assertAlmostEqual(x.gainWait.median(),3.76,places=2)

    def test_reports(self):
        report=s.OUT.parent/"lin_round24_20261222.html"
        html=report.read_text(encoding="utf8")
        self.assertEqual(html.count("<section "),14)
        self.assertEqual(html.count("<input "),14)
        for ident in re.findall(r'<input id="(\w+)"',html):
            self.assertIn(f'for="{ident}"',html)
            self.assertIn(f'#{ident}:checked ~ #view{ident}',html)
            self.assertIn(f'id="view{ident}"',html)
        for dest in re.findall(r'href="([^"]+)"',html):
            if not dest.startswith("https:"):
                self.assertTrue((report.parent/dest).is_file(),dest)
        for body in (html,report.with_suffix(".md").read_text(encoding="utf8")):
            self.assertNotIn("nan%",body.lower())
            self.assertIn("3680",body)
            self.assertIn("29.28%",body)
