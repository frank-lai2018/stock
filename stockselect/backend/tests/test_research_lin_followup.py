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
        for n in [79, 80]:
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