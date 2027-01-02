"""Fund entries, with separate as-of and actual capture clocks."""
from research_lin_checkpoint import panel, snapshot, export, compare, np, pd


def signals(m,d):
    joins = np.zeros_like(m.score)
    funds = np.zeros(len(m.days))
    logs = []
    for fund,g in d.groupby("etf_id"):
        prev = None
        for rec in g.itertuples():
            t = m.days.get_indexer([pd.Timestamp(rec.as_of)])[0]
            ids = set(rec.stocks.split(","))
            if t<0 or len(ids)!=rec.n_stocks or not ids:
                prev = None
                continue
            if prev and t==prev[0]+1:
                new = ids-prev[1]
                last = max(prev[2],rec.seen)
                known = pd.Timestamp(last)<=m.days[t]+pd.Timedelta(days=1,hours=0)
                logs.append(dict(fund=fund,day=rec.as_of,added=len(new),timely=known))
                # Use the following trading evening at the earliest, with a five-session expiry.
                for u in range(t+1,min(t+6,len(m.days))):
                    if pd.Timestamp(last) <= m.days[u]+pd.Timedelta(hours=21,minutes=20):
                        funds[u]+=1
                        joins[u,m.ids.isin(new)]+=1
            prev=t,ids,rec.seen
    return np.where(funds[:,None]>0,(joins>0).astype(float),np.nan),pd.DataFrame(logs),funds


def main():
    m = panel()
    d = snapshot("funds","""select s.etf_id,s.as_of,s.n_stocks,s.fetched_at at time zone 'Asia/Taipei' seen,
        string_agg(trim(h.code),',' order by h.code) stocks from etf_snapshot s join etf_holding h using(etf_id,as_of)
        where h.kind='stock' and s.etf_id like '%A' and s.as_of between '2025-09-01' and '2026-12-24'
        group by 1,2,3,4 order by 1,2""")
    v,log,count = signals(m,d)
    export(81,"snapshots",log)
    export(81,"available",pd.DataFrame(dict(day=m.days,pairs=count.astype(int))))
    compare(81,m,v,"主動式 ETF 剛新增的持股，是否更容易被買進？",
            f"檢查 {d.etf_id.nunique()} 檔主動式 ETF。只比同一基金連續交易日兩份完整股票清單，前一份沒有、這份有才算新增。訊號日前 5 個交易日內任一基金新增即觸發，不計當日持股變化。兩份都須在訊號日台北時間 21:20 前已抓取，避免誤用事後回補。共 {len(log):,} 對完整快照。",
            "新增包含重新買回，無法判定基金的動機。可比較的基金數隨日期改變，無有效快照日保留原榜。這裡不把原有部位增持或權重受股價影響上升算成新持股。")


if __name__=="__main__":
    main()