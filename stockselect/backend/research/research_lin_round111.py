"""How close are the missed disclosures to each quota boundary?"""
import numpy as np
import research_lin_next as nxt
from research_lin_quota import inputs, GROUPS, FIXED
from research_lin_round103 import allocate


def main():
    m = inputs()
    events = []
    for x in m.orders:
        t,j = x["t"],x["j"]
        kind = m.kind[t,j]
        group = m.pool[t] & (m.kind[t]==kind)
        eligible = bool(m.pool[t,j])
        seats = int((m.fixed[t] & group).sum())
        position = int(1+(group & (m.rank[t]<m.rank[t,j])).sum()) if eligible else None
        hit = int(m.fixed[t,j])
        assert bool(hit)==(eligible and position<=seats)
        # Re-run the allocation, not just a score comparison, including code-order ties.
        score = m.score[t].copy()
        score[j] += .5
        boosted = int(j in allocate(nxt.ranks(score[None,:])[0],m.kind[t],FIXED))
        gap = position-seats if eligible else None
        band = ("pool" if not eligible else "hit" if hit else "near" if gap<=2 else
                "middle" if gap<=5 else "far" if gap<=10 else "deep")
        events.append(dict(**x,group=GROUPS[kind],seats=seats,position=position,gap=gap,
                           band=band,hit=hit,boosted=boosted))
    def summary(label,rows):
        counts = [sum(r["band"]==k for r in rows) for k in ("hit","near","middle","far","deep","pool")]
        return dict(group=label,n=len(rows),hit=counts[0],near=counts[1],middle=counts[2],
                    far=counts[3],deep=counts[4],pool=counts[5],boosted=sum(r["boosted"] for r in rows))
    stats = [summary("全部",events)] + [summary(g,[x for x in events if x["group"]==g]) for g in GROUPS]
    nxt.save(111,"events",events)
    nxt.save(111,"summary",stats)
    nxt.save(111,"quarters",[summary(q,[x for x in events if x["quarter"]==q])
                             for q in sorted({x["quarter"] for x in events})])
    tab = nxt.table(["分組","筆數","命中","差 1–2","差 3–5","差 6–10","差逾 10","池外","理想上限"],
                    [list(x.values()) for x in stats])
    s = stats[0]
    nxt.publish(111,"漏掉的 52 筆，離自己那一組的門檻有多遠？",f"""**52 筆漏選中，{s['near']} 筆只差一兩名，{s['deep']} 筆差超過十名。** 即使事先知道答案，每次只替那一檔加 0.5 分，最多也只多抓到 {s['boosted']-s['hit']} 筆。

{tab}

「差幾名」只在同一組內算，例如較早組第 6 名與 4 席差 2 名。門檻以當晚分配及遞補後的實際席數為準。池外不給假名次，仍算漏選。

理想上限逐筆把真正買進的股票單獨提高 0.5 分再重排，其他股票不加分。同一天有多筆時各自獨立試算。這只限制相同配額下、單檔最多加 0.5 分且不扣分的方法，不代表實際能達到或其他排序的上限。""")


if __name__=="__main__":
    main()
