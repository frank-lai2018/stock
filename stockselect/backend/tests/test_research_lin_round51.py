import research  # noqa: F401
import functools
import hashlib
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
import numpy as np
import pandas as pd

import research_lin_round41 as r41
import research_lin_round51 as n
import research_lin_round51_html as h
from research_lin_round29_sim import book
from research_lin_round38 import net

DAY = 130                                                                   # in the fake market his first slip comes on this day


def frames(T=200, N=30, seed=1, start="2020-01-02", holes=.01):
    """A random market with a few days without a trade."""
    rng = np.random.default_rng(seed)
    days,ids = pd.bdate_range(start,periods=T),pd.Index([str(1001+k) for k in range(N)],name="stock")
    c = 50*np.exp(np.cumsum(rng.normal(0,.02,(T,N)),axis=0))
    o = np.vstack([c[0],c[:-1]])*np.exp(rng.normal(0,.006,(T,N)))
    h,l = np.maximum(o,c)*(1+.01*rng.random((T,N))),np.minimum(o,c)*(1-.01*rng.random((T,N)))
    vol = rng.integers(1_000_000,5_000_000,(T,N)).astype(float)
    data = dict(o=o,h=h,l=l,c=c,amt=vol*c,vol=vol)
    hole = rng.random((T,N))<holes
    hole[:2] = False
    for a in data.values():
        a[hole] = np.nan
    return table(days,ids,data),rng.normal(0,500_000,(T,N)),rng.random((T,N))<.2,np.ones((T,N),bool)


def table(days, ids, data):
    b = pd.concat({k:pd.DataFrame(v,days,ids) for k,v in data.items()},axis=1)
    b.columns.names = [None,"stock"]
    return b


def dressed(b, flow, high, member, t0=70, key="2017-26", seed=3):
    m = n.describe(b,flow,high,member)
    T = len(m.days)
    m.key,m.t0,m.names,m.above = key,t0,np.array(["股"+k for k in m.ids]),np.arange(T)%50<30
    m.etf = 100*np.exp(np.cumsum(np.random.default_rng(seed).normal(.0004,.01,T)))
    m.etf_open = np.r_[100,m.etf[:-1]]*1.001
    m.etf_exit = m.etf_open.copy()
    return m


@functools.lru_cache(None)
def market():
    raw = frames()
    m = dressed(*raw)
    pool = n.candidates(m)
    score = n.scores(m,pool)
    return raw,m,pool,score,n.chances(score)


def flat(T=90, N=3, price=100., start="2020-01-02"):
    """Every stock at the same price every day; single prices are then changed by hand."""
    days,ids = pd.bdate_range(start,periods=T),pd.Index([str(1001+k) for k in range(N)],name="stock")
    a = lambda v: np.full((T,N),float(v))
    return days,ids,dict(o=a(price),h=a(price*1.01),l=a(price*.99),c=a(price),amt=a(3e8),vol=a(3e6))


def shaped(days, ids, data, **q):
    shape = data["o"].shape
    return dressed(table(days,ids,data),np.zeros(shape),np.zeros(shape,bool),np.ones(shape,bool),**q)


class Fake(unittest.TestCase):
    def setUp(self):
        self.raw,self.m,self.pool,self.score,self.q = market()
        p = mock.patch.object(n,"FIRST",self.m.days[DAY])
        p.start()
        self.addCleanup(p.stop)


class TestDesign(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((n.OUT/"design.md").read_bytes()).hexdigest(),"b63df65371a0e08a4196b0b9bc35e26af756701dcf778143f8923dda8b974f02")

    def test_the_numbers_of_the_design(self):
        text = (n.OUT/"design.md").read_text(encoding="utf-8").replace("−","-")
        for k,w in n.TASTE.items():
            self.assertIn(f"| {n.LABELS[k]} | {w:.3f} |",text)
        self.assertEqual((n.HOLD,n.GAP,n.PER_DAY,n.SLOTS,n.N,n.FLOOR,n.SEEN,r41.LEVEL,n.COST,n.SLIP,n.MAIN),(20,20,3,10,1000,20e6,55,.025,.006,.001,"under"))
        self.assertEqual(n.FIRST,pd.Timestamp("2025-06-27"))


class TestTraits(Fake):
    def test_every_trait_against_a_plain_calculation(self):
        b,flow,high,_ = self.raw
        o,h,l,c,amt,vol = (b[k].to_numpy() for k in ("o","h","l","c","amt","vol"))
        last = b.c.ffill().to_numpy()
        rng = np.random.default_rng(0)
        for t,j in zip(rng.integers(65,len(c),400),rng.integers(0,c.shape[1],400)):
            usual,old = vol[t-20:t,j],c[t-60:t,j]
            want = dict(amount=np.nansum(amt[t-19:t+1,j])/20,bias=last[t,j]/last[t-19:t+1,j].mean()-1,foreign5=flow[t-4:t+1,j].sum()/np.nansum(vol[t-4:t+1,j]),
                        r1=last[t,j]/last[t-1,j]-1,rev_high=float(high[t,j]),volume=vol[t,j]/np.nanmean(usual),r20=last[t,j]/last[t-20,j]-1,top60=last[t,j]/np.nanmax(h[t-59:t+1,j])-1,
                        gap=np.nan if np.isnan(l[t,j]+h[t-1,j]) else float(l[t,j]>h[t-1,j]),r5=last[t,j]/last[t-5,j]-1,done=np.nan if np.isnan(c[t,j]) else float(c[t,j]>np.nanmax(old)))
            self.assertEqual(set(want),set(n.TASTE))
            for k,v in want.items():
                np.testing.assert_allclose(self.m.traits[k][t,j],v,rtol=1e-9,err_msg=k)
            self.assertAlmostEqual(self.m.ma5[t,j],last[t-4:t+1,j].mean())

    def test_nothing_after_the_evening_is_used(self):
        b,flow,high,member = self.raw
        t = 100
        later,flow2,high2 = b.copy(),flow.copy(),high.copy()
        later.iloc[t+1:] *= np.random.default_rng(9).uniform(.5,2,(len(b)-t-1,b.shape[1]))
        flow2[t+1:],high2[t+1:] = 0,True
        m = n.describe(later,flow2,high2,member)
        for k in n.TASTE:
            np.testing.assert_array_equal(m.traits[k][:t+1],self.m.traits[k][:t+1],err_msg=k)
        np.testing.assert_array_equal(m.ready[:t+1],self.m.ready[:t+1])

    def test_who_is_in_the_pool(self):
        days,ids,data = flat(N=5)
        data["amt"][:,1] = 19e6                                             # too little turnover
        for a in data.values():
            a[75:81,2] = np.nan                                             # six days without a trade
        data["c"][89,3] = np.nan
        shape = data["o"].shape
        member = np.ones(shape,bool)
        member[:,4] = False                                                 # not an electronics stock then
        m = n.describe(table(days,ids,data),np.zeros(shape),np.zeros(shape,bool),member)
        self.assertEqual(m.ready[74].tolist(),[True,False,True,True,False])
        self.assertEqual(m.ready[89].tolist(),[True,False,False,False,False])

    def test_limits_of_the_day(self):
        for start,limit in (("2014-01-02",.07),("2020-01-02",.10)):
            days,ids,data = flat(N=4,start=start)
            up,down = 100*(1+limit),100*(1-limit)
            for k,p in ((0,up),(1,down)):                                   # one price all day
                for f in "ohlc":
                    data[f][80,k] = p
            data["o"][80,2],data["h"][80,2],data["c"][80,2] = up,up,up       # opens at the limit, but trades below it
            m = shaped(days,ids,data)
            self.assertEqual(m.buyable[80].tolist(),[False,True,True,True])
            self.assertEqual(m.easy[80].tolist(),[False,True,False,True])
            self.assertEqual(m.sale[80].tolist(),[80,81,80,80])
            self.assertAlmostEqual(m.exit[80,1],100.)                       # sold a day later, at that day's open

    def test_a_stock_that_never_trades_again(self):
        days,ids,data = flat()
        for a in data.values():
            a[85:,0] = np.nan
        data["c"][84,0] = 42
        m = shaped(days,ids,data)
        self.assertEqual(m.sale[86,0],len(days))
        self.assertEqual(m.exit[86,0],42)
        self.assertEqual((m.sale[86,1],m.exit[86,1]),(86,100))


class TestChances(Fake):
    def test_ranks_as_in_round_41(self):
        rng = np.random.default_rng(2)
        a = rng.integers(0,6,(40,15)).astype(float)
        a[rng.random(a.shape)<.2] = np.nan
        pool = rng.random(a.shape)<.7
        got = n.places(a,pool)
        for t in range(len(a)):
            np.testing.assert_allclose(got[t,pool[t]],r41.standing(a[t,pool[t]]),atol=1e-12)

    def test_scores_become_chances(self):
        q = n.chances(np.array([[0,np.log(2),-np.inf],[-np.inf]*3,[800,800,-900]]))
        np.testing.assert_allclose(q,[[1/3,2/3,0],[0,0,0],[.5,.5,0]],atol=1e-12)

    def test_only_what_can_be_bought_the_next_morning(self):
        self.assertFalse(self.pool[-1].any())
        np.testing.assert_array_equal(self.pool[:-1],self.m.ready[:-1] & self.m.buyable[1:])
        on = self.pool.any(axis=1)
        np.testing.assert_allclose(self.q[on].sum(axis=1),1)
        self.assertTrue((self.q[~self.pool]==0).all() and (self.q[self.pool]>0).all())
        self.assertFalse(np.isfinite(self.score[~self.pool]).any())
        self.assertEqual(n.even(self.pool)[90,self.pool[90]].tolist(),[1/self.pool[90].sum()]*self.pool[90].sum())

    def test_score_is_the_weighted_sum(self):
        t = 95
        on = np.flatnonzero(self.pool[t])
        want = sum(w*r41.standing(self.m.traits[k][t,on]) for k,w in n.TASTE.items())
        np.testing.assert_allclose(self.score[t,on],want)
        np.testing.assert_allclose(self.q[t,on],np.exp(want)/np.exp(want).sum())

    def test_where_his_stock_stands(self):
        x = np.array([[.5],[1],[.5],[0],[-1]])                              # his own first; one is better, one is just as good
        place,position,likelier = n.found(x,np.array([2.]))
        self.assertAlmostEqual(place,100*(1-1.5/4))
        self.assertEqual(position,2)
        self.assertAlmostEqual(likelier,np.log(5*np.exp(1)/np.exp([1,2,1,0,-2]).sum()))


class TestAfterwards(Fake):
    def test_return_by_hand(self):
        days,ids,data = flat()
        data["o"][71,0],data["o"][76,0] = 50,60
        m = shaped(days,ids,data)
        a = n.ahead(m,5)
        self.assertAlmostEqual(a[70,0],.2)
        self.assertAlmostEqual(a[70,1],0)
        self.assertTrue(np.isnan(a[-6:]).all() and np.isfinite(a[-7]).all())

    def test_evenings_before_and_after_the_first_slip(self):
        t = n.evenings(self.m)
        self.assertEqual((t[0],t[-1]),(self.m.t0-1,DAY-1-1-n.HOLD))         # the last one is sold the day before the first slip
        t = n.evenings(self.m,learned=True)
        self.assertEqual((t[0],t[-1]),(DAY-1,len(self.m.days)-2-n.HOLD))
        self.assertEqual(n.evenings(self.m,5)[-1],DAY-1-1-5)
        with mock.patch.object(n,"FIRST",pd.Timestamp("2030-01-01")):
            self.assertEqual(n.evenings(self.m)[-1],len(self.m.days)-2-n.HOLD)

    def test_every_evening_against_a_plain_calculation(self):
        d = n.daily(self.m,self.q,self.pool)
        self.assertEqual(len(d),len(n.evenings(self.m)))
        m = self.m
        for r in d.iloc[::7].itertuples():
            t = m.days.get_loc(r.day)-1
            j = np.flatnonzero(self.pool[t])
            g = np.array([m.exit[t+21,k]/m.o[t+1,k]-1 for k in j])
            self.assertAlmostEqual(r.own,100*sum(self.q[t,k]*v for k,v in zip(j,g)))
            self.assertAlmostEqual(r.rest,100*g.mean())
            self.assertAlmostEqual(r.gap,r.own-r.rest)
            self.assertAlmostEqual(r.own_net,100*sum(self.q[t,k]*net(v) for k,v in zip(j,g)))
            self.assertAlmostEqual(r.rest_net,100*np.mean([net(v) for v in g]))
            self.assertAlmostEqual(r.etf,100*(m.etf_exit[t+21]/m.etf_open[t+1]-1))
            self.assertAlmostEqual(r.over_etf,r.own_net-r.etf)

    def test_table_by_period(self):
        rng = np.random.default_rng(4)
        day = pd.bdate_range("2015-01-02","2017-05-31")                     # 2017 has only two quarters here
        d = pd.DataFrame(rng.normal([1,2,3,4,5],1,(len(day),5)),columns=["own","rest","own_net","etf","gap"]).assign(day=day,over_etf=rng.normal(-1,1,len(day)),period=n.period(day))
        for what,level in (("gap",.025),("over_etf",.05)):
            t = n.by_period(d,what,level)
            self.assertEqual(t.period.tolist(),["全部","2012–16"])
            for r,g in zip(t.itertuples(),(d,d[d.day<"2017-01-01"])):
                want = r41.interval(g[what],g.day,level)
                np.testing.assert_allclose([r.own,r.rest,r.own_net,r.etf],g[["own","rest","own_net","etf"]].mean())
                np.testing.assert_allclose([r.value,r.low,r.high,r.p,r.won],[g[what].mean(),want["low"],want["high"],want["p"],100*(g[what]>0).mean()])

    def test_periods_follow_the_day_of_purchase(self):
        with mock.patch.object(n,"FIRST",pd.Timestamp("2025-06-27")):
            self.assertEqual(n.period(["2016-12-30","2017-01-03","2023-12-29","2024-01-02","2025-06-26","2025-06-27"]).tolist(),["2012–16","2017–23","2017–23","2024–25","2024–25","學習期"])

    def test_chances_dealt_out_by_lot(self):
        with mock.patch.object(n,"FIRST",pd.Timestamp("2030-01-01")):
            a = n.shuffled(self.m,self.q,self.pool,range(60))
        gap = a.total/a.days
        self.assertLess(abs(gap.mean()),3*gap.std()/np.sqrt(60))
        self.assertGreater(gap.std(),0)

    def test_a_planted_edge_is_found(self):
        m = self.m
        r = n.ahead(m,20)
        good = np.where(self.pool,np.nan_to_num(r),-np.inf)
        d = n.daily(m,n.chances(np.where(np.isfinite(good),good*20,-np.inf)),self.pool)
        self.assertTrue((d.gap>0).all())


class TestExitSignals(unittest.TestCase):
    def setUp(self):
        T = 40
        self.c = np.full((T,2),100.)
        self.c[12:,0] = [104,110,103,99,94,88,*[100]*(T-18)]                 # closes of days 2, 3, ... after a purchase on day 11
        last = pd.DataFrame(self.c)
        self.m = SimpleNamespace(last=self.c,o=np.full((T,2),100.),traits=dict(r1=(last/last.shift()-1).to_numpy()),ma5=last.rolling(5).mean().to_numpy())

    def first(self, how):
        a = n.signals(self.m,10,np.array([0,1]),how)
        self.assertEqual(a.shape,(19,2))
        return [int(v.argmax())+1 if v.any() else None for v in a.T]

    def test_each_signal(self):
        # day 1 closes at 100, day 2 at 104, 3 at 110, 4 at 103, 5 at 99, 6 at 94, 7 at 88, then 100
        for how,want in dict(under=5,under5=6,under10=7,drop1=4,drop3=4,fall5=4,ma5=4).items():
            self.assertEqual(self.first(how),[want,None],how)
        self.c[13:15,0] = 105,104.5                                          # a fall of half a percent, then 5.3%, below the average but 5.7% off the top
        self.m.traits["r1"] = (pd.DataFrame(self.c)/pd.DataFrame(self.c).shift()-1).to_numpy()
        self.assertEqual(self.first("drop3"),[5,None])
        self.assertEqual(self.first("fall5"),[5,None])

    def test_day_twenty_is_too_late(self):
        self.c[11:,0] = 100
        self.c[30:,0] = 50                                                  # the twentieth close
        self.assertEqual(self.first("under"),[None,None])
        self.c[29,0] = 99
        self.assertEqual(self.first("under"),[19,None])
        self.c[10,0] = 50                                                   # the evening before the purchase does not count
        self.assertEqual(self.first("under"),[19,None])


class TestSwitches(Fake):
    def plain(self, m, q, how):
        """The same thing with loops."""
        rows = []
        for t in n.evenings(m):
            hit = k_sum = gain = stay_sum = new_sum = etf_sum = 0
            for j in np.flatnonzero(q[t]):
                w = q[t,j]
                for k in range(1,20):
                    d = t+k
                    c,paid = m.last[d,j],m.o[t+1,j]
                    yes = dict(under=c<paid,under5=c<.95*paid,under10=c<.9*paid,drop1=c/m.last[d-1,j]-1<=-.01,drop3=c/m.last[d-1,j]-1<=-.03,ma5=c<m.last[d-4:d+1,j].mean(),fall5=c<=.95*m.last[t+1:d+1,j].max())[how]
                    if yes:
                        break
                else:
                    continue
                sold = d+1
                while sold<t+21 and m.sale[sold,j]!=sold:
                    sold += 1
                stay = new = etf = 0
                if sold<t+21:
                    stay = m.exit[t+21,j]/m.o[sold,j]-1
                    new = net(sum(q[sold-1,i]*(m.exit[t+21,i]/m.o[sold,i]-1) for i in np.flatnonzero(q[sold-1])))
                    etf = m.etf_exit[t+21]/m.etf_open[sold]-1
                hit,k_sum,gain = hit+w,k_sum+w*k,gain+100*w*(new-stay)
                stay_sum,new_sum,etf_sum = stay_sum+100*w*stay,new_sum+100*w*new,etf_sum+100*w*etf
            rows.append((m.days[t+1],1.,hit,k_sum,gain,stay_sum,new_sum,etf_sum))
        return np.array([r[1:] for r in rows]),[r[0] for r in rows]

    def test_every_rule_against_loops(self):
        raw = frames(T=130,N=8,seed=5,holes=.03)
        m = dressed(*raw)
        m.sale[96,3],m.exit[96,3] = 98,m.o[98,3]                             # locked for two days
        q = n.chances(n.scores(m,n.candidates(m)))
        with mock.patch.object(n,"FIRST",pd.Timestamp("2030-01-01")):
            for how in n.EXITS:
                got = n.switches(m,q,how)
                want,days = self.plain(m,q,how)
                self.assertEqual(got.day.tolist(),days)
                np.testing.assert_allclose(got[["every","hit","k","gain","stay","new","etf"]].to_numpy(),want,atol=1e-9,err_msg=how)

    def test_by_hand(self):
        days,ids,data = flat(T=110,N=2)
        data["c"][73,0] = 99                                                # bought on day 71 at 100, below it on day 73
        data["o"][74,0] = 98
        data["o"][91,0] = 88.2                                              # ten percent lower on the twentieth day
        data["o"][91,1] = 105                                               # the other stock gains five
        m = shaped(days,ids,data,t0=71)
        q = np.zeros((110,2))
        q[70,0],q[73,1] = 1,1
        with mock.patch.object(n,"FIRST",pd.Timestamp("2030-01-01")):
            r = n.switches(m,q).iloc[0]
        self.assertEqual((r.hit,r.k),(1,3))
        self.assertAlmostEqual(r.stay,-10)
        self.assertAlmostEqual(r.new,100*net(.05))
        self.assertAlmostEqual(r.gain,100*net(.05)+10)

    def test_nothing_to_drop(self):
        days,ids,data = flat(T=110,N=2)
        m = shaped(days,ids,data,t0=71)
        with mock.patch.object(n,"FIRST",pd.Timestamp("2030-01-01")):
            d = n.switches(m,n.even(n.candidates(m)))
        self.assertEqual((d.hit.sum(),d.gain.sum()),(0,0))

    def test_a_sale_after_the_twentieth_day_changes_nothing(self):
        days,ids,data = flat(T=110,N=2)
        data["c"][89,0] = 90
        m = shaped(days,ids,data,t0=71)
        m.sale[90,0] = 95
        q = np.zeros((110,2))
        q[70,0],q[60:,1] = 1,1
        q[70,1] = 0
        with mock.patch.object(n,"FIRST",pd.Timestamp("2030-01-01")):
            r = n.switches(m,q).iloc[0]
        self.assertEqual((r.hit,r.gain,r.new),(1,0,0))


class TestRatio(unittest.TestCase):
    def sample(self, effect, seed):
        rng = np.random.default_rng(seed)
        day = pd.bdate_range("2012-01-02",periods=2400)
        hit = rng.uniform(.3,.9,len(day))
        common = pd.Series(rng.normal(0,1,60))[(day.year-2012)*4+day.quarter-1].to_numpy()
        return pd.DataFrame(dict(day=day,hit=hit,every=1.,gain=hit*(effect+common)+rng.normal(0,1,len(day))))

    def test_mean_and_range(self):
        d = self.sample(.5,1)
        r = n.ratio(d)
        self.assertAlmostEqual(r["value"],d.gain.sum()/d.hit.sum())
        self.assertEqual((r["days"],r["quarters"]),(2400,d.day.dt.to_period("Q").nunique()))
        same = d.assign(hit=1.)                                             # with equal weights it is round 41's range
        a,b = n.ratio(same),r41.interval(same.gain,same.day)
        for x,y in (("value","gap"),("low","low"),("high","high"),("p","p")):
            self.assertAlmostEqual(a[x],b[y])

    def test_the_range_covers_the_truth_about_as_often_as_it_says(self):
        with mock.patch.object(r41.p,"quantile",functools.lru_cache(None)(r41.p.quantile)):
            inside = np.mean([r["low"]<0<r["high"] for r in (n.ratio(self.sample(0,s)) for s in range(200))])
        self.assertGreater(inside,.93)
        self.assertLess(inside,1)

    def test_table_by_period(self):
        d = self.sample(1,3).assign(k=1.,stay=0.,new=0.,etf=0.)
        t = n.switch_lines(d.assign(period=n.period(d.day)),"under")
        self.assertEqual(t.period.tolist(),["全部","2012–16","2017–23"])
        self.assertAlmostEqual(t.share[0],100*d.hit.sum()/len(d))
        self.assertAlmostEqual(t.after[0],len(d)/d.hit.sum())


class TestAccounts(Fake):
    def played(self, cut, slots=4, count=6, a=70, z=None, m=None, q=None, seed=1):
        m,q = m or self.m,self.q if q is None else q
        z,log = len(m.days)-1 if z is None else z,[]
        equity,t = n.accounts(m,q,a,z,count,slots,cut,seed,log)
        return m,equity,t,pd.DataFrame(log,columns=["account","entry","slot","stock","sold","money","r"]).sort_values(["account","entry","slot"],ignore_index=True)

    def test_same_as_the_account_program_of_earlier_rounds(self):
        for cut in (False,True):
            m,equity,_,log = self.played(cut)
            self.assertGreater(len(log),60)
            for x,g in log.groupby("account"):
                paths = []
                for r in g.itertuples():
                    end = r.sold if r.sold>=0 else len(m.days)-1
                    p = m.last[r.entry:end+1,r.stock]*(1-n.SLIP)/(m.o[r.entry,r.stock]*(1+n.SLIP))-n.COST
                    if r.sold>=0:
                        p[-1] = 1+net(m.o[end,r.stock]/m.o[r.entry,r.stock]-1)
                    paths.append(p)
                t = pd.DataFrame(dict(j=g.stock.to_numpy(),entry=g.entry.to_numpy()))
                want,taken,*_ = book(t,paths,-np.arange(len(g),dtype=float)[None],70,len(m.days),4,np.ones(len(g),bool))
                self.assertTrue(taken.all())
                np.testing.assert_allclose(equity[x],want[0],atol=1e-9)

    def test_rules_of_buying(self):
        m,equity,_,log = self.played(True,slots=5,count=40)
        first = log.groupby("account").entry.min()
        self.assertTrue(first.between(70,89).all() and first.nunique()>8)
        self.assertEqual(log.groupby(["account","entry"]).size().max(),n.PER_DAY)
        for _,g in log.groupby("account"):
            until = g.sold.where(g.sold>=0,10**6)
            for d in g.entry.unique():
                self.assertLessEqual(((g.entry<=d) & (until>=d)).sum(),5)
            for _,k in g.groupby("stock"):
                self.assertTrue((k.entry.diff().dropna()>n.GAP).all())
        self.assertTrue(self.q[log.entry-1,log.stock].min()>0)

    def test_held_for_twenty_days(self):
        m,_,t,log = self.played(False)
        done = log[log.sold>=0]
        np.testing.assert_array_equal(done.sold,m.sale[done.entry+20,done.stock])
        self.assertTrue((log[log.sold<0].entry+20>=len(m.days)).all())
        np.testing.assert_allclose(done.r,net(m.o[done.sold,done.stock]/m.o[done.entry,done.stock]-1))
        g = done.groupby("account")
        np.testing.assert_allclose(t.trades,g.size())
        np.testing.assert_allclose(t.average,100*g.r.mean())
        np.testing.assert_allclose(t.win,100*g.r.apply(lambda v: (v>0).mean()))
        np.testing.assert_allclose(t.held,(done.sold-done.entry).groupby(done.account).mean())

    def test_sold_the_day_after_the_first_close_below_the_price(self):
        m,_,_,log = self.played(True)
        early = 0
        for r in log[log.sold>=0].itertuples():
            below = [d for d in range(r.entry,min(r.entry+19,len(m.days))) if m.last[d,r.stock]<m.o[r.entry,r.stock]]
            planned = below[0]+1 if below else r.entry+20
            early += bool(below)
            self.assertEqual(r.sold,m.sale[planned,r.stock])
        self.assertGreater(early,30)

    def test_stock_by_stock_as_likely_as_the_model_says(self):
        m = self.m
        q = np.zeros(self.q.shape)
        q[:,:4] = .5,.3,.15,.05
        n.accounts(m,q,70,90,20000,1,False,3,log := [])                       # nobody has bought twice by then
        share = pd.Series([r[3] for r in log]).value_counts(normalize=True)
        self.assertEqual(len(log),20000)
        for j,p in enumerate((.5,.3,.15,.05)):
            self.assertAlmostEqual(share[j],p,delta=.012)

    def test_money_from_a_sale_waits_a_day(self):
        days,ids,data = flat(T=120,N=30)
        m = shaped(days,ids,data)
        _,_,_,log = self.played(False,slots=1,count=5,m=m,q=n.even(n.candidates(m)))
        for _,g in log.groupby("account"):
            np.testing.assert_array_equal(g.entry.to_numpy()[1:],g.sold.to_numpy()[:-1]+1)

    def test_a_stock_that_leaves_the_market_is_sold_at_its_last_price(self):
        days,ids,data = flat(T=140,N=1)
        for a in data.values():
            a[92:,0] = np.nan
        data["c"][91,0] = 60
        m = shaped(days,ids,data)
        q = np.ones((140,1))
        q[91:] = 0
        _,equity,_,log = self.played(False,slots=1,count=30,m=m,q=q)
        last = log.groupby("account").tail(1)
        self.assertTrue((last.sold>=0).all())
        np.testing.assert_allclose(last.r,net(-.4))
        self.assertAlmostEqual(np.ptp(equity[:,-1]-equity[:,112]),0)

    def test_flat_prices_cost_only_the_costs(self):
        days,ids,data = flat(T=130,N=30)
        m = shaped(days,ids,data)
        _,equity,t,log = self.played(False,slots=10,count=3,m=m,q=n.even(n.candidates(m)))
        one = log[log.account==0]
        self.assertAlmostEqual(equity[0,-1],1+one.money.sum()*net(0.),places=9)
        _,_,t,log = self.played(True,slots=10,count=3,m=m,q=n.even(n.candidates(m)))
        self.assertTrue((t.held==20).all() and (log.r[log.sold>=0]<0).all())  # a close at the purchase price is not below it

    def test_a_small_remainder_is_not_invested(self):
        days,ids,data = flat(T=140,N=3)
        for k in "ohlc":
            data[k][91:,0] *= .2                                            # the first stock falls, the second rises but cannot be sold for a while
            data[k][91:,1] *= 4
        m = shaped(days,ids,data)
        m.sale[90:125,1],m.exit[90:125,1] = 125,400
        q = np.zeros((140,3))
        q[:95,:2],q[95:,2] = .5,1
        _,_,_,log = self.played(False,slots=2,count=20,m=m,q=q)
        third = log[log.stock==2]
        self.assertEqual((third.groupby("account").size().size,third.entry.min()),(20,126))

    def test_a_stock_still_held_is_not_bought_again(self):
        days,ids,data = flat(T=140,N=1)
        m = shaped(days,ids,data)
        m.sale[85:125,0] = 125
        _,_,_,log = self.played(False,slots=2,count=20,m=m,q=np.ones((140,1)))
        for _,g in log.groupby("account"):
            self.assertEqual((g.sold.iloc[0],g.entry.iloc[1]),(125,126))

    def test_share_of_the_money_that_is_invested(self):
        m,equity,t,log = self.played(True,slots=3,count=4)
        for x,g in log.groupby("account"):
            total = 0
            for r in g.itertuples():
                d = np.arange(r.entry,r.sold if r.sold>=0 else len(m.days))
                total += (r.money*(m.last[d,r.stock]*(1-n.SLIP)/(m.o[r.entry,r.stock]*(1+n.SLIP))-n.COST)/equity[x,d]).sum()
            self.assertAlmostEqual(t.exposure[x],100*total/(len(m.days)-70))

    def test_nothing_happens_before_the_first_or_after_the_last_day(self):
        _,equity,_,log = self.played(False,a=100,z=150)
        self.assertTrue((equity[:,:100]==1).all() and (equity[:,151:]==1).all())
        self.assertTrue(log.entry.min()>=100 and log.sold.max()<=150)

    def test_stretches(self):
        with mock.patch.object(n,"FIRST",self.m.days[DAY]):
            a,z,s = n.spans(self.m)
            self.assertEqual((a,z,[k[0] for k in s]),(70,DAY-1,["2017–23","2024–25","2017–25"]))
            a,z,s = n.spans(self.m,learned=True)
            self.assertEqual((a,z,[k[0] for k in s]),(DAY,len(self.m.days)-1,["學習期"]))
        early = SimpleNamespace(**vars(self.m)|dict(key="2012-16"))
        self.assertEqual([k[0] for k in n.spans(early)[2]],["2012–16"])


class TestVerdict(unittest.TestCase):
    def tables(self):
        d = pd.DataFrame(dict(period=["全部",*n.PERIODS],value=[.5,.4,.6,.5],low=[.1,-1,-1,-1],high=[.9,2,2,2]))
        rows = [dict(who=who,way=way,setting=s,stretch=p,cagr=20. if who=="taste" else 12.,mdd=-20.,etf_cagr=15.,etf_mdd=-25.)
                for who in ("taste","even") for way in n.WAYS for s in n.SETTINGS for p in (*n.PERIODS,n.WHOLE)]
        return d,pd.DataFrame(rows)

    def test_all_gates_met(self):
        d,t = self.tables()
        v = n.verdict(d,d,t).set_index("key")
        self.assertTrue(v.passed.all() and v.index.is_unique)
        self.assertEqual(v.answer.tolist(),["比較好","比較好","通過","通過"])

    def test_every_gate_is_needed(self):
        d,t = self.tables()
        for change in (dict(low=-.01),dict(value=-.01)):
            for i in ([0] if "low" in change else [1,2,3]):
                bad = d.copy()
                bad.loc[i,list(change)] = list(change.values())
                self.assertEqual(n.verdict(bad,d,t).passed.tolist(),[False,True,True,True])
                self.assertEqual(n.verdict(d,bad,t).passed.tolist(),[True,False,True,True])
        at = lambda who,s,p: (t.who==who) & (t.way=="hold") & (t.setting==s) & (t.stretch==p)
        cases = [(at("taste","main",p),"cagr",14.9,"etf") for p in n.PERIODS]+[(at("taste","main",p),"mdd",-25.1,"risk") for p in (n.PERIODS[0],n.WHOLE)]
        cases += [(at("taste",s,n.WHOLE),"cagr",14.9,"settings") for s in ("five","twenty","easy")]+[(at("even","main",p),"cagr",20.1,"luck") for p in n.PERIODS]
        for on,col,value,gate in cases:
            bad = t.copy()
            bad.loc[on,col] = value
            self.assertEqual(on.sum(),1)
            v = n.verdict(d,d,bad).set_index("key")
            self.assertEqual(v.passed.tolist(),[True,True,False,True],gate)
            self.assertFalse(v.loc["account_hold",gate])

    def test_worse_or_undecided(self):
        d,t = self.tables()
        worse = d.assign(value=-d.value,low=-d.high,high=-d.low)
        unclear = d.assign(low=[-.1,-1,-1,-1])
        self.assertEqual(n.verdict(worse,unclear,t).answer.tolist()[:2],["比較差","分不出來"])

    def test_middle_accounts(self):
        d = pd.DataFrame(dict(who="taste",way="hold",setting="main",stretch="2012–16",cagr=[1.,2,30],mdd=[-5.,-6,-7],trades=3,win=50,average=1,held=20,exposure=90))
        e = pd.DataFrame([dict(who="taste",way="hold",setting="main",stretch="2012–16",cagr=1.5,mdd=-3)])
        r = n.account_table(d,e).iloc[0]
        self.assertEqual((r.cagr,r.mdd,r.etf_cagr,r.etf_mdd),(2,-6,1.5,-3))
        self.assertAlmostEqual(r.beat,200/3)


class TestDescribed(Fake):
    def test_first_few(self):
        s = np.array([[3,1,2,-np.inf],[5,-np.inf,-np.inf,-np.inf]])
        np.testing.assert_allclose(n.first_few(s,2),[[.5,0,.5,0],[1,0,0,0]])

    def test_one_trait_alone(self):
        t = 95
        on = np.flatnonzero(self.pool[t])
        got = np.flatnonzero(n.alone(self.m,self.pool,"r20")[t])
        a = self.m.traits["r20"][t]
        self.assertEqual(set(got),set(sorted(on,key=lambda j: -a[j])[:len(on)//10]))
        self.assertEqual(set(np.flatnonzero(n.alone(self.m,self.pool,"rev_high")[t])),{j for j in on if self.raw[2][t,j]})

    def test_tenths(self):
        g = n.tenths(self.m,self.score,self.pool)
        t = self.m.days.get_loc(g.day[4])-1
        on = np.flatnonzero(self.pool[t])
        order = on[np.argsort(self.score[t,on])]
        r = 100*n.ahead(self.m,20)[t]
        self.assertAlmostEqual(g.loc[4,1],r[order[:len(on)//10]].mean())
        self.assertAlmostEqual(g.loc[4,10],r[order[int(np.floor(len(on)*.9)):]].mean())

    def test_what_every_stock_adds(self):
        d = n.daily(self.m,self.q,self.pool)
        self.assertAlmostEqual(n.carriers(self.m,self.q,self.pool).sum(),d.gap.sum())

    def test_tonight(self):
        x = n.tonight(self.m,5)
        self.assertEqual(len(x),5)
        self.assertTrue(x.chance.is_monotonic_decreasing and (x.day==self.m.days[-1]).all())
        q = n.chances(n.scores(self.m,self.m.ready))[-1]
        self.assertAlmostEqual(x.chance[0],100*q.max())


class TestWhy(Fake):
    def test_as_good_as_lately(self):
        day = pd.bdate_range("2020-01-01",periods=50)
        d = pd.DataFrame(dict(day=day,gap=0.))
        d.loc[20:29,"gap"] = 1.
        r = n.as_good(d.sample(frac=1,random_state=1),pd.DataFrame(dict(gap=np.full(10,.8)))).iloc[0]
        self.assertEqual((r.evenings,r.stretches,r.as_good,r.since,r.until),(10,41,5,day[20],day[29]))
        self.assertAlmostEqual(r.best,1)
        self.assertAlmostEqual(r.positive,100*19/41)

    def test_what_he_wants_next_to_what_helped(self):
        rows = [dict(way=f"only_{k}",period=p,value=(1 if i%2 else -1) if p!="2017–23" or i!=3 else -1,low=0,high=2,p=.5,own_net=1,etf=1) for i,k in enumerate(n.TASTE) for p in ("全部",*n.PERIODS)]
        t = n.by_trait(pd.DataFrame(rows)).set_index("key")
        self.assertEqual(t.index.tolist(),list(n.TASTE))
        self.assertAlmostEqual(t.place["amount"],84.3,delta=.05)
        self.assertEqual(t.agree.tolist(),[i!=3 for i in range(11)])

    def test_thirds_by_size_and_distance(self):
        d = n.corners(self.m,self.pool)
        for i in range(0,len(d),9):
            t = self.m.days.get_loc(d.day[i])-1
            on = np.flatnonzero(self.pool[t])
            third = lambda k: dict(zip(sorted(on,key=lambda j: self.m.traits[k][t,j]),(int(np.ceil(3*(v+1)/len(on)-1e-9)) for v in range(len(on)))))
            size,far = third("amount"),third("bias")
            r = {j:100*(self.m.exit[t+21,j]/self.m.o[t+1,j]-1) for j in on}
            for a in (1,2,3):
                for b in (1,2,3):
                    cell = [r[j] for j in on if (size[j],far[j])==(a,b)]
                    if cell:
                        self.assertAlmostEqual(d.loc[i,f"{a}{b}"],np.mean(cell)-np.mean(list(r.values())))
                    else:
                        self.assertTrue(np.isnan(d.loc[i,f"{a}{b}"]))
        day = pd.bdate_range("2012-01-02","2025-06-20")
        x = pd.DataFrame({"11":1.,"12":np.where(day<"2017-01-01",-1,1.),"day":day})
        c = n.corner_table(x.assign(**{"11":1+np.random.default_rng(1).normal(0,.1,len(day))}))
        self.assertEqual((c["size"].tolist(),c.far.tolist(),c.agree.tolist()),([1,1],[1,2],[True,False]))
        self.assertAlmostEqual(c.value[0],1,delta=.02)
        want = r41.interval(x["12"],day,.05)
        np.testing.assert_allclose([c.low[1],c.high[1]],[want["low"],want["high"]])

    def test_below_and_above_the_price_after_some_days(self):
        d = n.halves(self.m,self.q,5)
        for r in d.iloc[::9].itertuples():
            t = self.m.days.get_loc(r.day)-1
            low,high = [],[]
            for j in np.flatnonzero(self.q[t]):
                (low if self.m.last[t+5,j]<self.m.o[t+1,j] else high).append((self.q[t,j],100*(self.m.exit[t+21,j]/self.m.exit[t+6,j]-1)))
            mean = lambda v: sum(a*b for a,b in v)/sum(a for a,_ in v)
            self.assertAlmostEqual(r.under,mean(low))
            self.assertAlmostEqual(r.over,mean(high))
            self.assertAlmostEqual(r.share,sum(a for a,_ in low))
            self.assertAlmostEqual(r.gap,r.under-r.over)


class TestLearned(unittest.TestCase):
    """On the real data; no price after a purchase is touched."""
    def test_weights_of_the_design(self):
        w,d,ridge = n.learn()
        self.assertEqual(w.round(3).to_dict(),n.TASTE)
        self.assertEqual((len(d),ridge),(109,n.RIDGE))
        self.assertAlmostEqual(d.place.mean(),90.4,delta=.05)
        self.assertAlmostEqual(d.size_place.mean(),83.75,delta=.05)
        self.assertEqual([int((d.position<=k).sum()) for k in (10,20)],[26,44])

    def test_tagged_lately(self):
        day = pd.Timestamp("2026-12-18")
        self.assertEqual(n.lately(["3661","2464","0000"],day),[True,False,False])
        self.assertEqual(n.lately(["3661"],pd.Timestamp("2020-01-01")),[False])
        self.assertEqual(n.lately(["7717","2313"],day),[True,True])            # last tagged one stream and nine streams before the last one
        self.assertEqual(n.lately(["7717","2313"],day,1),[False,False])

    def test_exit_condition_of_the_design(self):
        k = n.dropped()
        self.assertEqual(k.condition[0],"比第一次標的時候低")
        self.assertEqual((k.events[0],k.evenings[0]),(83,975))
        self.assertAlmostEqual(k.gone[0],39.8,delta=.05)
        self.assertAlmostEqual(k.kept[0],15.6,delta=.05)
        self.assertGreater(k.apart[0],k.apart[1])


class TestReport(unittest.TestCase):
    def test_matches_the_saved_results(self):
        """The report is what the saved results give; its own checks run on the way."""
        with tempfile.TemporaryDirectory() as folder:
            h.render(Path(folder)/"again")
            for kind in (".md",".html"):
                self.assertEqual((Path(folder)/("again"+kind)).read_text(encoding="utf8"),h.REPORT.with_suffix(kind).read_text(encoding="utf8"))

    def test_marks_sit_on_the_scale(self):
        at,_,ticks = h.axis(-2,6,(-2,0,2))
        self.assertEqual([at(v) for v in (-2,0,6)],["0.0%","25.0%","100.0%"])
        self.assertEqual(re.findall(r">([^<]+)<",ticks),["−2","0","+2"])
        text = h.span(at,"",SimpleNamespace(low=-1,high=2,value=.5))
        self.assertIn("left:12.5%;width:calc(50.0% - 12.5%)",text)
        self.assertIn('<em style="left:31.2%">',text)

    def test_the_learned_stretch_is_set_apart(self):
        t = pd.DataFrame([dict(way=w,period=p,low=-.5,high=1.,value=.2) for w,p in (("main","全部"),("main","2012–16"),("learned","全部"),("learned","學習期"),("hold5","全部"))])
        text = h.periods(t)
        self.assertEqual(re.findall(r"<span>([^<]+)</span><i>",text),["13 年合計","2012–16","2025/06 以後（不算數）"])
        self.assertEqual(text.count("row off"),1)

    def test_curves_end_at_the_last_value(self):
        day = pd.bdate_range("2017-01-02",periods=300)
        rows = [dict(day=d,key=k,setting=s,who=w,way=y,middle=v,etf=2.) for d in day for k,s,w,y,v in (("2017-26","main","taste","hold",1.5),("2017-26","main","taste","cut",.5),("2017-26","learned","taste","hold",9.),("2017-26","main","even","hold",9.),("2012-16","main","taste","hold",9.))]
        text,last = h.curves(pd.DataFrame(rows))
        self.assertEqual((last.etf,last.hold,last.cut),(2.,1.5,.5))
        self.assertEqual(re.findall(r"<b>([\d.]+) 元</b>",text),["2.00","1.50","0.50"])

    def test_links_exist(self):
        text = h.REPORT.with_suffix(".md").read_text(encoding="utf8")
        links = [q for q in re.findall(r"\]\(([^)]+)\)",text) if not q.startswith("http")]
        self.assertGreater(len(links),8)
        for q in links:
            self.assertTrue((h.REPORT.parent/q).exists(),q)


if __name__=="__main__":
    unittest.main()
