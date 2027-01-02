"""Round 40: orders use only what was known at the signal close, and the comparisons do what the design says."""
import research  # noqa: F401
import unittest
from types import SimpleNamespace
from unittest import mock
import numpy as np
import pandas as pd
import research_lin_round40 as n
from research_lin_round40_html import pct,pp


def sample(days=90, stocks=6, seed=4):
    rng = np.random.default_rng(seed)
    ids = [f"{1101+k}" for k in range(stocks)]
    index = pd.bdate_range("2020-01-01",periods=days)
    c = pd.DataFrame(100*np.exp(np.cumsum(rng.normal(0,.02,(days,stocks))+.02*(np.arange(stocks)==stocks-1),axis=0)),index=index,columns=ids)
    vol = pd.DataFrame(rng.integers(1000,9000,(days,stocks)).astype(float),index=index,columns=ids)
    amt = vol*c
    flow = rng.integers(-900,900,(days,stocks)).astype(float)
    return SimpleNamespace(c=c,vol=vol,amt=amt),flow


class Traits(unittest.TestCase):
    def setUp(self):
        self.bars,self.flow = sample()
        self.t = pd.DataFrame(dict(i=[70,70,70,81,77,78,79],stock=["1101","1103","1106","1102","1106","1106","1106"],tier=[0,0,2,1,0,0,0]))   # 1106 keeps rising

    def test_every_trait_by_hand(self):
        x = n.traits(self.t,self.bars,self.flow)
        self.assertEqual(set(x.done),{0.,1.})
        for k,(i,s) in enumerate(zip(self.t.i,self.t.stock)):
            j = self.bars.c.columns.get_loc(s)
            c = self.bars.c.to_numpy()[:,j]
            self.assertAlmostEqual(x.amount[k],self.bars.amt.to_numpy()[i-19:i+1,j].mean(),places=4)
            self.assertAlmostEqual(x.amount5[k],self.bars.amt.to_numpy()[i-4:i+1,j].mean(),places=4)
            self.assertAlmostEqual(x.amount60[k],self.bars.amt.to_numpy()[i-59:i+1,j].mean(),places=4)
            self.assertAlmostEqual(x.bias[k],c[i]/c[i-19:i+1].mean()-1,places=10)
            self.assertEqual(x.done[k],float(c[i]>c[i-60:i].max()))
            self.assertAlmostEqual(x.foreign5[k],self.flow[i-5:i,j].sum()/self.bars.vol.to_numpy()[i-5:i,j].sum(),places=10)

    def test_nothing_after_the_signal_matters(self):
        x = n.traits(self.t,self.bars,self.flow)
        c,vol,amt,flow = self.bars.c.copy(),self.bars.vol.copy(),self.bars.amt.copy(),self.flow.copy()
        for f in (c,vol,amt):
            f.iloc[82:] *= 7
        flow[81:] = 9e6                                                    # chips of the signal day itself come out later
        pd.testing.assert_frame_equal(x,n.traits(self.t,SimpleNamespace(c=c,vol=vol,amt=amt),flow))
        flow[80] = 9e6
        self.assertFalse(x.equals(n.traits(self.t,SimpleNamespace(c=c,vol=vol,amt=amt),flow)))


class Orders(unittest.TestCase):
    def test_taste_by_hand(self):
        x = pd.DataFrame(dict(amount=[30.,10,20,5],bias=[.1,.2,.3,.9],done=[1.,0,1,1],foreign5=[np.nan,.1,.2,.5]))
        got = n.taste([1,1,1,2],x)
        w = n.WEIGHTS
        self.assertAlmostEqual(got[0],w["amount"]*1+w["bias"]*-1+w["done"]*.5+0)
        self.assertAlmostEqual(got[1],w["amount"]*-1+0+w["done"]*-1+w["foreign5"]*-1)
        self.assertAlmostEqual(got[2],0+w["bias"]*1+w["done"]*.5+w["foreign5"]*1)
        self.assertEqual(got[3],0)                                         # alone on its day

    def test_orders_keep_layers_and_sort_inside(self):
        t = pd.DataFrame(dict(i=[1]*5+[2]*2,tier=[0,0,2,1,0,1,1]))
        x = pd.DataFrame(dict(amount=[5.,9,1,2,7,4,3],bias=[0.]*7,done=[1.]*7,foreign5=[0.]*7,amount5=[9.,5,1,2,7,4,3],amount60=[5.,9,1,2,7,3,4]))
        o = n.orders(t,x)
        first = lambda k: list(np.argsort(-o[k][:5],kind="stable"))
        self.assertEqual(first("amount"),[2,3,1,4,0])
        self.assertEqual(first("amount_reversed"),[2,3,0,4,1])
        self.assertEqual(first("amount5"),[2,3,0,4,1])
        self.assertEqual(first("amount_flat"),[1,4,0,3,2])
        self.assertEqual(first("taste"),[2,3,1,4,0])                       # only turnover differs here
        self.assertGreater(o["amount"][5],o["amount"][6])
        self.assertLess(o["amount60"][5],o["amount60"][6])
        for k in ("amount","taste","amount_reversed"):
            self.assertTrue((np.floor(o[k]/2)==t.tier).all())

    def test_ties_fall_back_to_turnover(self):
        self.assertEqual(list(np.argsort(-n.standing([1,1,1],[2.,2,1],[3.,8,9]))),[1,0,2])
        self.assertEqual(list(np.argsort(-n.standing([1,1,1],[2.,2,1],[8.,3,9]))),[0,1,2])


class Trades(unittest.TestCase):
    def test_halves_by_hand(self):
        t = pd.DataFrame(dict(i=[1]*5+[2]*2+[3],tier=[0,0,0,1,1,2,2,0]))
        rank = np.array([.9,.5,.1,.8,.2,.3,.6,.5])
        ret = np.array([10.,99,4,1,5,8,2,50])
        gap = n.halves(t,rank,ret)
        self.assertEqual(list(gap.index),[1,2])                            # a day with one stock says nothing
        self.assertAlmostEqual(gap[1],(3*(10-4)+2*(1-5))/5)                # the middle one of three is left out
        self.assertAlmostEqual(gap[2],2-8)

    def test_interval_counts_quarters_not_days(self):
        v = np.array([1.,1,1,5,5,5,3,3])
        q = ["a"]*3+["b"]*3+["c"]*2
        mean,se,low,high,k = n.interval(v,q)
        self.assertEqual((mean,k),(3.,3))
        self.assertAlmostEqual(se,np.sqrt((36+36+0)*3/2)/8)
        self.assertAlmostEqual(high-mean,4.303*se,places=2)
        self.assertAlmostEqual(mean-low,high-mean)

    def test_critical_values(self):
        for df,v in ((2,4.303),(10,2.228),(30,2.042),(60,2.000)):
            self.assertAlmostEqual(n.quantile(df),v,places=2)


class Accounts(unittest.TestCase):
    def frame(self, seg="2017-26", values=(1.,2,3,4), fixed=3.5, **q):
        base = dict(pool="Q",mode="regular",slots=10,segment=seg,mdd=-20.,sharpe=1.,entries=9,exposure=50.,bought=2.)|q
        rows = [dict(base,order="random",seed=k,cagr=v) for k,v in enumerate(values)]
        return rows+[dict(base,order="amount",seed=0,cagr=fixed),dict(base,order="amount_reversed",seed=0,cagr=1.5)]

    def test_compare_counts_random_orders_beaten(self):
        a = n.compare(pd.DataFrame(self.frame())).set_index("order")
        self.assertEqual((a.beat["amount"],a.beat["amount_reversed"]),(75.,25.))
        self.assertEqual(a.middle["amount"],2.5)
        tie = n.compare(pd.DataFrame(self.frame(fixed=3.+1e-10))).set_index("order")
        self.assertEqual(tie.beat["amount"],50.)                           # rounding noise is a tie, not a win

    def test_flat_orders_meet_flat_random(self):
        d = pd.DataFrame(self.frame())
        flat = d[d.order=="amount"].assign(order="amount_flat")
        self.assertNotIn("amount_flat",set(n.compare(pd.concat([d,flat])).order))
        luck = d[d.order=="random"].assign(order="random_flat",cagr=[9.,9,9,1])
        a = n.compare(pd.concat([d,flat,luck])).set_index("order")
        self.assertEqual((a.beat["amount_flat"],a.beat["amount"]),(25.,75.))

    def verdict(self, low=.1, **change):
        rows = []
        for o in n.MAIN:
            for order,good in ((o,1),(o+"_reversed",-1)):
                for mode,slots,seg in [("regular",10,s) for s in (*n.PERIODS,n.FULL)]+[("opening",10,n.FULL),("exclude5",10,n.FULL),("regular",5,n.FULL),("regular",20,n.FULL)]:
                    rows.append(dict(pool="Q",order=order,mode=mode,slots=slots,segment=seg,cagr=20.+good,middle=20.,beat=98. if good>0 else 2.,mdd=-20.,mdd_middle=-20.))
        a = pd.DataFrame(rows)
        for (order,mode,slots,seg,col),v in change.get("cells",{}).items():
            a.loc[(a.order==order)&(a["mode"]==mode)&(a.slots==slots)&(a.segment==seg),col] = v
        one = pd.DataFrame([dict(pool="Q",order=o,period="all",low=low) for o in n.MAIN])
        return n.verdict(a,one).set_index("order")

    def test_verdict_needs_every_gate(self):
        self.assertTrue(self.verdict().passed.all())
        self.assertEqual(self.verdict(low=0.).failed["amount"],"single")
        for cell,v,gate in ((("amount","regular",10,n.FULL,"beat"),97.4,"beat"),(("amount","regular",10,"2012-16","cagr"),20.,"periods"),
                            (("amount","regular",10,n.FULL,"mdd"),-20.1,"risk"),(("amount_reversed","regular",10,n.FULL,"cagr"),20.5,"reversed"),
                            (("amount","regular",5,n.FULL,"cagr"),19.,"settings"),(("amount","exclude5",10,n.FULL,"cagr"),19.,"settings"),
                            (("amount","regular",20,n.FULL,"cagr"),19.,"settings"),(("amount","opening",10,n.FULL,"cagr"),19.,"settings")):
            v = self.verdict(cells={cell:v})
            self.assertEqual((v.failed["amount"],v.passed["taste"]),(gate,True),cell)


class Book(unittest.TestCase):
    def test_a_full_account_takes_the_first_in_line(self):
        dates = pd.bdate_range("2020-01-01",periods=12)
        t = pd.DataFrame(dict(stock=["a","b","c"],j=[0,1,2],i=[2,2,2],entry=[3,3,3],tier=[0,0,0]))
        paths = [np.array([1.,v]) for v in (1.1,1.2,.9)]
        spans = [("all",str(dates[1].date()),"2021-01-01")]
        ranks = np.array([[.9,.5,.1],[.1,.5,.9]])
        got = n.measure(t,paths,ranks,dates,1,2,np.ones(3,bool),spans,np.array([1e8,3e8,9e8]))
        self.assertAlmostEqual(got.total[0],100*(.5*.1+.5*.2))
        self.assertAlmostEqual(got.total[1],100*(.5*-.1+.5*.2))
        self.assertEqual(list(got.entries),[2,2])
        self.assertEqual(list(got.bought),[2.,6.])


class Report(unittest.TestCase):
    def test_a_rounded_zero_carries_no_sign(self):
        self.assertEqual([pp(-.03),pp(.03),pp(-.06),pp(1.04),pp(-.004,2),pp(-.02,2)],["0.0","0.0","−0.1","+1.0","0.00","−0.02"])
        self.assertEqual([pct(-.03),pct(-.3),pct(12.34)],["0.0%","−0.3%","12.3%"])


if __name__=="__main__":
    unittest.main()
