"""Round 47. The official strategy earned more with his neckline than with the season line: is it the rule, or a list that was put together with hindsight?
Definitions, questions and gates were fixed first in research/lin_round47/design.md. Completed data of round 43; no database writes."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_round46 as q46

p, b43, FULL, PERIODS, LABEL = q46.p, q46.b43, q46.FULL, q46.PERIODS, q46.LABEL
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round47"
CACHE = p.CACHE.parent / "lin_round47"
WAYS = ("now", "neck")                                      # sell everything by the season line, or by his neckline
BEFORE = ("amount", "rise")                                 # lists that could be chosen before every year
SINGLE = ("ai", *BEFORE, "winners", "all")
DRAWN = dict(random=500, others=200, tenth=200, quarter=200, half=200)
SHARE = dict(tenth=.10, quarter=.25, half=.50)
SIDE = ("others", *SHARE)                                   # only to describe
TOP, LOOK, FEW, STEP, SEED = 150, 120, 100, 25, 47


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- lists ----------

def best(value, allowed, top=TOP):
    """The columns with the highest values; unknown values and stocks that are not allowed never count."""
    v = np.where(allowed & np.isfinite(value), value, -np.inf)
    first = np.argsort(-v, kind="stable")[:top]
    return first[np.isfinite(v[first])]


def before(days, amount, close, member, t0):
    """For every year of the account: the electronics with the most money traded, and those that rose most, in the 120 sessions before the year began."""
    out, year = [], days.year.to_numpy()
    for y in sorted(set(year[t0:])):
        z = int(np.flatnonzero(year < y)[-1]) + 1
        a = z - LOOK
        with np.errstate(invalid="ignore", divide="ignore"):
            value = dict(amount=np.nan_to_num(amount[a:z]).mean(axis=0), rise=close[z - 1] / close[a] - 1)
        out += [(kind, y, j) for kind in BEFORE for j in best(value[kind], member[z - 1])]
    return pd.DataFrame(out, columns=["kind", "year", "j"])


def winners(close, member, t0):
    """With the answer in hand: the electronics that rose most over the whole account."""
    x = pd.DataFrame(close[t0 - 1:])
    return best((x.ffill().iloc[-1] / x.bfill().iloc[0] - 1).to_numpy(), member[t0:].any(axis=0))


def prepare(key):
    """The lists that do not depend on any draw, as columns of the price table."""
    m = b43.market(key, b43.STEPS[-1])
    close = m.b.c.to_numpy()
    x = before(m.days, m.b.amt.to_numpy(), close, m.member, m.t0)
    x = pd.concat([x, pd.DataFrame(dict(kind="winners", year=0, j=winners(close, m.member, m.t0)))], ignore_index=True)
    return x.assign(account=key, stock=m.ids[x.j])


def draw(stock, target, rng):
    """Stocks one after another at random, until they bring as many signals as asked for. Returns the places of their signals."""
    names, size = np.unique(stock, return_counts=True)
    turn = rng.permutation(len(names))
    take = turn[:np.searchsorted(np.cumsum(size[turn]), target) + 1]
    return np.flatnonzero(np.isin(stock, names[take]))


def signals_of(m, kind, n=0):
    """The signals one list may buy."""
    t = m.free[0]
    core, stock = t.core.to_numpy(), t.stock.to_numpy()
    if kind == "ai":
        return np.flatnonzero(core)
    if kind == "all":
        return np.arange(len(t))
    if kind == "winners":
        return np.flatnonzero(t.j.isin(m.members[m.members.kind == kind].j))
    if kind in BEFORE:
        x = m.members[m.members.kind == kind]
        return np.flatnonzero(pd.MultiIndex.from_arrays([t.day.dt.year, t.j]).isin(pd.MultiIndex.from_frame(x[["year", "j"]])))
    rng = np.random.default_rng([SEED, list(DRAWN).index(kind), list(LABEL).index(m.key), n])
    if kind == "others":
        rest = np.flatnonzero(~core)
        return rest[draw(stock[rest], core.sum(), rng)]
    return draw(stock, core.sum() if kind == "random" else SHARE[kind] * len(t), rng)


# ---------- accounts ----------

@lru_cache(maxsize=2)
def load(key):
    """Every signal above the season line, and its trade: left alone, sold with the market in either way, and with that money parked until it would have ended by itself."""
    m = q46.load(key)
    buy = m.ways["now"][0]
    assert np.array_equal(buy, m.ways["neck"][0])
    ok = np.flatnonzero(buy[m.t.i])
    t, paths = m.t.iloc[ok].reset_index(drop=True).assign(layer=0), [m.paths[k] for k in ok]
    m.free = b43.close_out(m, t, paths)
    m.sold = {way: b43.close_out(m, *p.cut(m, t, paths, m.ways[way][1])) for way in WAYS}
    m.cash = {}
    for way in WAYS:
        cash = p.parked(m.free[1], m.sold[way][1])
        m.cash[way] = m.free[0].assign(ret=[c[-1] - 1 for c in cash]), cash
    m.turn = m.luck[:, t.k.to_numpy()]
    x = read("members", dtype=dict(stock=str))
    m.members = x[x.account == key]
    return m


def figures(m, equity):
    """Yearly return and deepest fall of every account in every period; the same as in all rounds before, for many accounts at once."""
    out = []
    for seg, a, z in b43.spans_of(m.key):
        lo, hi = m.days.searchsorted(pd.to_datetime([a, z]))
        x = equity[:, lo - 1:hi] / equity[:, [lo - 1]]
        years = (m.days[hi - 1] - m.days[lo - 1]).days / 365.25
        out.append(pd.DataFrame(dict(segment=seg, seed=np.arange(len(x)), cagr=100 * (x[:, -1] ** (1 / years) - 1), mdd=100 * (x / np.maximum.accumulate(x, axis=1) - 1).min(axis=1))))
    return pd.concat(out).set_index(["segment", "seed"])


def account(m, trades, idx, layer=0, n=FEW):
    """One list with one kind of trades; the buying order is the one of the rounds before."""
    t, paths = trades
    return figures(m, b43.book(t.iloc[idx].reset_index(drop=True), [paths[k] for k in idx], 2 * layer + m.turn[:n, idx], m.t0, len(m.days), b43.SLOTS, np.ones(len(idx), bool))[0])


def compare(m, idx, why=True):
    """What his rule adds to one list, order by order. why: also what the sale does by itself, and what the freed money earns."""
    sold, t = {w: account(m, m.sold[w], idx) for w in WAYS}, m.free[0].iloc[idx]
    x = pd.DataFrame(dict(more=sold["neck"].cagr - sold["now"].cagr, deeper=sold["neck"].mdd - sold["now"].mdd))
    for w in WAYS:
        x[w], x[w + "_mdd"] = sold[w].cagr, sold[w].mdd
    if why:
        free = account(m, m.free, idx)
        x["none"], x["none_mdd"] = free.cagr, free.mdd
        for w in WAYS:
            cash = account(m, m.cash[w], idx).cagr
            x["sale_" + w], x["reuse_" + w] = cash - free.cagr, sold[w].cagr - cash
    x = x.groupby("segment").median()
    for seg, a, z in b43.spans_of(m.key):
        inside = t.day.between(a, z, inclusive="left")
        x.loc[seg, ["signals", "stocks", "own"]] = inside.sum(), t[inside].stock.nunique(), 100 * t[inside].ret.mean()
    return x.reset_index()


def work(case):
    key, kind, first, count = case
    m = load(key)
    out = pd.concat([compare(m, signals_of(m, kind, n), kind not in SIDE).assign(kind=kind, n=n) for n in range(first, first + count)])
    print(*case, flush=True)
    return out


# ---------- does it reproduce what is known? ----------

def check(key):
    """The AI list with its priorities is the official strategy of round 46, order by order. The lists contain what they should."""
    m = load(key)
    idx = signals_of(m, "ai")
    rows = []
    for way in WAYS:
        old = pd.read_pickle(q46.CACHE / f"done_{key}_{way}.pkl")["rows"]
        old = old[(old.rule == "E2") & (old.setting == "main") & (old.seed < FEW)].set_index(["segment", "seed"])[["cagr", "mdd"]]
        new = account(m, m.sold[way], idx, m.sold[way][0].seeded.to_numpy()[idx])
        gap = float((new - old.loc[new.index]).abs().to_numpy().max())
        assert len(new) == len(old) and gap < 1e-9
        rows.append(dict(account=key, what=f"official_{way}", size=len(idx), gap=gap))
    t = m.free[0]
    size = t.groupby("stock").size()
    for kind, lists in DRAWN.items():
        target = SHARE[kind] * len(t) if kind in SHARE else len(idx)
        for n in range(lists):
            x = signals_of(m, kind, n)
            names = t.stock.iloc[x].unique()
            assert len(x) == size[names].sum() and target <= len(x) < target + size.max() and not (kind == "others" and t.core.iloc[x].any())
        rows.append(dict(account=key, what=kind, size=target, gap=0.))
    return pd.DataFrame(rows)


# ---------- answers ----------

def summary(x):
    """Every kind of list and period: the middle of all its lists, the range of nine in ten, and how many do better with his rule."""
    rows = []
    for (kind, seg), d in x.groupby(["kind", "segment"]):
        rows.append(dict(kind=kind, segment=seg, lists=len(d), better=100 * (d.more > 0).mean(), low=d.more.quantile(.05), high=d.more.quantile(.95),
                         **d[["more", "deeper", "now", "neck", "none", "now_mdd", "neck_mdd", "none_mdd", "sale_now", "reuse_now", "sale_neck", "reuse_neck", "signals", "stocks", "own"]].median()))
    out = pd.DataFrame(rows)
    ai = x[x.kind == "ai"].set_index("segment").more
    beaten = {seg: 100 * (d.more < ai[seg]).mean() for seg, d in x[x.kind == "random"].groupby("segment")}
    out["ai_beats"] = np.where(out.kind == "random", out.segment.map(beaten), np.nan)
    return out.sort_values(["kind", "segment"], key=lambda c: c.map([*SINGLE, *DRAWN].index) if c.name == "kind" else c)


def verdict(s):
    """The four conditions of the design."""
    q = s.set_index(["kind", "segment"])
    r, periods = q.loc["random"], list(PERIODS)
    return pd.DataFrame([
        dict(what="share", value=r.better[FULL], passed=r.better[FULL] >= 80),
        dict(what="periods", value=r.more[periods].min(), passed=(r.more[periods] > 0).all()),
        dict(what="before", value=min(q.more[(k, FULL)] for k in BEFORE), passed=all(q.more[(k, FULL)] > 0 for k in BEFORE)),
        dict(what="drawdown", value=r.deeper[periods].min(), passed=(r.deeper[periods] >= -1).all())])


def groups(x, parts=5):
    """The random lists in five groups, from those whose stocks did worst by themselves to those that did best."""
    d = x[(x.kind == "random") & (x.segment == FULL)]
    d = d.assign(group=pd.qcut(d.own.rank(method="first"), parts, labels=False) + 1)
    return d.groupby("group").agg(lists=("more", "size"), own=("own", "median"), more=("more", "median"), better=("more", lambda v: 100 * (v > 0).mean()),
                                  now=("now", "median"), neck=("neck", "median"), sale_now=("sale_now", "median"), reuse_now=("reuse_now", "median")).reset_index()


def main(stage, workers):
    OUT.mkdir(exist_ok=True)
    CACHE.mkdir(exist_ok=True)
    keys = list(reversed(LABEL))
    with ProcessPoolExecutor(workers) as pool:
        if stage in ("all", "prepare"):
            save(pd.concat(pool.map(prepare, keys)), "members")
        if stage in ("all", "check"):
            save(pd.concat(pool.map(check, keys)), "reproduced")
        if stage in ("all", "lists"):
            cases = [(k, kind, a, min(STEP, size - a)) for k in keys for kind, size in {**DRAWN, **dict.fromkeys(SINGLE, 1)}.items() for a in range(0, size, STEP)]
            pd.concat(pool.map(work, cases), ignore_index=True).to_pickle(CACHE / "lists.pkl")
    if stage in ("all", "summary"):
        x = pd.read_pickle(CACHE / "lists.pkl")
        s = summary(x)
        save(x, "lists")
        save(s, "summary")
        save(verdict(s), "verdict")
        save(groups(x), "groups")
        print(s[["kind", "segment", "lists", "better", "low", "more", "high", "deeper", "now", "neck", "signals", "own", "ai_beats"]].round(2).to_string(index=False))
        print(verdict(s).to_string(index=False), groups(x).round(2).to_string(index=False), sep="\n")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("stage", nargs="?", default="all", choices=["all", "prepare", "check", "lists", "summary"])
    a.add_argument("--workers", type=int, default=6)
    a = a.parse_args()
    main(a.stage, a.workers)
