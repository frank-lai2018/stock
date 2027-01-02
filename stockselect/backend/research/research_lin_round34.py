"""Round 34. Frozen E1 events and paired account paths, see research/lin_round34/design.md."""
from pathlib import Path
import numpy as np
import pandas as pd
import research_lin_round11 as r11
from research_lin_round29_sim import book
from research_lin_round33 import PERIODS, EPS, f

OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round34"
P = ["2012-16","2017-23","2024-26"]
FULL = "2017-26"
POOLS = ["down", "red", "higher"]
TESTS = ["red", "body", "higher", "diverge", "today"]
VARIANTS = ["E2", "up"] + [p+s for p in POOLS for s in ("", "_wait")]
N = 200


def save(df, name):
    df.to_csv(OUT / (name+".csv"), index=False, encoding="utf-8-sig", float_format="%.9f")


def read(name):
    return pd.read_csv(OUT / (name+".csv"), dtype={"stock":str, "peer":str})


def wait_signal(low, close, i, floor, neck):
    for k in range(i+1, min(len(close), i+21)):
        if not np.isfinite(low[k]) or not np.isfinite(close[k]):
            return "missing", -1
        if low[k] < floor:
            return "broken", -1
        if close[k] > neck:
            return "break", k
    return ("timeout" if i+20 < len(close) else "short"), -1


def net_at(arrays, close, i, j, end):
    if i < 0:
        return 0., False
    res = f.forward_outcome(tuple(a[:end] for a in arrays), close[:end], i, j)
    if res["status"] in ("pending", "untradable"):
        return 0., False
    return res.get("net", res.get("mark")), True


def flags(eq, e, b):
    lows = eq.shift().rolling(60).min()
    new_low = (eq < lows).to_numpy()
    i, j, p1, p2 = (e[k].to_numpy() for k in ["i","j","p1","p2"])
    raised = (e.L2 > e.L1).to_numpy()
    c = b.c.to_numpy()
    e["down"] = eq.diff().to_numpy()[i] < 0
    e["up"] = eq.diff().to_numpy()[i] > 0
    e["red"] = e.down & (c[i,j] > c[i-1,j])
    e["body"] = e.down & (c[i,j] > b.o.to_numpy()[i,j])
    e["raised"] = raised
    e["low_p2"] = new_low[p2]
    e["higher"] = raised & new_low[p2]
    e["diverge"] = raised & (eq.to_numpy()[p2] < eq.to_numpy()[p1])
    e["today"] = raised & new_low[i]
    return e


def events(label, b, s):
    periods = PERIODS[label]
    mt = f.rg.market_regime_table(b, {}, pd.Series(0., index=b.index))
    e = f.n.detect(b, s["y"], s["y3"], periods[0][1], periods[-1][2])
    e = e[(e.kind == "trend") & (mt.mkt_dd.to_numpy()[e.i] <= f.PULLBACK)].copy()
    e = flags(mt.eq_idx, e, b)
    hist = pd.read_csv(OUT.parent/"lin_round33"/"history.csv", dtype={"stock":str}, parse_dates=["day"])
    ref = hist[hist.period.isin([p[0] for p in periods])]
    e = e.merge(ref[["day","i","stock","period","action","signal","delta","peer"]], on=["day","i","stock"],
                validate="1:1", how="outer", indicator=True)
    assert e._merge.eq("both").all() and (e.up == e.action.eq("buy")).all()
    limits = {p:b.index.searchsorted(pd.Timestamp(z)) for p,a,z in periods}
    arrays = f.g.market_arrays(b)
    low, c, close = b.l.to_numpy(), b.c.to_numpy(), b.c.ffill().to_numpy()
    rows = []
    for r in e.itertuples():
        i, j, end = r.i, r.j, limits[r.period]
        status, k = wait_signal(low[:,j], c[:,j], i, r.L2, r.neck)
        row = dict(left=b.index[r.p1], right=b.index[r.p2], wait_status=status,
                   trigger_i=k, trigger_day=b.index[k] if k >= 0 else pd.NaT)
        if i+61 < end:
            t = f.forward_outcome(tuple(a[:end] for a in arrays), close[:end], i, j)
            np.testing.assert_allclose(r.signal, t.get("net",np.nan), atol=1e-8, rtol=0)
        if i+81 < end:
            now, filled = net_at(arrays,close,i,j,i+82)
            later, bought = net_at(arrays,close,k,j,i+82)
            row.update(immediate=now, entered=filled, waited=later, bought=bought, gain=later-now)
        if i+120 < end and arrays[3][i+1,j]:
            net = 100*(close[i+120,j]*.999/(arrays[0][i+1,j]*1.001)-1-.006)
            row.update(net120=net, swing=100*int(net>=50))
        rows.append(row)
    cols = ["period","day","stock","i","j","L1","L2","neck","up","down","raised","low_p2",
            *TESTS,"signal","peer","delta"]
    return pd.concat([e[cols].reset_index(drop=True),pd.DataFrame(rows)],axis=1)


def candidates(e):
    frames = []
    for variant in VARIANTS[1:]:
        pool = variant.split("_")[0]
        col = "trigger_i" if variant.endswith("_wait") else "i"
        x = e.loc[e[pool] & (e[col]>=0),[col,"j"]].copy()
        x.columns = ["i","j"]
        frames.append(x.assign(variant=variant))
    return pd.concat(frames).drop_duplicates().reset_index(drop=True)


def accounts(key, b, e, omit_years=False):
    bundle = pd.read_pickle(r11.CACHE/(key+".pkl"))
    assert b.index.equals(bundle["dates"])
    core, paths = r11.get_variant_data(bundle, "T_trail15")
    np.testing.assert_array_equal(b.c.columns[core.j],core.stock)
    selections = candidates(e)
    c = selections[["i","j"]].drop_duplicates().sort_values(["i","j"])
    aux, legs = r11.pf.trade_paths(c.assign(engine="E1",prio=0),f.g.market_arrays(b),b.c.ffill().to_numpy())
    t = pd.concat([core,aux],ignore_index=True)
    aux_key = pd.MultiIndex.from_frame(aux[["i","j"]])
    ranks = np.stack([np.random.default_rng(q).random(bundle["len_c9"])[core.r9_idx.to_numpy()] for q in range(N)])
    first = 2 + core.prio.to_numpy() + ranks
    second = np.stack([np.random.default_rng([34,q]).random(len(aux)) for q in range(N)])
    scores = np.hstack([first, second])
    result = []
    variants = VARIANTS
    if omit_years:
        years = sorted(b.index[selections.loc[selections.variant=="higher_wait","i"]].year.unique())
        variants = ["E2", "higher_wait"] + ["omit_"+str(y) for y in years]
    for variant in variants:
        omit = variant.startswith("omit_")
        selected = selections[selections.variant==("higher_wait" if omit else variant)]
        if omit:
            selected = selected[b.index[selected.i].year != int(variant[-4:])]
        keep = np.r_[np.ones(len(core),bool),aux_key.isin(pd.MultiIndex.from_frame(selected[["i","j"]]))]
        eq, fills, *_ = book(t,paths+legs,scores,bundle["t0"],len(b),10,keep)
        if variant == "E2":
            baseline = fills[:,:len(core)]
        for seg, acc, a,z in r11.pf.SEGMENTS:
            if acc != key:
                continue
            lo,hi = b.index.searchsorted([pd.Timestamp(a),pd.Timestamp(z)])
            active = core.entry.between(lo,hi-1).to_numpy()
            taken = fills[:,:len(core)]
            extra = fills[:,len(core):] & aux.entry.between(lo,hi-1).to_numpy()
            values = pd.DataFrame([r11.pf.seg_metrics(row,b.index,a,z) for row in eq])
            result.append(values.assign(segment=seg, variant=variant, seed=np.arange(N),
                                        e1=extra.sum(axis=1), e2=taken[:,active].sum(axis=1),
                                        displaced=(baseline & ~taken & active).sum(axis=1)))
    return pd.concat(result,ignore_index=True)


def check_base(data):
    ref = pd.read_csv(r11.OUT/"paired.csv")
    keys = ["segment","seed"]
    a = ref[ref.variant=="T_trail15"].set_index(keys).sort_index()
    b = data[data.variant=="E2"].set_index(keys).sort_index()
    assert a.index.equals(b.index) and len(b)==4*N
    for col in ["total","cagr","mdd","vol","sharpe"]:
        np.testing.assert_allclose(a[col],b[col],rtol=0,atol=1e-7)
    np.testing.assert_array_equal(a.trades,b.e2)
    print("Round 11 matched:",len(a),flush=True)


def run():
    OUT.mkdir(exist_ok=True)
    rows, seeds = [], []
    for key,label,*_ in r11.pf.ACCOUNTS:
        b,s = f.data.load(label)
        e = events(label,b,s)
        print(label,len(e),flush=True)
        rows.append(e)
        seeds.append(accounts(key,b,e))
    data = pd.concat(seeds,ignore_index=True)
    check_base(data)
    save(pd.concat(rows,ignore_index=True),"events")
    save(data,"seeds")


if __name__ == "__main__":
    run()
