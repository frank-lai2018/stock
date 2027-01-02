"""Split the 4 never-titled seats: 2 by original score, then 2 deduplicated from round 116."""
from research_lin_quota import inputs, compare
from research_lin_round116 import fresh_orders, pick_with_fresh


def main():
    m = inputs("amount", "r20", "r5")
    ordered, _, _ = fresh_orders(m)
    compare(
        117, m,
        "未標股先留兩席給原分數、兩席給強勢同業排序，能兼顧兩邊嗎？",
        "近期 12 席與較早 4 席維持原分數。從沒標過組先依原分數取前 2 席，再從第 116 輪四項組內百分位等權排序（20 日均成交額、20 日漲幅、5 日漲幅、5 日同業超額）去重後補 2 席；缺額循原排名遞補。",
        picker=lambda t: pick_with_fresh(m.rank[t], m.kind[t], ordered[t], base_fresh=2, alt_fresh=2),
        notes="若原分數前 2 席已包含第 116 輪前段股票，後 2 席會自動往後遞補不重複股票。同業超額需至少 3 檔同業，缺百分位置中為 50。",
    )


if __name__ == "__main__":
    main()
