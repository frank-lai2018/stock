"""Round 57. Do the seven rules also work outside electronics?
Questions, groups and labels were fixed first in research/lin_round57/design.md. Rules, accounts and labels are those of round 52 on the corrected data of round 53; no database writes, and nothing official changes."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_neck_data as chips
import research_lin_round52 as r52
import research_lin_round53 as r53
import research_lin_round56 as r56

b43, g, FULL, LABEL = r53.b43, r53.b43.g, r53.FULL, r53.LABEL
RULES, ALL, SPANS, NAMED, bits = r52.RULES, r52.ALL, r52.SPANS, r52.NAMED, r52.bits
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round57"
CACHE = b43.fetch.CACHE.parent / "lin_round57"
N, MANY, SETS, STEP, WHOLE = 300, 1000, 200, 10, .05                      # accounts per combination, accounts of the main ones, random marks, range of the first question
GOOD = ("站得住", "可能有用")
MOST, LEAST = 4, 1                                                      # of the five rules that hold in electronics
SEA = "航運業"
GROUPS = ("others", "no_sea", "survivors")                                # full sets of 128 combinations: outside electronics, without shipping, electronics that are still listed today
FEWEST = 100                                                            # breakouts an industry needs to be shown by itself
SAME = {"生技醫療業": "生技醫療", "金融業": "金融保險", "觀光餐旅": "觀光事業", "油電燃氣業": "油電燃氣"}       # one industry, two names in the files of the two exchanges
SOME = (0, 5, 15, 44, 83, 112, 122, 127)                                # combinations run again for electronics


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- the companies outside electronics ----------

def foreign(key, frame):
    """Net shares bought by foreign investors, from the files on this machine."""
    source, target = CACHE / f"{key}.frame.pkl", CACHE / f"{key}.frame_chips.npz"
    if not (target.exists() and pd.read_pickle(source).columns.equals(frame.columns)):
        frame.to_pickle(source)
        chips.prepare_chips(cache=CACHE, labels=(f"{key}.frame",))
    with np.load(target) as f:
        return f["f_net"]


def outside(key):
    """The market of round 56 with everything the seven rules look at. A company may be bought while the official file of the time lists it outside electronics."""
    m = r56.others(key)
    x = b43.fetch.archive()
    x = x[~x.tech & x.stock.isin(m.ids)]
    ids = pd.Index(sorted(set(x.stock)), name="stock")
    at = m.ids.get_indexer(ids)
    rows = [g.sales_month(d) for d in m.days]
    of = lambda c: x.pivot(index="month", columns="stock", values=c).reindex(columns=ids)
    now, ago = of("revenue"), of("last_year")
    months = pd.date_range(now.index[0], now.index[-1], freq="MS")
    now, ago = (f.reindex(months).where(lambda v: v > 0) for f in (now, ago))
    high = b43.two_year_high_same_basis(now, ago).reindex(rows).to_numpy(bool)
    b = m.b.loc[:, m.b.columns.get_level_values(1).isin(ids)]
    assert b.c.columns.equals(ids)
    industry = of("industry").ffill().reindex(rows)
    return SimpleNamespace(**vars(m) | dict(ids=ids, b=b, member=of("industry").reindex(rows).notna().to_numpy(), y=m.y[:, at], y3=m.y3[:, at], high=high, silent=m.silent[:, at], flow=foreign(key, b), names=m.names[at], origin=m.origin[at], last=m.last[at],
                                            close=m.close[:, at], arrays=[a[:, at] for a in m.arrays], industry=industry))


def prepare(key):
    """What the accounts need; own: the days on which both TAIEX and the index of these companies are below their season lines."""
    m, e = outside(key), b43.market(key, b43.STEPS[-1])
    x = r52.compact(m, r53.SKIP)
    x |= dict(industry=m.industry.to_numpy()[x["t"]], own=b43.regime(m.b, m.tw, m.member)[1], absent=np.asarray(e.ids)[np.asarray(e.origin) == "absent"].astype(str))
    pd.to_pickle(x, CACHE / f"others_{key}.pkl")
    return key


def narrowed(m, keep):
    """The same market, but only these cells (evenings by stocks) of the pool may be bought."""
    return SimpleNamespace(**vars(m) | {k: getattr(m, k) & keep for k in ("pool", "breakout", "revenue", "pattern")})


def together(a, b):
    """Both groups of companies as one market."""
    assert a.days.equals(b.days) and (a.t == b.t).all() and (a.bear == b.bear).all() and not set(a.ids) & set(b.ids)
    x = {k: v for k, v in vars(a).items() if k in ("key", "days", "t0", "t", "above", "bear")}
    return SimpleNamespace(**x, **{k: np.concatenate([getattr(a, k), getattr(b, k)], axis=np.ndim(getattr(a, k)) - 1) for k in ("ids", "final", "o", "low", "sell", "close", "pool", "breakout", "revenue", "pattern", "foreign", "high", "tier")})


@lru_cache(maxsize=2)
def load(who, key):
    """electronics: the corrected market of round 52; survivors: only those still listed today; others: outside electronics; no_sea: those without shipping; own: with the market exit on their own index; both: electronics and others."""
    if who == "electronics":
        return r52.load(f"{key}_filled")
    m = SimpleNamespace(**pd.read_pickle(CACHE / f"others_{key}.pkl"))
    if who == "survivors":
        e = r52.load(f"{key}_filled")
        return narrowed(e, ~np.isin(e.ids, m.absent))
    if who == "both":
        return together(r52.load(f"{key}_filled"), m)
    if who == "own":
        m.bear = m.own
    return narrowed(m, m.industry != SEA) if who == "no_sea" else m


# ---------- accounts ----------

def job(case):
    """One combination of rules for one group of companies; what every account did, and how the average account grew quarter by quarter."""
    who, key, on, n = case
    m = load(who, key)
    equity, bought = r52.accounts(m, on, n)
    return dict(case=case, rows=r52.measure(m, equity, bought), quarters=r52.quarters(m, equity))


def cases():
    keys = list(LABEL)[::-1]
    big = [("others", k, s, MANY) for k in keys for s in (*NAMED.values(), *(ALL ^ bits(r) for r in RULES))] + [(who, k, s, MANY) for who in ("own", "both") for k in keys for s in (0, ALL)]
    return big + [(who, k, s, N) for who in GROUPS for k in keys for s in range(2 ** len(RULES))]


# ---------- stock by stock ----------

LOOKS = dict(main={}, hold20=dict(hold=20), hold60=dict(hold=60), below=dict(above=False), split=dict(split=True))


def looked(case):
    """Coefficients of the rules of choice, one row per Thursday."""
    who, key, tag = case
    return r52.evenings(load(who, key), **LOOKS[tag]).assign(who=who, what=tag)


def fakes(case):
    """Random marks in place of the revenue rule: the coefficient has to be about zero."""
    first, count = case
    out = []
    for n in range(first, first + count):
        d = pd.concat([r52.evenings(load("others", k), seed=n)[["day", "stocks", "revenue", "market"]] for k in LABEL])
        out.append(r52.lines(d, set=n).query("period == '全部'"))
    return pd.concat(out)


def by_industry(key):
    """Every stock above the season line that meets the first three rules against the pool of its evening, with its industry."""
    m, rows = load("others", key), []
    r = r52.afterwards(m, r52.HOLD)
    for k in np.flatnonzero(m.above[m.t] & (m.t + 1 + r52.HOLD < len(m.days))):
        j = np.flatnonzero(m.breakout[k] & m.revenue[k] & m.pattern[k])
        rows += [(m.days[m.t[k] + 1], m.ids[x], m.industry[k, x], r[k, x], r[k, m.pool[k]].mean()) for x in j]
    return pd.DataFrame(rows, columns=["day", "stock", "industry", "ret", "pool"])


def industries(t):
    """Gain over the pool by industry; the small ones together."""
    t = t.assign(industry=t.industry.replace(SAME))
    big = t.industry.value_counts()
    t = t.assign(gap=t.ret - t.pool, industry=t.industry.where(t.industry.map(big) >= FEWEST, "其餘小類合計"))
    rows = [dict(industry=k, breakouts=len(d), ret=d.ret.mean(), gap=d.gap.mean(), better=100 * (d.gap > 0).mean()) for k, d in [("全部", t), *t.groupby("industry")]]
    return pd.DataFrame(rows).sort_values("breakouts", ascending=False)


# ---------- answers ----------

def advantage(table):
    """All seven rules against random buying of the same companies, in points a year, with the 95% range over the quarters."""
    d, where = table[ALL] - table[0], r52.span_of(table.index)
    a = r52.r41.interval(d.to_numpy(), pd.PeriodIndex(table.index, freq="Q").to_timestamp(), WHOLE)
    whole, eras = (4 * table[ALL].mean(), 4 * table[0].mean()), {p: 4 * d[where == p].mean() for p in SPANS}
    row = dict(gain=r52.points(4 * a["gap"], *whole), low=r52.points(4 * a["low"], *whole), high=r52.points(4 * a["high"], *whole),
               **{f"gain_{p}": r52.points(v, 4 * table[ALL][where == p].mean(), 4 * table[0][where == p].mean()) for p, v in eras.items()})
    return row | dict(label="有用" if a["low"] > 0 and min(eras.values()) > 0 else "沒有用" if a["gap"] <= 0 else "看不出來")


def conclusion(first, second, before):
    """first: label of the whole set; second: labels of the seven rules outside electronics; before: their labels in electronics."""
    five = [r for r in RULES if before[r] == "站得住"]
    kept = [r for r in five if second[r] in GOOD]
    if first == "有用" and len(kept) >= MOST:
        return "規則本身有用", kept
    if first == "沒有用" or len(kept) <= LEAST:
        return "離開電子股就沒用", kept
    return "只有一部分換產業也有用", kept


def verdicts(table, middle, single):
    """The labels of round 52 for one group. table: quarters by combinations; middle: medians per combination and span; single: ranges stock by stock."""
    fall = middle.pivot(index="on", columns="segment", values="mdd")[["2012-16", FULL]]
    return r52.verdict(table, fall, single)


# ---------- everything ----------

def lines_of(d):
    """Mean and range of every coefficient, for one group and one way to look."""
    return pd.concat([r52.lines(x.drop(columns=["who", "what"]).sort_values("day"), who=who, what=what) for (who, what), x in d.groupby(["who", "what"], sort=False)], ignore_index=True)


def check(workers):
    """Electronics by this program against the tables of round 52."""
    table, middle = r52.read("quarters_filled", index_col="quarter"), r52.read("factorial_filled").set_index(["on", "segment"])
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(job, [("electronics", k, s, N) for k in list(LABEL)[::-1] for s in SOME]))
    rows = []
    for x in done:
        _, key, on, _ = x["case"]
        m = x["rows"].groupby("segment")[["cagr", "mdd", "entries"]].median()
        rows.append(dict(account=key, on=on, growth=float((x["quarters"] - table[str(on)].loc[x["quarters"].index]).abs().max()), medians=float(max((m.loc[s] - middle.loc[(on, s), m.columns].astype(float)).abs().max() for s in m.index))))
    return pd.DataFrame(rows)


def fake(workers):
    with ProcessPoolExecutor(workers) as pool:
        d = pd.concat(pool.map(fakes, [(a, STEP) for a in range(0, SETS, STEP)]))
    return d[["set", "value", "low", "high"]].assign(out=(d.low > 0) | (d.high < 0))


def everything(workers):
    with ProcessPoolExecutor(workers) as pool:
        looks = [pool.submit(looked, (who, k, tag)) for who in GROUPS for tag in (LOOKS if who == "others" else ("main",)) for k in LABEL]
        trades = [pool.submit(by_industry, k) for k in LABEL]
        done = list(pool.map(job, cases(), chunksize=1))
        looks, trades = (pd.concat([f.result() for f in x], ignore_index=True) for x in (looks, trades))
    save(lines_of(looks), "stocks")
    save(trades, "breakouts")
    many = {x["case"][:3]: x["rows"] for x in done if x["case"][3] == MANY}
    base = {(who, k): many[(who, k, ALL)] for who, k, _ in many}
    save(pd.concat([r52.paired(d, base[(who, k)]).assign(who=who, on=on) for (who, k, on), d in many.items()], ignore_index=True), "accounts")
    for who in GROUPS:
        part = [x for x in done if x["case"][0] == who and x["case"][3] == N]
        table = pd.concat([pd.DataFrame({x["case"][2]: x["quarters"] for x in part if x["case"][1] == k}) for k in LABEL])
        save(table[sorted(table.columns)].rename_axis("quarter").reset_index(), f"quarters_{who}")
        save(pd.concat([x["rows"].groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index().assign(on=x["case"][2]) for x in part], ignore_index=True), f"middle_{who}")


def quarters_of(who):
    table = r52.read("quarters_filled", index_col="quarter") if who == "electronics" else read(f"quarters_{who}", index_col="quarter")
    table.columns = table.columns.astype(int)
    return table


def summarize():
    stocks, before = read("stocks"), r52.read("verdict_filled").set_index("key")
    single = stocks[(stocks.what == "main") & (stocks.period == "全部")].set_index(["who", "key"])
    v = pd.concat([verdicts(quarters_of(who), read(f"middle_{who}"), single.loc[who]).assign(who=who) for who in GROUPS], ignore_index=True)
    save(v, "verdict")
    w = pd.DataFrame([dict(who=who) | advantage(quarters_of(who)) for who in ("electronics", *GROUPS)])
    save(w, "whole")
    save(industries(read("breakouts", dtype=dict(stock=str))), "industries")
    second = v[v.who == "others"].set_index("key").verdict
    word, kept = conclusion(w.set_index("who").label["others"], second, before.verdict)
    a = pd.DataFrame([dict(whole=w.set_index("who").label["others"], conclusion=word, kept="、".join(kept))])
    save(a, "answers")
    return w, v, a


# ---------- added after the results were known; description only ----------

def settings(table):
    """In how many settings of the other rules does a rule help, with and without buying breakouts only? gain: log points a year."""
    v, s, first = 400 * table.mean().to_numpy(), np.arange(2 ** len(RULES)), bits("breakout")
    rows = []
    for r in RULES[1:]:
        for on in (True, False):
            rest = s[((s & first) > 0) == on]
            rest = rest[(rest & bits(r)) == 0]
            d = v[rest | bits(r)] - v[rest]
            rows.append(dict(key=r, breakouts_only=on, settings=len(d), better=int((d > 0).sum()), gain=d.mean()))
    return pd.DataFrame(rows)


def after():
    t = pd.concat([settings(quarters_of(who)).assign(who=who) for who in ("electronics", *GROUPS)], ignore_index=True)
    save(t, "settings")
    return t


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["prepare", "check", "fake", "all", "summary", "after"])
    p.add_argument("--workers", type=int, default=6)
    a = p.parse_args()
    if a.stage == "prepare":
        CACHE.mkdir(exist_ok=True)
        with ProcessPoolExecutor(2, initializer=r53.enter, initargs=(r53.SKIP,)) as pool:
            print(list(pool.map(prepare, LABEL)))
    elif a.stage == "check":
        x = check(a.workers)
        save(x, "same_as_round_52")
        print(x.to_string(index=False))
    elif a.stage == "fake":
        x = fake(a.workers)
        save(x, "fake")
        print(len(x), "sets, mean", round(x.value.mean(), 4), "range leaves zero out in", int(x.out.sum()))
    elif a.stage == "all":
        everything(a.workers)
    elif a.stage == "after":
        print(after().round(2).to_string(index=False))
    else:
        for x in summarize():
            print(x.round(2).to_string(index=False), "\n")
