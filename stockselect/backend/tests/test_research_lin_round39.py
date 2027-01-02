import research  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
import numpy as np
import pandas as pd

import research_lin_round38 as s
import research_lin_round39 as n
from test_research_lin_round38 import fake, titles


def write_tables(folder, z, days, ids, seed=5):
    """Small versions of every table, with gaps and one release on a weekend."""
    rng,T,N = np.random.default_rng(seed),len(days),len(ids)
    i,j = np.nonzero(np.isfinite(z["adj_close"]))
    price = pd.DataFrame(dict(stock_id=ids[j],trade_date=days[i],open=z["adj_open"][i,j],high=z["high"][i,j],low=z["low"][i,j],close=z["adj_close"][i,j],
                              volume=z["amount"][i,j]/z["adj_close"][i,j]))
    price.to_csv(folder/"prices.csv",index=False)
    i,j = np.nonzero(rng.random((T,N))<.97)
    pd.DataFrame(dict(stock_id=ids[j],trade_date=days[i],foreign_net=rng.normal(0,1e5,len(i)),trust_net=rng.normal(0,2e4,len(i)))).to_csv(folder/"inst.csv",index=False)
    pd.DataFrame(dict(stock_id=ids[j],trade_date=days[i],margin_balance=rng.integers(100,900,len(i)))).to_csv(folder/"margin.csv",index=False)
    pd.DataFrame(dict(stock_id=ids[j],trade_date=days[i],foreign_ratio=rng.uniform(0,60,len(i)),shares_issued=rng.integers(1e7,1e9,len(i)))).to_csv(folder/"holding.csv",index=False)
    months = pd.date_range("2022-11-01","2025-05-01",freq="MS")
    r = [(sid,mo,int(rng.integers(100,999)),rng.normal(10,30),mo+pd.DateOffset(months=1,days=9)) for sid in ids for mo in months]
    pd.DataFrame(r,columns=["stock_id","revenue_month","revenue","yoy_pct","available_date"]).to_csv(folder/"revenue.csv",index=False)
    quarters = pd.date_range("2023-12-31","2025-03-31",freq="QE")
    r = [(sid,q,q+pd.Timedelta(days=45),rng.normal(.5,1),rng.uniform(5,50),rng.uniform(0,30)) for sid in ids for q in quarters]
    pd.DataFrame(r,columns=["stock_id","period_date","available_date","eps","gross_margin","op_margin"]).to_csv(folder/"quarter.csv",index=False)
    r = [(e,days[k],sid) for e in ("A","B","C") for k in range(ord(e)-65,T,3) for sid in rng.choice(ids[1:],12,replace=False)]
    pd.DataFrame(r,columns=["etf_id","as_of","stock_id"]).to_csv(folder/"etf.csv",index=False)


class Tables(unittest.TestCase):
    def setUp(self):
        hold = tempfile.TemporaryDirectory()
        self.addCleanup(hold.cleanup)
        self.folder = Path(hold.name)
        self.z,self.days,self.ids,self.kind = fake(T=120)
        write_tables(self.folder,self.z,self.days,self.ids)
        self.theme = ({"pcb":{"1003","1008"},"memory":{"1010"}},{},{})
        for target,name,value in ((s,"CACHE",self.folder),(n,"CACHE",self.folder),(n,"load_l3_themes",lambda: self.theme)):
            patch = mock.patch.object(target,name,value)
            patch.start()
            self.addCleanup(patch.stop)
        self.m = s.prepare(self.days,self.ids,self.z,pd.Series(self.ids,index=self.ids),self.kind)
        self.f = s.traits(self.m)
        self.shows = titles(self.m)
        self.t = n.describe(self.shows,self.m,self.f)

    def csv(self, name, dates):
        return pd.read_csv(self.folder/(name+".csv"),dtype={"stock_id":str},parse_dates=dates)

    def test_every_trait_by_hand(self):
        z,days = self.z,self.days
        inst,margin,hold = (self.csv(k,["trade_date"]).set_index(["stock_id","trade_date"]) for k in ("inst","margin","holding"))
        rev,qtr,etf = self.csv("revenue",["revenue_month","available_date"]),self.csv("quarter",["period_date","available_date"]),self.csv("etf",["as_of"])
        checked = {k:0 for k in n.SAID}
        rng = np.random.default_rng(9)
        for t,j in zip(rng.integers(75,119,60),rng.integers(1,45,60)):
            sid,c = self.ids[j],z["adj_close"][:,j]
            if not np.isfinite(c[t]):
                continue
            last,vol = pd.Series(c).ffill().to_numpy(),np.nan_to_num(z["amount"][:,j]/c)
            want = dict(done=float(c[t]>np.nanmax(c[t-60:t])),tight=np.nanmax(c[t-64:t-4])/np.nanmin(c[t-64:t-4])-1,bias=last[t]/last[t-19:t+1].mean()-1,price=c[t],
                        amount=np.nansum(z["amount"][t-19:t+1,j])/20,ai=float(sid in ("1003","1008","1010")))
            if np.isfinite(c[t-1]):
                want["gap"] = float(z["low"][t,j]>z["high"][t-1,j])
            v = z["amount"][t-20:t,j]/c[t-20:t]
            if np.isfinite(v).sum()>=15:
                want["volume"] = vol[t]/np.nanmean(v)
            y = days[t-1]                                                  # chips are only known up to the day before
            five = [inst.foreign_net.get((sid,d),np.nan) for d in days[t-5:t]]
            if np.isfinite(five).sum()>=4 and vol[t-5:t].sum()>0:
                want["foreign5"] = np.nansum(five)/vol[t-5:t].sum()
                want["trust5"] = np.nansum([inst.trust_net.get((sid,d),np.nan) for d in days[t-5:t]])/vol[t-5:t].sum()
            back = lambda x,k: next((x[(sid,d)] for d in days[k:max(k-6,-1):-1] if (sid,d) in x.index),np.nan)
            want["margin20"] = back(margin.margin_balance,t-1)/back(margin.margin_balance,t-21)-1
            want["foreign_own"] = back(hold.foreign_ratio,t-1)
            want["cap"] = back(hold.shares_issued,t-1)*c[t]
            seen = rev[(rev.stock_id==sid) & (rev.available_date<=days[t])].sort_values("revenue_month")
            want["rev_yoy"] = seen.yoy_pct.iloc[-1]
            if len(seen)>=24:
                want["rev_high"] = float(seen.revenue.iloc[-1]>seen.revenue.iloc[-24:-1].max())
            q = qtr[(qtr.stock_id==sid) & (qtr.available_date<=days[t])].sort_values("period_date")
            want["profit"] = float(q.eps.iloc[-1]>0)
            old = qtr[(qtr.stock_id==sid) & (qtr.period_date==q.period_date.iloc[-1]-pd.DateOffset(years=1))]
            if len(old):
                want["margins"] = float(q.gross_margin.iloc[-1]>old.gross_margin.iloc[0] and q.op_margin.iloc[-1]>old.op_margin.iloc[0])
            want["etfs"] = float(sum(sid in set(g[g.as_of==g.as_of[g.as_of<=y].max()].stock_id) for _,g in etf.groupby("etf_id")))
            same = [k for k in range(1,45) if k!=j and self.f.ready[t,k] and self.m.group[k]==self.m.group[j]]
            if self.f.ready[t,j]:
                want["crowd"] = np.mean([self.m.day[t,k]>=.09 for k in same])
            if any(w.day==days[t] for w in self.shows):
                want["again"] = float(any(sid in w.stocks for w in self.shows if w.day<days[t]))
            for k,v in want.items():
                np.testing.assert_allclose(self.t[k][t,j],v,rtol=1e-9,atol=1e-9,err_msg=f"{k} {t} {sid}")
                checked[k] += 1
        self.assertGreater(min(checked.values()),5,checked)

    def test_named_before_never_counts_the_stream_itself(self):
        first = 0
        for i,w in enumerate(self.shows):
            t = self.days.get_loc(w.day)
            for sid in w.stocks:
                old = any(sid in v.stocks for v in self.shows[:i])
                self.assertEqual(self.t["again"][t,self.ids.get_loc(sid)],float(old))
                first += not old
        self.assertGreater(first,20)

    def test_later_rows_change_nothing(self):
        cut = 100
        for name,col in (("inst","trade_date"),("margin","trade_date"),("holding","trade_date"),("etf","as_of"),("revenue","available_date"),("quarter","available_date")):
            x = self.csv(name,[col])
            x[x[col]<(self.days[cut] if col=="available_date" else self.days[cut-1])+pd.Timedelta(days=1)].to_csv(self.folder/(name+".csv"),index=False)
        again = n.describe(self.shows,self.m,self.f)
        for k in n.SAID:
            np.testing.assert_allclose(self.t[k][:cut+1],again[k][:cut+1],rtol=1e-12,err_msg=k)
        self.assertFalse(np.array_equal(self.t["foreign5"],again["foreign5"],equal_nan=True))

    def test_pools(self):
        self.shows = titles(self.m,seed=3,count=70,each=6)
        with mock.patch.object(s,"GAP",5),mock.patch.object(s.newly_named,"__defaults__",(5,)):
            p = n.pools(self.shows,self.m,self.f,near=6)
        self.assertGreater((p.kind=="ordinary").sum(),20)
        self.assertGreater((p.kind=="strong").sum(),3)
        for r in p.itertuples():
            recent = {q for w in self.shows[r.stream-5:r.stream+1] for q in w.stocks}
            ok = [k for k in range(1,45) if self.f.ready[r.t,k] and self.ids[k] not in recent
                  and (self.kind.iloc[k]=="食品工業")==(self.kind.iloc[r.j]=="食品工業") and (self.m.day[r.t,k]>=.09)==(self.m.day[r.t,r.j]>=.09)]
            if r.kind=="ordinary":
                ok = sorted(ok,key=lambda k: ((self.f.z[r.t,k,:2]-self.f.z[r.t,r.j,:2])**2).sum())[:6]
            self.assertEqual(sorted(r.others),sorted(ok))
            self.assertEqual(r.kind=="strong",self.m.day[r.t,r.j]>=.09)


class Statistics(unittest.TestCase):
    def test_place(self):
        a = np.array([[5.,1,2,5,9,np.nan,3,4]])
        r = lambda j,*o: SimpleNamespace(t=0,j=j,others=o)
        self.assertEqual(n.place(a,r(0,1,2,3,4,6)),100*3.5/5)
        self.assertEqual(n.place(a,r(4,0,1,2,3,5,6)),100)
        self.assertTrue(np.isnan(n.place(a,r(0,1,2,3,5,6))))                # only four others have data
        self.assertTrue(np.isnan(n.place(a,r(5,0,1,2,3,4,6))))

    def test_tail_and_discoveries(self):
        for t,df in ((12.706,1),(2.571,5),(2.110,17),(2.042,30)):
            self.assertAlmostEqual(n.tail(t,df),.05,places=3)
            self.assertAlmostEqual(n.tail(-t,df),.05,places=3)
        self.assertAlmostEqual(n.tail(0,9),1)
        rng = np.random.default_rng(2)
        for _ in range(200):
            p = np.round(rng.random(9)**3,3)
            best = max((k for k in range(1,10) if np.sort(p)[k-1]<=.05*k/9),default=0)
            np.testing.assert_array_equal(n.discoveries(p),p<=np.sort(p)[best-1] if best else np.zeros(9,bool))

    def make(self, w, count, seed=0, size=15):
        rng,sets = np.random.default_rng(seed),[]
        for _ in range(count):
            x = rng.uniform(-1,1,(size,len(w)))
            q = np.exp(x@w)
            k = rng.choice(size,p=q/q.sum())
            sets.append(np.vstack([x[k],np.delete(x,k,axis=0)]))
        return sets

    def test_fit_finds_the_weights_and_their_errors(self):
        w = np.array([1.2,-.8,0.])
        found = np.array([n.fit(self.make(w,300,seed),1e-6) for seed in range(40)])
        np.testing.assert_allclose(found.mean(axis=0),w,atol=.05)
        sets = self.make(w,300,99)
        se,groups = n.spread(sets,n.fit(sets,1e-6),range(300))
        self.assertEqual(groups,300)
        np.testing.assert_allclose(se,found.std(axis=0,ddof=1),rtol=.35)
        twice = n.spread(sets*2,n.fit(sets*2,1e-6),list(range(300))*2)[0]    # copies in the same month add no information
        np.testing.assert_allclose(twice,se,rtol=1e-6)
        self.assertLess(np.abs(n.fit(sets,1000)).max(),np.abs(n.fit(sets,1)).max()/3)

    def test_hits(self):
        x = np.arange(10.)[:,None]
        h = n.hits([np.roll(x,1,axis=0),x,np.zeros((4,1))],lambda v: v[:,0])
        self.assertEqual(list(h.place),[100,0,50])
        self.assertEqual(list(h.hit),[1,0,.75])
        np.testing.assert_allclose(h.luck,[.3,.3,.75])

    def test_guess_learns_from_the_first_part_only(self):
        T,N = 60,30
        rng = np.random.default_rng(4)
        t = {k:rng.normal(size=(T,N)) for k in n.SAID}
        m = SimpleNamespace(name=pd.Series([f"n{k}" for k in range(N)]))
        days = pd.bdate_range("2025-01-01",periods=T)
        rows = []
        for i in range(T):
            j = int(np.argmax(t["amount"][i]+.3*rng.normal(size=N)))
            rows.append(dict(day=days[i],t=i,j=j,stock=str(j),name=f"n{j}",kind="strong",others=tuple(k for k in range(N) if k!=j),size=N-1))
        p = pd.DataFrame(rows)
        g,w,ridge,tests = n.guess(p,t,m)
        self.assertEqual(w.key.iloc[0],"amount")
        self.assertGreater(g.place.iloc[0],90)
        self.assertEqual((len(tests),g.events.iloc[0]),(24,24))
        q = p.copy()
        q.loc[36:,"j"] = [int(np.argmin(t["amount"][i])) for i in range(36,T)]
        q["others"] = [tuple(k for k in range(N) if k!=j) for j in q.j]
        g2,w2,ridge2,_ = n.guess(q,t,m)
        early = lambda v: v.set_index("key").early.sort_index()
        pd.testing.assert_series_equal(early(w),early(w2))
        self.assertLess(g2.place.iloc[0],20)


class Saved(unittest.TestCase):
    def test_labels_follow_the_rule(self):
        c = n.read("traits")
        self.assertEqual(list(c.key),list(n.SAID))
        np.testing.assert_array_equal(c.found,n.discoveries(c.p))
        for q in c.itertuples():
            up = q.place>50
            steady = (q.early>50)==up and (q.late>50)==up and (q.key in n.MATCHED or (q.ordinary>50)==up)
            want = "看不出來" if not (q.found and steady) else "沒說但有差" if not q.claim else "說到做到" if up==(q.claim>0) else "和說的相反"
            self.assertEqual(q.result,want,q.key)

    def test_places_match_the_namings(self):
        c,x = n.read("traits").set_index("key"),n.read("namings")
        x = x[(x.kind=="strong") & (x["size"]>=n.LEAST)]
        for k in n.SAID:
            self.assertAlmostEqual(x["place_"+k].mean(),c.place[k],places=6)


if __name__=="__main__":
    unittest.main()
