import research  # noqa: F401
import csv
from pathlib import Path
import unittest

import numpy as np

from research_lin_dual import extend, order


class DualStudy(unittest.TestCase):
    def test_reservation_and_exclusions(self):
        score = np.array([5.,4.,3.,2.,1.,-np.inf])
        recent = np.array([0,0,2,1,3,4])
        point = np.array([0,0,0,0,0,5])
        chosen = order(score,recent,recent,point,"熟股加規則",3)
        self.assertEqual(chosen.tolist(),[4,0,1])

    def test_nested(self):
        score = -np.arange(70,dtype=float)
        score[-1] = -np.inf
        recent = np.zeros(70,int)
        recent[30:40] = np.arange(10)
        ever = (recent>0).astype(int)
        points = np.zeros(70,int)
        points[50:55] = 4
        points[-1] = 5
        x = extend(score,recent,recent,ever,points,30)
        self.assertEqual(x[:20].tolist(),list(range(20)))
        self.assertEqual(x[20:25].tolist(),[39,38,37,36,35])
        self.assertEqual(x[25:].tolist(),list(range(50,55)))
        self.assertEqual(x.tolist(),extend(score,recent,recent,ever,points,50)[:30].tolist())
        self.assertEqual(extend(score,recent*0,recent*0,ever*0+1,points,30).tolist(),list(range(30)))

    def test_reference_files(self):
        out = Path(__file__).resolve().parents[1]/"research"/"lin_dual"
        if not (out/"B_watch30.csv").exists():
            self.skipTest("Run the main study first")
        def read(name):
            with (out/(name+".csv")).open(encoding="utf-8-sig") as fh:
                return list(csv.DictReader(fh))
        a,b = read("B_watch20"),read("B_watch30")
        self.assertEqual([i["股號"] for i in a],[i["股號"] for i in b[:20]])
        self.assertEqual(len({i["股號"] for i in b}),30)
        self.assertTrue(all(i["evening"]<i["day"] for i in read("B_events")))
        for row in read("A_consistency"):
            self.assertLessEqual(float(row["both"]),min(float(row["up"]),float(row["safer"])))
        base = {}
        for row in read("B_coverage"):
            key = row["size"],row["group"]
            if row["method"]=="原排名":
                base[key]=int(row["hits"])
            self.assertEqual(int(row["hits"])-base[key],int(row["added"])-int(row["lost"]))


if __name__ == "__main__":
    unittest.main()
