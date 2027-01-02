import research  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

import research_lin_round9 as r9
import research_lin_round9_html as r9_html


class Round9Tests(unittest.TestCase):
    def test_pools_preserve_core_seed_priority_and_cleanly_remove_themes(self):
        univ, groups, prio = r9.pools()
        self.assertTrue(r9.CYBER.issubset(groups["software"]))
        self.assertEqual(univ["core"] & groups["cpo"], groups["cpo"])
        self.assertEqual(univ["core"] & groups["pcb"], groups["pcb"])
        self.assertTrue((univ["no_cpo"] & groups["cpo"]).issubset(set()))
        self.assertTrue((univ["no_pcb"] & groups["pcb"]).issubset(set()))
        core_prio = prio["core"]
        for key in ("cyber", "software", "upstream", "soft_up", "direct12"):
            self.assertEqual(prio[key] & univ["core"], core_prio & univ["core"])

    def test_selection_respects_cap_zero_and_s2_filter(self):
        univ, groups, prio = r9.pools()
        core_seed = sorted(prio["core"])[0]
        added_soft_id = sorted(groups["added_soft"])[0]
        c = pd.DataFrame(dict(
            engine=["E1", "E1", "E2", "E2"],
            stock=["2330", "2317", core_seed, added_soft_id],
            S2=[False, True, False, False],
            prio=[2, 1, 0, 0],
        ))
        only_core = r9.selection(c, "core", 0, "none")
        self.assertEqual(only_core.stock.tolist(), [core_seed])
        self.assertEqual(only_core.prio.tolist(), [1])

        s2_mix = r9.selection(c, "core", 2, "S2")
        self.assertEqual(s2_mix.engine.tolist(), ["E1", "E2"])
        self.assertEqual(s2_mix.stock.tolist(), ["2317", core_seed])

        base_mix = r9.selection(c, "core", 2, "base")
        self.assertEqual(base_mix.stock.tolist(), ["2330", "2317", core_seed])

        soft_only = r9.selection(c, "software", 0, "none")
        self.assertEqual(soft_only.stock.tolist(), [core_seed, added_soft_id])

    def test_shared_candidate_rng_is_invariant_across_subsets(self):
        univ, groups, _ = r9.pools()
        s_core = sorted(univ["core"])[0]
        s_soft = sorted(groups["added_soft"])[0]
        c = pd.DataFrame(dict(
            engine=["E1", "E2", "E2"],
            stock=["2330", s_core, s_soft],
            S2=[True, False, False],
            prio=[1, 1, 1],
        ))
        noise = np.random.default_rng(17).random(len(c))
        sub_a = r9.selection(c, "core", 1, "S2")
        sub_b = r9.selection(c, "software", 0, "none")
        score_a = (sub_a.prio.to_numpy() + noise[sub_a.index.to_numpy()])[sub_a.stock.to_numpy() == s_core][0]
        score_b = (sub_b.prio.to_numpy() + noise[sub_b.index.to_numpy()])[sub_b.stock.to_numpy() == s_core][0]
        self.assertEqual(score_a, score_b)

    def test_paired_verdict_uses_paired_medians_and_all_four_gates(self):
        rows = []
        variants = {
            "core":     {"2012-16": (10, -15), "2017-23": (12, -28), "2024-26": (25, -25), "2017-26": (16, -28)},
            "winner":   {"2012-16": (9, -16),  "2017-23": (12.2, -28), "2024-26": (26, -24), "2017-26": (16.5, -27.5)},
            "deep_mdd": {"2012-16": (11, -15), "2017-23": (13, -29), "2024-26": (26, -26), "2017-26": (17, -28.5)},
            "bad_old":  {"2012-16": (11, -15), "2017-23": (11.5, -27), "2024-26": (30, -22), "2017-26": (17, -27)},
            "bad_new":  {"2012-16": (11, -15), "2017-23": (14, -27), "2024-26": (24.5, -24), "2017-26": (17, -27)},
        }
        for variant, segs in variants.items():
            for seg, (cagr, mdd) in segs.items():
                for seed in range(5):
                    rows.append(dict(segment=seg, variant=variant, seed=seed, cagr=cagr + seed * 0.1,
                                     mdd=mdd, total=100.0, sharpe=1.0, e1=0, e2=10, may_ai=5))
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(r9, "OUT", Path(tmp)):
                r9.summarize(pd.DataFrame(rows))
                verdict = pd.read_csv(Path(tmp) / "verdict.csv").set_index("variant")
        self.assertFalse(bool(verdict.loc["core", "passed"]))
        self.assertTrue(bool(verdict.loc["winner", "passed"]))
        self.assertFalse(bool(verdict.loc["deep_mdd", "passed"]))
        self.assertFalse(bool(verdict.loc["bad_old", "passed"]))
        self.assertFalse(bool(verdict.loc["bad_new", "passed"]))

    def test_saved_round9_outputs_are_internally_consistent(self):
        verdict = pd.read_csv(r9.OUT / "verdict.csv")
        accounts = pd.read_csv(r9.OUT / "accounts.csv")
        groups = pd.read_csv(r9.OUT / "groups.csv")
        funnel = pd.read_csv(r9.OUT / "cyber_funnel.csv")
        self.assertEqual(len(verdict), len(r9.configs()))
        self.assertFalse(verdict["passed"].any())
        core_rows = accounts[accounts.variant == "core"]
        np.testing.assert_allclose(core_rows["gain"], 0.0)
        np.testing.assert_allclose(core_rows["risk"], 0.0)
        for seg in ("2012-16", "2017-23", "2024-26", "2017-26"):
            f_sum = funnel[funnel.segment == seg]["complete"].sum()
            g_sum = groups[(groups.segment == seg) & (groups.group == "cyber")]["n"].iat[0]
            self.assertEqual(f_sum, g_sum)

    def test_html_report_renders_all_periods_and_both_research_lines(self):
        panel_html = r9_html.compare()
        for seg in ("2017-26", "2012-16", "2017-23", "2024-26"):
            self.assertIn(seg, panel_html)
        self.assertIn("研究線一：底部股持股上限", panel_html)
        self.assertIn("研究線二：突破股題材範圍", panel_html)
        self.assertTrue((r9_html.REPORT.with_suffix(".html")).exists())


if __name__ == "__main__":
    unittest.main()
