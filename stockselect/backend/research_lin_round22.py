"""Round 22. See research/lin_round22/design.md before interpreting results."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import research_lin_round21 as prev

r = prev.r
OUT = prev.OUT.parent / "lin_round22"
CACHE = prev.CACHE.parent / "lin_round22"
FULL, PERIODS = prev.FULL, prev.PERIODS
ALL = "2012-26"
FN = ("F2", "F3", "F5", "F10")
RULES = ("Q", *FN, "V5", "V10", "Vrank", "HL", "HF", "HFL", "Layer", "LayerL", "D1", "R3")
DIAGNOSTICS = ("D1", "R3")
FEATURES = ("F3", "H24", "HF", "ext_pct", "amount20",
            "ret20", "ret60", "dd20", "dd60", "sd20", "sd60", "net20", "net60", "buy20", "buy60")


def save(df, stem):
    df.to_csv(OUT / (stem + ".csv"), index=False, encoding="utf-8-sig", float_format="%.9f")


def net_percent(f, v):
    valid = (np.isfinite(f) & np.isfinite(v) & (v > 0) & (np.abs(f) <= v)).all(axis=1)
    return np.divide(f.sum(axis=1)*100, v.sum(axis=1), out=np.full(len(f), np.nan), where=valid)


def streak(f):
    return np.where(np.isfinite(f).all(axis=1), (f > 0).all(axis=1), np.nan)


def timing(f, i, j, k):
    valid = (k >= 5) & (k + 5 <= i)
    out = np.full(len(i), "short", dtype=object)
    # Never inspect the post-switch block if the signal occurred too early.
    x = f[k[valid, None] + np.arange(-5, 5), j[valid, None]]
    ok = np.isfinite(x).all(axis=1)
    def buy3(a):
        return ((a[:, :-2] > 0) & (a[:, 1:-1] > 0) & (a[:, 2:] > 0)).any(axis=1)
    codes = buy3(x[:, :5]).astype(int) + 2*buy3(x[:, 5:]).astype(int)
    out[valid] = np.where(ok, np.array(["neither", "before", "after", "both"])[codes], "missing")
    return out


def features(t, dates, b, f):
    i, j = t.i.to_numpy(), b.c.columns.get_indexer(t.stock)
    assert dates.equals(b.index) and j.min() >= 0 and i.min() >= 61
    ix = (i[:, None] - np.arange(1, 61), j[:, None])
    flow, vol = f[ix], b.vol.to_numpy()[ix]
    for n in (2, 3, 5, 10):
        x = streak(flow[:, :n])
        if n == 3:
            np.testing.assert_equal(x, t.F3.to_numpy())
        t[f"F{n}"] = x
    t["D1"] = streak(flow[:, 1:4])
    t["ratio"] = net_percent(flow[:, :3], vol[:, :3])
    t["bad3"] = (np.abs(flow[:, :3]) > vol[:, :3]).any(axis=1)
    t["bucket"] = np.select([t.ratio.isna(), t.ratio >= 10, t.ratio >= 5],
                            ["missing", "high", "mid"], default="low")
    t["L"] = (t.ext <= .20).astype(float)
    t["HF"] = t.H24 * t.F3
    t["HL"] = t.H24 * t.L
    t["HFL"] = t.HF * t.L
    for k in (5, 10):
        t[f"V{k}"] = np.where(t.ratio.notna() & t.F3.notna(), t.F3 * (t.ratio >= k), np.nan)
    t["ext_pct"] = t.ext * 100
    t["amount20"] = b.amt.to_numpy()[ix][:, :20].mean(axis=1) / 1e6
    for n in (20, 60):
        a = flow[:, :n]
        t[f"net{n}"] = net_percent(a, vol[:, :n])
        t[f"buy{n}"] = np.where(np.isfinite(a).all(axis=1), 100*(a > 0).mean(axis=1), np.nan)
        c = b.c.to_numpy()[i[:, None] - np.arange(n+1, 0, -1), j[:, None]]
        c = np.where(c > 0, c, np.nan)
        t[f"ret{n}"] = (c[:, -1] / c[:, 0] - 1)*100
        t[f"dd{n}"] = (c / np.maximum.accumulate(c, axis=1) - 1).min(axis=1)*100
        t[f"sd{n}"] = (c[:, 1:]/c[:, :-1] - 1).std(axis=1, ddof=1)*100
    for day in (16, 11):
        switch = pd.DatetimeIndex(t.month) + pd.DateOffset(months=1, days=day-1)
        k = dates.searchsorted(switch)
        assert (k <= i).all()
        t[f"seq{day}"] = timing(f, i, j, k)
    return t


def prepare():
    for key, label, *_ in r.pf.ACCOUNTS:
        b, chips = r.pf.data.load(label)
        for mode in ("regular", "opening"):
            if mode == "opening" and key != FULL:
                continue
            dates, _, t, legs, _ = prev.load(key, "tech", mode)
            x = features(t, dates, b, chips["f_net"])
            for seg, acc, a, z in r.pf.SEGMENTS:
                if key != acc or seg == FULL:
                    continue
                lo, hi = dates.searchsorted(pd.to_datetime([a,z]))
                active = (x.i >= lo) & (x.i < hi)
                x.loc[active,"segment"] = seg
                x.loc[active,"net120"] = prev.fixed_window(legs, x.entry.to_numpy(), hi)[active]
                part = x[active]
                x.loc[active,"first120"] = prev.nonoverlap(part.stock.to_numpy(), part.entry.to_numpy())
            assert x.segment.notna().all()
            x.to_pickle(CACHE / f"{key}_{mode}.pkl")
            print(key, mode, len(x), flush=True)


def priority(t, rule, seed=0):
    if rule == "Q":
        return np.zeros(len(t))
    if rule == "R3":
        ranks = np.zeros(len(t))
        ids = r.placebo(t.i.to_numpy(), t.F3.eq(1).to_numpy(), seed)
        ranks[ids] = 1
        return ranks
    if rule == "Vrank":
        return (t.F3.eq(1).astype(float) + t.V5.eq(1) + t.V10.eq(1)).to_numpy()
    if rule in ("Layer", "LayerL"):
        return (t.F3.eq(1).astype(float) + t.HF.eq(1) + t.HFL.eq(1)*(rule == "LayerL")).to_numpy()
    return t[rule].eq(1).to_numpy(dtype=float)


def tasks():
    return [(key, mode, v) for mode in ("regular", "opening")
            for key, *_ in reversed(r.pf.ACCOUNTS) if mode == "regular" or key == FULL for v in RULES]


def simulate(task):
    key, mode, v = task
    dates, t0, t, paths, n = prev.load(key, "tech", mode)
    x = pd.read_pickle(CACHE / f"{key}_{mode}.pkl")
    assert t[["day","stock","r9_idx"]].equals(x[["day","stock","r9_idx"]])
    spans = [(seg, *dates.searchsorted(pd.to_datetime([a, z])), a, z)
             for seg, k, a, z in r.pf.SEGMENTS if k == key and (mode == "regular" or seg == FULL)]
    rid, gains, entry = t.r9_idx.to_numpy(), t.ret.to_numpy(), t.entry.to_numpy()
    rank = priority(x,v)
    rows = []
    for seed in range(r.N):
        if v == "R3":
            rank = priority(x, v, seed)
        t["prio"] = rank + np.random.default_rng(seed).random(n)[rid]
        eq, fills = r.pf.run_account(t, paths, len(dates), 10, np.random.default_rng(seed),
                                    "rank", ("E2",), t0=t0)
        ids = np.array([j for j, _, _ in fills], int)
        amounts = np.array([a for _, _, a in fills])
        assert abs(eq[-1] - 1 - amounts @ gains[ids]) < 1e-9
        for seg, lo, hi, a, z in spans:
            used = ids[(entry[ids] >= lo) & (entry[ids] < hi)]
            rows.append(dict(mode=mode, variant=v, seed=seed, segment=seg, entries=len(used),
                             **r.pf.seg_metrics(eq, dates, a, z)))
    pd.DataFrame(rows).to_pickle(CACHE / ("sim_" + "_".join(task) + ".pkl"))
    print(*task, flush=True)


def simulate_all(workers=6):
    with ProcessPoolExecutor(workers) as pool:
        list(pool.map(simulate, tasks()))


def episodes():
    data = pd.concat([pd.read_pickle(CACHE / f"{k}_regular.pkl") for k,*_ in r.pf.ACCOUNTS],
                     ignore_index=True)
    data["first120"] = data.first120.astype(bool)
    old = pd.read_csv(prev.OUT / "episodes.csv", dtype={"stock":str},parse_dates=["day"])
    old = old[old.pool=="tech"].reset_index(drop=True)
    for col in ("stock","day","first120"):
        np.testing.assert_array_equal(data[col], old[col])
    np.testing.assert_allclose(data.net120, old.net120, atol=1e-8,rtol=0)
    return data


def summarize_hits(df):
    y = df.net120
    z = df[df.first120].net120
    return dict(n=len(y), stocks=df.stock.nunique(), n50=int((y>=.5).sum()), n100=int((y>=1).sum()),
                hit50=100*(y>=.5).mean(), hit100=100*(y>=1).mean(), mean=100*y.mean(),
                clean_n=len(z), clean50=100*(z>=.5).mean(), clean100=100*(z>=1).mean())


def grouped_events(x):
    rows = []
    for seg in (*PERIODS, ALL):
        df = x if seg == ALL else x[x.segment==seg]
        df = df[df.net120.notna()]
        def add(name, group, subset):
            rows.append(dict(segment=seg, test=name, group=group, **summarize_hits(subset)))
        add("Q", "all", df)
        for rule in (*FN, "V5", "V10", "H24", "HL", "HF", "HFL", "D1"):
            for flag, name in [(1,"yes"), (0,"no")]:
                add(rule, name, df[df[rule]==flag])
        for name in ("low","mid","high","missing"):
            add("ratio", name, df[(df.F3==1)&(df.bucket==name)])
        for cond in ("H24", "HF"):
            for low, name in [(1,"low"),(0,"high")]:
                add(cond+"_ext", name, df[(df[cond]==1)&(df.L==low)])
        # Disjoint streak lengths require a fully observed 10-day window.
        for name, lo, hi in [("0-1",None,"F2"),("2","F2","F3"),("3-4","F3","F5"),
                             ("5-9","F5","F10"),("10+","F10",None)]:
            ok = df.F10.notna()
            if lo:
                ok &= df[lo].eq(1)
            if hi:
                ok &= df[hi].eq(0)
            add("length",name,df[ok])
        high = df[df.H24==1]
        valid = ["neither","before","after","both"]
        common = high[high.seq16.isin(valid)&high.seq11.isin(valid)]
        for field, subset in [("seq16",high), ("seq16_common",common), ("seq11_common",common)]:
            for name in valid + (["short","missing"] if field == "seq16" else []):
                add(field,name,subset[subset[field[:5]]==name])
    return pd.DataFrame(rows)


def matching(df, feature):
    x = df.loc[df[feature].notna(), ["day",feature,"net120"]].copy()
    x["winner"] = (x.net120>=1).astype(int)
    groups = x.groupby(["day","winner"])[feature]
    means = groups.mean().unstack().reindex(columns=[0,1]).dropna()
    sizes = groups.size().unstack().reindex(means.index)
    diff = means[1]-means[0]
    return dict(days=len(diff), winners=int(sizes[1].sum()), others=int(sizes[0].sum()),
                case=means[1].mean(), control=means[0].mean(), delta=diff.mean()), diff


def interval(diff):
    # Resample entire calendar years, preserving the number of paired dates within each.
    groups = diff.groupby(diff.index.year).agg(["sum","count"])
    if len(groups) < 2:
        return np.nan,np.nan
    take = np.random.default_rng(20261222).integers(0,len(groups),size=(5000,len(groups)))
    draws = groups["sum"].to_numpy()[take].sum(axis=1) / groups["count"].to_numpy()[take].sum(axis=1)
    return np.quantile(draws,[.025,.975])


def profiles(df):
    x = df[df.net120.notna()].copy()
    for f in ("F3","H24","HF"):
        x[f] *= 100
    rows = []
    for seg in (*PERIODS, ALL):
        part = x if seg==ALL else x[x.segment==seg]
        for f in FEATURES:
            full, diff = matching(part,f)
            clean, _ = matching(part[part.first120],f)
            lo, hi = interval(diff)
            rows.append(dict(segment=seg, feature=f, **full, p025=lo,p975=hi,
                             clean_days=clean["days"], clean_delta=clean["delta"]))
    return pd.DataFrame(rows)


def event_reports():
    x = episodes()
    cols = ["segment","day","stock","month","net120","first120",*FEATURES,"F2","F5","F10",
            "D1","V5","V10","ratio","bucket","bad3","L","HL","HFL","seq16","seq11"]
    save(x[cols], "episodes")
    hit = grouped_events(x)
    save(hit, "events")
    profile = profiles(x)
    save(profile,"matched")
    # Sensitivity of the turnover comparison to extreme observations.
    w = x[x.net120.notna()].copy()
    w["winner"] = w.net120 >= 1
    groups = w.groupby(["day","winner"]).amount20
    checks = []
    for name, series in (("mean", groups.mean()), ("median", groups.median())):
        tab = series.unstack().dropna()
        checks.append(dict(method=name, days=len(tab), case=tab[True].mean(),
                           control=tab[False].mean(), lower_days=int((tab[True]<tab[False]).sum())))
    save(pd.DataFrame(checks),"amount_check")
    print(hit[(hit.segment==ALL)&(hit.group!="no")].round(2).to_string(index=False))
    print(profile[profile.segment==ALL].round(2).to_string(index=False))


def verify(data):
    ref = pd.read_csv(prev.OUT / "seeds.csv")
    idx = ["mode","variant","segment","seed"]
    cols = ["cagr","mdd","sharpe","entries","total"]
    a = data[data.variant.isin(["Q","F3"])]
    b = ref[(ref.pool=="tech") & ref.variant.isin(["Q","F3"])]
    pd.testing.assert_frame_equal(a.set_index(idx)[cols].sort_index(), b.set_index(idx)[cols].sort_index(),
                                  check_exact=False, atol=1e-7,rtol=0)
    hf = pd.read_csv(prev.OUT / "exploratory_accounts.csv")
    cols = ["cagr","mdd","sharpe","entries"]
    a = data[data.variant=="HF"].groupby(["mode","segment"])[cols].median()
    b = hf[(hf.variant=="both_first") & (hf.ref=="Q")].set_index(["mode","segment"])[cols]
    np.testing.assert_allclose(a,b.loc[a.index],atol=1e-7,rtol=0)


def compare(data):
    rows = []
    for (mode, seg), frame in data.groupby(["mode","segment"]):
        grouped = {v:a.set_index("seed").sort_index() for v,a in frame.groupby("variant")}
        for v in RULES:
            x = grouped[v]
            assert x.index.tolist()==list(range(r.N))
            item = dict(mode=mode, segment=seg, variant=v,
                        **x[["cagr","mdd","sharpe","entries"]].median().to_dict())
            for base in ("Q","F3","R3","HF","Layer"):
                b = grouped[base]
                d = x.cagr - b.cagr
                item.update({f"gain_{base}":d.median(), f"risk_{base}":(x.mdd-b.mdd).median(),
                             f"beat_{base}":(d>0).mean()*100})
                if base == "F3":
                    item.update(p05=d.quantile(.05),p95=d.quantile(.95))
            rows.append(item)
    return pd.DataFrame(rows)


def verdict(accounts):
    rows = []
    for v in RULES:
        if v in ("Q","F3",*DIAGNOSTICS):
            continue
        t = accounts[accounts.variant==v]
        a = t[t["mode"]=="regular"].set_index("segment")
        f = a.loc[FULL]
        checks = dict(gain=f.gain_F3>0, beat=f.beat_F3>=75, risk=f.risk_F3>=0,
                      periods=a.loc[list(PERIODS),"gain_F3"].ge(0).all(),
                      opening=t[t["mode"]=="opening"].gain_F3.item()>0)
        rows.append(dict(variant=v,passed=all(checks.values()),
                         failed="|".join(k for k,v in checks.items() if not v), **checks))
    return pd.DataFrame(rows)


def plateau(accounts):
    x = accounts[accounts.variant.isin(["F2","F3","F5"])]
    assert len(x)==15
    return bool(x[x.segment==FULL].gain_Q.gt(0).all() and x[x.segment!=FULL].gain_Q.ge(0).all())


def account_reports():
    data = pd.concat([pd.read_pickle(CACHE / ("sim_"+"_".join(task)+".pkl")) for task in tasks()],
                     ignore_index=True)
    verify(data)
    acc = compare(data)
    gates = verdict(acc)
    save(data,"seeds")
    save(acc,"accounts")
    # Retain raw machine precision for auditing sign changes on rounded zeroes.
    raw = acc[["mode","segment","variant","risk_F3"]].copy()
    raw["risk_F3"] = raw.risk_F3.map(repr)
    save(raw,"raw_risk")
    save(gates,"verdict")
    print("F2/F3/F5 plateau",plateau(acc))
    print(acc[(acc["mode"]=="regular")&(acc.segment==FULL)].round(2).to_string(index=False))
    print(acc.pivot(index="variant",columns=["mode","segment"],values="gain_Q").round(2))
    print(gates.to_string(index=False))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage",choices=["all","prepare","events","simulate","accounts"],default="all")
    parser.add_argument("--workers",type=int,default=6)
    args = parser.parse_args()
    CACHE.mkdir(exist_ok=True)
    for stage, fn in [("prepare",prepare),("events",event_reports),
                      ("simulate",lambda:simulate_all(args.workers)),("accounts",account_reports)]:
        if args.stage in ("all",stage):
            fn()
