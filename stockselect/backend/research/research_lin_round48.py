"""Round 48. Reorder within a hot industry, preserving its places in the queue.
See research/lin_round48/design.md. Offline snapshots of rounds 38 and 43 only.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import research_lin_round38 as titles
import research_lin_round43 as b
from research_lin_round47 import figures

OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round48"
GROUP = ["day", "sector", "layer"]
WAYS = ("base", "highs", "reverse", "rise", "amount")
N = 1000


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", encoding="utf-8-sig", index=False, float_format="%.8f")


def read(name, **kwargs):
    return pd.read_csv(OUT / f"{name}.csv", **kwargs)


def scores(close):
    """New 60-day closing highs over the latest 20 sessions, ties excluded."""
    prev = close.shift().rolling(60, min_periods=40).max()
    return close.gt(prev).astype(float).where(close.notna() & prev.notna()).rolling(20).sum()


def labels():
    # Do not allow the Dec 2021 archive correction to fall back on the next label.
    a = b.fetch.archive()
    known = (a.market != "value") | (a.month != "2021-12-01") | a.groupby("stock").cumcount().gt(0)
    return a[a.tech & known].set_index(["month", "stock"]).industry


def title_test(ind):
    shows, m, f = titles.setup()
    score = scores(pd.DataFrame(m.c)).to_numpy()
    sectors = ind.unstack().reindex(columns=m.ids)
    rows = []
    for k, sid, _ in titles.newly_named(shows):
        show = shows[k]
        i = m.days.searchsorted(show.day, side="right") - 1
        if sid not in m.ids or i < 0:
            continue
        j = m.ids.get_loc(sid)
        month = b.g.sales_month(m.days[i])
        if month not in sectors.index or not (f.ready[i, j] and f.hot[i, j]):
            continue
        sector = sectors.loc[month, sid]
        if pd.isna(sector) or not np.isfinite(score[i, j]):
            continue
        recent = {s for x in shows[k-titles.GAP:k+1] for s in x.stocks}
        other = (sectors.loc[month].eq(sector).to_numpy() & f.ready[i] & f.hot[i]
                 & ~m.ids.isin(recent) & np.isfinite(score[i]))
        if other.sum() < 2:
            continue
        v, peers = score[i, j], score[i, other]
        rows.append(dict(day=show.day, video=show.video, stock=sid, name=m.name.iloc[j], sector=sector,
                         highs=v, peers=len(peers), peer_mean=peers.mean(),
                         win=100*((peers < v).mean() + .5*(peers == v).mean()),
                         first=100*(v >= peers.max())/(1+(peers == v).sum()), random=100/(len(peers)+1)))
    return pd.DataFrame(rows)


def signal_table(m, ind):
    """Thursday universe, including signals that will be unfillable on Friday."""
    bars = m.b
    x = b.r.signals(bars, m.tw, m.t0)
    i, j = x.i.to_numpy(), x.j.to_numpy()
    x = x[m.member[i, j] & (m.y[i, j] > 0) & (m.y3[i, j] >= 20)].reset_index(drop=True)
    i, j = x.i.to_numpy(), x.j.to_numpy()
    o, _, low, enter, _ = m.arrays
    ratio = (bars.vol / bars.vol.shift().rolling(20).mean()).to_numpy()
    x["q"] = b.r19.pre_quality(o, low, bars.c.to_numpy(), bars.vol.to_numpy(), ratio, m.tw.to_numpy(),
                             x, b.r19.attack_bars(bars, "all", x))["q_score"]
    bought = (m.flow[i[:, None]-np.arange(1, 4), j[:, None]] > 0).all(axis=1)
    x["tier"] = bought.astype(int) + (bought & m.high[i, j])
    core, seeds = b.ai_list()
    x["core"], x["seeded"] = x.stock.isin(core), x.stock.isin(seeds).astype(int)
    x["day"] = m.days[i]
    months = {day:b.g.sales_month(day) for day in x.day.unique()}
    x["sector"] = ind.reindex(pd.MultiIndex.from_arrays([x.day.map(months), x.stock])).to_numpy()
    x["highs"] = scores(bars.c).to_numpy()[i, j]
    x["rise"] = bars.c.pct_change(20, fill_method=None).to_numpy()[i, j]
    x["amount"] = bars.amt.rolling(20).mean().to_numpy()[i, j]
    x["fillable"] = enter[i+1, j]
    return x


def select(x, rule, omit=()):
    mask = x.core if rule == "E2" else x.q >= 2
    t = x[mask & ~x.stock.isin(omit)].reset_index(drop=True)
    t["layer"] = t.seeded if rule == "E2" else t.tier
    t["size"] = t.groupby(["day","sector"]).stock.transform("size")
    return t


def eligible(t):
    return t["size"].ge(3) & t.highs.notna() & t.sector.notna()


def reorder(t, original, way):
    """Each row trades only the existing random numbers of this group."""
    if way == "base":
        return original
    score = t["highs" if way == "reverse" else way].to_numpy()
    direction = 1 if way == "reverse" else -1
    adjusted = original.copy()
    ok = eligible(t) & np.isfinite(score)
    for places in t[ok].groupby(GROUP, sort=False).groups.values():
        idx = np.asarray(places)
        if len(idx) < 2 or np.ptp(score[idx]) == 0:
            continue
        before = original[:, idx]
        keys = np.broadcast_to(direction*score[idx], before.shape)
        order = np.lexsort((-before, keys), axis=1)
        new = np.empty_like(before)
        np.put_along_axis(new, order, np.sort(before, axis=1)[:, ::-1], axis=1)
        adjusted[:, idx] = new
    return adjusted


def events(t):
    rows = []
    for (day, sector, layer), g in t[eligible(t) & t.fillable].groupby(GROUP):
        top = g.highs.eq(g.highs.max())
        if top.all():
            continue
        a, z = g[top], g[~top]
        rows.append(dict(day=day, sector=sector, layer=layer, size=len(g), best=int(a.highs.max()),
                         leaders=" ".join(a.stock), peers=" ".join(z.stock), lead=100*a.ret.mean(),
                         rest=100*z.ret.mean(), gap=100*(a.ret.mean()-z.ret.mean())))
    return pd.DataFrame(rows)


def interval(daily):
    quarters = daily.groupby(daily.index.to_period("Q")).agg(["sum", "size"])
    idx = np.random.default_rng(48).integers(len(quarters), size=(10000, len(quarters)))
    samples = quarters["sum"].to_numpy()[idx].sum(axis=1) / quarters["size"].to_numpy()[idx].sum(axis=1)
    return np.quantile(samples, [.025, .975])


def comparison(group, key):
    for segment, a, z in b.spans_of(key):
        x = group[group.day.between(a, z, inclusive="left")]
        d = x.groupby("day")[["lead","rest","gap"]].mean()
        lo, hi = interval(d.gap)
        yield dict(segment=segment, groups=len(x), days=len(d), lead=d.lead.mean(), rest=d.rest.mean(),
                   gap=d.gap.mean(), better=100*d.gap.gt(0).mean(), low=lo, high=hi)


def paired(base, test):
    diff = test[["cagr","mdd","entries"]] - base[["cagr","mdd","entries"]]
    return test.assign(gain=diff.cagr, risk=diff.mdd, extra=diff.entries)


def summarize(x):
    return x.groupby(["rule", "setting", "way", "segment"], sort=False).agg(
        orders=("seed","size"), cagr=("cagr","median"), mdd=("mdd","median"),
        gain=("gain","median"), risk=("risk","median"), better=("gain",lambda y:100*(y>1e-9).mean()),
        low=("gain",lambda y:y.quantile(.025)), high=("gain",lambda y:y.quantile(.975)),
        entries=("entries","median"), switched=("switched","median"),
        unchanged=("switched",lambda y:100*(y==0).mean())).reset_index()


def verdict(accounts, single):
    z = accounts[accounts.rule=="Q"].set_index(["setting","way","segment"]).sort_index()
    lead = z.loc[("main","highs",b.FULL)]
    reverse = z.loc[("main","reverse",b.FULL),"gain"]
    ex = z.loc[("exclude5","highs",b.FULL),"gain"]
    periods = z.loc[("main","highs")].loc[list(b.PERIODS)]
    low = single[(single.rule=="Q") & (single.segment==b.FULL)].low.item()
    tests = [("single",low,low>0), ("orders",lead.better,lead.better>=75 and reverse<0),
             ("periods",periods.gain.min(),periods.gain.min()>0),
             ("risk",periods.risk.min(),periods.risk.min()>=-1), ("exclude5",ex,ex>0)]
    return pd.DataFrame(tests, columns=["gate","value","passed"])


def run(key, ind):
    m = b.market(key, b.STEPS[-1])
    old = pd.read_pickle(b.CACHE/f"done_{key}_revenue.pkl")
    trades = b.candidates(m)
    x = signal_table(m, ind)
    omitted = pd.read_csv(b.r21.OUT/"excluded.csv",dtype={"stock":str}).stock.tolist()
    results, groups, single, signals, checks = [], [], [], [], []
    for rule in ("Q", "E2"):
        full, legs = b.trades(m, *trades, rule)
        for setting, drops in (("main", []), ("exclude5", omitted)):
            t = select(x, rule, drops)
            use = np.flatnonzero(~full.stock.isin(drops))
            s = full.iloc[use].reset_index(drop=True)
            paths = [legs[n] for n in use]
            ok = t.fillable.to_numpy()
            for col in ("stock", "day", "layer", "i", "j"):
                np.testing.assert_array_equal(t.loc[ok,col].to_numpy(), s[col].to_numpy())
            t.loc[ok,"ret"] = s.ret.to_numpy()
            if not drops:
                group = events(t)
                groups.append(group.assign(rule=rule))
                single.append(pd.DataFrame(comparison(group,key)).assign(rule=rule))
                signals.append(t.assign(rule=rule))
            original = b.luck(t, N)
            for way in (WAYS[:2] if drops else WAYS):
                priorities = 2*s.layer.to_numpy()+reorder(t, original, way)[:,ok]
                eq, fills, *_ = b.book(s, paths, priorities, m.t0, len(m.days), 10, np.ones(len(s), bool))
                if way == "base":
                    baseline_fills = fills
                y = figures(m, eq)
                for seg, a, z in b.spans_of(key):
                    first, last = m.days.searchsorted(pd.to_datetime([a,z]))
                    span = s.entry.between(first,last-1).to_numpy()
                    y.loc[seg,"entries"] = fills[:,span].sum(axis=1)
                    y.loc[seg,"switched"] = (fills[:,span] != baseline_fills[:,span]).sum(axis=1)
                if way == "base":
                    base = y
                    previous = old["rows"]
                    prev = previous[(previous.rule==rule)&(previous.setting==setting)].set_index(["segment","seed"])
                    if len(prev):
                        cols = ["cagr","mdd","entries"]
                        match = y.loc[prev.index,cols]
                        np.testing.assert_allclose(match, prev[cols], rtol=0, atol=1e-9)
                        checks.append(dict(account=key,rule=rule,setting=setting,rows=len(prev),
                                           error=(match-prev[cols]).abs().to_numpy().max()))
                results.append(paired(base,y).reset_index().assign(rule=rule,setting=setting,way=way))
                print(key,rule,setting,way,flush=True)
    return [pd.concat(l,ignore_index=True) for l in (results,groups,single,signals)] + [pd.DataFrame(checks)]


def main():
    ind = labels()
    save(title_test(ind), "titles")
    data = [run(k, ind) for k in b.LABEL]
    orders, group, single, signals, checks = [pd.concat(d,ignore_index=True) for d in zip(*data)]
    s = summarize(orders)
    save(signals[["rule","day","stock","sector","layer","size","highs","rise","amount","fillable","ret"]],"signals")
    save(group,"groups")
    save(single,"single")
    save(checks,"reproduced")
    save(s,"accounts")
    save(orders[orders.way=="highs"],"paired")
    v = verdict(s,single)
    save(v,"verdict")
    print(s[s.segment==b.FULL].round(3).to_string(index=False))
    print(single.round(3).to_string(index=False),v,sep="\n")


if __name__ == "__main__":
    main()
