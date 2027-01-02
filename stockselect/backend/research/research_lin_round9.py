"""Round 9 • constrained E1 positions and expanded E2 universes. See design.md."""
from pathlib import Path
import argparse
import numpy as np
import pandas as pd
import research_lin_round8 as r8

pf = r8.pf
g, ai = pf.g, pf.ai
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round9"
CYBER = {"6690", "7765", "8272"}
# Historical software cohort from theme_defs.py at 0cafe5d, before the
# cybersecurity split. Keep this research comparison independent of live tags.
SOFTWARE_R9 = frozenset("6925 2468 6148 6214 3147 6221 6811 6870 6689 2480 6902 3029 6690 7765 6112 6751 8099 6697 2453 5202 8272".split())
CAPS = (1, 2, 3, 5, 10)
N = 200
REF = "core"


def pools():
    m, seed, _ = ai.load_l3_themes()
    m["ai_software"] = seed["ai_software"] = set(SOFTWARE_R9)
    def union(src, codes):
        return set().union(*(src[k] for k in codes))
    core = union(m, ai.AI_HARDWARE_9)
    soft, up = m["ai_software"], m["pcb_material"]
    assert CYBER <= soft
    universes = dict(core=core, cyber=core | CYBER, software=core | soft, upstream=core | up,
                     soft_up=core | soft | up, direct12=union(m, ai.AI_DIRECT_12),
                     no_cpo=core - m["cpo"], no_pcb=core - m["pcb"])
    groups = dict(core=core, cpo=m["cpo"], pcb=m["pcb"], upstream=up, software=soft,
                  added_soft=soft-core, cyber=CYBER, added_12=universes["direct12"]-core)
    # Keep existing priority even if a stock has a second theme with another role.
    core_seeds = union(seed, ai.AI_HARDWARE_9)
    extras = dict(cyber=["ai_software"], software=["ai_software"], upstream=["pcb_material"],
                  soft_up=["ai_software","pcb_material"], direct12=ai.AI_DIRECT_12)
    priority = {key: core_seeds | (union(seed, extras.get(key, []))-core) for key in universes}
    return universes, groups, priority


def save(frame, name):
    frame.to_csv(OUT/(name + ".csv"), index=False, float_format="%.7f", encoding="utf-8-sig")


def prepare(source, rebuild=False):
    key,label,start,stop = source
    path = r8.CACHE/(key+".pkl")
    acc = r8.prepare(*source) if rebuild or not path.exists() else pd.read_pickle(path)
    b,s = pf.data.load(label)
    dates = b.index
    assert dates.equals(acc["dates"])
    universe, groups, priority = pools()
    stocks = set().union(*universe.values())
    names = dict(zip(b.c.columns, s["name"]))
    members = pd.DataFrame([dict(stock=sid, name=names.get(sid,""), in_tech=sid in names,
                                  **{k:sid in vals for k, vals in groups.items()}) for sid in sorted(stocks)])
    mt = pf.rg.market_regime_table(b, s, pf.rg.load_twse())
    folder = g.DATA / "early" if label=="old" else g.DATA
    gr = g.growth_table(g.read_csv(folder,"sales",["revenue_month","available_date"]))
    ind = g.read_csv(g.DATA,"sector").set_index("stock_id").industry
    sig = g.signals(b,ind,gr,start_year=int(start[:4]))
    x = sig[(sig.setup=="breakout") & sig.stock.isin(stocks) & (sig.i >= acc["t0"])].copy()
    x["growth"] = (x.yoy > 0) & (x.yoy3 >= 20)
    x["above"] = mt.tw_above60.to_numpy()[x.i]
    valid = x[x.growth & x.above].copy()
    valid["engine"] = "E2"
    valid["prio"] = valid.stock.isin(priority[REF]).astype(int)
    # Combine original E1 and extended E2 in the same deterministic order as Round 7.
    raw = pd.concat([acc["raw"].query("engine=='E1'")[["engine","i","j","prio"]],
                     valid[["engine","i","j","prio"]]]).sort_values(["i","engine","j"]).reset_index(drop=True)
    assert not raw.duplicated(["engine","i","j"]).any()
    c,paths = pf.trade_paths(raw,g.market_arrays(b),b.c.ffill().to_numpy())
    c["day"],c["stock"] = dates[c.i],b.c.columns[c.j]
    c["name"] = c.stock.map(names)
    e1 = c.engine.eq("E1")
    keep = e1 | c.stock.isin(universe[REF])
    for col in ["engine","i","j","prio","entry","exit","closed","ret"]:
        np.testing.assert_array_equal(c.loc[keep,col].to_numpy(),acc["c"][col].to_numpy())
    c["S2"] = False
    c.loc[e1,"S2"] = acc["c"].loc[acc["c"].engine.eq("E1"),"S2"].to_numpy()
    assert all(np.isfinite(p).all() for p in paths)
    acc.update(c=c, paths=paths)
    save(members,"members_"+key)
    save(c,"candidates_"+key)
    funnel = []
    stats = []
    for seg,account,a,z in pf.SEGMENTS:
        if key!=account:
            continue
        lo,hi = dates.searchsorted([pd.Timestamp(a),pd.Timestamp(z)])
        complete = r8.eligible(c,lo,hi) & ~e1
        for group,ids in groups.items():
            sub = c[complete & c.stock.isin(ids)]
            stats.append(dict(segment=seg, group=group, stocks=sub.stock.nunique(), **r8.trade_summary(sub)))
        for sid in sorted(CYBER):
            hit = x[x.stock.eq(sid) & x.i.between(lo,hi-1)]
            cand = c[c.stock.eq(sid) & ~e1 & c.i.between(lo,hi-1)]
            first = b.c[sid].iloc[:hi].first_valid_index() if sid in names else None
            funnel.append(dict(segment=seg,stock=sid,name=names.get(sid,""),first_bar=first,
                               breakout=len(hit),growth=hit.growth.sum(),market=(hit.growth & hit.above).sum(),
                               tradable=len(cand),complete=(complete & c.stock.eq(sid)).sum()))
    return acc, stats, funnel


CACHE = r8.CACHE.parent / "lin_round9"


def configs():
    return [(u,0,"none") for u in pools()[0]] + [(REF,k,kind) for kind in ["base","S2"] for k in CAPS]


def selection(c, u, cap, kind):
    univ,_,priority = pools()
    keep = c.engine.eq("E2") & c.stock.isin(univ[u])
    if cap:
        keep |= c.engine.eq("E1") & ((kind == "base") | c.S2)
    sub = c[keep].copy()
    sub.loc[sub.engine.eq("E2"),"prio"] = sub.stock.isin(priority[u]).astype(int)
    return sub


def simulate(task):
    key,u,cap,kind = task
    acc = pd.read_pickle(CACHE / (key + ".pkl"))
    c,dates = acc["c"],acc["dates"]
    variant = u if not cap else kind + str(cap)
    sub = selection(c,u,cap,kind)
    ids = sub.index.to_numpy()
    paths = [acc["paths"][i] for i in ids]
    sub = sub.reset_index(drop=True)
    rank = sub.prio.to_numpy().copy()
    is_e1 = sub.engine.eq("E1").to_numpy()
    starts, exits = sub.entry.to_numpy(),sub.exit.to_numpy()
    ret = sub.ret.to_numpy()
    spans = [(seg,*dates.searchsorted([pd.Timestamp(a),pd.Timestamp(z)]),a,z)
             for seg,k,a,z in pf.SEGMENTS if k==key]
    may = (starts >= dates.searchsorted(pd.Timestamp("2025-05-01"))) & (starts < dates.searchsorted(pd.Timestamp("2025-06-01")))
    daily = []
    annual = []
    years = sorted(set(dates[acc["t0"]:].year))
    bounds = dates.searchsorted(pd.to_datetime([str(y) for y in years+[years[-1]+1]]))-1
    for seed in range(N):
        # Shared score per original (engine, date, stock), independent of account capacity.
        sub["prio"] = rank + np.random.default_rng(seed).random(len(c))[ids]
        eq, f = pf.run_account(sub, paths, acc["T"], 10, np.random.default_rng(seed),
                               "rank", t0=acc["t0"], e1_cap=cap)
        fill = np.array([i for i,_,_ in f],dtype=int)
        if abs(eq[-1]-1-sum(a*ret[i] for i,_,a in f))>1e-9:
            raise AssertionError("Ledger mismatch")
        used = fill[is_e1[fill]]
        live = np.bincount(starts[used],minlength=len(eq)+1)-np.bincount(exits[used]+1,minlength=len(eq)+1)
        assert live.cumsum().max() <= cap
        for seg,lo,hi,a,z in spans:
            idx = fill[(starts[fill]>=lo)&(starts[fill]<hi)]
            daily.append(dict(segment=seg,variant=variant,seed=seed,e1=is_e1[idx].sum(),
                         e2=(~is_e1[idx]).sum(),may_ai=(may[idx] & ~is_e1[idx]).sum() if lo<=dates.searchsorted(pd.Timestamp("2025-05-01"))<hi else np.nan,
                         **pf.seg_metrics(eq,dates,a,z)))
        annual.append((eq[bounds[1:]]/eq[bounds[:-1]]-1)*100)
    annual = [dict(year=y,variant=variant,total=v) for y,v in zip(years,np.median(annual,axis=0))]
    print(key, variant, "ok",flush=True)
    return daily,annual


def check_reference(acc,key):
    old = pd.read_pickle(r8.CACHE / (key+".pkl"))
    for cap, kind, rule, mode in [(0, "none", "E2", "E2"), (10, "base", "base", "mix"), (10, "S2", "S2", "mix")]:
        sub = selection(acc["c"], REF, cap, kind)
        paths = [acc["paths"][i] for i in sub.index]
        sub = sub.reset_index(drop=True)
        old_c, old_p = r8.subset(old, rule, mode)
        for seed in (0, 85, 199):
            eq, _ = pf.run_account(sub, paths, acc["T"], 10, np.random.default_rng(seed), "rank", t0=acc["t0"], e1_cap=cap)
            ref, _ = pf.run_account(old_c, old_p, old["T"], 10, np.random.default_rng(seed), "rank", t0=old["t0"])
            np.testing.assert_allclose(eq, ref, atol=1e-12, rtol=0)


def summarize(df):
    ref = df[df.variant.eq(REF)].set_index(["segment","seed"])
    data = df.join(ref[["cagr","mdd"]],on=["segment","seed"],rsuffix="_ref",validate="many_to_one")
    data["gain"] = data.cagr-data.cagr_ref
    data["risk"] = data.mdd-data.mdd_ref
    data["beat_pct"] = 100*(data.gain>1e-10)
    save(data,"paired")
    by = data.groupby(["segment","variant"])
    out = by[["cagr","mdd","total","sharpe","e1","e2","may_ai","gain","risk"]].median()
    out["beat_pct"] = by.beat_pct.mean()
    out["gain_p05"] = by.gain.quantile(.05)
    out["gain_p95"] = by.gain.quantile(.95)
    results = out.reset_index()
    save(results,"accounts")
    delta = results.pivot(index="variant", columns="segment", values="gain")
    delta["risk"] = out.loc["2017-26","risk"]
    delta["passed"] = (delta["2017-26"]>1e-10) & (delta.risk>=0) & (delta["2017-23"]>=0) & (delta["2024-26"]>=0)
    save(delta.reset_index(),"verdict")


def main(rebuild=False):
    from concurrent.futures import ProcessPoolExecutor
    OUT.mkdir(parents=True,exist_ok=True)
    CACHE.mkdir(parents=True,exist_ok=True)
    samples,counts,bench = [],[],[]
    for source in pf.ACCOUNTS:
        acc,stats,funnel = prepare(source,rebuild)
        check_reference(acc,source[0])
        samples.extend(stats)
        counts.extend(funnel)
        pd.to_pickle(acc,CACHE/(source[0]+".pkl"))
        for seg,key,a,z in pf.SEGMENTS:
            if key==source[0]:
                bench.append(dict(segment=seg,**pf.seg_metrics(acc["bench"],acc["dates"],a,z)))
    save(pd.DataFrame(bench),"benchmark")
    save(pd.DataFrame(samples),"groups")
    save(pd.DataFrame(counts),"cyber_funnel")
    tasks = [(key,*setting) for key,*_ in pf.ACCOUNTS for setting in configs()]
    results,annual = [],[]
    with ProcessPoolExecutor(max_workers=4) as pool:
        for rows,yr in pool.map(simulate,tasks):
            results.extend(rows)
            annual.extend(yr)
    summarize(pd.DataFrame(results))
    save(pd.DataFrame(annual),"annual")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild",action="store_true",help="rebuild Round 8 candidate paths from price data")
    main(parser.parse_args().rebuild)
