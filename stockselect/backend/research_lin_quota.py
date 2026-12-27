"""Common comparisons for 104–118. Only use past observations when forming a list."""
import numpy as np

import research_lin_next as nxt
from research_lin_returns import GROUPS, panel
from research_lin_round103 import allocate

FIXED = (12,4,4)


def inputs(*extra):
    m = panel(*extra)
    m.fixed = np.zeros_like(m.pool)
    m.base = m.rank <= 20
    ref = {x["evening"]: x["stocks"] for x in nxt.read(nxt.OUT/"lin_round103/daily.csv")
           if x["strategy"] == "12/4/4"}
    for t in m.times:
        chosen = allocate(m.rank[t], m.kind[t], FIXED)
        assert " ".join(m.ids[chosen]) == ref[m.dates[t]]
        m.fixed[t,chosen] = True
    assert (m.bought & m.fixed).sum()==50 and (m.bought & m.base).sum()==48
    return m


def summarize(rows, label, n, ref="fixed"):
    delta, count = {}, {}
    for x in rows:
        d = x["day"]
        delta[d] = delta.get(d,0) + x["hit"] - x[ref]
        count[d] = count.get(d,0) + 1
    v = np.array([[delta[d],count[d]] for d in delta])
    samples = v[np.random.default_rng(n).integers(len(v),size=(5000,len(v)))].sum(axis=1)
    low,high = np.percentile(100*samples[:,0]/samples[:,1],[2.5,97.5])
    return dict(group=label, n=len(rows), original=sum(x["original"] for x in rows),
                fixed=sum(x["fixed"] for x in rows), hits=sum(x["hit"] for x in rows),
                added=sum(x["hit"]>x[ref] for x in rows), lost=sum(x["hit"]<x[ref] for x in rows),
                lo=round(float(low),2),hi=round(float(high),2))


def compare(n,m,title,method,flag=None,quotas=None,notes="",picker=None):
    rank = m.rank if flag is None else nxt.ranks(m.score + .5*flag)
    chosen = np.zeros_like(m.pool)
    days = []
    for t in m.times:
        quota = FIXED if quotas is None else quotas[t]
        ids = allocate(rank[t], m.kind[t], quota) if picker is None else picker(t)
        chosen[t,ids] = True
        assert np.all(m.pool[t,ids]) and len(set(ids))==20
        size = np.bincount(m.kind[t,ids],minlength=3)
        days.append(dict(evening=m.dates[t],day=m.dates[t+1],stocks=" ".join(m.ids[ids]),
                         quota="/".join(map(str,quota)),recent=size[0],older=size[1],fresh=size[2],
                         changes=int((~m.fixed[t,ids]).sum()),
                         turnover=int((~chosen[t-1,ids]).sum()) if t!=m.times[0] else "",
                         fired=int((flag[t]&m.pool[t]).sum()) if flag is not None else ""))
    rows = []
    for x in m.orders:
        t,j = x["t"],x["j"]
        rows.append(dict(**x,group=GROUPS[m.kind[t,j]],original=int(m.base[t,j]),fixed=int(m.fixed[t,j]),
                         hit=int(chosen[t,j]),fired=int(flag[t,j]) if flag is not None else ""))
    summary = [summarize(rows,"全部",n)] + [summarize([x for x in rows if x["group"]==g],g,n) for g in GROUPS]
    quarters = [summarize([x for x in rows if x["quarter"]==q],q,n) for q in sorted({x["quarter"] for x in rows})]
    for key,data in [("daily",days),("events",rows),("summary",summary),("quarters",quarters)]:
        nxt.save(n,key,data)
    tab = nxt.table(["範圍","筆數","原榜","固定配額","本輪","多中","掉出","差額區間（百分點）"],
                    [[*list(s.values())[:-2],f"{s['lo']:+.1f} 至 {s['hi']:+.1f}"] for s in summary+quarters])
    total = summary[0]
    turn = np.mean([x["turnover"] for x in days[1:]])
    fixed_turn = np.mean([(m.fixed[t]&~m.fixed[t-1]).sum() for t in m.times[1:]])
    change = np.mean([x["changes"] for x in days])
    fired = "" if flag is None else f"每晚平均有 {np.mean([x['fired'] for x in days]):.2f} 檔符合加分條件。"
    nxt.publish(n,title,f"""**本輪涵蓋 {total['hits']}／102 筆。** 相對固定 12＋4＋4，多中 {total['added']} 筆、掉出 {total['lost']} 筆。每晚平均與固定榜相差 {change:.2f} 檔，每日換入 {turn:.2f} 檔，固定榜換入 {fixed_turn:.2f} 檔。

{tab}

## 如何比較

{method}{' ' + fired if fired else ''}

{notes}

原榜是第 74 輪每月原分數前 20。固定配額為原分數按近期標過、較早標過、從沒標過依序留 12、4、4 席。兩者都只用前一交易日晚的資料，每晚最多 20 席。多中與掉出以固定配額為準。差額區間按買進日整組重抽 5,000 次，列 95% 範圍，未校正多次比較或跨日重複股票。相同歷史已多次使用，不能當作前瞻結果。""")
