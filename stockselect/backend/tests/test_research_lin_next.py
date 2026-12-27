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