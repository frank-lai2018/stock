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

import research_lin_round38 as s
import research_lin_round39 as r39
import research_lin_round49 as r49
import research_lin_round50 as n
import research_lin_round50_html as h
from test_research_lin_round38 import build, fake
from test_research_lin_round39 import write_tables


def sticky(m, seed=7, stocks=14, stay=.8, enter=.18, since=110, skip=.15):
    """Streams on most days from day `since` on; tags stay on for a while, disappear, and sometimes return."""
    rng = np.random.default_rng(seed)
    pool,on,rows = list(m.ids[1:stocks+1]),np.zeros(stocks,bool),[]
    for t in range(since,len(m.days)):
        if rng.random()<skip:
            continue
        on = np.where(on,rng.random(stocks)<stay,rng.random(stocks)<enter)
        rows.append(SimpleNamespace(video=str(t),day=m.days[t],stocks=[q for q,k in zip(pool,on) if k],unknown=[]))
    return rows


@functools.lru_cache(None)
def market():
    raw = fake(T=230,N=61,seed=4)
    m,f = build(*raw)
    shows = sticky(m)
    tags = n.tagged(shows,{w.video:"" for w in shows},{})[0]
    return raw,m,f,shows,tags,n.lists(tags,shows,m,f)


class Market(unittest.TestCase):
    def setUp(self):
        self.raw,self.m,self.f,self.shows,self.tags,x = market()
        self.x = x.copy()


class TestDesign(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((n.OUT/"design.md").read_bytes()).hexdigest(),"c7e88d906efb7519838fd94d8abdccd14b542fc55ddfa01e34956ed9aa7f3448")


class TestTags(unittest.TestCase):
    names = {"甲電":"1001","乙科":"1002","丙":"1003"}

    def run_titles(self, rows):
        shows = [SimpleNamespace(video=str(i),day=pd.Timestamp("2025-07-01")+pd.Timedelta(days=i),stocks=k) for i,(k,_) in enumerate(rows)]
        return n.tagged(shows,{str(i):t for i,(_,t) in enumerate(rows)},self.names)

    def test_plain_names_count_only_for_stocks_tagged_lately(self):
        rows = [(["1001","1002"],"#甲電 #乙科 早"),(["1002"],"#乙科 今天甲電大漲"),(["1002"],"#乙科 無"),(["1003"],"#丙 甲電"),([],"無"),([],"無"),(["1003"],"#丙 甲電 乙科"),([],"乙科 甲電")]
        full,plain = self.run_titles(rows)
        self.assertEqual(plain,[(1,"1001"),(3,"1001"),(6,"1002"),(7,"1002")])       # five streams back from stream 6 is stream 1: no real tag of 甲電 there
        self.assertEqual(full["1001"].tolist(),[True,True,False,True,False,False,False,False])
        self.assertEqual(full["1003"].tolist(),[False,False,False,True,False,False,True,False])

    def test_a_tag_is_not_plain_text(self):
        full,plain = self.run_titles([(["1001"],"#甲電"),(["1002"],"#乙科 ＃甲電二 #別的甲電")])                  # other hashtags that contain the name
        self.assertEqual(plain,[])
        self.assertFalse(full["1001"][1])

    def test_other_spellings(self):
        full,plain = self.run_titles([(["5347"],"#世界"),(["1001"],"#甲電 世界先進漲")])
        self.assertEqual(plain,[(1,"5347")])

    def test_real_titles(self):
        shows,m,f,tags,plain,room = n.setup()
        self.assertEqual((len(shows),len(plain),len(room)),(295,8,19))
        self.assertTrue((tags.sum(axis=1)==[len(w.stocks)+sum(i==k for k,_ in plain) for i,w in enumerate(shows)]).all())


class TestRuns(unittest.TestCase):
    def test_start_of_a_run(self):
        cases = {"#####.":0,"#..##.":0,"#...##.":4,".....#.":5,"#.#..#.#.":0,"##...#..#.#.":5,"...###...#..#.":9}
        for text,want in cases.items():
            self.assertEqual(n.began([c=="#" for c in text],len(text)-1),want,text)

    def test_against_the_definition(self):
        rng = np.random.default_rng(1)
        for _ in range(300):
            v = rng.random(15)<.45
            v[13] = True
            ok = [k for k in range(14) if v[k] and "..." not in "".join("#" if q else "." for q in v[k:14])]
            self.assertEqual(n.began(v,14),min(ok))


class TestLists(Market):
    def test_by_brute_force(self):
        m,v = self.m,self.tags
        for window,least,misses in ((5,3,1),(5,4,1),(10,5,1),(1,1,1),(5,3,3)):
            want = {}
            for i in range(window+misses-1,len(self.shows)):
                if self.shows[i].day<n.START:
                    continue
                t = m.days.get_loc(self.shows[i].day)
                for q in v:
                    tag = v[q].tolist()
                    a = i-misses+1
                    out = tag[a-1] and sum(tag[a-window:a])>=least and not any(tag[a:i+1])
                    kept = tag[i-1] and sum(tag[i-window:i])>=least and tag[i]
                    if (out or kept) and self.f.ready[t,m.ids.get_loc(q)]:
                        want[i,q] = out
            x = n.lists(v,self.shows,m,self.f,window,least,misses)
            self.assertEqual({(r.stream,r.stock):r.gone for r in x.itertuples()},want)
            self.assertGreater(x.gone.sum(),30)
            self.assertGreater((~x.gone).sum(),100)

    def test_along_the_run(self):
        m = self.m
        for r in self.x.sample(60,random_state=2).itertuples():
            tag = self.tags[r.stock].to_numpy()
            a = n.began(tag,r.stream)
            days = [m.days.get_loc(w.day) for w in self.shows[a:r.stream+1]]
            path = m.last[days[0]:days[-1]+1,r.j]
            self.assertEqual((m.days[r.t],m.ids[r.j]),(self.shows[r.stream].day,r.stock))
            self.assertAlmostEqual(r.gain,m.last[r.t,r.j]/m.last[days[0],r.j]-1)
            self.assertAlmostEqual(r.fall,path[-1]/max(path)-1)
            self.assertEqual(r.age,sum(tag[a:r.stream]))

    def test_starts_in_july(self):
        self.assertGreaterEqual(self.x.day.min(),n.START)
        self.assertLess(self.shows[0].day,n.START)


class TestTonight(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.z,self.days,self.ids,self.kind = fake(T=120)
        write_tables(self.folder,self.z,self.days,self.ids)
        p = pd.read_csv(self.folder/"prices.csv",dtype={"stock_id":str})
        p.assign(adj_high=p.high,adj_low=p.low).to_csv(self.folder/"prices.csv",index=False)
        for target,name,value in ((s,"CACHE",self.folder),(r49,"CACHE",self.folder),(r39,"load_l3_themes",lambda: ({},{},{}))):
            patch = mock.patch.object(target,name,value)
            patch.start()
            self.addCleanup(patch.stop)
        self.m,self.f = build(self.z,self.days,self.ids,self.kind)
        self.t = n.tonight(self.m,self.f)

    def test_prices_through_tonight(self):
        m,z = self.m,self.z
        self.assertEqual(set(self.t),set(n.TRAITS)-{"gain","fall","age"})
        for t in (75,90,119):
            for j in range(1,len(m.ids)):
                last = m.last[:t+1,j]
                self.assertAlmostEqual(self.t["r1"][t,j],last[-1]/last[-2]-1)
                self.assertAlmostEqual(self.t["r5"][t,j],last[-1]/last[-6]-1)
                self.assertAlmostEqual(self.t["r20"][t,j],last[-1]/last[-21]-1)
                self.assertAlmostEqual(self.t["ma5"][t,j],last[-1]/last[-5:].mean()-1)
                self.assertAlmostEqual(self.t["bias"][t,j],last[-1]/last[-20:].mean()-1)
                self.assertAlmostEqual(self.t["top60"][t,j],last[-1]/np.nanmax(z["high"][t-59:t+1,j])-1)
                self.assertEqual(self.t["broke"][t,j],float(last[-1]<np.nanmin(z["low"][t-10:t,j])))
        self.assertTrue(0<np.nanmean(self.t["broke"][70:])<.5)

    def test_chips_are_a_day_old(self):
        x = pd.read_csv(self.folder/"inst.csv",dtype={"stock_id":str},parse_dates=["trade_date"])
        x.loc[x.trade_date==self.days[100],["foreign_net","trust_net"]] = 9e9
        x.to_csv(self.folder/"inst.csv",index=False)
        again = n.tonight(self.m,self.f)
        there = self.ids.isin(x.stock_id[x.trade_date==self.days[100]]) & np.isfinite(self.t["foreign5"][101])
        self.assertGreater(there.sum(),30)
        for k in ("foreign5","trust5"):
            np.testing.assert_allclose(again[k][:101],self.t[k][:101])
            self.assertTrue((again[k][101,there]>self.t[k][101,there]+1).all())

    def test_the_shared_folder_is_restored(self):
        self.assertNotEqual(r39.CACHE,self.folder)


class TestPlaces(unittest.TestCase):
    def test_by_hand(self):
        np.testing.assert_allclose(n.place([3,1,2,4,5]),[50,0,25,75,100])
        np.testing.assert_allclose(n.place([1,1,2]),[25,25,100])
        np.testing.assert_allclose(n.place([7,np.nan,9]),[0,np.nan,100])
        np.testing.assert_allclose(n.place([0,0,0]),[50,50,50])
        self.assertTrue(np.isnan(n.place([4,np.nan])).all())

    def test_the_list_averages_fifty(self):
        rng = np.random.default_rng(3)
        for size in range(2,9):
            self.assertAlmostEqual(n.place(rng.integers(0,4,size)).mean(),50)

    def test_only_evenings_with_both(self):
        x = pd.DataFrame(dict(stream=[1,1,2,2,3,3,3],gone=[True,False,True,True,False,False,True]))
        self.assertEqual(n.split(x).stream.tolist(),[1,1,3,3,3])

    def test_lottery_against_every_possible_draw(self):
        rng = np.random.default_rng(5)
        p = np.round(rng.random((9,2))*100)
        p[4,1] = np.nan
        stream = np.array([1,1,1,2,2,2,2,3,3])
        gone = np.array([1,0,0,1,1,0,0,0,1],bool)
        own,luck = n.lottery(p,gone,stream,60_000)
        np.testing.assert_allclose(own,np.nanmean(p[gone],axis=0))
        every = [np.nanmean(p[[a,*b,c]],axis=0) for a in range(3) for b in itertools.combinations(range(3,7),2) for c in (7,8)]
        self.assertEqual(len(every),36)
        for k in range(2):
            v = np.array(every)[:,k]
            self.assertAlmostEqual(luck[:,k].mean(),v.mean(),delta=.3)
            for q in np.unique(v.round(6)):
                self.assertAlmostEqual((np.abs(luck[:,k]-q)<1e-6).mean(),(np.abs(v-q)<1e-6).mean(),delta=.01)


class TestExits(Market):
    def traits(self, seed):
        rng = np.random.default_rng(seed)
        y = self.x.copy()
        for k in n.TRAITS:
            y[k] = rng.integers(0,2,len(y)) if k in n.SHARES else rng.normal(size=len(y))
        return y

    def test_finds_what_was_planted(self):
        y = self.traits(1)
        y.loc[y.gone,"r1"] -= 1.5
        with mock.patch.object(n,"TOP",self.tags.sum().idxmax()):
            d,table = n.exits(y,2000)
        d = d.set_index("key")
        self.assertEqual(d.index[d.found].tolist(),["r1"])
        self.assertLess(d.place["r1"],35)
        self.assertLess(d.own["r1"],d.rest["r1"])
        g = table[table.gone]
        self.assertAlmostEqual(d.place["r1"],g.place_r1.mean())
        self.assertEqual(d.events["r1"],len(g))
        self.assertTrue((table.groupby("stream").gone.nunique()==2).all())
        cut = g.day.iloc[len(g)//2]
        self.assertAlmostEqual(d.early["r1"],g.place_r1[g.day<cut].mean())
        self.assertAlmostEqual(d.late["r1"],g.place_r1[g.day>=cut].mean())

    def test_each_condition_is_needed(self):
        y = self.traits(2)
        top = y.stock[y.gone].value_counts().index[0]
        y.loc[y.gone & (y.stock==top),"r5"] -= 50                                    # only the stock that is taken out afterwards
        cut = y.day[y.gone].iloc[int(y.gone.sum())//2]
        y.loc[y.gone & (y.day<cut),"r20"] -= 50                                      # only the first half ...
        y.loc[y.gone & (y.day>=cut),"r20"] += .3                                     # ... and a little the other way later
        with mock.patch.object(n,"TOP",top):
            d = n.exits(y,1000)[0].set_index("key")
        self.assertFalse(d.found[["r5","r20"]].any())
        self.assertFalse(d.alone["r5"])
        self.assertTrue(d.firm["r20"] and not d.halves["r20"])

    def test_one_stock_alone_is_not_enough(self):
        rng,rows = np.random.default_rng(4),[]
        for i in range(160):
            out = "A" if i%2 else rng.choice(list("BCD"))
            for q in "ABCD":
                v = {k:float(rng.integers(0,2)) if k in n.SHARES else rng.normal() for k in n.TRAITS}
                v["r5"] -= 20*(q==out=="A")                                          # A leaves the list when it is weak, the others at random
                rows.append(dict(stream=i,day=pd.Timestamp("2025-07-01")+pd.Timedelta(days=i),stock=q,gone=q==out,**v))
        x = pd.DataFrame(rows)
        with mock.patch.object(n,"TOP","A"):
            d = n.exits(x,1000)[0].set_index("key").loc["r5"]
        self.assertTrue(d.firm and d.halves)
        self.assertFalse(d.alone or d.found)
        self.assertAlmostEqual(d.without_place,50,delta=8)
        with mock.patch.object(n,"TOP","none"):
            self.assertTrue(n.exits(x,1000)[0].set_index("key").found["r5"])

    def test_pure_chance_rarely_passes(self):
        firm = 0
        for seed in range(60):
            z = n.ranked(self.traits(100+seed),300)[2]
            firm += (z.z.abs()>z.limit).any()
        self.assertLess(firm,10)                                                     # five percent of sixty is three
        self.assertGreater(firm,0)

    def test_shares_are_means(self):
        y = self.traits(3)
        d = n.exits(y,200)[0].set_index("key")
        z = n.split(y)
        self.assertAlmostEqual(d.own["broke"],z.broke[z.gone].mean())
        self.assertAlmostEqual(d.rest["r1"],z.r1[~z.gone].median())


class TestExplanations(Market):
    """Added after the results."""
    def test_by_move(self):
        x = pd.DataFrame(dict(r1=[-.07,-.05,-.03,-.0301,-.01,0,.0099,.01,.03,.05,.0949,.095,.1,np.nan],gone=[True]*7+[False]*7))
        d = n.by_move(x)
        self.assertEqual(d.times.tolist(),[1,2,1,3,1,1,2,2])
        self.assertEqual(d.gone.tolist(),[1,2,1,3,0,0,0,0])
        self.assertEqual(d.share.tolist(),[100]*4+[0]*4)
        self.assertEqual(sum(a==b for (_,a,_),(b,_,_) in zip(n.MOVES,n.MOVES[1:])),len(n.MOVES)-1)      # no hole and no overlap

    def test_the_evening_before(self):
        rng = np.random.default_rng(6)
        traits = {k:rng.normal(size=self.m.c.shape) for k in n.EARLIER}
        x = self.x.assign(**{k:a[self.x.t,self.x.j] for k,a in traits.items()})
        d = n.evening_before(x,traits,50).set_index(["when","key"]).place
        for when,back in (("當晚",0),("前一個交易日",1)):
            for k in ("r1","top60"):
                got = []
                for i,g in x.groupby("stream"):
                    if g.gone.any() and not g.gone.all():
                        v = [traits[k][t-back,j] for t,j in zip(g.t,g.j)]
                        got += [100*sum(w<v[a] for w in v)/(len(v)-1) for a in np.flatnonzero(g.gone)]
                self.assertAlmostEqual(d[when,k],np.mean(got))

    def test_when_the_tag_came_back(self):
        text = {"a":"##.#............","b":"###..........###","c":"###...........##","d":"############...."}
        tags = pd.DataFrame({k:[c=="#" for c in v] for k,v in text.items()})
        rows = [("a",2,True),("a",4,True),("a",1,False),("b",3,True),("c",3,True),("d",12,True),("d",11,False)]
        x = pd.DataFrame(rows,columns=["stock","stream","gone"])
        self.assertEqual(n.away(x,tags).tolist(),[1,11,0,10,11,0,0])                 # ten streams away still counts as back; too recent is unknown

    def test_lasting_by_brute_force(self):
        x = self.x.assign(r1=self.m.day[self.x.t,self.x.j],top60=self.f.top60[self.x.t,self.x.j])
        k = n.away(x,self.tags)
        d = n.lasting(x,self.tags,200)
        self.assertEqual(d.events.sum(),(k>0).sum())
        self.assertTrue((d.events>5).all())
        for r,(low,high,_) in zip(d.itertuples(),n.AWAY):
            got = []
            for i in x.stream.unique():
                g = x[x.stream==i]
                mine,kept = g.r1[(k[g.index]>=low) & (k[g.index]<=high)],g.r1[~g.gone]
                if len(mine) and len(kept):
                    v = [*mine,*kept]
                    got += [100*(sum(w<a for w in v)+.5*(sum(w==a for w in v)-1))/(len(v)-1) for a in mine]
            self.assertEqual(r.compared,len(got))
            self.assertAlmostEqual(r.place,np.mean(got))

    def test_full_titles_and_new_names(self):
        tags = pd.DataFrame({k:[c=="#" for c in v] for k,v in {"a":"###..","b":"..##.","c":"#..##"}.items()})
        d = n.crowded(pd.DataFrame(dict(stream=[0,1,2,3,4,3])),tags,[3])
        self.assertEqual(d.full.tolist(),[False,False,False,True,False,True])
        self.assertEqual(d.fresh.tolist(),[False,False,True,True,False,True])

    def test_kinds_of_tags(self):
        d = n.comings(self.tags,self.shows,self.m).set_index("kind")
        want = {}
        for i,w in enumerate(self.shows):
            if w.day<n.START:
                continue
            for q in w.stocks:
                seen = [q in z.stocks for z in self.shows[max(0,i-20):i]]
                kind = "照樣標著" if seen[-1] else "標回來" if any(seen) else "新出現"
                want.setdefault(kind,[]).append(self.m.day[self.m.days.get_loc(w.day),self.m.ids.get_loc(q)])
        for kind,v in want.items():
            v = np.array(v)[np.isfinite(v)]
            self.assertEqual(d.times[kind],len(v))
            self.assertAlmostEqual(d.r1[kind],np.median(v))
            self.assertAlmostEqual(d["up"][kind],100*np.mean(v>0))
            self.assertAlmostEqual(d["limit"][kind],100*np.mean(v>=.095))


class TestAfterwards(Market):
    def test_by_brute_force(self):
        m,f = self.m,self.f
        for h,back in ((20,False),(5,False),(20,True)):
            d = n.afterwards(self.x,self.tags,self.shows,m,f,h,back)
            self.assertGreater(len(d),30)
            banned = lambda i: m.ids.isin([q for w in self.shows[max(0,i-20):i+1] for q in w.stocks])
            enough = lambda r: r.gone and r.t+1+h<len(m.days) and np.isfinite(m.o[r.t+1,r.j]) and len(s.look_alikes(m,f,r.t,r.j,banned(r.stream)))>=3
            self.assertEqual(len(d),sum(enough(r) for r in self.x.itertuples()))
            for r in d.sample(25,random_state=1).itertuples():
                t,j = m.days.get_loc(self.shows[r.stream].day),m.ids.get_loc(r.stock)
                end = t+1+h
                if back:
                    for w in self.shows[r.stream+1:]:
                        if r.stock in w.stocks:
                            end = min(end,m.days.get_loc(w.day)+1)
                            break
                self.assertEqual(r.days,end-t-1)
                price = lambda k: 100*(m.exit[end,k]/m.o[t+1,k]-1)
                recent = {q for w in self.shows[max(0,r.stream-20):r.stream+1] for q in w.stocks}
                peers = s.look_alikes(m,f,t,j,m.ids.isin(recent))
                self.assertEqual(r.peers.split(),list(m.ids[peers]))
                self.assertFalse(recent & set(r.peers.split()))
                kept = [q for q in self.shows[r.stream].stocks if q in self.shows[r.stream-1].stocks and sum(q in w.stocks for w in self.shows[r.stream-5:r.stream])>=3]
                kept = [q for q in kept if f.ready[t,m.ids.get_loc(q)] and np.isfinite(m.o[t+1,m.ids.get_loc(q)])]
                self.assertEqual(sorted(r.stays.split()),sorted(kept))
                self.assertAlmostEqual(r.own,price(j))
                self.assertAlmostEqual(r.peer,np.mean([price(k) for k in peers]))
                self.assertAlmostEqual(r.etf,price(m.etf))
                self.assertAlmostEqual(r.gap,r.own-r.peer)
                if kept:
                    self.assertAlmostEqual(r.gap_stay,r.own-np.mean([price(m.ids.get_loc(q)) for q in kept]))

    def test_line(self):
        d = n.afterwards(self.x,self.tags,self.shows,self.m,self.f)
        d.loc[d.index[:4],["stay","gap_stay"]] = np.nan
        q = n.after_line(d,"x",20)
        mean,_,low,high = s.interval(d.gap,d.month)
        self.assertEqual((q["events"],q["stay_events"]),(len(d),int(d.stay.notna().sum())))
        np.testing.assert_allclose((q["gap"],q["low"],q["high"]),(mean,low,high))
        z = d[d.stay.notna()]
        np.testing.assert_allclose((q["gap_stay"],q["stay_low"],q["stay_high"]),np.array(s.interval(z.gap_stay,z.month))[[0,2,3]])
        self.assertAlmostEqual(q["weaker"],100*np.mean(d.own<d.peer))

    def test_every_reading_is_listed(self):
        main,a = n.follow_up(self.x,self.tags,self.shows,self.m,self.f,[int(self.x.stream[self.x.gone].iloc[0])])
        self.assertEqual(len(a),10)
        a = a.set_index("way")
        self.assertEqual(a.events["主要算法"],len(main))
        self.assertLess(a.events["拿掉標題快寫滿的晚上"],len(main))
        self.assertLess(a.events["前 5 場有 4 場標"],len(main))
        self.assertGreater(a.events["前一場有標就算"],len(main))
        self.assertGreater(a.events["改看 5 日"],a.events["改看 40 日"])

    def test_nothing_later_is_used_to_choose(self):
        z,days,ids,kind = self.raw
        cut = 180
        rng = np.random.default_rng(8)
        other = {k:np.where((np.arange(len(days))>cut)[:,None] & np.isfinite(v),v*rng.uniform(.5,1.5,v.shape),v) for k,v in z.items()}
        m,f = build(other,days,ids,kind)
        shows = [w if self.m.days.get_loc(w.day)<=cut else SimpleNamespace(video=w.video,day=w.day,stocks=list(rng.choice(ids[1:15],4,replace=False)),unknown=[]) for w in self.shows]
        tags = n.tagged(shows,{w.video:"" for w in shows},{})[0]
        a,b = (q[q.t<=cut].reset_index(drop=True) for q in (self.x,n.lists(tags,shows,m,f)))
        pd.testing.assert_frame_equal(a,b)
        a = n.afterwards(self.x,self.tags,self.shows,self.m,self.f,5)
        b = n.afterwards(n.lists(tags,shows,m,f),tags,shows,m,f,5)
        a,b = (q[q.day<days[cut]] for q in (a,b))                                    # on the last evening the next open may no longer be buyable
        self.assertGreater(len(a),15)
        self.assertEqual(a.peers.tolist(),b.peers.tolist())


class TestWhole(Market):
    def purchases(self, count=60, seed=3):
        rng,rows = np.random.default_rng(seed),[]
        days = [self.m.days.get_loc(w.day) for w in self.shows]
        for i in np.sort(rng.integers(3,len(days),count)):
            sid = rng.choice(self.m.ids[1:20])                                       # some are never tagged at all
            t = days[i]
            rows.append(dict(stock=sid,name=sid,day=self.m.days[t-rng.integers(0,4)],shown=self.m.days[t],part="9 月以前"))
        x = pd.DataFrame(rows)
        return x.assign(t=self.m.days.get_indexer(x.day),j=self.m.ids.get_indexer(x.stock))

    def test_when_it_is_gone(self):
        v = [c=="#" for c in "##.#..##...#"]
        self.assertEqual([n.left_out(v,i) for i in (0,2,3,8,10,11)],[2,4,4,9,None,None])
        self.assertEqual([n.left_out(v,i,3) for i in (0,7,8)],[10,10,None])
        self.assertEqual(n.left_out(v,3,2),5)

    def test_by_brute_force(self):
        m,f,x = self.m,self.f,self.purchases()
        days = [m.days.get_loc(w.day) for w in self.shows]
        kept = set()
        for misses,member in ((1,False),(3,False),(1,True)):
            d = n.whole(x,self.tags,self.shows,m,f,misses,member)
            self.assertEqual(len(d),len(x))
            self.assertGreater((d.status=="ok").sum(),40)
            kept |= set(d.done[d.status=="ok"].astype(bool))
            for r,q in zip(d.itertuples(),x.itertuples()):
                if r.status not in ("ok","few look-alikes"):
                    self.assertTrue(np.isnan(r.own))
                    continue
                buy = m.days.get_loc(q.day) if member else m.days.get_loc(q.shown)+1
                look = m.days.get_loc(q.day)-1 if member else m.days.get_loc(q.shown)
                first = next(i for i,t in enumerate(days) if t>=m.days.get_loc(q.day if member else q.shown))
                price = m.c[buy] if member else m.o[buy]
                count,end = 0,None
                for i in range(first+1,len(days)):
                    count = 0 if q.stock in self.shows[i].stocks else count+1
                    if count==misses:
                        end = days[i]+1
                        break
                done = end is not None and end<len(m.days)
                self.assertEqual(bool(r.done),done)
                value = m.exit[end] if done else m.last[-1]
                self.assertEqual(r.days,(end if done else len(m.days)-1)-buy)
                last = first-1 if member else first
                recent = {k for w in self.shows[max(0,last-20):last+1] for k in w.stocks}
                peers = [k for k in s.look_alikes(m,f,look,q.j,m.ids.isin(recent)) if np.isfinite(price[k])]
                self.assertEqual(r.peers.split(),[m.ids[k] for k in peers])
                self.assertEqual(r.status=="ok",len(peers)>=3)
                self.assertAlmostEqual(r.own,100*(value[q.j]/price[q.j]-1))
                if r.status=="ok":
                    self.assertAlmostEqual(r.gap,r.own-np.mean([100*(value[k]/price[k]-1) for k in peers]))
                else:
                    self.assertTrue(np.isnan(r.gap))
                self.assertAlmostEqual(r.etf,100*(value[m.etf]/price[m.etf]-1))
                self.assertAlmostEqual(r.net,100*s.net(r.own/100))
        self.assertEqual(kept,{True,False})                                           # some are still tagged when the prices end

    def test_members_do_not_know_that_evenings_title(self):
        m,f,checked = self.m,self.f,0
        for i in range(25,len(self.shows)):
            t = m.days.get_loc(self.shows[i].day)
            old,new = (n.known_names(self.tags,m,k) for k in (i-1,i))
            for j in range(1,20):
                a,b = (s.look_alikes(m,f,t-1,j,q) for q in (old,new))
                if f.ready[t-1,j] and np.isfinite(m.c[t,j]) and len(a)==5 and set(a)!=set(b) and np.isfinite(m.c[t,a]).all():
                    x = pd.DataFrame([dict(stock=m.ids[j],name="",day=m.days[t],shown=m.days[t],part="",t=t,j=j)])
                    self.assertEqual(n.whole(x,self.tags,self.shows,m,f,member=True).peers[0].split(),list(m.ids[a]))
                    checked += 1
        self.assertGreater(checked,10)

    def test_line(self):
        d = n.whole(self.purchases(),self.tags,self.shows,self.m,self.f)
        q,z = n.whole_line(d,"x"),d[d.status=="ok"]
        self.assertEqual(q["trades"],len(z))
        self.assertEqual(q["open"],int((z.done==False).sum()))
        np.testing.assert_allclose((q["gap"],q["low"],q["high"]),np.array(s.interval(z.gap,z.month))[[0,2,3]])
        self.assertAlmostEqual(q["over_etf"],(z.net-z.etf).mean())
        self.assertEqual(q["every"],int(d.own.notna().sum()))
        self.assertAlmostEqual(q["every_net"],d.net.mean())


class TestProof(unittest.TestCase):
    def test_by_hand(self):
        days = pd.bdate_range("2026-01-01",periods=12)
        shows = [SimpleNamespace(day=d) for d in days]
        tags = pd.DataFrame({"1":[c=="#" for c in ".##..##....."],"2":[c=="#" for c in "#...........  "[:12]]})
        slips = pd.DataFrame([(days[1],"1","甲","buy"),(days[2],"1","甲","add"),(days[6],"1","甲","half"),(days[7],"1","甲","out"),(days[9],"2","乙","half")],columns=["day","stock","name","act"])
        holds = pd.DataFrame([(days[4],"1","甲")],columns=["day","stock","name"])
        d = n.proof(tags,shows,slips,holds).sort_values("day").reset_index(drop=True)
        self.assertEqual(d.what.tolist(),["續抱","賣一半","出清","賣一半"])
        self.assertEqual(d.tags.tolist()[:3],["##.","##..#","##..##"])
        self.assertEqual(d.longest.tolist()[:3],[1,2,2])
        self.assertEqual(d.held.tolist()[:3],[(days[k]-days[1]).days for k in (4,6,7)])
        self.assertTrue(np.isnan(d.held[3]))                                          # sold, but the purchase was never shown
        self.assertEqual((d.before[1],d.after[1]),("##..#","#....."))
        self.assertTrue(d.silent.isna().all())                                        # fewer than twelve streams so far

    def test_silence_after_a_sale(self):
        v = lambda text: np.array([c=="#" for c in text])
        self.assertIs(bool(n.silent(v("##"+"."*10),0)),True)                          # the evening itself and the next one do not matter
        self.assertIs(bool(n.silent(v("##"+"."*9+"#"),0)),False)
        self.assertIs(bool(n.silent(v("###"+"."*10),0)),False)
        self.assertIs(bool(n.silent(v("###"+"."*10),1)),True)
        self.assertIsNone(n.silent(v("##"+"."*9),0))

    def test_how_often_tags_fade_anyway(self):
        rng = np.random.default_rng(9)
        tags = pd.DataFrame({k:rng.random(60)<.12 for k in "abcdefgh"})
        want = [not tags[k][i+2:i+12].any() for k in tags for i in range(3,49) if tags[k][i-3:i].any()]
        d = n.fading(tags).iloc[0]
        self.assertEqual(d.times,len(want))
        self.assertAlmostEqual(d.silent,100*np.mean(want))
        self.assertTrue(0<d.silent<100)


class TestVerdict(unittest.TestCase):
    def test_gates(self):
        def v(found, high, stay, low):
            q = n.verdict(pd.DataFrame(dict(found=[found,False])),pd.DataFrame([dict(gap=-1,high=high,stay_high=stay),dict(gap=9,high=9,stay_high=9)]),pd.DataFrame([dict(gap=1,low=low),dict(gap=9,low=9)]))
            return q.passed.tolist()
        self.assertEqual(v(True,-.1,-.1,.1),[True,True,True])
        self.assertEqual(v(False,.1,-.1,-.1),[False,False,False])
        self.assertEqual(v(False,-.1,.1,0),[False,False,False])


class TestReport(unittest.TestCase):
    def test_matches_the_saved_results(self):
        """The committed report is what the saved results give; its own checks run on the way."""
        with tempfile.TemporaryDirectory() as folder:
            h.render(Path(folder)/"again")
            for kind in (".md",".html"):
                self.assertEqual((Path(folder)/("again"+kind)).read_text(encoding="utf8"),h.REPORT.with_suffix(kind).read_text(encoding="utf8"))

    def test_numbers_and_signs(self):
        self.assertEqual([h.show(k,v) for k,v in (("r1",-.0172),("gain",.184),("age",6.),("volume",.824),("broke",.052))],["−1.7%","+18.4%","6 場","0.82 倍","5%"])
        self.assertEqual(h.squares("#.#"),"■□■")

    def test_bars_follow_the_share(self):
        text = h.bars(pd.DataFrame(dict(move=["跌","漲停<"],times=[40,10],gone=[10,1],share=[25.,10.])))
        self.assertIn('title="跌：40 次裡 10 次沒標"',text)
        self.assertIn("漲停&lt;",text)
        self.assertEqual([float(q) for q in re.findall(r'<s style="width:([\d.]+)%',text)],[62.5,25.])        # the scale ends at forty percent

    def test_links_exist(self):
        text = h.REPORT.with_suffix(".md").read_text(encoding="utf8")
        links = [q for q in re.findall(r"\]\(([^)]+)\)",text) if not q.startswith("http")]
        self.assertGreater(len(links),8)
        for q in links:
            self.assertTrue((h.REPORT.parent/q).exists(),q)


if __name__=="__main__":
    unittest.main()
