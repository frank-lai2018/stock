"""Independent check of round 60: the settings are drawn again, every mark of every choice is worked out again day by day from prices, foreign buying and the raw monthly revenue files,
and accounts, contributions, tables, labels and answers are worked out again with plain loops, without importing the programs of rounds 52, 57, 58, 59 and 60.
Run:  python -X utf8 -W ignore research_lin_round60_audit.py [workers]"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
import math
import sys

import numpy as np
import pandas as pd

from research_lin_round52_audit import summary
from research_lin_round57_audit import month_number
from research_lin_round59_audit import pair

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round60", HERE / ".local"
KEYS, PERIODS, FULL, STRATEGIES = ("2012-16", "2017-26"), ("2012-16", "2017-23", "2024-26"), "2017-26", ("Q", "E2")
CHOICES = dict(day=[0, 1, 2, 3, 4], weeks=[8, 10, 12, 15, 18], line=[30, 40, 50, 60, 70], amount=[10, 15, 20, 30, 40], growth=[10, 15, 20, 25, 30], traits=[1, 2, 3], foreign=[1, 2, 3, 4, 5],
               high=[12, 18, 24, 30, 36], market=[40, 50, 60, 70, 80], stop=[10, 15, 20, 25, 30], trail=[10, 12, 15, 18, 22], slots=[6, 8, 10, 12, 15])         # copied from the design by hand
TODAY = dict(day=3, weeks=12, line=50, amount=20, growth=20, traits=2, foreign=3, high=24, market=60, stop=20, trail=15, slots=10)
UNUSED = ("traits", "foreign", "high")                                    # by the official strategy
CHANGE = month_number(2013, 1)                                            # consolidated revenue from here on
EVERY, SPLITS, SETS = 25, (0, 57, 499), 200                               # every 25th setting is run again; random halves; shuffled sets
PAIRS = (("2012-16", FULL), ("2017-23", "2024-26"))


# ---------- the settings ----------

def drawn():
    """The same draws, one by one."""
    rng, out = np.random.default_rng([60, 1]), [("now", dict(TODAY))]
    for _ in range(500):
        x = {}
        for name, options in CHOICES.items():
            at = options.index(TODAY[name])
            x[name] = options[at] if name == "traits" else options[at + rng.integers(-1, 2)]
        out.append(("small", x))
    for _ in range(1000):
        out.append(("large", {name: options[rng.integers(len(options))] for name, options in CHOICES.items()}))
    return out


# ---------- marks of every choice on every day ----------

def records(now, ago, months, first):
    """Which stocks sold more in a month than in each of `months` before. now, ago: rows by month from number `first` on."""
    out, need = np.zeros(now.shape, bool), min(months, 24)
    for j in range(now.shape[1]):
        mine, last = now[:, j], ago[:, j]
        for k in range(need, len(now)):
            m, start = first + k, max(0, k - months)
            if mine[k] != mine[k]:
                continue
            past = [mine[q] for q in range(start, k)]
            if m >= CHANGE and first + start < CHANGE:
                pairs = [(last[q], mine[q - 12]) for q in range(CHANGE - first, min(k, CHANGE - first + 11) + 1)]
                pairs = [(a, b) for a, b in pairs if a == a and b == b]
                ratio = sum(a for a, _ in pairs) / sum(b for _, b in pairs) if pairs else math.nan
                for n, q in enumerate(range(start, k)):
                    if first + q < CHANGE:                                 # the month as printed a year later, if that whole year is out; else an estimate
                        past[n] = last[q + 12] if m >= CHANGE + 12 and first + q >= CHANGE - 12 else past[n] * ratio
            if all(v == v for v in past[-need:]):
                out[k, j] = mine[k] > max(v for v in past if v == v)
    return out


def every(d, sold):
    """Every choice of every number, day by day. d: prices, foreign buying and industries of some companies; sold: their revenue in a month and a year before."""
    days, T, ids = d.days, len(d.days), [str(s) for s in d.ids]
    o, h, l, c = (d.data[k].to_numpy(float) * d.level for k in "ohlc")
    amt, vol, tw, J = d.data["amt"].to_numpy(float), d.data["vol"].to_numpy(float), d.tw.to_numpy(float), len(ids)
    last = c.copy()
    for t in range(1, T):
        last[t] = np.where(np.isnan(last[t]), last[t - 1], last[t])
    with np.errstate(invalid="ignore"):
        trades = (o > 0) & (amt > 0) & (vol > 0)
        enter = trades & (h > l)
        sell = trades.copy()
        sell[0] &= h[0] > l[0]
        sell[1:] &= ~((h[1:] == l[1:]) & ((c[1:] <= last[:-1] * .905) | np.isnan(last[:-1])))
    week = np.array([(x - pd.Timedelta(days=x.weekday())).toordinal() for x in days])
    number = {w: n for n, w in enumerate(sorted(set(week)))}
    where = np.array([number[w] for w in week])
    top = np.full((len(number), J), np.nan)
    for t in range(T):
        top[where[t]] = np.fmax(top[where[t]], h[t])
    liquid = np.array([amt[t - 19:t + 1].mean(axis=0) if t >= 19 else np.full(J, np.nan) for t in range(T)])
    level, index = 1., np.ones(T)
    for t in range(1, T):
        on = (liquid[t - 1] >= 20e6) & d.then[t] & np.isfinite(c[t]) & np.isfinite(c[t - 1])
        level *= 1 + ((c[t, on] / c[t - 1, on] - 1).mean() if on.any() else 0)
        index[t] = level
    out = {}
    for n in CHOICES["market"]:
        least = round(n * 2 / 3)
        up = np.array([t + 1 >= least and tw[t] > tw[max(0, t - n + 1):t + 1].mean() for t in range(T)])
        out[f"above_{n}"] = up
        out[f"bear_{n}"] = np.array([not up[t] and not (t >= n - 1 and index[t] > index[t - n + 1:t + 1].mean()) for t in range(T)])
    # revenue by month, from the raw files
    first, final = month_number(2009, 12), month_number(days[-1].year, days[-1].month)
    x = [[sold(s, m) for s in ids] for m in range(first, final)]
    now, ago = (np.array([[math.nan if v[k] is None else v[k] for v in row] for row in x]) for k in (0, 1))
    highs = {n: records(now, ago, n, first) for n in CHOICES["high"]}
    t = np.arange(d.t0, T - 1)
    names = ["base", "rises", *(f"{a}_{n}" for a in ("amount", "growth", "line", "line_known", "line_tie", "weeks", "weeks_known", "high") for n in CHOICES[a.split("_")[0]])]
    out |= {k: np.zeros((len(t), J), bool) for k in names} | dict(score=np.zeros((len(t), J), int), run=np.zeros((len(t), J), int))
    for k, i in enumerate(t):
        w = where[i]
        begin = i
        while begin > 0 and where[begin - 1] == w:
            begin -= 1
        opening = np.full(J, np.nan)
        for q in range(i, begin - 1, -1):
            opening = np.where(np.isnan(o[q]), opening, o[q])
        out["base"][k] = d.then[i] & np.isfinite(c[i]) & enter[i + 1]
        with np.errstate(invalid="ignore", divide="ignore"):
            out["rises"][k] = c[i] > opening
            for n in CHOICES["amount"]:
                out[f"amount_{n}"][k] = liquid[i] >= n * 1e6
            for n in CHOICES["line"]:
                line = c[i - n + 1:i + 1].mean(axis=0)
                out[f"line_known_{n}"][k], out[f"line_{n}"][k], out[f"line_tie_{n}"][k] = np.isfinite(line), c[i] > line, abs(c[i] / line - 1) < 1e-12
            for n in CHOICES["weeks"]:
                highest = top[w - n:w].max(axis=0)
                out[f"weeks_known_{n}"][k], out[f"weeks_{n}"][k] = np.isfinite(highest), c[i] > highest * (1 + 1e-12)      # the same price is no breakout
            m = month_number(days[i].year, days[i].month) - (1 if days[i].day > 15 else 2) - first
            one, three = now[m] / ago[m], (now[m] + now[m - 1] + now[m - 2]) / (ago[m] + ago[m - 1] + ago[m - 2])
            for n in CHOICES["growth"]:
                out[f"growth_{n}"][k] = (one > 1) & (100 * (three - 1) >= n)
            for n in CHOICES["high"]:
                out[f"high_{n}"][k] = highs[n][m]
            going = np.ones(J, bool)
            for q in range(1, 6):
                going &= d.flow[i - q] > 0
                out["run"][k] += going
            # the four traits of the pattern
            tall, deep = np.fmax.reduce(h[begin:i + 1], axis=0), np.fmin.reduce(l[begin:i + 1], axis=0)
            strong = (tall > deep) & (c[i] - deep + 1e-10 >= .75 * (tall - deep)) & (c[i] + 1e-10 >= 1.04 * opening) & (vol[i] / vol[i - 20:i].mean(axis=0) + 1e-10 >= 1.2)
            step, v = c[i - 9:i + 1] - c[i - 10:i], vol[i - 9:i + 1]
            ups, downs = (step > 0).sum(axis=0), (step < 0).sum(axis=0)
            busy = np.isfinite(step).all(axis=0) & np.isfinite(v).all(axis=0) & (ups > 0) & ((downs == 0) | (np.where(step > 0, v, 0).sum(axis=0) * downs + 1e-10 * ups * downs >= 1.2 * np.where(step < 0, v, 0).sum(axis=0) * ups))
            calm = ((o[i - 5:i] - c[i - 5:i]) < .03 * c[i - 6:i - 1] - 1e-10).all(axis=0) & (l[i - 3:i].min(axis=0) + 1e-10 >= l[i - 5:i - 3].min(axis=0)) & np.isfinite(o[i - 5:i] + c[i - 5:i] + l[i - 5:i] + c[i - 6:i - 1]).all(axis=0)
            bad = [q for q in range(i - 19, i + 1) if tw[q] < tw[q - 1]]
            if bad:
                own, market_ = sum(c[q] / c[q - 1] - 1 for q in bad) / len(bad), sum(tw[q] / tw[q - 1] - 1 for q in bad) / len(bad)
                firm = np.isfinite(c[i - 20:i + 1]).all(axis=0) & (own > market_)
            else:
                firm = np.zeros(J, bool)
        out["score"][k] = strong.astype(int) + busy + calm + firm
    ends = np.array([np.flatnonzero(np.isfinite(c[:, j]))[-1] if np.isfinite(c[:, j]).any() else -1 for j in range(J)])
    return dict(days=days, ids=ids, t0=d.t0, t=t, o=o, l=l, last=last, sell=sell, stop=np.where((d.origin == "absent") & (ends < T - 1), ends, -1), **out)


def marks(key):
    import research_lin_round43 as b43
    a, (core, seeds) = every(b43.load(key), lambda s, m: pair("electronics", key, s, m)), b43.ai_list()
    pd.to_pickle(dict(key=key, **a, core=np.isin(a["ids"], list(core)), seeded=np.isin(a["ids"], list(seeds))), LOCAL / "lin_round60" / f"audit_{key}.pkl")
    return key


@lru_cache(maxsize=2)
def ready(key):
    return pd.read_pickle(LOCAL / "lin_round60" / f"audit_{key}.pkl")


def cells(key, a=None, b=None):
    """Marks that differ from the program's among the stocks that may be bought at all, choice by choice."""
    a, b = a or ready(key), b or np.load(LOCAL / "lin_round60" / f"marks_{key}.npz")
    rows = [(f"{key} 天數", len(a["t"]), len(b["t"])), (f"{key} 可以買的股票，不同的格數", 0, int((a["base"] != b["base"]).sum()))]
    for name in b.files:
        if name not in ("t", "base"):
            x, y = a[name], b[name]
            on = a["base"] & ~a.get(name.replace("line_", "line_tie_"), np.False_) if name.startswith("line_") else a["base"]      # a price that is its own average is above or below it by rounding only
            rows.append((f"{key} {name} 不同的格數", 0, int((x[a["t0"]:] != y[a["t0"]:]).sum() if x.ndim == 1 else ((x != y) & on).sum())))
    return rows


# ---------- accounts ----------

def seen(a, x, official, day):
    """What the setting x lets through on one evening of the week, or on every evening if there is no day, and what comes first."""
    on = np.array([day is None or a["days"][i].weekday() == day for i in a["t"]])
    f = lambda name: a[name][on]
    ok = f("base") & f(f"amount_{x['amount']}") & f(f"line_known_{x['line']}") & f(f"weeks_known_{x['weeks']}") & f(f"line_{x['line']}") & f(f"weeks_{x['weeks']}") & f("rises") & f(f"growth_{x['growth']}")
    ok &= a["core"][None] if official else f("score") >= x["traits"]
    layer = np.broadcast_to(a["seeded"].astype(int), ok.shape) if official else np.where(f("run") >= x["foreign"], np.where(f(f"high_{x['high']}"), 2, 1), 0)
    return SimpleNamespace(key=a["key"], days=a["days"], ids=a["ids"], t0=a["t0"], t=a["t"][on], ok=ok, layer=layer, above=a[f"above_{x['market']}"], weak=a[f"bear_{x['market']}"], **{k: a[k] for k in ("o", "l", "last", "sell", "stop")})


def trade(m, i, j, stop, trail):
    """Value of one unit of money on every day from the purchase at the open after evening i until it is sold; and whether it is sold."""
    T, paid, value, wanted = len(m.days), m.o[i + 1, j] * 1.001, [], False
    peak, floor = m.o[i + 1, j], paid * (1 - stop / 100)
    for d in range(i + 1, T):
        op, low, close, can = m.o[d, j], m.l[d, j], m.last[d, j], m.sell[d, j]
        wanted = wanted or (d > i + 1 and bool(m.weak[d - 1]))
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
        wanted = wanted or close <= peak * (1 - trail / 100)
    return np.array(value), False


def books(m, x, n, used=None):
    """n accounts, one after the other. Also what every stock added, each slot counted as an equal part of the account. used: a list that receives the days of every trade."""
    T, slots, paths, todo, added = len(m.days), x["slots"], {}, [], np.zeros(len(m.ids))
    for k, i in enumerate(m.t):
        j = np.flatnonzero(m.ok[k]) if m.above[i] else ()
        if len(j):
            u = np.array([np.random.default_rng([43, int(m.ids[v]), m.days[i].toordinal()]).random(n) for v in j]) + 2 * m.layer[k, j][:, None]
            todo.append((int(i), j, np.argsort(-u, axis=0)))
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
                    paths[i, v] = trade(m, i, v, x["stop"], x["trail"])
                path, ended = paths[i, v]
                money, end = min(worth / slots, cash), d + len(path) - 1
                cash -= money
                gain[d:end + 1] += money * (path - 1)
                if ended:
                    after[end + 1] += money * (path[-1] - 1)
                held[v] = (end if ended else T, money * path[-1])
                counts[a, d] += 1
                added[v] += path[-1] - 1
                if used is not None:
                    used.append(len(path) - ended)
        curves[a] = 1 + gain + np.cumsum(after[:T])
    return curves, counts, 100 * added / slots / n


def account(case):
    rule, key, tag, x, n = case
    m = seen(ready(key), x, rule == "E2", x["day"])
    curves, counts, added = books(m, x, n)
    quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
    ends = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])]
    level = np.log(curves[:, [m.t0 - 1, *ends]]).mean(axis=0)
    return (rule, key, tag), {p: np.median(v, axis=1) for p, v in summary(m, curves, counts).items()}, pd.Series(np.diff(level), index=quarter[ends]), pd.Series(added, index=m.ids)


# ---------- tables and answers ----------

def middle(v):
    v = sorted(v)
    return (v[(len(v) - 1) // 2] + v[len(v) // 2]) / 2


def share(v, on):
    return 100 * sum(map(on, v)) / len(v)


def test(past, later, best=100):
    """past, later: {setting: value}."""
    order = sorted(past, key=lambda n: -past[n])[:best]
    mean = lambda x, on: sum(x[n] for n in on) / len(on)
    return dict(before=mean(past, order) - mean(past, past), after=mean(later, order) - mean(later, later),
                place=sum(share(later.values(), lambda v: v < later[n]) for n in order) / best, first=share(later.values(), lambda v: v < later[order[0]] - 1e-8))


def third(gains):
    if all(g > 0 for g in gains) and sum(gains) / 4 >= 1:
        return "挑數字有用"
    return "反而更差" if all(g < 0 for g in gains) else "沒有用"


def run(workers=6):
    rows = []

    def check(what, theirs, mine, close=1e-6):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close or (np.isnan(theirs) and np.isnan(mine))
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name, folder=OUT, **q: pd.read_csv(folder / f"{name}.csv", encoding="utf-8-sig", **q)
    z, own = r("settings"), drawn()
    check("設定的組數", len(z), len(own))
    check("和重新抽的設定不同的組數", 0, sum(kind != a.kind or any(getattr(a, k) != v for k, v in x.items()) for a, (kind, x) in zip(z.itertuples(), own)))
    far = [max(abs(CHOICES[k].index(v) - CHOICES[k].index(TODAY[k])) for k, v in x.items()) for _, x in own]
    check("小改裡移超過一格的組數", 0, sum(f > 1 for f, (kind, _) in zip(far, own) if kind == "small"))
    with ProcessPoolExecutor(workers) as pool:
        list(pool.map(marks, KEYS))
        for part in pool.map(cells, KEYS):
            for what, theirs, mine in part:
                check(what, theirs, mine)
        some = [(rule, key, n, own[n][1], 200) for key in KEYS[::-1] for rule in STRATEGIES for n in range(0, len(own), EVERY)]
        one = [(rule, key, (k, v), TODAY | {k: v}, 1000) for key in KEYS[::-1] for rule in STRATEGIES for k, options in CHOICES.items() if rule == "Q" or k not in UNUSED for v in (options[0], options[-1]) if v != TODAY[k]]
        done = list(pool.map(account, one + some, chunksize=1))
    d, single = r("results").set_index(["rule", "n", "segment"]).sort_index(), r("alone").set_index(["rule", "number", "value", "segment"]).sort_index()
    growth, added = ({(rule, k): pd.read_pickle(LOCAL / "lin_round60" / f"{name}_{rule}_{k}.pkl") for rule in STRATEGIES for k in KEYS} for name in ("quarters", "stocks"))
    for (rule, key, tag), spans, quarter, stock in done:
        for p, v in spans.items():
            at = d.loc[(rule, tag, p)] if isinstance(tag, int) else single.loc[(rule, *tag, p)]
            check(f"{rule} {'第 %d 組' % tag if isinstance(tag, int) else '只改 %s=%s' % tag} {p} 年化、回檔、筆數，最大差異", 0., float(np.abs(at[["cagr", "mdd", "entries"]].to_numpy(float) - v).max()))
        if isinstance(tag, int):
            check(f"{rule} 第 {tag} 組 {key} 每季成長，最大差異", 0., float(np.abs(growth[rule, key][tag] - quarter).max()), 1e-7)
            check(f"{rule} 第 {tag} 組 {key} 每檔股票的貢獻，最大差異", 0., float(np.abs(added[rule, key][tag] - stock).max()))
    # tables
    check("結果表的列數", len(d), 1501 * 2 * 4)
    etf = r("etf", HERE / "research" / "lin_round52").set_index("segment").rename(columns=dict(etf="cagr", etf_mdd="mdd"))
    kinds = {kind: [n for n, (k, _) in enumerate(own) if k == kind] for kind in ("small", "large")}
    of = {(rule, p, what): d[what].xs((rule, p), level=("rule", "segment")).to_dict() for rule in STRATEGIES for p in (*PERIODS, FULL) for what in ("cagr", "mdd", "entries")}
    s, answer = r("spread").set_index(["rule", "kind", "segment"]), {}
    check("分布表的列數", len(s), 16)
    for rule in STRATEGIES:
        for kind, on in kinds.items():
            everywhere = 100 * sum(all(of[rule, p, "cagr"][n] > etf.cagr[p] for p in PERIODS) for n in on) / len(on)
            for p in (*PERIODS, FULL):
                x, fall, many = ({n: of[rule, p, w][n] for n in on} for w in ("cagr", "mdd", "entries"))
                now, v = of[rule, p, "cagr"][0], sorted(x.values())
                edge = lambda q: v[int(q * (len(v) - 1))] + (q * (len(v) - 1) - int(q * (len(v) - 1))) * (v[int(q * (len(v) - 1)) + 1] - v[int(q * (len(v) - 1))])
                mine = dict(now=now, place=share(v, lambda a: a < now - 1e-8), middle=middle(v), low=edge(.05), high=edge(.95), worst=v[0], best=v[-1], etf=etf.cagr[p], ahead=share(v, lambda a: a > etf.cagr[p]), now_mdd=of[rule, p, "mdd"][0],
                            middle_mdd=middle(fall.values()), deepest=min(fall.values()), etf_mdd=etf.mdd[p], calmer=share(fall.values(), lambda a: a > etf.mdd[p]), now_entries=of[rule, p, "entries"][0], middle_entries=middle(many.values()), always=everywhere)
                for name, value in mine.items():
                    check(f"{rule} {kind} {p} {name}", float(s.loc[(rule, kind, p), name]), float(value))
                answer[rule, kind, p] = mine
    c, gains = r("chosen").set_index(["rule", "past"]), []
    for rule in STRATEGIES:
        for a, b in PAIRS:
            mine = test(*({n: of[rule, p, "cagr"][n] for n in kinds["large"]} for p in (a, b)))
            gains.append(mine["after"])
            check(f"{rule} 用 {a} 挑，看哪一段", c.later[rule, a], b)
            for name, value in mine.items():
                check(f"{rule} 用 {a} 挑 {name}", float(c.loc[(rule, a), name]), float(value))
    a = r("answers").set_index("rule")
    for rule in STRATEGIES:
        place, ahead = answer[rule, "small", FULL]["place"], answer[rule, "large", FULL]["ahead"]
        check(f"{rule} 第一問", a["first"][rule], "剛好挑到好數字" if place >= 90 else "有一點運氣" if place >= 75 else "看不出運氣")
        check(f"{rule} 該期待多少", float(a.expect[rule]), answer[rule, "small", FULL]["middle"])
        check(f"{rule} 第二問", a["second"][rule], "不靠特定數字" if ahead >= 90 else "看數字" if ahead >= 50 else "靠數字")
        check(f"{rule} 第三問", a["third"][rule], third(gains))
        check(f"{rule} 第三問平均", float(a.gain[rule]), sum(gains) / 4)
    # shuffled links and hindsight
    f, rng, worst = r("shuffled").set_index("set"), np.random.default_rng([60, 2]), 0.
    past = [({n: of[rule, p, "cagr"][n] for n in kinds["large"]}, np.array([of[rule, q, "cagr"][n] for n in kinds["large"]])) for rule in STRATEGIES for p, q in PAIRS]
    order = [sorted(range(1000), key=lambda n: -list(x.values())[n])[:100] for x, _ in past]
    for n in range(SETS):
        g = [float(np.mean(rng.permutation(y)[o]) - np.mean(y)) for (_, y), o in zip(past, order)]
        worst = max(worst, abs(f.lowest[n] - min(g)), abs(f.average[n] - sum(g) / 4), f.answer[n] != third(g))
    check(f"隨機配對前 {SETS} 次，最大差異", 0., float(worst))
    check("隨機配對的次數", 1000, len(f))
    for row in r("hindsight").itertuples():
        x = {n: of[row.rule, row.later, "cagr"][n] for n in kinds["large"]}
        check(f"事後挑 {row.rule} {row.later}", float(row.gain), test(x, x)["after"])
    # what every number does
    b, w = r("by_choice").set_index(["rule", "number", "value"]), r("weight").set_index(["rule", "number", "segment"])
    check("每個選擇表的列數", len(b), sum(len(v) for v in CHOICES.values()) * 2 - sum(len(CHOICES[k]) for k in UNUSED))
    for rule in STRATEGIES:
        for name, options in CHOICES.items():
            if rule == "E2" and name in UNUSED:
                continue
            for p in (*PERIODS, FULL):
                x = of[rule, p, "cagr"]
                group = {v: [x[n] for n in kinds["large"] if own[n][1][name] == v] for v in options}
                mean, whole = {v: sum(g) / len(g) for v, g in group.items()}, sum(sum(g) for g in group.values()) / 1000
                check(f"{rule} {name} {p} 每個選擇的平均，最大差異", 0., max(abs(b.loc[(rule, name, v), p] - mean[v]) for v in options))
                between, all_ = sum(len(g) * (mean[v] - whole) ** 2 for v, g in group.items()), sum((q - whole) ** 2 for g in group.values() for q in g)
                n = len(options)
                slope = sum((k - (n - 1) / 2) * mean[v] for k, v in enumerate(options)) / sum((k - (n - 1) / 2) ** 2 for k in range(n))
                for what, value in dict(explains=100 * between / all_, apart=max(mean.values()) - min(mean.values()), trend=slope).items():
                    check(f"{rule} {name} {p} {what}", float(w.loc[(rule, name, p), what]), float(value))
    # looks added after the results: other numbers with the two most important ones held fixed, and the small changes by day of the week
    f, g = r("held").set_index(["fixed", "rule", "past"]), r("by_day").set_index(["rule", "day", "segment"])
    check("固定數字後再挑的列數", len(f), 12)
    check("按星期幾分的列數", len(g), 24)
    for rule in STRATEGIES:
        for fixed in ("free", "day", "both"):
            family = defaultdict(list)
            for n in kinds["large"]:
                family[() if fixed == "free" else own[n][1]["day"] if fixed == "day" else (own[n][1]["day"], own[n][1]["trail"])].append(n)
            for a_, b_ in PAIRS:
                past, later, before, after = of[rule, a_, "cagr"], of[rule, b_, "cagr"], [], []
                for on in family.values():
                    for n in sorted(on, key=lambda n: -past[n])[:len(on) // 10]:
                        before.append(past[n] - sum(past[k] for k in on) / len(on))
                        after.append(later[n] - sum(later[k] for k in on) / len(on))
                for name, value in dict(settings=len(before), before=sum(before) / len(before), after=sum(after) / len(after)).items():
                    check(f"{rule} 固定 {fixed}，用 {a_} 挑 {name}", float(f.loc[(fixed, rule, a_), name]), float(value))
        for day in (2, 3, 4):
            for p in (*PERIODS, FULL):
                x = [of[rule, p, "cagr"][n] for n in kinds["small"] if own[n][1]["day"] == day]
                for name, value in dict(settings=len(x), middle=middle(x), ahead=share(x, lambda v: v > etf.cagr[p]), place=share(x, lambda v: v < of[rule, p, "cagr"][0] - 1e-8)).items():
                    check(f"{rule} 小改，星期 {day + 1}，{p} {name}", float(g.loc[(rule, day, p), name]), float(value))
    # years, halves, stocks
    y, half, t = r("years").set_index(["rule", "year"]), r("halves").set_index(["rule", "split"]), r("stocks", dtype=dict(stock=str))
    for turn, rule in enumerate(STRATEGIES):
        q = pd.concat([growth[rule, k] for k in KEYS])
        total = defaultdict(lambda: np.zeros(q.shape[1]))
        for name, line in zip(q.index, q.to_numpy()):
            total[int(name[:4])] += line
        for year, v in total.items():
            mean = v[kinds["small"]].mean()
            mine = dict(now=100 * (math.exp(v[0]) - 1), small=100 * (math.exp(mean) - 1), extra=100 * (v[0] - mean), place=share(v[kinds["small"]], lambda a: a < v[0] - 1e-8))
            check(f"{rule} {year} 年，最大差異", 0., max(abs(y.loc[(rule, year), k] - v_) for k, v_ in mine.items()))
        rng, by_year = np.random.default_rng([60, 3, turn]), np.array([total[k] for k in sorted(total)])[:, kinds["large"]]
        for n in range(max(SPLITS) + 1):
            ranks, extra = rng.permutation(len(by_year)), rng.integers(2)
            if n in SPLITS:
                on = ranks < len(by_year) // 2 + extra * (len(by_year) % 2)
                mine = test(*(dict(enumerate(by_year[side].mean(axis=0))) for side in (on, ~on)))
                check(f"{rule} 隨機分半第 {n} 次，最大差異", 0., max(abs(half.loc[(rule, n), k] - v * (100 if k in ("before", "after") else 1)) for k, v in mine.items()))
        for key in KEYS:
            g, x = added[rule, key], t[(t.rule == rule) & (t.account == key)].set_index("stock")
            mean = {s: sum(v[n] for n in kinds["small"]) / 500 for s, v in zip(g.index, g.to_numpy())}
            check(f"{rule} {key} 每檔貢獻的列數", len(x), sum(1 for s in g.index if g.loc[s, 0] != 0 or mean[s] != 0))
            check(f"{rule} {key} 每檔貢獻，最大差異", 0., max(max(abs(x.now[s] - g.loc[s, 0]), abs(x.small[s] - mean[s]), abs(x.extra[s] - g.loc[s, 0] + mean[s])) for s in x.index))
    a = pd.DataFrame(rows)
    a.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    return a


if __name__ == "__main__":
    a = run(int(sys.argv[1]) if len(sys.argv) > 1 else 6)
    print(a[~a.same].to_string(), f"\n{int(a.same.sum())} of {len(a)} the same")
