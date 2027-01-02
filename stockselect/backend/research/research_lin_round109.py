"""Dynamic allocation using only disclosures already observable that evening."""
from collections import Counter
import research_lin_next as nxt
from research_lin_quota import inputs, compare, FIXED


def policy(history):
    if len(history) < 20:
        return FIXED
    recent = sum(x["recent"] for x in history[-20:])
    return (14,3,3) if recent>=12 else (10,5,5) if recent<9 else FIXED


def disclosed(rows, day):
    # Deduplicate after removing not-yet-disclosed orders, including delayed duplicates.
    last, known = {}, []
    for x in rows:
        if x["shown"]>day or x["day"]>day:
            continue
        if x["index"] - last.get(x["stock"],-100) <= 5:
            continue
        last[x["stock"]] = x["index"]
        known.append(x)
    return known[-20:]


def main():
    m = inputs()
    orders = []
    for x in nxt.read(nxt.OUT/"lin_round49/slips.csv"):
        if x["act"] not in ("buy","add") or not x["shown"] or x["stock"] not in m.idx:
            continue
        index = m.dates.index(x["day"])
        assert index>0
        recent = int(m.kind[index-1,m.idx[x["stock"]]]==0)
        orders.append(dict(day=x["day"],stock=x["stock"],shown=x["shown"],index=index,recent=recent))
    orders.sort(key=lambda x:(x["day"],x["stock"]))
    quotas,log = {},[]
    for t in m.times:
        history = disclosed(orders,m.dates[t])
        quotas[t] = policy(history)
        log.append(dict(evening=m.dates[t],known=len(history),recent=sum(x["recent"] for x in history),
                        latest_disclosure=max(x["shown"] for x in history),
                        orders=" ".join(x["day"]+"_"+x["stock"] for x in history)))
    nxt.save(109,"signals",log)
    count = Counter(quotas.values())
    compare(109,m,"跟著最近公開買進的組成改名額，會比較準嗎？",
            "截至當晚已公開的買進及加碼，按買進日和代號排序，同股 5 個交易日內去重，取最後 20 筆。看各筆買進前一晚是否在近 20 場標過，至少 12 筆用 14/3/3，少於 9 筆用 10/5/5，其餘或資料未滿 20 筆用 12/4/4。只調整名額，分數不變。",
            quotas=quotas,notes=f"14/3/3 共 {count[14,3,3]} 晚，10/5/5 共 {count[10,5,5]} 晚，12/4/4 共 {count[FIXED]} 晚。公開時間落後交易，這個調整可能追不上近期風格變化。")


if __name__ == "__main__":
    main()
