import research  # noqa: F401
import csv
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]/"research"


def get(n,key):
    with (ROOT/f"lin_round{n}"/(key+".csv")).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


class Next(unittest.TestCase):
    def test_headroom(self):
        rows = get(89,"events")
        self.assertEqual(len(rows),102)
        self.assertEqual(sum(x["base"]=="True" for x in rows),48)
        self.assertEqual(sum(x["new"]=="True" for x in rows),33)
        for x in rows:
            self.assertLess(x["prior"],x["day"])
            for key,bonus in [("half",.5),("one",1)]:
                self.assertEqual(x[key]=="True",bool(x["gap"]) and float(x["gap"])<=bonus)
    def test_seats(self):
        from collections import Counter
        rows = get(90,"events")
        self.assertEqual(set(Counter(x["day"] for x in rows).values()),{20})
        baseline = {(x["day"],x["stock"]) for x in get(89,"events") if x["base"]=="True"}
        self.assertEqual({(x["day"],x["stock"]) for x in rows if x["hit"]=="1"},baseline)
        for state,p in zip(["True","False"],get(90,"precision")[:2]):
            self.assertEqual(sum(x["entered"]==state for x in rows),int(p["seats"]))
    def test_peak_cutoff(self):
        import numpy as np
        from research_lin_round91 import peak
        a = np.array([[1,2]]+[[3,2]]*5)
        scores = peak(a,np.ones_like(a))
        self.assertGreater(scores[4,0],scores[4,1])
        self.assertLess(scores[5,0],scores[5,1])

    def test_daily_lists(self):
        for n in [91, 92, 93, 94, 95, 96, 100, 101, 102]:
            daily = get(n,"daily")
            lookup = {x["day"]:x["stocks"].split() for x in daily}
            self.assertEqual(len(lookup),298)
            self.assertTrue(all(len(set(v))==20 for v in lookup.values()))
            events = get(n,"events")
            self.assertEqual(len(events),102)
            for x in events:
                self.assertLess(x["prior"],x["day"])
                self.assertEqual(x["stock"] in lookup[x["day"]],x["hit"]=="1")
            for a in get(n,"summary")+get(n,"quarters"):
                g = [x for x in events if a["group"] in ("全部",x["quarter"],"從沒標過" if x["new"]=="True" else "曾標過")]
                self.assertEqual(len(g),int(a["total"]))
                self.assertEqual(sum(int(x["hit"]) for x in g),int(a["after"]))
                self.assertEqual(int(a["gain"])-int(a["loss"]),int(a["after"])-int(a["before"]))
    def test_wait_bins_and_prior(self):
        rows = get(99,"events")
        self.assertEqual([(x["day"],x["stock"],x["prior"]) for x in rows],
                         [(x["day"],x["stock"],x["prior"]) for x in get(89,"events")])
        for x in rows:
            self.assertEqual(int(x["broadcasts"]) < 0, x["new"]=="True")
        self.assertEqual(sum(int(x["broadcasts"])>=20 for x in rows),24)
        self.assertEqual(sum(int(x["eligible_buys"]) for x in get(99,"summary")),101)
        self.assertEqual(sum(int(x["fired"]) for x in get(100,"events")),23)

    def test_available_profit_proxy(self):
        signals = get(101,"signals")
        for s in signals:
            self.assertEqual(s["usable"],max(s["end"],s["shown"]))
        for x in get(101,"events"):
            valid = [s for s in signals if s["stock"]==x["stock"] and s["usable"]<=x["prior"]]
            last = max(valid,key=lambda s:s["day"]) if valid else None
            self.assertEqual(x["fired"]=="1",last is not None and float(last["return20"])>0)
        cohort = get(101,"cohort")
        self.assertEqual(len(set(x["stock"] for x in cohort)), len(cohort))
        self.assertTrue(all(x["end"]<="2026-12-24" for x in cohort))

    def test_peers_exclude_target(self):
        import numpy as np
        from research_lin_round102 import peer_counts
        pool = np.array([[True,True,True,True,False,True]])
        count,hot = peer_counts(pool,np.array([[.2,.1,.01,.05,.5,.3]]),np.array(list("AAAAAB")))
        self.assertEqual(count.tolist(),[[3,3,3,3,4,0]])
        self.assertEqual(hot.tolist(),[[1,1,2,2,2,0]])

    def test_fixed_quota_and_split(self):
        import numpy as np
        from research_lin_round103 import allocate,selection
        a = allocate(np.arange(1,26),np.array([0]*23+[1,2]),(12,4,4))
        self.assertEqual(a.tolist(),list(range(18))+[23,24])
        self.assertEqual(selection({"first":[2,2,1],"other":[1,3,1]}),"other")
        daily = {(x["strategy"],x["day"]): x["stocks"].split() for x in get(103,"daily")}
        self.assertEqual(len(daily),298*4)
        self.assertTrue(all(len(ids)==len(set(ids))==20 for ids in daily.values()))
        events = get(103,"events")
        for x in events:
            if x["strategy"]!="原榜":
                self.assertEqual(x["stock"] in daily[x["strategy"],x["day"]],x["hit"]=="1")
            self.assertEqual(x["split"]=="early",x["day"]<"2026-07-01")
        for s in get(103,"summary"):
            g = [x for x in events if x["strategy"]==s["strategy"]]
            self.assertEqual(len(g),102)
            self.assertEqual(sum(int(x["hit"]) for x in g),int(s["total"]))
            self.assertEqual(sum(int(s[k]) for k in ("recent","older","fresh")),int(s["total"]))

    def test_disclosed_only(self):
        history = get(92,"signals")
        for x in get(92,"events"):
            expected = any(h["stock"]==x["stock"] and h["shown"]<=h["first"]<=x["prior"]<=h["last"] for h in history)
            self.assertEqual(int(x["fired"]),int(expected))
    def test_comeback(self):
        from research_lin_round93 import comeback
        self.assertEqual(comeback([["A"]]+[[]]*19+[["A"]]),[])
        self.assertEqual(comeback([["A"]]+[[]]*20+[["A","B"]]),[(21,"A",0)])
        self.assertTrue(all(x["fired"]=="0" for x in get(93,"events") if x["new"]=="True"))
    def test_release(self):
        from research_lin_round94 import turns
        d = [dict(stock_id="A",revenue_month="2025-12",available_date="2026-01-10",yoy_pct="0"),
             dict(stock_id="A",revenue_month="2026-01",available_date="2026-02-10",yoy_pct="2")]
        self.assertEqual(list(turns(d)),[("A","2026-01","2026-02-10")])
        d[-1]["revenue_month"]="2026-02"
        self.assertEqual(list(turns(d)),[])
        self.assertTrue(all(x["available"]<x["first"]<=x["last"] for x in get(94,"signals")))

    def test_first_breakout(self):
        import numpy as np
        from research_lin_round95 import first_breakout
        x = np.ones((82,4))
        x[80,:]=2
        x[60,1]=1.5
        x[10,2]=np.nan
        x[80,3]=1
        x[81,:]=3
        f = first_breakout(x,x)
        self.assertEqual(f[80].tolist(),[True,False,False,False])
        self.assertFalse(f[81,0])

    def test_back_to_monthly_line(self):
        import numpy as np
        from research_lin_round96 import conditions
        close = np.tile(100*1.004**np.arange(40.)[:,None],(1,5))
        low = close*.999
        volume = np.full_like(close,100.)
        close[37:39] *= 1.1
        low[37:39] *= 1.1
        volume[39] = 50
        ma = close[19:39].mean(axis=0)
        close[39],low[39] = ma*1.01,ma*.99
        volume[39,1] = 90          # not quiet
        close[39,2] = ma[2]*.995   # closes below the line
        low[39,3] = ma[3]*1.03     # never comes near it
        volume[30,4] = np.nan      # a gap in the window
        surge,quiet,hold,_ = conditions(close,low,volume)
        self.assertTrue(surge[39].all())
        self.assertFalse(surge[37].any())  # today's own surge does not count
        self.assertEqual((surge&quiet&hold)[39].tolist(),[True,False,False,False,False])
        self.assertTrue(all(x["fired"]=="0" for x in get(96,"events")))

    def test_choice(self):
        from research_lin_round97 import score, choose, EARLY
        def rows(*x):
            return [dict(quarter=q,new=n,base=b,hit=h) for q,n,b,h in x]
        good = score(rows((EARLY[0],True,0,1),("2026Q4",False,1,0)))
        self.assertTrue(good["passed"])            # the later loss is reported, never used to choose
        self.assertEqual((good["early"],good["late"]),(1,-1))
        self.assertFalse(score(rows((EARLY[0],True,0,1),(EARLY[1],True,0,1),(EARLY[2],False,1,0)))["passed"])
        self.assertFalse(score(rows((EARLY[0],False,0,1)))["passed"])
        self.assertIsNone(choose([dict(round=91,early=5,early_new=0,passed=False)]))
        self.assertEqual(choose([dict(round=95,early=1,early_new=1,passed=True),dict(round=92,early=1,early_new=1,passed=True)])["round"],92)
        table = get(97,"selection")
        self.assertEqual(len(table),12)
        for x in table:
            e = get(int(x["round"]),"events")
            self.assertEqual(int(x["early"])+int(x["late"]),sum(int(float(a["hit"]))-int(float(a["base"])) for a in e))
        q = get(97,"quarters")
        self.assertEqual([sum(int(x[k]) for x in q) for k in ("buys","new","new_hits","old_hits")],[102,33,5,43])

    def test_acceptance(self):
        from math import comb
        import numpy as np
        from research_lin_round98 import describe, future, needed, tails
        for n,p in [(20,.47),(33,.7)]:
            exact = [sum(comb(n,i)*p**i*(1-p)**(n-i) for i in range(k,n+1)) for k in range(n+2)]
            np.testing.assert_allclose(tails(n,p),exact,atol=1e-10)
        self.assertGreater(needed(.47,.6),needed(.47,.7))
        rows = [dict(day=str(d),stock=str(k),new=k==2,old=1 if k else 50) for d in range(4) for k in range(3)]
        f = future(rows,size=6,draws=500)
        self.assertEqual(np.unique(f,axis=0).tolist(),[[4,2,2]])      # whole days stay together
        g = future(rows,size=1,draws=6000)
        np.testing.assert_allclose(g.mean(axis=0),[2/3,1/3,1/3],atol=.03)
        a = describe(rows[:6],[dict(day="1",hit=1),dict(day="3",hit=1)])
        self.assertEqual([a[k] for k in ("buys","hits","passed","stocks","new","new_hits","titles","title_hits")],[6,4,0,3,2,2,1,1])
        w = get(98,"windows")
        self.assertEqual(sum(x["kind"]=="連續" for x in w),83)
        events = sorted(get(89,"events"),key=lambda x:(x["day"],x["stock"]))
        for x in w:
            part = events[int(x["start"])-1:int(x["start"])+19]
            self.assertEqual(int(x["hits"]),sum(y["base"]=="True" for y in part))
            self.assertEqual(int(x["new"]),sum(y["new"]=="True" for y in part))

    def test_reports_link_data(self):
        import re
        page = (ROOT/"lin_overview_20261225.html").read_text(encoding="utf8")
        for n in range(89,99):
            name = f"lin_round{n}_20261227"
            self.assertIn(f'href="{name}.html"',page)
            html = (ROOT/(name+".html")).read_text(encoding="utf8")
            self.assertIn("<table>",html)
            self.assertNotIn("nan",re.sub("<style>.*?</style>","",html,flags=re.S).lower())
            for target in re.findall('href="([^"]+)"',html):
                self.assertTrue((ROOT/target).is_file(),target)

    def test_overview_counts(self):
        """The sentences on the overview page, counted again from the single rows."""
        text = (ROOT/"lin_overview_20261225.md").read_text(encoding="utf8").split("## 七、")[1]
        for n in range(91,97):
            e = get(n,"events")
            hit = [sum(x["hit"]=="1" for x in e),sum(x["hit"]=="1" and x["new"]=="True" for x in e)]
            self.assertRegex(text,rf"\| \[{n}\]\([^)]+\) \| [^|]+ \| {hit[0]} \| {hit[1]} \|")
        e = get(89,"events")
        self.assertIn(f"最多也只能命中 {sum(x['half']=='True' and x['new']=='True' for x in e)}／33 筆",text)
        kept = [x for x in get(90,"events") if x["hit"]=="1"]
        self.assertIn(f"漏掉原榜命中的 {sum(x['entered']=='False' for x in kept)}／{len(kept)} 筆",text)
        late = [x for x in e if x["quarter"] in ("2026Q3","2026Q4")]
        self.assertIn(f"從沒標過的只有 {sum(x['new']=='True' for x in late)}／{len(late)} 筆",text)
