"""Rank never-titled stocks within their 4 quota seats by four equal-weight group percentiles."""
import numpy as np
import pandas as pd
import research_lin_next as nxt
import research_lin_round74 as r
from research_lin_quota import inputs, compare
from research_lin_round107 import excess


def percentiles(values, mask):
    """0-100 group-internal percentiles on each evening; missing values sit at 50."""
    frame = pd.DataFrame(np.where(mask & np.isfinite(values), values, np.nan))
    n = frame.notna().sum(axis=1)
    scaled = frame.rank(axis=1, method="average").sub(1.0).div((n - 1).where(n > 1), axis=0) * 100.0
    return np.where(mask, scaled.fillna(50.0).to_numpy(dtype=np.float64), np.nan)


def fresh_orders(m):
    industry = r.copied("stocks").set_index("stock_id").industry.reindex(m.ids).fillna("").to_numpy(str)
    peer5 = excess(m.r5, m.pool, industry)
    fresh = m.pool & (m.kind == 2)
    parts = {
        "amt20": percentiles(m.amount, fresh),
        "r20": percentiles(m.r20, fresh),
        "r5": percentiles(m.r5, fresh),
        "peer5": percentiles(peer5, fresh),
    }
    mean_pct = sum(parts.values()) / 4.0
    ordered = {}
    for t in m.times:
        ordered[t] = order_fresh_day(mean_pct[t], m.amount[t], fresh[t], m.ids)
    return ordered, mean_pct, parts


def order_fresh_day(mean_pct, amount, fresh_mask, ids):
    ix = np.flatnonzero(fresh_mask)
    if len(ix) == 0:
        return ix
    amt = np.where(np.isfinite(amount[ix]), amount[ix], -np.inf)
    # Primary: -mean_pct, Secondary: -amount, Tertiary: stock code ascending.
    order = np.lexsort((np.asarray(ids)[ix], -amt, -mean_pct[ix]))
    return ix[order]


def pick_with_fresh(rank_1d, kind_1d, fresh_ordered, base_fresh=0, alt_fresh=4):
    order = np.flatnonzero(rank_1d < 9999)
    order = order[np.argsort(rank_1d[order])]
    picked = np.zeros(len(rank_1d), dtype=bool)
    picked[order[kind_1d[order] == 0][:12]] = True
    picked[order[kind_1d[order] == 1][:4]] = True
    if base_fresh:
        picked[order[kind_1d[order] == 2][:base_fresh]] = True
    extra = [int(j) for j in fresh_ordered if not picked[j] and rank_1d[j] < 9999 and kind_1d[j] == 2]
    picked[extra[:alt_fresh]] = True
    if picked.sum() < 20:
        picked[order[~picked[order]][: 20 - picked.sum()]] = True
    result = order[picked[order]]
    assert len(result) == min(20, len(order))
    return result


def main():
    m = inputs("amount", "r20", "r5")
    ordered, mean_pct, parts = fresh_orders(m)
    rows = []
    for x in m.orders:
        t, j = x["t"], x["j"]
        if m.kind[t, j] != 2:
            continue
        seq = list(ordered[t])
        pos = seq.index(j) + 1 if j in seq else ""
        rows.append(dict(
            day=x["day"], prior=x["prior"], stock=x["stock"], name=x["name"],
            eligible=int(m.pool[t, j]),
            amt20_pct=round(float(parts["amt20"][t, j]), 2) if m.pool[t, j] else "",
            r20_pct=round(float(parts["r20"][t, j]), 2) if m.pool[t, j] else "",
            r5_pct=round(float(parts["r5"][t, j]), 2) if m.pool[t, j] else "",
            peer5_pct=round(float(parts["peer5"][t, j]), 2) if m.pool[t, j] else "",
            mean_pct=round(float(mean_pct[t, j]), 2) if m.pool[t, j] else "",
            fresh_pos=pos,
        ))
    nxt.save(116, "signals", rows)
    compare(
        116, m,
        "未標股的四席，改按成交額、月週漲幅與同業超額排會更準嗎？",
        "近期 12 席與較早 4 席維持原分數。從沒標過的候選股，改依 20 日均成交額、20 日漲幅、5 日漲幅與 5 日同業超額在未標組內的百分位（0–100，缺值置中為 50）等權平均取前 4 席；同分依 20 日均成交額、股票代號排序，缺額回原排名遞補。",
        picker=lambda t: pick_with_fresh(m.rank[t], m.kind[t], ordered[t], base_fresh=0, alt_fresh=4),
        notes="同業超額沿用第 107 輪算法，排除自己且同業合格股至少 3 檔。這裡的「從沒標過」只看截至當晚的直播標題，未額外排除先前已公開的扣訊單，因此候選母體與網頁獨立新股觀察名單不同。",
    )


if __name__ == "__main__":
    main()
