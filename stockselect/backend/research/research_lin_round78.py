"""Round 78. Before the members buy a stock he has not named lately, can its name be heard in the streams?
Rules, questions and gates were fixed first in research/lin_round78/design.md. What can be heard comes from research_lin_round78_names.py;
every stock is compared with itself: the last five streams before the purchase against the usual run of five streams."""
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_round74 as r74

OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round78"
NEAR, FAR, AHEAD, DRAWS, FAKES, SEED = 5, 60, 10, 10_000, 200, 78
GROUPS = ("從沒標過", "更早標過")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", dtype={"stock": str}, encoding="utf-8-sig", **q)


@lru_cache(maxsize=1)
def world():
    """Streams by stocks: heard, and in the title."""
    m = r74.world()
    m.on, m.titled = np.zeros((len(m.shows), len(m.ids)), bool), np.zeros((len(m.shows), len(m.ids)), bool)
    at = {s.video: i for i, s in enumerate(m.shows)}
    x = read("heard")
    x = x[x.stock.isin(m.ids)]
    m.on[x.video.map(at), m.ids.get_indexer(x.stock)] = True
    for i, s in enumerate(m.shows):
        j = m.ids.get_indexer(s.stocks)
        m.titled[i, j[j >= 0]] = True
    m.told = np.array([s.day.to_datetime64() for s in m.shows])
    m.known = np.isin(m.ids, read("names").stock)
    return m


def windows(on, i, near=NEAR):
    """One stock, bought before stream i: how often a run of streams has it usually, whether the last run before the purchase has it, and the first run after it."""
    usual = [on[s:s + near].any() for s in range(max(0, i - FAR), i - 2 * near + 1)]
    return (np.mean(usual) if len(usual) >= 2 * NEAR else np.nan), on[max(0, i - near):i].any(), on[i:i + near].any()


def purchases(m):
    e = m.events[(m.events.kind == "slip") & ~m.events.named]
    rows = []
    for r in e.itertuples():
        i = int(np.searchsorted(m.told, r.day.to_datetime64()))
        usual, before, after = windows(m.on[:, r.j], i)
        rows.append(dict(day=r.day, stock=r.stock, name=r.name, group=GROUPS[int(r.ever)], hearable=bool(m.known[r.j]), stream=i, usual=100 * usual, before=before, after=after, **{f"last{k}": m.on[max(0, i - k):i, r.j].any() for k in (1, 10, 20)}, **{f"usual{k}": 100 * windows(m.on[:, r.j], i, k)[0] for k in (1, 10, 20)}))
    return pd.DataFrame(rows)


def by_luck(before, usual, rng):
    """How often as many stocks are heard if every one of them only follows its own habit."""
    p = np.asarray(usual, float) / 100
    return (1 + ((rng.random((DRAWS, len(p))) < p).sum(axis=1) >= np.sum(before)).sum()) / (DRAWS + 1)


def asked(p):
    """Purchases that can be asked about: a name that can be heard and enough streams before."""
    return p[p.hearable & p.usual.notna()]


def verdict(p):
    x = asked(p)
    new, after, usual = x[x.group == GROUPS[0]], 100 * x.after.mean(), x.usual.mean()
    luck = by_luck(x.before, x.usual, np.random.default_rng([SEED, 1]))
    return pd.DataFrame([dict(gate="工具有用", value=after, other=usual, passed=after >= 50 and after - usual >= 20), dict(gate="買進前真的有先講", value=100 * x.before.mean(), other=100 * luck, passed=100 * x.before.mean() > usual and luck < .05),
                         dict(gate="多到能用", value=100 * new.before.mean() - new.usual.mean(), other=100 * new.before.mean(), passed=100 * new.before.mean() - new.usual.mean() >= 20)])


def summary(p):
    x, rows = asked(p), []
    for g, y in (("全部", x), *((g, x[x.group == g]) for g in GROUPS)):
        rows.append(dict(group=g, purchases=len(y), usual=y.usual.mean(), before=100 * y.before.mean(), after=100 * y.after.mean(), **{f"last{k}": 100 * y[f"last{k}"].mean() for k in (1, 10, 20)}, **{f"usual{k}": y[f"usual{k}"].mean() for k in (1, 10, 20)}))
    return pd.DataFrame(rows)


# ---------- does the listening work? ----------

def tool(m):
    """Stocks that can be heard, stream by stream: heard when they are in the title, and when they are not."""
    often = m.titled[:, m.known].sum(axis=0) >= 5
    on, titled = m.on[:, m.known][:, often], m.titled[:, m.known][:, often]
    return pd.DataFrame([dict(what="標題有標", cases=int(titled.sum()), heard=100 * on[titled].mean()), dict(what="同一批股票，標題沒標", cases=int((~titled).sum()), heard=100 * on[~titled].mean()),
                         dict(what="全部認得出的股票，標題沒標", cases=int((~m.titled[:, m.known]).sum()), heard=100 * m.on[:, m.known][~m.titled[:, m.known]].mean())])


def fakes(m, p):
    """The same stocks with another day: how often would the second gate pass?"""
    rng, x, rows = np.random.default_rng([SEED, 2]), asked(p), []
    at = m.ids.get_indexer(x.stock)
    for k in range(FAKES):
        w = [windows(m.on[:, j], int(rng.integers(FAR, len(m.told) - NEAR))) for j in at]
        usual, before = np.array([100 * a for a, _, _ in w]), np.array([b for _, b, _ in w])
        rows.append(dict(k=k, before=100 * before.mean(), usual=usual.mean(), passed=bool(100 * before.mean() > usual.mean() and by_luck(before, usual, rng) < .05)))
    return pd.DataFrame(rows)


# ---------- only for explanation ----------

def newly_heard(m):
    """Stocks not named and not heard in the last 20 streams: what becomes of those heard tonight and of the others within ten trading days."""
    bought, said = np.zeros(m.c.shape, bool), np.zeros(m.c.shape, bool)
    e = m.events[m.events.kind == "slip"]
    bought[e.t + 1, e.j] = True
    day = [m.days.searchsorted(s.day, side="right") - 1 for s in m.shows]
    for i, t in enumerate(day):
        said[t] |= m.titled[i]
    rows = []
    for i in range(20, len(m.shows)):
        t = day[i]
        if t + AHEAD < len(m.days):
            pool = m.f.ready[t] & m.known & ~m.titled[i - 19:i + 1].any(axis=0) & ~m.on[i - 20:i].any(axis=0)
            b, s = bought[t + 1:t + 1 + AHEAD].any(axis=0), (bought | said)[t + 1:t + 1 + AHEAD].any(axis=0)
            for k, on in (("這一場新講到", m.on[i]), ("沒講到", ~m.on[i])):
                rows.append(dict(what=k, stocks=(on & pool).sum(), bought=(on & pool & b).sum(), either=(on & pool & s).sum()))
    x = pd.DataFrame(rows).groupby("what", sort=False).sum()
    return x.assign(each=x.stocks / (len(rows) / 2), bought=100 * x.bought / x.stocks, either=100 * x.either / x.stocks).reset_index()


def run():
    m = world()
    save(tool(m), "tool")
    p = purchases(m)
    save(p, "purchases")
    save(summary(p), "summary")
    save(verdict(p), "verdict")
    save(fakes(m, p), "fakes")
    save(newly_heard(m), "newly_heard")
    for n in ("tool", "summary", "verdict", "newly_heard"):
        print(n, read(n).round(2).to_string(), sep="\n", flush=True)
    print(read("fakes").drop(columns="k").mean())


if __name__ == "__main__":
    run()
