import research  # noqa: F401
import unittest
import re
import numpy as np
import pandas as pd
import research_lin_round27 as s
import research_lin_round27_sim as sim
import research_lin_round27_results as results
import research_lin_round27_extra as extra

read=results.read


class Features(unittest.TestCase):
    def test_breadth_excludes_self(self):
        c=np.ones((1,11))
        c[0,:7]=2
        ma=np.ones_like(c)
        cases=np.zeros(2,dtype=int)
        x=s.breadth(c,ma,np.repeat("a",11),cases,np.array([0,10]))
        np.testing.assert_allclose(x,[.6,.7])
        c[0,9]=np.nan
        self.assertTrue(np.isnan(s.breadth(c,ma,np.repeat("a",11),cases,np.array([0,10]))).all())

    def test_sector_only(self):
        c=np.r_[np.ones(11),np.full(11,5.)][None,:]
        a=s.breadth(c,np.ones_like(c),np.repeat(["a","b"],11),np.array([0,0]),np.array([3,14]))
        np.testing.assert_equal(a,[0.,1.])

    def test_sales_switch(self):
        index=pd.date_range("2018-01-01",periods=38,freq="MS")
        history=pd.DataFrame({"a":np.full(len(index),100.)},index=index)
        history.iloc[-4:-1]=200.
        history.iloc[-1]=50.
        x=pd.DataFrame(dict(day=pd.to_datetime(["2021-03-15","2021-03-16"]),stock="a",
                            prior_month=pd.Timestamp("2021-01-01")))
        s.revenue(x,history)
        self.assertEqual(x.updated.tolist(),[False,True])
        self.assertEqual(x.R.tolist(),[1.,0.])
        history.iloc[-3]=np.nan
        s.revenue(x,history)
        self.assertTrue(x.R.isna().all())

    def test_keep_unknown(self):
        for action in ["Guard","Split","Run"]:
            self.assertEqual(s.select_width(action,np.nan),.15)
        self.assertEqual(s.select_width("Guard",0),.10)
        self.assertEqual(s.select_width("Run",1),.20)
        self.assertEqual(s.select_width("Split",1),.20)

    def test_only_new_revenue(self):
        paths=[np.array([1.])] * 3
        alts={(10,k):(0,"tight","wide") for k in range(3)}
        flags={(10,0):(1,True),(10,1):(0,True),(10,2):(1,False)}
        self.assertEqual(extra.adapt(paths,flags,alts,"Fresh10")[0],"wide")
        self.assertIs(extra.adapt(paths,flags,alts,"Fresh10")[2],paths[2])
        self.assertEqual(extra.adapt(paths,flags,alts,"Calendar10")[1],"wide")
        self.assertEqual(extra.adapt(paths,flags,alts,"RevenueSplit10")[1],"tight")

    def test_overlap(self):
        x=pd.DataFrame(dict(stock=["a","a","a","b"],day=[2,5,6,2],signal=[0,1,2,1],end=[5,8,7,9]))
        self.assertEqual(results.dedup(x).tolist(),[True,False,True,True])


class Paths(unittest.TestCase):
    def setUp(self):
        self.cl=np.array([100.,115.,96.,108.,122.,132.])[:,None]
        self.o=np.array([100.,105.,101.,97.,106.,120.])[:,None]
        self.lo=np.minimum(self.o,self.cl)
        self.sell=np.ones_like(self.o,bool)
        self.bear=np.zeros(len(self.cl),bool)
        self.arr=(self.o,self.o,self.lo,self.sell,self.sell)

    def path(self,day,width):
        return s.trail_path(self.arr,self.cl,self.bear,0,0,day,width)

    def test_timing(self):
        normal=self.path(1,.15)
        wide=self.path(1,.20)
        np.testing.assert_equal(normal[:3],wide[:3])
        self.assertEqual(len(normal),4)
        self.assertEqual(len(wide),6)
        self.assertAlmostEqual(normal[-1],97*.999/100.1-.006)
        np.testing.assert_equal(normal,self.path(3,.20))

    def test_queued(self):
        self.sell[3]=False
        self.assertEqual(len(self.path(3,.20)),5)
        self.bear[1]=True
        self.assertEqual(len(self.path(1,.20)),3)

    def test_hard_stop(self):
        self.lo[2,0]=60
        self.assertAlmostEqual(self.path(1,.20)[-1],.8*.999-.006)
        self.o[2,0]=72
        self.assertAlmostEqual(self.path(1,.20)[-1],72*.999/100.1-.006)

    def test_first_mark_and_next_open(self):
        t=pd.DataFrame(dict(entry=[0],stock="a",segment="a",day=pd.Timestamp("2017-01-01"),
                            month=pd.Timestamp("2016-11-01"),tier=1,exit=[5],closed=False,ret=[.2]))
        paths=[np.array([1.,1.15,1.09,1.13,1.23,1.2])]
        dates=pd.date_range("2017-01-02",periods=6)
        self.sell[2]=False
        x=s.checkpoints(t,paths,dates,self.o,self.sell,np.array([0]))
        self.assertEqual(x.level.tolist(),[10,20])
        self.assertEqual(x.age.tolist(),[2,5])
        self.assertTrue(np.isnan(x.remaining.iloc[0]))
        self.assertAlmostEqual(x.remaining.iloc[1],100*(1.206*100/120-1))

    def test_slot_release(self):
        t=pd.DataFrame(dict(j=[1,2,2],entry=[1,2,3]))
        paths=[np.array([1.,1.2]),np.array([1.9]),np.array([1.25])]
        eq,filled,_,_=sim.book(t,paths,np.ones((1,3)),1,4,1,np.ones(3,bool))
        np.testing.assert_equal(filled,[[True,False,True]])
        self.assertAlmostEqual(eq[0,-1],1.50)

    def test_no_peek_at_later_exit(self):
        t=pd.DataFrame(dict(j=[1],entry=[1]))
        def simulate(z):
            return sim.book(t,[np.array([1.,1.15,.95,z])],np.ones((1,1)),1,5,1,np.ones(1,bool))[0]
        np.testing.assert_equal(simulate(10)[:,:4],simulate(.3)[:,:4])


class Outputs(unittest.TestCase):
    def test_seeds_and_gates(self):
        d=read("seeds")
        sim.verify(d)
        self.assertEqual(len(d),16*8*200)
        self.assertEqual(len(read("extra_seeds")),13*8*200)
        ver=results.gates(read("accounts"))
        self.assertFalse(ver.passed.any())
        pd.testing.assert_frame_equal(ver,read("verdict"))

    def test_raw(self):
        x=read("checkpoints")
        self.assertTrue((x.marked>=x.level-1e-8).all())
        self.assertTrue((x.day<x.end).all())
        self.assertTrue((x.month>=x.prior_month).all())
        self.assertTrue((x.loc[~x.updated,"R"]==1).all())
        self.assertTrue((x.loc[x.score.notna(),"Strong"]==(x.loc[x.score.notna(),"score"]>=3)).all())
        self.assertEqual(x.groupby("level").size().tolist(),[2030,1307,899])
        self.assertEqual(x.remaining.isna().sum(),1)
        for metric,n in [("hit50",232),("hit100",62),("hit200",5)]:
            q=x[x[metric]==1].groupby(["stock","signal"]).size()
            self.assertEqual(len(q),n)
            self.assertTrue((q==3).all())

    def test_directions(self):
        c=read("contrasts")
        g=read("direction")
        for row in g.itertuples():
            self.assertEqual(results.verdict(c[(c.test==row.test)&(c.level==row.level)]),
                             (row.direction,row.follow))
        self.assertEqual(g[g.follow].groupby("test").size().to_dict(),{"H":1,"R":3,"Strong":1})

    def test_age(self):
        x=extra.strata(read("checkpoints"))
        pd.testing.assert_frame_equal(x,read("updated"),atol=1e-8,rtol=0)

    def test_extra_vs_primary(self):
        x=read("extra_accounts")
        a=read("accounts")
        cols=["variant","mode","slots","segment"]
        b=x.merge(a,on=cols)
        self.assertEqual(len(b),24)
        for k in ["cagr","mdd","gain","risk","beat"]:
            np.testing.assert_allclose(b[k+"_x"],b[k+"_y"],atol=1e-8,rtol=0)

    def test_cutoff(self):
        x=read("through2025_seeds")
        q=x.pivot(index="seed",columns="variant",values="cagr")
        a=read("through2025")
        for row in a.itertuples():
            self.assertAlmostEqual((q[row.variant]-q[row.ref]).median(),row.gain,places=7)

    def test_report(self):
        p=s.OUT.parent/"lin_round27_20261222.html"
        html=p.read_text(encoding="utf8")
        controls=re.findall(r'<input id="(\w+)"',html)
        self.assertEqual(len(controls),15)
        for ident in controls:
            self.assertIn(f'for="{ident}"',html)
            self.assertIn(f'#{ident}:checked ~ #view{ident}',html)
            self.assertIn(f'id="view{ident}"',html)
        for dest in re.findall(r'href="([^"]+)"',html):
            if not dest.startswith("https:"):
                self.assertTrue((p.parent/dest).is_file(),dest)
        for doc in (html,p.with_suffix(".md").read_text(encoding="utf8")):
            self.assertNotIn("nan%",doc.lower())
            self.assertIn("34.80%",doc)
            self.assertIn("2012–16",doc)
