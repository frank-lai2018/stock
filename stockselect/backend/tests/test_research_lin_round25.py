import research  # noqa: F401
import unittest
import re
import numpy as np
import pandas as pd

import research_lin_round25 as s
import research_lin_round25_results as results
import research_lin_round25_diagnostics as diag


def read(name):
    return pd.read_csv(s.OUT/(name+".csv"))


class TestLegs(unittest.TestCase):
    def setUp(self):
        self.t=pd.DataFrame(dict(engine="E2",entry=1,exit=2,ret=.1,prio=0.,j=range(5),
                                 stock=list("abcde"),r9_idx=range(5),tier=[2,1,0,0,1],burst=[1,1,1,0,1],
                                 A=[1,0,0,1,np.nan],S=[0,1,0,0,np.nan],F3=[1,1,0,0,1],
                                 K=[1,1,0,1,np.nan],KV=[1,0,0,1,np.nan]))
        self.paths=[np.array([1.05,1.1]) for _ in range(5)]
        self.waits={k:(4,5,-.2,np.array([.95,.8])) for k in [0,1,2]}

    def plan(self,v,drops=()):
        return s.plan(self.t,self.paths,self.waits,8,v,drops)

    def test_end_padding(self):
        np.testing.assert_allclose(s.combine([1.,1.5,2.],[.5],.2),[.6,.7,.8])

    def test_partial_entries(self):
        sub,legs,_=self.plan("Part20")
        np.testing.assert_allclose(legs[0],[1.01,1.02,1.02,.98,.86])
        self.assertAlmostEqual(sub.ret.iat[0],-.14)
        self.assertAlmostEqual(sub.ret.iat[4],.02)
        self.assertEqual(sub.exit.iat[4],4)

    def test_conditional(self):
        a=self.plan("PartK")[0]
        b=self.plan("PartKV")[0]
        np.testing.assert_allclose(a.ret,[-.14,-.14,.02,.1,.02])
        np.testing.assert_allclose(b.ret,[-.14,.02,.02,.1,.02])

    def test_no_lookahead(self):
        a=self.plan("PartKV")[1]
        self.t["KV"]=0
        self.waits[2]=(4,5,.6,np.array([1.5,1.6]))
        b=self.plan("PartKV")[1]
        for early,late in zip(a,b):
            np.testing.assert_array_equal(early[:3],late[:3])

    def test_split_complements(self):
        base=np.asarray(self.plan("Layer")[0].ret)
        wait=np.asarray(self.plan("Reserve")[0].ret)
        for k in s.SUBSETS:
            both=self.plan("Only"+k)[0].ret+self.plan("Other"+k)[0].ret
            np.testing.assert_allclose(both,base+wait)

    def test_top_and_flat(self):
        np.testing.assert_allclose(self.plan("OnlyTop")[0].ret,[-.2,.1,.1,.1,.1])
        np.testing.assert_allclose(self.plan("OtherS")[0].ret,[-.2,.1,-.2,.1,0.])

    def test_rank(self):
        np.testing.assert_equal(self.plan("LateReserve")[2],[3.,1.,-1.,0.,1.])

    def test_drops_align(self):
        sub,legs,_=self.plan("Part50",["a","c"])
        np.testing.assert_allclose(sub.ret,[-.05,.1,.05])
        self.assertEqual(sub.r9_idx.tolist(),[1,3,4])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            self.plan("OtherZ")

    def test_fixed_exit(self):
        frame=pd.DataFrame(dict(now_common=[.094],d117=[-.006],obs_return=[.1]))
        row=diag.decomposition(frame).iloc[0]
        self.assertAlmostEqual(row.price,-10.)
        self.assertAlmostEqual(row.reset,0.)


class TestResults(unittest.TestCase):
    def test_reproduction(self):
        d=read("seeds")
        self.assertEqual(len(d),17*8*200)
        self.assertEqual(len(s.tasks()),102)
        results.verify(d)
        self.assertFalse(d.duplicated(["mode","segment","variant","slots","seed"]).any())

    def test_gates(self):
        a=read("accounts")
        gates=results.verdict(a)
        pd.testing.assert_frame_equal(gates,read("verdict").fillna({"failed":""}))
        self.assertFalse((gates.robust&~gates.original).any())

    def test_events(self):
        pairs=read("pairs")
        self.assertEqual(len(pairs),933)
        self.assertTrue(pairs.fills.between(0,200).all())
        self.assertTrue(np.allclose(pairs.delta,100*(pairs.d117-pairs.now_common),atol=1e-7))
        events,directions=results.score(pairs)
        pd.testing.assert_frame_equal(events,read("events"),atol=1e-7,rtol=0)
        pd.testing.assert_frame_equal(directions,read("direction"))

    def test_conservation(self):
        d=read("decomposition")
        np.testing.assert_allclose(d.total,d.price+d.reset,atol=1e-7)
        self.assertTrue((d.n>=d.active).all())
        x=read("retention")
        self.assertTrue(x.retained.between(0,100).all())
        self.assertTrue(x.loc[x.variant=="Layer","retained"].eq(100).all())

    def test_links(self):
        report=s.OUT.parent/"lin_round25_20261222.html"
        body=report.read_text(encoding="utf-8")
        self.assertNotIn("nan%",body.lower())
        for link in re.findall(r'href="([^"]+)"',body):
            if not link.startswith("https:"):
                self.assertTrue((report.parent/link).is_file(),link)
        controls=re.findall(r'<input id="(\w+)"',body)
        self.assertGreaterEqual(len(controls),10)
        for key in controls:
            self.assertIn(f'id="view{key}"',body)
            self.assertIn(f'#{key}:checked ~ #view{key}',body)
        self.assertTrue(report.with_suffix(".md").is_file())
