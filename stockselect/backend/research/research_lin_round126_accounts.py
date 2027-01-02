"""Round 126, second part. Foreign investors reach a record number of short futures: should the two rule sets then act as if the market had turned weak?
Rules and gates were fixed in research/lin_round126/design_accounts.md, after the first part and before any account of this round was computed.
Settings, weekdays and drawn numbers are those of round 62, the engine is that of round 67; no database writes, and nothing official changes.

    python -X utf8 research_lin_round126_accounts.py accounts --workers 4
    python -X utf8 research_lin_round126_accounts.py summary"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from types import SimpleNamespace

import research_lin_round126 as r126                                             # first: it keeps numpy to one thread
import numpy as np
import pandas as pd

import research_lin_round121 as r121

r67, r64, r63, r62, r61, r60, r52 = r121.r67, r121.r64, r121.r63, r121.r62, r121.r61, r121.r60, r121.r52
FULL, LABEL, SPANS, WHO, SEED = r121.FULL, r121.LABEL, r121.SPANS, r121.WHO, r126.SEED
CACHE, save, read = r126.CACHE, r126.save, r126.read
LENGTHS = (10, 20, 40)
RULES = dict(alarm="當作大盤轉弱", pause="只停買")
WAYS = dict(now="現行規則", alarm="當作大盤轉弱", alarm_random="換個時間當作轉弱", pause="只停買", pause_random="換個時間停買")
GATES = ("大多數數字都賺更多", "三個時期都沒有少賺", "回檔沒有變深", "不是碰巧", "換一群股票也有用", "贏過換個時間")


def settings():
    z, rng = r62.settings(), np.random.default_rng([SEED, 4])
    return z.assign(length=np.array(LENGTHS)[rng.permutation(np.arange(len(z)) % len(LENGTHS))])


def moved(flags, years, n):
    """The days of every year pushed on together by the same random number of days, around the end of the year."""
    out = np.zeros(len(flags), bool)
    for y in np.unique(years):
        at = np.flatnonzero(years == y)
        out[at] = np.roll(flags[at], int(np.random.default_rng([SEED, 5, n, y]).integers(1, len(at))))
    return out


def alarms(days, length, n=None):
    """Days of the accounts within `length` trading days of a record, today included; with n those of its random twin."""
    x = r126.market()
    flags = r126.signals(x).record.to_numpy(bool)
    if n is not None:
        flags = moved(flags, x.index.year.to_numpy(), n)
    return pd.Series(pd.Series(flags, dtype=float).rolling(length, min_periods=1).max().to_numpy() > 0, x.index).reindex(days, fill_value=False).to_numpy(bool)


def versions(z, length, n):
    on, other = alarms(z.days, length), alarms(z.days, length, n)
    above, bear = np.asarray(z.above, bool), np.asarray(z.bear, bool)
    seen = lambda flag, sell: SimpleNamespace(**vars(z) | dict(above=above & ~flag, bear=bear | flag if sell else bear))
    evenings = r67.chosen(z).any(axis=1) & above[z.t]
    return (dict(now=z, alarm=seen(on, True), alarm_random=seen(other, True), pause=seen(on, False), pause_random=seen(other, False)),
            dict(evenings=int(evenings.sum()), fewer=int((evenings & on[z.t]).sum()), sell_days=int(bear[z.t0:].sum()), more_sell_days=int((on & ~bear)[z.t0:].sum())))


def trial(case):
    who, key, rows = case
    out, grown, zs = [], {}, [r61.market(who, key, x, r61.DAYS[x["day"]]) for x in rows]
    lots = r67.shared_lots(zs)
    for x, z in zip(rows, zs):
        ms, count = versions(z, x["length"], x["n"])
        for way, m, equity, bought in zip(ms, ms.values(), *r67.side_by_side(list(ms.values()), x, lots)):
            out.append(r52.measure(m, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index().assign(who=who, way=way, n=x["n"], length=x["length"], account=key, **count))
            grown[way, x["n"]] = r52.quarters(m, equity)
    return pd.concat(out, ignore_index=True), who, key, pd.DataFrame(grown)


def accounts(workers, some=None, step=10):
    rows, done = sorted(settings().to_dict("records")[:some], key=lambda x: (x["day"], x["n"])), []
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
    rows = []
    for rule in RULES:
        a, twin = r63.against(d, rule), r63.against(d, rule, f"{rule}_random")
        middle, over = a.groupby(["who", "segment"])[["cagr", "mdd"]].median(), twin.groupby(["who", "segment"]).cagr.median()
        for who in ("Q", "E2"):
            x, g = a[(a.who == who) & (a.segment == FULL)].cagr, y[y.who == who]
            values = (100 * float((x > r61.EPS).mean()), min(middle.cagr[who, s] for s in SPANS), min(middle.mdd[who, s] for s in SPANS), 100 * r61.flipped(g[rule] - g.now),
                      min(middle.cagr["others", s] for s in ("2012-16", FULL)), min(over[who, s] for s in ("2012-16", FULL)))
            passed = (values[0] >= r61.SHARE, values[1] >= -r61.EPS, values[2] >= -r61.DEEPER - r61.EPS, values[3] < 100 * r61.SURE, values[4] > r61.EPS, values[5] > r61.EPS)
            rows += [dict(rule=rule, who=who, gate=g_, value=v, passed=bool(p)) for g_, v, p in zip(GATES, values, passed)]
    return pd.DataFrame(rows)


def middles(d, by=()):
    """Middle difference and percent of settings that are better; also once for every length."""
    out, lengths = [], d.drop_duplicates("n").set_index("n").length
    for rule in RULES:
        for way, base in ((rule, "now"), (f"{rule}_random", "now"), (rule, f"{rule}_random")):
            a = r63.against(d, way, base)
            g = a.assign(length=a.n.map(lengths)).groupby(["who", "segment", *by], sort=False)
            out.append(g[["cagr", "mdd", "entries"]].median().assign(better=100 * g.cagr.apply(lambda v: (v > r61.EPS).mean())).reset_index().assign(way=way, base=base))
    return pd.concat(out, ignore_index=True)


def by_year(y):
    """Yearly difference in growth, and the average without 2026."""
    y = y.assign(**{r: y[r] - y.now for r in RULES})[["who", "year", *RULES]]
    rest = y[y.year.astype(str) != "2026"].groupby("who", sort=False)[list(RULES)].mean().reset_index().assign(year="不含 2026")
    return pd.concat([y, y.groupby("who", sort=False)[list(RULES)].mean().reset_index().assign(year="平均"), rest], ignore_index=True)


def summary():
    d, etf, y = read("results"), r60.benchmark(), yearly()
    for name, t in (("years", y), ("gates", gates(d, y)), ("against", middles(d)), ("by_length", middles(d, ("length",))), ("by_year", by_year(y)),
                    ("levels", d.assign(ahead=100. * (d.cagr > d.segment.map(etf.cagr))).groupby(["who", "way", "segment"], sort=False).agg(cagr=("cagr", "median"), mdd=("mdd", "median"), entries=("entries", "median"), ahead=("ahead", "mean")).reset_index()),
                    ("touched", d[d.way == "now"].drop_duplicates(["who", "n", "account"]).groupby(["who", "account", "length"], sort=False)[["evenings", "fewer", "sell_days", "more_sell_days"]].mean().reset_index())):
        save(t, name)
    for name in ("same_as_before", "gates", "against", "by_year", "levels", "touched"):
        print(name, read(name).round(3).to_string(), sep="\n")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("stage", choices=["accounts", "summary"])
    a.add_argument("--workers", type=int, default=4)
    a.add_argument("--some", type=int)
    a = a.parse_args()
    accounts(a.workers, a.some) if a.stage == "accounts" else summary()
