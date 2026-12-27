"""Retain past popularity using an expanding maximum over broadcast windows."""
import numpy as np
import research_lin_next as nxt
from research_lin_quota import inputs,compare
from research_lin_round113 import broadcasts


def peak_counts(shows,size):
    seen = np.zeros((len(shows)+1,size),dtype=np.int16)
    for k,ids in enumerate(shows,1):
        seen[k,ids] = 1
    total = np.cumsum(seen,axis=0)
    window = total-total[np.maximum(0,np.arange(len(total))-20)]
    return window,np.maximum.accumulate(window,axis=0)


def main():
    m = inputs("r5","r20","aired","videos")
    window,peak = peak_counts(broadcasts(m),len(m.ids))
    index = np.searchsorted(m.aired,m.days,side="right")
    assert np.array_equal(window[index],m.named20)
    peak = peak[index]
    old = m.kind==1
    flag = old & (peak>=5) & (m.r5>0) & (m.r20>0)
    rows = [dict(day=x["day"],stock=x["stock"],peak=int(peak[x["t"],x["j"]]),
                 fired=int(flag[x["t"],x["j"]])) for x in m.orders if old[x["t"],x["j"]]]
    nxt.save(115,"signals",rows)
    compare(115,m,"曾經連續受到關注的老股票，重新走強會再買嗎？",
            "較早組中，歷來曾在任一段 20 場直播裡標過至少 5 場，現在近 5 日與 20 日都上漲，原分數加 0.5。",flag=flag,
            notes=f"較早組 24 筆有 {sum(x['peak']>=5 for x in rows)} 筆曾達點名門檻，{sum(x['fired'] for x in rows)} 筆同時符合漲幅條件。從 2025 年 3 月底開始逐場累計，無法還原更早的點名。")


if __name__=="__main__":
    main()
