import research  # noqa: F401
from importlib.util import find_spec
from unittest import TestCase, skipUnless


@skipUnless(find_spec("pandas"), "離線研究需安裝 pandas")
class WeeklyStudyTests(TestCase):
    def test_partial_week_and_forward_opens(self):
        import pandas as pd
        from research_lin_weekly import thursdays

        days = pd.bdate_range("2026-11-02", "2026-12-28")
        bars = pd.DataFrame(100., index=days,
                            columns=pd.MultiIndex.from_product([["o","h","l","c","amt"], ["6213"]]))
        bars["amt"] = 25_000_000
        for start, end, prices in [
            ("11-23", "11-27", [337,439,321.5,416]),
            ("11-30", "12-04", [439,623,423.5,586]),
            ("12-07", "12-11", [558,566,463,463]),
            ("12-14", "12-17", [455,517,385.5,517]),
        ]:
            for key, value in zip("ohlc", prices):
                bars.loc["2026-"+start:"2026-"+end, (key,"6213")] = value
        day = pd.Timestamp("2026-12-17")
        bars.loc["2026-12-18", ("o","6213")] = 550
        bars.loc["2026-12-25", ("o","6213")] = 495  # 人造交易日曆的第六個開盤
        snap = thursdays(bars.loc[:day], 2026, forward=False)
        self.assertIn((day, "6213", True, None), snap)
        # 週五跌破前低，不可改變週四判定。
        row = next(r for r in thursdays(bars, 2026) if r[0] == day)
        self.assertTrue(row[2])
        self.assertAlmostEqual(row[3], -10.)
        bars.loc[day, ("l","6213")] = 320
        self.assertFalse(any(r[0] == day for r in thursdays(bars, 2026)))
