import research  # noqa: F401
import unittest
import re
from types import SimpleNamespace
import numpy as np
import pandas as pd
import research_lin_round28 as s
import research_lin_round28_sim as sim
import research_lin_round28_results as results

read=results.read
NAN=np.nan


def row(offset,**flags):
    base={f:0. for f in s.FLAGS}
    base.update(flags)
    return SimpleNamespace(offset=offset,**base)


def replay(o,lo,sell,close,bear,start,initial,ups,rule):
    """Plain day-by-day account of one position, written independently of trigger_day and realized."""
    buy=o[0]*1.001
    stop=buy*.8
    peak=o[0]
    pending=False
    width=15
    for d in range(len(close)):
        price=None
        if sell[d]:
            if pending or o[d]<=stop:
                price=o[d]
            elif lo[d]<=stop:
                price=stop
        if price is not None:
            y=close[:d+1]*.999/buy-.006
            y[-1]=price*.999/buy-.006
            return y
        peak=max(peak,close[d])
        if d==start:
            width=initial
        go=False
        if d in ups and not pending:
            w=s.decision(rule,width,ups[d])
            go=w==0
            width=width if go else w
        pending=pending or lo[d]<=stop or bear[d] or close[d]<=peak*(1-width/100) or go
    return close*.999/buy-.006


def fast(o,lo,sell,close,bear,start,initial,ups,rule):
    arrays=(o[:,None],o[:,None],lo[:,None],sell[:,None],sell[:,None])
    wide=s.prev.trail_path(arrays,close[:,None],bear,0,0,start,.20)
    m=len(wide)
    peak=np.maximum.accumulate(np.maximum(o[0],close[:m]))
    hits={p:s.next_hit(close[:m]<=peak*(1-p/100)) for p in (10,15,20)}
    rows=[r for d,r in sorted(ups.items()) if d<m-1]
    return s.realized(wide,s.trigger_day(initial,start,rows,hits,rule,m),o[:m],sell[:m])


class Rules(unittest.TestCase):
    def test_schedule(self):
        dates=pd.DatetimeIndex(["2021-02-10","2021-02-16","2021-02-22","2021-03-01","2021-03-02","2021-03-16"])
        months=pd.DatetimeIndex(["2021-01-01","2021-02-01"])
        np.testing.assert_equal(s.schedule(dates,months,16),[1,5])
        np.testing.assert_equal(s.schedule(dates,months,21),[2,6])
        np.testing.assert_equal(s.schedule(dates,months,1),[3,6])
        with self.assertRaises(ValueError):
            s.schedule(dates,months,10)

    def test_three_valued(self):
        a=np.array([1.,1.,0.,NAN,NAN,0.])
        b=np.array([1.,0.,0.,1.,0.,NAN])
        np.testing.assert_equal(s.any_known(a,b),[1.,1.,0.,1.,NAN,NAN])
        np.testing.assert_equal(s.both(a,b),[1.,0.,0.,NAN,0.,0.])

    def test_decisions(self):
        cases={"Monthly":(10,20,15),"Sticky":(10,15,15),"Restore":(15,20,15),"Neutral":(15,20,15),
               "Exit":(0,15,15),"Once":(15,15,15)}
        for rule,want in cases.items():
            got=tuple(s.decision(rule,15,row(1,Fail=v)) for v in (1.,0.,NAN))
            self.assertEqual(got,want,rule)
        self.assertEqual(s.decision("Sticky",20,row(1,Fail=0.)),20)
        self.assertEqual(s.decision("Exit2",20,row(1,Fail=1.,Fail2=0.)),20)
        self.assertEqual(s.decision("Exit2",20,row(1,Fail2=1.)),0)
        self.assertEqual(s.decision("JointExit",20,row(1,Joint=1.)),0)
        for w in s.WARN:
            self.assertEqual(s.decision(w,20,row(1,**{w:1.})),10)
            self.assertEqual(s.decision(w,10,row(1,**{w:0.})),10)
            self.assertEqual(s.decision(w,20,row(1,**{w:NAN,"Fail":1.})),20)
        with self.assertRaises(ValueError):
            s.decision("Layer",15,row(1))

    def test_trigger_day(self):
        close=np.array([100.,112,120,110,104,100,95,90])
        peak=np.maximum.accumulate(close)
        hits={p:s.next_hit(close<=peak*(1-p/100)) for p in (10,15,20)}
        self.assertEqual(s.trigger_day(20,1,[],hits,"Once",8),6)
        self.assertEqual(s.trigger_day(20,1,[row(3,Fail=1.)],hits,"Monthly",8),4)
        # Same-day review is applied before that close is checked.
        self.assertEqual(s.trigger_day(20,1,[row(3,Fail=0.),row(5,Fail=1.)],hits,"Monthly",8),5)
        # A queued sale is never cancelled by a later review.
        self.assertEqual(s.trigger_day(10,1,[row(5,Fail=0.)],hits,"Restore",8),4)
        self.assertEqual(s.trigger_day(20,1,[row(3,Fail=1.)],hits,"Exit",8),3)
        self.assertEqual(s.trigger_day(20,1,[row(2,Fail=NAN)],hits,"Monthly",8),6)
        flat=np.full(5,100.)
        none={p:s.next_hit(flat<=flat*(1-p/100)) for p in (10,15,20)}
        self.assertEqual(s.trigger_day(15,1,[],none,"Once",5),5)

    def test_realized(self):
        path=np.array([1.,1.1,1.2,1.15,1.05])
        opens=np.array([100.,104,108,112,98])
        sell=np.array([True,True,True,False,True])
        y=s.realized(path,2,opens,sell)
        self.assertEqual(len(y),5)
        self.assertAlmostEqual(y[-1],98*.999/100.1-.006)
        np.testing.assert_equal(y[:4],path[:4])
        y=s.realized(path,1,opens,sell)
        self.assertEqual(len(y),3)
        self.assertAlmostEqual(y[-1],108*.999/100.1-.006)
        self.assertIs(s.realized(path,4,opens,sell),path)
        sell[3:]=False
        self.assertIs(s.realized(path,2,opens,sell),path)

    def test_random_replay(self):
        rng=np.random.default_rng(28)
        checked=0
        rules=("Once",*s.NEW)
        for case in range(400):
            n=int(rng.integers(20,80))
            close=100*np.exp(np.cumsum(rng.normal(.006,.035,n)))
            o=close*np.exp(rng.normal(0,.012,n))
            o[0]=100.
            lo=np.minimum(o,close)*np.exp(-np.abs(rng.normal(0,.015,n)))
            sell=rng.random(n)>.12
            bear=rng.random(n)<.015
            arrays=(o[:,None],o[:,None],lo[:,None],sell[:,None],sell[:,None])
            layer=s.prev.trail_path(arrays,close[:,None],bear,0,0,n,.15)
            hit=np.flatnonzero(layer[:-1]>=1.10)
            if not len(hit):
                continue
            start=int(hit[0])
            initial=int(rng.choice([10,15,20]))
            days=[d for d in range(start+1,n) if rng.random()<.2]
            ups={d:row(d,**{f:rng.choice([0.,1.,NAN],p=[.6,.3,.1]) for f in s.FLAGS}) for d in days}
            for rule in rules:
                a=replay(o,lo,sell,close,bear,start,initial,ups,rule)
                b=fast(o,lo,sell,close,bear,start,initial,ups,rule)
                self.assertEqual(len(a),len(b),(case,rule))
                np.testing.assert_allclose(a,b,atol=1e-12,rtol=0)
                checked+=1
        self.assertGreater(checked,2000)

    def test_revenue_flags(self):
        index=pd.date_range("2019-01-01",periods=27,freq="MS")
        h=pd.DataFrame({"a":np.full(27,100.),"b":np.full(27,100.)},index=index)
        h.loc["2020-10-01":,"a"]=[150,145,122,125,300,310]
        h.loc["2020-12-01","b"]=np.nan
        x=pd.DataFrame(dict(stock=["a","a","a","b","b"],
                            month=pd.to_datetime(["2020-11-01","2020-12-01","2021-03-01","2021-02-01","2021-03-01"])))
        s.revenue(h,x)
        # a, 2020-12: yoy falls from +45% to +22%, a second monthly decline, still above 80% of the 150 peak.
        np.testing.assert_equal(x.Fail.to_numpy(),[0.,0.,0.,NAN,1.])
        np.testing.assert_equal(x.Down.to_numpy(),[0.,1.,0.,NAN,0.])
        np.testing.assert_equal(x.Slow.to_numpy(),[0.,1.,0.,0.,0.])
        np.testing.assert_equal(x.Peak.to_numpy(),[0.,0.,0.,NAN,NAN])
        np.testing.assert_equal(x.Fail2.to_numpy(),[0.,0.,0.,NAN,NAN])
        self.assertAlmostEqual(x.yoy.iat[0],45.)
        self.assertAlmostEqual(x.growth.iat[0],100*(395/300-1))
        h.loc["2021-01-01":,"a"]=[90,80,70]
        s.revenue(h,x)
        self.assertEqual(x.Peak.iat[2],1.)
        self.assertEqual(x.Fail2.iat[2],1.)
        self.assertEqual(x.Down.iat[2],1.)

    def test_chips(self):
        n=30
        c=np.full((n,3),10.)
        flow=np.zeros((n,3))
        flow[19:24,0]=-1
        flow[14:19,0]=1
        flow[:,2]=np.nan
        bal=np.full((n,3),100.)
        bal[23,0]=125.
        bal[23,1]=130.
        x=pd.DataFrame(dict(d=24,j=[0,1,2],Fail=[0.,1.,1.],Slow=0.,Down=0.,Peak=0.))
        s.chips_at(x,c,dict(f_net=flow,m_bal=bal))
        np.testing.assert_equal(x.Foreign.to_numpy(),[1.,0.,NAN])
        np.testing.assert_equal(x.Margin.to_numpy(),[1.,1.,0.])
        np.testing.assert_equal(x.Joint.to_numpy(),[0.,1.,NAN])
        c[23,0]=10.5
        s.chips_at(x,c,dict(f_net=flow,m_bal=bal))
        self.assertEqual(x.Margin.iat[0],0.)


class Events(unittest.TestCase):
    def test_spaced(self):
        days=pd.bdate_range("2020-01-01",periods=200)
        x=pd.DataFrame(dict(stock=["a","a","a","b"],signal=["s1","s2","s3","s1"],
                            day=[str(days[i].date()) for i in (0,59,60,10)]))
        self.assertEqual(results.spaced(x,days).tolist(),[True,False,True,True])

    def test_samples(self):
        days=pd.bdate_range("2020-01-01",periods=200)
        x=pd.DataFrame(dict(stock=["a","a","b"],month=["2020-01-01"]*3,signal=["2019-12-05","2019-11-28","2019-12-05"],
                            day=[str(days[5].date())]*3,future20=[1.,2.,NAN],future60=[1.,2.,3.]))
        d=results.samples(x,days)
        self.assertEqual(d["dedup"].signal.tolist(),["2019-11-28"])
        self.assertEqual(len(d["all"]),2)

    def test_verdict(self):
        def frame(diffs,same,n=30,months=25):
            segs=[*s.PERIODS,s.ALL]
            return pd.DataFrame(dict(segment=segs,diff=diffs,same=[NAN]*3+[same],n=n,control=n,months=months))
        self.assertEqual(results.verdict(frame([1,1,1,1],1))["direction"],"warn")
        self.assertEqual(results.verdict(frame([-1,-1,-1,-1],-1))["direction"],"reverse")
        self.assertEqual(results.verdict(frame([1,-1,1,1],1))["direction"],"mixed")
        self.assertEqual(results.verdict(frame([1,1,1,1],1,n=19))["direction"],"small")
        self.assertEqual(results.verdict(frame([1,1,1,1],1,months=19))["direction"],"small")
        self.assertEqual(results.verdict(frame([1,1,1,1],0))["direction"],"mixed")


class Outputs(unittest.TestCase):
    def test_seeds(self):
        d=read("seeds")
        self.assertEqual(sim.verify(d),6600)
        self.assertEqual(len(d),len(s.RULES)*11*200)
        self.assertEqual(d.groupby(["mode","slots","segment","variant"]).seed.nunique().unique().tolist(),[200])

    def test_gates(self):
        acc=read("accounts")
        ver=results.gates(acc)
        pd.testing.assert_frame_equal(ver,read("verdict"))
        self.assertFalse(ver.passed.any())
        self.assertFalse(ver.robust.any())
        main=acc[(acc["mode"]=="regular")&(acc.slots==10)&(acc.segment==s.FULL)].set_index("variant")
        self.assertEqual(main.loc[list(s.NEW)].gain.gt(0).sum(),1)
        self.assertEqual(main.loc[list(s.NEW)].gain.idxmax(),"Down")
        self.assertAlmostEqual(main.at["Once","cagr"],34.80,places=2)
        self.assertAlmostEqual(main.at["Down","beat"],51.5)

    def test_directions(self):
        c=read("contrasts")
        t=read("direction")
        for r in t.itertuples():
            g=c[(c["sample"]=="dedup")&(c.test==r.test)]
            self.assertEqual(results.verdict(g)["direction"],r.direction)
        self.assertEqual(t[t.stable].test.tolist(),["Slow"])

    def test_events(self):
        x=read("updates")
        day,gate=pd.to_datetime(x.day),pd.to_datetime(x.gate)
        month,original=pd.to_datetime(x.month),pd.to_datetime(x.original)
        self.assertTrue((day>gate).all())
        self.assertTrue((month==original+pd.DateOffset(months=1)).all())
        self.assertTrue((day>=month+pd.DateOffset(months=1,days=15)).all())
        self.assertEqual(sorted(x.width.unique()),[10,20])
        self.assertTrue((x.loc[x.Fail2==1,"width"]==10).all())
        self.assertTrue((x.loc[x.width==20,"Fail2"]==0).all())
        self.assertEqual(x.groupby(["k","key"]).size().max(),1)
        new=day.dt.year>=2024
        self.assertTrue((x.segment[(x.key!="2012-16")&new]=="2024-26").all())
        self.assertTrue(x.future20.isna().eq(~(x.priced&x.complete)).all())
        self.assertEqual(len(x),1674)

    def test_cached_paths(self):
        """Every cached 2012-16 rule path equals an independent day-by-day replay of real prices."""
        key="2012-16"
        history=s.prev.sales.sales_history()
        b,chips=s.r.pf.data.load("old")
        o,_,lo,_,sell=s.r.g.market_arrays(b)
        bear=pd.read_pickle(s.r.r12.r10.CACHE/f"{key}.pkl")["flags"]["X_dual60"].to_numpy()
        c=b.c.ffill().to_numpy()
        dates,t0,t,paths,n,alts=pd.read_pickle(s.prev.CACHE/f"{key}_regular.pkl")
        flags,_=pd.read_pickle(s.prev.CACHE/f"extra_{key}_regular.pkl")
        *_,variants=pd.read_pickle(s.CACHE/f"{key}_regular_16.pkl")
        j=b.c.columns.get_indexer(t.stock)
        x,initial=s.make_frames(t,dates,paths,s.prev.adapt(paths,alts,"Wide10"),flags,j,history,16)
        s.revenue(history,x)
        s.chips_at(x,b.c.to_numpy(),chips)
        groups={k:g for k,g in x.groupby("k")}
        checked=0
        for k,(start,width) in initial.items():
            e=t.entry.iat[k]
            g=groups.get(k)
            ups={} if g is None else {r.d-e:r for r in g.itertuples()}
            cols=slice(e,None),j[k]
            for v in ("Once",*s.NEW):
                y=replay(o[cols],lo[cols],sell[cols],c[cols],bear[e:],start,width,ups,v)
                self.assertEqual(len(y),len(variants[v][k]))
                np.testing.assert_allclose(y,variants[v][k],atol=1e-10,rtol=0)
                checked+=1
        self.assertEqual(checked,581*15)
        for k in set(range(len(t)))-set(initial):
            for v in s.NEW:
                np.testing.assert_equal(variants[v][k],variants["Once"][k])

    def test_annual(self):
        a=read("annual")
        y=read("annual_seeds")
        pd.testing.assert_frame_equal(results.annual(y),a,atol=1e-8,rtol=0)
        q=a[(a.variant=="Slow")&(a.year==2026)]
        self.assertAlmostEqual(q.gain.iat[0],-23.69,places=2)

    def test_report(self):
        p=s.OUT.parent/"lin_round28_20261222.html"
        html=p.read_text(encoding="utf8")
        controls=re.findall(r'<input id="(\w+)"',html)
        self.assertEqual(len(controls),6+5+11)
        for ident in controls:
            self.assertIn(f'for="{ident}"',html)
            self.assertIn(f'#{ident}:checked ~ #view{ident}',html)
            self.assertIn(f'id="view{ident}"',html)
        for dest in re.findall(r'href="([^"]+)"',html):
            if not dest.startswith("https:"):
                self.assertTrue((p.parent/dest).is_file(),dest)
        for doc in (html,p.with_suffix(".md").read_text(encoding="utf8")):
            self.assertIsNone(re.search(r"\bnan\b",doc.lower()))
            for text in ("34.80%","51.5%","+0.04","4.34","1,256","23.69"):
                self.assertIn(text,doc)


if __name__=="__main__":
    unittest.main()
