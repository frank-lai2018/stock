"""Independent check of round 62: numbers and orders are dealt again, accounts with every rule switched on or off, the regression stock by stock, what every rule adds, ranges, labels,
worlds without any rule and all tables are worked out again with plain loops, without importing the programs of rounds 52, 57, 60, 61 and 62. The marks are those of the audits of rounds 60 and 61.
Run:  python -X utf8 -W ignore research_lin_round62_audit.py [workers]"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import csv
import math
import sys

import numpy as np
import pandas as pd

from research_lin_round51_audit import critical
from research_lin_round52_audit import summary
from research_lin_round60_audit import FULL, KEYS, PERIODS, TODAY, drawn, middle, share
from research_lin_round61_audit import company

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round62", HERE / ".local"
WHO, RULES, SPANS = ("electronics", "others"), ("breakout", "revenue", "pattern", "order", "above", "weak", "trail"), (*PERIODS, FULL)
EVERY = 50                                                                  # every 50th set of numbers is run again


# ---------- numbers and orders ----------

def dealt():
    """Numbers of round 60, weekdays and holding times dealt evenly, an order of the seven rules for every set."""
    small = [dict(x) for kind, x in drawn() if kind == "small"]
    rng = np.random.default_rng([62, 1])
    days, holds = [k % 5 for k in rng.permutation(500)], [(30, 40, 50)[k % 3] for k in rng.permutation(500)]
    return {n: x | dict(day=d, hold=h, order=[int(k) for k in rng.permutation(7)]) for n, (x, d, h) in enumerate(zip(small, days, holds), 1)}


def way(order):
    """Which rules are on in the eight accounts of a set."""
    return [frozenset(order[:k]) for k in range(8)]


def code(rules):
    return sum(2 ** k for k in rules)


# ---------- accounts ----------

def seen(a, x):
    """What every rule of choice lets through with the numbers x on one evening of the week."""
    on = np.array([a["days"][i].weekday() == x["day"] for i in a["t"]])
    f = lambda name: a[name][on]
    pool = f("base") & f(f"amount_{x['amount']}") & f(f"line_known_{x['line']}") & f(f"weeks_known_{x['weeks']}")
    let = [f(f"line_{x['line']}") & f(f"weeks_{x['weeks']}") & f("rises"), f(f"growth_{x['growth']}"), f("score") >= x["traits"]]
    layer = np.where(f("run") >= x["foreign"], np.where(f(f"high_{x['high']}"), 2, 1), 0)
    return SimpleNamespace(key=a["key"], days=a["days"], ids=a["ids"], t0=a["t0"], t=a["t"][on], pool=pool, let=let, layer=layer, above=a[f"above_{x['market']}"], weak=a[f"bear_{x['market']}"], **{k: a[k] for k in ("o", "l", "last", "sell", "stop")})


def trade(m, i, j, x, weak, trail):
    """Value of one unit of money on every day from the purchase at the open after evening i until it is sold; and whether it is sold."""
    T, paid, value, wanted = len(m.days), m.o[i + 1, j] * 1.001, [], False
    peak, floor = m.o[i + 1, j], paid * (1 - x["stop"] / 100) if trail else -math.inf
    for d in range(i + 1, T):
        op, low, close, can = m.o[d, j], m.l[d, j], m.last[d, j], m.sell[d, j]
        wanted = wanted or (weak and d > i + 1 and bool(m.weak[d - 1])) or (not trail and d >= i + 1 + x["hold"])
        if can:
            if wanted or op <= floor:
                return np.array([*value, op * .999 / paid - .006]), True
            if low <= floor:
                return np.array([*value, floor * .999 / paid - .006]), True
        elif low <= floor:
            wanted = True
        value.append(close * .999 / paid - .006)
        if m.stop[j] == d:
            return np.array(value), True
        peak = max(peak, close)
        wanted = wanted or (trail and close <= peak * (1 - x["trail"] / 100))
    return np.array(value), False


def books(m, x, on, n):
    """n accounts, one after the other, under the rules of `on`."""
    T, slots, paths, todo = len(m.days), x["slots"], {}, []
    for k, i in enumerate(m.t):
        if (4 in on and not m.above[i]) or (4 not in on and 5 in on and m.weak[i]):
            continue
        ok = m.pool[k].copy()
        for r in range(3):
            if r in on:
                ok &= m.let[r][k]
        j = np.flatnonzero(ok)
        if len(j):
            u = np.random.default_rng([62, 2, m.days[i].toordinal()]).random((n, len(m.ids)))[:, j].T
            todo.append((int(i), j, np.argsort(-(u + (2 * m.layer[k, j][:, None] if 3 in on else 0)), axis=0)))
    curves, counts = np.ones((n, T)), np.zeros((n, T), int)
    for a in range(n):
        gain, cash, held, after, done, upto = np.zeros(T), 1., {}, np.zeros(T + 1), 0., 0
        for i, j, order in todo:
            d = i + 1
            for v in [v for v, (end, _) in held.items() if end < d]:
                cash += held.pop(v)[1]
            done += after[upto:d].sum()
            upto = d
            worth = 1 + gain[d - 1] + done
            for v in j[order[:, a]] if len(held) < slots else ():
                v = int(v)
                if v in held:
                    continue
                if len(held) >= slots or cash < worth / slots * .5:
                    break
                if (i, v) not in paths:
                    paths[i, v] = trade(m, i, v, x, 5 in on, 6 in on)
                path, ended = paths[i, v]
                money, end = min(worth / slots, cash), d + len(path) - 1
                cash -= money
                gain[d:end + 1] += money * (path - 1)
                if ended:
                    after[end + 1] += money * (path[-1] - 1)
                held[v] = (end if ended else T, money * path[-1])
                counts[a, d] += 1
        curves[a] = 1 + gain + np.cumsum(after[:T])
    return curves, counts


def account(case):
    who, key, n, x, on = case
    m = seen(company("Q" if who == "electronics" else who, key), x)
    curves, counts = books(m, x, on, 200)
    quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
    ends = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])]
    level = np.log(curves[:, [m.t0 - 1, *ends]]).mean(axis=0)
    return (who, key, n, code(on)), {p: np.median(v, axis=1) for p, v in summary(m, curves, counts).items()}, pd.Series(np.diff(level), index=quarter[ends])


# ---------- stock by stock ----------

def evenings(case):
    """Coefficients of one set of numbers by the normal equations, one row per evening above the season line with a full window."""
    who, key, n, x = case
    m, rows, T = seen(company("Q" if who == "electronics" else who, key), x), [], None
    T = len(m.days)
    for k, i in enumerate(m.t):
        if not m.above[i] or i + 1 + x["hold"] >= T:
            continue
        j, y = np.flatnonzero(m.pool[k]), []
        for v in j:
            on = np.flatnonzero(m.sell[i + 1 + x["hold"]:, v])
            y.append(100 * ((m.o[i + 1 + x["hold"] + on[0], v] if len(on) else m.last[-1, v]) / m.o[i + 1, v] - 1))
        y, columns = np.array(y), [*(let[k, j].astype(float) for let in m.let), m.layer[k, j].astype(float)]
        fine = [c for c in range(4) if (columns[c] > 0).sum() >= 3 and (columns[c] == 0).sum() >= 3]
        a = np.column_stack([np.ones(len(j)), *[columns[c] for c in fine]])
        b = np.linalg.pinv(a.T @ a) @ (a.T @ y)
        rows.append(dict(who=who, n=n, day=m.days[i + 1]) | {RULES[c]: b[1 + z] for z, c in enumerate(fine)})
    return pd.DataFrame(rows, columns=["who", "n", "day", *RULES[:4]])


# ---------- what every rule adds, and what it is called ----------

def spread(v, day, level=.01):
    """Mean and half the width of its range when a quarter counts as one draw."""
    mean, parts = sum(v) / len(v), defaultdict(float)
    for x, d in zip(v, day):
        parts[d.year, (d.month - 1) // 3] += x - mean
    n = len(parts)
    return mean, critical(n - 1, level) * math.sqrt(sum(x * x for x in parts.values()) * n / (n - 1)) / len(v)


def name_of(eras, better, sure):
    if min(eras) > 0 and better >= 75:
        return "站得住" if sure else "可能有用"
    return "幫倒忙" if max(eras) < 0 and better <= 25 else "看不出來"


def judged(growth, fall, sets, looks):
    """growth: {(set, code): growth by quarter}, fall: {(span, set, code): deepest fall}, looks: coefficients by evening. One line per rule."""
    index = next(iter(growth.values())).index
    year = np.array([int(s[:4]) for s in index])
    era = [year < 2017, (year >= 2017) & (year < 2024), year >= 2024]
    ends = [np.mean([growth[n, c].to_numpy() for n in sets], axis=0) for c in (127, 0)]
    turn = lambda log, on: 100 * log * (math.exp(4 * ends[0][on].mean()) - math.exp(4 * ends[1][on].mean())) / (4 * ends[0][on].mean() - 4 * ends[1][on].mean())
    rows, added = [], {}
    for k, rule in enumerate(RULES):
        one, soft, by_day, by_place = [], defaultdict(list), defaultdict(list), defaultdict(list)
        for n, x in sets.items():
            place = x["order"].index(k)
            before, then = code(x["order"][:place]), code(x["order"][:place + 1])
            one.append(growth[n, then].to_numpy() - growth[n, before].to_numpy())
            by_day[x["day"]].append(400 * one[-1].mean())
            for p in ("2012-16", FULL):
                soft[p].append(fall[p, n, then] - fall[p, n, before])
            by_place[place].append((turn(4 * one[-1].mean(), np.ones(len(year), bool)), soft[FULL][-1]))
        mean = np.mean(one, axis=0)
        n = len(mean)
        half = critical(n - 1, .01) * math.sqrt(((mean - mean.mean()) ** 2).sum() * n / (n - 1)) / n
        eras, better = [4 * mean[on].mean() for on in era], 100 * sum(v.sum() > 0 for v in one) / len(one)
        stock = spread(*zip(*[(v, d) for v, d in zip(looks[rule], looks.day) if v == v])) if k < 4 else (math.nan, math.nan)
        all_ = np.ones(len(year), bool)
        rows.append(dict(key=rule, verdict=name_of(eras, better, mean.mean() > half or (k < 4 and stock[0] > stock[1])), calmer=all(sum(v) / len(v) >= 1 for v in soft.values()), gain=turn(4 * mean.mean(), all_), low=turn(4 * (mean.mean() - half), all_),
                         high=turn(4 * (mean.mean() + half), all_), better=better, **{f"gain_{p}": turn(v, on) for p, v, on in zip(PERIODS, eras, era)}, **{f"fall_{p}": sum(v) / len(v) for p, v in soft.items()}, stock=stock[0], stock_low=stock[0] - stock[1], stock_high=stock[0] + stock[1]))
        added[rule] = one, {d: sum(v) / len(v) for d, v in by_day.items()}, {p: (*(sum(x) / len(v) for x in zip(*v)), len(v)) for p, v in by_place.items()}
    return pd.DataFrame(rows).set_index("key"), added


def run(workers=6):
    rows = []

    def check(what, theirs, mine, close=1e-6):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close or (np.isnan(theirs) and np.isnan(mine))
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name, folder=OUT, **q: pd.read_csv(folder / f"{name}.csv", encoding="utf-8-sig", **q)
    sets, d = dealt(), r("results")
    check("結果表的列數", len(d), 500 * 8 * 2 * 4)
    file = r("settings", dtype=dict(order=str)).set_index("n")
    check("設定的組數", len(file), 500)
    for n, x in sets.items():
        if any(file[k][n] != v for k, v in x.items() if k != "order") or file.order[n] != "".join(map(str, x["order"])):
            check(f"第 {n} 組的數字和順序", 0, 1)
    growth = {who: pd.read_pickle(LOCAL / "lin_round62" / f"quarters_{who}.pkl") for who in WHO}
    looks = {who: pd.read_pickle(LOCAL / "lin_round62" / f"evenings_{who}.pkl") for who in WHO}
    some = [(who, key, n, sets[n], on) for key in KEYS[::-1] for who in WHO for n in list(sets)[::EVERY] for on in way(sets[n]["order"])]
    with ProcessPoolExecutor(workers) as pool:
        stocks = [pool.submit(evenings, (who, key, n, sets[n])) for key in KEYS[::-1] for who in WHO for n in list(sets)[::EVERY]]
        done = list(pool.map(account, some, chunksize=1))
        stocks = pd.concat([f.result() for f in stocks], ignore_index=True)
    at = d.set_index(["who", "n", "on", "segment"]).sort_index()
    for (who, key, n, c), spans, quarter in done:
        for p, v in spans.items():
            check(f"{who} 第 {n} 組 {c} {p} 年化、回檔、筆數，最大差異", 0., float(np.abs(at.loc[(who, n, c, p), ["cagr", "mdd", "entries"]].to_numpy(float) - v).max()))
        check(f"{who} 第 {n} 組 {c} {key} 每季成長，最大差異", 0., float(np.abs(growth[who][n, c].loc[quarter.index] - quarter).max()), 1e-7)
    for who in WHO:
        a = looks[who][looks[who].n.isin(list(sets)[::EVERY])].merge(stocks[stocks.who == who], on=["n", "day"], suffixes=("", "_mine"))
        check(f"{who} 個股迴歸的晚上", len(a), int((stocks.who == who).sum()))
        check(f"{who} 個股迴歸的晚上，和程式的一樣多", len(a), int(looks[who].n.isin(list(sets)[::EVERY]).sum()))
        for k in RULES[:4]:
            check(f"{who} {k} 係數，最大差異", 0., float((a[k] - a[f"{k}_mine"]).abs().max()))
            check(f"{who} {k} 係數，缺的晚上不同", 0, int((a[k].isna() != a[f"{k}_mine"].isna()).sum()))
    # labels, by weekday, worlds without any rule
    v, days, places, worlds, now = r("verdict").set_index(["who", "key"]), r("by_day").set_index(["who", "key"]), r("by_place").set_index(["who", "key", "before"]), {}, {}
    check("先開了幾條的列數", len(places), 2 * 7 * 7)
    sign = np.random.default_rng([62, 3]).choice([-1, 1], (1000, 60))
    for who in WHO:
        g = {c: growth[who][c] for c in growth[who]}
        fall = {(p, n, c): m for w, n, c, p, m in zip(d.who, d.n, d.on, d.segment, d.mdd) if w == who}
        mine, added = judged(g, fall, sets, looks[who])
        now[who] = mine
        for k in RULES:
            for c in mine.columns:
                check(f"{who} {k} {c}", v.loc[(who, k), c] if c == "verdict" else float(v.loc[(who, k), c]), mine[c][k] if c == "verdict" else float(mine[c][k]))
            for day in range(5):
                check(f"{who} {k} 星期 {day + 1} 看", float(days.loc[(who, k), str(day)]), added[k][1][day])
            for before, mine_ in added[k][2].items():
                for c, x in zip(("gain", "fall", "sets"), mine_):
                    check(f"{who} {k} 前面已開 {before} 條，{c}", float(places.loc[(who, k, before), c]), float(x))
        year = np.array([int(s[:4]) for s in growth[who].index])
        for w in range(40):
            for i, k in enumerate(RULES):
                one = np.array(added[k][0]) * sign[w]
                mean = one.mean(axis=0)
                half = critical(59, .01) * math.sqrt(((mean - mean.mean()) ** 2).sum() * 60 / 59) / 60
                sure = mean.mean() > half
                if i < 4 and not sure:
                    turned = [(x * sign[w][(t.year - 2012) * 4 + (t.month - 1) // 3], t) for x, t in zip(looks[who][k], looks[who].day) if x == x]
                    a, b = spread(*zip(*turned))
                    sure = a > b
                worlds[who, w, k] = name_of([mean[on].mean() for on in (year < 2017, (year >= 2017) & (year < 2024), year >= 2024)], 100 * float((one.sum(axis=1) > 0).mean()), sure)
    f = r("fake").set_index("key")
    pass_ = lambda s: s in ("站得住", "可能有用")
    saved = r("fake_worlds").set_index(["who", "world"])                       # the first worlds, label by label
    for (who, w, k), label in worlds.items():
        if saved.loc[(who, w), k] != label:
            check(f"{who} 假的世界第 {w} 個，{k}", saved.loc[(who, w), k], label)
    check("對過標籤的假世界", len(saved), 2 * 40)
    for k in RULES:
        for w, x in ((w, saved.loc[w]) for w in WHO):
            check(f"{w} {k} 假世界過關的比例，和前 40 個相差（容許抽樣誤差）", float(f[w][k]), 100 * float(x[k].map(pass_).mean()), 16)
        check(f"{k} 兩群一起過關的比例不會超過單獨一群", 1, int(f.both[k] <= min(f.electronics[k], f.others[k]) + 1e-9))
    # answers and tables
    a, old = r("answers").set_index("key"), {}
    for who, folder in (("electronics", "lin_round52"), ("others", "lin_round57")):
        with open(HERE / "research" / folder / ("verdict_filled.csv" if who == "electronics" else "verdict.csv"), encoding="utf-8-sig", newline="") as file:
            old[who] = {v["key"]: v for v in csv.DictReader(file) if v.get("who", "others") == "others"}
    for k in RULES:
        x, y = (pass_(now[who].verdict[k]) for who in WHO)
        want = "怎麼換都有用" if x and y else "只在電子股有用" if x else "只在非電子股有用" if y else "幫倒忙" if all(now[who].verdict[k] == "幫倒忙" for who in WHO) else "看不出來"
        check(f"{k} 的答案", a.answer[k], want)
        for who in WHO:
            check(f"{k} {who} 以前的標籤", a[f"verdict_{who}"][k], old[who][k]["verdict"])
            check(f"{k} {who} 以前每年多幾點", float(a[f"gain_{who}"][k]), float(old[who][k]["gain"]))
            check(f"{k} {who} 以前變好的搭配", float(a[f"contexts_{who}"][k]), float(old[who][k]["contexts"]))
    etf = r("etf", HERE / "research" / "lin_round52").set_index("segment").etf
    value = {k: dict(zip(g.n, zip(g.cagr, g.mdd, g.entries))) for k, g in d.groupby(["who", "on", "segment"])}
    t = r("whole").set_index(["who", "segment"])
    for who in WHO:
        for p in SPANS:
            none, full = value[who, 0, p], value[who, 127, p]
            want = dict(none=middle(v[0] for v in none.values()), all=middle(v[0] for v in full.values()), none_mdd=middle(v[1] for v in none.values()), all_mdd=middle(v[1] for v in full.values()), better=share(sets, lambda n: full[n][0] > none[n][0]),
                        ahead=share(full.values(), lambda v: v[0] > etf[p]), none_ahead=share(none.values(), lambda v: v[0] > etf[p]))
            for c, v in want.items():
                check(f"{who} {p} {c}", float(t.loc[(who, p), c]), float(v))
    # the short version
    keep = [k for i, k in enumerate(RULES) if all(pass_(now[who].verdict[k]) for who in WHO) or all(now[who].calmer[k] for who in WHO)]
    s, t = r("short_results"), r("short").set_index(["who", "segment"])
    check("精簡版的規則", t.rules.iloc[0], "、".join(keep))
    check("精簡版只跑了一種搭配", sorted(set(s.on))[0] if s.on.nunique() == 1 else -1, code([RULES.index(k) for k in keep]))
    small = {k: dict(zip(g.n, zip(g.cagr, g.mdd, g.entries))) for k, g in s.groupby(["who", "segment"])}
    for who in WHO:
        change = {}
        for p in SPANS:
            x, full = small[who, p], value[who, 127, p]
            change[p] = [middle(x[n][c] - full[n][c] for n in sets) for c in range(3)]
            want = dict(cagr=middle(v[0] for v in x.values()), cagr_all=middle(v[0] for v in full.values()), mdd=middle(v[1] for v in x.values()), mdd_all=middle(v[1] for v in full.values()), change=change[p][0], deeper=change[p][1], more=change[p][2], better=share(sets, lambda n: x[n][0] - full[n][0] > 1e-10))
            for c, v in want.items():
                check(f"{who} {p} 精簡版 {c}", float(t.loc[(who, p), c]), float(v))
        want = all(change[p][0] >= -1 for p in PERIODS) and all(change[p][1] >= -1 for p in ("2012-16", FULL))
        check(f"{who} 精簡版夠用", str(bool(t.loc[(who, FULL), "enough"])), str(want))
    some = [(who, key, n, sets[n], frozenset(RULES.index(k) for k in keep)) for key in KEYS[::-1] for who in WHO for n in list(sets)[::4 * EVERY]]
    with ProcessPoolExecutor(workers) as pool:
        for (who, key, n, c), spans, _ in pool.map(account, some, chunksize=1):
            for p, v in spans.items():
                check(f"{who} 第 {n} 組，精簡版 {p} 年化、回檔、筆數，最大差異", 0., float(np.abs(np.array(small[who, p][n]) - v).max()))
    check("same_as_before，和存檔的最大差異", 0., float(r("same_as_before").gap.max()))
    a = pd.DataFrame(rows)
    a.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    return a


if __name__ == "__main__":
    a = run(int(sys.argv[1]) if len(sys.argv) > 1 else 6)
    print(a[~a.same].to_string(), f"\n{int(a.same.sum())} of {len(a)} the same")
