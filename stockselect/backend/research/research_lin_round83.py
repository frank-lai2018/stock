"""Use only explicit times. Daily highs cannot locate intraday breakouts."""
from research_lin_checkpoint import panel, r, export, publish, pd, np


def period(v):
    if pd.isna(v):
        return "無時刻"
    h,minute = map(int,v.split(":"))
    return ["開盤前","09:00–09:14","09:15–09:29","09:30–09:59","10:00–12:59","13:00 起"][np.searchsorted([540,555,570,600,780],60*h+minute,side="right")]


def main():
    m = panel()
    d = r.slips().query("act in ['buy','add']").drop_duplicates(["day","stock","act"]).copy()
    d["period"] = d.clock.map(period)
    d["strict"] = d.how!="只有旁邊的盤中報價"
    d["opening"] = d.clock.between("09:00","09:29")
    d["above"] = np.nan
    for i,x in d.dropna(subset=["clock","price"]).iterrows():
        t,j = m.days.get_indexer([x.day])[0],m.ids.get_indexer([x.stock])[0]
        if t>0 and j>=0 and np.isfinite(m.high[t-1,j]):
            d.loc[i,"above"] = float(x.price>m.high[t-1,j])
    export(83,"clock",d[["day","stock","name","act","clock","period","price","above","strict","video","second"]])
    timed = d.dropna(subset=["clock"])
    stricter = timed[timed.strict]
    dist = pd.crosstab(d.period,d.act).reindex(["開盤前","09:00–09:14","09:15–09:29","09:30–09:59","10:00–12:59","13:00 起","無時刻"],fill_value=0)
    export(83,"distribution",dist.reset_index())
    table = "\n".join(f"|{k}|{v.buy}|{v['add']}|" for k,v in dist.iterrows())
    publish(83,"有時刻的扣訊單，集中在開盤後嗎？",f"""**{len(d)} 筆買進與加碼中，只有 {len(timed)} 筆有時刻。其中 {timed.opening.sum()} 筆（{timed.opening.mean():.1%}）在 09:00 至 09:29。** 剔除日期僅靠旁邊報價推定的紀錄後，仍有 {stricter.opening.sum()}／{len(stricter)}。開盤前另列。

|台北時間|買進|加碼|
|---|---:|---:|
{table}

## 能否確認突破才買？

只有 {timed.above.count()} 筆同時有時刻、明示價格與前一日最高價，其中 {int(timed.above.sum())} 筆價格高於昨高。掛單、簡訊報價和成交價可能不同。日線無法還原發訊前是否剛突破、急拉或回檔，也不能用當日最高價倒推。

第 49 輪原始紀錄按日期、股票、動作去重，保留相鄰日的不同通知，所以分母不同於預測榜。只採用 clock 欄，不把「早盤」猜成某一分鐘。部分時間來自轉述。缺時刻比例為 {d.clock.isna().mean():.1%}，無法推論全部交易的發訊時段。精確觸發條件仍需有時間戳的原訊息及對應分時成交資料。""")


if __name__=="__main__":
    main()