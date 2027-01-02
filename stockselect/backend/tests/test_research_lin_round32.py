import research  # noqa: F401
import unittest
import re
import numpy as np
import pandas as pd
import research_lin_round32 as s
import research_lin_round32_sim as sim
import research_lin_round32_results as results


class Persistence(unittest.TestCase):
    def test_reference(self):
        self.assertEqual(s.reference(28,"Slow"),"Once")
        self.assertEqual(s.reference(28,"Wide10"),"Layer")
        self.assertEqual(s.reference(29,"OncePanic"),"Once")
        self.assertEqual(s.reference(29,"Panic"),"Layer")
        self.assertEqual(s.reference(27,"RevenueSplit10"),"Layer")

    def test_gains(self):
        g=s.read("rule_gains")
        self.assertEqual(len(g),135)
        self.assertTrue(g.variant.is_unique)
        self.assertEqual(int(g.posthoc.sum()),13)
        self.assertFalse(g.variant.isin(["Layer","Once"]).any())
        self.assertTrue((s.read("layer_check").max_diff<=1e-9).all())
        x=pd.read_csv(s.RESEARCH/"lin_round23"/"seeds.csv")
        x=x[(x["mode"]=="regular")&(x.segment=="2012-16")].pivot(index="seed",columns="variant",values="cagr")
        want=s.paired(x.LateBurst,x.Layer).median()
        got=g.set_index("variant").at["LateBurst","g2012-16"]
        self.assertAlmostEqual(got,want,places=9)
        once=g.set_index("variant").loc["Slow"]
        self.assertEqual((once["round"],once.reference),(28,"Once"))

    def test_persistence(self):
        stats,top=s.persistence(s.read("rule_gains"))
        pd.testing.assert_frame_equal(stats,s.read("persistence"),check_dtype=False,atol=1e-9,rtol=0)
        p=stats.iloc[0]
        self.assertTrue(p.fragile)
        self.assertLess(p.rho_old,.3)
        self.assertLess(p.lead_old,p.lag_old)
        self.assertEqual(top.variant.tolist()[:3],["RevenueSplit10","Revenue10","Wide10"])

    def test_benchmark(self):
        b=s.read("bench_0050").set_index("segment")
        self.assertAlmostEqual(b.at["2017-26","cagr"],21.29,places=2)
        self.assertEqual(list(b.index),["2012-16","2017-23","2024-26","2017-26","through2025"])


class Combos(unittest.TestCase):
    def test_labels(self):
        self.assertEqual(len(sim.RULES),16)
        self.assertEqual(sim.RULES[0],"Layer")
        self.assertIn("Once+Burst+Panic",sim.RULES)
        self.assertEqual(sim.label("Wide30","Tier","Panic"),"Wide30+Panic")

    def test_seeds(self):
        d=s.read("seeds")
        counts=sim.verify(d)
        self.assertEqual(counts,{"Layer":1800,"Layer+Burst":1200,"Layer+Panic":1800,"Once":1800,"Wide10":1800,"Wide30":1600})
        self.assertEqual(len(d),16*9*200)

    def test_gates_and_effects(self):
        acc=s.read("accounts")
        ver=results.gates(acc)
        pd.testing.assert_frame_equal(ver,s.read("verdict"))
        self.assertFalse(ver.passed.any())
        v=ver.set_index("variant")
        self.assertEqual(v.at["Wide30","failed"],"risk")
        self.assertEqual(v.at["Wide30+Burst","failed"],"risk")
        eff=results.effects(s.read("seeds"))
        pd.testing.assert_frame_equal(eff,s.read("effects"),atol=1e-8,rtol=0)
        w=eff[eff.factor=="Wide30"]
        self.assertTrue((w[w.segment.isin(s.PERIODS)].gain>0).all())
        a=acc[(acc["mode"]=="regular")&(acc.slots==10)&(acc.segment==s.FULL)].set_index("variant")
        self.assertEqual(a.drop("Layer").gain.idxmax(),"Once+Burst+Panic")
        self.assertAlmostEqual(a.at["Once+Burst+Panic","cagr"],37.38,places=2)

    def test_report(self):
        p=s.OUT.parent/"lin_round32_20261222.html"
        html=p.read_text(encoding="utf8")
        controls=re.findall(r'<input id="(\w+)"',html)
        self.assertEqual(len(controls),4)
        for ident in controls:
            self.assertIn(f'for="{ident}"',html)
            self.assertIn(f'#{ident}:checked ~ #view{ident}',html)
            self.assertIn(f'id="view{ident}"',html)
        for dest in re.findall(r'href="([^"]+)"',html):
            if not dest.startswith("https:"):
                self.assertTrue((p.parent/dest).is_file(),dest)
        for doc in (html,p.with_suffix(".md").read_text(encoding="utf8")):
            self.assertIsNone(re.search(r"\bnan\b",doc.lower()))
            for text in ("135 個規則","30.8%","37.38%","複核後通過","三成後放寬"):
                self.assertIn(text,doc)
        self.assertIn("研究基準",(s.OUT/"forward_checklist.md").read_text(encoding="utf8"))


if __name__=="__main__":
    unittest.main()
