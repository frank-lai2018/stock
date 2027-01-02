import research  # noqa: F401
import functools
import hashlib
import itertools
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
import numpy as np
import pandas as pd

import research_lin_round19 as r19
import research_lin_round20 as r20
import research_lin_round41 as r41
import research_lin_round43 as b43
import research_lin_round52 as n
import research_lin_round52_html as h
from research_lin_round29_sim import book


@functools.lru_cache(None)
def market(T=330, J=40, seed=2, wild=False):
    """A random market in the shape of round 43: holes, locked days, companies that stop trading, a TAIEX that crosses its line.
    wild: prices move twice as much, jump overnight and are locked more often, twelve companies leave at the lower limit on a Thursday, and the market turns weak for single days."""
    rng = np.random.default_rng(seed)
    days,ids = pd.bdate_range("2016-06-01",periods=T),pd.Index([str(1101+k) for k in range(J)],name="stock")
    common = np.cumsum(rng.normal(0,.009,T))+.10*np.sin(np.arange(T)/23)
    c = 50*np.exp(common[:,None]+np.cumsum(rng.normal(.0008,.026*(1+wild),(T,J)),axis=0))
    o = np.vstack([c[0],c[:-1]])*np.exp(rng.normal(0,.008*(1+5*wild),(T,J)))
    h,l = np.maximum(o,c)*(1+.012*rng.random((T,J))),np.minimum(o,c)*(1-.012*rng.random((T,J)))
    lock = rng.random((T,J))<.01*(1+3*wild)                                  # one price all day at the lower limit
    lock[0] = False
    gone = {j:np.flatnonzero((days.weekday==3) & (np.arange(T)>150))[2*(j-10)] for j in range(10,22) if wild}
    for j,d in gone.items():
        lock[d,j] = True
    for a in (o,h,l,c):
        a[lock] = (.9*np.vstack([c[0],c[:-1]]))[lock]
    vol = rng.integers(1_000_000,5_000_000,(T,J)).astype(float)
    data = dict(o=o,h=h,l=l,c=c,amt=vol*c,vol=vol)
    hole = rng.random((T,J))<.0012
    hole[:2] = False
    hole[250:,3],hole[240:,5] = True,True                                    # two that stop trading; the second one was in the data all along
    for j,d in gone.items():
        hole[d,j],hole[d+1:,j] = False,True
    data["amt"][:,7] = 1e6                                                  # too little turnover
    for a in data.values():
        a[hole] = np.nan
    b = pd.concat({k:pd.DataFrame(v,days,ids) for k,v in data.items()},axis=1)
    b.columns.names = [None,"stock"]
    m = SimpleNamespace(key="2017-26",days=days,ids=ids,names=np.array(["股"+k for k in ids]),t0=150,b=b,member=np.ones((T,J),bool))
    m.member[:200,9] = False
    m.tw = pd.Series(8000*np.exp(common+.0002*np.arange(T)),days)
    m.above,m.bear,_ = b43.regime(b,m.tw,m.member)
    if wild:
        m.bear = m.bear ^ (rng.random(T)<.08)
    m.y,m.y3 = [np.repeat(rng.normal(15,25,(T//20+1,J)),20,axis=0)[:T] for _ in "ab"]
    m.high = np.repeat(rng.random((T//20+1,J))<.4,20,axis=0)[:T]
    m.flow = rng.normal(100,300,(T,J))
    m.origin = np.where(np.isin(np.arange(J),[3,*gone]),"absent","ours")
    m.arrays,m.close = b43.g.market_arrays(b),b.c.ffill().to_numpy()
    has = b.c.notna().to_numpy()
    m.last = T-1-has[::-1].argmax(axis=0)
    return m


@functools.lru_cache(None)
def small(wild=False):
    return SimpleNamespace(**n.compact(market(wild=wild)))


def numbers(m, k, j, count):
    return np.random.default_rng([7,k]).random((count,m.pool.shape[1]))[:,j]


@functools.lru_cache(None)
def after_a_holiday(week=20):
    """The same market when the exchange stays closed for one whole week."""
    m = market()
    monday = m.days[m.t0]-pd.Timedelta(days=m.days[m.t0].weekday())+pd.Timedelta(weeks=week)
    keep = (m.days<monday) | (m.days>=monday+pd.Timedelta(days=7))
    z = SimpleNamespace(**vars(m))
    z.days,z.b,z.tw = m.days[keep],m.b[keep],m.tw[keep]
    for k in ("member","y","y3","high","flow"):
        setattr(z,k,getattr(m,k)[keep])
    z.above,z.bear,_ = b43.regime(z.b,z.tw,z.member)
    z.arrays,z.close = b43.g.market_arrays(z.b),z.b.c.ffill().to_numpy()
    has = z.b.c.notna().to_numpy()
    z.last = len(z.days)-1-has[::-1].argmax(axis=0)
    return z,monday


def slowly(m, z, on, count, slots, hold, keep=None):
    """The way of the earlier rounds: first the path of every possible trade, then the books."""
    rows = [(int(z.t[k]),int(j),k) for k in range(len(z.t)) if n.allowed(z,k,on) for j in np.flatnonzero(n.chosen(z,k,on))]
    x = pd.DataFrame(rows,columns=["i","j","k"])
    x["stock"] = m.ids[x.j]
    trail = bool(on & n.bits("trail"))
    base = b43.r12.as_base(x[["i","j","stock"]],m.days,dict(zip(m.ids,m.names)))
    t,paths = b43.r11.build_paths(base,m.arrays,m.close,bear_exit=m.bear if on & n.bits("weak") else None,horizon=None if trail else hold,gain=None,loss=.20 if trail else None,trail=.15 if trail else None)
    t,paths = b43.close_out(m,t.assign(origin=m.origin[x.j]),paths)
    rank = np.column_stack([numbers(z,k,[j],count)[:,0]+(2*z.tier[k,j] if on & n.bits("order") else 0) for k,j in zip(x.k,x.j)])
    held = np.ones(len(t),bool) if keep is None else np.column_stack([keep[k][:,np.flatnonzero(np.flatnonzero(n.chosen(z,k,on))==j)[0]] for k,j in zip(x.k,x.j)])
    return book(t,paths,rank,m.t0,len(m.days),slots,held),t


class TestDesign(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((n.OUT/"design.md").read_bytes()).hexdigest(),"80bbfd18857263cf348dfe95f618f5967f2aab65335a75a10e5fae0106afde14")
        self.assertEqual(hashlib.sha256((n.OUT/"addendum.md").read_bytes()).hexdigest(),"824f11c71c82fb204902525e58d55c859217cee2fd02c9c090b70b2170de6f6f")

    def test_the_numbers_of_the_design(self):
        text = (n.OUT/"design.md").read_text(encoding="utf-8")
        for part in ("128 種組合","各 300 個帳戶","99% 範圍","64 種情境至少 75% 變好","抱滿 40 個交易日就賣","都至少淺 1 點","1,000 個帳戶","不足 3 檔符合","做 200 次"):
            self.assertIn(part,text)
        self.assertEqual((2**len(n.RULES),n.N,n.LEVEL,n.SHARE,n.HOLD,n.SHALLOW,n.MANY,n.FEWEST,n.SETS,n.SLOTS),(128,300,.01,75,40,1.,1000,3,200,10))
        self.assertEqual((n.LOSS,n.TRAIL,round(n.BUY-1,6),round(1-n.SELL,6),n.COST),(.20,.15,.001,.001,.006))
        self.assertEqual({k:bin(v).count("1") for k,v in n.NAMED.items()},dict(none=0,pick=4,time=3,all=7))


class TestSwitches(unittest.TestCase):
    def test_breakouts_as_in_round_20(self):
        m,z = market(),small()
        x = r20.signals(m.b,m.tw,m.t0)
        x = x[m.arrays[3][x.i+1,x.j] & m.member[x.i,x.j]]
        want = set(zip(x.i,x.j))
        got = {(int(z.t[k]),int(j)) for k in range(len(z.t)) if m.above[z.t[k]] for j in np.flatnonzero(z.breakout[k])}
        self.assertGreater(len(want),40)
        self.assertEqual(got,want)

    def test_quality_as_in_round_19(self):
        m,z = market(),small()
        x = r20.signals(m.b,m.tw,m.t0)
        x = x[m.arrays[3][x.i+1,x.j] & m.member[x.i,x.j]].reset_index(drop=True)
        o,_,low,*_ = m.arrays
        ratio = (m.b.vol/m.b.vol.shift().rolling(20).mean()).to_numpy()
        want = r19.pre_quality(o,low,m.b.c.to_numpy(),m.b.vol.to_numpy(),ratio,m.tw.to_numpy(),x,r19.attack_bars(m.b,"all",x))["q_score"]
        where = {int(i):k for k,i in enumerate(z.t)}
        self.assertEqual([bool(z.pattern[where[i],j]) for i,j in zip(x.i,x.j)],[bool(v>=2) for v in want])
        self.assertTrue(0<np.mean(want>=2)<1)

    def test_quality_of_any_stock_against_a_plain_calculation(self):
        m,z = market(),small()
        o,h,low,c,vol = (m.b[k].to_numpy() for k in ("o","h","l","c","vol"))
        opening = np.array([m.b.o.loc[d-pd.Timedelta(days=3):d].bfill().iloc[0].to_numpy() for d in m.days[z.t]])
        got = n.quality(m,z.t,opening)
        rng = np.random.default_rng(0)
        seen = set()
        for k,j in zip(rng.integers(0,len(z.t),300),rng.integers(0,40,300)):
            if not z.pool[k,j]:
                continue
            i = z.t[k]
            w = [d for d in range(i-3,i+1) if m.days[d].weekday()<=3 and m.days[d]>m.days[i]-pd.Timedelta(days=4)]
            top,bottom = np.nanmax(h[w,j]),np.nanmin(low[w,j])
            usual = vol[i-20:i,j].mean()
            a = top>bottom and c[i,j]-bottom>=.75*(top-bottom)-1e-9 and c[i,j]>=1.04*opening[k,j]-1e-9 and vol[i,j]/usual>=1.2
            up = [vol[d,j] for d in range(i-9,i+1) if c[d,j]>c[d-1,j]]
            down = [vol[d,j] for d in range(i-9,i+1) if c[d,j]<c[d-1,j]]
            v = np.isfinite(c[i-10:i+1,j]).all() and bool(up) and (not down or np.mean(up)>=1.2*np.mean(down)-1e-6)
            s = all(o[d,j]-c[d,j]<.03*c[d-1,j] for d in range(i-5,i)) and min(low[i-3:i,j])>=min(low[i-5:i-3,j])
            weak = [d for d in range(i-19,i+1) if m.tw.iloc[d]<m.tw.iloc[d-1]]
            r = np.mean([c[d,j]/c[d-1,j]-1 for d in weak])>np.mean([m.tw.iloc[d]/m.tw.iloc[d-1]-1 for d in weak])
            self.assertEqual(got[k,j],int(a)+int(v)+int(s)+int(r),(k,j))
            seen.add(int(got[k,j]))
        self.assertLessEqual({1,2,3},seen)

    def test_traits_exactly_at_their_limits(self):
        """One stock with ten days up that meets every limit exactly; then one number at a time goes past its limit."""
        days,i = pd.bdate_range(end="2020-03-05",periods=40),39              # a Thursday

        def score(*changes, falls=range(1,40,2)):
            c = 100+.01*np.arange(40.)
            c[i] = 104                                                      # four percent above the opening of 100
            x = dict(c=c,o=c.copy(),h=c+.05,l=c-.05,vol=np.full(40,100.))
            x["h"][i],x["l"][34],x["l"][36],x["vol"][i] = 106,98,98,120     # three quarters up the week's range; lows no deeper than before; 1.2 times the usual volume
            for k,d,v in changes:
                x[k][d] = v
            tw = np.cumprod([1-.002*(d in falls)+.001*(d not in falls) for d in range(40)])
            frame = pd.concat({k:pd.DataFrame(v[:,None],days,["1101"]) for k,v in x.items()},axis=1)
            return int(n.quality(SimpleNamespace(b=frame,days=days,tw=pd.Series(tw,days)),np.array([i]),np.full((1,1),100.))[0,0])

        self.assertEqual(score(),4)
        self.assertEqual([score(("h",i,106.01)),score(("c",i,103.99)),score(("vol",i,119.9))],[3,3,3])
        self.assertEqual(score(("l",36,97.99)),3)                           # a lower low within the last three days
        self.assertEqual([score(("o",37,100.37+q*100.36)) for q in (.0299,.03)],[4,3])     # a black bar of three percent
        down = ("c",35,100.33)                                              # one day down: the volume of the days up has to be 1.2 times as big
        self.assertEqual([score(down,("vol",35,v)) for v in (85,86)],[4,3])
        self.assertEqual([score(("c",35,100.34*(1-q)),("vol",35,85),falls=[35]) for q in (.0019,.0021)],[4,3])   # weaker than the TAIEX on its days down

    def test_who_is_in_the_pool(self):
        m,z = market(),small()
        self.assertFalse(z.pool[:,7].any())                                  # too little turnover
        self.assertFalse(z.pool[z.t<200,9].any())                            # not an electronics stock then
        self.assertTrue(z.pool[z.t>=200,9].any())
        self.assertFalse(z.pool[z.t>=250,3].any())
        for k,i in enumerate(z.t):
            on = np.flatnonzero(z.pool[k])
            self.assertTrue(m.arrays[3][i+1,on].all() and np.isfinite(m.b.c.to_numpy()[i-49:i+1,on]).all())
            self.assertEqual(m.days[i].weekday(),3)
        for r in n.RULES[:3]:
            self.assertFalse((getattr(z,r) & ~z.pool).any())
            self.assertTrue(getattr(z,r).any())

    def test_revenue_and_layers(self):
        m,z = market(),small()
        k,i = 20,z.t[20]
        np.testing.assert_array_equal(z.revenue[k],z.pool[k] & (m.y[i]>0) & (m.y3[i]>=20))
        want = [(2 if m.high[i,j] else 1) if (m.flow[[i-1,i-2,i-3],j]>0).all() else 0 for j in range(40)]
        self.assertEqual(z.tier[k].tolist(),want)

    def test_nothing_after_the_evening_is_used(self):
        m = market()
        z,cut = small(),200
        later = SimpleNamespace(**vars(m)|dict(b=m.b.copy(),flow=m.flow.copy()))
        later.b.iloc[cut+2:] *= np.random.default_rng(1).uniform(.7,1.4,(len(m.days)-cut-2,m.b.shape[1]))
        later.flow[cut+1:] *= -1
        got = SimpleNamespace(**n.switches(later))
        before = z.t<=cut
        for key in ("pool","breakout","revenue","pattern","tier"):
            np.testing.assert_array_equal(getattr(got,key)[before],getattr(z,key)[before],err_msg=key)


class TestAccounts(unittest.TestCase):
    def test_all_128_combinations_against_the_earlier_programs(self):
        m,z = market(),small()
        spread = []
        for on in range(128):
            slots,hold = (3,10) if on%2 else (10,40)
            equity,bought = n.accounts(z,on,3,slots,hold,numbers=numbers)
            (want,taken,*_),t = slowly(m,z,on,3,slots,hold)
            np.testing.assert_allclose(equity,want,atol=1e-9,err_msg=str(on))
            np.testing.assert_array_equal(bought.sum(axis=1),taken.sum(axis=1))
            entry = np.array([np.bincount(t.entry[w],minlength=len(m.days)) for w in taken])
            np.testing.assert_array_equal(bought,entry)
            spread.append(taken.sum())
        self.assertGreater(min(spread),0)
        self.assertGreater(len(set(spread)),40)                           # the combinations really differ

    def test_stops_locked_days_and_companies_that_leave(self):
        """The same comparison where the stop, a gap through it, a locked sale and a last day of trading really happen."""
        m,z = market(wild=True),small(wild=True)
        self.assertEqual(sorted(set(z.final))[1:],sorted({249,*m.last[10:22]}))
        for on in range(128):
            slots,hold = (3,10) if on%2 else (10,40)
            equity,bought = n.accounts(z,on,6,slots,hold,numbers=numbers)
            (want,taken,*_),_ = slowly(m,z,on,6,slots,hold)
            np.testing.assert_allclose(equity,want,atol=1e-9,err_msg=str(on))
            np.testing.assert_array_equal(bought.sum(axis=1),taken.sum(axis=1))

    def test_random_part_of_the_candidates(self):
        m,z = market(),small()
        on = n.ALL ^ n.bits("revenue")
        keep,sizes = {},[]
        for k in range(len(z.t)):
            j = np.flatnonzero(n.chosen(z,k,on))
            if len(j) and n.allowed(z,k,on):
                keep[k] = n.drawn(z,k,(4,len(j)))
                sizes.append((int(n.chosen(z,k,n.ALL).sum()),len(j)))
                self.assertEqual(set(keep[k].sum(axis=1)),{sizes[-1][0]})
        self.assertTrue(any(0<a<b for a,b in sizes) and any(a==0 for a,_ in sizes))
        equity,_ = n.accounts(z,on,4,3,40,thin=True,numbers=numbers)
        (want,*_),_ = slowly(m,z,on,4,3,40,keep)
        np.testing.assert_allclose(equity,want,atol=1e-9)

    def test_every_candidate_is_drawn_about_as_often(self):
        z = small()
        k = next(k for k in range(len(z.t)) if 1<n.chosen(z,k,n.ALL).sum()<n.chosen(z,k,n.bits("pattern")).sum()-3)
        size = int(n.chosen(z,k,n.bits("pattern")).sum())
        share = n.drawn(z,k,(20000,size)).mean(axis=0)
        np.testing.assert_allclose(share,n.chosen(z,k,n.ALL).sum()/size,atol=.015)

    def test_when_buying_is_allowed(self):
        z = SimpleNamespace(t=np.arange(4),above=np.array([True,False,False,True]),bear=np.array([False,False,True,False]))
        buy = lambda *on: [n.allowed(z,k,n.bits(*on)) for k in range(4)]
        self.assertEqual(buy("above"),[True,False,False,True])
        self.assertEqual(buy("above","weak"),[True,False,False,True])
        self.assertEqual(buy("weak"),[True,True,False,True])
        self.assertEqual(buy(),[True]*4)

    def test_numbers_drawn_as_in_round_43(self):
        z = small()
        j = np.array([2,11])
        t = pd.DataFrame(dict(stock=z.ids[j],day=z.days[z.t[5]]))
        np.testing.assert_array_equal(n.luck(z,5,j,50),b43.luck(t,50))


class TestMeasures(unittest.TestCase):
    def test_return_and_fall_as_before(self):
        m = SimpleNamespace(key="2017-26",days=pd.bdate_range("2016-06-01",periods=2500))
        path = np.exp(np.cumsum(np.random.default_rng(1).normal(.0004,.01,(3,2500)),axis=1))
        path = np.vstack([path,.999**np.arange(2500)])                      # the last one falls from the first day on
        d = n.measure(m,path,np.ones((4,2500),int))
        self.assertEqual(len(d),12)
        for (name,a,z) in b43.spans_of("2017-26"):
            for s in range(4):
                want,got = b43.pf.seg_metrics(path[s],m.days,a,z),d[(d.segment==name) & (d.seed==s)].iloc[0]
                self.assertAlmostEqual(got.cagr,want["cagr"])
                self.assertAlmostEqual(got.mdd,want["mdd"])
                self.assertEqual(got.entries,((m.days>=a) & (m.days<z)).sum())

    def test_quarters_add_up(self):
        z = small()
        equity,_ = n.accounts(z,n.NAMED["none"],5,numbers=numbers)
        q = n.quarters(z,equity)
        self.assertAlmostEqual(q.sum(),np.log(equity[:,-1]).mean())
        self.assertEqual(q.index[0],f"{z.days[z.t0].year}Q{z.days[z.t0].quarter}")
        end = np.flatnonzero((z.days.year==2017) & (z.days.quarter==2))
        self.assertAlmostEqual(q["2017Q2"],(np.log(equity[:,end[-1]])-np.log(equity[:,end[0]-1])).mean())

    def test_shares_over_all_orders(self):
        v = np.random.default_rng(3).normal(size=(128,2))
        got = n.shares(v)
        np.testing.assert_allclose(got.sum(axis=0),v[127]-v[0])
        want = np.zeros((7,2))
        for order in itertools.permutations(range(7)):
            s = 0
            for k in order:
                want[k] += v[s|1<<k]-v[s]
                s |= 1<<k
        np.testing.assert_allclose(got,want/5040)

    def test_a_rule_without_effect_gets_nothing(self):
        v = np.array([3.*(s&1)+2*(s>>2&1)*(s&1) for s in range(128)])
        got = n.shares(v)
        np.testing.assert_allclose(got,[4,0,1,0,0,0,0],atol=1e-12)
        c = n.contexts(v)
        self.assertEqual(c.shape,(7,64))
        self.assertEqual([(x>0).sum() for x in c],[64,0,32,0,0,0,0])

    def test_points_add_up_too(self):
        log = np.array([.1,-.02,.05])
        self.assertAlmostEqual(sum(n.points(x,.20,.07) for x in log),100*(np.exp(.20)-np.exp(.07)))
        self.assertAlmostEqual(n.points(.01,.1,.1),100*.01*np.exp(.1))

    def test_periods(self):
        self.assertEqual(n.span_of(["2016Q4","2017Q1","2023Q4","2024Q1"]).tolist(),["2012-16","2017-23","2017-23","2024-26"])


class TestStocks(unittest.TestCase):
    def test_return_by_hand(self):
        z = SimpleNamespace(**vars(small()))
        a = n.afterwards(z,40)
        k,j = 10,12
        i = z.t[k]
        out = next(d for d in range(i+41,len(z.days)) if z.sell[d,j])
        self.assertAlmostEqual(a[k,j],100*(z.o[out,j]/z.o[i+1,j]-1))
        self.assertTrue(np.isnan(a[z.t+41>=len(z.days)]).all())
        k = np.flatnonzero((z.t<250) & (z.t+41>=250))[0]                    # no trade any more on the day of the sale: the last close
        self.assertAlmostEqual(a[k,3],100*(z.close[-1,3]/z.o[z.t[k]+1,3]-1))

    def test_planted_effects_are_found(self):
        rng = np.random.default_rng(5)
        x = np.column_stack([rng.random((4000,3))<.3,rng.integers(0,3,4000)]).astype(float)
        got = n.coefficients(x,5+x@[2.,0,-1,.5]+rng.normal(0,1,4000))
        np.testing.assert_allclose(got,[2,0,-1,.5],atol=.12)

    def test_too_few_stocks_with_a_trait(self):
        rng = np.random.default_rng(6)
        x = np.zeros((50,4))
        x[:2,0],x[:47,1],x[:48,2],x[:10,3] = 1,1,1,2
        got = n.coefficients(x,rng.normal(size=50))
        self.assertEqual(np.isnan(got).tolist(),[True,False,True,False])

    def test_every_evening_by_hand(self):
        z = small()
        d,split = n.evenings(z),n.evenings(z,split=True)
        r,found = n.afterwards(z,40),[]
        for row,two in zip(d.itertuples(),split.itertuples()):
            k = next(k for k in range(len(z.t)) if z.days[z.t[k]+1]==row.day)
            self.assertTrue(z.above[z.t[k]])
            j = np.flatnonzero(z.pool[k])
            y = r[k,j]
            self.assertEqual((row.stocks,two.day),(len(j),row.day))
            self.assertAlmostEqual(row.market,y.mean())
            three = z.breakout[k,j] & z.revenue[k,j] & z.pattern[k,j]
            found.append(bool(three.any()))
            if three.any():
                self.assertAlmostEqual(row.together,y[three].mean()-y.mean())
            else:
                self.assertTrue(np.isnan(row.together))
            x = [z.breakout[k,j],z.revenue[k,j],z.pattern[k,j]]
            np.testing.assert_allclose([getattr(row,q) for q in n.PICK],n.coefficients(np.column_stack([*x,z.tier[k,j]]).astype(float),y))
            np.testing.assert_allclose([two.foreign,two.high],n.coefficients(np.column_stack([*x,z.foreign[k,j],z.high[k,j]]).astype(float),y)[3:])
        self.assertEqual(set(found),{True,False})
        other = n.evenings(z,above=False)
        self.assertEqual(len(set(d.day) & set(other.day)),0)
        self.assertEqual(len(d)+len(other),(z.t+41<len(z.days)).sum())
        self.assertEqual(split.columns.tolist()[2:7],["breakout","revenue","pattern","foreign","high"])

    def test_random_marks_keep_the_count(self):
        z = small()
        rng = np.random.default_rng(1)
        moved = 0
        for k in range(len(z.t)):
            j,x = n.traits(z,k)
            _,y = n.traits(z,k,fake=rng)
            self.assertEqual(x[:,1].sum(),y[:,1].sum())
            np.testing.assert_array_equal(x[:,[0,2,3]],y[:,[0,2,3]])
            moved += (x[:,1]!=y[:,1]).any()
        self.assertGreater(moved,20)

    def test_mean_and_range(self):
        day = pd.date_range("2014-01-02","2025-06-30",freq="7D")
        rng = np.random.default_rng(2)
        d = pd.DataFrame(dict(day=day,stocks=9,breakout=rng.normal(1,3,len(day)),market=0.))
        d.loc[::5,"breakout"] = np.nan
        t = n.lines(d,what="x").set_index("period")
        g = d.dropna()
        want = r41.interval(g.breakout,g.day,.01)
        self.assertEqual(t.index.tolist(),["全部","2012-16","2017-23","2024-26"])
        np.testing.assert_allclose(t.loc["全部",["value","low","high"]].to_numpy(float),[want["gap"],want["low"],want["high"]])
        self.assertAlmostEqual(t.value["2017-23"],g.breakout[(g.day>="2017-01-01") & (g.day<"2024-01-01")].mean())


class TestHoliday(unittest.TestCase):
    """A week in which the exchange never opens must not stop all breakouts for the next 12 weeks."""

    def levels(self, b, day, closed, weeks=12):
        """The level of a Thursday by plain counting."""
        monday = day-pd.Timedelta(days=3)
        out,k = [],0
        while len(out)<weeks:
            k += 1
            part = b.h[(b.index>=monday-pd.Timedelta(weeks=k)) & (b.index<monday-pd.Timedelta(weeks=k-1))]
            if monday-pd.Timedelta(weeks=k)<b.index[0]-pd.Timedelta(days=6):
                return np.full(b.h.shape[1],np.nan)
            if len(part):
                out.append(part.max().to_numpy())
            elif closed=="blank":
                return np.full(b.h.shape[1],np.nan)
            elif closed=="calendar":
                weeks -= 1
        return np.max(out,axis=0)

    def test_three_ways_to_count_twelve_weeks(self):
        z,monday = after_a_holiday()
        b = z.b.copy()
        own = (b.index>=monday-pd.Timedelta(weeks=25)) & (b.index<monday-pd.Timedelta(weeks=24))
        b.loc[own,("h","1111")] = np.nan                                    # one stock does not trade for a week of its own
        found = {}
        for closed in n.TAILS.values():
            level = n.ceiling(b,closed=closed)
            for day in z.days[(z.days.weekday==3) & (z.days>=z.days[100])]:
                np.testing.assert_allclose(level.loc[day+pd.Timedelta(days=3)],self.levels(b,day,closed),err_msg=f"{closed} {day}")
                found.setdefault(closed,[]).append(np.isfinite(level.loc[day+pd.Timedelta(days=3)].to_numpy()))
        nobody = {k:sum(not v.any() for v in found[k]) for k in found}
        self.assertEqual(nobody,dict(blank=12,skip=0,calendar=0))
        at = z.ids.get_loc("1111")
        self.assertEqual([sum(not v[at] for v in found[k]) for k in ("skip","calendar")],[12,12])   # the stock's own week still counts as missing
        self.assertEqual(sum(not v[0] for v in found["skip"]),0)

    def test_only_the_twelve_weeks_after_it_change(self):
        z,monday = after_a_holiday()
        old,new = SimpleNamespace(**n.switches(z,"blank")),SimpleNamespace(**n.switches(z))
        gone = ~old.pool.any(axis=1)
        self.assertEqual(gone.sum(),12)
        self.assertTrue((z.days[old.t[gone]]>monday).all() and (z.days[old.t[gone]]<monday+pd.Timedelta(weeks=13)).all())
        self.assertTrue(new.pool.any(axis=1).all() and new.breakout[gone].any())
        for k in ("pool","breakout","revenue","pattern","tier"):
            np.testing.assert_array_equal(getattr(old,k)[~gone],getattr(new,k)[~gone])
        plain = market()                                                    # without such a week the three ways agree
        for closed in n.TAILS.values():
            np.testing.assert_array_equal(n.switches(plain,closed)["breakout"],small().breakout)

    def test_the_caches_hold_what_their_names_say(self):
        self.assertEqual(n.TAILS,{"":"blank","_filled":"skip","_calendar":"calendar"})
        self.assertEqual({c[0] for c in n.cases("_filled")},{"2012-16_filled","2017-26_filled"})
        self.assertEqual({c[0] for c in n.cases()},set(n.KEYS))
        self.assertEqual(len(n.cases()),len(set(map(str,n.cases()))))
        self.assertEqual(sum(c[1]=="factorial" for c in n.cases()),256)

    def test_official_strategy(self):
        z = small()
        m = SimpleNamespace(**vars(z)|dict(core=np.arange(40)%2==0,seeded=np.arange(40)%4==0))
        e = n.official(m)
        for k in range(len(z.t)):
            np.testing.assert_array_equal(n.chosen(e,k,n.ALL),z.breakout[k] & z.revenue[k] & m.core)
            self.assertEqual(e.tier[k].tolist(),[int(j%4==0) for j in range(40)])
        self.assertIs(m.pattern,z.pattern)                                   # the market itself stays as it was
        _,bought = n.accounts(e,n.ALL,3,3,numbers=numbers)
        self.assertGreater(bought.sum(),0)

    def test_results_of_the_purchases(self):
        import research_lin_round52_audit as audit
        m,z = market(),small()
        t = n.purchases(m,z)
        want = [(z.days[z.t[k]],z.ids[j],k,j) for k in range(len(z.t)) if z.above[z.t[k]] for j in np.flatnonzero(z.breakout[k] & z.revenue[k] & z.pattern[k])]
        self.assertEqual(list(zip(t.day,t.stock)),[w[:2] for w in want])
        self.assertGreater(len(t),10)
        plain = SimpleNamespace(days=m.days,o=z.o,l=z.low,last=z.close,sell=z.sell,weak=z.bear,stop=z.final)
        np.testing.assert_allclose(t.ret,[100*(audit.trade(plain,int(z.t[k]),int(j),True,True)[0][-1]-1) for *_,k,j in want])

    def test_year_by_year(self):
        t = pd.DataFrame(dict(day=pd.to_datetime(["2016-03-03","2016-03-10","2016-06-02","2017-06-01"]),stock="1",ret=[4.,-2,3,5],missed=[True,True,False,False]))
        tables = {"quarters":pd.DataFrame({"127":[.1,.2,.3]},index=["2016Q3","2016Q4","2017Q1"]),"quarters_filled":pd.DataFrame({"127":[.1,.1,.4]},index=["2016Q3","2016Q4","2017Q1"])}
        with mock.patch.object(n,"read",lambda name,**q: tables[name]):
            y = n.hole_years(t).set_index("year")
        self.assertEqual(y.missed.tolist(),[2,0])
        self.assertEqual(y.others.tolist(),[1,1])
        self.assertEqual((y.missed_mean[2016],y.others_mean[2016],y.others_mean[2017]),(1,3,5))
        self.assertTrue(np.isnan(y.missed_mean[2017]))
        np.testing.assert_allclose(y[["before","after"]],100*(np.exp([[.3,.2],[.3,.4]])-1))


class TestLater(unittest.TestCase):
    """Looks added after the results; they never enter a label."""

    def test_year_by_year_shares(self):
        q = pd.DataFrame(np.random.default_rng(1).normal(size=(8,128)),index=[f"{y}Q{k}" for y in (2016,2017) for k in (1,2,3,4)],columns=range(128))
        y = n.by_year(q)
        self.assertEqual((y.index.tolist(),y.columns.tolist()),([2016,2017],list(n.RULES)))
        np.testing.assert_allclose(y.loc[2017],100*n.shares(q.iloc[4:].sum().to_numpy()))

    def test_timing_with_and_without_choice(self):
        index = ["2016Q4","2017Q1","2023Q4","2024Q1"]
        above,trail = n.bits("above"),n.bits("trail")
        q = pd.DataFrame({s:[.01*bool(s&above)*(s&15==15)+k*.02*bool(s&trail)*(s&15==0) for k in range(4)] for s in range(128)},index=index)
        t = n.with_choice(q).set_index(["key","choice"])
        self.assertEqual(set(t.settings),{4})
        np.testing.assert_allclose(t.loc[("above","on"),["whole",*n.SPANS]].to_numpy(float),[4,4,4,4])
        np.testing.assert_allclose(t.loc[("above","off"),["whole",*n.SPANS]].to_numpy(float),0,atol=1e-9)
        np.testing.assert_allclose(t.loc[("trail","off"),["whole",*n.SPANS]].to_numpy(float),[12,0,12,24],atol=1e-9)
        np.testing.assert_allclose(t.loc[("weak","on"),["whole",*n.SPANS]].to_numpy(float),0,atol=1e-9)

    def test_other_definitions(self):
        m,z = market(),small()
        w = n.other_ways(m,z)
        np.testing.assert_array_equal(w["breakout",12],z.breakout)
        np.testing.assert_array_equal(w["revenue",20],z.revenue)
        full = np.isfinite(n.ceiling(m.b,26).reindex(m.days[z.t]+pd.Timedelta(days=3)).to_numpy())
        self.assertFalse((w["breakout",12] & ~w["breakout",4]).any())
        self.assertFalse((w["breakout",26] & ~w["breakout",12] & full).any())
        self.assertGreater(w["breakout",4].sum(),w["breakout",12].sum())
        self.assertFalse((w["revenue",50] & ~w["revenue",30]).any())
        self.assertTrue((m.y3[z.t][w["revenue",0]]>=0).all() and (m.y[z.t][w["revenue",0]]>0).all())

    def test_every_evening_by_hand(self):
        m,z = market(),small()
        ways = n.other_ways(m,z)
        d = n.looks(z,ways)
        r,x3,seen = n.afterwards(z,40),z.breakout & z.revenue & z.pattern,[]
        for _,got in d.iterrows():
            k = next(k for k in range(len(z.t)) if z.days[z.t[k]+1]==got.day)
            j = np.flatnonzero(z.pool[k])
            v,three = r[k,j],x3[k,j]
            place = np.array([100*np.mean(np.delete(v,a)<v[a]) for a in range(len(v))])
            if three.any():
                self.assertAlmostEqual(got.together_rank,place[three].mean()-50)
                self.assertAlmostEqual(got.together_capped,np.minimum(v,30)[three].mean()-np.minimum(v,30).mean())
                self.assertAlmostEqual(got.together_above,100*np.mean(v[three]>np.median(v)))
                want = [100*np.mean(q) for q in (v[three]>30,v>30,v[three]<-15,v<-15)]
                np.testing.assert_allclose(got[["together_big","pool_big","together_bad","pool_bad"]].to_numpy(float),want)
                seen.append(want)
            else:
                self.assertTrue(got[[c for c in d if c.startswith(("together","pool"))]].isna().all())
            x = np.column_stack([z.breakout[k,j],z.revenue[k,j],z.pattern[k,j],z.tier[k,j]]).astype(float)
            np.testing.assert_allclose(got[["rank_"+a for a in n.PICK]].to_numpy(float),n.coefficients(x,place))
            np.testing.assert_allclose(got[["capped_"+a for a in n.PICK]].to_numpy(float),n.coefficients(x,np.minimum(v,30)))
            y = x.copy()
            y[:,1] = ways["revenue",50][k,j]
            np.testing.assert_allclose(got.revenue_50,n.coefficients(y,v)[1])
            y = x.copy()
            y[:,0] = ways["breakout",4][k,j]
            np.testing.assert_allclose(got.breakout_4,n.coefficients(y,v)[0])
        self.assertTrue(all(len({w[a]==w[b] for w in seen})==2 for a,b in ((0,1),(2,3))))       # winners and pool do differ
        self.assertAlmostEqual(d.breakout_12.mean(),n.evenings(z).breakout.mean())
        self.assertEqual(len(d),len(n.evenings(z)))

    def test_counts(self):
        z = small()
        c = n.counted(z)
        up = [k for k in range(len(z.t)) if z.above[z.t[k]]]
        three = [int((z.breakout[k] & z.revenue[k] & z.pattern[k]).sum()) for k in up]
        self.assertEqual((c["evenings"],c["above"],c["none"],c["empty"],c["empty_above"]),(len(z.t),len(up),three.count(0),0,0))
        self.assertAlmostEqual(c["three"],np.mean(three))
        self.assertAlmostEqual(c["breakout"],100*z.breakout.sum()/z.pool.sum())
        self.assertAlmostEqual(c["pool"],z.pool.sum()/len(z.t))


class TestVerdict(unittest.TestCase):
    def test_labels(self):
        self.assertEqual(n.label((1,1,1),75,.1),"站得住")
        self.assertEqual(n.label((1,1,1),75,-.1,.1),"站得住")
        self.assertEqual(n.label((1,1,1),75,-.1,-.1),"可能有用")
        self.assertEqual(n.label((1,1,1),75,-.1),"可能有用")
        self.assertEqual(n.label((1,1,1),74,.1),"看不出來")
        self.assertEqual(n.label((1,-.1,1),90,.1,.1),"看不出來")
        self.assertEqual(n.label((-1,-1,-1),25,-9),"幫倒忙")
        self.assertEqual(n.label((-1,-1,-1),26,-9),"看不出來")
        self.assertEqual(n.label((-1,-1,1),0,-9),"看不出來")

    def table(self):
        """Quarters in which the first rule adds four percent, the second one takes one, the last adds only in the last period."""
        q = [f"{y}Q{k}" for y in range(2012,2027) for k in (1,2,3,4)]
        rng = np.random.default_rng(1)
        noise = rng.normal(0,.01,60)
        late = np.array([int(v[:4])>=2024 for v in q])
        return pd.DataFrame({s:.02+noise+.04*(s&1)-.01*(s>>1&1)+(.03*late-.001)*(s>>6&1)+(.0005+noise/3)*(s>>5&1) for s in range(128)},index=q)

    def test_one_line_per_rule(self):
        t = self.table()
        fall = pd.DataFrame({s:[-40.+3*(k>>5&1)+.5*(k&1) for k in range(128)] for s in ("2012-16","2017-26")})
        single = pd.DataFrame(dict(value=[1.,2,3,4],low=[-1.,-1,.5,-1],high=[3.,5,6,7]),index=list(n.PICK))
        v = n.verdict(t,fall,single).set_index("key")
        self.assertEqual(v.index.tolist(),list(n.RULES))
        self.assertEqual(v.verdict[["breakout","revenue","pattern","trail"]].tolist(),["站得住","幫倒忙","看不出來","看不出來"])
        wave = np.tile([.03,-.025],30)                                      # up and down by turns: a small gain in every period, a range that includes zero
        u = n.verdict(pd.DataFrame({s:t[s]+wave*(s>>4&1) for s in t},index=t.index),fall,single).set_index("key")
        self.assertTrue((u.loc["above",["gain_"+p for p in n.SPANS]]>0).all() and u.low["above"]<0 and u.contexts["above"]==100)
        self.assertEqual(u.verdict["above"],"可能有用")
        self.assertEqual(v.calmer.tolist(),[k=="weak" for k in n.RULES])
        whole = 100*(np.exp(4*t[127].mean())-np.exp(4*t[0].mean()))
        self.assertAlmostEqual(v.gain.sum(),whole)
        self.assertAlmostEqual(v["gain_2024-26"].sum(),100*(np.exp(4*t[127][48:].mean())-np.exp(4*t[0][48:].mean())))
        self.assertAlmostEqual(v["fall_2017-26"]["weak"],3)
        self.assertEqual((v.contexts["breakout"],v.contexts["revenue"]),(100,0))
        self.assertTrue(np.isnan(v.stock["trail"]) and v.stock["pattern"]==3)
        a = r41.interval(t[1]-t[0],pd.PeriodIndex(t.index,freq="Q").to_timestamp(),.01)
        self.assertAlmostEqual(v.low["breakout"]/v.gain["breakout"],a["low"]/a["gap"])

    def test_the_short_version(self):
        v = pd.DataFrame(dict(key=n.RULES,verdict=["站得住","看不出來","可能有用","幫倒忙","看不出來","看不出來","幫倒忙"],calmer=[False,False,False,False,False,True,False]))
        self.assertEqual(n.short_version(v),n.bits("breakout","pattern","weak"))
        t = pd.DataFrame(dict(segment=["2012-16","2017-23","2024-26","2017-26"],change=[-1.,3,0,0],deeper=[-1.,-9,-9,-1.]))
        self.assertTrue(n.simpler(t))
        for i,c in ((0,"change"),(1,"change"),(2,"change"),(0,"deeper"),(3,"deeper")):
            bad = t.copy()
            bad.loc[i,c] = -1.01
            self.assertFalse(n.simpler(bad),(i,c))

    def test_change_of_the_same_account(self):
        base = pd.DataFrame(dict(segment="2012-16",seed=[0,1,2],cagr=[1.,2,3],mdd=[-9.,-8,-7],entries=5))
        d = base.assign(cagr=[1.,7,3.5],mdd=[-9.,-10,-9],entries=7).iloc[[2,0,1]]
        r = n.paired(d,base).iloc[0]
        self.assertEqual((r.cagr,r.mdd,r.entries,r.change,r.deeper),(3.5,-9,7,.5,-2))
        self.assertAlmostEqual(r.better,200/3)                              # the first account is unchanged and does not count as better


class TestReport(unittest.TestCase):
    def text(self, kind=".md"):
        return h.REPORT.with_suffix(kind).read_text(encoding="utf8")

    def test_matches_the_saved_results(self):
        """The report is what the saved results give; its own checks run on the way."""
        with tempfile.TemporaryDirectory() as folder:
            h.render(Path(folder)/"again")
            for kind in (".md",".html"):
                self.assertEqual((Path(folder)/("again"+kind)).read_text(encoding="utf8"),self.text(kind))

    def test_older_reports_say_what_is_quoted(self):
        self.assertLessEqual(set(h.ROUNDS),set(h.PROOF))
        for k,words in h.PROOF.items():
            report = (h.REPORT.parent/h.name(k)).read_text(encoding="utf8")
            for w in words:
                self.assertIn(w,report,k)

    def test_every_round_and_topic_is_there(self):
        md,html = self.text(),self.text(".html")
        self.assertEqual(sorted(h.ROUNDS),list(range(33,52)))
        for k,(question,answer) in h.ROUNDS.items():
            self.assertIn(f"| [第 {k} 輪]({h.name(k)}) | {question} | {answer} |",md)
        self.assertEqual((html.count('<div class="card">'),html.count("<section")),(15,0))     # the shared style hides sections
        self.assertEqual([html.count(f'<em class="{c}">{t}</em>') for c,t in (("yes",h.YES),("half",h.HALF),("no",h.NO))],[5,1,9])
        self.assertEqual(html.count("<dt>檢驗</dt>"),15)

    def test_numbers_quoted_from_older_rounds_have_a_proof(self):
        """Every number in the cards that is not from this round stands in one of the phrases looked up above."""
        v,stocks = n.read("verdict_filled").set_index("key"),n.read("stocks_filled")
        one,split = [stocks[(stocks.what==k) & (stocks.period=="全部")].set_index("key") for k in ("main","split")]
        known = " ".join(w for words in h.PROOF.values() for w in words)
        own = {"買突破":["12"],"沒跌就續抱":["15"]}                         # settings of the rules themselves
        for topic,mark,*rest in h.cards(v,one,split):
            for part in rest:
                part = re.sub(r"\]\([^)]*\)|第 \d+ 輪","",part)
                if "本輪" in part:
                    part = part.split("本輪")[-1]
                for number in re.findall(r"\d+(?:\.\d+)?",part):
                    if number not in own.get(topic,[]):
                        self.assertRegex(known,rf"(?<![\d.]){re.escape(number)}(?![\d.]*\d)",(topic,part))

    def test_marks_sit_on_the_scale(self):
        t = pd.DataFrame([dict(key=k,gain=g,low=g-2,high=g+2,verdict=w) for k,g,w in (("breakout",2.,"站得住"),("weak",-3.,"看不出來"))]).set_index("key")
        text = h.worth(t)
        self.assertEqual(re.findall(r'<em style="left:([\d.]+)%">',text),["50.0","32.1"])                    # 14 and 9 of 28 points
        self.assertIn('<s style="left:42.9%;width:calc(57.1% - 42.9%)">',text)
        self.assertEqual((text.count('class="row off"'),re.findall(r"<b>([^<]+)</b>",text)),(1,["+2.0","−3.0"]))
        self.assertIn('<u class=zero style="left:42.9%">',text)

    def test_four_accounts(self):
        a = pd.DataFrame([dict(on=n.NAMED[k],segment=n.FULL,cagr=c,mdd=m) for k,c,m in (("none",1.,-10.),("time",2.,-20.),("pick",3.,-30.),("all",7.,-40.))]).set_index(["on","segment"])
        text = h.four(a,pd.DataFrame(dict(etf=[5.],etf_mdd=[-25.]),index=[n.FULL]))
        self.assertEqual(re.findall(r"</em>([^<]+)</p>",text),["1.0%","−10.0%","2.0%","−20.0%","3.0%","−30.0%","7.0%","−40.0%","5.0%","−25.0%"])
        self.assertEqual(re.findall(r"width:([\d.]+)%",text),["1.8","12.4","3.5","24.8","5.3","37.2","12.4","49.6","8.9","31.0"])
        self.assertEqual(re.findall(r'class="pair main" title="([^：]+)',text),[h.FOUR["all"]])

    def test_links_exist(self):
        links = [q for q in re.findall(r"\]\(([^)]+)\)",self.text()) if not q.startswith("http")]
        self.assertGreater(len(links),40)
        for q in links:
            self.assertTrue((h.REPORT.parent/q).exists(),q)
        self.assertTrue(all(re.fullmatch(r"https://www\.youtube\.com/watch\?v=[\w-]{11}&t=\d+s",q) for q in re.findall(r"\]\((http[^)]+)\)",self.text())))

    def test_audit(self):
        audit = n.read("audit")
        self.assertTrue(audit.same.all())
        self.assertIn(f"另寫一套程式從股價重算，{len(audit)} 項全部相符",self.text())


if __name__=="__main__":
    unittest.main()
