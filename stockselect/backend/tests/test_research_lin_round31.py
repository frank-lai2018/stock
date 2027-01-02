import research  # noqa: F401
import unittest
import re
import numpy as np
import pandas as pd
import research_lin_round31 as s
import research_lin_round31_sim as sim
import research_lin_round31_results as results


def candles(T,base=100.):
    o=np.full((T,1),base)
    c=o+.5
    return o,o+1,o-1,c


class Patterns(unittest.TestCase):
    def test_r3b(self):
        o,h,l,c=candles(70)
        for d,(op,cl) in zip(range(66,69),[(100,99),(99.5,98),(98.5,97)]):
            o[d],c[d]=op,cl
        o[69],c[69]=96.5,100.2
        p=s.patterns(o,h,l,c)
        self.assertEqual(np.flatnonzero(p["R3B"][:,0]).tolist(),[69])
        self.assertFalse(p["R3B_ctl"][69,0])
        c[69]=99.
        p=s.patterns(o,h,l,c)
        self.assertFalse(p["R3B"].any())
        self.assertTrue(p["R3B_ctl"][69,0])

    def test_island(self):
        o,h,l,c=candles(80)
        o[71],h[71],l[71],c[71]=89,90,85,86
        o[72],h[72],l[72],c[72]=86,89,84,88
        o[73],h[73],l[73],c[73]=96,99,95,98
        p=s.patterns(o,h,l,c)
        self.assertEqual(np.flatnonzero(p["ISL"][:,0]).tolist(),[73])
        self.assertFalse(p["ISL_ctl"][73,0])
        h[71]=99.5
        p=s.patterns(o,h,l,c)
        self.assertFalse(p["ISL"][73,0])
        self.assertTrue(p["ISL_ctl"][73,0])

    def test_bear(self):
        o,h,l,c=candles(20)
        o[10],c[10]=100,98
        o[11],c[11]=98.5,99.5
        o[12],c[12]=99,97
        p=s.patterns(o,h,l,c)
        self.assertEqual(np.flatnonzero(p["BEAR"][:,0]).tolist(),[12])
        c[12]=98.2
        p=s.patterns(o,h,l,c)
        self.assertFalse(p["BEAR"].any())
        self.assertTrue(p["BEAR_ctl"][12,0])

    def test_dedup_forward(self):
        m=np.zeros((60,2),bool)
        m[[0,5,30,51],0]=True
        m[[3],1]=True
        self.assertEqual(np.flatnonzero(s.dedup(m)[:,0]).tolist(),[0,30,51])
        self.assertEqual(np.flatnonzero(s.dedup(m)[:,1]).tolist(),[3])
        T=30
        o=np.tile(np.arange(100.,100+T)[:,None],(1,2))
        c=o+1
        liquid=np.ones((T,2),bool)
        liquid[:,1]=False
        f=s.forward(o,c,liquid)
        self.assertAlmostEqual(f[5][0][0,0],100*(c[5,0]/o[1,0]-1))
        self.assertAlmostEqual(f[5][1][0],f[5][0][0,0])
        self.assertTrue(np.isnan(f[60][0]).all())

    def test_exit_paths(self):
        path=np.array([1.,1.05,1.12,1.08,1.15,1.2])
        t=pd.DataFrame(dict(entry=[2]))
        o=np.arange(100.,110.)[:,None]
        sell=np.ones((10,1),bool)
        flags=np.zeros((10,1),bool)
        flags[3,0]=True
        y,changed=s.exit_paths([path],t,o,sell,flags,np.array([0]))
        self.assertEqual(changed,1)
        self.assertEqual(len(y[0]),3)
        self.assertAlmostEqual(y[0][-1],o[4,0]*.999/(o[2,0]*1.001)-.006)
        y,changed=s.exit_paths([path],t,o,sell,flags,np.array([0]),threshold=.10)
        self.assertIs(y[0],path)
        self.assertEqual(changed,0)
        market=np.zeros(10,bool)
        market[5]=True
        y,_=s.exit_paths([path],t,o,sell,market,np.array([0]),threshold=.10)
        self.assertEqual(len(y[0]),5)

    def test_book_inputs(self):
        t=pd.DataFrame(dict(stock=["1","2","3"],entry=[5,5,9]))
        columns=pd.Index(["1","2","3","4"])
        extra=pd.DataFrame(dict(stock=["4","1"],j=[3,0],entry=[6,20]))
        paths={"Layer":["L"]*3,"Once":["O"]*3}
        inp={"extra":(extra,["x","y"]),"extra_keep":np.array([True,False])}
        inp.update({(b,r):(["e"]*3,0) for b in ("Layer","Once") for r in ("ExitBear","ExitBear10","MarketBear")})
        ranks=np.ones((4,3))
        listed=np.ones(3,bool)
        table,p,rk,keep=sim.book_inputs("OnceAddR3B",t,paths,inp,ranks,listed,4,columns)
        self.assertEqual(table.j.tolist(),[0,1,2,3,0])
        self.assertEqual(p,["O","O","O","x","y"])
        self.assertEqual(rk.shape,(4,5))
        self.assertTrue(((rk[:,3:]>=-2)&(rk[:,3:]<-1)).all())
        self.assertEqual(keep.tolist(),[True,True,True,True,False])
        table,p,rk,keep=sim.book_inputs("MarketBear",t,paths,inp,ranks,listed,4,columns)
        self.assertEqual(p,["e"]*3)
        table,p,rk,keep=sim.book_inputs("Once",t,paths,inp,ranks,listed,4,columns)
        self.assertEqual(p,["O"]*3)


class Outputs(unittest.TestCase):
    def test_events(self):
        x=s.read("events",dtype={"stock":str},parse_dates=["day"])
        summary,verdict=s.summarize(x)
        pd.testing.assert_frame_equal(summary,s.read("event_summary"),atol=1e-8,rtol=0)
        self.assertFalse(verdict.works.any())
        b=s.prev.bars()
        e=x[x.pattern=="R3B"].iloc[11]
        i=b.index.get_loc(e.day)
        c=b.c.ffill()
        r20=100*(c[e.stock].iat[i+20]/b.o[e.stock].iat[i+1]-1)
        liquid=b.amt.rolling(20).mean().iloc[i]>=s.LIQ
        pool=(100*(c.iloc[i+20]/b.o.iloc[i+1]-1))[liquid]
        self.assertAlmostEqual(e.r20,r20,places=7)
        self.assertAlmostEqual(e.x20,r20-pool.mean(),places=7)

    def test_market(self):
        m=s.read("market_events",parse_dates=["day"])
        self.assertEqual(m.groupby("pattern").size().to_dict(),{"BEAR":68,"ISL":16,"R3B":1})
        self.assertEqual(m[m.pattern=="R3B"].day.iat[0],pd.Timestamp("2025-02-21"))

    def test_inputs(self):
        inp=pd.read_pickle(s.CACHE/f"inputs_{s.FULL}_regular.pkl")
        self.assertEqual({k[1]:v[1] for k,v in inp.items() if k!="extra" and k[0]=="Layer"},
                         {"ExitBear":1777,"ExitBear10":844,"MarketBear":1821})
        extra,paths=inp["extra"]
        self.assertEqual(len(extra),164)
        self.assertTrue((extra.R==1).all())
        self.assertTrue((extra.entry==extra.i+1).all())
        self.assertEqual(len(paths),len(extra))

    def test_seeds_and_gates(self):
        d=s.read("seeds")
        self.assertEqual(sim.verify(d),3600)
        self.assertEqual(len(d),len(sim.RULES)*9*200)
        acc=s.read("accounts")
        ver=results.gates(acc)
        pd.testing.assert_frame_equal(ver,s.read("verdict"))
        self.assertFalse(ver.passed.any())
        a=acc.set_index(["variant","mode","slots","segment"])
        self.assertAlmostEqual(a.at[("ExitBear","regular",10,s.FULL),"gain"],-7.17,places=2)
        self.assertEqual(a.at[("Layer","regular",10,s.FULL),"extra"],0)

    def test_report(self):
        p=s.OUT.parent/"lin_round31_20261222.html"
        html=p.read_text(encoding="utf8")
        controls=re.findall(r'<input id="(\w+)"',html)
        self.assertEqual(len(controls),3+4+9)
        for ident in controls:
            self.assertIn(f'for="{ident}"',html)
            self.assertIn(f'#{ident}:checked ~ #view{ident}',html)
            self.assertIn(f'id="view{ident}"',html)
        for dest in re.findall(r'href="([^"]+)"',html):
            if not dest.startswith("https:"):
                self.assertTrue((p.parent/dest).is_file(),dest)
        for doc in (html,p.with_suffix(".md").read_text(encoding="utf8")):
            self.assertIsNone(re.search(r"\bnan\b",doc.lower()))
            for text in ("920 次","4.89%","少 7.17 點","2025-02-21","1,777"):
                self.assertIn(text,doc)


if __name__=="__main__":
    unittest.main()
