"""How many misses can a fixed bonus possibly repair?"""
from research_lin_next import load, save, publish, table, GROUPS, np


def main():
    m = load()
    rows = []
    for x in m.orders:
        j,t = x["j"],x["t"]
        s = m.score[t]
        gap = np.partition(s,-20)[-20]-s[j]
        def alone(bonus):
            # Resolve an exact tie with the same stock-code order as the baseline.
            if not np.isfinite(s[j]):
                return False
            value = s[j]+bonus
            return int((s>value).sum()+(s[:j]==value).sum())<20
        rows.append(dict(**x,gap=gap if np.isfinite(gap) else "",base=x["old"]<=20,
                         half=alone(.5),one=alone(1)))
    summary = []
    for k,match in GROUPS.items():
        g = [x for x in rows if match(x)]
        summary.append(dict(group=k,total=len(g),baseline=sum(x["base"] for x in g),
            half=sum(x["half"] for x in g),one=sum(x["one"] for x in g),
            far=sum(100<x["old"]<9999 for x in g),excluded=sum(x["old"]==9999 for x in g)))
    save(89,"events",rows)
    save(89,"summary",summary)
    a,b = summary[:2]
    tab = table(["組別","筆數","原命中","加半分上限","加一分上限","百名外","池外"],[r.values() for r in summary])
    publish(89,"漏選的股票離前二十名有多遠？",f"""**上次採用的 0.5 分，最多只能多找回 {b['half']-b['baseline']} 筆從沒標過的股票。** 全部買進最多多找到 {a['half']-a['baseline']} 筆。這是已經知道答案後的上限。

{tab}

## 上限怎麼算

只替每筆實際買進的股票加分，其他股票完全不加分，再比當晚第 20 名。若加分後仍未入榜，同幅度的任何正向加分訊號都無法讓它入榜。不同買進分別計算，現實中同一天可能互相排擠。池外股票不補進來，百名外不重複計池外。

## 這對後續檢驗有什麼影響

若要涵蓋從沒標過的三分之一，需要 11／33 筆。半分的理論上限為 {b['half']}／33。後續除固定加分外，另測直接改變排序的方式，避免只用一次加分成敗來判定訊號是否存在。""")


if __name__=="__main__":
    main()