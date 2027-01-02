"""Do repeated buying branches appear before disclosed orders? Keep aggregate data separate."""
from research_lin_checkpoint import panel, snapshot, wide, export, compare, np, pd


def main():
    m = panel()
    d = snapshot("branches", """select trade_date,stock_id,broker_id,sum(net_shares) net from broker_flow_detail
        where trade_date between '2025-09-01' and '2026-12-24' group by 1,2,3""")
    d.trade_date = pd.to_datetime(d.trade_date)
    rows = []
    for x in m.e.itertuples():
        days = m.days[x.t-2:x.t+1]
        g = d[(d.stock_id==x.stock)&d.trade_date.isin(days)]
        buyers = g[g.net>0].groupby("broker_id").trade_date.nunique()
        rows.append(dict(stock=x.stock,day=x.day,covered=g.trade_date.nunique(),
                         repeat=(buyers>=2).sum() if g.trade_date.nunique()==3 else np.nan))
    z = pd.DataFrame(rows)
    export(80,"coverage",z)
    daily = d.groupby("trade_date").stock_id.nunique().rename("stocks").reset_index()
    export(80,"days",daily)
    a = snapshot("force","""select trade_date,stock_id,net_shares from main_force_daily
        where source='cmoney' and trade_date between '2025-09-01' and '2026-12-24'""")
    v = wide(m,a,"net_shares")
    total = v.rolling(3).sum()
    f = ((total>0)&((v>0).rolling(3).sum()>=2)).astype(float).where(total.notna())
    export(80,"net",pd.DataFrame([dict(day=x.day,stock=x.stock,net3=total.iloc[x.t,x.j]) for x in m.e.itertuples()]))
    compare(80,m,f.values,"買進前有固定分點吸貨嗎？",
            f"分點明細只有 {daily.trade_date.min():%Y-%m-%d} 至 {daily.trade_date.max():%Y-%m-%d} 共 {len(daily)} 日。買進前 3 個交易日都有分點紀錄的只有 {z.repeat.count()} 筆，無法判定是否同一分點至少兩天買超。12 月 24 日新漢的當日紀錄不能推回前晚。",
            f"表中改測獨立的替代問題。CMoney 主力合計自 {a.trade_date.min()} 起，要求前 3 天合計買超且至少 2 天買超，缺一天即不判。這無法辨識券商身分。歷史回補資料按交易日對齊，無法保證當晚已取得，涵蓋股票也非隨機。")


if __name__=="__main__":
    main()