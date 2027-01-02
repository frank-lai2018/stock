import research  # noqa: F401
import unittest
import re
import numpy as np
import pandas as pd
import research_lin_round30 as s
import research_lin_round30_sim as sim
import research_lin_round30_results as results

NAN=np.nan


def panel(days,stocks,**fields):
    cols=pd.MultiIndex.from_product([list(fields),stocks])
    data=np.concatenate([np.asarray(fields[k],float) for k in fields],axis=1)
    return pd.DataFrame(data,index=days,columns=cols)


class Pieces(unittest.TestCase):
    def test_cross_section(self):
        T,stocks=120,["A","B","C"]
        days=pd.bdate_range("2020-01-01",periods=T)
        c=np.full((T,3),100.)
        c[:20]=80.
        c[80]=[105,90,100]
        lo=c.copy()
        lo[78:81,1]=50.
        o=c.copy()
        o[81]=50.
        c[81:]=55.
        lo[81:]=55.
        b=panel(days,stocks,c=c,o=o,l=lo,amt=np.full((T,3),3e7))
        x=s.cross_section(b,days[[80]],True).set_index("stock")
        self.assertAlmostEqual(x.at["A","rs3"],.05)
        self.assertAlmostEqual(x.at["B","rs3"],-.10)
        self.assertAlmostEqual(x.at["A","mom"],.25)
        self.assertEqual(x.held.tolist(),[1.,0.,1.])
        self.assertEqual(x.quint.tolist(),[5,2,4])
        np.testing.assert_allclose(x.f20,[10.,10.,10.])
        self.assertTrue(x.f60.isna().all())
        thin=b.copy()
        thin.loc[:,("amt","B")]=1e6
        self.assertEqual(s.cross_section(thin,days[[80]],True).stock.tolist(),["A","C"])

    def test_episode_stats(self):
        x=pd.DataFrame(dict(day=pd.Timestamp("2021-03-03"),quint=[1,1,2,2,3,3,4,4,5,5],mom3=1,
                            rs_in_mom=[1,1,1,1,2,2,3,3,3,3],held=[0,0,0,0,1,1,1,1,1,1],
                            f20=[1,1,2,2,3,3,4,4,5,5.],f60=NAN))
        ep=s.episode_stats(x).iloc[0]
        self.assertAlmostEqual(ep.spread20,4.)
        self.assertAlmostEqual(ep.top20,5-3.)
        self.assertAlmostEqual(ep.controlled20,3.)
        self.assertAlmostEqual(ep.held20,2.5)
        self.assertNotIn("spread60",ep.index)

    def test_lead(self):
        def frame(spread,control,up=True):
            rows=[]
            for k,p in enumerate(s.PERIODS):
                for v in ([spread[k]]*3+([1.] if up else [-.1]*3)):
                    rows.append(dict(segment=p,spread20=v,spread60=v,top20=v,top60=v,controlled20=control[k],
                                     controlled60=0.,held20=0.,held60=0.))
            return pd.DataFrame(rows)
        self.assertTrue(s.summarize(frame([1,1,1],[1,1,1]))[1])
        self.assertFalse(s.summarize(frame([1,-1,1],[1,1,1]))[1])
        self.assertFalse(s.summarize(frame([1,1,1],[1,-1,1]))[1])
        self.assertFalse(s.summarize(frame([.2,.2,.2],[1,1,1],up=False))[1])

    def test_trade_features(self):
        dates=pd.bdate_range("2020-01-01",periods=200)
        pb=pd.DataFrame(dict(day=dates,pullback=np.isin(np.arange(200),[10,100]),spaced=False,fall=0.))
        feature=pd.DataFrame(dict(day=dates[[10,100]],stock="A",pct=[.9,.1],held=[1.,0.]))
        t=pd.DataFrame(dict(i=[5,10,50,75,150,199],stock="A"))
        old=s.pullbacks
        s.pullbacks=lambda:pb
        try:
            f=s.trade_features(t,dates,feature)
        finally:
            s.pullbacks=old
        np.testing.assert_equal(f.pct.to_numpy(),[NAN,.9,.9,NAN,.1,NAN])
        np.testing.assert_equal(f.held.to_numpy(),[NAN,1.,1.,NAN,0.,NAN])

    def test_adjust(self):
        f=pd.DataFrame(dict(pct=[.85,.5,.1,NAN],held=[1.,0.,NAN,1.]))
        cases={"StrongFirst":([1,0,0,0],[1,1,1,1]),"WeakLast":([0,0,-1,0],[1,1,1,1]),
               "DropWeak":([0,0,0,0],[1,1,0,1]),"HeldFirst":([1,0,0,1],[1,1,1,1]),
               "Layer":([0,0,0,0],[1,1,1,1]),"Once":([0,0,0,0],[1,1,1,1]),"OnceStrongFirst":([1,0,0,0],[1,1,1,1])}
        for v,(bump,keep) in cases.items():
            b,k=sim.adjust(v,f)
            np.testing.assert_equal(b,bump)
            np.testing.assert_equal(k,np.array(keep,bool))
        with self.assertRaises(ValueError):
            sim.adjust("Other",f)


class Outputs(unittest.TestCase):
    def test_pullbacks(self):
        pb=s.read("pullbacks",parse_dates=["day"])
        x=s.prev.read("market",parse_dates=["day"])
        up=(x.taiex>x.taiex.rolling(60,min_periods=40).mean()).shift(3,fill_value=False)
        self.assertTrue((pb.pullback==((x.run==3)&(x.fall<=-.02+s.EPS)&up)).all())
        late=pb.day>=s.START
        self.assertEqual(int(pb.pullback[late].sum()),65)
        days=pb.day[pb.spaced&late]
        self.assertEqual(pd.Series([s.prev.segment(d) for d in days]).value_counts().to_dict(),
                         {"2012-16":14,"2017-23":23,"2024-26":13})

    def test_events(self):
        ep=s.read("episodes",parse_dates=["day"])
        summary,lead=s.summarize(ep)
        pd.testing.assert_frame_equal(summary.assign(lead=lead),s.read("event_summary"),atol=1e-8,rtol=0)
        self.assertFalse(lead)
        x=s.read("stocks",dtype={"stock":str},parse_dates=["day"])
        b,_=s.r.pf.data.load("new")
        row=x[x.day>="2018-01-01"].iloc[7]
        i=b.index.get_loc(row.day)
        c=b.c[row.stock]
        self.assertAlmostEqual(row.rs3,c.iat[i]/c.iat[i-3]-1,places=9)
        self.assertAlmostEqual(row.f20,100*(c.ffill().iat[i+20]/b.o[row.stock].iat[i+1]-1),places=8)
        p=s.read("profile").set_index(["horizon","segment","quint"]).excess
        self.assertGreater(p[(20,s.ALL,5)],p[(20,s.ALL,3)])
        self.assertGreater(p[(20,s.ALL,1)],p[(20,s.ALL,3)])

    def test_trade_features_saved(self):
        dates,t0,t,n,_=pd.read_pickle(s.s28.CACHE/f"{s.FULL}_regular_16.pkl")
        f=pd.read_pickle(s.CACHE/f"features_{s.FULL}_regular.pkl")
        self.assertTrue(f.index.equals(t.index))
        known=f.dropna(subset=["pct"])
        gap=dates.get_indexer(t.loc[known.index,"day"])-dates.get_indexer(known.pullback)
        self.assertTrue(((gap>=0)&(gap<=s.LOOK)).all())
        rank=pd.read_pickle(s.CACHE/"rank_universe.pkl").set_index(["day","stock"])
        k=known.index[100]
        self.assertAlmostEqual(rank.at[(known.at[k,"pullback"],t.stock.at[k]),"pct"],known.at[k,"pct"])

    def test_seeds_and_gates(self):
        d=s.read("seeds")
        self.assertEqual(sim.verify(d),3600)
        self.assertEqual(len(d),len(sim.RULES)*9*200)
        acc=s.read("accounts")
        ver=results.gates(acc)
        pd.testing.assert_frame_equal(ver,s.read("verdict"))
        self.assertFalse(ver.passed.any())
        self.assertEqual(ver.set_index("variant").at["StrongFirst","failed"],"beat|periods|through2025")
        a=acc.set_index(["variant","mode","slots","segment"])
        self.assertAlmostEqual(a.at[("StrongFirst","regular",10,s.FULL),"gain"],.36,places=2)
        self.assertEqual(a.at[("Layer","regular",10,s.FULL),"changed"],0)

    def test_report(self):
        p=s.OUT.parent/"lin_round30_20261222.html"
        html=p.read_text(encoding="utf8")
        controls=re.findall(r'<input id="(\w+)"',html)
        self.assertEqual(len(controls),4+9)
        for ident in controls:
            self.assertIn(f'for="{ident}"',html)
            self.assertIn(f'#{ident}:checked ~ #view{ident}',html)
            self.assertIn(f'id="view{ident}"',html)
        for dest in re.findall(r'href="([^"]+)"',html):
            if not dest.startswith("https:"):
                self.assertTrue((p.parent/dest).is_file(),dest)
        for doc in (html,p.with_suffix(".md").read_text(encoding="utf8")):
            self.assertIsNone(re.search(r"\bnan\b",doc.lower()))
            for text in ("50 次","−0.37","8.08%","多 0.36 點","少 2.84 點"):
                self.assertIn(text,doc)


if __name__=="__main__":
    unittest.main()
