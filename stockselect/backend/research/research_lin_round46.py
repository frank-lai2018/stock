"""Round 46. Leave the market when TAIEX closes below its neckline (his rule) instead of its season line: is that better?
Definitions, questions and gates were fixed first in research/lin_round46/design.md. Completed data of round 43; no database writes."""
import argparse
import warnings
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round13 as r13
import research_lin_round45 as q45

p, b43, r11, FULL, PERIODS, LABEL, RULES = q45.p, q45.b43, q45.r11, q45.FULL, q45.PERIODS, q45.LABEL, q45.RULES
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round46"
CACHE = p.CACHE.parent / "lin_round46"
MAIN, OTHERS = "neck", ("switch", "bounce", "regain")
WAYS = ("now", "none", MAIN, *OTHERS)                       # the season line, no market exit, and his neckline in four versions
DRAWN = ("close", "near", "late")                           # the main version with the line drawn in another way
AGAIN = "low"                                               # round 45 once more, with the lows of the day
N, FEW, SETS, SEED = 1000, 100, 200, 46


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


def fetch():
    """Highs and lows of the index, from the public table of FinMind."""
    d = pd.DataFrame(b43.fetch.finmind("TaiwanStockPrice", "TAIEX", "2011-01-01", "2026-12-18"))
    save(d.rename(columns=dict(date="day", max="high", min="low"))[["day", "high", "low", "close"]], "taiex")


# ---------- the market ----------

def neckline(low, lo=120, hi=20):
    """The lowest point between 120 and 20 sessions ago; unknown until there are enough sessions."""
    return pd.Series(np.asarray(low, float)).rolling(lo - hi + 1).min().shift(hi).to_numpy()


def rebound(tw, broken, wait=10):
    """Sell from the first rising close after a break on, at the latest ten sessions after it. Nothing is sold when the line is regained before."""
    out = np.zeros(len(tw), bool)
    for a, z in p.spells(broken):
        up = np.flatnonzero(tw[a + 1:z + 1] > tw[a:z])
        out[a + min(up[0] + 1 if len(up) else wait, wait):z + 1] = True
    return out


def waiting(tw, line):
    """From a break until the close is back above the very line that was broken."""
    out, lost = np.zeros(len(tw), bool), None
    for t, (c, x) in enumerate(zip(tw, line)):
        if lost is not None and c > lost:
            lost = None
        if lost is None and c < x:
            lost = x
        out[t] = lost is not None
    return out


def regimes(tw, eq, low):
    """For every way: the days whose signals may be bought, and the days after whose close everything is sold."""
    tw = np.asarray(tw, float)
    above = tw > pd.Series(tw).rolling(60, min_periods=40).mean().to_numpy()
    now = p.calendars(tw, eq)["now"]
    line = neckline(low)
    broken = tw < line
    return dict(now=(above, now), none=(above, np.zeros(len(tw), bool)), neck=(above, broken), switch=(~broken, broken),
                bounce=(above, rebound(tw, broken)), regain=(above & ~waiting(tw, line), broken),
                close=(above, tw < neckline(tw)), near=(above, tw < neckline(low, 60, 10)), late=(above, tw < neckline(low, 120, 10)))


# ---------- trades ----------

def prepare(key):
    """The candidates of every state of the market, and their trades without any market exit."""
    m = b43.market(key, b43.STEPS[-1])
    m.bear = np.zeros(len(m.days), bool)
    t, paths = b43.candidates(m, tw=pd.Series(np.arange(1., len(m.days) + 1), index=m.days))        # an index that only rises is always above its line
    base = b43.r12.as_base(t[["i", "j", "stock"]], m.days, dict(zip(m.ids, m.names)))
    pd.to_pickle(dict(t=t, paths=paths, base=base), CACHE / f"{key}.pkl")
    print(key, len(t), "candidates", flush=True)


@lru_cache(maxsize=2)
def load(key):
    m = SimpleNamespace(**vars(p.load(key)) | pd.read_pickle(CACHE / f"{key}.pkl"))
    x = read("taiex", parse_dates=["day"]).set_index("day").reindex(m.days)
    np.testing.assert_allclose(x.close, m.tw, atol=.011)
    m.low, m.t["k"] = x.low.to_numpy(), np.arange(len(m.t))
    m.ways, m.luck = regimes(m.tw, m.eq, m.low), b43.luck(m.t, N)
    return m


def run(m, buy, sell, rule):
    """Trades of one rule. Signals of a day on which nothing may be bought are left out."""
    s, legs = b43.trades(m, *p.cut(m, m.t, m.paths, sell), rule)
    ok = np.flatnonzero(buy[s.i])
    return s.iloc[ok].reset_index(drop=True), [legs[k] for k in ok]


def order(m, s, n):
    """The same n orderings as in the rounds before; a trade keeps its place in the queue whatever else can be bought."""
    return 2 * s.layer.to_numpy() + m.luck[:n, s.k.to_numpy()]


def account(m, buy, sell, rule, n=FEW):
    s, legs = run(m, buy, sell, rule)
    return b43.measure(m, s, legs, order(m, s, n))[0]


# ---------- accounts ----------

def accounts(case):
    """One way for one span: both rules, 1,000 orderings, and other account sizes as a side view."""
    key, way = case
    m, rows, curves = load(key), [], {}
    for rule in RULES:
        s, legs = run(m, *m.ways[way], rule)
        u = order(m, s, N)
        d, eq, _ = b43.measure(m, s, legs, u)
        curves[rule] = np.median(eq, axis=0)
        rows += [d.assign(rule=rule, setting="main"), *(b43.measure(m, s, legs, u[:200], k)[0].assign(rule=rule, setting=f"slots{k}") for k in (5, 20))]
    pd.to_pickle(dict(rows=pd.concat(rows, ignore_index=True).assign(way=way), curves=curves), CACHE / f"done_{key}_{way}.pkl")
    print(key, way, flush=True)


def episodes(m, buy, sell):
    """Every stretch of days on which TAIEX is not above its season line, or this way does not buy, or sells."""
    return p.spells(~m.ways["now"][0] | ~buy | sell, m.t0)


def put_back(case):
    """The season-line rule again in one episode at a time: does the difference hang on a single event?"""
    key, rule, way = case
    m, out = load(key), []
    (buy, sell), old = m.ways[way], m.ways["now"]
    ref = account(m, *old, rule)
    for a, z in [(-1, -1), *episodes(m, buy, sell)]:
        mixed = [x.copy() for x in (buy, sell)]
        for x, y in zip(mixed, old):
            x[a:z + 1] = y[a:z + 1] if a >= 0 else x[a:z + 1]
        d = account(m, *mixed, rule).merge(ref, on=["segment", "seed"], suffixes=("", "_now"))
        out.append(d.assign(change=d.cagr - d.cagr_now).groupby("segment").change.median().reset_index().assign(rule=rule, way=way, spell="" if a < 0 else str(m.days[a].date())))
    return pd.concat(out)


def dates(case):
    """All selling days moved together to another time; set -1 are the real ones. Only the first day of every stretch sells."""
    key, rule, way, first, count = case
    m, out = load(key), []
    buy, sell = m.ways[way]
    for n in range(first, first + count):
        by = 0 if n < 0 else int(np.random.default_rng([SEED, n]).integers(20, len(m.days) - m.t0 - 20))
        out.append(p.medians(account(m, buy, p.shifted(sell, m.t0, by), rule)).assign(rule=rule, way=way, set=n, moved=by))
    return pd.concat(out)


# ---------- round 45 once more ----------

def standing(close, low, index_low, t):
    """Every stock's lowest point within three sessions of the day of the market's own low, and its lowest close since then."""
    ref = t - 120 + int(np.argmin(index_low[t - 120:t - 19]))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)                                 # stocks without any price
        return np.nanmin(low[max(0, ref - 3):ref + 4], axis=0), np.nanmin(close[ref + 4:t + 1], axis=0)


def weak_by_low(close, low, index_low, when):
    """Round 45's main definition with the lows of the day: weak once a close is at or below the lowest point within three sessions of the day of the market's low."""
    out = np.ones(close.shape, bool)
    for t in np.flatnonzero(when):
        if t >= 120:
            own, after = standing(close, low, index_low, t)
            out[t] = ~(after > own)
    return out


@lru_cache(maxsize=2)
def again(key):
    m = q45.load(key)
    m.weak[AGAIN] = weak_by_low(m.close, m.arrays[2], load(key).low, m.sell["now"])
    return m


def recheck(case):
    key, rule, first, count = case
    m = again(key)
    if count:
        return q45.draws((key, rule, AGAIN, first, count))
    s, legs = q45.run(m, q45.decisions(m, q45.flags(m, AGAIN)), rule)
    d = b43.measure(m, s, legs, p.ranks(s, N))[0].assign(rule=rule, way=AGAIN, setting="main")
    pd.to_pickle(d, CACHE / f"done_{key}_{AGAIN}_{rule}.pkl")
    return q45.put_back((key, rule, AGAIN))


def later(key):
    """Did the stocks that held the low of the day do better afterwards? Added after the results were seen."""
    return q45.aftermath(key, (AGAIN,), again(key))


def leaders(key):
    """Round 13's question again, on all electronics that could be bought: once the market has broken its neckline, do the stocks that kept their own low lead?
    With closing prices as in that round, and with the lows of the day. Added after the results were seen."""
    m, index = b43.market(key, b43.STEPS[-1]), load(key).low
    can = (m.b.amt.rolling(20).mean() >= 20e6).to_numpy() & m.member & m.b.c.notna().to_numpy()
    tw, out = m.tw.to_numpy(), []
    for way, low, line in (("close", m.b.c.to_numpy(), tw), (AGAIN, m.arrays[2], index)):
        rows, last = [], -99
        for t, _ in p.spells(tw < neckline(line), m.t0):
            if t - last >= r13.SPACING:
                last = t
                own, after = standing(m.close, low, line, t)
                rows += [dict(i=t, j=j, stock=m.ids[j], event=m.days[t], group="held" if after[j] > own[j] else "broken") for j in np.flatnonzero(can[t] & np.isfinite(own))]
        for h, rule in ((20, r13.H20), (60, r13.H60)):
            out.append(r13.outcomes(pd.DataFrame(rows), m.arrays, m.days, rule).assign(way=way, horizon=h))
    x = pd.concat(out).groupby(["way", "horizon", "event", "group"]).net.agg(["mean", "size"]).unstack("group")
    x.columns = [f"{a}_{b}" for a, b in x.columns]
    return x.assign(gap=x.mean_held - x.mean_broken).reset_index()


# ---------- does it reproduce what is known? ----------

def check(case):
    """Every trade of every way equals the day-by-day simulation. The signals above the season line, and the accounts of the season line and of no exit, are those of round 44."""
    key, way = case
    m, old = load(key), p.load(key)
    buy, sell = m.ways[way]
    slow, fast = r11.build_paths(m.base, m.arrays, m.close, bear_exit=sell, horizon=None, gain=None, loss=.20, trail=.15)[1], p.cut(m, m.t, m.paths, sell)[1]
    assert [len(x) for x in slow] == [len(x) for x in fast]
    gap = max(float(np.abs(x - y).max()) for x, y in zip(slow, fast))
    keep = np.flatnonzero(m.ways["now"][0][m.t.i])
    pd.testing.assert_frame_equal(m.t.iloc[keep][old.t.columns].reset_index(drop=True).drop(columns="r9_idx"), old.t.drop(columns="r9_idx"))      # but for a running number
    assert gap < 1e-12 and all(np.array_equal(m.paths[k], x) for k, x in zip(keep, old.paths))
    row = dict(account=key, way=way, candidates=len(m.t), known=len(keep), path_gap=gap)
    if way in ("now", "none"):
        a, b = [pd.read_pickle(c / f"done_{key}_{way}.pkl")["rows"] for c in (q45.CACHE, CACHE)]
        d = b.merge(a, on=["rule", "setting", "segment", "seed"], suffixes=("", "_old"))
        assert len(d) == len(a) == len(b)
        row["account_gap"] = float(np.abs(d[["cagr", "mdd"]].to_numpy() - d[["cagr_old", "mdd_old"]].to_numpy()).max())
        assert row["account_gap"] < 1e-9
    return row


# ---------- only to describe ----------

def states(key):
    """Every signal, with nothing but its own selling rules, by the state of the market on the day of the signal."""
    m = load(key)
    above, broken = m.ways["now"][0], m.ways[MAIN][1]
    out = []
    for rule in RULES:
        s = b43.trades(m, m.t, m.paths, rule)[0]
        out.append(s[["i", "stock", "ret", "closed"]].assign(rule=rule, day=m.days[s.i], state=np.where(above[s.i], "above", np.where(broken[s.i], "broken", "held"))))
    return pd.concat(out)


def by_state(x):
    """Average per trade, and one vote for every Thursday."""
    x = x.assign(segment=np.select([x.day.dt.year <= 2016, x.day.dt.year <= 2023], PERIODS[:2], PERIODS[2]), ret=100 * x.ret)
    rows = []
    for seg, d in [*((k, x[x.segment == k]) for k in PERIODS), ("2012-26", x)]:
        for (rule, state), y in d.groupby(["rule", "state"]):
            week = y.groupby("day").ret.mean()
            rows.append(dict(rule=rule, segment=seg, state=state, trades=len(y), weeks=len(week), mean=y.ret.mean(), middle=y.ret.median(), won=100 * (y.ret > 0).mean(), week_mean=week.mean(), week_won=100 * (week > 0).mean()))
    return pd.DataFrame(rows)


def breaks(key):
    """What TAIEX did after every break, and how much earlier the season-line rule had left."""
    m = load(key)
    tw, line, season, rows = m.tw, neckline(m.low), p.spells(m.ways["now"][1], m.t0), []
    for a, z in p.spells(m.ways[MAIN][1], m.t0):
        first = next((s for s, e in season if s <= a <= e), None)
        row = dict(account=key, day=m.days[a].date(), close=tw[a], line=line[a], days=z - a + 1)
        if first is not None:
            row |= dict(season_day=m.days[first].date(), earlier=a - first, season_close=tw[first])
        rows.append(row | {f"after_{h}": 100 * (tw[a + h] / tw[a] - 1) if a + h < len(tw) else np.nan for h in (20, 60, 120)})
    return pd.DataFrame(rows)


def fund(key):
    """The same calendars applied to 0050 with dividends."""
    m, rows = load(key), []
    e = b43.b40.b.r29.etf(m.days)
    for way in ("none", "now", MAIN):
        v, sales = p.in_and_out(e.adj_open.ffill().to_numpy(), e.adj_close.to_numpy(), m.ways[way][1], m.t0)
        rows += [dict(segment=s, way=way, sales=sales, **{k: b43.pf.seg_metrics(v, m.days, a, z)[k] for k in ("cagr", "mdd")}) for s, a, z in b43.spans_of(key)]
    return pd.DataFrame(rows)


def split(case):
    """What the sale itself does when the money waits until the trade would have ended by itself, and what the money earns in new purchases."""
    key, rule = case
    m, rows = load(key), []
    free, paths = run(m, *m.ways["none"], rule)
    u = order(m, free, N)
    start = b43.measure(m, free, paths, u)[0]
    for way in ("now", MAIN):
        sold, legs = run(m, *m.ways[way], rule)
        cash = p.parked(paths, legs)
        middle, end = b43.measure(m, free.assign(ret=[c[-1] - 1 for c in cash]), cash, u)[0], b43.measure(m, sold, legs, u)[0]
        for step, x, y in (("sale", start, middle), ("reuse", middle, end)):
            d = y.merge(x, on=["segment", "seed"], suffixes=("", "_before"))
            rows.append(d.assign(change=d.cagr - d.cagr_before).groupby("segment")[["cagr_before", "cagr", "change"]].median().reset_index().assign(rule=rule, way=way, step=step))
    return pd.concat(rows)


# ---------- summary ----------

def summarize():
    done = {(k, w): pd.read_pickle(CACHE / f"done_{k}_{w}.pkl") for k in LABEL for w in (*WAYS, *DRAWN)}
    rows = pd.concat([*(x["rows"] for x in done.values()), *(pd.read_pickle(CACHE / f"done_{k}_{AGAIN}_{r}.pkl") for k in LABEL for r in RULES)], ignore_index=True)
    s = p.summary_table(rows, b43.benchmark())
    s = s.sort_values("way", key=lambda c: c.map((*WAYS, *DRAWN, AGAIN).index), kind="stable").sort_values(["rule", "setting", "segment"], kind="stable")
    save(s, "accounts")
    parts = {name: pd.concat([pd.read_pickle(f) for f in sorted(CACHE.glob(f"{name}_*.pkl"))], ignore_index=True) for name in ("single", "sets")}
    for name, x in parts.items():
        save(x, name)
    save(q45.gates(s, parts["single"], parts["sets"], (MAIN, *OTHERS, AGAIN)), "verdict")
    for key in LABEL:
        m = load(key)
        c = pd.DataFrame({f"{rule}_{w}": done[(key, w)]["curves"][rule] for rule in RULES for w in WAYS}, index=m.days).iloc[m.t0 - 1:]
        save(c.rename_axis("day").reset_index(), f"curve_{key}")
    return s


def job(case):
    name, *rest = case
    dict(single=put_back, sets=dates, again=recheck)[name](tuple(rest)).to_pickle(CACHE / f"{'sets' if name == 'sets' or name == 'again' and rest[-1] else 'single'}_{'_'.join(map(str, case))}.pkl")
    print(*case, flush=True)


def main(stage, workers):
    OUT.mkdir(exist_ok=True)
    CACHE.mkdir(exist_ok=True)
    keys = list(reversed(LABEL))
    if stage in ("all", "prepare"):
        fetch()
    with ProcessPoolExecutor(workers) as pool:
        if stage in ("all", "prepare"):
            list(pool.map(prepare, keys))
        if stage in ("all", "accounts"):
            list(pool.map(accounts, [(k, w) for k in keys for w in (*WAYS, *DRAWN)]))
        if stage in ("all", "check"):
            save(pd.DataFrame(pool.map(check, [(k, w) for k in keys for w in (*WAYS, *DRAWN)])), "reproduced")
        if stage in ("all", "sets"):
            pairs, step = [(rule, w) for rule in RULES for w in (MAIN, *OTHERS)], 67
            cases = [("single", FULL, *x) for x in pairs] + [("again", k, rule, 0, 0) for k in keys for rule in RULES] + [("sets", FULL, *x, a, step) for x in pairs for a in range(-1, SETS, step)]
            list(pool.map(job, cases + [("again", FULL, rule, a, step) for rule in RULES for a in range(-1, SETS, step)]))
        if stage in ("all", "explain"):
            x = pd.concat(pool.map(states, LABEL), ignore_index=True)
            save(x.drop(columns="i"), "signals")
            save(by_state(x), "states")
            save(pd.concat(pool.map(breaks, LABEL)), "breaks")
            save(pd.concat(pool.map(fund, LABEL)), "fund")
            save(pd.concat(pool.map(split, [(k, r) for k in keys for r in RULES])), "split")
            save(q45.compare(pd.concat(pool.map(later, LABEL), ignore_index=True)), "strong_or_weak")
            save(pd.concat(pool.map(leaders, LABEL)), "leaders")
    if stage in ("all", "summary"):
        s = summarize()
        print(s[s.setting == "main"][["rule", "segment", "way", "cagr", "mdd", "change_now", "mdd_change_now", "etf"]].round(2).to_string(index=False))


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("stage", nargs="?", default="all", choices=["all", "prepare", "accounts", "check", "sets", "explain", "summary"])
    a.add_argument("--workers", type=int, default=6)
    a = a.parse_args()
    main(a.stage, a.workers)
