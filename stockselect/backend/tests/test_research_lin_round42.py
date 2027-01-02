"""Round 42: every account buys only from its own list, sells by the rule fixed in the design, and is judged by the written gates."""
import research  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
import numpy as np
import pandas as pd
import research_lin_round42 as n
from research_lin_round29_sim import book


def after(buy, sold):
    """Net return in the project's cost model."""
    return sold*.999/(buy*1.001)-.006-1


def market(days=60, stocks=6, start="2017-01-02"):
    """Flat prices at 100 that everybody can trade; tests bend single cells."""
    index = pd.bdate_range(start,periods=days)
    flat = lambda v=100.: np.full((days,stocks),v)
    ids = pd.Index([str(2301+k) for k in range(stocks)])
    m = SimpleNamespace(days=index,ids=ids,name=pd.Series(["名"+s for s in ids],index=ids),close=flat(),blank=np.zeros((days,stocks),int),above=np.ones(days,bool),weak=np.zeros(days,bool),t0=2)
    m.arrays = (flat(),flat(101.),flat(99.),np.ones((days,stocks),bool),np.ones((days,stocks),bool))
    return m


def listed(m, *lists):
    """Sheet from plain lists of (day, [stocks in buying order])."""
    rows = [(s,t*len(m.ids)+j,len(a)-k) for s,q in enumerate(lists) for t,a in q for k,j in enumerate(a)]
    return n.sheet(m,*map(np.array,zip(*rows)))


class Lists(unittest.TestCase):
    def test_sheet_keeps_each_buying_order(self):
        t,order = listed(market(),[(5,[3,1,0]),(9,[2])],[(5,[0,4,3])])
        self.assertEqual(list(zip(t.i,t.j)),[(5,0),(5,1),(5,3),(5,4),(9,2)])
        self.assertEqual(order.tolist(),[[1,2,3,0,1],[3,0,1,2,0]])
        self.assertEqual((t.stock[2],t.name[2],t.day[4]),("2304","名2304",market().days[9]))

    def test_lots_follow_the_same_rules_as_picking_one_list_at_a_time(self):
        rng = np.random.default_rng(5)
        m = market(80,14)
        m.hot,m.buyable,m.easy,m.window = (rng.random(m.close.shape)<.93),np.ones(m.close.shape,bool),rng.random(m.close.shape)<.95,range(3,70)
        for top,fill in ((3,"buyable"),(3,"easy"),(1,"buyable")):
            s,code,place = n.lots(m,top,fill,5)
            for k in range(5):
                def score(t, pool):
                    every = np.flatnonzero(m.hot[t] & getattr(m,fill)[t+1])
                    return np.random.default_rng([n.SEED,t]).random((5,len(every)))[k,np.searchsorted(every,pool)]
                rows = n.p.choose(m,score,top,fill)
                self.assertGreater(len(rows),5)
                self.assertEqual(code[s==k].tolist(),[t*14+j for t,a,_ in rows for j in a])
                self.assertEqual(place[s==k].tolist(),list(range(top,0,-1))*len(rows))
            self.assertGreater(len({tuple(code[s==k]) for k in range(5)}),4)

    def test_row_zero_is_his_taste(self):
        rng = np.random.default_rng(6)
        m = market(80,14)
        m.hot,m.buyable,m.easy,m.window = (rng.random(m.close.shape)<.93),np.ones(m.close.shape,bool),rng.random(m.close.shape)<.95,range(3,70)
        m.traits = {k:rng.random(m.close.shape) for k in n.p.WEIGHTS}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(n,"CACHE",Path(d)), mock.patch.object(n.p,"load",return_value=m):
            for top,fill,luck in ((3,"easy",2),(1,"buyable",3)):
                n.prepare(("2017-26",top,fill,luck))
                t,order = pd.read_pickle(Path(d)/f"2017-26_{top}_{fill}.pkl")
                his = n.p.choose(m,n.p.scorer(m,"taste"),top,fill)
                on = t[order[0]>0].assign(place=order[0][order[0]>0]).sort_values(["i","place"],ascending=[True,False])
                self.assertEqual(list(zip(on.i,on.j)),[(d,j) for d,a,_ in his for j in a])
                self.assertEqual((len(order),order.max()),(luck+1,top))
                self.assertEqual((order[1:]>0).sum(),len(n.lots(m,top,fill,luck)[0]))
        self.assertEqual({(k,top,fill) for k,top,fill,_ in n.SHEETS},{(k,v[3],v[4]) for q in n.WAYS.values() for s,v in q.items() for k in (n.LABEL if s=="main" else [n.FULL])})
        self.assertEqual({q[3] for q in n.SHEETS if q[1:3]==(3,"buyable")},{n.N})


class Selling(unittest.TestCase):
    def one(self, m, rule, on, i=5, j=0):
        t,paths = n.sell(m,listed(m,[(i,[j])])[0],rule,on)
        return t.iloc[0],paths[0]

    def test_fixed_days_ignores_falls_and_the_market(self):
        m = market()
        o,h,l,*_ = m.arrays
        o[6,0],o[26,0],m.close[10,0],l[10,0],m.weak[8] = 90.,130.,50.,50.,True
        t,path = self.one(m,n.DAYS,False)
        self.assertEqual((t.entry,t.exit,t.hold_days,t.reason),(6,26,21,"time"))
        self.assertAlmostEqual(t.ret,after(90,130))
        self.assertAlmostEqual(path[4]-1,after(90,50))

    def test_official_sale_follows_the_highest_close(self):
        m = market()
        o,h,l,*_ = m.arrays
        m.close[8:15,0],h[8:15,0],l[9:15,0],o[9:15,0] = 200.,260.,190.,200.
        m.close[12,0] = 170.1                                              # not yet 15% below 200
        m.close[14,0],o[15,0],l[15:,0] = 170.,165.,160.
        t,_ = self.one(m,n.OFFICIAL,True)
        self.assertEqual((t.exit,t.reason),(15,"trail_exit"))
        self.assertAlmostEqual(t.ret,after(100,165))

    def test_official_stop_and_market_exit(self):
        m = market()
        l = m.arrays[2]
        l[9,0] = 80.
        t,_ = self.one(m,n.OFFICIAL,True)
        self.assertEqual((t.exit,t.reason),(9,"stop"))
        self.assertAlmostEqual(t.ret,after(100,100.1*.8))
        m = market()
        m.weak[12],m.arrays[0][13,0] = True,97.
        self.assertEqual(tuple(self.one(m,n.OFFICIAL,True)[0][["exit","reason"]]),(13,"bear_exit"))
        t,path = self.one(m,n.OFFICIAL,False)                              # without the market rules it is simply held
        self.assertEqual((t.closed,t.exit,len(path)),(False,59,54))

    def test_what_can_be_sold_follows_the_limit_of_its_time(self):
        index = pd.DatetimeIndex(["2015-05-04","2015-05-05","2015-07-01","2015-07-02","2015-07-03"])
        ids = [str(2301+k) for k in range(4)]
        table = lambda v: pd.DataFrame(v,index=index,columns=ids,dtype=float)
        c = table([[100]*4,[93,93,93,100],[100]*4,[93,90,90,100],[93,90,90,100]])
        h = c.copy()
        h.iloc[1,1] = h.iloc[3,2] = 99.
        c.iloc[4,3] = np.nan
        vol = table([[1e6]*4]*5)
        vol.iloc[1,3] = 0
        b = SimpleNamespace(index=index,c=c,o=c.copy(),h=h,l=c.copy(),vol=vol,amt=vol*c)
        flags = pd.DataFrame(dict(core=[True,False,True,True,False],X_dual60=[False,True,False,False,False]),index=index)
        base = SimpleNamespace(days=index,ids=pd.Index(ids),buyable=np.arange(20).reshape(5,4)%2==0)
        with mock.patch.object(n.p,"load",return_value=base), mock.patch.object(n.pd,"read_pickle",return_value=dict(dates=index,flags=flags,t0=np.int64(1))), \
             mock.patch.object(n.r.pf.data,"load",return_value=(b,None)):
            m = n.load("2012-16")
        sellable = m.arrays[4]
        self.assertEqual(sellable[1].tolist(),[False,True,False,False])
        self.assertEqual(sellable[3].tolist(),[True,False,True,True])
        self.assertIs(m.arrays[3],base.buyable)
        self.assertEqual((m.blank[3].tolist(),m.blank[4].tolist()),([0]*4,[0,0,0,1]))
        self.assertEqual((m.above.tolist(),m.weak.tolist(),m.t0),(flags.core.tolist(),flags.X_dual60.tolist(),1))


class Accounts(unittest.TestCase):
    def test_each_account_uses_only_its_own_list(self):
        m = market()
        o = m.arrays[0]
        o[26] = [110.,120.,90.,150.,100.,100.]
        t,order = listed(m,[(5,[0,1,2])],[(5,[2])],[(5,[3,0]),(6,[1])])
        t,paths = n.sell(m,t,n.DAYS,False)
        o[27] = 100.
        eq,filled,got = n.measure(m,t,paths,order,2,[("all","2017-01-04","2018-01-01")])
        took = [[f"{a}{b}" for a,b,k in zip(t.i,t.j,row) if k] for row in filled]
        self.assertEqual(took,[["50","51"],["52"],["50","53"]])            # two slots: the third pick has to wait
        self.assertEqual(got.entries.tolist(),[2,1,2])
        self.assertEqual(got.win.tolist(),[100,0,100])
        self.assertAlmostEqual(got.average[0],50*(after(100,110)+after(100,120)))
        self.assertAlmostEqual(got.total[1],50*after(100,90))
        self.assertAlmostEqual(eq[2,-1],1+.5*(after(100,150)+after(100,110)))
        self.assertEqual(got.held.tolist(),[21,21,21])
        self.assertAlmostEqual(got.exposure[1],100*np.mean(np.r_[np.zeros(4),.5*paths[2]/(.5+.5*paths[2]),np.zeros(33)]))

    def test_trades_are_counted_where_they_start(self):
        m = market()
        t,order = listed(m,[(5,[0]),(30,[1])])
        t,paths = n.sell(m,t,n.DAYS,False)
        cut = str(m.days[20].date())
        got = n.measure(m,t,paths,order,2,[("a","2017-01-04",cut),("b",cut,"2018-01-01")])[2]
        self.assertEqual(got.entries.tolist(),[1,1])
        self.assertEqual(got.segment.tolist(),["a","b"])

    def test_one_mask_per_account_equals_separate_runs(self):
        rng = np.random.default_rng(8)
        k = 60
        t = pd.DataFrame(dict(j=rng.integers(0,12,k),entry=np.sort(rng.integers(2,40,k))))
        paths = [np.cumprod(rng.normal(1.002,.03,rng.integers(1,15))) for _ in range(k)]
        ranks,mask = rng.random((5,k)),rng.random((5,k))<.5
        both = book(t,paths,ranks,1,60,3,mask)
        for s in range(5):
            alone = book(t,paths,ranks[s:s+1],1,60,3,mask[s])
            np.testing.assert_array_equal(both[0][s],alone[0][0])
            np.testing.assert_array_equal(both[1][s],alone[1][0])
        np.testing.assert_array_equal(book(t,paths,ranks,1,60,3,np.ones(k,bool))[0],book(t,paths,ranks,1,60,3,np.ones((5,k),bool))[0])
        self.assertTrue((both[1]<=mask).all())

    def test_years_compound_to_the_whole(self):
        days = pd.DatetimeIndex(["2016-12-30","2017-06-01","2017-12-29","2018-01-02","2018-12-28","2019-01-02"])
        y = n.yearly(SimpleNamespace(days=days,t0=1),np.array([[1.,1.5,1.2,1.1,1.8,.9],[2.,2.,2.,2.,2.,3.]]))
        self.assertEqual(list(y.columns),[2017,2018,2019])
        np.testing.assert_allclose(y.to_numpy(),[[20,50,-50],[0,0,50]])


class Cases(unittest.TestCase):
    def play(self, case, m, rows):
        """simulate() on a small market; random lists repeat his picks in reverse order."""
        t,order = listed(m,rows,*[[(d,a[::-1]) for d,a in rows]]*4)
        got = {}
        with mock.patch.object(n,"load",return_value=m), mock.patch.object(n.pd,"read_pickle",side_effect=lambda f: got.setdefault("file",f.name) and (t,order)), \
             mock.patch.object(n,"N",4), mock.patch.object(n,"FEW",2), mock.patch.object(n,"BATCH",2), mock.patch("builtins.print"):
            d,years,extra = n.simulate(case)
        return d,years,extra,got["file"]

    def test_official_accounts_wait_for_the_season_line(self):
        m = market(days=520)
        m.above[5] = False
        rows = [(5,[0,1]),(9,[2,3])]
        d,years,extra,name = self.play((n.FULL,"official","main"),m,rows)
        self.assertEqual(name,"2017-26_3_buyable.pkl")
        self.assertEqual(extra["bought"].stock.tolist(),["2303","2304"])
        self.assertEqual(sorted(d.seed.unique()),[0,1,2,3,4])
        self.assertEqual(set(d[d.segment==n.FULL].entries),{2})
        self.assertEqual(self.play((n.FULL,"days","main"),m,rows)[2]["bought"].stock.tolist(),["2301","2302","2303","2304"])
        self.assertEqual(self.play((n.FULL,"official","nomarket"),m,rows)[0].entries.tolist(),[4,4,4])
        self.assertEqual((len(years),extra["curve"].equity.iloc[0],extra["curve"].day.iloc[0]),(5,1.,m.days[1]))

    def test_settings_change_one_thing(self):
        m = market(days=520,stocks=30)
        rows = [(5+k,[3*k,3*k+1,3*k+2]) for k in range(9)]
        count = {}
        for name in ("main","five","twenty","easy","single"):
            d,years,extra,file = self.play((n.FULL,"days",name),m,rows)
            count[name] = d[(d.seed==0) & (d.segment==n.FULL)].entries.item()
            self.assertEqual(file,{"easy":"2017-26_3_easy.pkl","single":"2017-26_1_buyable.pkl"}.get(name,"2017-26_3_buyable.pkl"))
            if name=="main":                                               # one slot left on the fourth day: his first pick gets it
                self.assertEqual(extra["bought"].stock.iloc[-1],m.ids[9])
            else:
                self.assertEqual((sorted(d.seed.unique()),d.segment.unique().tolist(),years,extra),([0,1,2],[n.FULL],None,{}))
        self.assertEqual(count,dict(main=10,five=5,twenty=20,easy=10,single=10))
        self.assertEqual({w:sorted(k for k,v in q.items() if v[:2]!=q["main"][:2]) for w,q in n.WAYS.items()},dict(days=["hold10","hold60"],official=["nomarket"]))

    def test_trades_that_ran_through_missing_months_can_be_left_out(self):
        m = market(days=520)
        m.blank[:,0] = np.clip(np.arange(520)-9,0,10)                      # ten sessions without a price while it is held
        m.blank[:,1] = np.clip(np.arange(520)-9,0,9)
        m.blank[:,2] = 50                                                  # all of them before it was bought
        rows = [(5,[0,1,2])]
        self.assertEqual(self.play((n.FULL,"days","clean"),m,rows)[0].entries.tolist(),[2,2,2])
        self.assertEqual(self.play((n.FULL,"days","easy"),m,rows)[0].entries.tolist(),[3,3,3])

    def test_the_five_best_stocks_are_taken_out(self):
        m = market(days=520,stocks=8)
        gain = [101.,150.,140.,99.,130.,120.,160.,102.]
        m.arrays[0][26] = gain
        d,_,extra,_ = self.play((n.FULL,"days","main"),m,[(5,[0,1,2,3,4,5,6,7])])
        self.assertEqual(extra["without"].dropped.iloc[0],"、".join("名"+m.ids[j] for j in (6,1,2,4,5)))
        self.assertEqual(extra["without"].query("segment==@n.FULL").entries.item(),3)
        self.assertNotIn("without",self.play(("2012-16","days","main"),m,[(5,[0,1])])[2])


class MissingMonths(unittest.TestCase):
    def test_only_gaps_between_two_traded_months_count(self):
        m = market(days=110,stocks=4)                                      # January to June 2017
        month = m.days.month.to_numpy()
        c = pd.DataFrame(100.,index=m.days,columns=m.ids)
        c.iloc[month==3,0] = np.nan                                        # a hole
        c.iloc[month<=2,1] = np.nan                                        # listed in March
        c.iloc[month>=5,2] = np.nan                                        # gone since May
        c.iloc[np.flatnonzero(month==5)[1:],0] = np.nan                    # one day left in May
        m.blank = c.isna().cumsum().to_numpy()
        first = int(np.flatnonzero(month==3)[0])
        trades = pd.DataFrame(dict(stock=[m.ids[0]]*3,entry=[first-1,first-1,first+30]))
        paths = [np.ones(12),np.ones(9),np.ones(12)]                       # through eleven blanks, through eight, after the hole
        with mock.patch.object(n,"load",return_value=m), mock.patch.object(n.r.pf.data,"load",return_value=(SimpleNamespace(c=c),None)), \
             mock.patch.object(n.p.p,"candidates",return_value=(None,None,trades,paths,None)):
            months,touched = n.missing_months()
        self.assertEqual(months.to_numpy().tolist(),[["2301","名2301","2017-03"]])
        self.assertEqual((set(touched.trades),set(touched.touched),len(touched)),({3},{1},4))


class Season(unittest.TestCase):
    def test_days_are_split_by_the_season_line(self):
        m = market(days=40,stocks=9)
        m.above[6] = False
        m.hot,m.buyable,m.window = np.zeros((40,9),bool),np.ones((40,9),bool),range(2,39)
        m.hot[[5,6,7,30]] = True                                           # day 30 has no full window
        m.hot[7,:2] = False                                                # only seven to choose from
        m.o,m.exit,m.etf = np.full((40,9),100.),np.full((40,9),110.),(np.full(40,50.),np.full(40,52.))
        m.exit[26] = 130.
        empty = SimpleNamespace(**{**m.__dict__,"hot":np.zeros((40,9),bool)})
        with mock.patch.object(n,"load",side_effect=lambda k: m if k==n.FULL else empty):
            q = n.by_season().set_index(["period","above"])
        self.assertEqual(q.days.to_dict(),{("2017-23",False):1,("2017-23",True):1,("all",False):1,("all",True):1})
        self.assertAlmostEqual(q.net[("all",True)],100*n.p.net(.3))
        self.assertAlmostEqual(q.net[("all",False)],100*n.p.net(.1))
        self.assertAlmostEqual(q.etf[("all",True)],4)


class Judging(unittest.TestCase):
    def test_compare_counts_only_random_accounts(self):
        d = pd.DataFrame(dict(way="days",setting="main",segment=n.FULL,seed=range(5),cagr=[12.,10.,12.,14.,8.],mdd=[-30.,-20.,-25.,-40.,-35.],sharpe=1.,entries=9.,win=50.,average=1.,held=21.,exposure=70.))
        x = n.compare(d,pd.DataFrame(dict(cagr=[11.],mdd=[-33.]),index=[n.FULL])).iloc[0]
        self.assertEqual((x.cagr,x.beat,x.middle,x.mdd,x.mdd_middle,x.etf,x.etf_mdd,x.luck_over_etf),(12,50,11,-30,-30,11,-33,50))
        self.assertAlmostEqual(x.low,8.15)

    def table(self, **cells):
        rows = [dict(way=w,setting=s,segment=g,cagr=20.,etf=15.,mdd=-20.,etf_mdd=-30.,beat=99.) for w in n.WAYS
                for s,g in (*(("main",g) for g in (*n.PERIODS,n.FULL)),*((s,n.FULL) for s in n.WAYS[w] if s!="main"))]
        a = pd.DataFrame(rows).set_index(["way","setting","segment"])
        for (setting,seg,col),v in cells.get("cells",{}).items():
            a.loc[("days",setting,seg),col] = v
        return n.verdict(a.reset_index()).set_index("way")

    def test_verdict_needs_every_gate(self):
        self.assertTrue(self.table().passed.all())
        for cell,v,gate in ((("main",n.FULL,"beat"),97.4,"taste"),(("main","2012-16","cagr"),15.,"etf"),(("main","2017-23","cagr"),14.,"etf"),(("main","2024-26","cagr"),14.,"etf"),
                            (("main",n.FULL,"mdd"),-30.1,"risk"),(("five",n.FULL,"cagr"),15.,"settings"),(("twenty",n.FULL,"cagr"),14.,"settings"),(("easy",n.FULL,"cagr"),14.,"settings")):
            v = self.table(cells={cell:v})
            self.assertEqual((v.failed["days"],v.passed["days"],v.passed["official"]),(gate,False,True),cell)
        for name in ("single","hold10","hold60"):                          # described only
            self.assertTrue(self.table(cells={(name,n.FULL,"cagr"):0.}).passed.all())


if __name__=="__main__":
    unittest.main()
