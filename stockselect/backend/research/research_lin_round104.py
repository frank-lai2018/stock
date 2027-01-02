"""Paired attribution of the 12/4/4 reallocation relative to the original list."""
import numpy as np
import research_lin_next as nxt
from research_lin_quota import inputs, summarize, GROUPS


def main():
    m = inputs()
    delta = m.fixed.astype(int)-m.base
    cases = [("兩榜都有",m.fixed&m.base),("只在觀察榜",delta==1),("只在原榜",delta==-1)]
    seats = []
    for label,mask in cases:
        count = int(mask[m.times].sum())
        hits = int((m.bought & mask).sum())
        seats.append(dict(group=label,seats=count,hits=hits,rate=round(10000*hits/count,2)))
    daily = []
    for t in m.times:
        change = {k: " ".join(m.ids[mask[t]]) for k,mask in [("added",delta==1),("lost",delta==-1)]}
        turnover = {k:int((v[t]&~v[t-1]).sum()) if t!=m.times[0] else ""
                    for k,v in [("original",m.base),("quota",m.fixed)]}
        daily.append(dict(evening=m.dates[t],day=m.dates[t+1],**change,**turnover))
    events = []
    for x in m.orders:
        t,j = x["t"],x["j"]
        events.append(dict(**x,group=GROUPS[m.kind[t,j]],original=int(m.base[t,j]),
                           fixed=int(m.fixed[t,j]),hit=int(m.fixed[t,j]),delta=int(delta[t,j])))
    def summary(rows,name):
        s = summarize(rows,name,104,"original")
        return {k:v for k,v in s.items() if k!="hits"}
    overall = summary(events,"全部")
    quarters = [summary([x for x in events if x["quarter"]==q],q) for q in sorted({x["quarter"] for x in events})]
    checks, text = [], []
    for field,entries in [("月份",[x["day"][:7] for x in events]),("股票",[x["stock"] for x in events])]:
        values = []
        for label in sorted(set(entries)):
            g = [x for k,x in zip(entries,events) if k!=label]
            values.append(sum(x["delta"] for x in g))
            checks.append(dict(field=field,omitted=label,n=len(g),delta=values[-1]))
        text.append(f"每次去掉一個{field}，剩餘的命中差額介於 {min(values):+d} 到 {max(values):+d} 筆。")
    for key,rows in [("events",events),("daily",daily),("precision",seats),("summary",[overall]),
                     ("quarters",quarters),("omit",checks)]:
        nxt.save(104,key,rows)
    tab = nxt.table(["範圍","名額合計","命中","每萬席命中"],[list(x.values()) for x in seats])
    qtab = nxt.table(["範圍","樣本","原榜","觀察榜","新增","掉出","差額下限","上限"],
                     [list(x.values()) for x in [overall]+quarters])
    turnover = [np.mean([x[k] for x in daily[1:]]) for k in ("original","quota")]
    nxt.publish(104,"固定配額多抓兩筆，換了多少名額？",f"""**每晚平均換掉原榜 {seats[1]['seats']/len(daily):.2f} 檔，新增 {overall['added']} 筆，掉出 {overall['lost']} 筆。** 原榜每日平均換入 {turnover[0]:.2f} 檔，觀察榜 {turnover[1]:.2f} 檔。

{tab}

每晚每檔算一席。只在某榜的兩列名額相同，直接比較差額。每萬席命中只認隔日有去重後公開買進的股票。兩榜都沒抓到的買進仍計入下表分母。

{qtab}

差額為觀察榜減原榜的涵蓋率，按買進日整組重抽 5,000 次，列 95% 區間的上下限（百分點）。{' '.join(text).replace('一個股票','一檔股票')}

本輪按月使用第 74 輪分數，觀察榜逐晚核對第 103 輪。檢查重複使用的歷史只能看敏感度。未來封存固定用 2026 年 12 月權重。""")


if __name__ == "__main__":
    main()
