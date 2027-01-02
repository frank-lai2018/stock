"""Deterministic checks on exported rows and point-in-time decisions."""
import research  # noqa: F401
import csv
from pathlib import Path
import unittest

import numpy as np

from research_lin_round107 import excess
from research_lin_round108 import retained
from research_lin_round109 import disclosed, policy
from research_lin_round110 import choose, first_only


def read(n,file):
    path = Path(__file__).resolve().parents[1]/"research"/f"lin_round{n}"/(file+".csv")
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


class Quota(unittest.TestCase):
    def test_paired_changes(self):
        fixed = {r["day"]:set(r["stocks"].split()) for r in read(103,"daily") if r["strategy"]=="12/4/4"}
        old = {r["day"]:set() for r in read(104,"daily")}
        for r in read(104,"daily"):
            add,lost = set(r["added"].split()),set(r["lost"].split())
            self.assertEqual(len(add),len(lost))
            self.assertTrue(add <= fixed[r["day"]])
            self.assertFalse(lost & fixed[r["day"]])
            old[r["day"]] = (fixed[r["day"]]-add)|lost
        for r in read(104,"events"):
            self.assertEqual(int(r["original"]),int(r["stock"] in old[r["day"]]))
            self.assertEqual(int(r["fixed"]),int(r["stock"] in fixed[r["day"]]))
        self.assertEqual([int(x["hits"]) for x in read(104,"precision")],[45,5,3])
        self.assertEqual(next(x["delta"] for x in read(104,"omit") if x["omitted"]=="2026-07"),"0")

    def test_daily_and_slips(self):
        for n in range(105,110):
            daily = read(n,"daily")
            lookup = {r["day"]:r["stocks"].split() for r in daily}
            self.assertEqual(len(lookup),298)
            for r in daily:
                self.assertLess(r["evening"],r["day"])
                self.assertEqual(len(set(lookup[r["day"]])),20)
                self.assertEqual(sum(int(r[k]) for k in ("recent","older","fresh")),20)
                if n!=109:
                    self.assertEqual(r["quota"],"12/4/4")
            events = read(n,"events")
            self.assertEqual(len(events),102)
            for r in events:
                self.assertEqual(r["stock"] in lookup[r["day"]],r["hit"]=="1")
            for s in read(n,"summary")+read(n,"quarters"):
                g = [r for r in events if s["group"] in ("全部",r["group"],r["quarter"])]
                self.assertEqual(int(s["hits"]),sum(int(r["hit"]) for r in g))
                self.assertEqual(int(s["hits"])-int(s["fixed"]),int(s["added"])-int(s["lost"]))

    def test_peer_signal(self):
        value = np.array([[.20,.05,.10,.15,.99,.25]])
        pool = np.array([[True,True,True,True,False,True]])
        result = excess(value,pool,np.array(list("AAAAAB")))
        self.assertAlmostEqual(result[0,0],.10)
        self.assertTrue(np.isnan(result[0,5]))

    def test_retention_uses_two_prior_evenings(self):
        fixed = np.array([[True,True],[True,True],[False,True],[True,True]])
        group = np.array([[0,0],[0,1],[0,1],[0,1]])
        mask = retained(fixed,group)
        self.assertFalse(mask[:2].any())
        self.assertEqual(mask[2:].tolist(),[[True,False],[False,True]])

    def test_no_undisclosed_slips(self):
        rows = [dict(stock="1234",day="2026-06-01",index=1,shown="2026-06-09"),
                dict(stock="1234",day="2026-06-03",index=3,shown="2026-06-04")]
        self.assertEqual(disclosed(rows,"2026-06-04"),rows[1:])
        self.assertEqual(disclosed(rows,"2026-06-09"),rows[:1])
        self.assertEqual(policy([dict(recent=1)]*19),(12,4,4))
        for signal,d in zip(read(109,"signals"),read(109,"daily"),strict=True):
            self.assertLessEqual(signal["latest_disclosure"],d["evening"])
            n = int(signal["recent"])
            self.assertEqual(d["quota"],"12/4/4" if int(signal["known"])<20 or 9<=n<12
                             else "14/3/3" if n>=12 else "10/5/5")

    def test_early_selection_and_late_sample(self):
        self.assertIsNone(choose({105:(9,1,1)},(3,2,2)))
        self.assertEqual(choose({105:(4,3,2),106:(4,2,3)},(3,2,2)),106)
        events = read(110,"events")
        self.assertEqual({x["selected"] for x in events},{"第 106 輪"})
        late = [x for x in events if x["day"]>"2026-06-30"]
        self.assertEqual((len(late),len(first_only(late))),(33,23))
        self.assertTrue(all(x["fixed"]==x["hit"] for x in late))
        self.assertEqual(sum(int(x["hit"]) for x in late),24)
