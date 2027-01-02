import research  # noqa: F401
import itertools
import re
import unittest
from collections import Counter
from types import SimpleNamespace
import numpy as np
import pandas as pd

import research_lin_round37 as s
import research_lin_round37_results as results


def slow_ledger(entry, stock, paths, rank, t0, T, slots):
    """Plain one-ordering account, written separately from the vectorised one."""
    cash,equity,held,bought = 1.,np.ones(T),[],[]
    for d in range(t0,T):
        cash += sum(size*paths[k][-1] for k,size in held if entry[k]+len(paths[k])==d)
        held = [(k,size) for k,size in held if entry[k]+len(paths[k])>d]
        slot = equity[d-1]/slots
        for k in sorted(np.flatnonzero(entry==d),key=lambda k:-rank[k]):
            size = min(cash,slot)
            if len(held)<slots and size>=.5*slot and all(stock[q]!=stock[k] for q,_ in held):
                cash -= size
                held.append((k,size))
                bought.append(k)
        equity[d] = cash+sum(size*paths[k][d-entry[k]] for k,size in held)
    return equity,sorted(bought)


class TestSignals(unittest.TestCase):
    def test_default_is_round36_rule(self):
        rng,seen = np.random.default_rng(1),Counter()
        for _ in range(400):
            close = 100*np.exp(np.cumsum(rng.normal(0,.02,rng.integers(5,40))))
            low = close*(1-rng.uniform(0,.03,len(close)))
            if rng.random()<.1:
                close[rng.integers(1,len(close))] = np.nan
            now = s.resolve(low,close,0,99,85,**s.RULE)
            self.assertEqual(now,s.p.resolve(low,close,0,99,85)[:2])
            days = s.survives(low,close,0,99,85)
            if now[0]>=0:
                self.assertLessEqual(now[0],days)
            elif now[1] in ("broken","missing"):
                bad = next(t for t in range(1,len(close)) if not np.isfinite(close[t]) or low[t]<85 or close[t]<.97*99)
                self.assertEqual(days,bad-1)
            else:
                self.assertEqual(days,min(20,len(close)-1))
            seen[now[1]] += 1
        self.assertGreater(min(seen[q] for q in ("held","broken","missing","short","timeout")),5)

    def test_other_settings(self):
        low,close = np.array([100,103.5,102,99.]),np.array([101,104,103,100.])
        ask = lambda **q: s.resolve(low,close,0,100,80,**dict(s.RULE,**q))
        self.assertEqual(ask(),(2,"held"))
        self.assertEqual(ask(leave=1.05),(-1,"short"))                       # never closed 5% above
        self.assertEqual(ask(back=1.01),(3,"held"))
        self.assertEqual(ask(days=1),(-1,"timeout"))
        low[2],close[2] = 98.,98.5
        self.assertEqual(ask(),(3,"held"))
        self.assertEqual(ask(fail=1.),(-1,"broken"))


class TestControls(unittest.TestCase):
    def test_matched_on_year_count_and_delay(self):
        rng = np.random.default_rng(2)
        year,alive = rng.integers(2018,2022,120),rng.integers(0,21,120)
        wait = np.array([rng.integers(1,a+1) if a and rng.random()<.6 else -1 for a in alive])
        for mode in s.MODES:
            rows,days = s.controls(np.random.default_rng(3),year,alive,wait,mode,300)
            self.assertEqual(rows.shape,(300,(wait>0).sum()))
            self.assertTrue((alive[rows]>=days).all())
            self.assertTrue(all(len(set(q))==len(q) for q in rows))
            for y in np.unique(year):
                self.assertTrue(((year[rows]==y).sum(axis=1)==((wait>0)&(year==y)).sum()).all())
            real = Counter(zip(year[wait>0],wait[wait>0])) if mode=="late" else None
            if real:
                self.assertEqual(Counter(zip(year[rows[0]],days)),real)
            else:
                self.assertFalse(days.any())

    def test_every_valid_matching_is_equally_likely(self):
        alive,wait = np.array([1,2,3,3,0]),np.array([1,2,3,-1,-1])
        rows,days = s.controls(np.random.default_rng(4),np.zeros(5,int),alive,wait,"late",60000)
        self.assertEqual(days.tolist(),[3,2,1])
        valid = [q for q in itertools.permutations(range(5),3) if all(alive[i]>=d for i,d in zip(q,days))]
        found = Counter(map(tuple,rows.tolist()))
        self.assertEqual(set(found),set(valid))
        for q in valid:
            self.assertAlmostEqual(found[q]/60000,1/len(valid),delta=.008)


class TestLots(unittest.TestCase):
    def market(self, open_, close, start="2020-01-01", low=None):
        o,c = (np.array(q,float)[:,None] for q in (open_,close))
        l = np.minimum(o,c)*.999 if low is None else np.array(low,float)[:,None]
        ok = np.ones_like(c,bool)
        return SimpleNamespace(arrays=(o,np.maximum(o,c)*1.001,l,ok,ok),mark=c,dates=pd.bdate_range(start,periods=len(c)))

    def test_limit_up_open_cannot_be_bought(self):
        self.assertIsNone(s.lot(self.market([100,110,111],[100,110,111]),0,0,"limit"))
        self.assertIsNotNone(s.lot(self.market([100,109,111],[100,110,111]),0,0,"limit"))
        self.assertIsNotNone(s.lot(self.market([100,110,111],[100,110,111]),0,0))
        self.assertIsNone(s.lot(self.market([100,107,108],[100,107,108],"2014-01-01"),0,0,"limit"))   # 7% cap before June 2015
        self.assertIsNone(s.lot(self.market([100,110],[100,110]),1,0,"limit"))

    def test_worse_price_and_closing_buy(self):
        m = self.market([100,100,104],[100,102,104],low=[99,70,103])
        self.assertEqual(s.lot(m,0,0)["reason"],"stop")
        q = s.lot(m,0,0,"late")                                          # the low came before the closing buy
        self.assertEqual((q["entry"],q["reason"]),(1,"open"))
        np.testing.assert_allclose(q["path"],np.array([102,104])*.999/(102*1.001)-.006)
        m = self.market([100,100,104],[100,102,104])
        np.testing.assert_allclose(s.lot(m,0,0,"dear")["path"],np.array([102,104])*.999/(100*1.005*1.001)-.006)
        self.assertEqual(m.arrays[0][1,0],100)                           # shared prices stay untouched


class TestLedger(unittest.TestCase):
    def test_matches_plain_account(self):
        rng,full = np.random.default_rng(5),0
        for slots in (3,5,10,20):
            for _ in range(4):
                n,T = 130,40
                entry,stock = rng.integers(1,T-1,n),rng.integers(0,40,n)
                paths = [np.exp(np.cumsum(rng.normal(0,.06,rng.integers(1,min(12,T-e)+1)))) for e in entry]
                ranks = rng.random((4,n))
                equity,amount = s.ledger(entry,stock,paths,ranks,1,T,slots)
                for q in range(4):
                    slow,bought = slow_ledger(entry,stock,paths,ranks[q],1,T,slots)
                    np.testing.assert_allclose(equity[q],slow,atol=1e-10,rtol=0)
                    self.assertEqual(np.flatnonzero(amount[q]).tolist(),bought)
                    full += len(bought)<n
        self.assertEqual(full,64)


class TestResearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v,cls.t,cls.c,cls.a,cls.x,cls.near = map(s.read,["verdict","single","controls","accounts","breakouts","recent"])

    def main(self, **q):
        want = dict(dict(pool="E1",fill="open",slots=10,drop=0,segment=s.FULL),**q)
        a = self.a
        for k,v in want.items():
            a = a[a[k]==v]
        return a.set_index("variant")

    def test_reproduces_round36(self):
        ref = s.p.read("accounts").query("pool=='all' and exit=='fixed' and funding=='reserve' and omit=='none'")
        for segment in [*s.P,s.FULL]:
            a,b = self.main(segment=segment),ref[ref.segment==segment].set_index("variant")
            for new,old in (("E2","E2"),("full","full"),(s.MAIN,"wait")):
                cols = ["cagr","mdd","gain","win","risk","e1","displaced"]
                np.testing.assert_allclose(a.loc[new,cols].astype(float),b.loc[old,cols].astype(float),atol=1e-7)

    @unittest.skipUnless((s.p.CACHE/"seeds.pkl").exists(),"needs the round 36 cache")
    def test_reproduces_every_ordering(self):
        seeds = s.read("seeds")
        self.assertEqual(len(seeds),3*4*200)
        s.verify(seeds.assign(pool="E1",fill="open",slots=10))

    def test_gates_and_conclusion(self):
        v = results.gates(self.t,self.a,self.c)
        np.testing.assert_allclose(v.value.astype(float),self.v.value,atol=1e-6)
        self.assertEqual(v.passed.tolist(),self.v.passed.tolist())
        self.assertEqual(v.groupby("question").question_passed.first().tolist(),[True,False,False,True])
        self.assertTrue((v.value[:2].astype(float)>results.STRICT).all())

    def test_neighbours_fail_only_at_five_percent(self):
        t = self.main().loc[lambda d:d.index.isin(set(s.GRID)-{s.MAIN})]
        bad = t[~((t.gain>0)&(t.win>=75))]
        self.assertEqual((len(t),sorted(bad.index)),(15,["b5d10","b5d15","b5d20","b5d30"]))

    def test_single_trades_from_saved_events(self):
        for pool,n,signals in (("E1",220,143),("others",1399,804)):
            g = self.x[self.x.pool==pool]
            m,q = g[g.mature],self.t[(self.t.pool==pool)&(self.t.period=="all")].iloc[0]
            self.assertEqual((len(g),(g.wait>0).sum()),(n,signals))
            self.assertEqual((len(m),m.pullback.notna().sum()),(q.breakouts,q.bought))
            self.assertAlmostEqual(m.pullback.mean(),q["mean"],places=6)
            self.assertAlmostEqual(m.direct.mean(),q.breakout,places=6)
            self.assertTrue(q.few_low<q.few<q.few_high and q.late_low<q.late<q.late_high)
        self.assertFalse(self.x.duplicated(["label","pool","stock","day"]).any())

    def test_recent_lead_is_a_handful_of_trades(self):
        wave = self.near[self.near.signal.between("2025-05-01","2025-07-31")]
        self.assertEqual((len(wave),(wave.bought>50).sum(),(wave.held>=10).sum()),(15,1,14))
        last = self.near[self.near.signal.ge("2026")&(self.near.bought>50)]
        self.assertEqual((len(last),(last.net>19).sum(),(last.net<-20).sum()),(5,4,1))
        before = s.p.read("accounts").query("pool=='all' and exit=='fixed' and funding=='reserve' and segment=='2024-26'")
        gain = before.set_index(["variant","omit"]).gain
        self.assertLess(gain["wait","2026"],0)
        self.assertGreater(gain["wait","2025"],gain["wait","none"])
        self.assertLess(gain["full","none"],-13)
        self.assertGreater(gain["full","2025"],-1)

    def test_forward_list_cannot_settle_it(self):
        need = s.read("needed").query("pool=='E1'").trades
        self.assertGreater(need.min(),1000)
        self.assertGreater(need.min()/(self.x.query("pool=='E1' and wait>0").shape[0]/15),100)


class TestReport(unittest.TestCase):
    def test_saved_files(self):
        base = s.OUT.parent
        text,html = ((base/f"lin_round37_20261223.{q}").read_text(encoding="utf8") for q in ("md","html"))
        for q in (text,html):
            self.assertIsNone(re.search(r"\bnan\b|None|NaT|-0\.00",q))
        for q in re.findall(r"\]\((?!http)([^)]+)\)",text):
            self.assertTrue((base/q).exists(),q)
        self.assertEqual(html.count("<svg"),5)
        self.assertNotRegex(html,r"<script|<link|<img|@import|url\(")


if __name__=="__main__":
    unittest.main()
