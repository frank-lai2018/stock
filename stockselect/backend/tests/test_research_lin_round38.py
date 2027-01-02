import research  # noqa: F401
import unittest
from types import SimpleNamespace
import numpy as np
import pandas as pd

import research_lin_round38 as s


def fake(T=110, N=45, seed=0, holes=.01):
    """A small random market whose first column is 0050; odd stocks are electronics."""
    rng = np.random.default_rng(seed)
    step = rng.normal(.001,.03,(T,N))
    step[rng.random((T,N))<.06] = .098                                     # limit-up days
    c = 50*np.exp(np.cumsum(step,axis=0))
    o = np.vstack([c[0],c[:-1]])*(1+rng.normal(0,.01,(T,N)))
    wide = c*.01*(rng.random((T,N))>.03)                                   # a few one-price days
    z = dict(adj_open=o,adj_close=c,high=c+wide,low=c-wide,amount=np.exp(rng.normal(18.5,.8,(T,N))))
    gone = rng.random((T,N))<holes
    gone[:,0] = False
    for k in z:
        z[k] = np.where(gone,np.nan,z[k])
    ids = pd.Index(["0050",*(f"{1000+k}" for k in range(1,N))])
    kind = pd.Series(np.where(np.arange(N)%2==1,"半導體業","食品工業"),index=ids)
    kind[ids[5::6]] = "光電業"
    return z,pd.bdate_range("2025-01-01",periods=T),ids,kind


def build(z, days, ids, kind):
    m = s.prepare(days,ids,z,pd.Series(ids,index=ids),kind)
    return m,s.traits(m)


def titles(m, seed=1, count=45, each=4):
    rng,rows = np.random.default_rng(seed),[]
    for t in np.sort(rng.choice(np.arange(40,len(m.days)),count,replace=False)):
        rows.append(SimpleNamespace(video=str(t),day=m.days[t],stocks=list(rng.choice(m.ids[1:],each,replace=False)),unknown=[]))
    return rows


class TestTitles(unittest.TestCase):
    def test_parse(self):
        day,tags = s.parse("#再度命中 #台積電 #環宇KY  #AI #台積電 #再度命中群創 2026/3/5 亞洲投顧 林柏錦（強哥）(17:20) 群創大漲")
        self.assertEqual(day,pd.Timestamp(2026,3,5))
        self.assertEqual(tags,["台積電","環宇KY","再度命中群創"])

    def test_codes(self):
        names = {"台積電":"2330","環宇":"4991","東捷":"8064","群創":"3481"}
        self.assertEqual(s.codes("x",["台積電","環宇KY","環宇ky","再度命中群創","東捷","誰"],names),(["2330","4991","3481","8064"],["誰"]))
        for video in ("zFIHwoGrQM8","k2d8q2Evv4A"):
            self.assertEqual(s.codes(video,["東捷"],names),(["6697"],[]))

    def test_saved_titles(self):
        raw = pd.read_csv(s.OUT/"titles.csv",dtype=str,encoding="utf-8-sig")
        days = [s.parse(t)[0] for t in raw.title]
        self.assertEqual((len(raw),raw.video.nunique(),len(set(days))),(295,295,295))
        self.assertEqual((min(days),max(days)),(pd.Timestamp(2025,3,31),pd.Timestamp(2026,12,17)))
        self.assertTrue(all(s.parse(t)[1] for t in raw.title))


class TestEvents(unittest.TestCase):
    def test_newly_named_by_definition(self):
        rng = np.random.default_rng(3)
        shows = [SimpleNamespace(stocks=list(rng.choice(list("abcdefgh"),rng.integers(1,4),replace=False))) for _ in range(80)]
        for gap in (1,5,20):
            want = [(i,q,all(q not in shows[k].stocks for k in range(i))) for i in range(gap,80) for q in shows[i].stocks
                    if all(q not in shows[k].stocks for k in range(i-gap,i))]
            self.assertEqual(s.newly_named(shows,gap),want)
        self.assertGreater(sum(not w[2] for w in s.newly_named(shows,5)),0)

    def test_look_alikes_by_brute_force(self):
        raw = fake()
        m,f = build(*raw)
        shows = titles(m)
        for q in (dict(gap=5),dict(gap=5,pool="industry",count=3),dict(gap=5,fill="easy")):
            e = s.events(shows,m,f,**q)
            self.assertGreater((e.status=="ok").sum(),20)
            for r in e[e.status=="ok"].itertuples():
                spread = np.nanstd(np.where(f.ready[r.t][:,None],f.x[r.t],np.nan),axis=0)
                recent = {n for k in range(r.stream-5,r.stream+1) for n in shows[k].stocks}
                far = {}
                for j,sid in enumerate(m.ids):
                    side = raw[3].iloc[j]==raw[3].iloc[r.j] if q.get("pool")=="industry" and raw[3].iloc[r.j]!="食品工業" \
                        else (raw[3].iloc[j]=="食品工業")==(raw[3].iloc[r.j]=="食品工業")
                    before = m.last[r.t,j]
                    top = raw[0]["adj_open"][r.t+1,j]/before-1>=.095 if q.get("fill")=="easy" else False
                    flat = raw[0]["high"][r.t+1,j]-raw[0]["low"][r.t+1,j]<=1e-4 and raw[0]["adj_close"][r.t+1,j]/before-1>=.095
                    if (j and j!=r.j and sid not in recent and side and f.ready[r.t,j] and (m.day[r.t,j]>=.09)==(m.day[r.t,r.j]>=.09)
                            and np.isfinite(raw[0]["adj_open"][r.t+1,j]) and not flat and not top):
                        far[j] = (((f.x[r.t,j]-f.x[r.t,r.j])/spread)**2).sum()
                self.assertEqual(list(r.peers),sorted(far,key=far.get)[:q.get("count",5)])

    def test_signal_day_and_unbuyable_opens(self):
        z,days,ids,kind = fake(holes=0)
        m,f = build(z,days,ids,kind)
        shows = titles(m)
        e = s.events(shows,m,f,gap=5)
        self.assertTrue(all(days[r.t]==shows[r.stream].day for r in e.itertuples()))
        r = e[e.status=="ok"].iloc[len(e)//3]
        peer = r.peers[0]
        for j in (r.j,peer):                                               # locked at the limit all day after the naming
            for k in ("adj_open","adj_close","high","low"):
                z[k][r.t+1,j] = z["adj_close"][r.t,j]*1.1
        again = s.events(shows,*build(z,days,ids,kind),gap=5)
        same = lambda j: again[(again.stream==r.stream) & (again.j==j)].iloc[0]
        self.assertEqual(same(r.j).status,"cannot buy")
        others = again[(again.t==r.t) & (again.j!=r.j)]
        self.assertTrue(all(peer not in p for p in others.peers))
        z["low"][r.t+1,r.j] *= .97                                         # it traded lower during the day, so it can be bought
        back = s.events(shows,*build(z,days,ids,kind),gap=5)
        back = back[(back.stream==r.stream) & (back.j==r.j)].iloc[0]
        self.assertEqual(back.status,"ok")
        self.assertNotIn(peer,back.peers)
        strict = s.events(shows,*build(z,days,ids,kind),gap=5,fill="easy")
        self.assertEqual(strict[(strict.stream==r.stream) & (strict.j==r.j)].iloc[0].status,"cannot buy")

    def test_traits_by_hand(self):
        raw = fake()
        m,f = build(*raw)
        t,j = 95,int(np.flatnonzero(f.ready[95])[3])
        last = pd.Series(raw[0]["adj_close"][:,j]).ffill().to_numpy()
        day = last[1:]/last[:-1]-1
        self.assertAlmostEqual(f.r1[t,j],last[t]/last[t-1]-1)
        self.assertAlmostEqual(f.r20[t,j],last[t]/last[t-20]-1)
        self.assertAlmostEqual(f.vol60[t,j],day[t-60:t].std(ddof=1))
        self.assertAlmostEqual(f.amt20[t,j]/np.nansum(raw[0]["amount"][t-19:t+1,j])*20,1)

    def test_later_prices_change_nothing(self):
        z,days,ids,kind = fake()
        m,f = build(z,days,ids,kind)
        shows = [q for q in titles(m) if q.day<=days[80]]
        a = s.events(shows,m,f,gap=5)
        self.assertGreater(len(a),10)
        cut = {k:np.where(np.arange(len(days))[:,None]>81,v*7,v) for k,v in z.items()}
        self.assertTrue(a.equals(s.events(shows,*build(cut,days,ids,kind),gap=5)))


class TestReturns(unittest.TestCase):
    def test_halted_exit_uses_the_next_open(self):
        z,days,ids,kind = fake(holes=0)
        for k in z:
            z[k][50:53,2] = np.nan
        m,_ = build(z,days,ids,kind)
        self.assertAlmostEqual(s.ahead(m,29,2,20),z["adj_open"][53,2]/z["adj_open"][30,2]-1)
        self.assertAlmostEqual(s.ahead(m,29,3,20),z["adj_open"][50,3]/z["adj_open"][30,3]-1)

    def test_net_is_the_old_cost_rule(self):
        self.assertAlmostEqual(s.net(.1),1.1*.999/1.001-1-.006)

    def test_interval(self):
        v = np.array([1.,2,3,4,10])
        mean,se,low,high = s.interval(v,range(5))                           # one event a month is the textbook case
        self.assertAlmostEqual(se,v.std(ddof=1)/np.sqrt(5))
        self.assertAlmostEqual(high-low,2*2.776*se)
        mean,se,_,_ = s.interval(v,["a","a","b","b","c"])
        self.assertAlmostEqual(se,np.sqrt(((3-8)**2+(7-8)**2+(10-4)**2)*3/2)/5)
        self.assertGreater(s.interval(np.repeat(v,4),np.repeat(range(5),4))[1],np.repeat(v,4).std(ddof=1)/np.sqrt(20)*1.9)
        self.assertTrue(np.isnan(s.interval(v,["a"]*4+["b"])[1]))

    def test_chance_is_the_share_of_members_as_good(self):
        z,days,ids,kind = fake(holes=0)
        m,_ = build(z,days,ids,kind)
        group = [1,3,5,7,9]
        order = np.argsort([-s.ahead(m,60,j,10) for j in group])
        for place in (0,2,4):
            j = group[order[place]]
            peers = tuple(k for k in group if k!=j)
            x = pd.DataFrame(dict(t=[60],j=[j],peers=[peers]))
            x["gap"] = 100*(s.ahead(m,60,j,10)-np.mean([s.ahead(m,60,k,10) for k in peers]))
            draws,p = s.chance(x,m,10,draws=4000)
            self.assertAlmostEqual(p,(place+1)/5,delta=.03)
            self.assertAlmostEqual(draws.mean(),0,delta=.6)

    def test_adjustment_removes_a_pure_trait_effect(self):
        z,days,ids,kind = fake(T=150,N=60,holes=0)
        m,f = build(z,days,ids,kind)
        x = s.events(titles(m,count=60),m,f,gap=5)
        x = x[(x.status=="ok") & (x.t+6<len(days))]
        slope = np.array([3.,-2,1,.5])
        m.exit = m.exit.copy()
        for t in x.t.unique():                                             # five-day return is nothing but the traits
            m.exit[t+6] = m.o[t+1]*(1+np.nan_to_num(f.z[t]@slope)/100)
        gaps = [f.z[t,j]@slope-np.mean(f.z[t,list(p)]@slope) for t,j,p in zip(x.t,x.j,x.peers)]
        x = x.drop_duplicates("t").assign(gap=pd.Series(gaps,index=x.index))
        self.assertGreater(x.gap.abs().max(),.1)
        self.assertLess(np.abs(s.adjusted(x,m,f,5)).max(),1e-6)

    def test_calendar_time(self):
        z,days,ids,kind = fake(holes=0)
        m,_ = build(z,days,ids,kind)
        x = pd.DataFrame(dict(t=[60,60],j=[1,3],peers=[(5,7),(5,7)]))
        mean,se,n = s.calendar_time(x,m,3)
        def daily(j):
            price = [m.o[61,j],m.c[61,j],m.c[62,j],m.c[63,j],m.o[64,j]]
            return np.diff(price)/price[:-1]
        want = 100*((daily(1)+daily(3))/2-(daily(5)+daily(7))/2)
        self.assertEqual(n,4)
        self.assertAlmostEqual(mean,want.mean()*3)
        self.assertAlmostEqual(se,want.std(ddof=1)/2*3)


class TestFollow(unittest.TestCase):
    def slow(self, shows, m, fees):
        """Share counts instead of weights: sell everything not wanted, trade the rest back to equal value."""
        cash,held,worth,curve = 1.,{},0.,{}
        for n,q in enumerate(shows):
            a = int(np.flatnonzero(m.days>q.day)[0]) if (m.days>q.day).any() else None
            if a is None:
                break
            later = [int(np.flatnonzero(m.days>w.day)[0]) if (m.days>w.day).any() else len(m.days) for w in shows[n+1:]]
            if a in later:
                continue
            want = [j for j in (m.ids.get_loc(k) for k in q.stocks) if j in held or m.buyable[a,j]]
            if held:
                cash = sum(k*m.exit[a,j] for j,k in held.items())
            if not want:
                continue
            now = {j:k*m.exit[a,j]/cash for j,k in held.items()}
            fee = 0.
            for j in {*now,*want}:
                move = (j in want)/len(want)-now.get(j,0)
                fee += .001*abs(move)+(.006*-move if move<0 else 0)
            cash *= 1-fee*fees
            held = {j:cash/len(want)/m.exit[a,j] for j in want}
            for d in range(a,min(later+[len(m.days)])):
                curve[d] = sum(k*m.last[d,j] for j,k in held.items())
        return curve

    def test_same_as_share_counting(self):
        m,_ = build(*fake(holes=.02))
        shows = titles(m,count=40)
        shows.insert(10,SimpleNamespace(video="twice",day=shows[10].day,stocks=["1003"],unknown=[]))
        for fees in (True,False):
            curve,turn = s.follow(shows,m,fees)
            want = self.slow(shows,m,fees)
            self.assertEqual(sorted(want),list(np.flatnonzero(np.isfinite(curve))))
            np.testing.assert_allclose(curve[sorted(want)],[want[d] for d in sorted(want)])
        self.assertGreater(turn,10)

    def test_summary(self):
        days = pd.DatetimeIndex(["2025-01-01","2025-07-02","2026-01-01"])
        q = s.summary(np.array([1.2,.9,1.21]),days)
        self.assertAlmostEqual(q["total"],21)
        self.assertAlmostEqual(q["mdd"],-25)
        self.assertAlmostEqual(q["cagr"],21,places=1)
        self.assertAlmostEqual(s.summary(np.array([.8,.9,1.]),days)["mdd"],-20)


class TestSavedResults(unittest.TestCase):
    def test_tables_agree(self):
        e,h = s.read("events"),s.read("horizons").set_index("days")
        for d in s.SPANS:
            x = e[e[f"gap_{d}"].notna()]
            self.assertEqual(len(x),h.events[d])
            self.assertAlmostEqual(x[f"gap_{d}"].mean(),h.gap[d],places=6)
            self.assertAlmostEqual((x[f"net_{d}"]-x[f"etf_{d}"]).mean(),h.over_etf[d],places=6)
        v = s.read("verdict").set_index("no")
        self.assertAlmostEqual(v.value[1],h.low[20],places=6)
        self.assertEqual(list(v.passed),[h.low[20]>0,h.chance[20]<=.05,s.read("splits").query("kind=='half'").gap.min()>0,v.value[4]>0,h.over_etf[20]>0])

    def test_first_report_is_reproduced(self):
        r = s.read("replay")
        r = r[r["sample"].str.contains("重現")]
        self.assertEqual(list(r.trades),[17,14])
        self.assertEqual([round(q,2) for q in r.net],[-6.01,-6.78])
        self.assertEqual([round(q,2) for q in r.win],[35.29,35.71])


if __name__=="__main__":
    unittest.main()
