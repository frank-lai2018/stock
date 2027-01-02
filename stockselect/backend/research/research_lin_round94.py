"""Look for newly available monthly revenue crossing zero YoY, never the month end."""
from research_lin_next import load, read, CACHE, compare, save, np


def turns(data):
    prev = {}
    for x in sorted(data,key=lambda r:(r["stock_id"],r["revenue_month"])):
        s = x["stock_id"]
        month = int(x["revenue_month"][:4])*12+int(x["revenue_month"][5:7])
        if s in prev:
            p,old = prev[s]
            if (month==p+1 and x["available_date"] and old["available_date"]
                    and x["yoy_pct"] and old["yoy_pct"] and float(old["yoy_pct"])<=0<float(x["yoy_pct"])):
                yield s,x["revenue_month"],max(old["available_date"],x["available_date"])
        prev[s] = month,x


def main():
    m = load()
    v = read(CACHE/"lin_round74"/"revenue.csv")
    flag = np.zeros_like(m.score,dtype=bool)
    rows = []
    for s,month,day in turns(v):
        if s not in m.idx:
            continue
        t = int(m.days.searchsorted(np.datetime64(day),side="right"))
        if t>=len(m.days) or day<m.dates[0] or t+4<m.times[0]:
            continue
        flag[t:t+5,m.idx[s]] = True
        rows.append(dict(stock=s,month=month,available=day,first=m.dates[t],last=m.dates[min(t+4,len(m.days)-1)]))
    save(94,"signals",rows)
    tenth = sum(x["available"][-2:]=="10" for x in rows)/len(rows)
    compare(94,m,"月營收年增從非正轉正後，近期買進比較好猜嗎？",
            f"只接受連續兩個月、上月年增率小於或等於零且本月大於零的股票。兩筆資料都可得後，從下一交易日晚起算 5 晚。共找到 {len(rows):,} 次符合的轉折。",
            f"資料庫有 {tenth:.1%} 的轉折可用日落在每月 10 日，可能採統一估計日。這輪只測資料可用後的訊號，無法辨認實際公告時間或還原公告當日交易。",flag=flag)


if __name__=="__main__":
    main()