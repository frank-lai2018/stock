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
        for n in [91, 92, 93, 94, 95]:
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
