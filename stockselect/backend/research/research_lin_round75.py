"""Round 75. Were the stocks 強哥 tells his members to buy on the screen of his streams before, and does that find them the evening before?
Rules, questions and gates were fixed first in research/lin_round75/design.md. Data, candidates, purchases and the exam are those of round 74;
new is research/lin_round75/seen.csv, the stocks read from the slides of every stream."""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
import argparse

import numpy as np
import pandas as pd

import research_lin_round49 as r49
import research_lin_round74 as r74

OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round75"
TASTE = (*r74.OLD, "tech")
MOST = dict(named20=20, seen20=20, seen5=5, ever=1, seen_ever=1, slip=1)               # his pocket, and the largest number each can reach
SCREEN = ("seen20", "seen5", "seen_ever")
LABELS = {**r74.LABELS, "seen20": "近 20 場畫面出現幾場", "seen5": "近 5 場畫面出現幾場", "seen_ever": "以前畫面出現過沒有"}
WAYS = dict(screen=(*TASTE, *MOST), no_screen=tuple(k for k in (*TASTE, *MOST) if k not in SCREEN))
WAY_LABELS = dict(before="上一輪最好的一種", screen="甲：一份名單", two="乙：兩份各 10 檔", no_screen="甲，拿掉畫面")
JUDGED, SIZE, SIZES, START, QUARTERS, AHEAD = ("screen", "two"), r74.SIZE, r74.SIZES, r74.START, r74.QUARTERS, r74.AHEAD
SEED, SURE, NEAR = 75, .05 / 2, 15


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", dtype={"stock": str}, encoding="utf-8-sig", **q)


# ---------- what had been on the screen ----------

def shown(m):
    """Streams by stocks: was it on a slide."""
    on, rows = np.zeros((len(m.shows), len(m.ids)), bool), read("seen").groupby("video").stock.agg(list)
    for i, s in enumerate(m.shows):
        j = m.ids.get_indexer(rows.get(s.video, []))
        on[i, j[j >= 0]] = True
    return on


def aired(m):
    """How many streams were over on the evening of every day."""
    return np.searchsorted([s.day.to_datetime64() for s in m.shows], m.days.to_numpy(), side="right")


def counts(m, on):
    """Days by stocks: on the screen in how many of the last 20 and the last 5 streams, and ever."""
    total, n = np.vstack([np.zeros(on.shape[1]), np.cumsum(on, axis=0)]), aired(m)
    last = lambda k: total[n] - total[np.maximum(n - k, 0)]
    return dict(seen20=last(20), seen5=last(5), seen_ever=(total[n] > 0).astype(float))


def scaled(k, a):
    """Numbers of streams on a scale from 0 to 2: the first ones count most."""
    return 2 * np.log1p(a) / np.log1p(MOST[k])


def conditions(m, on):
    """The 18 conditions, days by stocks by condition: his taste as ranks, his pocket as numbers."""
    c = counts(m, on)
    return np.concatenate([m.x[:, :, [m.keys.index(k) for k in TASTE]], np.stack([scaled(k, c[k] if k in c else m.t[k]) for k in MOST], axis=2)], axis=2), c


@lru_cache(maxsize=1)
def world():
    m = r74.world()
    m.on = shown(m)
    m.y, m.seen = conditions(m, m.on)
    m.cols = [*TASTE, *MOST]
    return m


# ---------- learning and lists ----------

def learned(case):
    """Weights for one month of purchases, from what had become public before its first day."""
    way, month, ridge = case
    if way == "before":
        return r74.learned(("no_chips", month, ridge)) | dict(way="before")
    m = world()
    e = m.events[m.events.ready & (m.events.known < month.start_time)]
    s = r74.lesson(m, e, ranks=m.y)
    x = s.x[:, [m.cols.index(k) for k in WAYS[way]]]
    ridge = ridge or r74.tuned(x, s)
    return dict(way=way, month=str(month), events=len(e), ridge=ridge, **dict(zip(WAYS[way], r74.fit(x, s, ridge))))


def buying(m):
    """The month in which the list of an evening is bought."""
    return pd.PeriodIndex(np.r_[m.days[1:], [m.days[-1] + pd.offsets.BDay(1)]], freq="M").astype(str)


def scores(m, weights):
    pool, out, buy = m.f.ready, {}, buying(m)
    for way, g in weights.groupby("way", sort=False):
        x, keys, all_ = (m.x, r74.WAYS["no_chips"], m.keys) if way == "before" else (m.y, WAYS[way], m.cols)
        cols, s = [all_.index(k) for k in keys], np.full(pool.shape, -np.inf)
        for r in g.to_dict("records"):
            on = buy == r["month"]
            s[on] = np.where(pool[on], x[on][:, :, cols] @ np.array([r[k] for k in keys]), -np.inf)
        out[way] = s
    return out


def pocket(m):
    """Titles and screens of the last 20 streams together; turnover decides between equals."""
    return np.where(m.f.ready, m.t["named20"] + m.seen["seen20"] + (m.x[:, :, m.keys.index("amount")] + 1) / 4, -np.inf)


def both(first, second, size=SIZE):
    """One evening: half of the list from the first order, the other half from the second without those, then everybody else in the second order. Scores again."""
    half = np.argsort(-first, kind="stable")[:size // 2]
    s = second.copy()
    s[half] = np.where(np.isfinite(first[half]), 1e6 - np.arange(len(half)), -np.inf)
    return s


def tests(m, out):
    """Where his stocks stood the evening before, one row per event and way."""
    rows, first = [], pocket(m)
    for r in m.events[m.events.day >= START].itertuples():
        base = dict(kind=r.kind, day=r.day, stock=r.stock, name=r.name, named=r.named, ever=r.ever, seen20=int(m.seen["seen20"][r.t, r.j]), ready=r.ready, pool=int(m.f.ready[r.t].sum()))
        back = [t for t in range(max(r.t - 4, 0), r.t + 1) if np.isfinite(out["screen"][t]).any()]
        for way in WAY_LABELS:
            if way == "two":
                place = {n: r74.position(both(first[r.t], out["screen"][r.t], n)[None], 0, r.j) for n in SIZES}
                five = min(r74.position(both(first[t], out["screen"][t])[None], 0, r.j) for t in back)
            else:
                place = dict.fromkeys(SIZES, r74.position(out[way], r.t, r.j))
                five = min(r74.position(out[way], t, r.j) for t in back)
            rows.append(dict(**base, way=way, position=place[SIZE], **{f"in{n}": place[n] <= n for n in SIZES}, five=five <= SIZE))
    return pd.DataFrame(rows).assign(month=lambda d: d.day.dt.strftime("%Y-%m"), quarter=lambda d: d.day.dt.to_period("Q").astype(str))


PARTS = {"全部": lambda x: x, **{q: lambda x, q=q: x[x.quarter == q] for q in QUARTERS}, "近 20 場標過": lambda x: x[x.named], "更早標過": lambda x: x[~x.named & x.ever], "從沒標過": lambda x: x[~x.ever],
         "從沒標過，畫面出現過": lambda x: x[~x.ever & (x.seen20 > 0)], "從沒標過，畫面也沒有": lambda x: x[~x.ever & (x.seen20 == 0)]}


def found(d):
    rows = []
    for kind, x in (("slip", d[d.kind == "slip"]), ("title", d[d.kind == "title"]), ("both", d)):
        for part, f in PARTS.items():
            for way, g in f(x).groupby("way", sort=False):
                rows.append(dict(kind=kind, part=part, way=way, events=len(g), **{f"top{n}": 100 * g[f"in{n}"].mean() for n in SIZES}, five=100 * g.five.mean(), median=g.position.median(), luck=100 * np.minimum(1, SIZE / g.pool).mean()))
    return pd.DataFrame(rows)


def verdict(d):
    x, rows = d[d.kind == "slip"], []
    hit = x.pivot_table(index="month", columns="way", values="in20", aggfunc="sum")
    share = x.groupby("way").in20.mean() * 100
    quarter = 100 * x.groupby(["way", "quarter"]).in20.mean().unstack().reindex(columns=list(QUARTERS))
    new = 100 * d[~d.ever].groupby("way").in20.mean()
    for k, way in enumerate(JUDGED):
        p = r74.by_chance(hit[way] - hit.before, np.random.default_rng([SEED, k]))
        rows += [dict(way=way, gate="比上一輪最好的還好", value=share[way] - share.before, other=100 * p, passed=share[way] > share.before and p < SURE), dict(way=way, gate="抓得到一半", value=share[way], other=np.nan, passed=share[way] >= 50 - 1e-9),
                 dict(way=way, gate="每一季都穩定", value=quarter.loc[way].min(), other=np.nan, passed=(quarter.loc[way] >= 100 / 3 - 1e-9).all()), dict(way=way, gate="新股票也抓得到", value=new[way], other=np.nan, passed=new[way] >= 100 / 3 - 1e-9)]
    return pd.DataFrame(rows)


# ---------- question 1: was it on the screen before? ----------

def screened(m):
    """For every purchase on a slip: on the screen in the 20 streams before, at any time before, and how many trading days before."""
    n, rows = aired(m), []
    for r in m.events[m.events.kind == "slip"].itertuples():
        i = np.flatnonzero(m.on[:n[r.t], r.j])
        day = [m.days.searchsorted(m.shows[k].day, side="right") - 1 for k in i]
        rows.append(dict(day=r.day, stock=r.stock, name=r.name, group="近 20 場標過" if r.named else "更早標過" if r.ever else "從沒標過", seen20=int(m.seen["seen20"][r.t, r.j]), times=len(i),
                         first=r.t + 1 - day[0] if day else np.nan, last=r.t + 1 - day[-1] if day else np.nan))
    return pd.DataFrame(rows)


def screened_summary(s):
    return pd.DataFrame([dict(group=k, purchases=len(x), seen20=int((x.seen20 > 0).sum()), seen=int((x.times > 0).sum()), first=x["first"].median(), last=x["last"].median()) for k, x in (("全部", s), *((g, s[s.group == g]) for g in ("近 20 場標過", "更早標過", "從沒標過")))])


def later(m):
    """Stocks not named in the last 20 streams, evening by evening: how many are bought or named within ten trading days, by what the screen showed."""
    p, bought, said = r49.purchases(r74.slips(), m), np.zeros(m.c.shape, bool), np.zeros(m.c.shape, bool)
    bought[p.t, p.j] = True
    for s in m.shows:
        j = m.ids.get_indexer(s.stocks)
        said[m.days.searchsorted(s.day, side="right") - 1, j[j >= 0]] = True
    n, rows = aired(m), []
    for t in range(len(m.days) - AHEAD):
        if m.days[t] < START or n[t] == n[t - 1]:
            continue
        pool, now = m.f.ready[t] & (m.t["named20"][t] == 0), m.on[n[t] - 1]
        b, e = bought[t + 1:t + 1 + AHEAD].any(axis=0), (bought | said)[t + 1:t + 1 + AHEAD].any(axis=0)
        for k, on in (("這一場畫面上有", now), ("近 20 場有，這一場沒有", ~now & (m.seen["seen20"][t] > 0)), ("以前有，近 20 場沒有", (m.seen["seen20"][t] == 0) & (m.seen["seen_ever"][t] > 0)), ("畫面從沒出現過", m.seen["seen_ever"][t] == 0)):
            on = on & pool
            rows.append(dict(what=k, stocks=on.sum(), bought=(on & b).sum(), either=(on & e).sum()))
    x = pd.DataFrame(rows).groupby("what", sort=False).agg(evenings=("stocks", "size"), stocks=("stocks", "sum"), bought=("bought", "sum"), either=("either", "sum"))
    return x.assign(each=x.stocks / x.evenings, bought=100 * x.bought / x.stocks, either=100 * x.either / x.stocks).reset_index()


# ---------- only for explanation ----------

def precise(m, out):
    """Of the twenty stocks of an evening, how many he bought or named within the next ten trading days."""
    p, bought, said, first = r49.purchases(r74.slips(), m), np.zeros(m.c.shape, bool), np.zeros(m.c.shape, bool), pocket(m)
    bought[p.t, p.j] = True
    for s in m.shows:
        j = m.ids.get_indexer(s.stocks)
        said[m.days.searchsorted(s.day, side="right") - 1, j[j >= 0]] = True
    rows = []
    for t in range(len(m.days) - 1 - AHEAD):
        if m.days[t + 1] >= START:
            for way in WAY_LABELS:
                j = np.argsort(-(both(first[t], out["screen"][t]) if way == "two" else out[way][t]), kind="stable")[:SIZE]
                b, s = bought[t + 1:t + 1 + AHEAD][:, j].any(axis=0), said[t + 1:t + 1 + AHEAD][:, j].any(axis=0)
                rows.append(dict(way=way, slip=b.sum(), either=(b | s).sum()))
    return pd.DataFrame(rows).groupby("way", sort=False).mean().reset_index()


def tonight(m, out):
    s = out["screen"][-1]
    j, first = np.argsort(-s, kind="stable")[:SIZE], np.argsort(-pocket(m)[-1], kind="stable")[:SIZE // 2]
    two = np.argsort(-both(pocket(m)[-1], s), kind="stable")[:SIZE]
    rows = [dict(day=m.days[-1], way=way, place=k + 1, stock=m.ids[x], name=m.name.iloc[x], industry=m.industry[x], from_pocket=bool(way == "two" and x in first), **{c: m.t[c][-1, x] for c in ("amount", "bias", "r20", "named20", "ever", "slip")}, seen20=m.seen["seen20"][-1, x]) for way, v in (("screen", j), ("two", two)) for k, x in enumerate(v)]
    return pd.DataFrame(rows)


# ---------- is the program right? ----------

def swapped(case):
    """Every stock on a screen replaced by another one with about the same turnover: learn and test the first way again."""
    seed, ridges = case
    m, rng = world(), np.random.default_rng([SEED, 1, seed])
    on, at = np.zeros_like(m.on), [m.days.searchsorted(s.day, side="right") - 1 for s in m.shows]
    for i, t in enumerate(at):
        order = np.argsort(-np.where(m.f.ready[t], m.f.amt20[t], -1), kind="stable")[:m.f.ready[t].sum()]
        place = {j: k for k, j in enumerate(order)}
        for j in np.flatnonzero(m.on[i]):
            if j not in place:
                on[i, j] = True
                continue
            near = [q for q in order[max(0, place[j] - NEAR):place[j] + NEAR + 1] if not m.on[i, q] and not on[i, q]]
            on[i, rng.choice(near) if near else j] = True
    y, _ = conditions(m, on)
    hits, e = [], m.events[m.events.ready]
    for month in r74.months(m):
        now = m.events[(m.events.kind == "slip") & (m.events.day.dt.to_period("M") == month)]
        if len(now):
            s = r74.lesson(m, e[e.known < month.start_time], ranks=y)
            w = r74.fit(s.x, s, ridges[str(month)], close=1e-6)
            hits += [r74.position(np.where(m.f.ready[r.t], y[r.t] @ w, -np.inf)[None], 0, r.j) <= SIZE for r in now.itertuples()]
    return dict(seed=seed, events=len(hits), hit=100 * np.mean(hits), moved=100 * (on & ~m.on).sum() / m.on.sum())


def forgetful(upto):
    """All conditions of one evening once more from data that ends that evening."""
    m, n = world(), r74.market(upto)
    t = m.days.get_loc(upto)
    n.t = r74.traits(n)
    n.x, n.keys = r74.standings(n.t, n.f.ready), list(n.t)
    y, _ = conditions(n, shown(n))
    return dict(day=upto, stocks=int(m.f.ready[t].sum()), streams=len(n.shows), pool_same=bool((n.f.ready[-1] == m.f.ready[t]).all()), gap=float(np.abs(y[-1] - m.y[t]).max()))


def same_as_before(d):
    """Places of round 74 against the same way run here."""
    a = r74.read("tests", parse_dates=["day"])
    a = a[a.way == "no_chips"].merge(d[d.way == "before"], on=["kind", "day", "stock"], suffixes=("_then", "_now"))
    return pd.DataFrame([dict(events=len(a), same=int((a.position_then == a.position_now).sum()), hits_then=int((a[a.kind == "slip"].position_then <= SIZE).sum()), hits_now=int((a[a.kind == "slip"].position_now <= SIZE).sum()))])


# ---------- everything ----------

def run(workers):
    m = world()
    s = screened(m)
    save(s, "screened")
    save(screened_summary(s), "screened_summary")
    save(later(m), "later")
    then = r74.read("weights")
    then = then[then.way == "no_chips"].set_index("month").ridge
    evenings = m.days[np.sort(np.random.default_rng([SEED, 2]).choice(np.arange(m.days.searchsorted(START), len(m.days)), 12, replace=False))]
    with ProcessPoolExecutor(workers) as pool:
        left = pool.map(forgetful, evenings)
        w = pd.DataFrame(pool.map(learned, [("screen", u, None) for u in list(r74.months(m))[::-1]]))
        ridge = w.set_index("month").ridge.to_dict()
        old = pool.map(learned, [(way, u, ridge[str(u)] if way == "no_screen" else then[str(u)]) for way in ("no_screen", "before") for u in r74.months(m)])
        fake = pool.map(swapped, [(k, ridge) for k in range(20)])
        w = pd.concat([w.sort_values("month"), pd.DataFrame(old)], ignore_index=True)
        save(w, "weights")
        out = scores(m, w)
        d = tests(m, out)
        save(d, "tests")
        save(found(d), "found")
        save(verdict(d), "verdict")
        save(precise(m, out), "precise")
        save(tonight(m, out), "tonight")
        save(same_as_before(d), "same_as_before")
        save(pd.DataFrame(fake), "swapped")
        save(pd.DataFrame(left), "forgetful")
    for n in ("screened_summary", "later", "same_as_before", "swapped", "forgetful", "verdict", "found", "precise", "tonight"):
        print(n, read(n).round(2).to_string(), sep="\n", flush=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--workers", type=int, default=4)
    run(a.parse_args().workers)
