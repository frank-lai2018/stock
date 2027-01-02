"""Round 124. Is a breakout better when its price-earnings ratio is not high?
Question, rule and gates were fixed first in research/lin_round124/design.md before any return of this round was computed.
The comparison stock by stock is that of round 65, settings, weekdays and drawn numbers those of round 62; no database writes, and nothing official changes.

    python -X utf8 research_lin_round124_fetch.py                    # ratios from the database, read only
    python -X utf8 research_lin_round124.py prepare                  # ranks, and how often it happens; no returns are printed
    python -X utf8 research_lin_round124.py stocks
    python -X utf8 research_lin_round124.py accounts --workers 4
    python -X utf8 research_lin_round124.py summary"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import research_lin_round121 as r121                                             # first: it keeps numpy to one thread
import numpy as np
import pandas as pd

import research_lin_round65 as r65

r67, r64, r63, r62, r61, r60, r57, r52 = r121.r67, r121.r64, r121.r63, r121.r62, r121.r61, r121.r60, r121.r57, r121.r52
FULL, LABEL, SPANS, WHO, GROUPS = r121.FULL, r121.LABEL, r121.SPANS, r121.WHO, r63.GROUPS
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round124"
CACHE = r121.CACHE.parent / "lin_round124"
SEED, FAKES, AFTER, MAIN = 124, 1000, (5, 20, 40, 60), 40
HIGH, LOW, CUTS = 2 / 3, 1 / 3, (1 / 2, 2 / 3, 3 / 4)                                # "not high": below this part of the profitable stocks of the evening; the cheapest third; the cuts dealt to the settings
KINDS = dict(fair="本益比不高（不在最高的三分之一）", cheap="本益比最低的三分之一")
WAYS = dict(now="現行規則", fair="不買本益比高的", fair_random="隨便少買一樣多檔")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- how high a ratio is on its evening ----------

def ranks(per, pool):
    """Part of the profitable stocks of the pool of the evening that have a lower ratio; nan without a positive ratio. Days by stocks."""
    out = np.full(per.shape, np.nan)
    for d in range(len(per)):
        have = per[d] > 0
        base = np.sort(per[d, have & pool[d]])
        if len(base) >= 30:
            out[d, have] = (np.searchsorted(base, per[d, have], "left") + np.searchsorted(base, per[d, have], "right")) / 2 / len(base)
    return out


def prepared(who, key):
    m, per = r63.raw(who, key), pd.read_pickle(CACHE / "per.pkl")
    pool = (m.member & (m.b.amt.rolling(20).mean() >= 20e6) & m.b.c.notna()).to_numpy()
    p = per.reindex(index=m.days, columns=[str(s) for s in m.ids]).to_numpy(float)
    return m, np.nan_to_num(p, nan=-1.), pool


def prepare():
    rows = []
    for who in GROUPS:
        for key in LABEL:
            m, per, pool = prepared(who, key)
            rank = ranks(per, pool)
            np.savez_compressed(CACHE / f"rank_{who}_{key}.npz", ids=np.array(m.ids, str), rank=rank.astype(np.float32), per=per.astype(np.float32))
            z = r61.market("others" if who == "others" else "Q", key, r61.NOW, "daily")
            k, j = np.nonzero(z.above[z.t][:, None] & z.breakout & z.revenue)
            r, p = rank[z.t[k], j], per[z.t[k], j]
            x = pd.DataFrame(dict(k=k, j=j, day=z.days[z.t[k]], quarter=z.days[z.t[k]].to_period("Q").astype(str), per=p, rank=r, fair=np.where(np.isfinite(r), (r < HIGH).astype(float), np.nan), cheap=np.where(np.isfinite(r), (r < LOW).astype(float), np.nan),
                                  **{f"after_{h}": r52.afterwards(z, h)[k, j] for h in AFTER}))
            x.to_pickle(CACHE / f"cells_{who}_{key}.pkl")
            for y, g in x.groupby(x.day.dt.year):
                rows.append(dict(who=who, year=y, breakouts=len(g), known=int(g["rank"].notna().sum()), loss=int((g.per == 0).sum()), missing=int((g.per < 0).sum()), high=int((g["rank"] >= HIGH).sum()), low=int((g["rank"] < LOW).sum()), middle_ratio=float(g.per[g.per > 0].median())))
    save(pd.DataFrame(rows), "count")
    save(his(), "his")
    print(read("count").to_string())


def his():
    """How high the ratios of his published purchases were on the evening before."""
    slips = pd.read_csv(OUT.parent / "lin_round49" / "slips.csv", dtype=str, encoding="utf-8-sig")
    buys, rows = slips[slips.act.isin(["buy", "add"])].drop_duplicates(["day", "stock"]), []
    for who in GROUPS:
        days = r63.raw(who, FULL).days
        with np.load(CACHE / f"rank_{who}_{FULL}.npz") as f:
            ids, rank, per = {s: j for j, s in enumerate(f["ids"])}, f["rank"], f["per"]
        for r in buys.itertuples():
            i = days.searchsorted(pd.Timestamp(r.day)) - 1
            if r.stock in ids:
                rows.append(dict(day=r.day, stock=r.stock, name=r.name, act=r.act, who=who, per=float(per[i, ids[r.stock]]), rank=float(rank[i, ids[r.stock]])))
    return pd.DataFrame(rows)


# ---------- first part: stock by stock ----------

def stocks():
    rows, luck = [], []
    for w, who in enumerate(GROUPS):
        x = pd.concat([pd.read_pickle(CACHE / f"cells_{who}_{k}.pkl") for k in LABEL], ignore_index=True)
        for c, kind in enumerate(KINDS):
            for h in AFTER:
                for quarter, g in x.groupby("quarter"):
                    main = kind == "fair" and h == MAIN
                    got = r65.quarter_effect(g, kind, f"after_{h}", FAKES if main else 0, np.random.default_rng([SEED, 1, w, c, int(quarter[:4]), int(quarter[-1])]))
                    if got:
                        rows.append(dict(who=who, kind=kind, hold=h, quarter=quarter, yes=got["profit_n"], no=got["loss_n"], yes_mean=got["profit_mean"], no_mean=got["loss_mean"], value=got["value"]))
                        if main:
                            luck.append((who, got["fakes"]))
    q = pd.DataFrame(rows)
    save(q, "quarters")
    rows = []
    for (who, kind, h), g in q.groupby(["who", "kind", "hold"], sort=False):
        for p, v in [("全部", g), *g.groupby(r52.span_of(g.quarter))]:
            mean, low, high = r63.spread(v.value)
            rows.append(dict(who=who, kind=kind, hold=h, period=p, quarters=len(v), yes=int(v.yes.sum()), no=int(v.no.sum()), yes_mean=v.yes_mean.mean(), no_mean=v.no_mean.mean(), value=mean, low=low, high=high))
    s = pd.DataFrame(rows)
    save(s, "comparisons")
    x = s[(s.hold == MAIN) & (s.period == "全部") & (s.kind == "fair")].set_index("who")
    side, good = {w: r63.side(x.low[w], x.high[w], 1) for w in GROUPS}, {w: r63.spread(np.stack([v for k, v in luck if k == w]))[1] > 0 for w in GROUPS}
    save(pd.DataFrame([dict(claim="fair", **side, answer=r63.answer(*side.values()), **{f"{w}_luck": 100 * v.mean() for w, v in good.items()}, both_luck=100 * np.logical_and(*good.values()).mean())]), "judged")
    print(s[s.period == "全部"].round(2).to_string(), read("judged").to_string(), sep="\n")


# ---------- second part: not buying them ----------

def settings():
    """The 500 settings of round 62; where "high" starts is dealt to them evenly and at random."""
    z = r62.settings()
    return z.assign(cut=np.array(CUTS)[np.random.default_rng([SEED, 2]).permutation(np.arange(len(z)) % len(CUTS))])


def versions(z, rank, cut, n):
    """Today's market, the one without dear stocks, and the one without as many stocks at random."""
    on = r61.wanted(z)
    with np.errstate(invalid="ignore"):
        dear = on & (rank[z.t] >= cut)
    some = np.zeros(on.shape, bool)
    for d in np.flatnonzero(dear.any(axis=1)):
        u = np.random.default_rng([SEED, 3, int(n), z.days[z.t[d]].toordinal()]).random(on.shape[1])
        some[d, np.argsort(np.where(on[d], u, 2.), kind="stable")[:int(dear[d].sum())]] = True
    return dict(now=z, fair=r57.narrowed(z, ~dear), fair_random=r57.narrowed(z, ~some)), dict(wanted=int(on.sum()), out=int(dear.sum()))


def trial(case):
    who, key, rows = case
    with np.load(CACHE / f"rank_{'others' if who == 'others' else 'electronics'}_{key}.npz") as f:
        ids, rank = f["ids"], f["rank"].astype(float)
    out, grown, zs = [], {}, [r61.market(who, key, x, r61.DAYS[x["day"]]) for x in rows]
    assert (np.array(zs[0].ids, str) == ids).all()
    made = [versions(z, rank, x["cut"], x["n"]) for x, z in zip(rows, zs)]
    lots = r67.shared_lots(zs)
    for x, (ms, count) in zip(rows, made):
        for way, m, equity, bought in zip(ms, ms.values(), *r67.side_by_side(list(ms.values()), x, lots)):
            out.append(r52.measure(m, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index().assign(who=who, way=way, n=x["n"], account=key, **count))
            grown[way, x["n"]] = r52.quarters(m, equity)
    return pd.concat(out, ignore_index=True), who, key, pd.DataFrame(grown)


def accounts(workers, some=None, step=10):
    rows, done = sorted(settings().to_dict("records")[:some], key=lambda x: (x["day"], x["n"])), []
    save(settings()[["n", "day", "cut"]], "settings")
    cases = [(who, k, rows[a:a + step]) for k in list(LABEL)[::-1] for who in WHO for a in range(0, len(rows), step)]
    with ProcessPoolExecutor(workers) as pool:
        for r in pool.map(trial, cases, chunksize=1):
            done.append(r)
            if len(done) % 25 == 0:
                print(len(done), "of", len(cases), flush=True)
    d = pd.concat([r[0] for r in done], ignore_index=True)
    save(d, "results")
    x = d[d.way == "now"].merge(r64.stored_now(), on=["who", "n", "segment"], suffixes=("", "_old"))
    save(x.groupby("who").apply(lambda g: pd.Series(dict(runs=len(g), **{k: (g[k] - g[f"{k}_old"]).abs().max() for k in ("cagr", "mdd", "entries")})), include_groups=False).reset_index(), "same_as_before")
    for who in WHO:
        pd.concat([pd.concat([r[3] for r in done if r[1:3] == (who, k)], axis=1).sort_index(axis=1) for k in LABEL]).to_pickle(CACHE / f"quarters_{who}.pkl")


def yearly():
    out = []
    for who in WHO:
        g = pd.read_pickle(CACHE / f"quarters_{who}.pkl").T.groupby(level=0).mean().T
        out.append((100 * g.groupby(g.index.str[:4]).sum()).reindex(columns=list(WAYS)).rename_axis("year").reset_index().assign(who=who))
    return pd.concat(out, ignore_index=True)


def gates(d, y):
    """The six conditions of round 63 in both rule sets."""
    a, twin, rows = r63.against(d, "fair"), r63.against(d, "fair", "fair_random"), []
    middle, over = a.groupby(["who", "segment"])[["cagr", "mdd"]].median(), twin.groupby(["who", "segment"]).cagr.median()
    for who in ("Q", "E2"):
        x, g = a[(a.who == who) & (a.segment == FULL)].cagr, y[y.who == who]
        values = (("大多數數字都賺更多", 100 * float((x > r61.EPS).mean()), lambda v: v >= r61.SHARE), ("三個時期都沒有少賺", min(middle.cagr[who, s] for s in SPANS), lambda v: v >= -r61.EPS),
                  ("回檔沒有變深", min(middle.mdd[who, s] for s in SPANS), lambda v: v >= -r61.DEEPER - r61.EPS), ("不是碰巧", 100 * r61.flipped(g.fair - g.now), lambda v: v < 100 * r61.SURE),
                  ("換一群股票也有用", min(middle.cagr["others", s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS), ("贏過隨便挑", min(over[who, s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS))
        rows += [dict(who=who, gate=gate, value=v, passed=bool(ok(v))) for gate, v, ok in values]
    return pd.DataFrame(rows)


def middles(d):
    out = []
    for way, base in (("fair", "now"), ("fair_random", "now"), ("fair", "fair_random")):
        g = r63.against(d, way, base).groupby(["who", "segment"], sort=False)
        out.append(g[["cagr", "mdd", "entries"]].median().assign(better=100 * g.cagr.apply(lambda v: (v > r61.EPS).mean())).reset_index().assign(way=way, base=base))
    return pd.concat(out, ignore_index=True)


def summary():
    d, etf, y = read("results"), r60.benchmark(), yearly()
    save(y, "years")
    save(gates(d, y), "gates")
    save(middles(d), "against")
    save(d.assign(ahead=100. * (d.cagr > d.segment.map(etf.cagr))).groupby(["who", "way", "segment"], sort=False).agg(cagr=("cagr", "median"), mdd=("mdd", "median"), entries=("entries", "median"), ahead=("ahead", "mean")).reset_index(), "levels")
    c = d[d.way == "now"].drop_duplicates(["who", "n", "account"]).merge(settings()[["n", "cut"]], on="n")
    save(c.assign(left=100 * c.out / c.wanted).groupby(["who", "account"], sort=False)[["wanted", "left"]].mean().reset_index(), "share")
    save(r63.against(d, "fair").merge(settings()[["n", "cut"]], on="n").groupby(["who", "segment", "cut"], sort=False).cagr.median().reset_index(), "by_cut")
    for name in ("same_as_before", "gates", "against", "levels", "share", "by_cut"):
        print(name, read(name).round(3).to_string(), sep="\n")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("stage", choices=["prepare", "stocks", "accounts", "summary"])
    a.add_argument("--workers", type=int, default=4)
    a.add_argument("--some", type=int)
    a = a.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    dict(prepare=prepare, stocks=stocks, accounts=lambda: accounts(a.workers, a.some), summary=summary)[a.stage]()
