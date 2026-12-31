"""Round 125. Is an account steadier when it holds no more than two or three stocks of one industry?
Rule, comparisons and gates were fixed first in research/lin_round125/design.md before any return of this round was computed.
Settings, weekdays and drawn numbers are those of round 62; no database writes, and nothing official changes.

    python -X utf8 research_lin_round125.py count                    # how crowded today's accounts are, no returns
    python -X utf8 research_lin_round125.py accounts --workers 4
    python -X utf8 research_lin_round125.py summary"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import research_lin_round122 as r122                                             # first: it keeps numpy to one thread
import numpy as np
import pandas as pd

import research_lin_round43 as b43
import research_lin_round48 as r48

r121 = r122.r121
r67, r64, r63, r62, r61, r60, r57, r53, r52 = r121.r67, r121.r64, r121.r63, r121.r62, r121.r61, r121.r60, r121.r57, r121.r53, r121.r52
FULL, LABEL, SPANS, WHO = r121.FULL, r121.LABEL, r121.SPANS, r121.WHO
OUT = Path(__file__).resolve().parent / "research" / "lin_round125"
CACHE = r121.CACHE.parent / "lin_round125"
SEED, CAPS = 125, (2, 3)                                                         # stocks of one industry; dealt evenly to the settings
WAYS = dict(now="現行，不限產業", cap="同產業有上限", cap_random="隨便分組、同樣上限")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.6f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- industries ----------

@lru_cache(maxsize=4)
def industries(group, key):
    """Days by stocks: number of the industry under which the exchange listed the stock in the latest monthly file, -1 if it did not; and the names."""
    if group == "others":
        m = r57.outside(key)
        t = m.industry.replace(r57.SAME)
    else:
        m = b43.market(key, b43.STEPS[-1])
        t = r48.labels().unstack().reindex([b43.g.sales_month(d) for d in m.days]).reindex(columns=[str(s) for s in m.ids])
    t = t.to_numpy(object)
    names = sorted({v for v in t.ravel() if isinstance(v, str)})
    at = {v: k for k, v in enumerate(names)}
    return np.vectorize(lambda v: at.get(v, -1), otypes=[int])(t), names


def mixed_up(code, rng):
    """Every stock gets the latest industry of another one, for good: groups of the same sizes that mean nothing."""
    last = np.full(code.shape[1], -1)
    for row in code:
        last = np.where(row >= 0, row, last)
    known = np.flatnonzero(last >= 0)
    last[known] = last[rng.permutation(known)]
    return np.broadcast_to(last, code.shape)


# ---------- accounts ----------

def books(m, x, lots, groups, cap, n=r62.N):
    """The accounts of r67.side_by_side for one market; those with a table of groups (days by stocks) hold at most `cap` stocks of a group, None: no limit.
    Returns equity, purchases, purchases that the limit moved to a later stock or prevented, and the largest number of stocks of one group: versions by accounts by days."""
    G = len(groups)
    slots, loss, fall, T, N = x["slots"], x["stop"] / 100, x["trail"] / 100, len(m.days), G * n
    rows, week, want = np.arange(N), {int(i) + 1: k for k, i in enumerate(m.t)}, r67.chosen(m)
    limited = [g for g in range(G) if groups[g] is not None]
    kinds = 1 + max([int(groups[g].max()) for g in limited], default=0)
    stock, day = np.full((N, slots), -1), np.zeros((N, slots), int)
    paid, peak, money = np.ones((N, slots)), np.zeros((N, slots)), np.zeros((N, slots))
    late, hit, freed = (np.zeros((N, slots), bool) for _ in range(3))
    cash, back, place = np.ones(N), np.zeros(N), np.full(m.pool.shape[1], -1)
    equity, bought, passed = np.ones((N, T)), np.zeros((N, T), np.int8), np.zeros((N, T), np.int16)
    for d in range(m.t0, T):
        cash += back
        stock[freed] = -1
        k = week.get(d)
        if k is not None and m.above[m.t[k]]:
            j, drawn = lots(k)
            ok = want[k, j]
            free, most = (stock < 0).sum(axis=1), int(ok.sum())
            if most and free.max():
                u = np.tile(np.where(ok, drawn + 2 * m.tier[k, j], -np.inf), (G, 1))
                place[j] = np.arange(len(j))
                at = np.where(stock >= 0, place[stock], -1)
                place[j] = -1
                a, b = np.nonzero(at >= 0)
                u[a, at[a, b]] = -np.inf
                best = np.argsort(-u, axis=1)[:, :most]
                full = np.zeros((N, kinds + 1), int)                             # last column: no industry, never full
                kind = np.full((N, len(j)), kinds)
                for g in limited:
                    mine, code = slice(g * n, g * n + n), groups[g][d - 1]
                    held = np.where(stock[mine] >= 0, code[stock[mine]], -1)
                    a, b = np.nonzero(held >= 0)
                    np.add.at(full, (a + g * n, held[a, b]), 1)
                    kind[mine] = np.where(code[j] >= 0, code[j], kinds)
                target = equity[:, d - 1] / slots
                for r in range(most):
                    can = (free > 0) & np.isfinite(u[rows, best[:, r]]) & (cash >= target * r52.FILL)
                    if not can.any():
                        break
                    mine = kind[rows, best[:, r]]
                    room = (mine == kinds) | (full[rows, mine] < cap)
                    passed[can & ~room, d] += 1
                    who = np.flatnonzero(can & room)
                    if not len(who):
                        continue
                    s, c = (stock[who] < 0).argmax(axis=1), j[best[who, r]]
                    spend = np.minimum(target[who], cash[who])
                    cash[who] -= spend
                    free[who] -= 1
                    full[who, mine[who]] += 1
                    stock[who, s], day[who, s], money[who, s], paid[who, s], peak[who, s] = c, d, spend, m.o[d, c] * r52.BUY, m.o[d, c]
                    late[who, s], hit[who, s] = False, False
                    bought[who, d] += 1
        held = stock >= 0
        j = np.where(held, stock, 0)
        can, opening, close = held & m.sell[d][j], m.o[d][j], m.close[d][j]
        due = ((late | bool(m.bear[d - 1])) & (day < d)) | hit
        stop = paid * (1 - loss)
        with np.errstate(invalid="ignore"):
            under, gap_down = m.low[d][j] <= stop, opening <= stop
        first = can & (due | gap_down)
        sold = first | (can & under)
        price = np.where(first, opening, stop)
        late = held & ~can & (due | under)
        rest = held & ~sold
        peak = np.where(rest, np.maximum(peak, close), peak)
        hit = rest & (close <= peak * (1 - fall))
        over = rest & (m.final[j] == d)
        price = np.where(sold, price, close)
        value = np.where(held, money * (price * r52.SELL / paid - r52.COST), 0.)
        freed = sold | over
        back = np.where(freed, value, 0).sum(axis=1)
        equity[:, d] = cash + value.sum(axis=1)
    return equity.reshape(G, n, T), bought.reshape(G, n, T), passed.reshape(G, n, T)


# ---------- all settings ----------

def settings():
    z = r62.settings()
    return z.assign(cap=np.array(CAPS)[np.random.default_rng([SEED, 1]).permutation(np.arange(len(z)) % len(CAPS))])


def trial(case):
    who, key, rows = case
    results, pairs, years, grown = [], [], [], {}
    code, _ = industries("others" if who == "others" else "electronics", key)
    ms = [r61.market(who, key, x, r61.DAYS[x["day"]]) for x in rows]
    lots = r67.shared_lots(ms)
    for x, m in zip(rows, ms):
        assert code.shape == m.close.shape
        e, b, passed = books(m, x, lots, [None, code, mixed_up(code, np.random.default_rng([SEED, 2, x["n"]]))], x["cap"])
        e = dict(zip(WAYS, e))
        for name, a, z in r52.stretches(key):
            lo, hi = m.days.searchsorted(pd.to_datetime([a, z]))
            n_years, days, cut = (m.days[hi - 1] - m.days[lo - 1]).days / 365.25, m.days[lo - 1:hi], lambda v: v[:, lo - 1:hi] / v[:, [lo - 1]]
            middle = lambda p: float(np.median(r121.yearly_rate(p, n_years)))
            for k, way in enumerate(WAYS):
                p = cut(e[way])
                results.append(dict(who=who, n=x["n"], segment=name, way=way, cagr=middle(p), mdd=100 * float(np.median(r53.falls(p))), entries=float(np.median(b[k][:, lo:hi].sum(axis=1))), passed=float(np.median(passed[k][:, lo:hi].sum(axis=1)))))
            for way, base in (("cap", "now"), ("cap_random", "now"), ("cap", "cap_random")):
                p, q = cut(e[way]), cut(e[base])
                even, other = r122.as_deep(p, q)
                pairs.append(dict(who=who, n=x["n"], segment=name, way=way, base=base, shallower=100 * float(np.median(r53.falls(p)) - np.median(r53.falls(q))), even=middle(even), other=middle(other)))
                if name in ("2012-16", FULL) and (way, base) == ("cap", "now"):
                    g, h = r122.yearly_growth(days, even), r122.yearly_growth(days, other)
                    years += [dict(who=who, n=x["n"], year=y, change=g[y] - h[y]) for y in g]
    return tuple(map(pd.DataFrame, (results, pairs, years)))


def accounts(workers, some=None, step=5):
    rows = sorted(settings().to_dict("records")[:some], key=lambda x: (x["day"], x["n"]))
    save(settings()[["n", "day", "slots", "cap"]], "settings")
    cases, done = [(who, k, rows[a:a + step]) for k in list(LABEL)[::-1] for who in WHO for a in range(0, len(rows), step)], []
    with ProcessPoolExecutor(workers) as pool:
        for r in pool.map(trial, cases, chunksize=1):
            done.append(r)
            if len(done) % 25 == 0:
                print(len(done), "of", len(cases), flush=True)
    results, pairs, years = (pd.concat(t, ignore_index=True) for t in zip(*done))
    save(results, "results")
    save(pairs, "pairs")
    years.to_pickle(CACHE / "years.pkl")
    save(years.groupby(["who", "year"], sort=False).change.mean().reset_index(), "years")


# ---------- summary ----------

def gates(p, y):
    p, e, rows = p.assign(gain=p.even - p.other), r61.EPS, []
    mid = p.groupby(["who", "way", "base", "segment"])[["shallower", "gain"]].median()
    at = lambda who, s, k="gain", base="now": float(mid.loc[(who, "cap", base, s), k])
    for who in ("Q", "E2"):
        g = p[(p.who == who) & (p.way == "cap") & (p.base == "now") & (p.segment == FULL)].gain
        values = (("跌得比較淺", min(at(who, s, "shallower") for s in SPANS), lambda v: v >= -e), ("比現行好", min(at(who, s) for s in SPANS), lambda v: v >= -e and at(who, FULL) > e),
                  ("大多數數字都有用", 100 * float((g > e).mean()), lambda v: v >= r61.SHARE), ("不是碰巧", 100 * r61.flipped(y[y.who == who].change), lambda v: v < 100 * r61.SURE),
                  ("換一群股票也有用", min(at("others", s) for s in ("2012-16", FULL)), lambda v: v > e), ("贏過隨便分組", min(at(who, s, base="cap_random") for s in ("2012-16", FULL)), lambda v: v > e))
        rows += [dict(who=who, gate=k, value=v, passed=bool(ok(v))) for k, v, ok in values]
    return pd.DataFrame(rows)


def summary():
    d, p, y, z = read("results"), read("pairs"), read("years"), settings()[["n", "cap"]]
    x = d[d.way == "now"].merge(r64.stored_now(), on=["who", "n", "segment"], suffixes=("", "_old"))
    save(x.groupby("who").apply(lambda g: pd.Series(dict(runs=len(g), **{k: (g[k] - g[f"{k}_old"]).abs().max() for k in ("cagr", "mdd", "entries")})), include_groups=False).reset_index(), "same_as_before")
    save(gates(p, y), "gates")
    save(d.groupby(["who", "way", "segment"], sort=False)[["cagr", "mdd", "entries", "passed"]].median().reset_index(), "levels")
    p = p.assign(gain=p.even - p.other, better=100. * (p.even > p.other + r61.EPS))
    save(p.groupby(["who", "way", "base", "segment"], sort=False).agg(shallower=("shallower", "median"), gain=("gain", "median"), better=("better", "mean")).reset_index(), "against")
    save(p[p.way.eq("cap") & p.base.eq("now")].merge(z, on="n").groupby(["who", "segment", "cap"], sort=False)[["shallower", "gain"]].median().reset_index(), "by_cap")
    for name in ("same_as_before", "gates", "levels", "against", "by_cap"):
        print(name, read(name).round(3).to_string(), sep="\n")


def count():
    """How many stocks of one industry the accounts with the numbers of today hold; no returns."""
    rows = []
    for who in WHO:
        for key in LABEL:
            m = r61.market(who, key, r61.NOW, "thu")
            code, names = industries("others" if who == "others" else "electronics", key)
            want = r61.wanted(m)
            k, j = np.nonzero(want)
            c = code[m.t[k], j]
            rows += [dict(who=who, account=key, industry=names[v] if v >= 0 else "沒有資料", share=100 * float((c == v).mean()), signals=int((c == v).sum())) for v in np.unique(c)]
    save(pd.DataFrame(rows).sort_values(["who", "account", "share"], ascending=[True, True, False]), "count")
    print(read("count").round(1).to_string())


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("stage", choices=["count", "accounts", "summary"])
    a.add_argument("--workers", type=int, default=4)
    a.add_argument("--some", type=int)
    a = a.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    dict(count=count, accounts=lambda: accounts(a.workers, a.some), summary=summary)[a.stage]()
