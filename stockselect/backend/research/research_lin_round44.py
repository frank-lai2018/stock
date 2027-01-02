"""Round 44. Sell everything when the market turns weak: does it help, and should it wait a day?
Rules, questions and gates were fixed first in research/lin_round44/design.md. Completed data of round 43; no database writes."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round43 as b43

r11, r12, FULL, PERIODS, LABEL = b43.r11, b43.r12, b43.FULL, b43.PERIODS, b43.LABEL
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round44"
CACHE = b43.CACHE.parent / "lin_round44"
WAYS = ("now", "none", "two", "three", "deep1", "deep2", "half", "drop10")
MAIN, OTHERS = "two", ("three", "deep1", "deep2", "half", "drop10")
N, FEW, SETS, SEED, EPS = 1000, 100, 200, 44, 1e-8


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- the market calendar ----------

def index_returns(m):
    """Daily returns that enter the electronics index: companies on the list that traded enough, as in round 43."""
    liquid = m.b.amt.rolling(20).mean() >= 20e6
    return m.b.c.pct_change(fill_method=None).where(liquid.shift(1, fill_value=False) & m.member)


def index_of(ret, out=None):
    """Equal-weight index; `out` marks companies that are left out of it."""
    x = ret if out is None else np.where(out, np.nan, ret)
    n = np.isfinite(x).sum(axis=1)
    return np.cumprod(1 + np.divide(np.nansum(x, axis=1), n, out=np.zeros(len(x)), where=n > 0))


def calendars(tw, eq):
    """Days after which everything is sold at the next open, for every way of reading the two indexes. Closing prices only."""
    tw, eq = pd.Series(np.asarray(tw)), pd.Series(np.asarray(eq))
    line, mine = tw.rolling(60, min_periods=40).mean(), eq.rolling(60).mean()
    weak = ~(tw > line) & ~(eq > mine)
    row = lambda n: weak.rolling(n).sum().eq(n)
    deep = lambda x: (tw < line * (1 - x)) & (eq < mine * (1 - x))
    drop = ~(tw > line) & (eq / eq.rolling(60).max() - 1 <= -.10)
    out = dict(now=weak, none=weak & False, two=row(2), three=row(3), deep1=deep(.01), deep2=deep(.02), drop10=drop)
    return {k: v.to_numpy(bool) for k, v in out.items()}


def spells(weak, t0=0):
    """First and last day of every run of weak days from t0 on."""
    x = np.r_[False, weak[t0:], False]
    a, z = np.flatnonzero(x[1:] & ~x[:-1]), np.flatnonzero(x[:-1] & ~x[1:]) - 1
    return list(zip(a + t0, z + t0))


# ---------- trades ----------

def prepare(key):
    """Everything the later steps need for one account span: the trades as they would run without any market exit."""
    m = b43.market(key, b43.STEPS[-1])
    ret, now = index_returns(m).to_numpy(), m.bear
    m.bear = np.zeros(len(m.days), bool)
    t, paths = b43.candidates(m)
    base = r12.as_base(t[["i", "j", "stock"]], m.days, dict(zip(m.ids, m.names)))
    CACHE.mkdir(exist_ok=True)
    pd.to_pickle(dict(key=key, days=m.days, t0=m.t0, last=m.last, arrays=m.arrays, close=m.close, tw=m.tw.to_numpy(), ret=ret, now=now, t=t, paths=paths, base=base),
                 CACHE / f"{key}.pkl")
    print(key, len(t), "candidates", flush=True)


@lru_cache(maxsize=2)
def load(key):
    m = SimpleNamespace(**pd.read_pickle(CACHE / f"{key}.pkl"))
    m.eq = index_of(m.ret)
    m.sell = calendars(m.tw, m.eq)
    np.testing.assert_array_equal(m.sell["now"], m.now)
    can = np.where(m.arrays[4], np.arange(len(m.days))[:, None], len(m.days))
    m.can = np.minimum.accumulate(can[::-1], axis=0)[::-1]                          # next day on which a stock can be sold
    return m


def cut(m, t, paths, sell):
    """End every path at the first open at which the stock can be sold after a selling day. Anything the trade did before stays as it was."""
    size, o = len(m.days), m.arrays[0]
    after = np.where(sell, np.arange(size), size)
    after = np.minimum.accumulate(after[::-1])[::-1]
    out, exits, closed = [], t.exit.to_numpy().copy(), t.closed.to_numpy().copy()
    for k, (e, z, j, done, path) in enumerate(zip(t.entry.to_numpy(), t.exit.to_numpy(), t.j.to_numpy(), t.closed.to_numpy(), paths)):
        u = after[e]
        d = m.can[u + 1, j] if u < (z if done else size - 1) else size
        if d < size:
            assert d <= z
            path = path[:d - e + 1].copy()
            path[-1] = o[d, j] * .999 / (o[e, j] * 1.001) - .006
            exits[k], closed[k] = d, True
        out.append(path)
    return t.assign(exit=exits, closed=closed, ret=[p[-1] - 1 for p in out]), out


def halves(first, second):
    """A position sold in two halves; the first one waits as cash until the second is sold."""
    out = []
    for p, q in zip(first, second):
        n = max(len(p), len(q))
        out.append((np.r_[p, np.full(n - len(p), p[-1])] + np.r_[q, np.full(n - len(q), q[-1])]) / 2)
    return out


def run(m, way, sell, rule="Q"):
    """Trades of one rule under one way of leaving the market. `sell` holds the calendars of all ways."""
    if way == "half":
        a, b = run(m, "now", sell, rule), run(m, "two", sell, rule)
        legs = halves(a[1], b[1])
        return a[0].assign(exit=a[0].entry + [len(p) - 1 for p in legs], ret=[p[-1] - 1 for p in legs]), legs
    m.bear = sell[way]
    return b43.trades(m, *cut(m, m.t, m.paths, sell[way]), rule)


def ranks(s, n):
    return 2 * s.layer.to_numpy() + b43.luck(s, n)


def medians(d):
    return d.groupby("segment")[["cagr", "mdd"]].median().reset_index()


# ---------- accounts ----------

def accounts(case):
    """All ways for one span: the baseline with 1,000 orderings, and as a side view E2, the wider stop and other account sizes."""
    key, way = case
    m, rows = load(key), []
    for rule in b43.RULES:
        s, legs = run(m, way, m.sell, rule)
        u = ranks(s, N)
        d, eq, filled = b43.measure(m, s, legs, u)
        rows.append(d.assign(rule=rule, setting="main"))
        if rule == "Q":
            kept = s.assign(taken=filled.mean(axis=0))
            curve = np.median(eq, axis=0)
            rows += [b43.measure(m, s, legs, u[:200], slots)[0].assign(rule=rule, setting=f"slots{slots}") for slots in (5, 20)]
    pd.to_pickle(dict(rows=pd.concat(rows, ignore_index=True).assign(way=way), trades=kept, curve=curve), CACHE / f"done_{key}_{way}.pkl")
    print(key, way, flush=True)


def one_by_one(case):
    """Put one weak spell at a time back to the current rule (for the other ways), or ignore one spell at a time (for the current rule)."""
    key, way = case
    m = load(key)
    now = m.sell["now"]
    s, legs = run(m, "now", m.sell)
    u = ranks(s, FEW)
    ref = b43.measure(m, s, legs, u)[0]
    out = []
    for a, z in [(-1, -1), *spells(now, m.t0)]:
        sell = {k: v.copy() for k, v in m.sell.items()}
        if way == "now":
            sell["now"][a:z + 1] = False
        elif a >= 0:
            sell[way if way != "half" else "two"][a:z + 1] = now[a:z + 1]
        d = b43.measure(m, *run(m, way, sell), u)[0].merge(ref, on=["segment", "seed"], suffixes=("", "_now"))
        d["change"] = d.cagr - d.cagr_now
        out.append(d.groupby("segment").change.median().reset_index().assign(way=way, spell="" if a < 0 else str(m.days[a].date())))
    return pd.concat(out)


def noise(case):
    """The electronics index without a random tenth of the companies: how far do the results move?"""
    key, first, count = case
    m = load(key)
    s, _ = run(m, "now", m.sell)
    u, out = ranks(s, FEW), []
    for n in range(first, first + count):
        rng = np.random.default_rng([SEED, max(n, 0)])
        drop = np.zeros(m.ret.shape[1], bool)
        drop[rng.choice(len(drop), len(drop) // 10, replace=False)] = n >= 0
        sell = calendars(m.tw, index_of(m.ret, drop))
        for way in WAYS:
            if way != "none":
                d = b43.measure(m, *run(m, way, sell), u)[0]
                out.append(medians(d).assign(way=way, set=n, days_changed=int((sell["now"] != m.sell["now"])[m.t0:].sum())))
    return pd.concat(out)


def shifted(weak, t0, by):
    """The first days of all weak spells, moved together by `by` sessions inside the account span."""
    first = np.array([a for a, _ in spells(weak, t0)]) - t0
    out = np.zeros(len(weak), bool)
    out[t0 + (first + by) % (len(weak) - t0)] = True
    return out


def random_dates(case):
    """As many selling days, equally far apart, at the wrong time."""
    key, first, count = case
    m = load(key)
    s, _ = run(m, "now", m.sell)
    u, out = ranks(s, FEW), []
    for n in range(first, first + count):
        by = 0 if n < 0 else int(np.random.default_rng([SEED, 1, n]).integers(20, len(m.days) - m.t0 - 20))
        sell = m.sell | dict(now=shifted(m.sell["now"], m.t0, by))
        out.append(medians(b43.measure(m, *run(m, "now", sell), u)[0]).assign(set=n, moved=by))
    return pd.concat(out)


# ---------- does it reproduce what is known? ----------

def check(case):
    """Every way, every trade: the shortened path equals the day-by-day simulation. And the current rule gives the 1,000 accounts of round 43."""
    key, way = case
    m = load(key)
    if way == "half":
        a, b = [r11.build_paths(m.base, m.arrays, m.close, bear_exit=m.sell[k], horizon=None, gain=None, loss=.20, trail=.15)[1] for k in ("now", "two")]
        slow, fast = halves(a, b), halves(cut(m, m.t, m.paths, m.sell["now"])[1], cut(m, m.t, m.paths, m.sell["two"])[1])
    else:
        slow = r11.build_paths(m.base, m.arrays, m.close, bear_exit=m.sell[way], horizon=None, gain=None, loss=.20, trail=.15)[1]
        fast = cut(m, m.t, m.paths, m.sell[way])[1]
    assert [len(p) for p in slow] == [len(p) for p in fast]
    gap = max(float(np.abs(p - q).max()) for p, q in zip(slow, fast))
    assert gap < 1e-12, (key, way, gap)
    row = dict(account=key, way=way, trades=len(slow), path_gap=gap, sold_by_market=int(sum(len(p) != len(q) for p, q in zip(m.paths, fast))))
    if way == "now":
        old = pd.read_pickle(b43.CACHE / f"done_{key}_{b43.STEPS[-1]}.pkl")["rows"]
        new = pd.read_pickle(CACHE / f"done_{key}_now.pkl")["rows"]
        q = new[new.setting == "main"].merge(old[old.setting == "main"], on=["rule", "segment", "seed"], suffixes=("", "_old"))
        assert len(q) == 3 * N * len(b43.spans_of(key))
        row["account_gap"] = float(np.abs(q[["cagr", "mdd"]].to_numpy() - q[["cagr_old", "mdd_old"]].to_numpy()).max())
        assert row["account_gap"] < 1e-9
    return row


# ---------- every weak spell on its own ----------

def events(key):
    """What the current rule sold in each weak spell, against ignoring just this spell and against waiting one more day. Weighted by how many accounts held it."""
    m = load(key)
    now = m.sell["now"]
    t = pd.read_pickle(CACHE / f"done_{key}_now.pkl")["trades"]
    out, eq, tw = [], m.eq, m.tw
    for a, z in spells(now, m.t0):
        skip = now.copy()
        skip[a:z + 1] = False
        held = ((t.entry <= a) & (t.exit > a)).to_numpy()                                  # open at the close on which the spell starts
        other = {"ignored": run(m, "now", m.sell | dict(now=skip))[0].ret, "waited": run(m, "two", m.sell)[0].ret}
        w = t.taken.to_numpy() * held
        mean = lambda x: 100 * float((w * x).sum() / w.sum()) if w.sum() > 0 else np.nan
        ahead = lambda x, n: 100 * (x[min(a + n, len(x) - 1)] / x[a] - 1)
        out.append(dict(account=key, start=m.days[a].date(), days=z - a + 1, open_at_end=bool(z == len(now) - 1), trades=int(held.sum()), held=float(w.sum()), sold=mean(t.ret.to_numpy()),
                        ignored=mean(other["ignored"].to_numpy()), waited=mean(other["waited"].to_numpy()), taiex_5=ahead(tw, 5), taiex_20=ahead(tw, 20), index_20=ahead(eq, 20)))
    return pd.DataFrame(out)


# ---------- added after the first results, only to explain them ----------

def parked(free, sold):
    """The money of a market exit waits as cash in its slot until the trade would have ended by itself."""
    return [np.r_[q, np.full(len(p) - len(q), q[-1])] for p, q in zip(free, sold)]


def explain(case):
    """Where the gain comes from (the sale itself, or what the freed money buys), in which years, and what the exit did beside the fixed target it was approved with."""
    key, rule = case
    m = load(key)
    (free, paths), (sold, legs) = run(m, "none", m.sell, rule), run(m, "now", m.sell, rule)
    cash, u = parked(paths, legs), ranks(free, N)
    got = dict(none=b43.measure(m, free, paths, u), parked=b43.measure(m, free.assign(ret=[p[-1] - 1 for p in cash]), cash, u), now=b43.measure(m, sold, legs, u))
    for way in ("none", "now"):
        r, p = r11.build_paths(m.base, m.arrays, m.close, bear_exit=m.sell[way], horizon=60, gain=.20, loss=.20)
        t = m.t.assign(entry=r.entry.to_numpy(), exit=r.exit.to_numpy(), closed=r.closed.to_numpy(), ret=[x[-1] - 1 for x in p])
        got["fixed_" + way] = b43.measure(m, *b43.trades(m, t, p, rule), u)
    rows, years, year = [], [], m.days.year.to_numpy()
    for step, a, b in (("sale", "none", "parked"), ("reuse", "parked", "now"), ("both", "none", "now"), ("fixed", "fixed_none", "fixed_now")):
        d = got[b][0].merge(got[a][0], on=["segment", "seed"], suffixes=("", "_before"))
        d = d.assign(change=d.cagr - d.cagr_before, mdd_change=d.mdd - d.mdd_before)
        rows.append(d.groupby("segment")[["cagr_before", "cagr", "change", "mdd_before", "mdd", "mdd_change"]].median().reset_index().assign(rule=rule, step=step, candidates=len(free)))
    for y in range(year[m.t0], year[-1] + 1):
        on = np.flatnonzero((year == y) & (np.arange(len(year)) >= m.t0))
        a, b = (100 * (got[w][1][:, on[-1]] / got[w][1][:, on[0] - 1] - 1) for w in ("none", "now"))
        years.append(dict(rule=rule, year=y, none=np.median(a), now=np.median(b), change=np.median(b - a), better=100 * np.mean(b > a + EPS)))
    return pd.concat(rows), pd.DataFrame(years)


def bought_after(day, key=FULL, within=60):
    """What the accounts bought in the sessions after one spell began: with the current rule, and if just this spell had been ignored."""
    m = load(key)
    a, z = next(x for x in spells(m.sell["now"], m.t0) if str(m.days[x[0]].date()) == day)
    skip = m.sell["now"].copy()
    skip[a:z + 1] = False
    out = []
    for now in (m.sell["now"], skip):
        s, legs = run(m, "now", m.sell | dict(now=now))
        out.append(s.assign(taken=b43.measure(m, s, legs, ranks(s, FEW))[2].mean(axis=0)))
    t = out[0].assign(spell=day, taken_ignored=out[1].taken, ret_ignored=out[1].ret)
    return t[t.entry.between(a + 1, a + within)][["spell", "day", "stock", "name", "taken", "ret", "taken_ignored", "ret_ignored"]]


def in_and_out(o, c, weak, t0):
    """One fund, sold at the next open after a weak day and bought back at the next open after any other day. Slippage 0.1% each way, 0.4% for fees and tax."""
    value, inside, out, sales = 1., False, np.ones(len(c)), 0
    for n in range(t0, len(c)):
        if not weak[n - 1] and not inside:
            units, inside = value / (o[n] * 1.001), True
        elif weak[n - 1] and inside:
            value, inside, sales = units * o[n] * .999 * (1 - .004), False, sales + 1
        out[n] = value = units * c[n] if inside else value
    return out, sales


def fund(key):
    """The same calendar applied to 0050 with dividends."""
    m = load(key)
    e = b43.b40.b.r29.etf(m.days)
    o, c, rows = e.adj_open.ffill().to_numpy(), e.adj_close.to_numpy(), []
    for way in ("none", "now", "two"):
        v, sales = in_and_out(o, c, m.sell[way], m.t0)
        rows += [dict(segment=s, way=way, sales=sales, **{k: b43.pf.seg_metrics(v, m.days, a, z)[k] for k in ("cagr", "mdd")}) for s, a, z in b43.spans_of(key)]
    return pd.DataFrame(rows)


# ---------- summary ----------

def summary_table(d, etf):
    """Median account of every way, and the change against the current rule and against no market exit with the same orderings."""
    rows = []
    key = ["rule", "setting", "segment", "seed"]
    ref = {k: d[d.way == k].set_index(key)[["cagr", "mdd"]] for k in ("now", "none")}
    for (rule, setting, seg, way), x in d.groupby(["rule", "setting", "segment", "way"]):
        x = x.set_index(key)
        row = dict(rule=rule, setting=setting, segment=seg, way=way, cagr=x.cagr.median(), low=x.cagr.quantile(.05), high=x.cagr.quantile(.95), mdd=x.mdd.median(),
                   entries=x.entries.median(), average=x.average.median(), exposure=x.exposure.median())
        for k, name in (("now", "now"), ("none", "none")):
            diff = x[["cagr", "mdd"]] - ref[k].loc[x.index]
            row |= {f"change_{name}": diff.cagr.median(), f"mdd_change_{name}": diff.mdd.median(), f"better_{name}": 100 * (diff.cagr > EPS).mean()}
        rows.append(row)
    return pd.DataFrame(rows).join(etf, on="segment").sort_values(["rule", "setting", "segment", "way"], key=lambda c: c.map({w: n for n, w in enumerate(WAYS)}) if c.name == "way" else c)


def usefulness(s, dates):
    """First question of the design: the current rule against no market exit, and against wrong dates."""
    q = s[(s.rule == "Q") & (s.setting == "main") & (s.way == "now")].set_index("segment")
    shallower = bool((q.mdd_change_none[list(PERIODS)] >= -EPS).all())
    richer = bool(q.change_none[FULL] >= -EPS)
    x = dates[dates.segment == FULL]
    beaten = 100 * float((x[x.set >= 0].cagr < x[x.set < 0].cagr.iloc[0] - EPS).mean())
    return pd.DataFrame([dict(answer="useful" if shallower and richer else "insurance" if shallower else "useless", shallower=shallower, richer=richer, dates_beaten=beaten, timing=beaten > 95)])


def gates(s, single, shaky):
    """Second question: the four conditions for every way that could replace the current rule."""
    q = s[(s.rule == "Q") & (s.setting == "main")].set_index(["way", "segment"])
    wide = shaky[(shaky.set >= 0) & (shaky.segment == FULL)].groupby("way").cagr.agg(lambda x: x.quantile(.95) - x.quantile(.05))
    rows = []
    for way in (MAIN, *OTHERS):
        one = single[(single.way == way) & (single.segment == FULL) & (single.spell != "")]
        worst = one.loc[one.change.idxmin()]
        row = dict(way=way, returns=all(q.change_now[(way, k)] >= -EPS for k in PERIODS), drawdown=all(q.mdd_change_now[(way, k)] >= -1 - EPS for k in PERIODS),
                   single=bool(worst.change >= -EPS), steady=bool(wide[way] <= wide["now"] + EPS), worst_spell=worst.spell, worst_change=worst.change, spread=wide[way], spread_now=wide["now"])
        rows.append(row | dict(passed=row["returns"] and row["drawdown"] and row["single"] and row["steady"]))
    return pd.DataFrame(rows)


def summarize():
    d = pd.concat([pd.read_pickle(CACHE / f"done_{k}_{w}.pkl")["rows"] for k in LABEL for w in WAYS], ignore_index=True)
    s = summary_table(d, b43.benchmark())
    save(s, "accounts")
    parts = {name: pd.concat([pd.read_pickle(p) for p in sorted(CACHE.glob(f"{name}_*.pkl"))], ignore_index=True) for name in ("single", "noise", "dates")}
    for name, x in parts.items():
        save(x, name)
    save(usefulness(s, parts["dates"]), "useful")
    save(gates(s, parts["single"], parts["noise"]), "verdict")
    e = pd.concat([events(k) for k in LABEL])
    save(e, "spells")
    days = []
    for key in LABEL:
        m = load(key)
        days += [dict(account=key, way=w, days=int(v[m.t0:].sum()), spells=len(spells(v, m.t0)), inside_current=bool((~v | m.sell["now"])[m.t0:].all())) for w, v in m.sell.items()]
        curve = pd.DataFrame({w: pd.read_pickle(CACHE / f"done_{key}_{w}.pkl")["curve"] for w in WAYS}, index=m.days).iloc[m.t0 - 1:]
        price = b43.b40.b.r29.etf(m.days).adj_close[curve.index]
        curve["etf"], curve["taiex"] = price / price.iloc[0], m.tw[m.t0 - 1:]
        save(curve.rename_axis("day").reset_index(), f"curve_{key}")
    save(pd.DataFrame(days), "calendars")
    return s


def job(case):
    name, *rest = case
    f = dict(single=one_by_one, noise=noise, dates=random_dates)[name]
    f(tuple(rest)).to_pickle(CACHE / f"{name}_{'_'.join(map(str, rest))}.pkl")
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
            step = 25
            cases = [("noise", k, a, step) for k in reversed(LABEL) for a in range(0, SETS, step)] + [("single", FULL, w) for w in ("now", MAIN, *OTHERS)]
            cases += [("dates", k, a, step + (a < 0)) for k in reversed(LABEL) for a in (-1, *range(step, SETS, step))] + [("noise", k, -1, 1) for k in LABEL]
            list(pool.map(job, cases))
        if stage in ("all", "explain"):
            split, years = zip(*pool.map(explain, [(k, rule) for k in LABEL for rule in ("Q", "E2")]))
            save(pd.concat(split), "split")
            save(pd.concat(years).sort_values(["rule", "year"]), "years")
            save(pd.concat(pool.map(fund, LABEL)), "fund")
            save(pd.concat(pool.map(bought_after, ("2020-10-30", "2025-11-21"))), "bought")      # the two spells whose sale helped the account most
    if stage in ("all", "summary"):
        s = summarize()
        print(s[(s.rule == "Q") & (s.setting == "main")][["segment", "way", "cagr", "mdd", "change_now", "mdd_change_now", "change_none", "mdd_change_none", "etf"]].round(2).to_string(index=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", nargs="?", default="all", choices=["all", "prepare", "accounts", "check", "sets", "explain", "summary"])
    p.add_argument("--workers", type=int, default=6)
    a = p.parse_args()
    main(a.stage, a.workers)
