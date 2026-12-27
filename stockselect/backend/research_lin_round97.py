"""Pick a method on the first three quarters, then look at the last two. The rule was fixed before round 96 ran."""
from research_lin_next import OUT, load, read, save, publish, table, np

EARLY = ("2025Q4","2026Q1","2026Q2")
LATE = ("2026Q3","2026Q4")
METHODS = {91:"近五晚最佳名次",92:"公開買進後五晚",93:"沉寂後再點名",94:"營收年增轉正",95:"隔二十天首次突破",96:"大漲後縮量回月線",
           79:"直播題材升溫",80:"主力合計",81:"主動式 ETF 新增持股",82:"同題材落後股",84:"美股題材隔夜漲",85:"大戶增加、零股戶減少"}
MAIN = range(91,97)


def score(rows):
    """Net hits against the original list, by period and by quarter. rows carry quarter, new, base, hit."""
    def net(f):
        return sum(x["hit"]-x["base"] for x in rows if f(x))
    result = dict(early=net(lambda x:x["quarter"] in EARLY),early_new=net(lambda x:x["quarter"] in EARLY and x["new"]),
                  late=net(lambda x:x["quarter"] in LATE),late_new=net(lambda x:x["quarter"] in LATE and x["new"]))
    quarters = [net(lambda x,q=q:x["quarter"]==q) for q in EARLY]
    return dict(result,worst=min(quarters),passed=result["early"]>0 and result["early_new"]>0 and min(quarters)>=0)


def choose(table_):
    """None keeps the original list."""
    good = [x for x in table_ if x["passed"]]
    return min(good,key=lambda x:(-x["early"],-x["early_new"],x["round"])) if good else None


def mix(m):
    """How much of each quarter is made of stocks he had never put in a title."""
    pool = np.isfinite(m.score)
    rows = []
    for q in (*EARLY,*LATE):
        a = [x for x in m.orders if x["quarter"]==q]
        t = [i for i in m.times if f"{m.dates[i+1][:4]}Q{(int(m.dates[i+1][5:7])+2)//3}"==q]
        new,old = [[x for x in a if x["new"]==k] for k in (True,False)]
        rows.append(dict(quarter=q,buys=len(a),new=len(new),new_hits=sum(x["old"]<=20 for x in new),old=len(old),
                         old_hits=sum(x["old"]<=20 for x in old),tagged=round(float((pool&(m.ever>0))[t].sum(axis=1).mean()),1),
                         new_seats=round(float(((m.rank<=20)&(m.ever==0))[t].sum(axis=1).mean()),1)))
    return rows


def main():
    m = load()
    known = {(x["day"],x["stock"]):x for x in m.orders}
    rows = []
    for n,name in METHODS.items():
        events = []
        for x in read(OUT/f"lin_round{n}"/"events.csv"):
            a = known[x["day"],x["stock"]]
            events.append(dict(quarter=a["quarter"],new=a["new"],base=int(float(x["base"])),hit=int(float(x["hit"]))))
            assert events[-1]["base"]==int(a["old"]<=20)
        assert len(events)==len(known)
        rows.append(dict(round=n,method=name,main=n in MAIN,**score(events)))
    save(97,"selection",rows)
    pick = choose([x for x in rows if x["main"]])
    extra = choose(rows)
    assert pick is None and extra is None          # the text below is written for this outcome
    base = {k:(sum(x["quarter"] in q for x in m.orders),sum(x["quarter"] in q and x["old"]<=20 for x in m.orders),
               sum(x["quarter"] in q and x["new"] for x in m.orders),sum(x["quarter"] in q and x["new"] and x["old"]<=20 for x in m.orders))
            for k,q in [("early",EARLY),("late",LATE)]}
    tab = table(["輪次","方法","前三季整體","前三季新股","最差一季","後兩季整體","後兩季新股","符合"],
                [[x["round"],x["method"],*(f"{x[k]:+d}" if x[k] else 0 for k in ("early","early_new","worst","late","late_new")),
                  "是" if x["passed"] else "否"] for x in rows])
    up = [x for x in rows if x["early"]>0]
    new = [x for x in rows if x["early_new"]>0]
    late = [x for x in rows if x["late"]>0]
    names = lambda a:"、".join(f"第 {x['round']} 輪" for x in a)
    assert up and new and not late
    quarters = mix(m)
    save(97,"quarters",quarters)
    first,last = quarters[0],quarters[-1]
    seats = table(["季","買進","從沒標過","其中命中","標過","其中命中","候選池裡標過的檔數","20 席裡沒標過的"],[x.values() for x in quarters])
    publish(97,"用前三季挑方法，後兩季還有用嗎？",f"""**前三季沒有任何方法符合條件，所以延用原榜。** 本批六種和先前六種都一樣。照規則沒有挑出方法，後兩季沒有可以驗收的對象。

{tab}

表中數字是和原榜相比的淨增減筆數。原榜前三季命中 {base['early'][1]}／{base['early'][0]} 筆，其中從沒標過的 {base['early'][3]}／{base['early'][2]} 筆。後兩季命中 {base['late'][1]}／{base['late'][0]} 筆，從沒標過的 {base['late'][3]}／{base['late'][2]} 筆。

## 哪些地方接近

- 前三季整體有增加的是{names(up)}。
- 前三季從沒標過的股票有增加的是{names(new)}。
- 後兩季整體沒有任何一種增加。

## 後兩季的考題不一樣

**他後兩季大多回頭買標過的股票。** 從沒標過的只有 {base['late'][2]}／{base['late'][0]} 筆，前三季是 {base['early'][2]}／{base['early'][0]} 筆。所以原榜後兩季命中率變高，不代表變準，有一部分是題目變簡單。

{seats}

- 從沒標過的命中 {base['early'][3]} 筆，全部在前兩季。後三季 {sum(x['new'] for x in quarters[2:])} 筆一筆都沒中。
- 直播標過的股票只會越來越多，候選池裡每晚平均從 {first['tagged']:.0f} 檔增加到 {last['tagged']:.0f} 檔。原榜 20 席留給沒標過股票的，也從平均 {first['new_seats']:.1f} 席降到 {last['new_seats']:.1f} 席。

## 做法

前三季是 2025 年第四季到 2026 年第二季，後兩季是 2026 年第三、第四季。挑選條件有三個。整體命中要多於原榜，從沒標過的命中要多於原榜，三季沒有一季少於原榜。條件在第 96 輪計算前寫定。

## 限制

各輪的逐季結果在寫這個規則時已經看過，原榜也是看過這五季的結果才選定，後兩季不能當成沒看過的考題。每種方法只動到幾筆，差一、兩筆不代表方法有好壞。沒有方法符合，只代表這幾種調整名單的方法沒有幫助，不能證明這些現象和他的買進無關。逐季題目組成是算完才補看的，不在事前設計內。""")


if __name__=="__main__":
    main()
