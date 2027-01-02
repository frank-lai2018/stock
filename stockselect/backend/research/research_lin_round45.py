"""Round 45. When the market turns weak, sell only the weak holdings: better than selling everything?
Definitions, questions and gates were fixed first in research/lin_round45/design.md. Completed data of round 43; no database writes."""
import argparse
import warnings
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_round13 as r13
import research_lin_round44 as p

b43, r11, FULL, PERIODS, LABEL = p.b43, p.r11, p.FULL, p.PERIODS, p.LABEL
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round45"
CACHE = p.CACHE.parent / "lin_round45"
WAYS = ("now", "none", "neck", "line", "loss", "gain20", "behind", "sold")      # sell all, sell nothing, and six kinds of weak stocks
MAIN, OTHERS = "neck", ("line", "loss", "gain20", "behind", "sold")
RULES = ("Q", "E2")
N, FEW, SETS, SEED, EPS = 1000, 100, 200, 45, 1e-8


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- which stocks are weak ----------

def weak_stocks(close, tw, eq, flow, when):
    """Weak or not at the close of every day, for the definitions that need no purchase price. A stock that cannot be shown to be strong is weak.
    The neckline (his rule, as measured in round 13) is worked out on the days in `when` only."""
    c, eq = pd.DataFrame(close), pd.Series(np.asarray(eq))
    out = dict(line=c > c.rolling(60).mean(), behind=(c / c.shift(20)).gt(eq / eq.shift(20), axis=0), sold=pd.DataFrame(flow).rolling(5).sum().shift(1) > 0)
    out = {k: ~v.to_numpy(bool) for k, v in out.items()}
    neck = np.ones(close.shape, bool)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)                                 # stocks without any price
        for t in np.flatnonzero(when):
            if t >= r13.REF_LO:
                ref = t - r13.REF_LO + int(np.argmin(tw[t - r13.REF_LO:t - r13.REF_HI + 1]))
                neck[t] = r13.held_mask(close, t, ref) != 1
    return out | dict(neck=neck)


def prepare(key):
    m = p.load(key)
    big = b43.market(key, b43.STEPS[-1])
    np.testing.assert_array_equal(big.close, m.close)
    CACHE.mkdir(exist_ok=True)
    pd.to_pickle(weak_stocks(m.close, m.tw, m.eq, big.flow, m.sell["now"]), CACHE / f"{key}.pkl")
    print(key, flush=True)


@lru_cache(maxsize=2)
def load(key):
    m = p.load(key)
    m.weak = pd.read_pickle(CACHE / f"{key}.pkl")
    return m


def flags(m, way):
    """For every trade and every day it is held: is the stock weak at the close? A loss is counted after costs, as if it were sold at that close."""
    if way in ("now", "none"):
        return [np.full(len(x), way == "now") for x in m.paths]
    if way in ("loss", "gain20"):
        return [x < (1 if way == "loss" else 1.2) for x in m.paths]
    return [m.weak[way][e:e + len(x), j] for e, j, x in zip(m.t.entry, m.t.j, m.paths)]


# ---------- what is sold in every spell ----------

def last_day(m):
    """The last close after which a sale because of the market still changes anything. A company that left the market is not held after its last price."""
    end = np.where(m.t.closed, m.t.exit, len(m.days) - 1)
    return np.where(m.t.origin == "absent", np.minimum(end, m.last[m.t.j]), end) - 1


def decisions(m, weak):
    """For every weak spell of the market: the trades open at its first close, and for each the first day it counts as weak (-1: never). Sales in earlier spells are not looked at."""
    entry, last, out = m.t.entry.to_numpy(), last_day(m), []
    for a, z in p.spells(m.sell["now"], m.t0):
        idx = np.flatnonzero((entry <= a) & (last >= a))
        day = np.full(len(idx), -1)
        for n, k in enumerate(idx):
            x = weak[k][a - entry[k]:min(z, last[k]) - entry[k] + 1]
            if x.any():
                day[n] = a + x.argmax()
        out.append((idx, day))
    return out


def chosen(m, plan):
    """The first selling day of every trade over all spells; the number of days if there is none."""
    u, last = np.full(len(m.t), len(m.days)), last_day(m)
    for idx, day in plan:
        ok = (day >= 0) & (day <= last[idx])
        u[idx[ok]] = np.minimum(u[idx[ok]], day[ok])
    return u


def trim(m, u):
    """End every path at the first open at which the stock can be sold after its selling day."""
    size, o = len(m.days), m.arrays[0]
    out, exits, closed = list(m.paths), m.t.exit.to_numpy().copy(), m.t.closed.to_numpy().copy()
    entry, j = m.t.entry.to_numpy(), m.t.j.to_numpy()
    for k in np.flatnonzero(u < size):
        d = m.can[u[k] + 1, j[k]]
        if d < size:
            assert d <= exits[k]
            path = out[k][:d - entry[k] + 1].copy()
            path[-1] = o[d, j[k]] * .999 / (o[entry[k], j[k]] * 1.001) - .006
            out[k], exits[k], closed[k] = path, d, True
    return m.t.assign(exit=exits, closed=closed, ret=[x[-1] - 1 for x in out]), out


def run(m, plan, rule):
    return b43.trades(m, *trim(m, chosen(m, plan)), rule)


def members(m, rule):
    return (m.t.core if rule == "E2" else m.t.q >= 2).to_numpy()


def shuffled(plan, mine, rng):
    """As many sales on the same days of every spell, but the stocks are drawn by lot among the trades of the same rule."""
    out = []
    for idx, day in plan:
        own, new = mine[idx], day.copy()
        new[own] = rng.permutation(day[own])
        out.append((idx, new))
    return out


# ---------- accounts ----------

def accounts(case):
    """One way of selling for one span: both rules, 1,000 orderings, and other account sizes as a side view."""
    key, way = case
    m, rows, curves, trades = load(key), [], {}, {}
    plan = decisions(m, flags(m, way))
    for rule in RULES:
        s, legs = run(m, plan, rule)
        u = p.ranks(s, N)
        d, eq, filled = b43.measure(m, s, legs, u)
        curves[rule], trades[rule] = np.median(eq, axis=0), s.assign(taken=filled.mean(axis=0))
        rows += [d.assign(rule=rule, setting="main"), *(b43.measure(m, s, legs, u[:200], k)[0].assign(rule=rule, setting=f"slots{k}") for k in (5, 20))]
    pd.to_pickle(dict(rows=pd.concat(rows, ignore_index=True).assign(way=way), curves=curves, trades=trades), CACHE / f"done_{key}_{way}.pkl")
    print(key, way, flush=True)


def put_back(case):
    """Sell everything in one spell at a time: does the difference hang on a single event?"""
    key, rule, way = case
    m = load(key)
    plan, everything, out = decisions(m, flags(m, way)), decisions(m, flags(m, "now")), []
    s, legs = run(m, everything, rule)
    u = p.ranks(s, FEW)
    ref = b43.measure(m, s, legs, u)[0]
    for n, (a, _) in [(-1, (-1, -1)), *enumerate(p.spells(m.sell["now"], m.t0))]:
        mixed = [everything[k] if k == n else plan[k] for k in range(len(plan))]
        d = b43.measure(m, *run(m, mixed, rule), u)[0].merge(ref, on=["segment", "seed"], suffixes=("", "_now"))
        out.append(d.assign(change=d.cagr - d.cagr_now).groupby("segment").change.median().reset_index().assign(rule=rule, way=way, spell="" if n < 0 else str(m.days[a].date())))
    return pd.concat(out)


def draws(case):
    """Random stocks instead of the weak ones; set -1 is the real choice."""
    key, rule, way, first, count = case
    m = load(key)
    plan, mine, out = decisions(m, flags(m, way)), members(m, rule), []
    u = p.ranks(run(m, plan, rule)[0], FEW)
    for n in range(first, first + count):
        mixed = plan if n < 0 else shuffled(plan, mine, np.random.default_rng([SEED, n]))
        out.append(p.medians(b43.measure(m, *run(m, mixed, rule), u)[0]).assign(rule=rule, way=way, set=n))
    return pd.concat(out)


# ---------- does it reproduce what is known? ----------

def check(case):
    """Every way, every trade: the shortened path equals the day-by-day simulation. Selling all and selling nothing give the accounts of round 44."""
    key, way = case
    m = load(key)
    weak, now = flags(m, way), m.sell["now"]
    t, legs = trim(m, chosen(m, decisions(m, weak)))
    gap = 0.
    for k, q in enumerate(m.t.itertuples()):
        bear = np.zeros(len(m.days), bool)
        span = slice(q.entry, q.entry + len(weak[k]))
        bear[span] = now[span] & weak[k]
        r = r11.outcome_swing(m.arrays, m.close, q.i, q.j, bear_exit=bear, horizon=None, gain=None, loss=.20, trail=.15)
        end, value = (r["exit_i"], 1 + r["net"] / 100) if r["status"] == "closed" else (len(m.days) - 1, m.close[-1, q.j] * .999 / r["buy"] - .006)
        assert end == t.exit.iat[k] == q.entry + len(legs[k]) - 1 and (r["status"] == "closed") == t.closed.iat[k], (key, way, k)
        gap = max(gap, abs(value - legs[k][-1]))
    assert gap < 1e-12, (key, way, gap)
    row = dict(account=key, way=way, trades=len(t), path_gap=gap, sold_by_market=int(sum(len(a) != len(b) for a, b in zip(m.paths, legs))))
    if way in ("now", "none"):
        old, new = [pd.read_pickle(c / f"done_{key}_{way}.pkl")["rows"] for c in (p.CACHE, CACHE)]
        q = new[new.setting == "main"].merge(old[old.setting == "main"], on=["rule", "segment", "seed"], suffixes=("", "_old"))
        assert len(q) == len(RULES) * N * len(b43.spans_of(key))
        row["account_gap"] = float(np.abs(q[["cagr", "mdd"]].to_numpy() - q[["cagr_old", "mdd_old"]].to_numpy()).max())
        assert row["account_gap"] < 1e-9
    return row


# ---------- are the strong ones really stronger? ----------

def aftermath(key, ways=None, m=None):
    """Price change of strong and weak holdings after the first day of every spell, from the next open to the close 20 and 60 sessions later, whatever the account did."""
    m, rows = m or load(key), []
    o, size = m.arrays[0], len(m.days)
    for rule in RULES:
        mine = members(m, rule)
        for way in ways or (MAIN, *OTHERS):
            for (a, _), (idx, day) in zip(p.spells(m.sell["now"], m.t0), decisions(m, flags(m, way))):
                own, j = mine[idx], m.t.j.to_numpy()[idx]
                row = dict(account=key, rule=rule, way=way, start=m.days[a].date())
                for h in (20, 60):
                    if a + h < size:
                        x = 100 * (m.close[a + h, j] / o[a + 1, j] - 1)
                        good = own & np.isfinite(x)
                        row |= {f"strong_{h}": x[good & (day != a)].mean() if (good & (day != a)).any() else np.nan, f"weak_{h}": x[good & (day == a)].mean() if (good & (day == a)).any() else np.nan}
                rows.append(row | dict(strong=int((own & (day != a)).sum()), weak=int((own & (day == a)).sum())))
    return pd.DataFrame(rows)


def compare(e):
    """One vote for every spell with both kinds of stocks."""
    rows = []
    for (rule, way), x in e.reset_index(drop=True).groupby(["rule", "way"], sort=False):
        row = dict(rule=rule, way=way)
        for h in (20, 60):
            d = (x[f"strong_{h}"] - x[f"weak_{h}"]).dropna()
            row |= {f"spells_{h}": len(d), f"better_{h}": int((d > 0).sum()), f"gap_{h}": d.mean(), f"strong_{h}": x.loc[d.index, f"strong_{h}"].mean(), f"weak_{h}": x.loc[d.index, f"weak_{h}"].mean()}
        rows.append(row)
    return pd.DataFrame(rows)


def split(case):
    """An explanation added after the results were seen: what the sale itself does when the money waits until the trade would have ended by itself, and what the money earns in new purchases."""
    key, way = case
    m, rows = load(key), []
    plans = [decisions(m, flags(m, w)) for w in ("none", way)]
    for rule in RULES:
        (free, paths), (sold, legs) = (run(m, x, rule) for x in plans)
        cash, u = p.parked(paths, legs), p.ranks(free, N)
        got = [b43.measure(m, t, x, u)[0] for t, x in ((free, paths), (free.assign(ret=[c[-1] - 1 for c in cash]), cash), (sold, legs))]
        for step, before, after in (("sale", got[0], got[1]), ("reuse", got[1], got[2])):
            d = after.merge(before, on=["segment", "seed"], suffixes=("", "_before"))
            d = d.assign(change=d.cagr - d.cagr_before, mdd_change=d.mdd - d.mdd_before)
            rows.append(d.groupby("segment")[["cagr_before", "cagr", "change", "mdd_change"]].median().reset_index().assign(rule=rule, way=way, step=step))
    print("split", key, way, flush=True)
    return pd.concat(rows)


# ---------- summary ----------

def all_sold(rows):
    """Selling everything, with the few orderings the lots are drawn with."""
    return rows[(rows.way == "now") & (rows.setting == "main") & (rows.segment == FULL) & (rows.seed < FEW)].groupby("rule").cagr.median()


def gates(s, single, draw, ways=(MAIN, *OTHERS)):
    """The four conditions, for both rules and every kind of weak."""
    rows = []
    for rule in RULES:
        q = s[(s.rule == rule) & (s.setting == "main")].set_index(["way", "segment"])
        for way in ways:
            one = single[(single.rule == rule) & (single.way == way) & (single.segment == FULL) & (single.spell != "")]
            x = draw[(draw.rule == rule) & (draw.way == way) & (draw.segment == FULL)]
            worst, real, lots = one.loc[one.change.idxmin()], x[x.set < 0].cagr.iloc[0], x[x.set >= 0].cagr
            beaten = 100 * float((lots < real - EPS).mean())
            row = dict(rule=rule, way=way, returns=all(q.change_now[(way, k)] >= -EPS for k in PERIODS), drawdown=all(q.mdd_change_now[(way, k)] >= -1 - EPS for k in PERIODS),
                       single=bool(worst.change >= -EPS), sharp=beaten > 95, worst_spell=worst.spell, worst_change=worst.change, real=real, drawn=lots.median(), beaten=beaten)
            rows.append(row | dict(passed=row["returns"] and row["drawdown"] and row["single"] and row["sharp"]))
    return pd.DataFrame(rows)


def summarize():
    done = {(k, w): pd.read_pickle(CACHE / f"done_{k}_{w}.pkl") for k in LABEL for w in WAYS}
    rows = pd.concat([x["rows"] for x in done.values()], ignore_index=True)
    s = p.summary_table(rows, b43.benchmark())
    s = s.sort_values("way", key=lambda c: c.map(WAYS.index), kind="stable").sort_values(["rule", "setting", "segment"], kind="stable")
    save(s, "accounts")
    parts = {name: pd.concat([pd.read_pickle(f) for f in sorted(CACHE.glob(f"{name}_*.pkl"))], ignore_index=True) for name in ("single", "draws")}
    for name, x in parts.items():
        save(x, name)
    save(gates(s, parts["single"], parts["draws"]).assign(everything=lambda v: v.rule.map(all_sold(rows))), "verdict")
    e = pd.concat([aftermath(k) for k in LABEL], ignore_index=True)
    save(e, "aftermath")
    save(compare(e), "strong_or_weak")
    for key in LABEL:
        m = load(key)
        c = pd.DataFrame({f"{rule}_{w}": done[(key, w)]["curves"][rule] for rule in RULES for w in WAYS}, index=m.days).iloc[m.t0 - 1:]
        save(c.rename_axis("day").reset_index(), f"curve_{key}")
    return s


def job(case):
    name, *rest = case
    dict(single=put_back, draws=draws)[name](tuple(rest)).to_pickle(CACHE / f"{name}_{'_'.join(map(str, rest))}.pkl")
    print(*case, flush=True)


def main(stage, workers):
    OUT.mkdir(exist_ok=True)
    CACHE.mkdir(exist_ok=True)
    with ProcessPoolExecutor(workers) as pool:
        if stage in ("all", "prepare"):
            list(pool.map(prepare, LABEL))
        if stage in ("all", "accounts"):
            list(pool.map(accounts, [(k, w) for k in reversed(LABEL) for w in WAYS]))
        if stage in ("all", "check"):
            save(pd.DataFrame(pool.map(check, [(k, w) for k in reversed(LABEL) for w in WAYS])), "reproduced")
        if stage in ("all", "sets"):
            pairs, step = [(rule, w) for rule in RULES for w in (MAIN, *OTHERS)], 67
            cases = [("draws", FULL, *x, a, step) for x in pairs for a in range(-1, SETS, step)] + [("single", FULL, *x) for x in pairs] + [("draws", "2012-16", *x, -1, SETS + 1) for x in pairs]
            list(pool.map(job, cases))
        if stage in ("all", "explain"):
            save(pd.concat(pool.map(split, [(k, w) for k in reversed(LABEL) for w in WAYS if w != "none"])), "split")
    if stage in ("all", "summary"):
        s = summarize()
        print(s[s.setting == "main"][["rule", "segment", "way", "cagr", "mdd", "change_now", "mdd_change_now", "etf"]].round(2).to_string(index=False))


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("stage", nargs="?", default="all", choices=["all", "prepare", "accounts", "check", "sets", "explain", "summary"])
    a.add_argument("--workers", type=int, default=6)
    a = a.parse_args()
    main(a.stage, a.workers)
