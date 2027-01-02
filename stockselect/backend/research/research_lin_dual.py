"""Independent paired rule analysis and point-in-time shortlist experiments."""
from pathlib import Path
import json
import datetime as dt

OUT = Path("research/lin_dual")
CACHE = Path(".local/lin_dual")
R62 = Path("research/lin_round62")
R74 = Path("research/lin_round74")
RAW = Path(".local/lin_round74")
RULES = ["突破", "營收成長", "型態", "法人與營收排序", "大盤季線", "弱市全賣", "移動停利"]
GROUP = ["從沒標過", "更早標過", "近20場標過"]
SIZES = [10, 20, 30, 50]
FAMILY = ["原排名", "規則加分", "熟股優先", "熟股加規則", "純條件"]
PARAMS = "day weeks line amount growth traits foreign high market stop trail slots hold".split()


def save(df, name):
    dest = OUT / (name + ".csv")
    tmp = CACHE / (name + ".tmp")
    df.to_csv(tmp, index=False, encoding="utf-8-sig", float_format="%.6f")
    tmp.replace(dest)


def pairs():
    import pandas as pd
    r = pd.read_csv(R62 / "results.csv")
    assert not r.duplicated(["who","segment","n","on"]).any()
    r = r.sort_values(["who","segment","n","on"])
    d = r.groupby(["who","segment","n"])[["on","cagr","mdd"]].diff()
    bits = {1 << i: k for i, k in enumerate(RULES)}
    r = r.assign(rule=d.on.map(bits), gain=d.cagr, shallower=d.mdd)
    assert d.on.dropna().isin(bits).all()
    x = r.dropna(subset=["rule"]).copy()
    assert x.groupby(["who","segment","n"]).rule.nunique().eq(7).all()
    full = r[r.on == 127].copy()
    base = r[r.on == 0].set_index(["who","segment","n"])
    full = full.join(base[["cagr","mdd"]], on=["who","segment","n"], rsuffix="_base")
    full = full.assign(rule="七條合用", gain=full.cagr-full.cagr_base, shallower=full.mdd-full.mdd_base)
    return pd.concat([x, full], ignore_index=True).merge(pd.read_csv(R62/"settings.csv"),on="n",validate="many_to_one")


def track_a(param=None):
    x = pairs()
    keys = ["who","segment","rule"] + ([param] if param else [])
    x = x.assign(up=x.gain > 0, safer=x.shallower > 0, both=(x.gain > 0) & (x.shallower > 0))
    table = x.groupby(keys,sort=False).agg(n_sets=("n","size"), median_cagr_pp=("gain","median"),
        median_mdd_improvement_pp=("shallower","median"),up=("up","mean"),safer=("safer","mean"),both=("both","mean")).reset_index()
    if not param:
        assert table.n_sets.eq(500).all()
        spans = x[x.segment != "2017-26"].groupby(["who","rule","n"])[["up","safer","both"]].all()
        save(spans.groupby(["who","rule"]).mean().reset_index(),"A_consistency")
    save(table, "A_" + (param or "rules"))


def signals(m, r):
    import numpy as np
    import pandas as pd
    c = pd.DataFrame(m.last)
    top = pd.DataFrame(m.raw["adj_high"]).shift(1).rolling(60, min_periods=55).max()
    high = (c > top).to_numpy()
    above = (c > c.rolling(50).mean()).to_numpy()
    net = pd.DataFrame(r.grid(m, r.copied("inst"), "foreign_net"))
    foreign = (net.rolling(3).min() > 0).to_numpy()
    rev = r.copied("revenue").sort_values(["stock_id","revenue_month"]).copy()
    # Exact calendar months, with latest publication of all six inputs as availability.
    months = rev.revenue_month.dt.to_period("M")
    lookup = rev.set_index(["stock_id",months])
    assert lookup.index.is_unique
    parts = [lookup.reindex(pd.MultiIndex.from_arrays([rev.stock_id,months-k])).reset_index(drop=True)
             for k in (0,1,2,12,13,14)]
    a,b,d,e,f,g = [p.revenue.to_numpy() for p in parts]
    available = pd.concat([p.available_date for p in parts],axis=1).max(axis=1,skipna=False)
    y = rev.assign(available_date=available.to_numpy(), growth=((a>e)&(e>0)&(e+f+g>0)&
                   (a+b+d>=1.2*(e+f+g))).astype(float)).dropna(subset=["available_date"])
    growth = r.published(m,y,"growth")==1
    return [high, above, growth, foreign, m.t["rev_high"]==1]


def build():
    import numpy as np
    import pandas as pd
    import research_lin_round74 as r
    m = r.world()
    w = r.read("weights")
    s = r.scores(m,w[w.way=="no_chips"])
    flags = signals(m,r)
    pos = np.flatnonzero(np.isfinite(s["no_chips"]).any(axis=1))
    assert np.all(np.diff(pos)==1) and pos[-1]==len(m.days)-1
    tests = r.read("tests",parse_dates=["day"])
    e = tests[(tests.kind=="slip") & (tests.way=="no_chips")].copy()
    t,j = m.days.get_indexer(e.day)-1, m.ids.get_indexer(e.stock)
    assert (j>=0).all() and (t>=pos[0]).all() and (m.days[t]<e.day).all()
    actual = [r.position(s["no_chips"],i,k) for i,k in zip(t,j)]
    assert np.allclose(actual,e.position)
    save(e.assign(t=t-pos[0],j=j,evening=m.days[t]),"B_events")
    tmp = CACHE / "features.tmp.npz"
    np.savez(tmp, days=m.days[pos].strftime("%Y-%m-%d").to_numpy(str), ids=m.ids.to_numpy(str),
             names=m.name.fillna("").to_numpy(str), score=s["no_chips"][pos], pocket=s["pocket"][pos],
             recent=m.t["named20"][pos], ever=m.t["ever"][pos], flags=np.stack([a[pos] for a in flags]))
    tmp.replace(CACHE/"features.npz")


def order(score,pocket,recent,points,kind,size,bonus=.25,quota=.4):
    import numpy as np
    ok = np.flatnonzero(np.isfinite(score))
    value = score + (bonus*points if kind in ("規則加分","熟股加規則") else 0)
    if kind=="純條件":
        # Only public stock attributes. Turnover rank breaks ties.
        value = points + (pocket - recent)
    rank = ok[np.argsort(-value[ok],kind="stable")]
    if kind in ("熟股優先","熟股加規則"):
        keep = ok[recent[ok]>0]
        keep = keep[np.argsort(-pocket[keep],kind="stable")][:round(size*quota)]
        rank = np.r_[keep,rank[~np.isin(rank,keep)]]
    return rank[:size]


def extend(score, pocket, recent, ever, points, size):
    """Preserve the first twenty, then supplement with five familiar and five unseen names."""
    import numpy as np
    ranked = np.argsort(-score,kind="stable")
    ranked = ranked[np.isfinite(score[ranked])]
    first, rest = ranked[:20],ranked[20:]
    hot = rest[recent[rest]>0]
    familiar = hot[np.argsort(-pocket[hot],kind="stable")][:5]
    cold = rest[ever[rest]==0]
    novel = cold[np.argsort(-points[cold].astype(float),kind="stable")][:5]
    extra = np.r_[familiar,novel]
    return np.r_[first,extra,rest[~np.isin(rest,extra)]][:size]


def track_b(suffix="",bonus=.25,quota=.4,omit=None):
    import numpy as np
    import pandas as pd
    with np.load(CACHE/"features.npz") as z:
        days,ids,names,score,pocket,recent,ever,flags = [z[k] for k in
                ("days","ids","names","score","pocket","recent","ever","flags")]
    e = pd.read_csv(OUT/"B_events.csv", dtype={"stock":str})
    points = flags.sum(axis=0) if omit is None else flags.sum(axis=0)-flags[omit]
    t,j = e.t.to_numpy(),e.j.to_numpy()
    group = np.where(recent[t,j]>0,2,ever[t,j].astype(int))
    rows,detail,latest,quarter = [],[],[],[]
    for size in SIZES:
        for kind in FAMILY + (["分層補選"] if size>=30 else []):
            if suffix and kind not in ("規則加分","熟股加規則","熟股優先"):
                continue
            lists = np.array([extend(score[i],pocket[i],recent[i],ever[i],points[i],size)
                              if kind=="分層補選" else order(score[i],pocket[i],recent[i],points[i],kind,size,bonus,quota)
                              for i in range(len(days))])
            assert lists.shape==(len(days),size) and (np.diff(np.sort(lists),axis=1)>0).all()
            hit = (lists[t]==j[:,None]).any(axis=1)
            if kind=="原排名":
                assert np.array_equal(hit,e.position<=size)
            delta = hit.astype(int)-(e.position<=size).to_numpy(int)
            churn = np.mean([len(set(a)-set(b)) for a,b in zip(lists[1:],lists[:-1])])
            for k,label in enumerate(GROUP+["全部"]):
                pick = group==k if k<3 else np.ones(len(e),bool)
                rows.append([kind,size,label,pick.sum(),hit[pick].sum(),hit[pick].mean(),
                             (delta[pick]>0).sum(),(delta[pick]<0).sum(),churn,hit[pick].sum()/((len(days)-1)*size)])
            for q in e.quarter.unique():
                ix = (e.quarter==q).to_numpy()
                quarter.append([kind,size,q,ix.sum(),hit[ix].sum(),hit[ix].mean(),delta[ix].sum()])
            if not suffix:
                detail.append(e[["evening","day","stock","name","quarter"]].assign(group=np.array(GROUP)[group],
                              method=kind,size=size,hit=hit,change=delta,points=points[t,j]))
                for no,k in enumerate(lists[-1],1):
                    latest.append([days[-1],kind,size,no,ids[k],names[k],int(recent[-1,k]),points[-1,k],*flags[:,-1,k]])
    save(pd.DataFrame(rows,columns="method size group n hits recall added lost daily_new observed_share".split()),"B_coverage"+suffix)
    save(pd.DataFrame(quarter,columns="method size quarter n hits recall net".split()),"B_quarters"+suffix)
    if not suffix:
        save(pd.concat(detail),"B_detail")
        table = pd.DataFrame(latest,columns="收盤日 方法 名單長度 排名 股號 股名 近20場次數 條件數 突破60日 站上50日線 營收成長 外資連買3日 營收創高".split())
        save(table,"B_lists")
        save(table[(table.名單長度==20)&(table.方法=="原排名")],"B_watch20")
        save(table[(table.名單長度==30)&(table.方法=="分層補選")],"B_watch30")


def fingerprint(files):
    return [[str(p),p.stat().st_size,p.stat().st_mtime_ns] for p in sorted(files)]


def main():
    checkpoint = CACHE/"progress.json"
    state = json.loads(checkpoint.read_text(encoding="utf8")) if checkpoint.exists() else {}
    a = fingerprint([Path(__file__), R62/"results.csv", R62/"settings.csv"])
    b = fingerprint([Path(__file__), *RAW.glob("*.csv"), R74/"weights.csv",R74/"tests.csv",
                     R74/"titles_more.csv",Path("research/lin_round49/slips.csv"),
                     Path("research/lin_round38/titles.csv"),Path(__file__).with_name("research_lin_round74.py")])
    for key,stamp in [("A",a),("B",b)]:
        if state.get(key)!=stamp:
            state[key]=stamp
            state[key+"_done"]=[]
    jobs = [("A","main",track_a), ("B","main",lambda: (build(),track_b()))]
    variants = [(f"minus{k}",dict(omit=k)) for k in range(5)]
    variants += [(f"q{q}_b{b}",dict(quota=q/100,bonus=b/100)) for q in (20,40,60) for b in (10,25,50) if (q,b)!=(40,25)]
    for param,(name,opts) in zip(PARAMS,variants):
        jobs.extend([("A",param,lambda p=param:track_a(p)),("B",name,lambda n=name,o=opts:track_b("_"+n,**o))])
    for key,name,job in jobs:
        done = state[key+"_done"]
        if name in done:
            continue
        print(dt.datetime.now(),key,name,flush=True)
        job()
        done.append(name)
        if "main" in state["B_done"] and "main" in state["A_done"]:
            summarize(state)
        tmp = checkpoint.with_suffix(".tmp")
        tmp.write_text(json.dumps(state),encoding="utf8")
        tmp.replace(checkpoint)
        print("OK",flush=True)
        return
    raise SystemExit(10)


def summarize(state):
    import pandas as pd
    def read(name):
        return pd.read_csv(OUT/(name+".csv"))
    left, right = [], []
    for p in state["A_done"][1:]:
        x = read("A_"+p)
        x = x[(x.rule=="七條合用") & (x.segment=="2017-26")]
        for who, g in x.groupby("who"):
            left.append([p,who,g.both.min(),g.both.max(),g.n_sets.min()])
    for p in state["B_done"]:
        x = read("B_coverage"+("_"+p if p!="main" else ""))
        right.append(x[(x.group=="全部") & (x["size"]==20)].assign(test=p))
    save(pd.DataFrame(left,columns=["parameter","who","min_both","max_both","min_group_n"]),"A_sensitivity")
    save(pd.concat(right,ignore_index=True),"B_sensitivity")
    text = ["# 雙軌檢查進度", "", f"更新於 {dt.datetime.now():%Y-%m-%d %H:%M:%S}（本機時間）。",
            "", "每項完成後自動更新。兩軌各有一項主分析與 13 項敏感度檢查。",""]
    for k in ("A","B"):
        text.append(f"- {k} 已完成 {len(state[k+'_done'])}/14 項，依序為 "+ "、".join(state[k+"_done"])+"。")
    text.extend(["","[規則分組結果](A_sensitivity.csv)　[候選池調整結果](B_sensitivity.csv)","",
                 "所有變體使用同一段歷史，不能把排名最高的組合當成新樣本證據。"])
    tmp = CACHE/"progress.md.tmp"
    tmp.write_text("\n".join(text)+"\n",encoding="utf8")
    tmp.replace(OUT/"progress.md")


if __name__=="__main__":
    main()

