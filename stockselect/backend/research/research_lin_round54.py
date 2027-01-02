"""Round 54. Should the official strategy buy the stocks with the highest monthly revenue in two years first?
Orders, questions and gates were fixed first in research/lin_round54/design.md. Corrected data of round 53; no database writes, and the official strategy stays as it is."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round52 as r52
import research_lin_round53 as r53

b43, r47, FULL, PERIODS, LABEL, EPS = r53.b43, r53.r47, r53.FULL, r53.PERIODS, r53.LABEL, r53.EPS
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round54"
ORDERS = dict(now="現行：核心股先買", high="營收優先", reverse="倒過來", core="核心優先，再看營收", only="只看營收", none="不分先後", three="研究基準的三層")
N, FEW, SETS, LISTS, STEP, DRAWS, SEED = 1000, 100, 200, 500, 25, 5000, 54
BEFORE = r47.BEFORE                                                     # lists that could be chosen before every year
SHARE, BEATEN, MANY, DEEPER = 75, 95, 80, 1                             # percent of orderings, of dealt labels, of random lists; points of drawdown


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- candidates and orders ----------

@lru_cache(maxsize=2)
def load(key):
    """Every breakout with revenue growth above the season line, its trade under the official selling rules, and whether its revenue is the highest in two years. Only inside the corrected world of round 53."""
    m, x = r47.load(key), r52.load(key + "_filled")
    t, m.paths_now = m.sold["now"]
    k = np.searchsorted(x.t, t.i)
    assert (x.t[k] == t.i).all() and (x.ids[t.j] == t.stock).all()
    m.now = t.assign(high=x.high[k, t.j].astype(int))
    m.official = np.flatnonzero(t.core)
    return m


def layers(core, high, tier):
    """What is bought first: the higher number. Within a layer the drawn numbers decide."""
    core, high = np.asarray(core, int), np.asarray(high, int)
    return dict(now=core, high=2 * high + core, reverse=2 * (1 - high) + core, core=2 * core + high, only=high, none=0 * core, three=np.asarray(tier, int))


def book(m, idx, layer, n):
    """n accounts that buy only these signals, the higher layer first."""
    t = m.now.iloc[idx].reset_index(drop=True)
    return b43.book(t, [m.paths_now[k] for k in idx], 2 * np.asarray(layer) + m.turn[:n, idx], m.t0, len(m.days), b43.SLOTS, np.ones(len(idx), bool))[:2]


def dealt(evening, label, rng):
    """As many labels on every evening as before, but given to random candidates of that evening."""
    out = np.empty_like(label)
    out[np.lexsort((rng.random(len(label)), evening))] = label[np.argsort(evening, kind="stable")]
    return out


# ---------- accounts ----------

def main_accounts(case):
    """The AI list in one order, 1,000 orderings: every account, every year, and how often every signal was bought."""
    key, how = case
    m = load(key)
    t = m.now.iloc[m.official]
    eq, filled = book(m, m.official, layers(t.seeded, t.high, t.tier)[how], N)
    rows = r47.figures(m, eq).reset_index().assign(order=how)
    for seg, a, z in b43.spans_of(key):
        lo, hi = m.days.searchsorted(pd.to_datetime([a, z]))
        rows.loc[rows.segment == seg, "entries"] = filled[:, t.entry.between(lo, hi - 1)].sum(axis=1)
    year, out = m.days.year.to_numpy(), []
    for y in range(year[m.t0], year[-1] + 1):
        on = np.flatnonzero((year == y) & (np.arange(len(year)) >= m.t0))
        out.append(pd.DataFrame(dict(order=how, year=y, seed=np.arange(N), gain=100 * (eq[:, on[-1]] / eq[:, on[0] - 1] - 1))))
    taken = t[["day", "stock", "name", "high", "seeded", "ret"]].assign(account=key, order=how, taken=filled.mean(axis=0))
    print(*case, flush=True)
    return rows, pd.concat(out), taken


def wrong_labels(case):
    """The label of a revenue high given to other candidates of the same evening; set -1 is the real one."""
    key, first, count = case
    m = load(key)
    t = m.now.iloc[m.official]
    out = []
    for n in range(first, first + count):
        label = t.high.to_numpy() if n < 0 else dealt(t.i.to_numpy(), t.high.to_numpy(), np.random.default_rng([SEED, list(LABEL).index(key), n]))
        x = r47.figures(m, book(m, m.official, layers(t.seeded, label, t.tier)["high"], FEW)[0])
        out.append(x.groupby("segment").median().reset_index().assign(set=n, moved=int((label != t.high).sum())))
    print(*case, flush=True)
    return pd.concat(out)


def lists(case):
    """Lists of round 47: revenue highs first against no order at all, ordering by ordering."""
    key, kind, first, count = case
    m, out = load(key), []
    for n in range(first, first + count):
        idx = r47.signals_of(m, kind, n)
        t = m.now.iloc[idx]
        a, b = (r47.figures(m, book(m, idx, layers(t.seeded, t.high, t.tier)[how], FEW)[0]) for how in ("none", "only"))
        x = pd.DataFrame(dict(none=a.cagr, only=b.cagr, more=b.cagr - a.cagr, none_mdd=a.mdd, only_mdd=b.mdd, deeper=b.mdd - a.mdd))
        out.append(x.groupby("segment").median().reset_index().assign(kind=kind, n=n, signals=len(idx), highs=int(t.high.sum())))
    print(*case, flush=True)
    return pd.concat(out)


# ---------- stock by stock ----------

def evenings(t):
    """Average trade of the stocks with a revenue high minus that of the others, for every evening that has both."""
    g = t.groupby(["day", "high"]).ret.agg(["mean", "size"]).unstack()
    d = pd.DataFrame(dict(gap=100 * (g[("mean", 1)] - g[("mean", 0)]), with_high=g[("size", 1)], without=g[("size", 0)])).dropna().reset_index()
    return d.assign(quarter=d.day.dt.to_period("Q").astype(str))


def interval(d, draws=DRAWS):
    """Mean over the evenings; 95% range when whole quarters are drawn again."""
    g = d.groupby("quarter").gap.agg(["sum", "size"]).to_numpy(float)
    pick = np.random.default_rng([SEED, 1]).integers(0, len(g), (draws, len(g)))
    x = g[pick].sum(axis=1)
    return (d.gap.mean(), *np.quantile(x[:, 0] / x[:, 1], [.025, .975]))


def one_by_one(t):
    rows = []
    for name, a, z in [("全部", "2012", "2027"), *((s, a, z) for s, _, a, z in b43.pf.SEGMENTS)]:
        d = evenings(t[t.day.between(a, z, inclusive="left")])
        mean, low, high = interval(d)
        rows.append(dict(period=name, evenings=len(d), quarters=d.quarter.nunique(), with_high=d.with_high.sum(), without=d.without.sum(), gap=mean, low=low, high=high, better=100 * (d.gap > 0).mean()))
    return pd.DataFrame(rows)


def swapped(taken, new="high"):
    """The purchases that differ between the present order and another one: how many per account, and what the ones gained and the ones lost earned."""
    x = taken.set_index(["account", "day", "stock"])
    a, b = x[x.order == "now"], x[x.order == new]
    x = b.assign(change=b.taken - a.taken.loc[b.index]).reset_index()
    rows = []
    for key, d in x.groupby("account"):
        for what, w in (("gained", d.change.clip(lower=0)), ("lost", -d.change.clip(upper=0))):
            rows.append(dict(account=key, what=what, purchases=w.sum(), average=100 * (w * d.ret).sum() / w.sum(), highs=100 * (w * d.high).sum() / w.sum(), core=100 * (w * d.seeded).sum() / w.sum()))
    return pd.DataFrame(rows), x.assign(effect=100 * x.change * x.ret).sort_values("effect")[["account", "day", "stock", "name", "high", "seeded", "ret", "change", "effect"]]


# ---------- does it give back what is known? ----------

def check(case):
    """Every order against the account program of round 52, account by account. The present order is its official strategy."""
    key, how = case
    m = r52.official(r52.load(key + "_filled"))
    shape = m.pool.shape
    layer = layers(np.broadcast_to(m.seeded, shape), m.high, r52.load(key + "_filled").tier)[how]
    theirs = r52.measure(m, *r52.accounts(SimpleNamespace(**vars(m) | dict(tier=layer)), r52.ALL, N)).set_index(["segment", "seed"])
    mine = main_accounts(case)[0].set_index(["segment", "seed"]).loc[theirs.index]
    return dict(account=key, order=how, accounts=len(mine), gap=float((mine[["cagr", "mdd", "entries"]] - theirs[["cagr", "mdd", "entries"]]).abs().to_numpy().max()))


def extremes(key):
    """A label that knows the future has to help a lot; one that everybody has must not change anything."""
    m = load(key)
    t = m.now.iloc[m.official]
    best = (t.ret > t.groupby("i").ret.transform("median")).astype(int).to_numpy()
    run = lambda layer: r47.figures(m, book(m, m.official, layer, FEW)[0])
    none = run(0 * best)
    return pd.DataFrame(dict(known=(run(best) - none).cagr.groupby("segment").median(), same=float((run(0 * best + 1) - none).abs().to_numpy().max()))).reset_index()


# ---------- answers ----------

def paired(rows):
    """Every order against the present one, ordering by ordering."""
    now = rows[rows.order == "now"].set_index(["segment", "seed"])
    out = []
    for (how, seg), d in rows.groupby(["order", "segment"], sort=False):
        d = d.set_index(["segment", "seed"])
        a, b = d.cagr - now.cagr.loc[d.index], d.mdd - now.mdd.loc[d.index]
        out.append(dict(order=how, segment=seg, cagr=d.cagr.median(), low=d.cagr.quantile(.05), high=d.cagr.quantile(.95), mdd=d.mdd.median(), entries=d.entries.median(), more=a.median(), better=100 * (a > EPS).mean(),
                        shallower=b.median(), mdd_gap=d.mdd.median() - now.mdd.loc[d.index].median()))
    return pd.DataFrame(out)


def verdict(p, w, x):
    """The five conditions of the design. p: orders, w: dealt labels, x: lists."""
    q, w, r = p.set_index(["order", "segment"]), w[w.segment == FULL], x[x.kind == "random"]
    beaten = 100 * float((w[w.set >= 0].cagr < w[w.set < 0].cagr.item() - EPS).mean())
    share, worst = 100 * float((r[r.segment == FULL].more > EPS).mean()), float(r.groupby("segment").more.median()[list(PERIODS)].min())
    main = q.loc["high"]
    return pd.DataFrame([dict(question=1, gate="不是碰巧", value=beaten, second=np.nan, passed=beaten >= BEATEN),
                         dict(question=1, gate="換名單也有用", value=share, second=worst, passed=share >= MANY and worst >= -EPS),
                         dict(question=2, gate="多數順序賺更多，倒過來更差", value=main.better[FULL], second=q.more[("reverse", FULL)], passed=main.better[FULL] >= SHARE and q.more[("reverse", FULL)] < -EPS),
                         dict(question=2, gate="三個時期都沒有少賺", value=main.more[list(PERIODS)].min(), second=np.nan, passed=(main.more[list(PERIODS)] >= -EPS).all()),
                         dict(question=2, gate="回檔沒有變深", value=main.mdd_gap[list(PERIODS)].min(), second=np.nan, passed=(main.mdd_gap[list(PERIODS)] >= -DEEPER - EPS).all())])


def decision(v):
    first, second = (bool(v[v.question == k].passed.all()) for k in (1, 2))
    return "建議放進前瞻紀錄" if first and second else "不改，記為線索" if first else "不改，買進順序不再測"


def summarize():
    rows, w, x = read("orders_all"), read("labels"), read("lists")
    p = paired(rows)
    save(p, "orders")
    v = verdict(p, w, x)
    save(v.assign(decision=decision(v)), "verdict")
    return p, v, decision(v)


def everything(workers):
    OUT.mkdir(parents=True, exist_ok=True)
    keys = list(reversed(LABEL))
    with ProcessPoolExecutor(workers, initializer=r53.enter, initargs=(r53.SKIP,)) as pool:
        first = [pool.submit(main_accounts, (k, how)) for k in keys for how in ORDERS]
        second = [pool.submit(wrong_labels, (k, a, min(STEP, SETS - a))) for k in keys for a in range(-1, SETS, STEP)]
        third = [pool.submit(lists, (k, kind, a, min(STEP, size - a))) for k in keys for kind, size in dict(random=LISTS, ai=1, **dict.fromkeys(BEFORE, 1)).items() for a in range(0, size, STEP)]
        rows, years, taken = (pd.concat(z, ignore_index=True) for z in zip(*(f.result() for f in first)))
        w, x = (pd.concat([f.result() for f in z], ignore_index=True) for z in (second, third))
    assert (w.groupby("segment").set.nunique() == SETS + 1).all() and (x[x.kind == "random"].groupby("segment").n.nunique() == LISTS).all()
    save(rows, "orders_all")
    save(years.groupby(["order", "year"]).gain.median().unstack(0).reset_index(), "years")
    save(taken, "taken")
    save(w, "labels")
    save(x, "lists")
    save(one_by_one(taken[taken.order == "now"]), "stocks")
    for name, d in zip(("swapped", "changes"), swapped(taken)):
        save(d, name)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["check", "all", "summary"])
    p.add_argument("--workers", type=int, default=6)
    a = p.parse_args()
    if a.stage == "check":
        OUT.mkdir(parents=True, exist_ok=True)
        with ProcessPoolExecutor(a.workers, initializer=r53.enter, initargs=(r53.SKIP,)) as pool:
            one = pool.map(check, [(k, how) for k in reversed(LABEL) for how in ORDERS])
            two = pool.map(extremes, LABEL)
            one, two = pd.DataFrame(one), pd.concat(two, ignore_index=True)
        save(one, "same_as_round_52")
        save(two, "extremes")
        print(one.to_string(index=False), two.to_string(index=False), sep="\n")
    elif a.stage == "all":
        everything(a.workers)
    else:
        for x in summarize():
            print(x if isinstance(x, str) else x.round(2).to_string(index=False), "\n")
