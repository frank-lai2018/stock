"""Round 122. Is the money steadier when it is split: half in 0050, over five sets of numbers, or over both rule sets?
Ways, comparisons and gates were fixed first in research/lin_round122/design.md before any return of this round was computed.
Settings, weekdays and drawn numbers are those of round 62; no database writes, and nothing official changes.

    python -X utf8 research_lin_round122.py accounts --workers 4     # every setting
    python -X utf8 research_lin_round122.py summary
    python -X utf8 research_lin_round122.py extra --workers 4        # after the results, description only"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import research_lin_round121 as r121                                             # first: it keeps numpy to one thread
import numpy as np
import pandas as pd

r67, r64, r63, r62, r61, r60, r53, r52, r57 = r121.r67, r121.r64, r121.r63, r121.r62, r121.r61, r121.r60, r121.r53, r121.r52, r121.r57
FULL, LABEL, SPANS, WHO = r121.FULL, r121.LABEL, r121.SPANS, r121.WHO
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round122"
CACHE = r121.CACHE.parent / "lin_round122"
GROUP, SEED, MOVED = 5, 122, .007                                                # settings to a group; part of the money that moving it into or out of an account of the rules costs
FUND = r121.FUND_BUY - 1, 1 - r121.FUND_SELL                                     # the same for 0050
WAYS = dict(now="現行，全部照規則", half="一半抱 0050", five="分給五組數字", both="兩套規則各半")
SIDE = dict(half30="三成抱 0050", half70="七成抱 0050", never="一半抱 0050，不調比例")
STEPS = 7


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.6f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- splitting ----------

def turns(days, t0):
    """The first trading day of every year after the one in which the accounts start."""
    y = np.asarray(days.year)
    return [int(i) for i in np.flatnonzero(y[1:] != y[:-1]) + 1 if i > t0 and y[i] != y[t0]]


def split(parts, weights, costs, t0, when):
    """Money split over accounts that go their own way until the weights are set back at the close of the days `when`.
    parts: paths, accounts by days; costs: what is lost of money put into a part and taken out of it. Returns the path, 1 up to the evening before t0, and what the changes cost in all, as a part of the money of the day."""
    P, w = np.stack(np.broadcast_arrays(*parts)).astype(float), np.asarray(weights, float)[:, None]
    into, out = (np.array(c, float)[:, None] for c in zip(*costs))
    whole, lost, start = np.ones(P.shape[1:]), np.zeros(P.shape[1]), t0 - 1
    total, first = np.ones(P.shape[1]), np.where(np.asarray([c[2] if len(c) > 2 else False for c in costs]), into[:, 0], 0)[:, None]
    held = w * total / (1 + first)                                               # accounts of the rules pay for their own purchases
    for end in [*when, P.shape[2] - 1]:
        grown = held[:, :, None] * P[:, :, start:end + 1] / P[:, :, [start]]
        whole[:, start + 1:end + 1] = grown[:, :, 1:].sum(axis=0)
        if end in when:
            v, total = grown[:, :, -1], whole[:, end]
            more = w * total - v
            cost = (np.maximum(more, 0) * into + np.maximum(-more, 0) * out).sum(axis=0)
            lost += cost / total
            whole[:, end] = total - cost
            held, start = w * whole[:, end], end
    return whole, lost


RULE, ETF = (MOVED, MOVED), (*FUND, True)                                        # True: pays for the purchase on the first day


def as_deep(a, b):
    """Both made as deep as the shallower of the two: of the other only so much is held, the rest is cash."""
    fa, fb = r53.falls(a), r53.falls(b)
    depth, a, b = np.maximum(fa, fb), a.copy(), b.copy()
    for path, deeper in ((a, fa < fb), (b, fb < fa)):
        if deeper.any():
            path[deeper] = r121.thinned(path[deeper], depth[deeper], STEPS)[1]
    return a, b


# ---------- all accounts of five settings ----------

def groups():
    """The 500 settings in 100 groups of five; every setting once."""
    n = r62.settings().n.to_numpy()
    return np.random.default_rng(SEED).permutation(n).reshape(-1, GROUP)


def yearly_growth(days, path):
    """Mean log growth of the accounts in every year; the first column is the evening before the first day."""
    level, y = np.log(path).mean(axis=0), np.asarray(days.year)[1:]
    ends = [int(np.flatnonzero(y == v)[-1]) + 1 for v in np.unique(y)]
    return dict(zip(map(int, np.unique(y)), 100 * np.diff(np.r_[level[0], level[ends]])))


def trial(case):
    key, rows = case
    equity, bought, first, quarter = {}, {}, None, {}
    for who in WHO:
        for x in rows:
            m = r61.market(who, key, x, r61.DAYS[x["day"]])
            if first is None:
                first = m
            assert m.days.equals(first.days) and m.t0 == first.t0
            e, b = r67.side_by_side([m], x, r67.shared_lots([m]))
            equity[who, x["n"]], bought[who, x["n"]] = e[0].astype(float), b[0]
            quarter[who, x["n"]] = r52.quarters(m, e[0])
    m, ns = first, [x["n"] for x in rows]
    etf = r121.fund(m.days)[1][None]
    when, results, pairs, years = turns(m.days, m.t0), [], [], []
    ways, lost = {}, {}
    for who in WHO:
        whole = split([equity[who, n] for n in ns], [1 / GROUP] * GROUP, [RULE] * GROUP, m.t0, when)
        for n in ns:
            e, name = equity[who, n], (who, n)
            made = dict(half=split([e, etf], [.5, .5], [RULE, ETF], m.t0, when), five=whole, half30=split([e, etf], [.7, .3], [RULE, ETF], m.t0, when),
                        half70=split([e, etf], [.3, .7], [RULE, ETF], m.t0, when), never=split([e, etf], [.5, .5], [RULE, ETF], m.t0, []))
            ways[name], lost[name] = dict(now=e) | {k: v[0] for k, v in made.items()}, {k: v[1] for k, v in made.items()}
    for n in ns:
        path, cost = split([equity["Q", n], equity["E2", n]], [.5, .5], [RULE, RULE], m.t0, when)
        ways["both", n], lost["both", n] = dict(both=path), dict(both=cost)
    span = (m.days[-1] - m.days[m.t0 - 1]).days / 365.25
    for name, a, z in r52.stretches(key):
        lo, hi = m.days.searchsorted(pd.to_datetime([a, z]))
        n_years, days = (m.days[hi - 1] - m.days[lo - 1]).days / 365.25, m.days[lo - 1:hi]
        cut = lambda e: e[:, lo - 1:hi] / e[:, [lo - 1]]
        middle = lambda p: float(np.median(r121.yearly_rate(p, n_years)))
        for (who, n), made in ways.items():
            count = {w: bought[w, n][:, lo:hi].sum(axis=1) for w in WHO}
            many = {k: np.sum([bought[who, i][:, lo:hi].sum(axis=1) for i in ns], axis=0) if k == "five" else count["Q"] + count["E2"] if k == "both" else count[who] for k in made}
            for k, e in made.items():
                p = cut(e)
                results.append(dict(who=who, n=n, segment=name, way=k, cagr=middle(p), mdd=100 * float(np.median(r53.falls(p))), entries=float(np.median(many[k])) / n_years,
                                    cost=100 * float(np.median(lost[who, n][k])) / span if k in lost[who, n] else 0.))
            against = [("both", w, ways[w, n]["now"]) for w in ("Q", "E2")] if who == "both" else [("half", "now", made["now"]), ("half", "etf", etf), ("five", "now", made["now"])]
            for k, base, e in against:
                p, q = cut(made[k]), np.broadcast_to(cut(e), made[k][:, lo - 1:hi].shape)
                even, other = as_deep(p, q)
                pairs.append(dict(who=who, n=n, segment=name, way=k, base=base, shallower=100 * float(np.median(r53.falls(p)) - np.median(r53.falls(q))), depth=100 * float(np.median(r53.falls(even))),
                                  even=middle(even), other=middle(other)))
                if name in ("2012-16", FULL):
                    g, h = yearly_growth(days, even), yearly_growth(days, other)
                    years += [dict(who=who, n=n, way=k, base=base, year=y, change=g[y] - h[y]) for y in g]
    fund = pd.Series(np.log(etf[0]), m.days)
    ends = quarter["Q", ns[0]].index
    level = fund.groupby(m.days.year.astype(str) + "Q" + m.days.quarter.astype(str)).last()
    moves = level[ends].diff().fillna(level[ends[0]] - fund.iloc[m.t0 - 1])
    corr = [dict(key=key, n=n, **{f"{who}_0050": float(np.corrcoef(quarter[who, n], moves)[0, 1]) for who in WHO}, Q_E2=float(np.corrcoef(quarter["Q", n], quarter["E2", n])[0, 1])) for n in ns]
    return tuple(map(pd.DataFrame, (results, pairs, years, corr)))


# ---------- is the program right? ----------

def sane(case):
    """Two halves of the same account are that account; nothing in 0050 is the account, everything in it is 0050 less one purchase."""
    who, key, x = case
    m = r61.market(who, key, x, r61.DAYS[x["day"]])
    e, etf, when, free = r67.side_by_side([m], x, r67.shared_lots([m]))[0][0].astype(float), r121.fund(m.days)[1][None], turns(m.days, m.t0), (0., 0.)
    gap = lambda path, want: float(np.abs(path[:, m.t0:] / want[:, m.t0:] - 1).max())
    return dict(who=who, account=key, n=x["n"], turns=len(when), halves=gap(split([e, e], [.5, .5], [free, free], m.t0, when)[0], e), nothing=gap(split([e, etf], [1, 0], [RULE, ETF], m.t0, when)[0], e),
                everything=gap(split([e, etf], [0, 1], [RULE, ETF], m.t0, when)[0], np.broadcast_to(etf / etf[0, m.t0 - 1] / (1 + FUND[0]), e.shape)))


def work(case):
    return sane(case) if len(case) == 3 else trial(case)


def everything(workers, some=None):
    x = r62.settings().set_index("n", drop=False)
    rows, done = lambda ns: x.loc[list(ns)].to_dict("records"), []
    cases = [(who, k, r) for k in LABEL for who in WHO for r in rows(x.n.iloc[:2])] + [(k, rows(g)) for k in list(LABEL)[::-1] for g in groups()[:some]]
    with ProcessPoolExecutor(workers) as pool:
        for r in pool.map(work, cases, chunksize=1):
            done.append(r)
            if len(done) % 20 == 0:
                print(len(done), "of", len(cases), flush=True)
    save(pd.DataFrame([r for r in done if isinstance(r, dict)]), "sane")
    results, pairs, years, corr = (pd.concat(t, ignore_index=True) for t in zip(*[r for r in done if isinstance(r, tuple)]))
    save(results, "results")
    save(pairs, "pairs")
    save(corr, "together")
    years.to_pickle(CACHE / "years.pkl")
    save(years.groupby(["who", "way", "base", "year"], sort=False).change.mean().reset_index(), "years")


# ---------- looked at after the results: are five sets of numbers needed, or only more stocks? ----------

def copies(case):
    """The same split in five, but all five accounts follow the same numbers and only buy in another order."""
    who, key, rows = case
    out = []
    for x in rows:
        m = r61.market(who, key, x, r61.DAYS[x["day"]])
        e = r67.side_by_side([m], x, r67.shared_lots([m]))[0][0].astype(float)
        whole = split([np.roll(e, 40 * k, axis=0) for k in range(GROUP)], [1 / GROUP] * GROUP, [RULE] * GROUP, m.t0, turns(m.days, m.t0))[0]
        for name, a, z in r52.stretches(key):
            lo, hi = m.days.searchsorted(pd.to_datetime([a, z]))
            years, cut = (m.days[hi - 1] - m.days[lo - 1]).days / 365.25, lambda v: v[:, lo - 1:hi] / v[:, [lo - 1]]
            p, q = cut(whole), cut(e)
            even, other = as_deep(p, q)
            out.append(dict(who=who, n=x["n"], segment=name, cagr=float(np.median(r121.yearly_rate(p, years))), mdd=100 * float(np.median(r53.falls(p))), gain=float(np.median(r121.yearly_rate(even, years)) - np.median(r121.yearly_rate(other, years)))))
    return pd.DataFrame(out)


def extra(workers, every=5):
    rows = r62.settings().to_dict("records")[::every]
    with ProcessPoolExecutor(workers) as pool:
        d = pd.concat(pool.map(copies, [(who, k, rows[a:a + 5]) for k in list(LABEL)[::-1] for who in ("Q", "E2") for a in range(0, len(rows), 5)], chunksize=1), ignore_index=True)
    save(d, "copies")
    was, p = read("results").set_index(["who", "n", "segment", "way"]), read("pairs").query("way == 'five'").set_index(["who", "n", "segment"])
    keys = pd.MultiIndex.from_frame(d[["who", "n", "segment"]])
    take = lambda way, c: was[c].xs(way, level="way").loc[keys].to_numpy()
    d = d.assign(**{f"{way}_{c}": take(way, c) for way in ("now", "five") for c in ("cagr", "mdd")}, five_gain=(p.even - p.other).loc[keys].to_numpy())
    g = d.groupby(["who", "segment"], sort=False)
    save(g[["now_cagr", "cagr", "five_cagr", "now_mdd", "mdd", "five_mdd", "gain", "five_gain"]].median().join(g[["now_cagr", "cagr", "five_cagr"]].quantile(.1).add_suffix("_low")).assign(sets=len(rows)).reset_index(), "same_numbers")
    print(read("same_numbers").round(2).to_string())


# ---------- summary ----------

def gates(d, p, y):
    """Every line of the design: way, rule set, value, passed."""
    e, rows = r61.EPS, []
    p = p.assign(gain=p.even - p.other)
    mid = p.groupby(["who", "way", "base", "segment"])[["shallower", "gain"]].median()
    low = lambda who, way, s: float(d[(d.who == who) & (d.way == way) & (d.segment == s)].cagr.quantile(.1))
    for way, who, base in [(w, k, "now") for w in ("half", "five") for k in ("Q", "E2")] + [("both", "both", b) for b in ("Q", "E2")]:
        g = p[(p.who == who) & (p.way == way) & (p.base == base)]
        at, year = (lambda s, k="gain", w=who, b=base: float(mid.loc[(w, way, b, s), k])), y[(y.who == who) & (y.way == way) & (y.base == base)].change
        assert len(year) == 15
        values = [("跌得比較淺", min(at(s, "shallower") for s in SPANS), lambda v: v >= -e),
                  ("比只照規則好", min(at(s) for s in SPANS), lambda v: v >= -e and at(FULL) > e)]
        if way == "half":
            values += [("比只抱 0050 好", min(at(s, b="etf") for s in SPANS), lambda v: v >= -e)]
        if way == "five":
            values += [("壞的那一成變好", min(low(who, "five", s) - low(who, "now", s) for s in ("2012-16", FULL)), lambda v: v >= 1 - e)]
        values += [("大多數數字都有用", 100 * float((g[g.segment == FULL].gain > e).mean()), lambda v: v >= r61.SHARE), ("不是碰巧", 100 * r61.flipped(year), lambda v: v < 100 * r61.SURE)]
        if way != "both":
            values += [("換一群股票也有用", min(at(s, w="others") for s in ("2012-16", FULL)), lambda v: v > e)]
        rows += [dict(way=way, who=base if way == "both" else who, gate=k, value=v, passed=bool(ok(v))) for k, v, ok in values]
    return pd.DataFrame(rows)


def same_as_before(d):
    """Today's accounts against the stored results of rounds 62 and 63; here purchases are counted a year, there in all."""
    x = d[d.way == "now"].merge(r64.stored_now(), on=["who", "n", "segment"], suffixes=("", "_old"))
    years = {}
    for key in LABEL:
        days = r57.load("electronics", key).days
        for s, a, z in r52.stretches(key):
            lo, hi = days.searchsorted(pd.to_datetime([a, z]))
            years[s] = (days[hi - 1] - days[lo - 1]).days / 365.25
    x = x.assign(entries=x.entries * x.segment.map(years))
    return x.groupby("who").apply(lambda g: pd.Series(dict(runs=len(g), **{k: (g[k] - g[f"{k}_old"]).abs().max() for k in ("cagr", "mdd", "entries")})), include_groups=False).reset_index()


def summary():
    d, p, y, etf = read("results"), read("pairs"), read("years"), r60.benchmark()
    save(same_as_before(d), "same_as_before")
    save(gates(d, p, y), "gates")
    middle = d.assign(ahead=100. * (d.cagr > d.segment.map(etf.cagr)), shallower=100. * (d.mdd > d.segment.map(etf.mdd))).groupby(["who", "way", "segment"], sort=False)
    levels = middle[["cagr", "mdd", "entries", "cost"]].median().join(middle.cagr.quantile([.1, .9]).unstack().set_axis(["low", "high"], axis=1)).join(middle[["ahead", "shallower"]].mean())
    save(levels.reset_index(), "levels")
    p = p.assign(gain=p.even - p.other, better=100. * (p.even > p.other + r61.EPS))
    g = p.groupby(["who", "way", "base", "segment"], sort=False)
    save(g[["shallower", "depth", "even", "other", "gain"]].median().join(g.better.mean()).reset_index(), "against")
    save(read("together").groupby("key", sort=False).median(numeric_only=True).drop(columns="n").reset_index(), "corr")
    for name in ("sane", "same_as_before", "gates", "levels", "against", "corr"):
        print(name, read(name).round(3).to_string(), sep="\n")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("stage", choices=["accounts", "summary", "extra"])
    a.add_argument("--workers", type=int, default=4)
    a.add_argument("--some", type=int)
    a = a.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    dict(accounts=lambda: everything(a.workers, a.some), summary=summary, extra=lambda: extra(a.workers))[a.stage]()
