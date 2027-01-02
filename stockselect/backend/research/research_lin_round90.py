"""Use all eligible evenings, including those with no disclosed order."""
from research_lin_next import load, save, publish, table, np


def main():
    m = load()
    top = m.rank<=20
    bought = {(x["t"],x["j"]) for x in m.orders}
    rows = []
    for t in m.times[1:]:
        for j in np.flatnonzero(top[t]):
            rows.append(dict(evening=m.dates[t],day=m.dates[t+1],stock=m.ids[j],rank=m.rank[t,j],
                             entered=not top[t-1,j],new=not m.ever[t,j],hit=int((t,j) in bought)))
    save(90,"events",rows)
    summary = []
    for label,pool in [("全部",rows),("從沒標過",[x for x in rows if x["new"]]),("曾標過",[x for x in rows if not x["new"]])]:
        for changed in [True,False]:
            a = [x for x in pool if x["entered"]==changed]
            hits = sum(x["hit"] for x in a)
            summary.append(dict(group=label,entry="新進榜" if changed else "留榜",seats=len(a),
                                nights=len({x["day"] for x in a}),hits=hits,
                                days=len({x["day"] for x in a if x["hit"]}),rate=hits/len(a)))
    save(90,"precision",summary)
    a,b = summary[:2]
    tab = table(["標題紀錄","狀態","席次","有此類的夜晚","命中筆數","命中日數","每千席命中"],
                [[z["group"],z["entry"],z["seats"],z["nights"],z["hits"],z["days"],f'{1000*z["rate"]:.1f}'] for z in summary])
    publish(90,"每晚只看新進榜，會漏掉多少？",f"""**只看新進榜，會漏掉原榜命中的 {b['hits']}／{a['hits']+b['hits']} 筆。** 每晚平均需看 {a['seats']/(len(m.times)-1):.1f} 檔，省下 {b['seats']/len(rows):.1%} 的名額。

{tab}

## 每個名額的價值

逐晚算前 20 名，昨日不在榜而今晚進榜算新進，包括再度進榜。留榜則是連續兩晚都在榜。新進榜和從沒標過是兩件事。第一晚沒有可比前榜，略過。共 {len(m.times)-1} 晚，包含次日沒有公開買進的夜晚。隔天同時命中多檔只算一個命中日，分組日數不能相加。

每千席命中是被收錄買進的頻率。未公開的單無從觀察，同一股票連日出現也會重複占用名額。這裡不將其解讀成獲利機率。""")


if __name__=="__main__":
    main()