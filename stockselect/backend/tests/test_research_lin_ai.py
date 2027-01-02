import research  # noqa: F401
from importlib.util import find_spec
from unittest import TestCase, skipUnless

if find_spec("pandas"):
    import pandas as pd
    import research_lin_ai as ai
    import research_lin_growth as g


@skipUnless(find_spec("pandas"), "離線研究需安裝 pandas")
class LinAiUniverseStudyTest(TestCase):
    def test_four_way_market_partition_is_mutually_exclusive_and_exhaustive(self):
        industries = pd.Series({
            "2330": "半導體業",
            "2382": "電腦及週邊設備業",
            "2409": "光電業",
            "2002": "鋼鐵工業",
            "1301": "塑膠工業",
            "2881": "金融保險業",
            "6446": "生技醫療業",
            "2371": "電機機械",
        })
        full_members = {"ai_server": {"2382", "2371"}, "tsmc": {"2330"}}
        seed_members = {"ai_server": {"2382"}, "tsmc": {"2330"}}
        u = ai.build_universes(industries, full_members, seed_members)

        # Traditional-industry member 2371 must be excluded from ai12_tech
        self.assertEqual(u["ai12_all"], {"2330", "2382", "2371"})
        self.assertEqual(u["ai12_tech"], {"2330", "2382"})
        self.assertEqual(u["bucket_non_ai12_tech"], {"2409"})
        self.assertEqual(u["bucket_traditional"], {"2002", "1301", "2371"})
        self.assertEqual(u["bucket_fin_bio"], {"2881", "6446"})

        buckets = [
            u["ai12_tech"],
            u["bucket_non_ai12_tech"],
            u["bucket_traditional"],
            u["bucket_fin_bio"],
        ]
        for idx, left in enumerate(buckets):
            for right in buckets[idx + 1:]:
                self.assertTrue(left.isdisjoint(right))
        self.assertEqual(set().union(*buckets), u["all"])

    def test_pool_filter_preserves_full_market_sector_rank_and_stock_independence(self):
        table = pd.DataFrame({
            "i": [1, 2, 5],
            "day": pd.to_datetime(["2024-01-04", "2024-01-11", "2024-02-01"]),
            "stock": ["2382", "2382", "2002"],
            "setup": ["breakout", "breakout", "breakout"],
            "sector_ret": [3.5, 4.0, 2.0],
            "rank_pct": [0.8, 0.9, 0.7],
            "yoy": [15.0, 18.0, 25.0],
            "yoy3": [25.0, 30.0, 22.0],
            "exit_i": [4, 6, 8],
            "reason": ["target", "target", "stop"],
            "net": [19.1, 19.1, -19.8],
        })
        summary, selected = ai.evaluate_pool(table, {"2382"}, g.SYMMETRIC, mode="both", include_yearly=True)
        # Second signal on 2382 (i=2 < exit_i=4) is skipped; 2002 is outside AI tech pool
        self.assertEqual(selected.i.tolist(), [1])
        self.assertEqual(summary["n"], 1)
        self.assertEqual(summary["rate"], 100.0)
        self.assertIn("2024", summary["yearly"])

    def test_l3_loader_reconstructs_all_ai_themes(self):
        full_members, seed_members, names = ai.load_l3_themes()
        for code in ai.AI_BROAD_16:
            self.assertIn(code, full_members)
            self.assertGreater(len(full_members[code]), 0)
            self.assertTrue(seed_members[code].issubset(full_members[code]))
            self.assertTrue(names.get(code))
