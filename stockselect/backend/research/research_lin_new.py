"""One round of the new-name study, after existing dual-track work. Run via lin_dual_loop."""
import json
import datetime as dt
from pathlib import Path

import research_lin_dual as dual
from lin_new_plan import TASKS

ROOT = Path("research/lin_new")
CACHE = dual.CACHE
MATRIX = CACHE/"unseen.npz"
SPECS = {
    "turnover": ["均額"],
    "surge": ["均額","量比","金額加速"],
    "pressure": ["均額","接近前高","收盤位置","量比"],
    "leader": ["均額","月強度","週強度","同業超額"],
    "rest": ["均額","前段漲幅","量縮","接近前高","回檔"],
    "foreign": ["均額","外資占比","投信占比","月強度"],
    "sales": ["均額","營收年增","營收創高","月強度"],
    "sector": ["均額","同業近期提及","同業強度","量比"],
    "co_move": ["均額","同步性","月強度","量比"],
    "voice": ["均額","語音異常","量比","月強度"],
    "blend": ["均額","月強度","接近前高","量比","金額加速","同步性","同業近期提及"]
}
FEATURES = list(dict.fromkeys(k for keys in SPECS.values() for k in keys))
MODEL = [k for k in FEATURES if k not in ("量縮","回檔","語音異常")]


def write(name, obj):
    tmp = CACHE/(name+".tmp")
    if isinstance(obj,str):
        tmp.write_text(obj.rstrip()+"\n",encoding="utf8")
    else:
        obj.to_csv(tmp,index=False,encoding="utf-8-sig",float_format="%.5f")
    tmp.replace(ROOT/name)


def evidence(m, r):
    """Counts from closed broadcasts. No later broadcast affects an earlier evening."""
    n = len(m.ids)
    shows = m.shows
    lookup = {s.video:i for i,s in enumerate(shows)}
    aired = np.searchsorted([s.day.to_datetime64() for s in shows],m.days.to_numpy(),side="right")
    heard = np.zeros((len(shows),n),dtype=np.int16)
    voice = Path("research/lin_round78/heard.csv")
    if voice.exists():
        a = pd.read_csv(voice,dtype={"stock":str})
        a = a[a.video.isin(lookup)&a.stock.isin(m.ids)]
        heard[a.video.map(lookup).to_numpy(),m.ids.get_indexer(a.stock)] = 1
    counts = np.vstack([np.zeros(n),heard.cumsum(axis=0)])
    near = np.maximum(0,aired-5)
    far = np.maximum(0,aired-60)
    recent = counts[aired]-counts[near]
    usual = counts[near]-counts[far]
    return recent-5*usual/np.maximum(1,near-far)[:,None]


def link(m, pocket):
    """Highest trailing correlation of daily excess returns with a recent title stock."""
    returns = pd.DataFrame(m.day).sub(m.day[:,m.etf],axis=0).to_numpy()
    out = np.full_like(m.day,np.nan)
    for t in range(39,len(m.days)):
        hot = np.flatnonzero(pocket[t]>0)
        if not len(hot):
            continue
        block = returns[t-39:t+1]
        complete = np.isfinite(block).all(axis=0)
        x = np.where(complete,block,0)
        x -= x.mean(axis=0)
        norm = np.sqrt((x*x).sum(axis=0))
        x /= np.where(norm>0,norm,1)
        hot = hot[norm[hot]>0]
        if len(hot):
            out[t] = np.where(norm>0,(x.T@x[:,hot]).max(axis=1),np.nan)
    return out


def labels(m,r,eligible):
    """Training labels use the shown date, not the transaction date, for availability."""
    b = r.slips()
    b = b[b.act.isin(["buy","add"]) & b.stock.isin(m.ids) & b.day.isin(m.days) & b.shown.notna()]
    rows = []
    for a in b.itertuples():
        t,j = m.days.get_loc(a.day)-1,m.ids.get_loc(a.stock)
        if t>=0 and a.shown>=a.day and eligible[t,j]:
            rows.append((a.shown.strftime("%Y-%m-%d"),t,j,"買進"))
    seen = set()
    for s in m.shows:
        t = m.days.searchsorted(s.day)-1
        for code in sorted(set(s.stocks)-seen):
            if code in m.ids and t>=0 and eligible[t,m.ids.get_loc(code)]:
                rows.append((s.day.strftime("%Y-%m-%d"),t,m.ids.get_loc(code),"標題"))
        seen.update(s.stocks)
    return np.array(sorted(rows),dtype=str)


def build():
    import research_lin_round74 as r
    with np.errstate(divide="ignore",invalid="ignore"):
        m = r.market()
    p = r.pocket(m)
    cold = (p["ever"]==0)&(p["slip"]==0)
    pool = m.f.ready & cold
    c,v,amount = map(pd.DataFrame,(m.last,m.raw["volume"],m.amount))
    high,low = map(pd.DataFrame,(m.raw["adj_high"],m.raw["adj_low"]))
    r5 = (c/c.shift(5)-1).to_numpy()
    flow = v.rolling(5,min_periods=4).sum()
    chips = r.copied("inst")
    def ratio(name):
        return pd.DataFrame(r.grid(m,chips,name)).rolling(5,min_periods=4).sum()/flow.where(flow>0)
    vrel = v/v.shift(1).rolling(20,min_periods=15).mean()
    peer, tags = np.full_like(r5,np.nan),np.zeros_like(r5)
    for industry in np.unique(m.industry[m.industry!=""]):
        j = np.flatnonzero(m.industry==industry)
        good = m.f.ready[:,j]&np.isfinite(r5[:,j])
        part = np.where(good,r5[:,j],0)
        count = good.sum(axis=1,keepdims=True)-good
        peer[:,j] = np.where(count>=3,(part.sum(axis=1,keepdims=True)-part)/np.maximum(1,count),np.nan)
        tags[:,j] = (p["named20"][:,j]>0).sum(axis=1,keepdims=True)/len(j)
    rev = r.copied("revenue").sort_values(["stock_id","revenue_month"]).copy()
    prior = rev.groupby("stock_id").revenue.transform(lambda x:x.shift().rolling(23).max())
    rev["high"] = (rev.revenue>prior).astype(float)
    rev.loc[prior.isna(),"high"] = np.nan
    raw = {"均額":m.f.amt20, "量比":vrel, "金額加速":amount.rolling(3).mean()/amount.shift(3).rolling(20,min_periods=15).mean(),
           "接近前高":c/high.shift().rolling(60,min_periods=54).max(),
           "收盤位置":(c-low)/(high-low).where(high>low), "月強度":m.f.r20, "週強度":r5,
           "同業超額":r5-peer,"前段漲幅":c.shift(5)/c.shift(20)-1,"量縮":-vrel,"回檔":-r5,
           "外資占比":ratio("foreign_net"), "投信占比":ratio("trust_net"),
           "營收年增":r.published(m,rev,"yoy_pct"),"營收創高":r.published(m,rev,"high"),
           "同業近期提及":tags,"同業強度":peer,"同步性":link(m,p["named20"]),"語音異常":evidence(m,r)}
    ranks = np.empty((*pool.shape,len(FEATURES)),dtype="float32")
    for i,k in enumerate(FEATURES):
        a = np.asarray(raw[k],float)
        ranks[:,:,i] = r.r51.places(a,pool&np.isfinite(a))
    with np.load(CACHE/"features.npz") as z:
        days = m.days.strftime("%Y-%m-%d").to_numpy(str)
        start = len(days)-len(z["days"])
        assert start>=0 and np.array_equal(days[start:],z["days"])
        assert np.array_equal(m.ids.to_numpy(str),z["ids"])
        assert np.array_equal(m.f.ready[start:],np.isfinite(z["score"]))
        base = z["score"]
        assert np.array_equal(p["ever"][start:],z["ever"])
    temp = MATRIX.with_suffix(".tmp.npz")
    np.savez(temp,days=days,jobs=labels(m,r,pool),start=start,base=base,ranks=ranks,pool=pool,cold=cold,
             amount=m.f.amt20,ids=m.ids.to_numpy(str),names=m.name.fillna("").to_numpy(str))
    temp.replace(MATRIX)


def sample(z):
    e = pd.read_csv(dual.OUT/"B_events.csv",dtype={"stock":str}).sort_values(["day","stock"]).reset_index(drop=True)
    t,j = e.t.to_numpy(),e.j.to_numpy()
    at = t+int(z["start"])
    assert np.array_equal(z["days"][at],e.evening) and np.array_equal(z["days"][at+1],e.day)
    assert np.array_equal(z["ids"][j],e.stock)
    past = pd.read_csv(dual.R74/"events.csv",dtype={"stock":str})
    first = past[past.kind=="slip"].groupby("stock").day.min()
    e["fresh"] = z["cold"][at,j] & (e.stock.map(first)==e.day)
    assert not e[e.fresh].stock.duplicated().any()
    assert not (e.fresh & e.ever).any()
    return e


def profile(z,e):
    rows = []
    sub = e[e.fresh]
    for a in sub.itertuples():
        t = a.t + int(z["start"])
        pool = z["pool"][t].copy()
        if not pool[a.j]:
            continue
        pool[a.j] = False
        choices = np.flatnonzero(pool)
        distance = np.abs(np.log(z["amount"][t,choices]/z["amount"][t,a.j]))
        ctrl = choices[np.argsort(distance,kind="stable")[:20]]
        assert len(ctrl)==20
        x = z["ranks"][t]
        rows.append(pd.DataFrame(dict(day=a.day,stock=a.stock,feature=FEATURES,
                          percentile=50+50*x[a.j],gap=50*(x[a.j]-x[ctrl].mean(axis=0)))))
    daily = pd.concat(rows).groupby(["day","feature"])[["gap","percentile"]].mean().reset_index()
    summary = daily.groupby("feature").agg(days=("day","size"),mean_percentile=("percentile","mean"),
                    matched_gap_pp=("gap","mean"),positive_days=("gap",lambda x:(x>0).sum())).reset_index()
    summary = summary.sort_values("matched_gap_pp",ascending=False)
    write("profile.csv",summary)
    write("sample.csv",e[["day","evening","stock","name","ever","ready","fresh","position"]])
    return summary


def known_rows(jobs, month, with_titles):
    # One example per stock, with priority for actually disclosed purchases.
    known = {}
    for date,t,j,kind in jobs:
        if date[:7]>=month or (kind=="標題" and not with_titles):
            continue
        if j not in known or (known[j][2]=="標題" and kind=="買進"):
            known[j] = (int(t),int(j),kind)
    return list(known.values())


def score(z, name):
    start = int(z["start"])
    if name=="reference":
        return z["base"]
    if name in SPECS:
        idx = [FEATURES.index(k) for k in SPECS[name]]
        return z["ranks"][start:,:,idx].mean(axis=2)
    # Fit ridge to a positive's difference from its evening pool, with no data from the month scored.
    idx = [FEATURES.index(k) for k in MODEL]
    x = z["ranks"][:,:,idx]
    out = np.empty(z["base"].shape)
    months = np.array([d[:7] for d in z["days"][start:]])
    for period in np.unique(months):
        train = known_rows(z["jobs"],period,name=="learn_title")
        # First evening of a new month can be the last trading day of the previous month.
        # Using the evening's own month here is conservative.
        b = np.zeros(len(idx))
        cov = np.eye(len(idx))*5
        for t,j,kind in train:
            weight = 1. if kind=="買進" else .35
            obs = x[t,z["pool"][t]].astype(float)
            b += weight*(x[t,j]-obs.mean(axis=0))
            cov += weight*(obs.T@obs)/len(obs)
        out[months==period] = x[start:][months==period]@np.linalg.solve(cov,b)
    return out


def reserve(order, unseen, seats=5, total=20):
    extra = unseen[:seats]
    return np.r_[extra,order[~np.isin(order,extra)]][:total]


def evaluate(z,e,name):
    start = int(z["start"])
    scores = score(z,name)
    b = z["base"]
    newlists, combined, original, same = [],[],[],[]
    ranks = np.full(b.shape,9999,dtype=np.int32)
    for i,s in enumerate(scores):
        ix = np.flatnonzero(z["pool"][start+i])
        assert len(ix)>=30 and np.isfinite(s[ix]).all()
        all_ix = np.argsort(-b[i],kind="stable")
        all_ix = all_ix[np.isfinite(b[i,all_ix])]
        by_base = ix[np.argsort(-b[i,ix],kind="stable")]
        best = by_base[np.argsort(-s[by_base],kind="stable")]
        ranks[i,best] = np.arange(1,len(best)+1)
        newlists.append(best[:30])
        combined.append(reserve(all_ix,best))
        original.append(all_ix[:20])
        same.append(reserve(all_ix,by_base))
    newlists,combined,original,same = map(np.asarray,(newlists,combined,original,same))
    assert (np.diff(np.sort(combined),axis=1)>0).all() and combined.shape==(len(b),20)
    tt,jj = e.t.to_numpy(),e.j.to_numpy()
    hit = lambda a: (a[tt]==jj[:,None]).any(axis=1)
    x = e[["evening","day","stock","name","quarter","fresh","ever","ready","position"]].copy()
    x["rank"] = ranks[tt,jj]
    x["original"],x["matched"],x["mixed"] = hit(original),hit(same),hit(combined)
    assert np.array_equal(x.original,e.position<=20)
    x["net"] = x.mixed.astype(int)-x.original.astype(int)
    x["vs_matched"] = x.mixed.astype(int)-x.matched.astype(int)
    write(name+"_events.csv",x)
    def report(g):
        fresh = g[g.fresh]
        return dict(n=len(g),new_n=len(fresh),original_new=int(fresh.original.sum()),
                    matched_new=int(fresh.matched.sum()),mixed_new=int(fresh.mixed.sum()),
                    original_all=int(g.original.sum()),mixed_all=int(g.mixed.sum()),
                    added=int((g.net>0).sum()),lost=int((g.net<0).sum()),matched_all=int(g.matched.sum()),
                    **{f"top{k}":int((fresh["rank"]<=k).sum()) for k in (5,10,20,30)})
    quarters = pd.DataFrame([dict(quarter=q,**report(g)) for q,g in x.groupby("quarter")])
    write(name+"_quarters.csv",quarters)
    def churn(a):
        return np.mean([len(set(u)-set(v)) for u,v in zip(a[1:],a[:-1])])
    row = dict(method=name,label=TASKS[name],**report(x),new_churn10=churn(newlists[:,:10]),
               mixed_churn=churn(combined),quarters_ahead=int((quarters.mixed_new>quarters.matched_new).sum()))
    row["pass_gate"] = (row["mixed_new"]-row["matched_new"]>=3 and row["quarters_ahead"]>=2
                        and row["mixed_all"]>=row["original_all"])
    recent = []
    for kind,arr in [("新股獨立排名",newlists),("固定20席",combined)]:
        for i,j in enumerate(arr[-1]):
            recent.append(dict(收盤日=z["days"][-1],名單=kind,順位=i+1,股票代碼=z["ids"][j],股名=z["names"][j],
                     未見股=bool(z["cold"][-1,j]),新股排名=ranks[-1,j] if ranks[-1,j]<9999 else "",
                     **{k:round(float(50+50*z["ranks"][-1,j,FEATURES.index(k)]),1)
                        if z["pool"][-1,j] else "" for k in SPECS.get(name,["均額","月強度","量比"])}))
    write(name+"_list.csv",pd.DataFrame(recent))
    return row,x,quarters


def details(name,row,x,q,stats):
    def names(g):
        return "、".join(f"{d.day} {d.name}" for d in g.itertuples()) or "無"
    lines = [f"# {TASKS[name]}",""]
    if name=="reference":
        lines += [f"原本未上過標題的 {(~x.ever).sum()} 筆，按代碼取第一筆並排除前晚已公開買進後，剩 {row['new_n']} 檔。"
                  f"其中 {len(x[x.fresh & ~x.ready])} 檔未達候選門檻，仍計入分母。",
                  "", "## 和同晚成交額接近的 20 檔未見股比較","",
                  "數字是整個未見池的百分位，先在同一天取平均，再按日平均。差距為首買股減對照股。缺值置中，兩個方向相反的指標會重複顯示。","",
                  "|特徵|平均百分位|比對照高幾點|高於對照的天數|","|---|---:|---:|---:|"]
        for r in stats.itertuples():
            lines.append(f"|{r.feature}|{r.mean_percentile:.1f}|{r.matched_gap_pp:+.1f}|{r.positive_days}/{r.days}|")
        lines += ["","這是描述性比較，不能證明強哥本人使用該條件。基準沿用第 74 輪原排名，在未見股中重排。"]
    elif name in SPECS:
        lines.append("依同晚未見股中「"+"、".join(SPECS[name])+"」的百分位等權平均，缺值置中，同分按原排名。")
    else:
        lines.append("每月只取上月末以前已公開的首買，按代碼去重，計算特徵相對當晚池平均的差，再用加 5 倍單位矩陣的二階矩陣調整權重。"
                    +("首次上標題可補充未有買進的股票，權重 0.35。" if name=="learn_title" else "不加標題樣本。"))
    lines += ["","## 固定名單長度","",
              f"未見股單列前 5、10、20、30 名，各涵蓋 {row['top5']}、{row['top10']}、{row['top20']}、{row['top30']} 檔，分母 {row['new_n']} 檔。"
              f"單列 10 檔每日平均換入 {row['new_churn10']:.1f} 檔。",
              "", f"合併 20 席涵蓋首買 {row['mixed_new']} 檔，原排名 {row['original_new']} 檔，保留相同席數的基準 {row['matched_new']} 檔。"
              f"全體涵蓋 {row['mixed_all']}/{row['n']}，相較原排名新增 {row['added']} 筆、漏掉 {row['lost']} 筆。",
              "", "|季度|首買檔數|原排名|同席基準|本輪|本輪全體|","|---|---:|---:|---:|---:|---:|"]
    for d in q.itertuples():
        lines.append(f"|{d.quarter}|{d.new_n}|{d.original_new}|{d.matched_new}|{d.mixed_new}|{d.mixed_all}/{d.n}|")
    lines += ["","相較同席基準多找到的首買股有 "+names(x[x.fresh & (x.vs_matched>0)])+"。",
              "", "相較同席基準漏掉的首買股有 "+names(x[x.fresh & (x.vs_matched<0)])+"。",
              "", f"[前晚名單]({name}_list.csv) · [逐筆比對]({name}_events.csv) · [逐季]({name}_quarters.csv) · [研究進度](README.md)"]
    write(name+".md","\n".join(lines))


def review(table):
    results = []
    for a in table.itertuples():
        q = pd.read_csv(ROOT/(a.method+"_quarters.csv"))
        diff = q.mixed_new-q.matched_new
        net = q.mixed_all-q.original_all
        results.append(dict(method=a.method,label=a.label,net_new=diff.sum(),worst_without_one=diff.sum()-diff.max(),
                            net_all=net.sum(),worst_all=net.sum()-net.max(),gate=a.pass_gate))
    d = pd.DataFrame(results)
    write("review.csv",d)
    lines = ["# 少看一季，結果還在嗎？","",
             "新股比較對象是保留同樣五席的原排名，全體比較對象是原本不保留席次的前 20 名。逐季輪流拿掉一次，列出最小淨增筆數。","",
             "|做法|新股淨增|剔除一季最少|全體淨增|剔除一季最少|過門檻|","|---|---:|---:|---:|---:|---|"]
    for a in d.itertuples():
        lines.append(f"|[{a.label}]({a.method}.md)|{a.net_new:+d}|{a.worst_without_one:+d}|{a.net_all:+d}|{a.worst_all:+d}|{'是' if a.gate else '否'}|")
    passed = d[d.gate].label.tolist()
    lines += ["",("可追蹤的假說為 "+"、".join(passed)+"。" if passed else "沒有做法通過三項門檻，保留原排名。"),
              "各做法共用同一段歷史。少數季度很少首買，仍需等待新的公開買進確認。"]
    write("review.md","\n".join(lines))



def index(table,done):
    a = table.iloc[0]
    lines = ["# 強哥如何找到新股票？","",
             f"已完成 {len(done)}/{len(TASKS)} 輪，更新於 {dt.datetime.now():%Y-%m-%d %H:%M:%S}。"
             "資料截至 2026 年 12 月 24 日，供研究，不代表買進建議。",
             "",f"[研究設計](design.md) · [同成交額比較](reference.md) · [首買樣本](sample.csv) · [全部結果](scores.csv) · [計算方式](methods.md)",
             "",f"固定 20 席，先列 5 檔從未上標題且未公開買過的股票，其餘按原排名去重補滿。共 {a.new_n} 檔首買、{a.n} 筆買進。"
             f"原排名不保留席位時涵蓋首買 {a.original_new} 檔、全體 {a.original_all} 筆。"
             "首列是保留相同 5 席的比較基準。最右欄是獨立新股名單的成績。","",
             "|方法|首買涵蓋|比同席基準增減|全體涵蓋|獨立前10|","|---|---:|---:|---:|---:|"]
    for r in table.itertuples():
        lines.append(f"|[{r.label}]({r.method}.md)|{r.mixed_new}|{r.mixed_new-r.matched_new:+d}|{r.mixed_all}|{r.top10}|")
    lines += ["",("[查看穩定度與結論](review.md)" if "review" in done else "下一輪將檢查"+TASKS[list(TASKS)[len(done)]]+"。"),
              "", "「首次」限現有資料期間。這裡評估涵蓋率，不能由此推論報酬或還原個人決策。"]
    write("README.md","\n".join(lines))


def run():
    checkpoint = CACHE/"progress.json"
    state = json.loads(checkpoint.read_text(encoding="utf8"))
    sources = [Path(__file__),Path(__file__).with_name("lin_new_plan.py"),CACHE/"features.npz",dual.OUT/"B_events.csv",
               dual.R74/"events.csv",Path("research/lin_round49/slips.csv")]
    voice = Path("research/lin_round78/heard.csv")
    if voice.is_file():
        sources.append(voice)
    stamp = dual.fingerprint(sources)
    prev = state.get("new",{})
    done = prev.get("done",[]) if stamp==prev.get("stamp") else []
    if len(done)==len(TASKS):
        raise SystemExit(10)
    name = list(TASKS)[len(done)]
    print(dt.datetime.now(),"新股",name,flush=True)
    global pd,np
    import numpy as np
    import pandas as pd
    if name=="reference" or not MATRIX.exists():
        build()
    if done:
        table = pd.read_csv(ROOT/"scores.csv")
        table = table[table.method.isin(done)]
        assert table.method.tolist()==done
    if name=="review":
        review(table)
    else:
        with np.load(MATRIX) as data:
            z = dict(data)
        e = sample(z)
        stats = profile(z,e) if name=="reference" else None
        row,x,q = evaluate(z,e,name)
        details(name,row,x,q,stats)
        table = pd.DataFrame([row]) if not done else pd.concat([table,pd.DataFrame([row])],ignore_index=True)
        write("scores.csv",table)
    done.append(name)
    index(table,done)
    state["new"] = {"stamp":stamp,"done":done}
    tmp = checkpoint.with_suffix(".tmp")
    tmp.write_text(json.dumps(state),encoding="utf8")
    tmp.replace(checkpoint)
    print("OK",flush=True)


if __name__=="__main__":
    try:
        dual.main()
    except SystemExit as end:
        if end.code!=10:
            raise
        run()
