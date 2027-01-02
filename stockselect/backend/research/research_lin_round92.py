"""Use disclosure time, not the private order date. Quantify the mechanical deduplication effect."""
from research_lin_next import OUT, load, read, compare, save, np


def flag_for(m,slips):
    flag = np.zeros_like(m.score,dtype=bool)
    history = []
    for x in slips:
        if x["act"] not in ("buy","add") or not x["shown"] or x["stock"] not in m.idx:
            continue
        assert x["day"]<=x["shown"]
        t = int(m.days.searchsorted(np.datetime64(x["shown"])))
        if t>=len(m.days):
            continue
        j = m.idx[x["stock"]]
        flag[t:t+5,j] = True
        history.append(dict(stock=x["stock"],day=x["day"],shown=x["shown"],first=m.dates[t],
                            last=m.dates[min(t+4,len(m.days)-1)]))
    return flag,history


def main():
    m = load()
    slips = read(OUT/"lin_round49"/"slips.csv")
    f,h = flag_for(m,slips)
    save(92,"signals",h)
    retained = {(x["stock"],x["day"]) for x in m.orders}
    raw = []
    for x in slips:
        if x["act"] not in ("buy","add") or x["day"]<m.dates[m.times[0]+1]:
            continue
        j = m.idx[x["stock"]]
        t = m.dates.index(x["day"])-1
        raw.append(dict(stock=x["stock"],day=x["day"],action=x["act"],trigger=int(f[t,j]),
                        retained=int((x["stock"],x["day"]) in retained)))
    save(92,"precision",raw)
    compare(92,m,"最近公開買進過，接著會再買嗎？",
        "僅用已展示的買進及加碼。以每張單的展示日開始算 5 個交易日晚，遇休市順延。舊單延後展示時，不會倒填進原買進日。",
        f"原榜標準答案對同股間隔不超過 5 個交易日的買進去重，恰好壓低短期再買比例。另查同期未去重的 {len(raw)} 張買進與加碼，{sum(x['trigger'] for x in raw)} 張有先前展示訊號，其中 {sum(x['trigger']*(1-x['retained']) for x in raw)} 張不在去重樣本。這項比較不宜解讀為他會不會加碼。",flag=f)


if __name__=="__main__":
    main()