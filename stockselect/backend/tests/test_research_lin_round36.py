import research  # noqa: F401
import re
import unittest
import numpy as np
import pandas as pd

import research_lin_round36 as s
import research_lin_round36_results as results


def slow_book(t, plans, rank, t0, T, reserve):
    """Plain one-seed ledger, written separately from the vectorised book."""
    cash,equity = 1.,np.ones(T)
    held,later = [],{}
    log = []
    for d in range(t0,T):
        cash += later.pop(d,0.)
        held = [h for h in held if h["last"]>=d]
        slot = equity[d-1]/10
        for k in sorted(np.flatnonzero(t.entry==d),key=lambda k:-rank[k]):
            size = min(cash,slot)
            if len(held)>=10 or any(h["j"]==t.j[k] for h in held) or size<.5*slot:
                continue
            q = plans[k]
            rest = size*(1-q["share"])
            staged = q["second"] is not None or q["hold"] is not None
            h = dict(k=k,j=t.j[k],last=q["first"]["exit"],size=size,lots=[(size*q["share"],q["first"])],safe=0.)
            cash -= size*q["share"]
            if staged and reserve:
                cash -= rest
                h["safe"] = rest
            held.append(h)
            log.append(k)
        for h in held:
            q = plans[h["k"]]
            if q["second"] and q["second"]["entry"]==d:
                want = h["size"]*(1-q["share"])
                pay = want if reserve else min(want,cash)
                if pay>=.5*want:
                    if reserve:
                        h["safe"] = 0.
                    else:
                        cash -= pay
                    h["lots"].append((pay,q["second"]))
                    h["last"] = max(h["last"],q["second"]["exit"])
        value = cash
        for h in held:
            q = plans[h["k"]]
            value += h["safe"]
            if h["safe"] and q["second"] is None and q["hold"]==d:
                later[d+1] = later.get(d+1,0.)+h["safe"]
                h["safe"] = 0.
            for money,leg in h["lots"]:
                if leg["entry"]<=d<=leg["exit"]:
                    value += money*leg["path"][d-leg["entry"]]
                    if leg["exit"]==d:
                        later[d+1] = later.get(d+1,0.)+money*leg["path"][-1]
        equity[d] = value
    return equity,sorted(log)


def random_plans(rng, n, T):
    def leg(a):
        z = min(T-1,a+int(rng.integers(0,9)))
        return dict(entry=a,exit=z,path=np.exp(np.cumsum(rng.normal(0,.08,z-a+1))))
    rows,plans = [],[]
    for _ in range(n):
        e = int(rng.integers(1,T-1))
        first,share = leg(e),float(rng.choice([1.,.5,.3]))
        q = dict(share=share,first=first,second=None,hold=None)
        if share<1:
            kind = rng.integers(3)
            if kind==0 and first["exit"]>e:
                q["second"] = leg(int(rng.integers(e+1,first["exit"]+1)))
            elif kind==1:
                q["hold"] = int(rng.integers(e,first["exit"]+1))
        rows.append((e,int(rng.integers(0,25))))
        plans.append(q)
    return pd.DataFrame(rows,columns=["entry","j"]),plans


class TestBook(unittest.TestCase):
    def test_matches_plain_ledger(self):
        rng = np.random.default_rng(7)
        partial = 0
        for _ in range(12):
            t,plans = random_plans(rng,110,30)
            ranks = rng.random((5,len(t)))
            for reserve in (True,False):
                eq,fills,_,adds = s.book(t,plans,ranks,1,30,reserve)
                for q in range(len(ranks)):
                    slow,log = slow_book(t,plans,ranks[q],1,30,reserve)
                    np.testing.assert_allclose(eq[q],slow,atol=1e-10,rtol=0)
                    self.assertEqual(np.flatnonzero(fills[q]).tolist(),log)
                partial += adds.sum()
        self.assertGreater(partial,100)

    def test_reserve_and_release(self):
        # Half bought at 1, idle half returned the day after the decision, one name keeps its slot.
        flat = lambda a,z,v=1.: dict(entry=a,exit=z,path=np.full(z-a+1,v))
        t = pd.DataFrame(dict(entry=[1,1],j=[0,1]))
        plans = [dict(share=.5,first=flat(1,5),second=None,hold=2),
                 dict(share=.5,first=flat(1,3),second=flat(3,6),hold=None)]
        eq,fills,marked,adds = s.book(t,plans,np.ones((1,2)),1,8)
        np.testing.assert_allclose(eq,1)
        np.testing.assert_allclose(marked[0],[0,.1,.1,.15,.1,.1,.05,0])
        self.assertEqual(adds.tolist(),[[False,True]])


class TestSignals(unittest.TestCase):
    def call(self,low,close,**kw):
        return s.resolve(np.array(low,float),np.array(close,float),0,100,80,**kw)

    def test_must_leave_first(self):
        low,close = [100,100,103.5,102,100],[101,102,104,103,101]
        self.assertEqual(self.call(low,close,loose=True),(1,"held",1))
        self.assertEqual(self.call(low,close),(3,"held",3))
        # The breakout close itself may already be away from the neckline.
        self.assertEqual(self.call([100,102],[104,101]),(1,"held",1))

    def test_failure_beats_pullback(self):
        self.assertEqual(self.call([100,99,99],[104,96.9,101]),(-1,"broken",1))
        self.assertEqual(self.call([100,79,99],[104,101,101]),(-1,"broken",1))
        self.assertEqual(self.call([100,np.nan,99],[104,101,101]),(-1,"missing",1))
        self.assertEqual(self.call([100,99,99],[104,97,101]),(2,"held",2))

    def test_strength_waits_five_days(self):
        close = [104,105,106,107,108,109,110]
        low = [103.5]*7
        self.assertEqual(self.call(low,close,strong=True),(5,"strong",5))
        self.assertEqual(self.call(low,close),(-1,"short",6))
        close[5] = 108
        self.assertEqual(self.call(low,close,strong=True),(6,"strong",6))
        self.assertEqual(s.resolve(np.full(30,104.),np.full(30,105.),0,100,80),(-1,"timeout",20))


class TestPlan(unittest.TestCase):
    def market(self,close,open_=None,low=None):
        c = np.array(close,float)[:,None]
        o = c.copy() if open_ is None else np.array(open_,float)[:,None]
        l = np.minimum(o,c)-.1 if low is None else np.array(low,float)[:,None]
        h = np.maximum(o,c)+.1
        ok = np.ones_like(c,bool)
        return (o,h,l,ok,ok),c,l

    def make(self,m,name,how="fixed"):
        arrays,c,l = m
        return s.plan(arrays,c,l,c,0,0,100,50,name,how)

    def test_second_lot_and_costs(self):
        m = self.market([104,105,102,103,103,103])
        q = self.make(m,"half")
        self.assertEqual((q["share"],q["status"],q["first"]["entry"],q["second"]["entry"],q["hold"]),(.5,"held",1,3,None))
        self.assertAlmostEqual(q["second"]["path"][0],103*.999/(103*1.001)-.006)
        self.assertEqual(self.make(m,"wait")["first"]["entry"],3)
        self.assertEqual(self.make(m,"third")["share"],.3)
        self.assertIsNone(self.make(m,"base")["hold"])

    def test_no_second_lot_after_first_is_sold(self):
        # First lot gaps to its target on day 3, the pullback signal on day 4 must be ignored.
        m = self.market([104,105,106,130,102,103],open_=[104,105,106,130,102,103])
        q = self.make(m,"half")
        self.assertEqual((q["status"],q["first"]["exit"],q["hold"]),("closed",3,3))
        self.assertIsNone(q["second"])

    def test_broken_returns_cash_next_day(self):
        q = self.make(self.market([104,105,96,103,103]),"half")
        self.assertEqual((q["status"],q["hold"],q["second"]),("broken",2,None))

    def test_cut_only_sells_second_lot(self):
        m = self.market([104,105,102,103,96,96,99,99])
        keep,cut = self.make(m,"half"),self.make(m,"cut")
        self.assertEqual(keep["second"]["reason"],"open")
        self.assertEqual((cut["second"]["exit"],cut["second"]["reason"]),(5,"bear_exit"))
        np.testing.assert_allclose(cut["first"]["path"],keep["first"]["path"])

    def test_run_exit_has_no_target_or_deadline(self):
        up = [104]+list(np.linspace(105,200,90))
        self.assertEqual(self.make(self.market(up),"full")["first"]["reason"],"gap_target")
        q = self.make(self.market(up+[169,150]),"full","run")
        self.assertEqual((q["first"]["reason"],q["first"]["exit"]),("trail_exit",92))


class TestResearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a,cls.x,cls.y = map(s.read,["accounts","events","forward"])

    def pick(self,pool="higher",omit="none",segment=s.r.FULL):
        a = self.a
        return a[(a.pool==pool)&(a.exit=="fixed")&(a.funding=="reserve")&(a.omit==omit)&(a.segment==segment)].set_index("variant")

    def test_reproduces_round35(self):
        seeds = s.read("seeds")
        self.assertEqual(len(seeds),12*4*200)
        s.verify(seeds.assign(pool="higher",exit="fixed",funding="reserve",omit="none"))

    def test_no_staged_plan_passes(self):
        v = results.gates(self.a)
        self.assertEqual(v.to_dict(),s.read("verdict").to_dict())
        self.assertFalse(v[["full_gain","no_two","passed"]].any(axis=None))
        self.assertTrue(v.set_index("variant").loc["third",["e2_gain","e2_win","e2_risk","e2_periods"]].all())

    def test_plan_is_weighted_sum_of_lots(self):
        for how in s.EXITS:
            m = self.x[self.x["mature_"+how]]
            for v in s.MAIN:
                share = s.FIRST[v]
                want = share*m["full_"+how]+(1-share)*m[f"{v}_{how}_add"].fillna(0)
                np.testing.assert_allclose(m[f"{v}_{how}"],want,atol=1e-7,rtol=0)

    def test_old_retest_was_mostly_next_day(self):
        m = self.x[self.x.higher]
        loose,strict = m.loose_days.dropna(),m.wait_days.dropna()
        self.assertEqual((len(m),len(loose),(loose==1).sum(),len(strict),(strict==1).sum()),(63,51,34,38,6))
        both = m[m.wait_days.notna()]
        self.assertTrue((both.wait_days>=both.loose_days).all())

    def test_two_stocks_decide_the_loose_version(self):
        loose = ["wait_loose","half_loose","third_loose","either_loose"]
        self.assertTrue((self.pick().loc[loose,"f_gain"]>0).all())
        self.assertTrue((self.pick(omit="old").loc[loose,"f_gain"]<0).all())
        self.assertTrue((self.pick().loc[s.MAIN,"f_risk"]>0).all())
        self.assertTrue((self.pick(omit="no2355").loc[s.MAIN,"f_risk"].abs()<s.EPS).all())

    def test_wide_pullback_lead_is_not_proven(self):
        gain = [self.pick("all",segment=q).loc["wait","gain"] for q in [*s.r.P,s.r.FULL]]
        self.assertEqual([g>0 for g in gain],[False,True,True,True])
        self.assertEqual(self.pick("all").cagr.idxmax(),"wait")
        omitted = self.a.omit[self.a.pool=="all"].unique()
        self.assertEqual(sorted(omitted),["2018","2021","2022","2024","2025","2026","none","old"])
        self.assertTrue(all(self.pick("all",q).loc["wait","gain"]>1 for q in omitted))
        self.assertLess(self.pick("all","old","2024-26").loc["wait","win"],75)

    def test_forward_list_is_status_only(self):
        y,out = self.y,self.y.breakout.notna()
        self.assertEqual((len(y),out.sum(),y["asof"].nunique()),(90,7,1))
        self.assertFalse(y.loc[out,"higher"].any())
        self.assertTrue(y.pullback.isna().all())
        np.testing.assert_allclose(y.to_neck,100*(y.close/y.neck-1),atol=.01)
        self.assertTrue((y.to_neck[out]>0).all())


class TestReport(unittest.TestCase):
    def test_saved_files(self):
        base = s.OUT.parent
        text,html = ((base/f"lin_round36_20261223.{q}").read_text(encoding="utf8") for q in ("md","html"))
        for q in (text,html):
            self.assertIsNone(re.search(r"\bnan\b|None|NaT",q))
        for q in re.findall(r"\]\((?!http)([^)]+)\)",text):
            self.assertTrue((base/q).exists(),q)
        self.assertEqual(html.count("<svg"),5)
        self.assertNotRegex(html,r"<script|<link|<img|@import|url\(")


if __name__=="__main__":
    unittest.main()
