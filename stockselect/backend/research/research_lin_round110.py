"""Select a challenger on the first three quarters and compare it on the last two."""
import research_lin_next as nxt
from research_lin_quota import summarize, GROUPS

NAMES = {105:"近期再標",106:"價量與外資",107:"領先同業",108:"連續留榜",109:"變動名額"}
CUTOFF = "2026-06-30"


def counts(rows, key):
    return tuple(sum(x[key] for x in rows if x["group"]==g) for g in GROUPS)


def choose(early, fixed):
    eligible = [n for n,c in early.items() if sum(c)>sum(fixed) and all(i>=j for i,j in zip(c,fixed))]
    return max(eligible,key=lambda n:(sum(early[n]),early[n][2],early[n][1],-n),default=None)


def first_only(rows):
    seen = set()
    out = []
    for x in sorted(rows,key=lambda r:(r["day"],r["stock"])):
        if x["stock"] not in seen:
            seen.add(x["stock"])
            out.append(x)
    return out


def main():
    data = {}
    disclosed = {(x["day"],x["stock"]):x["known"] for x in nxt.read(nxt.OUT/"lin_round74/events.csv")
                 if x["kind"]=="slip"}
    for n in NAMES:
        rows = nxt.read(nxt.OUT/f"lin_round{n}/events.csv")
        data[n] = [dict(x, **{k:int(x[k]) for k in ["hit","fixed","original"]}) for x in rows]
        assert len(rows)==102
    early = {n:[x for x in rows if x["day"]<=CUTOFF] for n,rows in data.items()}
    ref = early[105]
    assert len(ref)==69 and max(disclosed[x["day"],x["stock"]] for x in ref)<=CUTOFF
    winner = choose({n:counts(rows,"hit") for n,rows in early.items()},counts(ref,"fixed"))
    chosen = data[winner] if winner else [dict(x,hit=x["fixed"]) for x in data[105]]
    late = [r for r in chosen if r["day"]>CUTOFF]
    assert len(late)==33
    label = f"第 {winner} 輪" if winner else "固定觀察榜"
    selection = []
    for name,rows,key in [("研究原排名",data[105],"original"),("固定 12＋4＋4",data[105],"fixed")]+[
            (f"{n} {NAMES[n]}",data[n],"hit") for n in NAMES]:
        a,b = ([x for x in rows if (x["day"]<=CUTOFF)==first] for first in [True,False])
        x,y = counts(a,key), counts(b,key)
        selection.append(dict(method=name,early=sum(x),late=sum(y),total=sum(x)+sum(y),
                              recent=y[0],older=y[1],fresh=y[2],
                              unique_hits=sum(v[key] for v in first_only(b))))
    nxt.save(110,"selection",selection)
    result,passed = [],True
    for period,g in [("後兩季",late),("每檔一次",first_only(late))]:
        for key,name in [("fixed","固定配額"),("original","研究原榜")]:
            stats = summarize(g,period,110,key)
            delta = [i-j for i,j in zip(counts(g,"hit"),counts(g,key))]
            result.append(dict(period=period,ref=name,n=len(g),base=stats[key],selected=stats["hits"],
                               added=stats["added"],lost=stats["lost"],lo=stats["lo"],hi=stats["hi"]))
            if period=="後兩季":
                passed &= min(delta)>=0 and sum(delta)>0 and stats["lo"]>0
    nxt.save(110,"summary",result)
    nxt.save(110,"events",[dict(x,selected=label) for x in chosen])
    tab = nxt.table(["方法","前三季","後兩季","合計","後期近期","後期較早","後期未標","後期每檔一次"],
                    [list(x.values()) for x in selection])
    detail = nxt.table(["範圍","比較榜","筆數","比較榜命中","選中方案","多中","掉出","下限","上限"],
                       [list(x.values()) for x in result])
    conclusion = "可另做新樣本檢驗" if passed else "保留固定 12＋4＋4 觀察，不改排序"
    nxt.publish(110,"只用前三季挑方法，後兩季還有效嗎？",f"""**{conclusion}。** 依前三季選出{label}，後兩季命中 {result[0]['selected']}／33 筆，固定配額 {result[0]['base']} 筆、原榜 {result[1]['base']} 筆。

{tab}

依 2025 年第 4 季至 2026 年第 2 季的 69 筆選方法，這些單據在 6 月底以前已公開。只有比固定配額多中且三組都不退步才入選。同分依序看未標、較早、輪次較小者。後兩季的 33 筆只用於比較，未回頭更改條件。近期、較早與未標三欄均是後兩季命中筆數。

## 固定同一批買進來比

{detail}

上下限是涵蓋率差的百分點，按買進日整組重抽 5,000 次。每檔一次只取後兩季該股票首次買進，保留加碼。零寬度只表示兩份名單在這批買進的結果一致。

只有後兩季對兩個基準都多中、各組都沒減少且區間下限都大於零，才建議以新資料另驗。過去的研究已看過這些歷史買進，這次依時間拆開無法消除選樣偏差。每個晚上仍只列 20 檔。""")


if __name__=="__main__":
    main()
