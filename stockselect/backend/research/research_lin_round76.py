"""Round 76. Does the opening price of the morning find more of the stocks 強哥 tells his members to buy?
Rules, questions and gates were fixed first in research/lin_round76/design.md. Data, candidates, purchases and the exam are those of round 74;
new is the opening price of the day of purchase, and nothing else of that day. Row t of every array is the evening of day t; its opening is that of day t + 1."""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
import argparse

import numpy as np
import pandas as pd

import research_lin_round51 as r51
import research_lin_round74 as r74

OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round76"
EVENING = r74.WAYS["no_chips"]
OPENING = dict(open_gap="開盤比昨天收盤高多少", open_above="開在昨天最高價之上", open_peers="同產業平均開盤漲跌")
KEYS = (*EVENING, *OPENING)
assert len(set(KEYS)) == len(KEYS)
LABELS = {**r74.LABELS, **OPENING}
WAY_LABELS = dict(evening="前一晚的名單", learned="甲：加上開盤一起學", simple="乙：50 檔裡開最高的 20 檔")
JUDGED, SIZE, SIZES, LONG, START, QUARTERS, HOT = ("learned", "simple"), r74.SIZE, (5, 10, 20, 30, 50), 50, r74.START, r74.QUARTERS, r74.HOT
SEED, SURE, AROUND, EARLY = 76, .05 / 2, 60, "09:15"
GROUPS = ("近 20 場標過", "更早標過", "從沒標過")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", dtype={"stock": str}, encoding="utf-8-sig", **q)


# ---------- nine o'clock ----------

def openings(last, high, opened, pool, industry):
    """The three conditions of the morning after every evening. opened: opening prices of the morning after, in the row of the evening."""
    with np.errstate(invalid="ignore"):
        gap = opened / last - 1
        above = np.where(np.isfinite(opened) & np.isfinite(high), opened > high, np.nan)
    pool = pool & np.isfinite(gap)
    peers, inside = np.full(gap.shape, np.nan), np.where(pool, gap, 0.)
    for g in np.unique(industry[industry != ""]):
        on = np.flatnonzero(industry == g)
        others = pool[:, on].sum(axis=1, keepdims=True) - pool[:, on]
        peers[:, on] = np.where(others > 0, (inside[:, on].sum(axis=1, keepdims=True) - inside[:, on]) / np.maximum(others, 1), np.nan)
    return dict(open_gap=gap, open_above=above, open_peers=peers), pool


def after(a):
    """Every row holds what the next day brings; the last one is empty."""
    return np.vstack([a[1:], np.full(a.shape[1], np.nan)])


def morning(m, opened=None):
    """Conditions of evening and opening together, and who can be on the list."""
    v, pool = openings(m.last, m.raw["adj_high"], after(m.o) if opened is None else opened, m.f.ready, m.industry)
    return np.concatenate([m.x[:, :, [m.keys.index(k) for k in EVENING]], np.stack([r51.places(v[k], pool) for k in OPENING], axis=2)], axis=2), pool, v


@lru_cache(maxsize=1)
def world():
    m = r74.world()
    m.y, m.pool, m.v = morning(m)
    return m


# ---------- learning and lists ----------

def lesson(m, e, y, pool):
    """As in round 74, among the stocks that opened. Where a title is the example, nobody's opening is known: its day was picked because the stock jumped."""
    s = r74.lesson(SimpleNamespace(f=SimpleNamespace(ready=pool), t=m.t, group=m.group), e, ranks=y)
    s.x[np.ix_(np.repeat((e.kind == "title").to_numpy(), s.size), np.arange(len(EVENING), len(KEYS)))] = 0
    return s


def lessons(m, pool, month):
    e = m.events[m.events.known < month.start_time]
    return e[pool[e.t, e.j]]


def learned(case):
    way, month, ridge = case
    if way == "evening":
        return r74.learned(("no_chips", month, ridge)) | dict(way="evening")
    m = world()
    e = lessons(m, m.pool, month)
    s = lesson(m, e, m.y, m.pool)
    ridge = r74.tuned(s.x, s)
    return dict(way=way, month=str(month), events=len(e), ridge=ridge, **dict(zip(KEYS, r74.fit(s.x, s, ridge))))


def simple(evening, gap):
    """The fifty best of the evening in the order of their opening."""
    s, top = np.full(evening.shape, -np.inf), np.argsort(-evening, kind="stable")[:LONG]
    top = top[np.isfinite(evening[top]) & np.isfinite(gap[top])]
    s[top] = gap[top]
    return s


def scores(m, weights):
    buy = pd.PeriodIndex(np.r_[m.days[1:], [m.days[-1] + pd.offsets.BDay(1)]], freq="M").astype(str)
    out = {}
    for way, x, keys, pool in (("evening", m.x[:, :, [m.keys.index(k) for k in EVENING]], EVENING, m.f.ready), ("learned", m.y, KEYS, m.pool)):
        out[way] = np.full(pool.shape, -np.inf)
        for r in weights[weights.way == way].to_dict("records"):
            on = buy == r["month"]
            out[way][on] = np.where(pool[on], x[on] @ np.array([r[k] for k in keys]), -np.inf)
    out["simple"] = np.stack([simple(a, b) for a, b in zip(out["evening"], m.v["open_gap"])])
    return out


@lru_cache(maxsize=1)
def evenings():
    return scores(world(), read("weights"))["evening"]


def purchases(m):
    e = m.events[m.events.kind == "slip"]
    how = r74.slips().drop_duplicates(["day", "stock"]).set_index(["day", "stock"])[["how", "clock"]]
    return e.join(how, on=["day", "stock"]).assign(group=np.select([e.named, e.ever], GROUPS[:2], GROUPS[2]))


def tests(m, out):
    rows = []
    for r in purchases(m)[lambda d: d.day >= START].itertuples():
        for way in WAY_LABELS:
            p = r74.position(out[way], r.t, r.j)
            rows.append(dict(day=r.day, stock=r.stock, name=r.name, group=r.group, how=r.how, clock=r.clock, way=way, position=p, gap=100 * m.v["open_gap"][r.t, r.j], pool=int(m.pool[r.t].sum())))
    return pd.DataFrame(rows).assign(month=lambda d: d.day.dt.strftime("%Y-%m"), quarter=lambda d: d.day.dt.to_period("Q").astype(str))


PARTS = {"全部": lambda x: x, **{q: lambda x, q=q: x[x.quarter == q] for q in QUARTERS}, **{g: lambda x, g=g: x[x.group == g] for g in GROUPS}, "日期有根據的": lambda x: x[x.how != "只有旁邊的盤中報價"],
         "9 點 15 分以前": lambda x: x[x.clock <= EARLY], "9 點 15 分以後": lambda x: x[x.clock > EARLY], "沒寫時間": lambda x: x[x.clock.isna()]}


def found(d):
    return pd.DataFrame([dict(part=part, way=way, events=len(g), **{f"top{n}": r74.hits(g, n) for n in SIZES}, median=g.position.median()) for part, f in PARTS.items() for way, g in f(d).groupby("way", sort=False)])


def verdict(d):
    x, rows = d.assign(hit=d.position <= SIZE), []
    month, share = x.pivot_table(index="month", columns="way", values="hit", aggfunc="sum"), 100 * x.groupby("way").hit.mean()
    quarter, new = 100 * x.groupby(["way", "quarter"]).hit.mean().unstack().reindex(columns=list(QUARTERS)), 100 * x[x.group == GROUPS[2]].groupby("way").hit.mean()
    for k, way in enumerate(JUDGED):
        p = r74.by_chance(month[way] - month.evening, np.random.default_rng([SEED, k]))
        rows += [dict(way=way, gate="比前一晚的名單好", value=share[way] - share.evening, other=100 * p, passed=share[way] > share.evening and p < SURE), dict(way=way, gate="抓得到一半", value=share[way], other=np.nan, passed=share[way] >= 50 - 1e-9),
                 dict(way=way, gate="每一季都穩定", value=quarter.loc[way].min(), other=np.nan, passed=(quarter.loc[way] >= 100 / 3 - 1e-9).all()), dict(way=way, gate="新股票也抓得到", value=new[way], other=np.nan, passed=new[way] >= 100 / 3 - 1e-9)]
    return pd.DataFrame(rows)


# ---------- question 1: how did his stocks open? ----------

def opened(m):
    """Every purchase: its opening, where that stood among the candidates, and the usual opening of the morning."""
    rows = []
    for r in purchases(m).itertuples():
        g, pool = m.v["open_gap"][r.t], m.pool[r.t]
        rows.append(dict(day=r.day, stock=r.stock, name=r.name, group=r.group, how=r.how, clock=r.clock, gap=100 * g[r.j], usual=100 * np.median(g[pool]), beaten=100 * (g[pool] < g[r.j]).mean(), above=m.v["open_above"][r.t, r.j], limit=bool(g[r.j] >= .095), day_gain=100 * m.day[r.t + 1, r.j]))
    return pd.DataFrame(rows)


def opened_summary(o):
    cuts = [("全部", o), *((g, o[o.group == g]) for g in GROUPS), ("日期有根據的", o[o.how != "只有旁邊的盤中報價"]), ("9 點 15 分以前", o[o.clock <= EARLY])]
    return pd.DataFrame([dict(part=k, purchases=len(x), gap=x.gap.median(), usual=x.usual.median(), beaten=x.beaten.median(), below=100 * (x.gap < 0).mean(), over3=100 * (x.gap >= 3).mean(), above=100 * x.above.mean(), limit=int(x.limit.sum()), day_gain=x.day_gain.median()) for k, x in cuts])


# ---------- only for explanation ----------

def bought(m, out):
    """Buy the list at the opening: what the day, five and twenty trading days bring, before costs. Not what opens at the limit."""
    rows = []
    for t in range(len(m.days) - 1):
        if m.days[t + 1] < START:
            continue
        ok = m.pool[t] & m.easy[t + 1]
        for way in (*WAY_LABELS, "every", "etf"):
            j = np.flatnonzero(ok) if way == "every" else np.array([m.etf]) if way == "etf" else np.array([k for k in np.argsort(-out[way][t], kind="stable")[:SIZE] if ok[k] and np.isfinite(out[way][t, k])], int)
            row = dict(day=m.days[t + 1], way=way, stocks=len(j), hot=100 * (m.day[t + 1, j] >= HOT).mean())
            for n in (0, 5, 20):
                row[f"d{n}"] = 100 * np.nanmean(m.last[t + 1 + n, j] / m.o[t + 1, j] - 1) if t + 1 + n < len(m.days) else np.nan
            rows.append(row)
    d = pd.DataFrame(rows)
    return pd.concat([d.assign(quarter="全部"), d.assign(quarter=d.day.dt.to_period("Q").astype(str))]).groupby(["quarter", "way"], sort=False).agg(mornings=("day", "nunique"), stocks=("stocks", "mean"), hot=("hot", "mean"), d0=("d0", "mean"), d5=("d5", "mean"), d20=("d20", "mean")).reset_index()


# ---------- is the program right? ----------

def swapped(case):
    """Everybody's opening taken from another day of the same stock: learn and test both ways again."""
    seed, ridges = case
    m, rng = world(), np.random.default_rng([SEED, 1, seed])
    gap, T = m.v["open_gap"], len(m.days)
    t = np.arange(T)[:, None]
    move = rng.integers(1, AROUND + 1, gap.shape) * rng.choice([-1, 1], gap.shape)
    s = t + move
    s = np.where((s < 0) | (s > T - 2), t - move, s)
    fake = np.take_along_axis(gap, np.clip(s, 0, T - 2), axis=0)
    y, pool, v = morning(m, np.where(np.isfinite(gap), m.last * (1 + np.where(np.isfinite(fake), fake, 0)), np.nan))
    evening, hit = evenings(), dict(learned=[], simple=[])
    e = m.events[(m.events.kind == "slip") & (m.events.day >= START)]
    for month in r74.months(m):
        now = e[e.day.dt.to_period("M") == month]
        if len(now):
            k = lessons(m, pool, month)
            q = lesson(m, k, y, pool)
            w = r74.fit(q.x, q, ridges[str(month)], close=1e-6)
            for r in now.itertuples():
                hit["learned"].append(r74.position(np.where(pool[r.t], y[r.t] @ w, -np.inf)[None], 0, r.j) <= SIZE)
                hit["simple"].append(r74.position(simple(evening[r.t], v["open_gap"][r.t])[None], 0, r.j) <= SIZE)
    return dict(seed=seed, events=len(hit["learned"]), learned=100 * np.mean(hit["learned"]), simple=100 * np.mean(hit["simple"]))


def forgetful(day):
    """The conditions of one morning from data that ends the evening before, plus the opening prices."""
    m = world()
    t = m.days.get_loc(day) - 1
    n = r74.market(m.days[t])
    n.t = r74.traits(n)
    n.x, n.keys = r74.standings(n.t, n.f.ready), list(n.t)
    y, pool, _ = morning(n, np.vstack([np.full((t, len(m.ids)), np.nan), m.o[t + 1][None]]))
    return dict(day=day, stocks=int(pool[-1].sum()), pool_same=bool((pool[-1] == m.pool[t]).all()), gap=float(np.abs(y[-1] - m.y[t]).max()))


def same_as_before(d):
    a = r74.read("tests", parse_dates=["day"])
    a = a[(a.way == "no_chips") & (a.kind == "slip")].merge(d[d.way == "evening"], on=["day", "stock"], suffixes=("_then", "_now"))
    return pd.DataFrame([dict(events=len(a), same=int((a.position_then == a.position_now).sum()), hits=int((a.position_now <= SIZE).sum()))])


# ---------- everything ----------

def run(workers):
    m = world()
    o = opened(m)
    save(o, "opened")
    save(opened_summary(o), "opened_summary")
    then = r74.read("weights")
    then = then[then.way == "no_chips"].set_index("month").ridge
    mornings = m.days[np.sort(np.random.default_rng([SEED, 2]).choice(np.arange(m.days.searchsorted(START), len(m.days)), 12, replace=False))]
    with ProcessPoolExecutor(workers) as pool:
        left = pool.map(forgetful, mornings)
        w = pd.DataFrame(pool.map(learned, [("learned", u, None) for u in list(r74.months(m))[::-1]])).sort_values("month")
        w = pd.concat([w, pd.DataFrame(pool.map(learned, [("evening", u, then[str(u)]) for u in r74.months(m)]))], ignore_index=True)
        save(w, "weights")
        fake = pool.map(swapped, [(k, w[w.way == "learned"].set_index("month").ridge.to_dict()) for k in range(20)])
        out = scores(m, w)
        d = tests(m, out)
        save(d, "tests")
        save(found(d), "found")
        save(verdict(d), "verdict")
        save(bought(m, out), "bought")
        save(same_as_before(d), "same_as_before")
        save(pd.DataFrame(fake), "swapped")
        save(pd.DataFrame(left), "forgetful")
    for n in ("opened_summary", "same_as_before", "swapped", "forgetful", "verdict", "found", "bought"):
        print(n, read(n).round(2).to_string(), sep="\n", flush=True)
    print(w[w.way == "learned"].tail(1)[list(KEYS)].round(2).T.to_string())


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--workers", type=int, default=4)
    run(a.parse_args().workers)
