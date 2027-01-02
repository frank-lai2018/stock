"""Combine two previously identified group-specific signals without changing weights."""
import research_lin_next as nxt
from research_lin_quota import inputs, compare
from research_lin_round107 import excess
import research_lin_round74 as r


def main():
    m = inputs("bias","r5","r20","volume","foreign5")
    industry = r.copied("stocks").set_index("stock_id").industry.reindex(m.ids).fillna("").to_numpy(str)
    older = (m.kind==1)&(m.bias>0)&(m.r5>0)&(m.r20>0)&(m.volume>1)&(m.foreign5>0)
    fresh = (m.kind==2)&(m.r20>0)&(excess(m.r5,m.pool,industry)>=.05)
    assert not (older&fresh).any()
    for n,signal in [(106,older),(107,fresh)]:
        for x in nxt.read(nxt.OUT/f"lin_round{n}/events.csv"):
            assert signal[int(x["t"]),int(x["j"])]==bool(int(x["fired"]))
    compare(112,m,"較早標過看價量與外資，從沒標過看同業，兩種一起用如何？",
            "較早組須站上月線、5 日與 20 日上漲、成交量超過此前 20 日均量、近 5 日外資淨買。未標組須近 20 日上漲，5 日漲幅超過同業平均至少 5 個百分點，同業排除自己且至少 3 檔。各加 0.5 分，近期組不動。",
            flag=older|fresh,notes="兩個條件作用在不同的組別。同一檔不重複加分。先前已看過第 106、107 輪的結果，合併只用來驗證是否能同時保留兩者的增益。")


if __name__=="__main__":
    main()
