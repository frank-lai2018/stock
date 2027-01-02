"""Ownership concentration, conditioned on observed timestamp of the actual values."""
from research_lin_checkpoint import panel, snapshot, export, compare, np, pd


def main():
    m = panel()
    d = snapshot("distribution","""select stock_id,data_date,values_seen_at at time zone 'Asia/Taipei' seen,
        sum(pct) filter(where level between 12 and 15) big,sum(pct) filter(where level=1) small
        from shareholding_dist join shareholding_observation using(stock_id,data_date)
        where data_date between '2025-08-01' and '2026-12-24' and level in (1,12,13,14,15)
        group by 1,2,3 having count(pct)=5 order by 1,2""")
    d.seen = pd.to_datetime(d.seen,format="mixed")
    d.data_date = pd.to_datetime(d.data_date)
    v = np.full_like(m.score,np.nan)
    rows = []
    for t in m.e.t.unique():
        end = m.days[t]
        cutoff = end+pd.Timedelta(hours=21,minutes=20)
        g = d[(d.seen<=cutoff)&(d.data_date<=end)].copy()
        if g.empty:
            continue
        old = g.groupby("stock_id")[["big","small","data_date","seen"]].shift(4).add_suffix("_old")
        g = g.join(old).drop_duplicates("stock_id",keep="last")
        g = g[(end-g.data_date).dt.days.le(10)&(g.data_date-g.data_date_old).dt.days.between(24,32)&g.stock_id.isin(m.ids)]
        g["large_change"] = g.big-g.big_old
        g["small_change"] = g.small-g.small_old
        g["signal"] = (g.large_change>0)&(g.small_change<0)
        v[t,m.ids.get_indexer(g.stock_id)] = g.signal
        rows.append(g[g.stock_id.isin(m.e[m.e.t==t].stock)].assign(cutoff=cutoff))
    audit = pd.concat(rows)
    export(85,"observations",audit)
    compare(85,m,v,"大戶占比上升、零股戶占比下降，能預測買進嗎？",
            f"比對集保分級前後 4 期（間隔 24 至 32 天），最近一份不超過 10 天。第 12 至 15 級合計占比增加、第 1 級占比減少才加分。每份數值須在前一交易日 21:20 前已入庫，最早實際取得時間為 {d.seen.min():%Y-%m-%d}。",
            "第 1 級只包含持有 1 至 999 股者，未涵蓋所有散戶。占比改變不能推斷同一群人持續買入，7 月起的歷史資料有事後補登。")


if __name__=="__main__":
    main()