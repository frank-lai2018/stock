"""Short pullback within a positive month for repeatedly mentioned stocks."""
from research_lin_quota import inputs,compare


def main():
    m = inputs("r5","r20","bias")
    flag = (m.named20>=3)&(m.r20>0)&(m.r5<=0)&(m.bias>0)
    compare(114,m,"近一月走高、近一週回檔的常見股，強哥會回頭買嗎？",
            "近 20 場至少標過 3 場、近 20 日上漲、近 5 日漲跌幅不大於零，且收盤仍高於 20 日均線，原分數加 0.5。",flag=flag,
            notes="只調整近期組，檢查反覆點名時是否適合降低追漲的比重。回檔條件不代表已有止跌證據。")


if __name__=="__main__":
    main()
