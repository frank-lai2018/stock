import research  # noqa: F401
import csv
from pathlib import Path
import unittest
import numpy as np
from research_lin_round79 import accelerated

ROOT = Path(__file__).resolve().parents[1] / "research"


def read(n, name):
    with (ROOT/f"lin_round{n}"/(name+".csv")).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


class Followup(unittest.TestCase):
    def test_cutoff(self):
        x = np.zeros(26)
        x[24:] = 1
        self.assertFalse(accelerated(x,25))
        x[20] = 1
        self.assertTrue(accelerated(x,25))
        x[:8] = 1
        self.assertFalse(accelerated(x,25))
        self.assertEqual(len(read(79,"mentions")),296)

    def test_comparisons(self):
        for n in [79, 80, 81, 82, 84, 85]:
            e = read(n,"events")
            self.assertEqual(len(set((r["day"],r["stock"]) for r in e)),102)
            self.assertTrue(all(r["prior"]<r["day"] for r in e))
            for a in read(n,"summary"):
                g = [r for r in e if a["group"]=="全部" or (a["group"]=="從沒標過")==(r["new"]=="True")]
                self.assertEqual(len(g),int(a["total"]))
                for k,c in [("old","before"),("rank","after")]:
                    self.assertEqual(sum(float(r[k])<=20 for r in g),int(a[c]))
                self.assertEqual(int(a["gain"])-int(a["lost"]),int(a["after"])-int(a["before"]))
                self.assertEqual(int(a["paired"]),sum(bool(r["signal"] and r["matched"]) for r in g))
            self.assertEqual(sum(float(r["old"])<=20 for r in e),48)
    def test_missing_branch_data(self):
        self.assertFalse(any(x["repeat"] for x in read(80,"coverage")))
        self.assertEqual(len(read(80,"days")),5)
    def test_snapshot_time(self):
        import pandas as pd
        from types import SimpleNamespace
        from research_lin_round81 import signals
        m = SimpleNamespace(days=pd.date_range("2026-12-14",periods=5),ids=pd.Index(["2330","2454"]),score=np.zeros((5,2)))
        f = pd.DataFrame(dict(etf_id=["A"]*2,as_of=m.days[:2],stocks=["2330","2330,2454"],n_stocks=[1,2],seen=["2026-12-14","2026-12-16 21:21"]))
        v,_,_ = signals(m,f)
        self.assertTrue(np.isnan(v[:3]).all())
        self.assertEqual(v[3].tolist(),[0,1])
    def test_leader(self):
        from research_lin_round82 import rotate
        self.assertTrue(np.isnan(rotate(np.array([.15,.02,np.nan]))).all())
        self.assertEqual(rotate(np.array([.10,.03,.05])).tolist(),[0,1,0])
    def test_times(self):
        from research_lin_round83 import period
        self.assertNotEqual(period("08:59"),period("09:00"))
        self.assertNotEqual(period("09:29"),period("09:30"))
        d = read(83,"clock")
        self.assertEqual(sum("09:00"<=x["clock"]<"09:30" for x in d),19)
        self.assertEqual(sum(bool(x["clock"]) for x in d),35)
    def test_us_clock(self):
        import pandas as pd
        from research_lin_round84 import morning
        dates = pd.DatetimeIndex(["2026-12-18","2026-12-21"])
        self.assertEqual(morning(dates,dates[1]),0)
        self.assertIsNone(morning(dates,pd.Timestamp("2026-12-28")))
        self.assertTrue(all(x["us"]<x["day"] for x in read(84,"align")))
    def test_observation_lag(self):
        a = read(85,"observations")
        self.assertEqual(len(a),14)
        self.assertTrue(all(max(x["seen"],x["seen_old"])<=x["cutoff"] and x["data_date_old"]<x["data_date"] for x in a))
    def test_pair_direction(self):
        pairs = read(86,"pairs")
        self.assertEqual(len(pairs),10)
        self.assertTrue(all(x["day_add"]>x["day_buy"] for x in pairs))
        self.assertEqual(len(read(86,"actions")),128)
    def test_universe_dates(self):
        members = read(87,"members")
        self.assertEqual(sum(x["october"]=="True" for x in members),200)
        self.assertEqual(sum(x["december"]=="True" for x in members),143)
        self.assertTrue(all(x["last"][:4]<x["year"] for x in read(87,"annual")))
        p = [x for x in read(87,"paired") if x["segment"]=="2017-26"]
        self.assertEqual(len(p),1000)
        self.assertAlmostEqual(np.median([float(x["十月名單"]) for x in p]),24.42609742,6)
    def test_cards(self):
        from datetime import date
        events = read(88,"signals")
        closed = []
        last = {}
        self.assertGreater(len(events),500)
        self.assertEqual({x["day"][:4] for x in events},{str(k) for k in range(2017,2027)})
        for x in events:
            self.assertEqual(date.fromisoformat(x["day"]).weekday(),3)
            self.assertLessEqual(x["available"],x["day"])
            self.assertGreater(float(x["eps"]),0)
            self.assertGreaterEqual(float(x["rs"]),70)
            if x["execution_state"]=="closed":
                self.assertTrue(x["day"]<x["entry_date"]<=x["exit_date"]<="2026-12-24")
                self.assertLessEqual(float(x["actual_entry"]),float(x["cap"])+1e-7)
                net = float(x["exit_price"])/float(x["actual_entry"])-1-.006
                self.assertAlmostEqual(net,float(x["net_return"]),6)
                closed.append(net)
                if x["once"]=="True":
                    self.assertGreaterEqual(x["day"],last.get(x["stock"],""))
                    last[x["stock"]] = x["exit_date"]
        total = read(88,"summary")[0]
        self.assertEqual(len(closed),int(total["closed"]))
        self.assertAlmostEqual(sum(closed)/len(closed),float(total["average"]),7)
        alerts = read(88,"notifications")
        self.assertEqual(len({x["observed_date"] for x in alerts}),44)
        self.assertEqual(sum(int(x["chosen"]) for x in alerts),0)

    def test_reports_link_data(self):
        import re
        page = (ROOT/"lin_overview_20261225.html").read_text(encoding="utf8")
        for n in range(79,89):
            name = f"lin_round{n}_20261227"
            self.assertIn(f'href="{name}.html"',page)
            html = (ROOT/(name+".html")).read_text(encoding="utf8")
            self.assertIn("<table>",html)
            self.assertNotIn("nan%",html.lower())
            for target in re.findall('href="([^"]+)"',html):
                self.assertTrue((ROOT/target).is_file(),target)