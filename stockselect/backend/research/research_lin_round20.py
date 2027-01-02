"""Round 20. Run from backend with the frozen lin_v2 and rounds 10/12 caches."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_round19 as prev

pf, g, r12 = prev.pf, prev.g, prev.r12
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round20"
CACHE = prev.CACHE.parent / "lin_round20"
SEGS = prev.SEGS
FULL = prev.FULL
N = 200
POOLS = ("tech", "market")
RULES = ("B", "Q", "P", "QP", "N", "NQ", "R", "M", "MP", "OB", "OQ", "OQP")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.9f")


def margin_flags(m, i, j):
    assert np.min(i) >= 21
    old, new = m[i - 21, j], m[i - 1, j]
    known = np.isfinite(old) & np.isfinite(new) & (old > 0) & (new >= 0)
    return known, known & (new < old)


def open_masks(o, last):
    valid = np.isfinite(o) & (o > 0) & np.isfinite(last) & (last > 0)
    return valid & (o < 1.09 * last), valid & (o > .91 * last)


def signals(b, tw, t0, closed="blank"):
    """closed 見 research_lin_growth.past_weeks_high：回測維持 blank，每晚追蹤與網頁用 skip。"""
    high = g.past_weeks_high(b.h, closed=closed)
    ma = b.c.rolling(50).mean()
    ok = (b.c > ma) & (b.amt.rolling(20).mean() >= 20e6)
    above = tw > tw.rolling(60, min_periods=40).mean()
    rows = []
    for i in np.flatnonzero(above & (b.index.weekday == 3)):
        if i < t0 or i + 1 >= len(b):
            continue
        d = b.index[i]
        opening = b.o.loc[d - pd.Timedelta(days=3):d].bfill().iloc[0]
        top = high.loc[d + pd.Timedelta(days=3)]
        mask = ok.iloc[i] & (b.c.iloc[i] > top) & (b.c.iloc[i] > opening)
        rows.extend((i, j) for j in np.flatnonzero(mask))
    x = pd.DataFrame(rows, columns=["i", "j"]).astype(int)      # 一檔都沒有時也要是整數欄
    x["stock"] = b.c.columns[x.j]
    x["ext"] = b.c.to_numpy()[x.i, x.j] / ma.to_numpy()[x.i, x.j] - 1
    return x


def prepare(source):
    key, label, *_ = source
    folder = g.DATA / "early" if label == "old" else g.DATA
    ref = pd.read_pickle(r12.CACHE / f"{key}.pkl")
    dates, t0 = ref["dates"], ref["t0"]
    raw = g.read_csv(folder, "bars", ["trade_date"])
    raw.columns = ["day", "stock", "o", "h", "l", "c", "amt", "vol"]
    b = raw.pivot(index="day", columns="stock").sort_index()
    del raw
    assert b.index.equals(dates)
    tech, chips = pf.data.load(label)
    ids = tech.c.columns
    assert tech.index.equals(dates)
    np.testing.assert_allclose(b.c[ids], tech.c, rtol=0, atol=0)
    del tech
    tw = pd.read_csv(prev.r17.r16.OUT / "twse.csv", parse_dates=["date"]).set_index("date").price
    tw = tw.reindex(dates).ffill()
    x = signals(b, tw, t0)
    i, j = x.i.to_numpy(), x.j.to_numpy()
    idx = ids.get_indexer(x.stock)
    inside = idx >= 0
    x["tech"] = inside
    x["known"], x["down"] = False, False
    known, down = margin_flags(chips["m_bal"], i[inside], idx[inside])
    x.loc[inside, "known"], x.loc[inside, "down"] = known, down
    gr = g.growth_table(g.read_csv(folder, "sales", ["revenue_month", "available_date"]))
    months = [g.sales_month(d) for d in dates]
    y, y3 = [a.reindex(index=months, columns=b.c.columns).to_numpy()[i, j] for a in gr]
    x["revenue"] = (y > 0) & (y3 >= 20)
    x["sales_known"] = np.isfinite(y) & np.isfinite(y3)
    close = b.c.ffill()
    arrays = g.market_arrays(b)
    o, h, low, enter, _ = arrays
    op, sale = open_masks(o, close.shift().to_numpy())
    x["regular"], x["opening"] = enter[i + 1, j], op[i + 1, j]
    ratio = (b.vol / b.vol.shift().rolling(20).mean()).to_numpy()
    quality = prev.pre_quality(o, low, b.c.to_numpy(), b.vol.to_numpy(), ratio, tw.to_numpy(),
                               x, prev.attack_bars(b, "all", x))
    x["q"] = quality["q_score"]
    bear = pd.read_pickle(r12.r10.CACHE / f"{key}.pkl")["flags"]["X_dual60"]
    if isinstance(bear.index, pd.DatetimeIndex):
        assert bear.index.equals(dates)
    coverage = []
    for pool in POOLS:
        u = x[x.tech] if pool == "tech" else x
        u = u[u.regular | (u.opening & u.revenue)].copy()
        u["first"] = u.regular & u.revenue
        u = u.sort_values(["first", "i", "j"], ascending=[False, True, True])
        u["rid"] = np.arange(len(u))
        u = u.sort_values(["i", "j"])
        for kind, mask, bars in [("regular", u.regular, arrays),
                                 ("opening", u.opening & u.revenue, (o, h, low, op, sale))]:
            sub = u[mask].reset_index(drop=True)
            base = r12.as_base(sub, dates, {})
            base["r9_idx"] = sub.rid
            table, paths = prev.r11.build_paths(base, bars, close.to_numpy(), bear_exit=bear.to_numpy(),
                                                horizon=None, gain=None, loss=.20, trail=.15)
            table = table.join(sub[["ext", "q", "revenue", "known", "down", "tech"]])
            qualifying = table[table.revenue]
            if pool == "tech" and kind == "regular":
                old = ref["pools"]["all"]["T15"][0]
                for col in ["stock", "i", "r9_idx", "exit", "entry"]:
                    np.testing.assert_array_equal(old[col], qualifying[col])
                np.testing.assert_allclose(old.ret, qualifying.ret, rtol=0, atol=1e-12)
            pd.to_pickle((dates, t0, table, paths, len(u)), CACHE / f"{key}_{pool}_{kind}.pkl")
            for seg, account, a, z in pf.SEGMENTS:
                if key != account:
                    continue
                part = sub[(dates[sub.i] >= pd.Timestamp(a)) & (dates[sub.i] < pd.Timestamp(z))]
                rev = part[part.revenue]
                q = rev[rev.q >= 2]
                coverage.append(dict(pool=pool, segment=seg, mode=kind,
                                     universe=len(ids) if pool == "tech" else len(b.c.columns),
                                     candidates=len(part), missing_sales=(~part.sales_known).sum(),
                                     B=len(rev), Q=len(q), nontech_Q=(~q.tech).sum(), stocks_Q=q.stock.nunique(),
                                     known_Q=q.known.sum() if pool == "tech" else None,
                                     M=q.down.sum() if pool == "tech" else None))
            print(key, pool, kind, len(table), len(qualifying), flush=True)
    return coverage


def select(table, rule):
    rule = rule.removeprefix("O")
    keep = table.revenue.to_numpy().copy() if rule not in ("N", "NQ") else np.ones(len(table), bool)
    if rule in ("Q", "QP", "NQ", "M", "MP"):
        keep &= table.q.to_numpy() >= 2
    if rule == "M":
        keep &= table.down.to_numpy()
    rank = np.zeros(len(table))
    if rule in ("P", "QP"):
        rank = -100 * table.ext.to_numpy()
    if rule == "MP":
        rank = table.down.to_numpy(dtype=float)
    return np.flatnonzero(keep), rank


def placebo(days, quality, seed):
    """Keep an independent random subset of exactly the Q count on each day."""
    draw = np.random.default_rng([seed, 20261222]).random(len(days))
    order = np.lexsort((draw, days))
    counts = np.bincount(days)
    target = np.bincount(days[quality], minlength=len(counts))
    within = np.arange(len(days)) - np.repeat(counts.cumsum() - counts, counts)
    return np.sort(order[within < target[days[order]]])


def simulate(task):
    key, pool, rule = task
    kind = "opening" if rule.startswith("O") else "regular"
    dates, t0, t, paths, length = pd.read_pickle(CACHE / f"{key}_{pool}_{kind}.pkl")
    idx, rank = select(t, rule)
    chosen = t.iloc[idx].copy().reset_index(drop=True)
    legs = [paths[k] for k in idx]
    rid = chosen.r9_idx.to_numpy()
    spans = [(seg, *dates.searchsorted(pd.to_datetime([a, z])), a, z)
             for seg, k, a, z in pf.SEGMENTS if k == key]
    years = np.unique(dates[t0:].year)
    bounds = dates.searchsorted(pd.to_datetime([str(y) for y in [*years, years[-1] + 1]])) - 1
    results, annual = [], []
    for seed in range(N):
        chosen["prio"] = rank[idx] + np.random.default_rng(seed).random(length)[rid]
        if rule == "R":
            sel = placebo(chosen.i.to_numpy(), chosen.q.to_numpy() >= 2, seed)
            sub = chosen.iloc[sel].reset_index(drop=True)
            p = [legs[k] for k in sel]
        else:
            sub, p = chosen, legs
        eq, fills = pf.run_account(sub, p, len(dates), 10, np.random.default_rng(seed), "rank", ("E2",), t0=t0)
        ids = np.array([a for a, _, _ in fills], dtype=int)
        amounts = np.array([amt for _, _, amt in fills])
        assert abs(eq[-1] - 1 - amounts @ sub.ret.to_numpy()[ids]) < 1e-9
        entries = sub.entry.to_numpy()[ids]
        for seg, lo, hi, a, z in spans:
            used = (entries >= lo) & (entries < hi)
            results.append(dict(pool=pool, variant=rule, seed=seed, segment=seg, entries=int(used.sum()),
                                nontech=int((~sub.tech.to_numpy()[ids[used]]).sum()),
                                **pf.seg_metrics(eq, dates, a, z)))
        annual.append(100 * (eq[bounds[1:]] / eq[bounds[:-1]] - 1))
    rows = [dict(pool=pool, variant=rule, year=y, total=v)
            for y, v in zip(years, np.median(annual, axis=0))]
    pd.to_pickle((results, rows), CACHE / ("sim_" + "_".join(task) + ".pkl"))
    print(*task, flush=True)


def tasks():
    return [(k, pool, rule) for k, *_ in reversed(pf.ACCOUNTS) for pool in POOLS for rule in RULES
            if pool == "tech" or rule not in ("M", "MP")]


PAIRS = [("Q", "B"), ("Q", "R"), ("P", "B"), ("QP", "Q"), ("QP", "B"),
         ("B", "N"), ("Q", "NQ"), ("NQ", "N"), ("M", "Q"), ("MP", "Q"),
         ("OQ", "OB"), ("OQP", "OQ")]


def paired(data):
    out = []
    for (pool, seg), frame in data.groupby(["pool", "segment"]):
        by = {v: a.set_index("seed").sort_index() for v, a in frame.groupby("variant")}
        for v, base in PAIRS:
            if v not in by:
                continue
            a, b = by[v], by[base]
            assert a.index.equals(b.index) and a.index.is_unique and len(a) == N
            d = a.cagr - b.cagr
            out.append(dict(pool=pool, segment=seg, variant=v, base=base, gain=d.median(),
                            p05=d.quantile(.05), p95=d.quantile(.95), beat=100*(d > 0).mean(),
                            risk=(a.mdd - b.mdd).median(), sharpe=(a.sharpe - b.sharpe).median()))
    return pd.DataFrame(out)


def verdict(df):
    out = []
    for pool in POOLS:
        rows = df[df.pool == pool].set_index(["variant", "base", "segment"])
        for v, base in [("Q", "B"), ("QP", "Q"), ("M", "Q"), ("MP", "Q")]:
            if (v, base, FULL) not in rows.index:
                continue
            f = rows.loc[v, base, FULL]
            gates = dict(gain=f.gain > 0, beat=f.beat >= 75, risk=f.risk >= 0,
                         periods=all(rows.loc[(v, base, seg), "gain"] >= 0 for seg in prev.PERIODS))
            if v == "Q":
                gates.update(placebo=rows.loc[("Q", "R", FULL), "gain"] > 0,
                             opening=rows.loc[("OQ", "OB", FULL), "gain"] > 0)
            out.append(dict(pool=pool, variant=v, base=base, passed=all(gates.values()),
                            failed="|".join(k for k, ok in gates.items() if not ok), **gates))
    return pd.DataFrame(out)


def check(data):
    old = pd.read_csv(prev.OUT / "seeds.csv")
    for v, name in [("B", "base"), ("Q", "F_ctrl")]:
        a = data[(data.pool == "tech") & (data.variant == v)]
        b = old[(old.pool == "all") & (old.variant == name)]
        cols = ["cagr", "mdd", "sharpe", "entries"]
        np.testing.assert_allclose(a.sort_values(["segment", "seed"])[cols],
                                   b.sort_values(["segment", "seed"])[cols], rtol=0, atol=1e-7)
    old = pd.read_csv(OUT.parent / "lin_round14" / "accounts.csv")
    cols = ["cagr", "mdd", "sharpe"]
    a = data[(data.pool == "tech") & (data.variant == "P")].groupby("segment")[cols].median()
    b = old[old.variant == "all_P"].set_index("segment").loc[a.index, cols]
    np.testing.assert_allclose(a, b, rtol=0, atol=1e-6)


def summarize():
    records, years = [], []
    for task in tasks():
        a, b = pd.read_pickle(CACHE / ("sim_" + "_".join(task) + ".pkl"))
        records.extend(a)
        years.extend(b)
    data = pd.DataFrame(records)
    check(data)
    accounts = data.drop(columns="seed").groupby(["pool", "variant", "segment"], as_index=False).median()
    pairs = paired(data)
    gates = verdict(pairs)
    for df, name in [(data, "seeds"), (accounts, "accounts"), (pd.DataFrame(years), "annual"),
                     (pairs, "paired"), (gates, "verdict")]:
        save(df, name)
    for df in (accounts[accounts.segment == FULL], pairs[pairs.segment == FULL], gates):
        print(df.round(3).to_string(index=False))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stage", choices=["all", "prepare", "simulate", "summarize"], default="all")
    p.add_argument("--workers", type=int, default=6)
    args = p.parse_args()
    CACHE.mkdir(exist_ok=True)
    if args.stage in ("all", "prepare"):
        save(pd.DataFrame([row for src in pf.ACCOUNTS for row in prepare(src)]), "coverage")
    if args.stage in ("all", "simulate"):
        with ProcessPoolExecutor(args.workers) as executor:
            list(executor.map(simulate, tasks()))
    if args.stage in ("all", "summarize"):
        summarize()


if __name__ == "__main__":
    main()
