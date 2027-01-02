"""Allocate a fixed twenty slots, choose on the earlier three quarters only."""
import numpy as np
import research_lin_next as nxt
from research_lin_returns import panel, GROUPS

QUOTAS = [(10,5,5),(8,6,6),(12,4,4),(8,8,4)]


def allocate(rank, kind, quota):
    order = np.flatnonzero(rank < 9999)
    order = order[np.argsort(rank[order])]
    picked = np.zeros(len(rank), dtype=bool)
    for g, n in enumerate(quota):
        picked[order[kind[order]==g][:n]] = True
    picked[order[~picked[order]][:20-picked.sum()]] = True
    result = order[picked[order]]
    assert len(result) == 20
    return result


def selection(early):
    return max(early, key=lambda label: (sum(early[label]),early[label][1],early[label][2]))


def interval(events):
    days = {}
    for x in events:
        total = days.setdefault(x["day"],[0,0])
        total[0] += x["hit"]-x["base"]
        total[1] += 1
    v = np.array(list(days.values()))
    sums = v[np.random.default_rng(103).integers(len(v),size=(5000,len(v)))].sum(axis=1)
    return np.percentile(100*sums[:,0]/sums[:,1],[2.5,97.5])


def main():
    m = panel()
    labels = ["/".join(map(str,q)) for q in QUOTAS]
    strategies = {"原榜":m.rank<=20}
    daily = []
    for label,quota in zip(labels,QUOTAS):
        mask = np.zeros_like(m.bought)
        for t in m.times:
            selected = allocate(m.rank[t],m.kind[t],quota)
            mask[t,selected] = True
            size = np.bincount(m.kind[t,selected], minlength=3)
            daily.append(dict(strategy=label, evening=m.dates[t],day=m.dates[t+1],
                              recent=size[0],older=size[1],fresh=size[2],
                              changes=int((m.rank[t,selected]>20).sum()),stocks=" ".join(m.ids[selected])))
        strategies[label] = mask
    nxt.save(103,"daily",daily)
    early = m.days[:,None] < np.datetime64("2026-06-30")  # next trading day starts Q3
    assert (early & m.bought).sum() == 69
    def hits(label, period):
        on = strategies[label] & m.bought & period
        return [int((on & (m.kind==i)).sum()) for i in range(3)]
    first = {label:hits(label,early) for label in labels}
    winner = selection(first)
    summary, quarters, events = [], [], []
    for label,mask in strategies.items():
        a,b = hits(label,early),hits(label,~early)
        c = np.add(a,b)
        summary.append(dict(strategy=label,early=sum(a),late=sum(b),total=sum(c),
                            recent=c[0],older=c[1],fresh=c[2]))
        for x in m.orders:
            t,j = x["t"],x["j"]
            events.append(dict(**x,strategy=label,group=GROUPS[m.kind[t,j]],base=int(x["old"]<=20),
                               hit=int(mask[t,j]),split="early" if early[t,0] else "late"))
        for q in sorted({x["quarter"] for x in m.orders}):
            g = [x for x in events if x["strategy"]==label and x["quarter"]==q]
            quarters.append(dict(strategy=label,quarter=q,n=len(g),hits=sum(x["hit"] for x in g)))
    nxt.save(103,"events",events)
    nxt.save(103,"summary",summary)
    nxt.save(103,"quarters",quarters)
    checks = []
    for name,period in [("early",early),("late",~early)]:
        group = [x for x in events if x["strategy"]==winner and x["split"]==name]
        lo,hi = interval(group)
        delta = np.subtract(hits(winner,period),hits("原榜",period))
        checks.append(dict(period=name, winner=winner, n=len(group),
                           added=sum(x["hit"]>x["base"] for x in group),
                           lost=sum(x["hit"]<x["base"] for x in group),
                           recent=delta[0],older=delta[1],fresh=delta[2],lo=round(lo,2),hi=round(hi,2)))
    nxt.save(103,"selection",checks)
    aft = checks[-1]
    assert sum(hits("原榜",early))==26 and sum(hits("原榜",~early))==22
    passed = lo>0 and min(delta)>=0 and sum(delta)>0
    conclusion = "可以另做前瞻驗證" if passed else "不建議改動原榜"
    tab = nxt.table(["近期／較早／未標","前三季 69 筆","後兩季 33 筆","合計","近期 45","較早 24","未標 33"],
                    [list(x.values()) for x in summary])
    nxt.publish(103,"每天限 20 檔，預留名額有幫助嗎？",f"""**{conclusion}。** 前三季挑出的 {winner}，到後兩季抓到 {sum(hits(winner,~early))}／33 筆，原榜是 22／33。新增 {aft['added']} 筆、掉出 {aft['lost']} 筆，涵蓋率相差 {100*sum(delta)/33:+.1f} 個百分點，按日期重抽的 95% 區間為 {lo:+.1f} 至 {hi:+.1f} 個百分點。

{tab}

各組依第 74 輪每月原分數排序，依次為近 20 場標過、較早標過、從沒標過。某組不足時按原排名去重補足。逐日檔中每份名單都恰好 20 檔。本輪只測名額分配，沒有同時換掉排序模型。

## 跨期比較

先按 2025 年第 4 季至 2026 年第 2 季的合計命中挑選。同分先看較早，再看未標，仍同分照表中順序。後兩季各組的命中變化依次為 {delta[0]:+d}、{delta[1]:+d}、{delta[2]:+d} 筆。只有這一組分配用於判斷，其餘列供查核。

後兩季新增的是 7 月 3 日南電及 7 月 30 日聯電，都是近期標過的股票。全期近期標過的多 5 筆，較早標過的少 2 筆，從沒標過的少 1 筆。原本希望改善的兩組都沒有進步。

後兩季整體要增加、各組都不能少，且同日整組重抽 5,000 次的差額區間下限須大於零。過去研究已看過這五季，這次切分仍屬歷史探索。這裡的 20 檔是單一榜單，不可直接與三榜合計最多 60 檔的涵蓋率比較。""")


if __name__ == "__main__":
    main()
