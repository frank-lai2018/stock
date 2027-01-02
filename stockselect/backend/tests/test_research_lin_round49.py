import research  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
import numpy as np
import pandas as pd

import research_lin_round38 as s
import research_lin_round39 as r39
import research_lin_round49 as n
import research_lin_round49_html as h
from test_research_lin_round38 import build, fake
from test_research_lin_round39 import write_tables


def slips(m, seed=2, count=30):
    """Random purchases, each shown on the same day or up to six days later."""
    rng,rows = np.random.default_rng(seed),[]
    for t in np.sort(rng.choice(np.arange(62,len(m.days)-8),count,replace=False)):
        for sid in rng.choice(m.ids[1:],rng.integers(1,4),replace=False):
            rows.append(dict(day=m.days[t],stock=sid,name=sid,act=rng.choice(["buy","add","half"],p=[.7,.2,.1]),price=np.nan,shown=m.days[t+rng.integers(0,7)]))
    return pd.DataFrame(rows)


class Market(unittest.TestCase):
    def setUp(self):
        self.raw = fake(T=150,N=61,seed=4)
        self.m,self.f = build(*self.raw)
        self.x = n.pools(n.purchases(slips(self.m),self.m),self.m,self.f)


class TestPurchases(Market):
    def test_repeats_within_five_days_belong_to_the_first(self):
        m = self.m
        day = lambda t: m.days[t]
        a,b = m.ids[1],m.ids[2]
        rows = [(70,a,"buy"),(73,a,"add"),(75,a,"buy"),(76,a,"buy"),(70,b,"half"),(71,b,"buy"),(77,b,"add"),(90,"9999","buy")]
        x = pd.DataFrame([dict(day=day(t),stock=q,name=q,act=k,price=np.nan,shown=day(t)) for t,q,k in rows])
        x.loc[len(x)] = dict(day=day(80)+pd.Timedelta(days=1 if day(80).weekday()==4 else 5-day(80).weekday()),stock=a,name=a,act="buy",price=np.nan,shown=day(82))   # a Saturday
        got = n.purchases(x.sample(frac=1,random_state=1),m)
        self.assertEqual(list(zip(got.t,got.stock)),[(70,a),(71,b),(76,a),(77,b)])
        self.assertTrue((m.ids[got.j]==got.stock).all() and (m.days[got.t]==got.day).all())

    def test_parts_follow_the_day_shown(self):
        x = pd.DataFrame([dict(day=self.m.days[70],stock=self.m.ids[1],name="",act="buy",price=np.nan,shown=pd.Timestamp(d)) for d in ("2026-09-30",)]
                         +[dict(day=self.m.days[80],stock=self.m.ids[1],name="",act="buy",price=np.nan,shown=pd.Timestamp("2026-10-01"))])
        self.assertEqual(n.purchases(x,self.m).part.tolist(),["9 月以前","10 月以後"])


class TestMarketDays(Market):
    def test_ranks_by_hand(self):
        rng = np.random.default_rng(0)
        c = 100*np.exp(np.cumsum(rng.normal(0,.01,150)))
        index = pd.DataFrame(dict(high=c*1.01,low=c*(1-rng.uniform(0,.02,150)),close=c),index=self.m.days)
        d = n.market_days(self.x,index).set_index("day")
        self.assertEqual(list(d.index),sorted(self.x.day.unique()))
        for day,r in d.iterrows():
            i = self.m.days.get_loc(day)
            low = lambda k: index.low.iloc[k]/c[k-1]-1
            before = lambda k: c[k-1]/c[k-6]-1
            season = lambda k: c[k-1]/c[k-60:k].mean()-1
            around = [k for k in range(i-10,min(i+11,150)) if k!=i]
            self.assertEqual(r.others,len(around))
            for f,name in ((low,"low"),(lambda k: c[k]/c[k-1]-1,"close"),(before,"before5")):
                self.assertAlmostEqual(r[name],100*f(i))
                self.assertAlmostEqual(r["place_"+name],100*np.mean([f(k)<f(i) for k in around]))
            self.assertAlmostEqual(r.season,100*season(i))
            self.assertAlmostEqual(r.place_season,100*np.mean([season(k)<season(i) for k in around if k>=60]) if i-10>=60 else r.place_season)

    def test_weak_days_are_recognised(self):
        rng = np.random.default_rng(1)
        c = np.full(150,100.)
        low = c*(1-rng.uniform(0,.01,150))
        low[self.x.t.unique()] = 95
        d = n.market_days(self.x,pd.DataFrame(dict(high=c,low=low,close=c),index=self.m.days))
        a = n.market_summary(d).set_index(["key","part"])
        self.assertLess(a.loc[("low","全部"),"high"],50)
        self.assertAlmostEqual(a.loc[("close","全部"),"mean"],50)


class TestKnown(Market):
    def setUp(self):
        super().setUp()
        hold = tempfile.TemporaryDirectory()
        self.addCleanup(hold.cleanup)
        self.folder = Path(hold.name)
        write_tables(self.folder,self.raw[0],self.raw[1],self.raw[2])
        p = pd.read_csv(self.folder/"prices.csv",dtype={"stock_id":str})
        p.assign(adj_high=p.high).to_csv(self.folder/"prices.csv",index=False)
        for target,name,value in ((s,"CACHE",self.folder),(n,"CACHE",self.folder),(r39,"load_l3_themes",lambda: ({"pcb":{"1003"}},{},{}))):
            patch = mock.patch.object(target,name,value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_nothing_of_the_day_itself_is_used(self):
        t = 100
        before = n.known(self.m,self.f)
        z = {k:v.copy() for k,v in self.raw[0].items()}
        for k in z:
            z[k][t:] *= 1.3                                                # the day of the purchase and everything after it change
        for name in ("prices","inst","margin","holding"):
            q = pd.read_csv(self.folder/(name+".csv"),dtype={"stock_id":str})
            late = pd.to_datetime(q.trade_date)>=self.m.days[t]
            for c in q.columns.drop(["stock_id","trade_date"]):
                q[c] = q[c].astype(float).where(~late,q[c]*1.7)
            q.to_csv(self.folder/(name+".csv"),index=False)
        for name,col in (("revenue","available_date"),("quarter","available_date"),("etf","as_of")):
            q = pd.read_csv(self.folder/(name+".csv"),dtype={"stock_id":str})
            q[pd.to_datetime(q[col])<self.m.days[t]].to_csv(self.folder/(name+".csv"),index=False)
        m,f = build(z,*self.raw[1:])
        after = n.known(m,f)
        self.assertEqual(list(before),list(n.TRAITS))
        for k in before:
            np.testing.assert_allclose(before[k][:t+1],after[k][:t+1],err_msg=k)
        self.assertFalse(np.allclose(np.nan_to_num(before["r1"][t+1]),np.nan_to_num(after["r1"][t+1])))

    def test_added_traits_by_hand(self):
        k,c = n.known(self.m,self.f),self.m.last
        high = pd.DataFrame(self.raw[0]["high"])
        for t,j in ((90,5),(120,17),(140,33)):
            self.assertAlmostEqual(k["r1"][t,j],c[t-1,j]/c[t-2,j]-1)
            self.assertAlmostEqual(k["r5"][t,j],c[t-1,j]/c[t-6,j]-1)
            self.assertAlmostEqual(k["r20"][t,j],c[t-1,j]/c[t-21,j]-1)
            self.assertAlmostEqual(k["top60"][t,j],c[t-1,j]/high.iloc[t-60:t,j].max()-1)

    def test_chips_published_the_evening_before_are_used(self):
        k = n.known(self.m,self.f)
        table = lambda name,c: pd.read_csv(self.folder/(name+".csv"),dtype={"stock_id":str},parse_dates=["trade_date"]).pivot(
            index="trade_date",columns="stock_id",values=c).reindex(index=self.m.days,columns=self.m.ids).to_numpy()
        debt,own = table("margin","margin_balance"),table("holding","foreign_ratio")
        for got,want in ((k["margin20"][21:],debt[20:-1]/debt[:-21]-1),(k["foreign_own"][1:],own[:-1])):
            on = np.isfinite(got) & np.isfinite(want)
            self.assertGreater(on.sum(),1000)
            np.testing.assert_allclose(got[on],want[on])
        self.assertGreater(np.nanmean(own[1:]!=own[:-1]),.5)                # a table that never moved could not tell the days apart

    def test_a_planted_habit_is_found_and_noise_is_not(self):
        t = n.known(self.m,self.f)
        x = self.x.copy()
        rows = []
        for r in x.itertuples():                                           # move every purchase to a stock that rose most the day before
            pick = [r.j,*r.others]
            rows.append(max(pick,key=lambda j: np.nan_to_num(t["r1"][r.t,j],nan=-9)) if len(r.others) else r.j)
        x["j"] = rows
        x["stock"] = self.m.ids[x.j]
        x = n.pools(x.drop_duplicates(["t","j"]).reset_index(drop=True),self.m,self.f)
        d,p = n.stock_summary(x,t)
        d = d.set_index("key")
        self.assertTrue(d.loc["r1","found"] and d.loc["r1","place"]>95)
        self.assertFalse(d.loc[["price","rev_yoy","foreign5","margin20"],"found"].any())
        self.assertEqual(len(p),len(x[x["size"]>=r39.LEAST]))


class TestGates(Market):
    def test_what_counts_as_a_habit(self):
        """Ranks written by hand: every rule of the gate has one trait that fails on that rule alone."""
        x = self.x[self.x["size"]>=r39.LEAST].reset_index(drop=True)
        x = x.assign(month=[str(k%12) for k in range(len(x))])
        late,swing = (x.day>=x.day.iloc[len(x)//2]).to_numpy(),np.where(np.arange(len(x))%12%2,10.,-10.)
        flat = {k:50+swing for k in n.TRAITS}
        every = pd.DataFrame(flat | dict(r1=80+swing,r5=np.where(late,98.,48.),r20=80+swing,top60=57.5+swing,price=20+swing))
        near = pd.DataFrame(flat | dict(r1=80+swing,r5=80+swing,r20=20+swing,top60=80+swing,price=np.where(late,49.,51.)+swing))
        with mock.patch.object(n,"places",side_effect=[every,near]):
            d,_ = n.stock_summary(x,{k:np.ones(self.m.c.shape) for k in n.TRAITS})
        d = d.set_index("key")
        self.assertTrue(d.loc["r5","p"]<.001 and d.loc["r5","early"]<50<d.loc["r5","late"])        # not in both halves
        self.assertTrue(.01<d.loc["top60","p"]<.05)                                                # luck, with this many traits
        self.assertTrue(d.loc["r20","near_p"]<.001)                                                # the other way round among stocks of like turnover
        self.assertTrue(d.loc["price","near_p"]>.5)                                                # explained by turnover
        self.assertEqual(set(d.index[d.found]),{"r1","r20","price"})
        self.assertEqual(set(d.index[d.beyond]),{"r1"})


class TestPools(Market):
    def test_by_brute_force(self):
        m,f = self.m,self.f
        self.assertGreater((self.x["size"]>0).sum(),20)
        for r in self.x.itertuples():
            t = r.t-1
            same = set(self.x.stock[self.x.day==r.day])
            if not f.ready[t,r.j]:
                self.assertEqual(r.others,())
                continue
            want = [j for j,sid in enumerate(m.ids) if f.ready[t,j] and (m.group[j]=="非電子")==(m.group[r.j]=="非電子") and sid not in same]
            self.assertEqual(list(r.others),want)
            with mock.patch.object(n,"NEAR",5):
                q = n.pools(self.x[self.x.index==r.Index].reset_index(drop=True),m,f).iloc[0]
            close = sorted((j for j in q.others),key=lambda j: abs(np.log(f.amt20[t,j]/f.amt20[t,r.j])))[:5]
            self.assertEqual(set(q.near),set(close))


class TestAfter(Market):
    def test_viewer_buys_after_the_show_and_never_meets_his_other_picks(self):
        e = n.viewer(self.x,self.m,self.f)
        self.assertEqual(len(e),len(self.x))
        self.assertGreater((e.status=="ok").sum(),20)
        for r,b in zip(e.itertuples(),self.x.itertuples()):
            self.assertEqual(self.m.days[r.t],b.shown)
            near = {q.stock for q in self.x.itertuples() if abs(q.t-r.t)<=20}
            self.assertFalse(near & set(self.m.ids[list(r.peers)]))
            self.assertIn(len(r.peers),{"ok":(3,4,5),"few look-alikes":(0,1,2)}.get(r.status,(0,)))

    def test_prices_after_the_show_do_not_choose_the_look_alikes(self):
        r = n.viewer(self.x,self.m,self.f).iloc[10]
        z = {k:v.copy() for k,v in self.raw[0].items()}
        for k in z:
            z[k][r.t+2:] *= np.random.default_rng(3).uniform(.5,2,z[k][r.t+2:].shape)
        m,f = build(z,*self.raw[1:])
        self.assertEqual(n.viewer(self.x,m,f).iloc[10].peers,r.peers)

    def test_member_by_hand(self):
        m,f,h = self.m,self.f,10
        x = n.member(self.x,m,f,h)
        self.assertGreater(len(x),20)
        for r in x.itertuples():
            t,j = m.days.get_loc(r.day),m.ids.get_loc(r.stock)
            ban = m.ids.isin([q.stock for q in self.x.itertuples() if abs(q.t-t)<=20])
            peers = [p for p in s.look_alikes(m,f,t-1,j,ban) if np.isfinite(m.c[t,p])]
            self.assertAlmostEqual(r.gross,100*(m.last[t+h,j]/m.c[t,j]-1))
            self.assertAlmostEqual(r.gap,r.gross-np.mean([100*(m.last[t+h,p]/m.c[t,p]-1) for p in peers]))
            self.assertAlmostEqual(r.same_day,100*(m.c[t,j]/m.last[t-1,j]-1))

    def test_summary_uses_every_part(self):
        x = self.x.assign(part=np.where(np.arange(len(self.x))%2==0,"9 月以前","10 月以後"))
        e,a = n.follow_up(x,self.m,self.f)
        a = a.set_index(["way","days","part"])
        for h in (5,20):
            y = s.outcomes(e,self.m,h)
            self.assertAlmostEqual(a.loc[("觀眾跟得到的",h,"全部"),"gap"],y.gap.mean())
            self.assertEqual(a.loc[("觀眾跟得到的",h,"9 月以前"),"events"]+a.loc[("觀眾跟得到的",h,"10 月以後"),"events"],len(y))
        self.assertEqual(set(a.index.get_level_values(1)),set(n.SPANS))

    def test_gain_when_first_shown(self):
        m,x = self.m,self.x.iloc[:2].copy()
        x["price"] = [50.,np.nan]
        raw = pd.DataFrame([dict(stock_id=r.stock,trade_date=r.day,high=60.,low=40.,close=55.,adj_close=m.c[r.t,r.j]) for r in x.itertuples()]).set_index(["stock_id","trade_date"])
        got = n.shown_gain(x,m,raw)
        for r,g in zip(x.itertuples(),got):
            i = m.days.get_loc(r.shown)
            self.assertAlmostEqual(g,100*(m.last[i,r.j]/(m.c[r.t,r.j]*50/55)-1))


class TestNecklines(unittest.TestCase):
    def test_turning_points_by_definition(self):
        rng = np.random.default_rng(5)
        high = 100+np.cumsum(rng.normal(0,1,120))
        low = high-rng.uniform(0,2,120)
        want = []
        for k in range(5,120):
            near = [i for i in range(120) if abs(i-k)<=5]
            want += [high[k]]*all(high[k]>=high[i] for i in near)+[low[k]]*all(low[k]<=low[i] for i in near)
        self.assertEqual(n.turning(high,low).tolist(),want)

    def test_levels_on_and_off_turning_points(self):
        days = pd.bdate_range("2025-01-01",periods=200)
        c = 100+20*np.sin(np.arange(200)/12)                               # turns near 80 and 120 only
        raw = pd.DataFrame(dict(high=c,low=c,close=c,adj_close=c),index=pd.MultiIndex.from_product([["1"],days],names=["stock_id","trade_date"]))
        lab = pd.DataFrame(dict(stock="1",level=[120.,80.,100.],upto=days[-1],shown=days[-1],found=[0,0,1],adjusted=0))
        d = n.necklines(lab,raw)
        self.assertEqual(d.hit.tolist(),[True,True,False])
        self.assertTrue((d.luck<40).all())
        self.assertEqual(d.part.tolist(),["驗證用"]*2+["找規律用"])

    def test_exactly_one_percent_away_counts(self):
        days = pd.bdate_range("2025-01-01",periods=60)
        c = np.where(np.arange(60)<30,250+np.arange(60),310-np.arange(60.))
        c[30:] = np.linspace(290,260,30)                                    # the only high is 297 on day 30
        c[30] = 297.
        raw = pd.DataFrame(dict(high=c,low=c,close=c,adj_close=c),index=pd.MultiIndex.from_product([["1"],days],names=["stock_id","trade_date"]))
        lab = pd.DataFrame(dict(stock="1",level=[300.,300.1],upto=days[-1],shown=days[-1],found=0,adjusted=0))
        d = n.necklines(lab,raw)
        self.assertEqual(d.nearest.tolist(),[297.,297.])
        self.assertEqual(d.hit.tolist(),[True,False])

    def test_labels_first_shown_from_october_on_are_no_evidence(self):
        days = pd.bdate_range("2026-01-01","2026-12-01")
        c = 100+20*np.sin(np.arange(len(days))/12)
        raw = pd.DataFrame(dict(high=c,low=c,close=c,adj_close=c),index=pd.MultiIndex.from_product([["1"],days],names=["stock_id","trade_date"]))
        lab = pd.DataFrame(dict(stock="1",level=120.,upto=pd.Timestamp("2026-09-30"),shown=pd.to_datetime(["2026-09-30","2026-10-01","2026-10-01"]),found=[0,0,1],adjusted=0))
        self.assertEqual(n.necklines(lab,raw).part.tolist(),["驗證用","10 月以後","找規律用"])

    def test_a_label_on_an_adjusted_chart_needs_adjusted_prices(self):
        days = pd.bdate_range("2025-01-01",periods=200)
        c = 100+20*np.sin(np.arange(200)/12)
        old = np.arange(200)<150                                            # the price was cut in half after day 150
        real = np.where(old,2*c,c)
        raw = pd.DataFrame(dict(high=real,low=real,close=real,adj_close=3*c),index=pd.MultiIndex.from_product([["1"],days],names=["stock_id","trade_date"]))
        lab = pd.DataFrame(dict(stock="1",level=[119.9,119.9,240.],upto=days[160],shown=days[160],found=0,adjusted=[1,0,0]))
        raw = raw.iloc[60:]                                                 # up to day 160: one high before the cut, none after it
        self.assertEqual(n.necklines(lab,raw).hit.tolist(),[True,False,True])

    def test_later_prices_are_not_used(self):
        days = pd.bdate_range("2025-01-01",periods=200)
        c = 100+20*np.sin(np.arange(200)/12)
        raw = pd.DataFrame(dict(high=c,low=c,close=c,adj_close=c),index=pd.MultiIndex.from_product([["1"],days],names=["stock_id","trade_date"]))
        lab = pd.DataFrame(dict(stock="1",level=[110.],upto=days[120],shown=days[120],found=0,adjusted=0))
        a = n.necklines(lab,raw)
        raw.iloc[121:] = 110.
        pd.testing.assert_frame_equal(a,n.necklines(lab,raw))


class TestVerdict(unittest.TestCase):
    def tables(self, low=(40,45,30,30), beyond=(True,False), gap=(3,1), hits=(1,1,0), luck=20.):
        days = pd.DataFrame([dict(key="low",part=p,mean=v,high=h) for p,v,h in (("全部",low[0],low[1]),("9 月以前",low[2],99),("10 月以後",low[3],99))]+[dict(key="close",part="全部",mean=90,high=95)])
        after = pd.DataFrame([dict(way="觀眾跟得到的",days=20,part="全部",gap=gap[0],low=gap[1]),dict(way="會員買的",days=20,part="全部",gap=9,low=8)])
        necks = pd.concat([pd.DataFrame(dict(part="驗證用",hit=np.array(hits,bool),luck=luck)),
                           pd.DataFrame(dict(part="找規律用",hit=[True]*20,luck=0.))])                  # must never help the gate
        return days,pd.DataFrame(dict(beyond=beyond)),after,necks

    def test_every_gate(self):
        good = n.verdict(*self.tables())
        self.assertTrue(good.passed.all())
        for q,bad in (("days",dict(low=(40,51,30,30))),("days",dict(low=(40,45,30,55))),("stocks",dict(beyond=(False,False))),
                      ("after",dict(gap=(3,-.1))),("necklines",dict(hits=(1,1,0,0))),("necklines",dict(luck=40.))):
            v = n.verdict(*self.tables(**bad)).set_index("key")
            self.assertFalse(v.loc[q,"passed"],(q,bad))
            self.assertTrue(v.drop(q).passed.all())


class TestReport(unittest.TestCase):
    """Figures added to the report after the verdict."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        p = mock.patch.object(s,"CACHE",self.dir)
        p.start()
        self.addCleanup(p.stop)
        self.days = pd.bdate_range("2026-01-01",periods=60)

    def test_hours(self):
        self.assertEqual(h.hours(pd.DataFrame(dict(clock=["09:01","9:14","09:15","10:30","10:31","13:25",np.nan]))),(6,2,2,2))

    def test_ten_percent_stop(self):
        def stock(sid, low, day=5, price=np.nan, factor=1.):
            a = pd.DataFrame(dict(stock_id=sid,trade_date=self.days,high=102.,low=98.,close=100.))
            a.loc[list(low),"low"] = list(low.values())
            return a.assign(adj_low=factor*a.low,adj_close=factor*a.close),dict(stock=sid,day=self.days[day],price=price)
        made = [stock("A",{25:90.}),stock("B",{25:90.1}),stock("C",{26:80.}),                                    # the twentieth day counts, the next does not
                stock("D",{5:80.,4:70.}),stock("E",{10:98.},price=110.),stock("F",{10:89.},factor=.5),            # the day itself does not; his own price; adjusted prices
                stock("G",{45:80.},day=44)]                                                                      # fewer than twenty days so far
        pd.concat([a for a,_ in made]).to_csv(self.dir/"prices.csv",index=False)
        one = lambda k: h.stopped(pd.DataFrame([made[k][1]]))
        self.assertEqual([one(k) for k in range(7)],[(1,1),(0,1),(0,1),(0,1),(1,1),(1,1),(0,0)])
        self.assertEqual(h.stopped(pd.DataFrame([r for _,r in made])),(3,6))

    def test_when_a_title_named_the_stock(self):
        pd.DataFrame(dict(stock_id=["1","2","3"],name=["甲","乙-KY","丙"])).to_csv(self.dir/"stocks.csv",index=False)
        pd.DataFrame(dict(trade_date=self.days)).to_csv(self.dir/"calendar.csv",index=False)
        weekend = next(d for d,e in zip(self.days[31:],self.days[32:]) if (e-d).days>1)+pd.Timedelta(days=1)        # counts for the Friday before
        shows = [SimpleNamespace(day=d,stocks=k) for d,k in ((self.days[5],["1"]),(self.days[12],["2"]),(self.days[30],["2"]),(weekend,["1"]))]
        x = pd.DataFrame(dict(stock=["1","2","3"],day=self.days[30]))
        with mock.patch.object(s,"streams",lambda names: shows):
            d = h.titled(x)
        self.assertEqual(d.before.tolist(),[False,True,False])
        self.assertEqual(d.named.fillna(-1).tolist(),[self.days.get_loc(weekend-pd.Timedelta(days=1))-30,0,-1])


if __name__=="__main__":
    unittest.main()
