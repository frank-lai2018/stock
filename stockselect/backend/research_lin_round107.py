"""A relative strength bonus restricted to stocks never seen in the titles."""
import numpy as np
import research_lin_round74 as r
from research_lin_quota import inputs, compare


def excess(returns,pool,industry):
    result = np.full(returns.shape,np.nan)
    for key in np.unique(industry):
        if not key:
            continue
        ix = np.flatnonzero(industry==key)
        x = returns[:,ix]
        valid = pool[:,ix] & np.isfinite(x)
        v = np.where(valid,x,0)
        count = valid.sum(axis=1,keepdims=True)-valid
        other = v.sum(axis=1,keepdims=True)-v
        result[:,ix] = np.where(count>=3,x-other/np.maximum(count,1),np.nan)
    return result


def main():
    m = inputs("r5","r20")
    industry = r.copied("stocks").set_index("stock_id").industry.reindex(m.ids).fillna("").to_numpy(str)
    flag = (m.kind==2) & (m.r20>0) & (excess(m.r5,m.pool,industry)>=.05)
    compare(107,m,"未標股的四個名額，先看漲贏同業的股票？",
            "從沒標過，近 20 日上漲且近 5 日漲幅至少高於同產業其他合格股平均 5 個百分點，原分數加 0.5。至少要有 3 檔其他同業。",flag,
            notes="固定產業分類無法反映跨產業題材。這裡只按標題區分，與排除已公開買進的獨立新股榜條件不同。")


if __name__ == "__main__":
    main()
