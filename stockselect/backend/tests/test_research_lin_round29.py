import research  # noqa: F401
import unittest
import re
import numpy as np
import pandas as pd
import research_lin_round29 as s
import research_lin_round29_sim as sim
import research_lin_round29_results as results
import research_lin_round27_sim as old_sim

NAN=np.nan


class Signals(unittest.TestCase):
    def test_limit_down(self):
        days=pd.to_datetime(["2015-05-28","2015-05-29","2015-06-01","2015-06-02"])
        close=pd.DataFrame(dict(a=[100,93.3,84.0,80.0],b=[100,93.5,85.0,NAN],c=[NAN,50,45,40.6]),index=days)
        x=s.limit_down(close)
        self.assertEqual(x.stocks.tolist(),[0,2,3,2])
        self.assertEqual(x.down.tolist(),[0,1,2,1])

    def test_streaks_and_first(self):
        tw=pd.Series([100,99,98,99,97,96,95,94,93.])
        run,fall=s.streaks(tw)
        self.assertEqual(run.tolist(),[0,1,2,0,1,2,3,4,5])
        self.assertAlmostEqual(fall.iat[2],-.02)
        self.assertEqual(fall.iat[3],0.)
        self.assertAlmostEqual(fall.iat[8],93/99-1)
        hit=s.first((run>=5)&(fall<=-.05+s.EPS))
        self.assertEqual(np.flatnonzero(hit).tolist(),[8])
        f=pd.Series([True,False,True,False,False,True])
        self.assertEqual(s.first(f).tolist(),[True,False,True,False,False,True])
        self.assertEqual(s.first(f,gap=2).tolist(),[True,False,False,False,False,True])

    def test_margin_change(self):
        days=pd.date_range("2025-01-01",periods=3)
        lots=pd.DataFrame(dict(A=[10,12,12],B=[20,10,NAN],C=[NAN,5,6.]),index=days)
        vwap=pd.DataFrame(dict(A=[10,10,11],B=[5,5,5],C=[100,100,100.]),index=days)
        g,matched=s.margin_change(lots,vwap)
        self.assertTrue(np.isnan(g.iat[0]))
        self.assertAlmostEqual(g.iat[1],-30/200)
        self.assertAlmostEqual(g.iat[2],100/620)
        self.assertEqual(matched.tolist(),[0,2,2])

    def test_splice(self):
        days=pd.date_range("2026-07-01",periods=4)
        history=pd.DataFrame(dict(A=[1.,2,NAN,NAN],B=[3.,4,NAN,NAN]),index=days)
        daily=pd.DataFrame(dict(A=[9.,9,5,6],Z=[1.,1,1,1]),index=days)
        x,end=s.splice_lots(history,daily)
        self.assertEqual(end,days[1])
        self.assertEqual(list(x.columns),["A","B"])
        np.testing.assert_equal(x.A.to_numpy(),[1,2,5,6])
        self.assertTrue(x.B.iloc[2:].isna().all())

    def test_episodes_forward_entries(self):
        flag=np.zeros(60,bool)
        flag[[0,5,30,51,52]]=True
        self.assertEqual(s.episodes(flag).tolist(),[0,30,51])
        op=np.arange(100.,200.)
        cl=op+.5
        y=s.forward(op,cl,np.array([0,50]))
        self.assertAlmostEqual(y["r5"][0],100*(cl[5]/op[1]-1))
        self.assertAlmostEqual(y["r60"][0],100*(cl[60]/op[1]-1))
        self.assertAlmostEqual(y["worst"][0],100*(cl[1]/op[1]-1))
        self.assertAlmostEqual(y["r20"][1],100*(cl[70]/op[51]-1))
        self.assertTrue(np.isnan(y["r60"][1]) and np.isnan(y["worst"][1]))
        buy=np.array([True,False,False,True,True,True,True,True,True,True])
        sig=np.zeros(10,bool)
        sig[[0,8,9]]=True
        self.assertEqual(np.flatnonzero(s.entry_days(sig,buy)).tolist(),[3,9])
        self.assertFalse(s.entry_days(sig,buy,window=1)[:9].any())
        both=s.entry_days(np.vstack([sig,np.roll(sig,-8)]),buy)
        self.assertEqual(np.flatnonzero(both[1]).tolist(),[3])

    def test_random_signals(self):
        dates=pd.bdate_range("2016-06-01","2026-12-18")
        t0=int(dates.searchsorted(pd.Timestamp("2017-01-02")))
        a=s.random_signals(dates,t0,sim.COUNTS,3)
        np.testing.assert_equal(a,s.random_signals(dates,t0,sim.COUNTS,3))
        self.assertFalse((a[0]==a[1]).all())
        seg=np.array([s.segment(d) for d in dates])
        for q in range(3):
            self.assertEqual(int(a[q,seg=="2017-23"].sum()),8)
            self.assertEqual(int(a[q,seg=="2024-26"].sum()),5)
            self.assertEqual(int(a[q,:t0].sum()),0)
            self.assertFalse(a[q,-1])

    def test_masks(self):
        e=pd.DataFrame(dict(adj_open=[100,90,99,95,95.],adj_high=[101,90,99,96,96.],adj_low=[99,90,99,94,94.],
                            adj_close=[100,90,99,95,95.],volume=[1,1,1,1,0]))
        buy,sell=s.masks(e,"regular")
        self.assertEqual(buy.tolist(),[True,True,False,True,False])
        self.assertEqual(sell.tolist(),[True,False,True,True,False])
        buy,sell=s.masks(e,"opening")
        self.assertEqual(buy.tolist(),[False,True,False,True,False])
        self.assertEqual(sell.tolist(),[False,False,True,True,False])


class Engine(unittest.TestCase):
    def test_overlay_path(self):
        cl=np.array([100.,101,102,103,104,105])
        op=cl-1
        sell=np.array([True,True,True,False,True,True])
        y,x=sim.Overlay(None,op,cl,sell,hold=2).path(1)
        self.assertEqual(x,4)
        np.testing.assert_allclose(y[:-1],cl[1:4]*.999/(op[1]*1.001)-.006)
        self.assertAlmostEqual(y[-1],op[4]*.999/(op[1]*1.001)-.006)
        y,x=sim.Overlay(None,op,cl,sell,hold=2,close=True).path(1)
        self.assertAlmostEqual(y[0],.999/1.001-.006)
        y,x=sim.Overlay(None,op,cl,sell,hold=2).path(4)
        self.assertEqual(x,5)
        np.testing.assert_allclose(y,cl[4:]*.999/(op[4]*1.001)-.006)

    def test_same_engine_without_overlay(self):
        rng=np.random.default_rng(29)
        n,T=60,120
        t=pd.DataFrame(dict(j=rng.integers(0,8,n),entry=np.sort(rng.integers(1,100,n))))
        paths=[1+np.cumsum(rng.normal(0,.03,int(rng.integers(2,20)))) for _ in range(n)]
        ranks=rng.random((5,n))
        keep=rng.random(n)>.1
        a=old_sim.book(t,paths,ranks,1,T,3,keep)
        b=sim.book(t,paths,ranks,1,T,3,keep)
        np.testing.assert_array_equal(a[0],b[0])
        np.testing.assert_array_equal(a[1],b[1])
        np.testing.assert_array_equal(a[2],b[2])
        self.assertFalse(b[3].any())

    def test_overlay_cash_rules(self):
        T=12
        t=pd.DataFrame(dict(j=[0],entry=[1]))
        paths=[np.array([1.,1.1,1.2,1.2])]
        entry=np.zeros(T,bool)
        entry[[2,3,8,9,11]]=True
        px=np.full(T,100.)
        ov=sim.Overlay(entry,px,px,np.ones(T,bool),hold=3)
        eq,fills,marked,extra,log=sim.book(t,paths,np.ones((1,1)),1,T,1,np.ones(1,bool),ov)
        self.assertEqual(log.entry.tolist(),[8])
        self.assertAlmostEqual(log["size"].iat[0],.20)
        unit=.999/1.001-.006
        self.assertAlmostEqual(extra[0,8],.24*unit)
        self.assertAlmostEqual(eq[0,-1],1.2-.24+.24*unit)
        # Cash below 10% of equity skips the base.
        ov=sim.Overlay(entry,px,px,np.ones(T,bool),hold=3,floor=1.)
        self.assertEqual(len(sim.book(t,paths,np.ones((1,1)),1,T,1,np.ones(1,bool),ov)[4]),0)


class Outputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.x=s.read("market",parse_dates=["day"])

    def test_market_definitions(self):
        x=self.x
        self.assertTrue((x.L100==(x.down>=100)).all())
        self.assertTrue((x.DLV==((x.margin10<=s.TOTAL_CUT+s.EPS)&(x.big>=2))).all())
        self.assertTrue((x.PANIC==(x.L100|x.STK)).all())
        near=x.PANIC.rolling(11,min_periods=1).max().astype(bool)
        self.assertTrue((x.CONFIRM==(x.DLV&near)).all())
        self.assertTrue((x.STK==s.first((x.run>=5)&(x.fall<=-.05+s.EPS))).all())
        self.assertTrue((x.DIP==s.first(x.dd60<=-.10+s.EPS)).all())
        self.assertEqual(x.day.max(),s.LAST)
        self.assertEqual(int(x.loc[x.day==pd.Timestamp("2025-04-07"),"down"].iat[0]),1682)

    def test_margin_validation(self):
        q=s.read("margin_check").sort_values("day").reset_index(drop=True)
        z=q.dropna(subset=["official","margin"])
        self.assertGreater(z[["official","margin"]].corr().iloc[0,1],.96)
        def dlv(ch,day,total):
            roll=np.expm1(np.log1p(ch.fillna(0)).rolling(10).sum())
            return (roll<=total+s.EPS)&((ch<=day+s.EPS).rolling(10).sum()>=2)
        off,prx=dlv(q.official,*s.OFFICIAL_CUT),dlv(q.margin,s.DAY_CUT,s.TOTAL_CUT)
        self.assertEqual((int(off.sum()),int((off&prx).sum()),int((prx&~off).sum())),(55,54,27))

    def test_events(self):
        ev=s.read("events",parse_dates=["day"])
        base=s.read("baseline")
        summary,verdict=s.summarize(ev,base)
        pd.testing.assert_frame_equal(summary,s.read("event_summary"),atol=1e-8,rtol=0)
        self.assertFalse(verdict.rebound.any())
        p=ev[ev.signal=="PANIC"].segment.value_counts().to_dict()
        self.assertEqual(p,sim.COUNTS)
        etf=pd.read_csv(s.ETF,parse_dates=["date"]).set_index("date")
        days=etf.index
        i=days.get_loc(pd.Timestamp("2024-08-05"))
        want=100*(etf.adj_close.iat[i+60]/etf.adj_open.iat[i+1]-1)
        got=ev[(ev.signal=="PANIC")&(ev.day==pd.Timestamp("2024-08-05"))].r60.iat[0]
        self.assertAlmostEqual(got,want,places=8)

    def test_seeds_and_gates(self):
        d=s.read("seeds")
        self.assertEqual(sim.verify(d),3600)
        self.assertEqual(len(d),len(sim.RULES)*9*200)
        acc=s.read("accounts")
        ver=results.gates(acc)
        pd.testing.assert_frame_equal(ver,s.read("verdict"),check_dtype=False)
        self.assertFalse(ver.passed.any())
        self.assertEqual(ver.set_index("variant").at["Panic120","failed"],"periods")
        a=acc.set_index(["variant","mode","slots","segment"])
        self.assertEqual(a.at[("Panic120","regular",10,"2012-16"),"beat"],0.)
        self.assertAlmostEqual(a.at[("Panic","regular",10,s.FULL),"gain"],.18,places=2)

    def test_positions(self):
        p=s.read("positions",parse_dates=["day","sold"])
        r=p[(p.variant=="Panic")&(p.day==pd.Timestamp("2026-03-10"))].iloc[0]
        etf=pd.read_csv(s.ETF,parse_dates=["date"]).set_index("date")
        want=100*(etf.adj_open[r.sold]*.999/(etf.adj_open[r.day]*1.001)-.006-1)
        self.assertAlmostEqual(r.ret,want,places=8)
        self.assertEqual(int(r.accounts),200)
        c=s.read("crowd").set_index("year")
        self.assertAlmostEqual(c.at[2025,"lost_ret"],25.63,places=2)

    def test_hold_paths(self):
        inp=pd.read_pickle(s.CACHE/"inputs_2012-16_regular.pkl")
        self.assertEqual(inp["changed"],28)
        dates=pd.read_pickle(s.prev.CACHE/"2012-16_regular_16.pkl")[0]
        _,changed=s.hold_paths("2012-16","regular","old",np.zeros(len(dates),bool))
        self.assertEqual(changed,0)

    def test_report(self):
        p=s.OUT.parent/"lin_round29_20261222.html"
        html=p.read_text(encoding="utf8")
        controls=re.findall(r'<input id="(\w+)"',html)
        self.assertEqual(len(controls),3+5+9)
        for ident in controls:
            self.assertIn(f'for="{ident}"',html)
            self.assertIn(f'#{ident}:checked ~ #view{ident}',html)
            self.assertIn(f'id="view{ident}"',html)
        for dest in re.findall(r'href="([^"]+)"',html):
            if not dest.startswith("https:"):
                self.assertTrue((p.parent/dest).is_file(),dest)
        for doc in (html,p.with_suffix(".md").read_text(encoding="utf8")):
            self.assertIsNone(re.search(r"\bnan\b",doc.lower()))
            for text in ("0.18 點","2.46 點","1,682","37.46%","−33.02%","25.63%"):
                self.assertIn(text,doc)


if __name__=="__main__":
    unittest.main()
