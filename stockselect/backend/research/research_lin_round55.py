"""Round 55. When the market turns weak, keep the holdings that have gained 20%: a good rule, or the work of a list that was put together with hindsight?
Definitions, questions and gates were fixed first in research/lin_round55/design.md. Corrected data of round 53; no database writes, and the official strategy stays as it is."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_round53 as r53

b43, r45, r47, FULL, PERIODS, LABEL, EPS = r53.b43, r53.r45, r53.r47, r53.FULL, r53.PERIODS, r53.LABEL, r53.EPS
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round55"
MAIN, OTHERS = 20, (10, 15, 25, 30)                                     # percent a holding must have gained to be kept
MARKS = tuple(sorted((MAIN, *OTHERS)))
BEFORE = r47.BEFORE                                                     # lists that could be chosen before every year
N, FEW, LISTS, STEP = 1000, 100, 500, 25
MANY, DEEPER, PARTS = 80, 1, 5                                          # percent of the random lists; points of drawdown; groups of lists


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- trades ----------

def kept(w, gain):
    """Every trade if a weak market sells only what has gained less than this many percent after costs, at the closes of the weak days."""
    weak = [x < 1 + gain / 100 for x in w.paths]
    return b43.close_out(w, *r45.trim(w, r45.chosen(w, r45.decisions(w, weak))))


@lru_cache(maxsize=2)
def load(key):
    """The signals and lists of round 47 with the trades of every threshold. Only inside the corrected world of round 53."""
    m, w = r47.load(key), r45.load(key)
    assert len(w.t) == len(m.free[0]) and (w.t[["i", "j"]].to_numpy() == m.free[0][["i", "j"]].to_numpy()).all()
    m.kept = {g: kept(w, g) for g in MARKS}
    return m


def ways(m):
    """Sell everything, or keep what has gained enough."""
    return {"now": m.sold["now"], **m.kept}


# ---------- accounts ----------

def official(key):
    """The official strategy, its core stocks first, 1,000 orderings: every account, every year, and what every signal earned."""
    m = load(key)
    idx = r47.signals_of(m, "ai")
    core, year = m.free[0].seeded.to_numpy()[idx], m.days.year.to_numpy()
    rows, years, taken = [], [], m.free[0].iloc[idx][["day", "stock", "name"]].assign(account=key)
    for way, (t, paths) in ways(m).items():
        s = t.iloc[idx].reset_index(drop=True)
        eq, filled = b43.book(s, [paths[k] for k in idx], 2 * core + m.turn[:N, idx], m.t0, len(m.days), b43.SLOTS, np.ones(len(idx), bool))[:2]
        rows.append(r47.figures(m, eq).reset_index().assign(way=way))
        for y in range(year[m.t0], year[-1] + 1):
            on = np.flatnonzero((year == y) & (np.arange(len(year)) >= m.t0))
            years.append(pd.DataFrame(dict(way=way, year=y, seed=np.arange(N), gain=100 * (eq[:, on[-1]] / eq[:, on[0] - 1] - 1))))
        taken = taken.assign(**{f"taken_{way}": filled.mean(axis=0), f"ret_{way}": 100 * s.ret.to_numpy(), f"exit_{way}": m.days[s.exit]})
    return pd.concat(rows), pd.concat(years), taken


def lists(case):
    """One kind of list, every threshold against selling everything, ordering by ordering."""
    key, kind, first, count = case
    m, out = load(key), []
    for n in range(first, first + count):
        idx = r47.signals_of(m, kind, n)
        got, t = {way: r47.account(m, trades, idx) for way, trades in ways(m).items()}, m.free[0].iloc[idx]
        now = got.pop("now")
        for way, x in got.items():
            d = pd.DataFrame(dict(now=now.cagr, kept=x.cagr, more=x.cagr - now.cagr, now_mdd=now.mdd, kept_mdd=x.mdd, deeper=x.mdd - now.mdd)).groupby("segment").median()
            for seg, a, z in b43.spans_of(key):
                d.loc[seg, "own"] = 100 * t[t.day.between(a, z, inclusive="left")].ret.mean()
            out.append(d.reset_index().assign(kind=kind, n=n, mark=way))
    print(*case, flush=True)
    return pd.concat(out)


# ---------- does it give back what is known? ----------

def check(key):
    """The official strategy is the one in the corrected rerun of round 45, account by account. A mark nobody reaches sells everything; one that everybody has sells nothing."""
    m, w = load(key), r45.load(key)
    rows, old = official(key)[0], {way: pd.read_pickle(r45.CACHE / f"done_{key}_{name}.pkl")["rows"] for way, name in (("now", "now"), (MAIN, "gain20"))}
    out = dict(account=key)
    for way, d in old.items():
        d = d[(d.rule == "E2") & (d.setting == "main")].set_index(["segment", "seed"])[["cagr", "mdd"]]
        mine = rows[rows.way == way].set_index(["segment", "seed"])[["cagr", "mdd"]].loc[d.index]
        out[f"accounts_{way}"], out[f"gap_{way}"] = len(d), float((mine - d).abs().to_numpy().max())
    for name, gain, like in (("all", np.inf, m.sold["now"]), ("nothing", -np.inf, m.free)):
        t, paths = kept(w, gain)
        assert [len(x) for x in paths] == [len(x) for x in like[1]] and (t.exit.to_numpy() == like[0].exit.to_numpy()).all()
        out[f"gap_{name}"] = max(float(np.abs(x - y).max()) for x, y in zip(paths, like[1]))
    return out


# ---------- answers ----------

def paired(rows):
    """The official strategy: every threshold against selling everything, ordering by ordering."""
    now = rows[rows.way == "now"].set_index(["segment", "seed"])
    out = []
    for (way, seg), d in rows.groupby(["way", "segment"], sort=False):
        d = d.set_index(["segment", "seed"])
        a, b = d.cagr - now.cagr.loc[d.index], d.mdd - now.mdd.loc[d.index]
        out.append(dict(way=way, segment=seg, cagr=d.cagr.median(), mdd=d.mdd.median(), more=a.median(), better=100 * (a > EPS).mean(), deeper=b.median()))
    return pd.DataFrame(out)


def summary(x):
    """Every kind of list, period and threshold: the middle of all its lists, and how many do better if the gainers are kept."""
    g = x.groupby(["kind", "mark", "segment"], sort=False)
    return g[["now", "kept", "more", "now_mdd", "kept_mdd", "deeper", "own"]].median().assign(lists=g.size(), better=100 * g.more.apply(lambda v: (v > EPS).mean()), low=g.more.quantile(.05), high=g.more.quantile(.95)).reset_index()


def verdict(p, s):
    """The five conditions of the design. p: the official strategy, s: the lists."""
    own, q = p[(p.way != "now") & (p.segment == FULL)].assign(way=lambda d: d.way.astype(int)).set_index("way").more, s[s.mark == MAIN].set_index(["kind", "segment"])
    r, eras = q.loc["random"], list(PERIODS)
    return pd.DataFrame([dict(gate="八成的隨機名單", value=r.better[FULL], passed=r.better[FULL] >= MANY), dict(gate="三個時期都是正的", value=r.more[eras].min(), passed=(r.more[eras] > EPS).all()),
                         dict(gate="兩份事前名單", value=min(q.more[(k, FULL)] for k in BEFORE), passed=all(q.more[(k, FULL)] > EPS for k in BEFORE)),
                         dict(gate="回檔沒有變深", value=r.deeper[eras].min(), passed=(r.deeper[eras] >= -DEEPER - EPS).all()), dict(gate="別的門檻也行", value=own[list(OTHERS)].min(), passed=(own[list(OTHERS)] > EPS).all())])


def decision(v):
    return "建議放進前瞻紀錄" if v.passed.all() else "放掉，照舊全部賣"


def rank(p, x):
    """How many random lists gain less from the rule than the AI list does. With 100 orderings and without priorities, like the random lists."""
    x = x[x.mark == MAIN]
    ai = x[x.kind == "ai"].set_index("segment").more
    return pd.DataFrame([dict(segment=seg, ai=ai[seg], official=p[(p.way.astype(str) == str(MAIN)) & (p.segment == seg)].more.item(), beaten=100 * (d.more < ai[seg] - EPS).mean()) for seg, d in x[x.kind == "random"].groupby("segment")])


def groups(x):
    """The random lists in five groups, from the ones whose stocks earned least by themselves to the ones that earned most."""
    d = x[(x.kind == "random") & (x.mark == MAIN) & (x.segment == FULL)].sort_values(["own", "n"], kind="stable").reset_index(drop=True)
    d["group"] = np.arange(len(d)) * PARTS // len(d) + 1
    g = d.groupby("group")
    return g[["own", "now", "kept", "more"]].median().assign(lists=g.size(), better=100 * g.more.apply(lambda v: (v > EPS).mean())).reset_index()


def credit(taken):
    """What keeping the gainers added per signal of the AI list, in percent of the account at that time: the changed trade itself, not what was bought with the money."""
    x = taken.assign(change=taken[f"ret_{MAIN}"] - taken.ret_now)
    x = x[x.change.abs() > EPS]                                          # sold on another day; the rest differs by rounding at most
    return x.assign(effect=x.change * x.taken_now / b43.SLOTS, year=x.exit_now.dt.year).sort_values("effect")


def summarize():
    rows, x = read("official"), read("lists")
    p, s = paired(rows), summary(x)
    v = verdict(p, s)
    for name, d in dict(orders=p, summary=s, verdict=v.assign(decision=decision(v)), rank=rank(p, x), groups=groups(x)).items():
        save(d, name)
    return p, s, v, rank(p, x), groups(x), decision(v)


def everything(workers):
    OUT.mkdir(parents=True, exist_ok=True)
    keys = list(reversed(LABEL))
    with ProcessPoolExecutor(workers, initializer=r53.enter, initargs=(r53.SKIP,)) as pool:
        first = [pool.submit(official, k) for k in keys]
        second = [pool.submit(lists, (k, kind, a, min(STEP, size - a))) for k in keys for kind, size in dict(random=LISTS, ai=1, **dict.fromkeys(BEFORE, 1)).items() for a in range(0, size, STEP)]
        rows, years, taken = (pd.concat(z, ignore_index=True) for z in zip(*(f.result() for f in first)))
        x = pd.concat([f.result() for f in second], ignore_index=True)
    assert (x[x.kind == "random"].groupby(["segment", "mark"]).n.nunique() == LISTS).all()
    save(rows, "official")
    save(years.assign(way=years.way.astype(str)).groupby(["way", "year"]).gain.median().unstack(0).reset_index(), "years")
    save(x, "lists")
    save(credit(taken), "credit")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["check", "all", "summary"])
    p.add_argument("--workers", type=int, default=6)
    a = p.parse_args()
    if a.stage == "check":
        OUT.mkdir(parents=True, exist_ok=True)
        with ProcessPoolExecutor(min(2, a.workers), initializer=r53.enter, initargs=(r53.SKIP,)) as pool:
            x = pd.DataFrame(pool.map(check, LABEL))
        save(x, "same_as_round_45")
        print(x.to_string(index=False))
    elif a.stage == "all":
        everything(a.workers)
    else:
        for x in summarize():
            print(x if isinstance(x, str) else x.round(2).to_string(index=False), "\n")
