"""LINE chart card study. Never send messages or modify the application."""
import sys as _sys; from pathlib import Path as _Path; [_sys.path.insert(0, _p) for _p in (str(_Path(__file__).resolve().parents[1]), str(_Path(__file__).resolve().parent)) if _p not in _sys.path]
from research_lin_checkpoint import CACHE, snapshot, export, publish, pd, np
from app.strategies import execution, lin_bojin

END = "2026-12-24"
PARAMS = dict(stop_pct=.08,exit_ma=50,horizon=60,cost_pct=.006,slippage=.001)


def load():
    idx = snapshot("index88","""select trade_date,close from market_index where index_id='TWSE'
        and trade_date between '2015-06-01' and '2026-12-24' order by 1""")
    idx = idx.set_index("trade_date").close.rename(index=pd.Timestamp)
    eps = snapshot("eps88","""select stock_id,period_date,available_date,eps from fundamentals_quarterly
        where available_date between '2015-01-01' and '2026-12-24' order by 1,2""")
    return idx, {k:g for k,g in eps.groupby("stock_id")}


def prices(year):
    return snapshot(f"bars88_{year}",f"""select stock_id,trade_date,adj_open as open,adj_high as high,adj_low as low,
        adj_close as close,open as raw_open,high as raw_high,low as raw_low,close as raw_close,volume,amount
        from price_daily join stock using(stock_id) where security_type='stock' and trade_date between
        '{year}-01-01' and least('{year}-12-31'::date,'2026-12-24'::date)""")


def rs(panel):
    raw = 2*panel/panel.shift(62)+panel/panel.shift(125)+panel/panel.shift(251)
    rank = raw.rank(axis=1,method="min").add((panel.notna()&raw.isna()).sum(axis=1),axis=0)
    return np.floor((rank-1).div((panel.count(axis=1)-1).clip(lower=1),axis=0)*100+.5)


def replay(bars,days,date,cap):
    out = execution.simulate(bars,dict(observed_date=date,max_entry=cap,**PARAMS),calendar=days)
    return {k:out[k] for k in ["execution_state","entry_date","actual_entry","exit_date","exit_price","status","net_return","reason"]}


def year_scan(year,idx,eps):
    p = pd.concat([prices(y) for y in range(year-2,min(2026,year+1)+1)],ignore_index=True)
    p = p[p.trade_date.between(f"{year-2}-06-01",f"{year+1}-05-31")].sort_values(["stock_id","trade_date"])
    days = pd.DatetimeIndex(sorted(p.trade_date.unique()))
    rating = rs(p.pivot(index="trade_date",columns="stock_id",values="close"))
    ma = idx.rolling(60).mean()
    on = set(idx[(idx>ma)&(idx.index.year==year)&(idx.index.weekday==3)].index.strftime("%Y-%m-%d"))
    calendar = list(days.date)
    mature = str(calendar[-61])
    by = p.groupby("stock_id",sort=False)
    p["amt"] = by.amount.transform(lambda x:x.rolling(20).mean())
    p["v20"] = by.volume.transform(lambda x:x.shift().rolling(20).mean())
    p["ma"] = by.close.transform(lambda x:x.rolling(20).mean())
    hit = (p.trade_date.isin(on)&(p.trade_date<=mature)&(p.amt>=2e7)&(p.volume>=1.2*p.v20)&(p.close>p.open)
           &((p.close-p.low)>=.70*(p.high-p.low))&(p.close>p.ma)&(p.ma>by.ma.shift(5)))
    candidates = p[hit]
    rows = []
    for sid,g in candidates.groupby("stock_id"):
        if sid not in eps:
            continue
        f = eps[sid]
        bars = None
        near = {}
        for x in g.itertuples():
            day = x.trade_date
            strength = rating.at[day,sid]
            if not strength>=70:
                continue
            known = f[f.available_date<=day]
            if known.empty or not known.eps.iloc[-1]>0:
                continue
            if bars is None:
                data = by.get_group(sid)
                where = {d:i for i,d in enumerate(data.trade_date)}
                bars = data.to_dict("records")
            i = where[day]
            setup = lin_bojin.analyze(bars[max(0,i-319):i+1],float(strength),near)
            if not setup or setup["status"]!="priority":
                continue
            cap = setup["lin_bojin"]["max_entry"]
            out = replay(bars[max(0,i-60):i+100],calendar,day,cap)
            rows.append(dict(day=day,stock=sid,rs=strength,eps=known.eps.iloc[-1],available=known.available_date.iloc[-1],
                             stage=setup["stage"],cap=cap,**out))
    d = pd.DataFrame(rows)
    print(year,len(on),len(candidates),len(d),flush=True)
    dest = CACHE/f"signals88_{year}.csv"
    d.to_csv(dest.with_suffix(".tmp"),index=False)
    dest.with_suffix(".tmp").replace(dest)
    return d


def scan():
    idx,eps = load()
    for year in range(2017,2027):
        if not (CACHE/f"signals88_{year}.csv").exists():
            year_scan(year,idx,eps)

def notifications():
    # Read only aggregate screening counts. No positions, messages or account details.
    d = snapshot("notifications88","""select observed_date,created_at at time zone 'Asia/Taipei' logged,
        response->'market'->>'above' market, count(*) filter(where x->>'state'='ready') ready,
        count(*) filter(where x->>'state'='ready' and x->>'selected'='true') chosen
        from decision_capture left join lateral jsonb_array_elements(response::jsonb->'items') x on true
        where gate='lin_bojin' and account_kind='notification' and mode='trend_hold'
        and observed_date<='2026-12-24' group by 1,2,3 order by 1,2""")
    latest = d.drop_duplicates("observed_date",keep="last").copy()
    latest["same_day"] = latest.logged.str[:10]==latest.observed_date
    export(88,"notifications",latest)
    return len(d),latest


def visible_cards(alerts):
    """Evaluate the screen alone, without assuming any unallocated stock was purchased."""
    d = snapshot("cards88","""with caps as (
        select distinct on(observed_date) observed_date,created_at,response from decision_capture
        where gate='lin_bojin' and account_kind='notification' and mode='trend_hold'
        and observed_date<='2026-12-24' order by observed_date,created_at desc)
        select observed_date as day, x->>'stock_id' stock_id, x->'lin_bojin'->>'max_entry' cap,
        row_number() over(partition by observed_date order by (x->>'selected')::boolean desc,ord) place
        from caps cross join lateral jsonb_array_elements(response::jsonb->'items') with ordinality a(x,ord)
        where x->>'state'='ready' order by 1,4""")
    assert len(d)==alerts.ready.sum()
    d = d[(d.place<=10)&d.day.isin(alerts[alerts.same_day].observed_date)].copy()
    p = prices(2026)
    bars = p[p.stock_id.isin(d.stock_id)].sort_values("trade_date").groupby("stock_id")
    dates = sorted(p.trade_date.unique())
    # Use a fixed horizon only for the recent, mostly immature snapshot cohort.
    outcomes = []
    for x in d.itertuples():
        i = dates.index(x.day)
        g = bars.get_group(x.stock_id).set_index("trade_date")
        row = dict(day=x.day,stock=x.stock_id,place=x.place,cap=x.cap,
                   market=alerts.loc[alerts.observed_date==x.day,"market"].iloc[0])
        if i+20<=len(dates)-1 and dates[i+1] in g.index and dates[i+20] in g.index:
            signal,entry,end = (g.loc[dates[j]] for j in [i,i+1,i+20])
            fill = entry.open/execution.factor(signal)*1.001
            if fill<=x.cap and execution.locked(entry,signal) is None and execution.locked(end,g.loc[dates[i+19]] if dates[i+19] in g.index else None) not in ("down","missing"):
                row.update(net20=end.close*.999/(entry.open*1.001)-1-.006)
        outcomes.append(row)
    o = pd.DataFrame(outcomes)
    export(88,"visible",o)
    return o


def benchmark(z):
    etf = snapshot("benchmark88","""select trade_date,adj_open,adj_close from price_daily
        where stock_id='0050' and trade_date between '2017-01-01' and '2026-12-24' order by 1""").set_index("trade_date")
    index = pd.read_csv(CACHE/"index88.csv").trade_date
    days = sorted(set(index[index>="2017-01-01"])|set(etf.index))
    etf = etf.reindex(days)
    z = z.sort_values(["day","stock"]).copy()
    z["benchmark"] = z.day.map(etf.adj_close.shift(-60)*.999/(etf.adj_open.shift(-1)*1.001)-1-.006)
    assert z.day.isin(days).all()
    z["year"] = z.day.str[:4].astype(int)
    z["once"] = False
    last = {}
    for i,x in z[z.execution_state=="closed"].iterrows():
        if x.day>=last.get(x.stock,""):
            z.loc[i,"once"] = True
            last[x.stock] = x.exit_date
    return z


def summarize(z):
    rows = []
    top = z.sort_values(["day","rs","stock"],ascending=[True,False,True]).groupby("day").head(10)
    for label,g in [("全部",z),("RS 前十",top),("不重複持有",z[z.once]),("2017–23",z[z.year<=2023]),("2024–26",z[z.year>=2024]),
                    *[(str(k),v) for k,v in z.groupby("year")],*list(z.groupby("stage"))]:
        a = g[g.execution_state=="closed"]
        delta = a.net_return-a.benchmark
        rows.append(dict(group=label,signals=len(g),closed=len(a),skipped=(g.execution_state=="skipped").sum(),
                         pending=(g.status=="pending").sum(),stocks=a.stock.nunique(),days=a.day.nunique(),
                         win=(a.net_return>0).mean(),average=a.net_return.mean(),median=a.net_return.median(),
                         paired=delta.count(),paired_mean=a.net_return[delta.notna()].mean(),benchmark=a.benchmark.mean(),diff=delta.mean(),by_day=delta.groupby(a.day).mean().mean(),
                         stop=(a.status=="loss").mean()))
    return pd.DataFrame(rows)


def main():
    scan()
    n,alerts = notifications()
    cards = visible_cards(alerts)
    z = benchmark(pd.concat([pd.read_csv(CACHE/f"signals88_{y}.csv",dtype={"stock":str}) for y in range(2017,2027)],ignore_index=True))
    export(88,"signals",z)
    s = summarize(z)
    export(88,"summary",s)
    a = s.iloc[0]
    complete = z[z.execution_state=="closed"]
    annual = (complete.net_return-complete.benchmark).groupby(complete.year).agg(["sum","count"])
    sim = annual.values[np.random.default_rng(88).integers(len(annual),size=(5000,len(annual)))].sum(axis=1)
    low,high = np.percentile(100*sim[:,0]/sim[:,1],[2.5,97.5])
    export(88,"years",annual.reset_index())
    winners = int((annual["sum"]>0).sum())
    table = "\n".join(f"|{x.group}|{x.closed}|{x.win:.1%}|{x.average:+.2%}|{x.median:+.2%}|{x.benchmark:+.2%}|{x.diff*100:+.2f}|" for x in s.itertuples())
    assert alerts.chosen.sum()==0 and alerts.market.sum()==1
    publish(88,"舊版 LINE 圖卡的通知與十年週四模擬",f"""**通知快照中沒有配置入選的交易，不能估計實績。** 獨立重播現行圖卡條件，在 {a.days} 個週四得到 {a.closed} 筆可結算模擬，扣成本後每筆平均 {a.average:+.2%}，中位數 {a['median']:+.2%}。其中 {a.paired} 筆有完整對照，圖卡平均 {a.paired_mean:+.2%}，同期買入 0050 持有 60 日平均 {a.benchmark:+.2%}。

按訊號年份拆開，{len(annual)} 年中有 {winners} 年平均高於 0050。以整年為單位重抽 5,000 次，單筆平均差的 95% 區間為 {low:+.2f} 至 {high:+.2f} 個百分點。訊號只有十個年度，年底買進的股票可能跨年持有，區間只供描述。

## 實際保存的通知

{alerts.observed_date.min()} 到 {alerts.observed_date.max()} 有 {n} 份通知快照，同日保留最後版本共 {len(alerts)} 日，其中 {int(alerts.same_day.sum())} 日當天建立。只有 10 月 28 日大盤允許新倉，4 檔符合買點，1 檔受產業上限、3 檔受資金或風險上限限制。通知快照無法證明已送達或個人有成交，沒有交易也不能當成零報酬。

另外只看當日建檔、依日報排序最多前 10 檔的 {len(cards)} 筆買點。假設忽略大盤及配置限制，排除未滿 20 日、缺價、鎖停或開盤超過上限者，{cards.net20.count()} 筆可按隔日開盤買、持有 20 日計算，扣成本平均 {cards.net20.mean():+.2%}。這是觀察圖卡後續表現的假設情境，沒有採用正式出場規則。

## 歷史條件模擬

|期間或類型|已結算|賺錢占比|平均|中位數|0050|差額（百分點）|
|---|---:|---:|---:|---:|---:|---:|
{table}

- 用 lin-bojin-cards-v5 重播每週四，採固定星期方便與雙策略對照。僅取至少留足 60 個交易日的訊號，實際涵蓋 {z.day.min()} 至 {z.day.max()}，行情截至 {END}。first 是首次突破、gap 是跳空、retest 是回測轉強。
- 大盤在季線上、20 日均額至少 2,000 萬、已公布單季 EPS 正數、RS 至少 70，逐檔只傳入當時已知的還原日線給圖卡程式。{len(z)} 筆通過，{a.skipped} 筆未成交，{a.pending} 筆未結算。主表按所有買點逐筆計算，不套用個人配置。另分別測試每天按 RS 取前十（同分依代碼）及同股有部位時不開新倉。
- 使用系統 execution.simulate，隔日開盤進、以圖卡顯示的兩位小數價格為追價上限（頸線加 5%）、停損 8%、收盤低於 50 日線隔日出場，最長 60 日。雙邊各 0.1% 滑價與 0.6% 來回成本。0050 使用隔日開盤至第 60 日收盤還原價，同成本，個股提早出場後現金不計息。以指數及 0050 交易日聯集對齊，0050 在 2025 年 6 月缺五日報價。若買賣日無價格，只排除該筆配對，不跨日補價。差額使用配對樣本。
- 每日等權後相差 {a.by_day*100:+.2f} 個百分點。各筆持有期可能重疊，這是單筆比較，無法直接換算帳戶年化或最大回檔。當前資料庫的普通股範圍、事後修訂資料與固定週四取樣都可能造成偏差。未涵蓋其餘四個平日，無法代表整份每日日報。""")


if __name__=="__main__":
    main()