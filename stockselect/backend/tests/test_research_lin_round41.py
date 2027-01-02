"""Round 41: pools and picks use only what was known after the close, and the comparison does what the design says."""
import research  # noqa: F401
import unittest
from types import SimpleNamespace
import numpy as np
import pandas as pd
import research_lin_round41 as n
from research_lin_round38 import net


def bars(start="2015-02-02", days=130, stocks=12, seed=3):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range(start,periods=days)
    ids = [f"{2301+k}" for k in range(stocks)]
    def frame(a):
        return pd.DataFrame(a,index=index,columns=ids)
    c = 50*np.exp(np.cumsum(rng.normal(0,.012,(days,stocks)),axis=0))
    o = c*np.exp(rng.normal(0,.004,c.shape))
    vol = rng.integers(2e6,9e6,c.shape).astype(float)
    b = SimpleNamespace(c=frame(c),o=frame(o),h=frame(np.maximum(o,c)*1.004),l=frame(np.minimum(o,c)*.996),vol=frame(vol),amt=frame(vol*c))
    return b,rng.integers(-900_000,900_000,c.shape).astype(float)


def shift(b, i, j, gain, flat=False, gap=None):
    """Make stock j close gain above the day before; later prices move along."""
    ratio = b.c.iloc[i-1,j]*(1+gain)/b.c.iloc[i,j]
    for f in (b.c,b.o,b.h,b.l):
        f.iloc[i:,j] *= ratio
    if gap is not None:
        b.o.iloc[i,j] = b.c.iloc[i-1,j]*(1+gap)
    if flat:
        for f in (b.o,b.h,b.l):
            f.iloc[i,j] = b.c.iloc[i,j]


class Data(unittest.TestCase):
    def test_surge_follows_the_limit_of_its_time(self):
        b,flow = bars()
        old,new = 70,100                                                   # 2015-05-11 and 2015-06-22
        self.assertTrue(b.c.index[old]<n.WIDER<=b.c.index[new])
        for i in (old,new):
            shift(b,i,0,.064)
            shift(b,i,1,.091)
            shift(b,i,2,.062)
        m = n.describe(b,flow,"2015-01-01","2016-01-01")
        self.assertEqual(list(m.hot[old,:3]),[True,True,False])
        self.assertEqual(list(m.hot[new,:3]),[False,True,False])

    def test_thin_or_new_stocks_stay_out(self):
        b,flow = bars()
        for j in range(4):
            shift(b,100,j,.095)
        b.amt.iloc[81:101,0] = 1.9e7
        b.c.iloc[45:51,1] = np.nan                                         # 54 bars in the last 60 days
        b.c.iloc[45:50,2] = np.nan                                         # 55 bars
        m = n.describe(b,flow,"2015-01-01","2016-01-01")
        self.assertEqual(list(m.hot[100,:4]),[False,False,True,True])

    def test_who_can_be_bought(self):
        b,flow = bars()
        shift(b,100,0,.0985,flat=True)                                     # locked at the limit all day
        shift(b,100,1,.0985,gap=.0985)                                     # opened there but traded lower
        shift(b,70,2,.0685,flat=True)                                      # the limit was 7% then
        shift(b,100,3,.0685,flat=True)
        b.o.iloc[100,4] = np.nan
        m = n.describe(b,flow,"2015-01-01","2016-01-01")
        self.assertEqual(list(m.buyable[100,:5]),[False,True,True,True,False])
        self.assertEqual(list(m.easy[100,:5]),[False,False,True,True,False])
        self.assertFalse(m.buyable[70,2])

    def test_every_trait_by_hand(self):
        b,flow = bars()
        shift(b,100,0,.095)
        m = n.describe(b,flow,"2015-01-01","2016-01-01")
        c,vol,amt = b.c.to_numpy(),b.vol.to_numpy(),b.amt.to_numpy()
        for i,j in ((100,0),(100,5),(90,7)):
            self.assertAlmostEqual(m.traits["amount"][i,j]/amt[i-19:i+1,j].mean(),1,places=10)
            self.assertAlmostEqual(m.traits["bias"][i,j],c[i,j]/c[i-19:i+1,j].mean()-1,places=10)
            self.assertEqual(m.traits["done"][i,j],float(c[i,j]>c[i-60:i,j].max()))
            self.assertAlmostEqual(m.traits["foreign5"][i,j],flow[i-5:i,j].sum()/vol[i-5:i,j].sum(),places=10)
        self.assertEqual(m.traits["done"][100,0],1.)

    def test_nothing_later_matters(self):
        b,flow = bars()
        a = n.describe(b,flow,"2015-01-01","2016-01-01")
        for f in (b.c,b.o,b.h,b.l,b.vol,b.amt):
            f.iloc[101:] *= 3
        flow[100:] = 5e8                                                   # chips of day 100 come out after the stream
        z = n.describe(b,flow,"2015-01-01","2016-01-01")
        for k in ("ready","hot","buyable","easy"):
            np.testing.assert_array_equal(getattr(a,k)[:101],getattr(z,k)[:101])
        for k in a.traits:
            np.testing.assert_allclose(a.traits[k][:101],z.traits[k][:101],rtol=1e-12)
        flow[99] = 5e8
        self.assertFalse(np.allclose(n.describe(b,flow,"2015-01-01","2016-01-01").traits["foreign5"][100],a.traits["foreign5"][100]))

    def test_window_keeps_the_account_period(self):
        b,flow = bars()
        m = n.describe(b,flow,b.c.index[20].date(),b.c.index[60].date())
        self.assertEqual((m.window[0],m.window[-1]),(20,59))
        m = n.describe(b,flow,b.c.index[20].date(),"2100-01-01")
        self.assertEqual(m.window[-1],len(b.c)-2)


def toy(days=60, stocks=10, hot=None):
    """Everything can be bought at 100; hot[t] lists who surges on day t."""
    index = pd.bdate_range("2020-01-01",periods=days)
    m = SimpleNamespace(days=index,ids=pd.Index([str(k) for k in range(stocks)]),window=range(days-1),o=np.full((days,stocks),100.),exit=np.full((days,stocks),100.),
                        ready=np.ones((days,stocks),bool),hot=np.zeros((days,stocks),bool),buyable=np.ones((days,stocks),bool),easy=np.ones((days,stocks),bool),
                        etf=(np.full(days,10.),np.full(days,11.)))
    for t,who in (hot or {}).items():
        m.hot[t,who] = True
    m.traits = dict(amount=np.tile(np.arange(stocks)*1.,(days,1)),bias=np.tile(-np.arange(stocks)*1.,(days,1)),done=np.zeros((days,stocks)),foreign5=np.full((days,stocks),np.nan))
    return m


class Picks(unittest.TestCase):
    def test_standing(self):
        np.testing.assert_allclose(n.standing([5.,1,3]),[1,-1,0])
        np.testing.assert_allclose(n.standing([5.,np.nan,1,1]),[1,0,-.5,-.5])
        np.testing.assert_allclose(n.standing([4.]),[0])

    def test_taste_weighs_the_four_standings(self):
        m = toy()
        m.traits["done"][0,:3] = [1,0,0]
        m.traits["foreign5"][0,:3] = [.1,.3,np.nan]
        w = n.WEIGHTS
        got = n.scorer(m,"taste")(0,np.array([0,1,2]))
        np.testing.assert_allclose(got,[-w["amount"]+w["bias"]+w["done"]-w["foreign5"],-.5*w["done"]+w["foreign5"],w["amount"]-w["bias"]-.5*w["done"]])

    def test_picks_sit_out_twenty_sessions_and_small_pools_are_skipped(self):
        everyone = list(range(10))
        m = toy(hot={2:everyone,3:everyone,22:everyone,23:everyone,30:everyone[:8],50:everyone[:7]})
        rows = {t:(list(a),sorted(b)) for t,a,b in n.choose(m,n.scorer(m,"amount"))}
        self.assertEqual(rows[2],([9,8,7],[0,1,2,3,4,5,6]))
        self.assertNotIn(3,rows)                                           # only seven left on day 3
        self.assertNotIn(22,rows)                                          # twenty sessions later they still sit out
        self.assertEqual(rows[23][0],[9,8,7])
        self.assertEqual(rows[30][0] if 30 in rows else None,None)         # 7 sits out, seven left
        self.assertNotIn(50,rows)

    def test_the_buy_rule_is_checked_on_the_next_day(self):
        m = toy(hot={2:list(range(10))})
        m.buyable[3,9] = m.buyable[2,8] = False
        m.easy[3,[9,7]] = False
        self.assertEqual(list(n.choose(m,n.scorer(m,"amount"))[0][1]),[8,7,6])
        self.assertEqual(list(n.choose(m,n.scorer(m,"amount"),fill="easy")[0][1]),[8,6,5])
        self.assertEqual(len(n.choose(m,n.scorer(m,"amount"),top=1)[0][2]),8)

    def test_ties_are_drawn_by_lot(self):
        m = toy(hot={2:list(range(10))})
        got = {tuple(sorted(n.choose(m,n.scorer(m,"done"),seed=s)[0][1])) for s in range(12)}
        self.assertGreater(len(got),6)


class Afterwards(unittest.TestCase):
    def test_outcomes_by_hand(self):
        m = toy(stocks=12,hot={2:list(range(10)),45:list(range(10))})
        m.o[2] = 50.
        m.exit[23] = 100+np.arange(12)                                     # day 2, bought on day 3, sold on day 23
        m.buyable[3,11] = False
        d = n.outcomes(m,n.choose(m,n.scorer(m,"amount")))
        self.assertEqual(len(d),1)                                         # day 45 has no full window
        x = d.iloc[0]
        self.assertAlmostEqual(x.picked,8.)
        self.assertAlmostEqual(x.rest,3.)
        self.assertAlmostEqual(x.gap,5.)
        self.assertAlmostEqual(x.picked_net,np.mean([100*net(.09),100*net(.08),100*net(.07)]))
        self.assertAlmostEqual(x.market,5.)                                # all liquid stocks that could be bought, surging or not
        self.assertAlmostEqual(x.etf,10.)
        self.assertEqual((x.day,x["pool"]),(m.days[2],10))

    def test_against_etf_by_hand(self):
        d = pd.DataFrame(dict(day=pd.to_datetime(["2016-01-04","2016-05-02","2016-08-01","2018-01-02","2018-05-02"]),picked_net=[3.,5,4,1,1],rest_net=[0.,0,3,2,2],etf=[1.,1,1,np.nan,2]))
        x = n.against_etf(d).set_index(["who","period"])
        self.assertAlmostEqual(x.gap[("picked","all")],np.mean([2,4,3,-1]))
        self.assertAlmostEqual(x.gap[("rest","2012-16")],0)
        self.assertEqual(x["days"][("rest","all")],4)
        self.assertAlmostEqual((x.high-x.gap)[("picked","2012-16")]/x.se[("picked","2012-16")],4.303,places=2)

    def test_carried_by_hand(self):
        m = toy(stocks=12,hot={2:list(range(12))})
        m.exit[23] = 100+np.array([0,0,0,0,0,0,0,0,0,30,3,-6])             # picks are 11, 10 and 9
        x = n.carried([m],"amount")
        self.assertEqual((x["picks"],x["stocks"]),(3,3))
        self.assertAlmostEqual(x["above"],200/3)
        self.assertAlmostEqual(x["gap"],9.)
        self.assertAlmostEqual(x["without_five"],0.)
        m = toy(days=90,stocks=20,hot={2:list(range(20)),30:list(range(20)),60:list(range(20))})
        m.traits["amount"][30] = -m.traits["amount"][30]                    # nine picks from six stocks
        m.exit[51,:3] = [110,120,130]
        m.exit[23,17:] = [105,104,103]
        x = n.carried([m],"amount")
        self.assertEqual((x["picks"],x["stocks"]),(9,6))
        self.assertAlmostEqual(x["gap"],(10+20+30+5+4+3)/9)
        self.assertAlmostEqual(x["without_five"],3/9)

    def test_exit_uses_the_first_open_after_a_halt(self):
        b,flow = bars()
        b.o.iloc[100:103,0] = np.nan
        b.o.iloc[100:112,1] = np.nan
        m = n.describe(b,flow,"2015-01-01","2016-01-01")
        self.assertEqual(m.exit[100,0],b.o.iloc[103,0])
        self.assertEqual(m.exit[100,1],b.c.iloc[100,1])                    # nothing for ten sessions: last known price

    def test_interval_counts_quarters(self):
        day = pd.to_datetime(["2020-01-02","2020-02-03","2020-03-02","2020-04-01","2020-05-04","2020-07-01"])
        v = np.array([1.,1,1,5,5,3])
        x = n.interval(v,day)
        mean = v.mean()
        se = np.sqrt((9*(1-mean)**2+4*(5-mean)**2+(3-mean)**2)*3/2)/6
        self.assertEqual((x["days"],x["quarters"]),(6,3))
        self.assertAlmostEqual(x["se"],se)
        self.assertAlmostEqual((x["high"]-mean)/se,6.205,places=2)         # 97.5% range with two degrees of freedom

    def test_periods(self):
        self.assertEqual(list(n.period(["2016-12-30","2017-01-03","2023-12-29","2024-01-02"])),["2012-16","2017-23","2017-23","2024-26"])


class Verdict(unittest.TestCase):
    def table(self, low, high, parts):
        rows = []
        for o in n.MAIN:
            base = dict(order=o,top=n.TOP,hold=n.HOLD,fill="buyable")
            rows += [dict(base,period="all",gap=(low+high)/2,low=low,high=high)]+[dict(base,period=k,gap=g,low=-9,high=9) for k,g in zip(n.PERIODS,parts)]
            rows += [dict(base,top=1,period="all",gap=50,low=40,high=60)]
        return n.verdict(pd.DataFrame(rows)).result.iloc[0]

    def test_range_and_all_three_periods_have_to_agree(self):
        self.assertEqual(self.table(.1,2,[1,1,1]),"比較會漲")
        self.assertEqual(self.table(.1,2,[1,-.1,1]),"分不出來")
        self.assertEqual(self.table(-.1,2,[1,1,1]),"分不出來")
        self.assertEqual(self.table(-2,-.1,[-1,-1,-1]),"比較差")
        self.assertEqual(self.table(-2,-.1,[-1,.1,-1]),"分不出來")


if __name__=="__main__":
    unittest.main()
