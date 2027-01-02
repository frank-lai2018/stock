"""Contrast actions, keeping separate messages that the prediction study deduplicates."""
from research_lin_checkpoint import panel, r, export, publish, pd, np


def main():
    m = panel()
    x = r.slips().query("act in ['buy','add']").sort_values("day")
    seen,rows = {},[]
    for a in x.itertuples():
        t,j = m.days.get_indexer([a.day])[0]-1,m.ids.get_indexer([a.stock])[0]
        assert t>=0 and j>=0
        rows.append(dict(day=a.day,stock=a.stock,name=a.name,act=a.act,prior=seen.get(a.stock),
                         recent=m.named20[t,j]>0,r5=m.r5[t,j],r20=m.r20[t,j],bias=m.bias[t,j],
                         opening=m.open[t+1,j]/m.close[t,j]-1,explicit="基本" in str(a.note)))
        if a.act=="buy":
            seen[a.stock]=a.day
    d = pd.DataFrame(rows)
    export(86,"actions",d)
    add = d[d.act=="add"]
    buy = d[d.act=="buy"]
    pairs = add.dropna(subset=["prior"]).merge(buy,left_on=["stock","prior"],right_on=["stock","day"],suffixes=("_add","_buy"))
    export(86,"pairs",pairs)
    summary = []
    for name,q in [("買進",buy),("其中明說基本",buy[buy.explicit]),("加碼",add)]:
        summary.append(dict(group=name,n=len(q),stocks=q.stock.nunique(),recent=q.recent.mean(),
                            **q[["r5","r20","bias","opening"]].median().to_dict()))
    s = pd.DataFrame(summary)
    export(86,"summary",s)
    table = "\n".join(f"|{a.group}|{a.n}|{a.stocks}|{a.recent:.0%}|{a.r5:+.1%}|{a.r20:+.1%}|{a.bias:+.1%}|{a.opening:+.1%}|" for a in s.itertuples())
    publish(86,"基本單和加碼單有不同的選股條件嗎？",f"""**明標加碼的 {len(add)} 筆，只有 {len(pairs)} 筆能找到先前同股的買進紀錄。** 即使配到，也不確定是否同一會員等級或仍持有。不能把兩組差異直接當成兩套進場公式。

|類別|筆數|檔數|近 20 場標過|前 5 日|前 20 日|距月線|當天開盤|
|---|---:|---:|---:|---:|---:|---:|---:|
{table}

## 如何解讀

近 20 場是標題提過的比例，其餘為中位數。前 5、20 日及距 20 日線只算到前一交易日，開盤相對昨收只供描述，未調整除權息。第 49 輪逐筆 action 分類，buy 不一定是首次買進，因此另列註記明說「基本」的子集。明標加碼中，{int(add.recent.sum())} 筆近期標過，{int((add.r5<0).sum())} 筆前五日下跌。

同股最近一次買進配對中，{int((pairs.r5_add<pairs.r5_buy).sum())}／{len(pairs)} 次加碼前五日漲幅較低。公開的加碼可能只對新會員，未公開部位和未展示的虧損都無法補回。保留個案紀錄，暫不把加碼當成獨立訊號。""")


if __name__=="__main__":
    main()