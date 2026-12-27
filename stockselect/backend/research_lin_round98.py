"""What can the next 20 disclosed buys tell? Windows of the known 102, then resampled buying days."""
from research_lin_next import OUT, load, read, save, publish, table, np

SIZE = 20
NEED = 10                       # round 75 asks for at least half
LATE = ("2026Q3","2026Q4")


def describe(rows,titles=()):
    """One group of buys. titles are first-ever hashtags, the other half of the round 75 new-stock test."""
    new = [x for x in rows if x["new"]]
    stocks = [x["stock"] for x in rows]
    a,b = rows[0]["day"],rows[-1]["day"]
    side = [x for x in titles if a<=x["day"]<=b]
    hits = sum(x["old"]<=20 for x in rows)
    return dict(first=a,last=b,buys=len(rows),hits=hits,passed=int(hits>=NEED),stocks=len(set(stocks)),
                new=len(new),new_hits=sum(x["old"]<=20 for x in new),titles=len(side),title_hits=sum(x["hit"] for x in side))


def future(rows,size=SIZE,draws=20000,seed=98):
    """Draw whole buying days with replacement until there are size buys. Columns: hits, new, new hits."""
    days = {}
    for x in rows:
        days.setdefault(x["day"],[]).append((x["old"]<=20,x["new"]))
    longest = max(map(len,days.values()))
    data = np.zeros((len(days),longest,2),dtype=int)
    real = np.zeros((len(days),longest),dtype=bool)
    for i,v in enumerate(days.values()):
        data[i,:len(v)],real[i,:len(v)] = v,True
    rng = np.random.default_rng(seed)
    pick = rng.integers(len(days),size=(draws,size))   # a day holds at least one buy, so size days always suffice
    order = np.argsort(np.where(real[pick],rng.random((draws,size,longest)),2.),axis=2)   # the cut day keeps a random part
    got = np.take_along_axis(data[pick],order[...,None],axis=2).reshape(draws,-1,2)
    use = np.take_along_axis(real[pick],order,axis=2).reshape(draws,-1)
    use &= use.cumsum(axis=1)<=size
    assert (use.sum(axis=1)==size).all()
    hit,new = got[...,0]*use,got[...,1]*use
    return np.stack([hit.sum(axis=1),new.sum(axis=1),(hit*new).sum(axis=1)],axis=1)


def tails(n,p):
    """Chance of at least k hits out of n, for k = 0 to n+1."""
    k = np.arange(n+1)
    logs = np.concatenate([[0],np.log(np.arange(1,n+1)).cumsum()])
    chance = np.exp(logs[n]-logs[k]-logs[n-k]+k*np.log(p)+(n-k)*np.log(1-p))
    return np.append(chance[::-1].cumsum()[::-1],0)


def needed(low,high,alpha=.05,power=.8,top=400):
    """Fewest buys that tell high from low, one sided. Every larger size up to top must work too."""
    ok = [tails(n,high)[np.argmax(tails(n,low)<=alpha)]>=power for n in range(1,top+1)]
    return next(n for n in range(1,top+1) if all(ok[n-1:]))


def main():
    m = load()
    rows = sorted(m.orders,key=lambda x:(x["day"],x["stock"]))
    titles = [dict(day=x["day"],hit=int(float(x["position"] or 9999)<=20)) for x in read(OUT/"lin_round74"/"tests.csv")
              if x["kind"]=="title" and x["way"]=="no_chips" and x["ever"]=="False"]
    assert len(titles)==50
    rolling = [dict(kind="連續",start=i+1,**describe(rows[i:i+SIZE],titles)) for i in range(len(rows)-SIZE+1)]
    blocks = [dict(kind="不重疊",start=i+1,**describe(rows[i:i+SIZE],titles)) for i in range(0,len(rows)-SIZE+1,SIZE)]
    save(98,"windows",rolling+blocks)

    late = [x for x in rows if x["quarter"] in LATE]
    summary = []
    for label,a in [("五季全部",rows),("只用後兩季",late)]:
        f = np.concatenate([future(a,seed=98+i) for i in range(10)])
        lo,mid,hi = np.percentile(f[:,0],[5,50,95]).astype(int)
        nlo,nmid,nhi = np.percentile(f[:,1],[5,50,95]).astype(int)
        summary.append(dict(source=label,buys=len(a),days=len({x["day"] for x in a}),rate=round(sum(x["old"]<=20 for x in a)/len(a),4),
                            low=lo,middle=mid,high=hi,passed=round(float((f[:,0]>=NEED).mean()),4),
                            new_low=nlo,new_middle=nmid,new_high=nhi,no_new=round(float((f[:,1]==0).mean()),4)))
    save(98,"summary",summary)
    base = sum(x["old"]<=20 for x in rows)/len(rows)
    power = [dict(true=round(p,4),passed=round(float(tails(SIZE,p)[NEED]),4),needed=needed(base,p) if p>base else "") for p in (.35,base,.55,.6,.7)]
    save(98,"power",power)

    months = (m.days[m.times[-1]+1]-m.days[m.times[0]+1]).astype("timedelta64[D]").astype(int)/30.44
    pace = len(rows)/months
    n60 = next(x["needed"] for x in power if x["true"]==.6)
    n70 = next(x["needed"] for x in power if x["true"]==.7)
    hits = [x["hits"] for x in rolling]
    fresh = [x["new"] for x in rolling]
    a,b = summary
    repeat = len(rows)-len({x["stock"] for x in rows})
    publish(98,"再等二十筆買進，能驗收什麼？",f"""**二十筆太少，過不過關主要看他買什麼。** 名單完全不變，如果他像過去五季那樣買，20 筆命中一半以上的機會是 {a['passed']:.0%}。如果像最近兩季那樣多買標過的股票，機會是 {b['passed']:.0%}。

## 過去每 20 筆差多少

{table(["第幾筆起","期間","命中","不同股票","從沒標過","其中命中","標題新標","其中命中"],
       [[x["start"],f"{x['first']} 至 {x['last']}",f"{x['hits']}／20",x["stocks"],x["new"],x["new_hits"],x["titles"],x["title_hits"]] for x in blocks])}

- 把 102 筆依日期排好，每連續 20 筆看一次，共 {len(rolling)} 組。命中最少 {min(hits)} 筆，最多 {max(hits)} 筆，{sum(x['passed'] for x in rolling)} 組達到一半。相鄰的組幾乎是同一批買進，不能當成 {len(rolling)} 次獨立考試。
- 從沒標過的買進，一組最少 {min(fresh)} 筆，最多 {max(fresh)} 筆。
- 102 筆只有 {len(rows)-repeat} 檔不同股票，{repeat} 筆是同一檔再買。

## 下一批 20 筆可能長什麼樣

{table(["拿哪段來抽","買進","原命中率","命中筆數（九成範圍）","達到 10 筆","從沒標過（九成範圍）","一筆新股都沒有"],
       [[x["source"],x["buys"],f"{x['rate']:.0%}",f"{x['low']} 至 {x['high']}",f"{x['passed']:.0%}",f"{x['new_low']} 至 {x['new_high']}",f"{x['no_new']:.0%}" if x["no_new"]>=.005 else "不到 1%"] for x in summary])}

兩列用的是同一份名單，差別在他買的股票。後兩季從沒標過的只有 {sum(x['new'] for x in late)}／{len(late)} 筆，本來就比較好猜。下次驗收要把標過的和從沒標過的分開列。

## 要幾筆才分得出來

{table(["真正的命中率","20 筆中至少 10 筆的機會","要幾筆才分得出它比現在好"],[[f"{x['true']:.0%}",f"{x['passed']:.0%}",x["needed"] or "—"] for x in power])}

照過去每月約 {pace:.1f} 筆的速度，20 筆約要 {SIZE/pace:.0f} 個月，{n60} 筆約要 {n60/pace:.0f} 個月。只有準度大幅提高到 70%，{n70} 筆才看得出來。

## 建議

- 第 75 輪訂的「滿 20 筆再考一次」照舊，條件不改。但它只能當第一次檢查，過了不算證明，沒過也不算推翻。
- 要說名單真的變準，至少看到約 {n60} 筆，而且標過與從沒標過的分開看。
- 從沒標過的股票要合併標題新標的一起算，這也是第 75 輪原本的算法。過去兩種合計命中 {sum(x['new'] and x['old']<=20 for x in rows)+sum(x['hit'] for x in titles)}／{sum(x['new'] for x in rows)+len(titles)} 筆，離三分之一很遠。

## 做法

重抽以買進日為單位，同一天的買進一起抽，抽滿 20 筆為止，共 200,000 次。分辨所需的筆數用二項分布計算，誤判機會 5%、抓得到的機會 80%，每筆當成互不相關。實際上同一檔會重複買，需要的筆數只會更多。

## 限制

原榜是看過這 102 筆才選定的，{base:.0%} 可能偏高。只有秀出來的買進才算得到。事前設計只寫從沒標過的買進，沒寫標題新標的，這裡依第 75 輪原文補上。""")


if __name__=="__main__":
    main()
