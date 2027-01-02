import research  # noqa: F401
import unittest

import numpy as np
import pandas as pd

import research_lin_round14 as r14


def bundle():
    tc = pd.DataFrame(dict(prio=[1, 0, 1, 0], ext=[0.10, 0.22, 0.35, 0.05], r9_idx=[5, 6, 7, 8],
                           stock=list("ABCD")))
    return {"len_c9": 20, "tables": {"ai9": (tc, ["pA", "pB", "pC", "pD"]), "all": (tc.assign(r9_idx=range(4)), list("abcd"))}}


class Round14Tests(unittest.TestCase):
    def test_caps_exclude_only_overextended_candidates_and_keep_paths_aligned(self):
        sub, paths, rand_len, rank = r14.variant_data(bundle(), "X25")
        self.assertEqual(list(sub.stock), ["A", "B", "D"])
        self.assertEqual(paths, ["pA", "pB", "pD"])
        self.assertEqual(rand_len, 20)
        self.assertEqual(rank.tolist(), [1.0, 0.0, 0.0])

    def test_priority_keeps_theme_order_then_prefers_low_extension(self):
        sub, _, _, rank = r14.variant_data(bundle(), "P_ext")
        order = list(sub.stock.iloc[np.argsort(-rank)])
        self.assertEqual(order, ["A", "C", "D", "B"])            # theme seeds first, then low extension
        self.assertGreater(rank[0] - rank[2], 1.0)                 # 25-point gap is never reordered by U(0,1)

    def test_all_pool_has_no_theme_priority_and_its_own_random_keys(self):
        sub, _, rand_len, rank = r14.variant_data(bundle(), "all_P")
        self.assertEqual(rand_len, 4)
        self.assertEqual(list(sub.stock.iloc[np.argsort(-rank)]), ["D", "A", "B", "C"])
        _, _, _, base_rank = r14.variant_data(bundle(), "all_base")
        self.assertTrue((base_rank == 0).all())

    def test_parents(self):
        self.assertEqual(r14.parent("X30"), "base")
        self.assertEqual(r14.parent("all_X25"), "all_base")


if __name__ == "__main__":
    unittest.main()
