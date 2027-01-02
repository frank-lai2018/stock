import research  # noqa: F401
import csv
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_new as new
from lin_new_plan import TASKS
from lin_dual_git import round_paths


class NewNames(unittest.TestCase):
    def setUp(self):
        new.np,new.pd = np,pd

    def test_fixed_budget(self):
        picks = new.reserve(np.arange(100), np.array([1,3,33,45,51]))
        self.assertEqual(picks[:5].tolist(),[1,3,33,45,51])
        self.assertEqual(len(set(picks)),20)
        self.assertEqual(picks[-1],16)

    def test_only_known_before_month(self):
        jobs = [("2025-05-07",1,2,"標題"),("2025-05-10",3,3,"標題"),
                ("2025-06-01",4,2,"買進"),("2025-06-02",5,2,"買進")]
        self.assertEqual(new.known_rows(jobs,"2025-06",False),[])
        self.assertEqual(new.known_rows(jobs,"2025-06",True),[(1,2,"標題"),(3,3,"標題")])
        self.assertEqual(new.known_rows(jobs,"2025-07",True),[(4,2,"買進"),(3,3,"標題")])

    def test_isolated_commits(self):
        before = {}
        for i,name in enumerate(TASKS):
            after = dict(new=dict(stamp="version",done=list(TASKS)[:i+1]))
            paths,label = round_paths(before,after)
            self.assertTrue(all(p.startswith("research/lin_new/") for p in paths))
            self.assertIn("research/lin_new/"+name+".md",paths)
            self.assertIn(TASKS[name],label)
            before = after
        with self.assertRaises(RuntimeError):
            round_paths({},after)

    def test_all_scorers_and_summary(self):
        rng = np.random.default_rng(6)
        z = dict(start=1,days=np.array(["2025-09-29","2025-09-30","2025-10-01","2025-10-02"]),
                 ids=np.arange(40).astype(str),names=np.arange(40).astype(str),
                 ranks=rng.normal(size=(4,40,len(new.FEATURES))),base=np.tile(-np.arange(40.),(3,1)),
                 jobs=[("2025-09-29",0,4,"買進")],pool=np.ones((4,40),bool),cold=np.ones((4,40),bool))
        e = pd.DataFrame([dict(t=0,j=3,day="2025-10-01",evening="2025-09-30",stock="3",name="3",
                               quarter="2025Q4",fresh=True,ever=False,ready=True,position=4)])
        with tempfile.TemporaryDirectory() as d, patch.object(new,"ROOT",Path(d)),patch.object(new,"CACHE",Path(d)):
            rows = []
            for name in list(TASKS)[:-1]:
                row,events,q = new.evaluate(z,e,name)
                self.assertEqual(row["n"],1)
                self.assertEqual(row["original_all"],1)
                if name!="reference":
                    new.details(name,row,events,q,None)
                rows.append(row)
            table = pd.DataFrame(rows)
            new.review(table)
            new.index(table,list(TASKS))
            self.assertTrue((Path(d)/"review.md").is_file())

    def test_observed_reference(self):
        path = new.ROOT/"reference_events.csv"
        if not path.exists():
            self.skipTest("First round has not run")
        with path.open(encoding="utf-8-sig") as f:
            data = list(csv.DictReader(f))
        self.assertTrue(all(x["evening"]<x["day"] for x in data))
        fresh = [x["stock"] for x in data if x["fresh"]=="True"]
        self.assertEqual(len(fresh),len(set(fresh)))
        self.assertTrue(all(x["mixed"]==x["matched"] for x in data))


if __name__=="__main__":
    unittest.main()
