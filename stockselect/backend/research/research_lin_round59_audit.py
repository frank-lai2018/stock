"""Independent check of round 59: growth of revenue is worked out again from the raw monthly files, and marks, counts, accounts, random additions, other lists, coefficients, ranges, single trades,
idle money, contributions, labels, gates and decisions are worked out again with plain loops, without importing the programs of rounds 52, 57, 58 and 59.
Run:  python -X utf8 -W ignore research_lin_round59_audit.py [workers]"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
import csv
import math
import sys

import numpy as np
import pandas as pd

from research_lin_round51_audit import critical, spread
from research_lin_round52_audit import books, dividends, summary, trade
from research_lin_round57_audit import later, market, month_number, offices, solve

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round59", HERE / ".local"
KEYS, PERIODS, FULL = ("2012-16", "2017-26"), ("2012-16", "2017-23", "2024-26"), "2017-26"
GROUPS, STRATEGIES = ("electronics", "others", "survivors"), ("Q", "E2")
FORMS = dict(none=None, low=0, ten=10, now=20, thirty=30, fifty=50)
COLUMNS = ("breakout", "some", "much", "pattern", "order")
STEPS = ("shrinks", "month", "quarter", "g0", "g10", "g20", "g30", "g50", "g100")
VIEWS = dict(main=(40, True), hold20=(20, True), hold60=(60, True), below=(40, False))
SOME = (2, 7, 18, 47, 83, 110, 118, 127)                                 # combinations with a revenue rule that are run once more
SETS, TURNS, FAKES = (0, 57, 199), (0, 123, 499), (0, 57, 199)
ALL, REVENUE = 127, 2


# ---------- growth of revenue ----------

@lru_cache(maxsize=1)
def sales():
    """{(stock, month): ...}: revenue and that of the year before as the official monthly files printed them, in thousands; and the revenue files of this project, if a figure was out by the 15th of the next month."""
    own = {}
    for folder in (LOCAL / "lin_v2" / "early", LOCAL / "lin_v2"):
        with open(folder / "sales.csv", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                y, m = map(int, r["revenue_month"].split("-")[:2])
                k = month_number(y, m)
                if float(r["revenue"]) > 0 and r["available_date"] <= f"{(k + 1) // 12}-{(k + 1) % 12 + 1:02d}-15":
                    own[r["stock_id"], k] = float(r["revenue"])
    return {k: tuple(1000 * v if v > 0 else None for v in x[1:]) for k, x in offices().items()}, own


@lru_cache(maxsize=2)
def gone(key):
    """Companies whose prices are not in the database because they left the exchange."""
    d = pd.read_pickle(LOCAL / "lin_round43" / f"{key}.pkl")
    return {str(s) for s, o in zip(d["ids"], d["origin"]) if o == "absent"}


def pair(who, key, stock, month):
    """Revenue of a month and of the same month a year before."""
    office, own = sales()
    x = office.get((stock, month), (None, None))
    if who == "others" or None not in x:
        return x
    if stock in gone(key):
        return x[0], office.get((stock, month - 12), (None, None))[0]
    return own.get((stock, month)), own.get((stock, month - 12))


@lru_cache(maxsize=4)
def growth(who, key):
    """Percent by which the last month that is out on a Thursday, and the last three together, beat the year before."""
    m, done = market(who, key), {}
    last, three = np.full(m.pool.shape, np.nan), np.full(m.pool.shape, np.nan)
    for k, i in enumerate(m.t):
        day = m.days[i]
        month = month_number(day.year, day.month) - (1 if day.day > 15 else 2)
        for j, s in enumerate(m.ids):
            if (s, month) not in done:
                x = [pair(who, key, str(s), month - back) for back in range(3)]
                one = 100 * (x[0][0] / x[0][1] - 1) if None not in x[0] else math.nan
                all_ = 100 * (sum(a for a, _ in x) / sum(b for _, b in x) - 1) if all(None not in v for v in x) else math.nan
                done[s, month] = one, all_
            last[k, j], three[k, j] = done[s, month]
    return last, three


def grown(last, three, least):
    return True if least is None else last > 0 and (three > 0 if least == 0 else three >= least)


def step(last, three):
    """Which of the nine steps; -1 if a month is missing."""
    if last != last or three != three:
        return -1
    if last > 0 and three > 0:
        return 3 + sum(three >= e for e in (10, 20, 30, 50, 100))
    return 1 if last > 0 else 2 if three > 0 else 0


@lru_cache(maxsize=4)
def kinds(who, key):
    """0: no growth, 1: some, 2: at least 20%; and the nine steps."""
    last, three = growth(who, key)
    at = np.array([[step(a, b) for a, b in zip(x, y)] for x, y in zip(last, three)])
    return np.where(at < 0, np.nan, np.where(at >= 5, 2., np.where(at >= 3, 1., 0.))), at


def looser(who, key, least, m=None):
    """The market with another threshold."""
    m, (last, three) = m or market(who, key), growth(who, key)
    on = np.array([[grown(a, b, least) for a, b in zip(x, y)] for x, y in zip(last, three)])
    return SimpleNamespace(**vars(m) | dict(revenue=m.pool & on))


def cells(case):
    """Marks and percentages that differ from the program's inside the pool, and the line of counts."""
    who, key = case
    m, (last, three), (x, at) = market(who, key), growth(who, key), kinds(who, key)
    ids = [str(s) for s in pd.read_pickle(LOCAL / "lin_round57" / f"others_{key}.pkl" if who == "others" else LOCAL / "lin_round52" / f"{key}_filled.pkl")["ids"]]
    mine, theirs = [[str(s) for s in m.ids].index(s) for s in ids], np.load(LOCAL / "lin_round59" / f"growth_{who}_{key}.npz")
    pool, rows = m.pool[:, mine], []
    for name, a, b in (("最新一個月", last, theirs["last"]), ("近三個月", three, theirs["three"])):
        a = a[:, mine]
        rows.append((f"{who} {key} {name}查不查得到不同的股票數", 0, int(((np.isnan(a) != np.isnan(b)) & pool).sum())))
        rows.append((f"{who} {key} {name}成長幅度，最大差異", 0., float(np.nanmax(np.where(pool, np.abs(a - b), np.nan)))))
    other = np.array([[step(a, b) for a, b in zip(u, v)] for u, v in zip(theirs["last"], theirs["three"])])
    rows.append((f"{who} {key} 九段不同的股票數", 0, int(((at[:, mine] != other) & pool).sum())))
    rows.append((f"{who} {key} 現行條件標記不同的股票數", 0, int((((x == 2) != m.revenue) & m.pool).sum())))
    count = defaultdict(int)
    for k, i in enumerate(m.t):
        for j in np.flatnonzero(m.pool[k]):
            v = x[k, j]
            count["pool"] += 1
            count["unknown"] += v != v
            count["some"] += v == 1
            count["much"] += v == 2
            if m.above[i] and m.breakout[k, j]:
                for rule, on in (("Q", m.pattern[k, j]), ("E2", who == "electronics" and m.core[j])):
                    count[f"{rule}_all"] += bool(on)
                    count[f"{rule}_some"] += bool(on) and v == 1
                    count[f"{rule}_much"] += bool(on) and v == 2
    n = count["pool"]
    return rows, dict(who=who, account=key, evenings=len(m.t), pool=n / len(m.t), **{c: 100 * count[c] / n for c in ("unknown", "some", "much")}, **{f"{r}_{c}": count[f"{r}_{c}"] for r in STRATEGIES for c in ("all", "some", "much")})


# ---------- accounts ----------

def account(case):
    """One threshold of a strategy, or one combination of the seven rules with some growth."""
    who, key, on, n = case
    if who in STRATEGIES:
        m = looser("electronics", key, FORMS.get(on, on))
        return case, summary(m, *books(m, ALL, n, who == "E2")), None
    m = looser(who, key, 0)
    curves, counts = books(m, on, n)
    quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
    ends = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])]
    level = np.log(curves[:, [m.t0 - 1, *ends]]).mean(axis=0)
    return case, summary(m, curves, counts), pd.Series(np.diff(level), index=quarter[ends])


def additions(case):
    """As many stocks as have some growth on every Thursday, but random ones out of those that meet the other conditions and have not grown by 20%."""
    rule, key, n = case
    m, (x, _), official = market("electronics", key), kinds("electronics", key), rule == "E2"
    rng, more = np.random.default_rng([59, 2, STRATEGIES.index(rule), KEYS.index(key), n]), np.zeros(m.pool.shape, bool)
    for k in range(len(m.t)):
        j = [v for v in np.flatnonzero(m.pool[k]) if m.breakout[k, v] and (m.core[v] if official else m.pattern[k, v]) and x[k, v] in (0, 1)]
        more[k, j] = rng.permutation(x[k, j] == 1)
        assert more[k].sum() == sum(x[k, v] == 1 for v in j)
    z = SimpleNamespace(**vars(m) | dict(revenue=m.revenue | more))
    return case, {p: np.median(v, axis=1) for p, v in summary(z, *books(z, ALL, 100, official)).items()}


def other_list(case):
    """One other list, with 20% and with any growth."""
    rule, key, n = case
    m = market("electronics", key)
    order = np.random.default_rng([58, 3, STRATEGIES.index(rule), KEYS.index(key), n]).permutation(len(m.ids))
    if rule == "E2":                                                     # random companies until they bring as many breakouts with 20% growth as the AI list
        signals = np.zeros(len(m.ids), int)
        for k, i in enumerate(m.t):
            if m.above[i]:
                signals += m.pool[k] & m.breakout[k] & m.revenue[k]
        want, got, take = signals[m.core].sum(), 0, []
        for j in order:
            take.append(j)
            got += signals[j]
            if got >= want:
                break
    else:
        take = order[:len(order) // 2]
    on = np.isin(np.arange(len(m.ids)), take)
    base = SimpleNamespace(**vars(m) | (dict(core=on) if rule == "E2" else dict(pool=m.pool & on)))
    a, b = (summary(z, *books(z, ALL, 100, rule == "E2")) for z in (base, looser("electronics", key, 0, base)))
    return case, len(take), {p: (np.median(a[p][0]), np.median(b[p][0]), np.median(b[p][0] - a[p][0]), np.median(b[p][1] - a[p][1])) for p in a}


# ---------- stock by stock ----------

def evenings(case):
    """One row per Thursday; a set number shuffles the kinds of growth among the stocks of the evening."""
    who, key, tag = case
    m, (x, at), rows = market(who, key), kinds(who, key), []
    hold, above = VIEWS["main" if isinstance(tag, int) else tag]
    rng = np.random.default_rng([59, 4, tag]) if isinstance(tag, int) else None
    for k, i in enumerate(m.t):
        if i + 1 + hold >= len(m.days) or bool(m.above[i]) != above:
            continue
        j = np.array([v for v in np.flatnonzero(m.pool[k]) if x[k, v] == x[k, v]])
        kind = x[k, j] if rng is None else rng.permutation(x[k, j])
        y = np.array([later(m, i, v, hold) for v in j])
        got = {COLUMNS[c]: v for c, v in solve([m.breakout[k, j], kind == 1, kind == 2, m.pattern[k, j], np.where(m.foreign[k, j], np.where(m.high[k, j], 2, 1), 0)], y).items()}
        whole, sums = sum(y) / len(y), defaultdict(list)
        for v, s in zip(y, at[k, j]):
            sums[STEPS[s]].append(v)
        rows.append(dict(who=who, what=tag, day=m.days[i + 1]) | got | {s: sum(v) / len(v) - whole for s, v in sums.items()} | (dict(more=got["much"] - got["some"]) if "much" in got and "some" in got else {}))
    return pd.DataFrame(rows)


def single_trades(case):
    """Every breakout above the season line and its result under the selling rules."""
    who, key = case
    m, (last, three), (_, at) = market(who, key), growth(who, key), kinds(who, key)
    return pd.DataFrame([dict(market=who, account=key, day=m.days[i], stock=str(m.ids[j]), ret=100 * (trade(m, int(i), int(j), True, True)[0][-1] - 1), step=at[k, j], last=last[k, j], three=three[k, j],
                              strong=bool(m.pattern[k, j]), core=bool(who == "electronics" and m.core[j])) for k, i in enumerate(m.t) if m.above[i] for j in np.flatnonzero(m.pool[k] & m.breakout[k])])


def ledger(case):
    """1,000 accounts, one after the other: which part of them makes every trade, and how much of the money is in stocks."""
    rule, key, way = case
    m, official = looser("electronics", key, FORMS[way]), rule == "E2"
    T, todo, paths, count = len(m.days), [], {}, defaultdict(int)
    for k, i in enumerate(m.t):
        j = [x for x in np.flatnonzero(m.pool[k]) if m.above[i] and m.breakout[k, x] and m.revenue[k, x] and (m.core[x] if official else m.pattern[k, x])]
        if j:
            u = np.array([np.random.default_rng([43, int(m.ids[x]), m.days[i].toordinal()]).random(1000) for x in j])
            u += 2 * (m.seeded[j] if official else np.where(m.foreign[k, j], np.where(m.high[k, j], 2, 1), 0))[:, None]
            todo.append((int(i) + 1, j, np.argsort(-u, axis=0)))
            for x in j:
                paths[int(i) + 1, x] = trade(m, int(i), int(x), True, True)
    share = np.zeros(T)
    for a in range(1000):
        cash, inside, held = np.ones(T), np.zeros(T), {}
        for d, j, order in todo:
            held = {x: end for x, end in held.items() if end >= d}
            for x in (j[n] for n in order[:, a]):
                worth = cash[d - 1] + inside[d - 1]
                if len(held) >= 10 or cash[d] < worth / 20:
                    break
                if x in held:
                    continue
                v, ended = paths[d, x]
                money, end = min(worth / 10, cash[d]), d + len(v) - 1
                cash[d:] -= money
                inside[d:end + 1] += money * v
                if ended:
                    cash[end + 1:] += money * v[-1]
                held[x] = end if ended else T
                count[d, x] += 1
        share += inside / (cash + inside)
    spans = {"2012-16": [("2012-16", "2012", "2017")], FULL: [("2017-23", "2017", "2024"), ("2024-26", "2024", "2027"), (FULL, "2017", "2027")]}[key]
    parts = {p: 100 * np.mean(share[(m.days >= a) & (m.days < z)] / 1000) for p, a, z in spans}
    return case, {(m.days[d - 1], str(m.ids[x])): (count[d, x] / 1000, 100 * (v[-1] - 1)) for (d, x), (v, _) in paths.items()}, parts


# ---------- contributions, labels, gates ----------

def era(years):
    return np.array([PERIODS[0] if y < 2017 else PERIODS[1] if y < 2024 else PERIODS[2] for y in years])


def contributions(now, low):
    """What the revenue rule brings in both forms, a year in points, and the difference with its 95% range. now: quarters by all 128 combinations; low: the 64 with the rule, with some growth."""
    a = now[[str(c) for c in range(128)]].to_numpy().T
    b = a.copy()
    for c in low.columns:
        b[int(c)] = low[c].to_numpy()
    n, when = a.shape[1], era(int(q[:4]) for q in now.index)
    old, new = dividends(a)[1], dividends(b)[1]
    whole, none = 4 * a[ALL].mean(), 4 * a[0].mean()
    turn = lambda v: 100 * 4 * v * (math.exp(whole) - math.exp(none)) / (whole - none)
    d = new - old
    half = critical(n - 1, .05) * math.sqrt(((d - d.mean()) ** 2).sum() * n / (n - 1)) / n
    better = sum(b[c].sum() > a[c].sum() for c in range(128) if c & REVENUE)
    return dict(low_brings=turn(new.mean()), now_brings=turn(old.mean()), gap=turn(d.mean()), low=turn(d.mean() - half), high=turn(d.mean() + half), better=100 * better / 64, **{f"gap_{p}": turn(d[when == p].mean()) for p in PERIODS})


def judged(parts, low, high):
    if all(v > 0 for v in parts):
        return "站得住" if low > 0 else "可能有用"
    return "反而差" if all(v < 0 for v in parts) and high < 0 else "看不出來"


def concluded(a, b, words):
    """words: for both groups, for one of them, for the opposite in both."""
    useful = sum(x in ("站得住", "可能有用") for x in (a, b))
    if useful == 2:
        return words[0] if "站得住" in (a, b) else "看不出來"
    return words[1] if useful == 1 else words[2] if a == b == "反而差" else "看不出來"


def run(workers=6):
    rows = []

    def check(what, theirs, mine, close=1e-6):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close or (np.isnan(theirs) and np.isnan(mine))
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name, folder=OUT, **q: pd.read_csv(folder / f"{name}.csv", encoding="utf-8-sig", **q)
    main = [(rule, k, way, 1000) for k in KEYS[::-1] for rule in STRATEGIES for way in FORMS]
    finer = [(rule, k, v, 1000) for k in KEYS[::-1] for rule in STRATEGIES for v in range(5, 50, 5) if v not in FORMS.values()]
    some = [(who, k, s, 300) for k in KEYS[::-1] for who in GROUPS for s in SOME]
    fake = [(rule, k, n) for k in KEYS[::-1] for rule in STRATEGIES for n in SETS]
    turns = [(rule, k, n) for k in KEYS[::-1] for rule in STRATEGIES for n in TURNS]
    looks = [(who, k, tag) for who in GROUPS for tag in (VIEWS if who != "survivors" else ("main",)) for k in KEYS] + [(who, k, n) for who in GROUPS[:2] for n in FAKES for k in KEYS]
    pairs = [(who, k) for who in GROUPS[:2] for k in KEYS]
    with ProcessPoolExecutor(workers) as pool:
        jobs = [[pool.submit(f, c) for c in x] for f, x in ((account, main + finer + some), (ledger, [c[:3] for c in main]), (additions, fake), (other_list, turns), (evenings, looks), (cells, pairs), (single_trades, pairs))]
        first, books_, second, third, fourth, fifth, singles = ([f.result() for f in x] for x in jobs)
    # marks and counts
    for part, _ in fifth:
        for what, theirs, mine in part:
            check(what, theirs, mine)
    c, mine = r("counts").set_index(["who", "account"]), pd.DataFrame([x for _, x in fifth]).set_index(["who", "account"])
    for who, key in pairs:
        for name in c.columns:
            check(f"檔數表 {who} {key} {name}", float(c.loc[(who, key), name]), float(mine.loc[(who, key), name]))
    # accounts
    t, kept = r("accounts").set_index(["rule", "way", "segment"]), {case: spans for case, spans, _ in first}
    check("帳戶表的列數", len(t), 2 * 6 * 4)
    for rule, key, way, n in main:
        for p, x in kept[rule, key, way, n].items():
            base = kept[rule, key, "now", n][p]
            got = dict(cagr=np.median(x[0]), mdd=np.median(x[1]), entries=np.median(x[2]), more=np.median(x[0] - base[0]), better=100 * np.mean(x[0] - base[0] > 1e-9), mdd_gap=np.median(x[1]) - np.median(base[1]))
            for name, v in got.items():
                check(f"{rule} {way} {p} {name}", float(t.loc[(rule, way, p), name]), float(v))
    quarters, middle = {who: r(f"quarters_{who}").set_index("quarter") for who in GROUPS}, {who: r(f"middle_{who}") for who in GROUPS}
    for (who, key, on, n), spans, more in first:
        if who in GROUPS:
            check(f"{who} 組合 {on} 放寬 {key} 每季平均成長，最大差異", 0., float(np.abs(quarters[who][str(on)].reindex(more.index) - more).max()), 1e-7)
            x = middle[who][middle[who].on == on].set_index("segment")
            for p, y in spans.items():
                check(f"{who} 組合 {on} 放寬 {p} 年化、回檔、筆數中位數，最大差異", 0., float(np.abs(x.loc[p, ["cagr", "mdd", "entries"]].to_numpy(float) - np.median(y, axis=1)).max()))
    w = r("added").set_index(["rule", "set", "segment"])
    for (rule, key, n), spans in second:
        for p, y in spans.items():
            check(f"隨機補進 {rule} 第 {n} 次 {p}，最大差異", 0., float(np.abs(w.loc[(rule, n, p), ["cagr", "mdd", "entries"]].to_numpy(float) - y).max()))
    x = r("lists").set_index(["rule", "n", "segment"])
    for (rule, key, n), size, got in third:
        for p, v in got.items():
            y = x.loc[(rule, n, p)]
            check(f"別的名單 {rule} 第 {n} 份 {p}，最大差異", 0., float(np.abs(y[["now", "then", "more", "deeper"]].to_numpy(float) - v).max()))
            check(f"別的名單 {rule} 第 {n} 份 {p} 公司數", int(y.companies), size)
    # stock by stock
    d, s = pd.concat(fourth, ignore_index=True), r("stocks")
    when, mean = era(d.day.dt.year), {}
    for (who, what, key), g in s[(s.evenings > 0) & ~s.key.isin(["market", "stocks"])].groupby(["who", "what", "key"], sort=False):
        worst, on = 0., (d.who == who) & (d.what == what) & d[key].notna()
        for y in g.itertuples():
            v = d[on & ((y.period == "全部") | (when == y.period))]
            got = spread(v[key].to_numpy(), np.ones(len(v)), v.day, .01)
            mean[who, what, key, y.period] = got
            worst = max(worst, abs(y.evenings - len(v)), *np.abs(np.array([y.value, y.low, y.high]) - got))
        check(f"個股 {who} {what} {key} 平均與範圍，最大差異", 0., float(worst), 1e-4)
    f = r("fake").set_index(["who", "set"])
    for who in GROUPS[:2]:
        for n in FAKES:
            v = d[(d.who == who) & (d.what == n) & d.some.notna()]
            for name, y in zip(("value", "low", "high"), spread(v.some.to_numpy(), np.ones(len(v)), v.day, .01)):
                check(f"假標記 {who} 第 {n} 組 {name}", float(f.loc[(who, n), name]), float(y), 1e-4)
        g = f.loc[who]
        check(f"假標記 {who} 範圍沒包含零的組數", int(g.out.sum()), int(((g.low > 0) | (g.high < 0)).sum()))
    # labels and answers
    v, mark = r("labels").set_index(["who", "key"]), {}
    for who in GROUPS:
        for key in ("some", "more"):
            parts, (value, low, high) = [mean[who, "main", key, p][0] for p in PERIODS], mean[who, "main", key, "全部"]
            mark[who, key] = judged(parts, low, high)
            check(f"{who} {key} 判定", v.label[who, key], mark[who, key])
            check(f"{who} {key} 平均、範圍、三個時期，最大差異", 0., float(np.abs(v.loc[(who, key), ["value", "low", "high", *(f"value_{p}" for p in PERIODS)]].to_numpy(float) - [value, low, high, *parts]).max()), 1e-4)
    a, brings = r("against").set_index("who"), {}
    for who in GROUPS:
        old = r("quarters_filled", HERE / "research" / "lin_round52") if who == "electronics" else r(f"quarters_{who}", HERE / "research" / "lin_round57")
        brings[who] = contributions(old.set_index("quarter"), quarters[who])
        for name, y in brings[who].items():
            check(f"{who} 營收規則的貢獻 {name}", float(a[name][who]), float(y), 1e-4)
    one = concluded(mark["electronics", "some"], mark["others", "some"], ("小幅成長也有用", "只在一群有用", "看不出來"))
    more = concluded(mark["electronics", "more"], mark["others", "more"], ("成長越多越好", "只在一群越多越好", "反而越多越差"))
    x, y = brings["electronics"], brings["others"]
    two = "放寬比較好" if min(x["gap"], y["gap"]) > 0 and max(x["low"], y["low"]) > 0 else "放寬比較差" if max(x["gap"], y["gap"]) < 0 and min(x["high"], y["high"]) < 0 else "分不出高下"
    z = r("answers").iloc[0]
    check("第一問 小幅減沒成長", z["some"], one)
    check("第一問 大幅減小幅", z["more"], more)
    check("第二問", z["second"], two)
    # gates, from the tables on file
    g, x, w = r("gates").set_index(["rule", "gate"]), r("lists"), r("added")
    check("五關表的列數", len(g), 10)
    for rule in STRATEGIES:
        y, z_, n = t.loc[(rule, "low")], w[(w.rule == rule) & (w.segment == FULL)].set_index("set").cagr, x[x.rule == rule]
        check(f"{rule} 隨機補進的次數", 201, len(z_))
        beaten = 100 * np.mean([z_[-1] - z_[k] > 1e-9 for k in range(200)])
        better, worst = 100 * np.mean(n[n.segment == FULL].more > 1e-9), min(np.median(n[n.segment == p].more) for p in PERIODS)
        lines = {"多數順序賺更多": (y.better[FULL], y.better[FULL] >= 75), "三個時期都沒有少賺": (min(y.more[p] for p in PERIODS), min(y.more[p] for p in PERIODS) >= -1e-9),
                 "回檔沒有變深": (min(y.mdd_gap[p] for p in PERIODS), min(y.mdd_gap[p] for p in PERIODS) >= -1 - 1e-9), "不是只因為買得多": (beaten, beaten >= 95), "換名單也有用": (better, better >= 80 and worst >= -1e-9)}
        for name, (value, ok) in lines.items():
            check(f"五關 {rule} {name}", float(g.loc[(rule, name), "value"]), float(value), 1e-5)
            check(f"五關 {rule} {name} 過不過", bool(g.loc[(rule, name), "passed"]), bool(ok))
        word = "建議放進前瞻紀錄" if one == "小幅成長也有用" and all(ok for _, ok in lines.values()) else "不改"
        check(f"決定 {rule}", g.loc[(rule, "多數順序賺更多"), "decision"], word)
        check(f"決定 {rule}（答案表）", z[rule], word)
    # single trades
    b, mine = r("breakouts", dtype=dict(stock=str), parse_dates=["day"]), pd.concat(singles, ignore_index=True)
    y = b.merge(mine, on=["market", "account", "day", "stock"], how="outer", suffixes=("", "_own"), indicator=True)
    check("季線上的突破筆數", len(b), len(mine))
    check("突破清單不同的筆數", 0, int((y._merge != "both").sum()))
    check("突破每筆報酬，最大差異", 0., float((y.ret - y.ret_own).abs().max()))
    for name in ("last", "three"):
        check(f"突破當晚營收成長 {name}，查不查得到不同的筆數", 0, int((y[name].isna() != y[f"{name}_own"].isna()).sum()))
        check(f"突破當晚營收成長 {name}，最大差異", 0., float((y[name] - y[f"{name}_own"]).abs().max()))
    check("突破的型態或名單標記不同的筆數", 0, int(((y.strong.astype(bool) != y.strong_own) | (y.core.astype(bool) != y.core_own)).sum()))
    z = r("by_step").set_index(["market", "group", "step"])
    check("九段表的列數", len(z), 9 * 5)
    for who, group, name in z.index:
        e = mine[(mine.market == who) & (mine.step == STEPS.index(name)) & (mine.strong if group == "Q" else mine.core if group == "E2" else True)].ret
        for n, v in dict(breakouts=len(e), ret=sum(e) / len(e), middle=np.median(e), doubled=sum(e >= 100)).items():
            check(f"九段 {who} {group} {name} {n}", float(z.loc[(who, group, name), n]), float(v))
    # added after the results were known: thresholds in steps of five
    f, named = r("every_five").set_index(["rule", "least", "segment"]), {v: k for k, v in FORMS.items()}
    check("11 種門檻表的列數", len(f), 2 * 11 * 4)
    for rule in STRATEGIES:
        for key in KEYS:
            for v in range(0, 55, 5):
                for p, y in kept[rule, key, named.get(v, v), 1000].items():
                    check(f"門檻 {rule} {v}% {p} 年化、回檔、筆數中位數，最大差異", 0., float(np.abs(f.loc[(rule, v, p), ["cagr", "mdd", "entries"]].to_numpy(float) - np.median(y, axis=1)).max()))
    # what the accounts trade
    x, own, parts, each = r("trades", dtype=dict(stock=str), parse_dates=["day"]), {}, r("invested").set_index(["rule", "way", "segment"]).invested, r("each").set_index(["rule", "account", "way"])
    check("資金比例表的列數", len(parts), 2 * 6 * 4)
    check("每筆平均表的列數", len(each), 2 * 2 * 6)
    for (rule, key, way), got, inside in books_:
        for p, v in inside.items():
            check(f"資金在股票裡的比例 {rule} {way} {p}", float(parts[rule, way, p]), float(v))
        taken, gain = sum(v[0] for v in got.values()), sum(v[0] * v[1] for v in got.values())
        for name, v in dict(taken=taken, gain=gain, each=gain / taken).items():
            check(f"帳戶的交易 {rule} {key} {way} {name}", float(each.loc[(rule, key, way), name]), float(v), 1e-5)
        if way in ("now", "low"):
            own |= {(rule, key, way, day, stock): v for (day, stock), v in got.items()}
    x = x.set_index(["rule", "account", "way", "day", "stock"])
    check("兩種買法的交易筆數", len(x), len(own))
    check("兩種買法的交易清單", "一樣", "一樣" if set(x.index) == set(own) else "不同")
    check("每筆有多少帳戶買到，最大差異", 0., max(abs(a - own[k][0]) for k, a in x.taken.items()))
    check("每筆報酬，最大差異", 0., max(abs(a - own[k][1]) for k, a in x.ret.items()))
    x, worst = r("moves", dtype=dict(stock=str), parse_dates=["day"]).set_index(["rule", "account", "day", "stock"]), 0.
    check("買賣差在哪的筆數", len(x), len({(k[0], k[1], *k[3:]) for k in own}))
    for k, y in zip(x.index, x.itertuples()):
        a, b = (own.get((*k[:2], way, *k[2:])) for way in ("now", "low"))
        worst = max(worst, abs(y.now - (a or [0])[0]), abs(y.low - (b or [0])[0]), abs(y.effect - ((b or [0])[0] - (a or [0])[0]) * (a or b)[1] / 10))
    check("買賣差在哪，最大差異", 0., worst)
    x = pd.DataFrame(rows)
    x.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig", float_format="%.8f")
    print(x[~x.same].to_string(index=False) if not x.same.all() else "", "same", int(x.same.sum()), "of", len(x))


if __name__ == "__main__":
    run(*map(int, sys.argv[1:]))
