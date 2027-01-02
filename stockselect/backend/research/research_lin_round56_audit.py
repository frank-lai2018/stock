"""Independent check of round 56: the older prices, the weeks that are cleared, the lines, the stocks outside electronics, every trade, how far it ran, the evenings,
the accounts, some lists and random deletions, every label and the tables added afterwards are worked out again with plain loops, without importing round 56 or its programs."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import sys

import numpy as np
import pandas as pd

from research_lin_round52_audit import SPANS, ready, summary, trade
from research_lin_round54_audit import books, random_list

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round56", HERE / ".local"
KEYS, ERAS, WHOLE = ("2012-16", "2017-26"), ("2012-16", "2017-23", "2024-26"), "2017-26"
KINDS, RULES, WAYS = ("electronics", "others"), ("Q", "E2"), ("now", "half", "year", "two", "other")
LISTS, SETS, FEW, MANY = (0, 123, 499), (-1, 0, 57, 199), 100, dict(now=1000, half=200, year=1000, two=200, other=200)


# ---------- prices ----------

def monday(day):
    return (day - pd.Timedelta(days=day.weekday())).toordinal()


def bars(key, kind):
    """Daily prices, amounts and volumes: the completed data of round 43, or the plain snapshot for everybody else with impossible jumps taken out."""
    d = pd.read_pickle(LOCAL / "lin_round43" / f"{key}.pkl")
    if kind == "electronics":
        x = {f: d["data"][f].to_numpy(float) * (d["level"] if f in "ohlc" else 1.) for f in ("o", "h", "l", "c", "amt", "vol")}
        return SimpleNamespace(days=d["days"], ids=[str(s) for s in d["ids"]], t0=d["t0"], **x)
    raw = pd.read_csv(LOCAL / "lin_v2" / ("early" if key == "2012-16" else ".") / "bars.csv", dtype=dict(stock_id=str), encoding="utf-8-sig", parse_dates=["trade_date"])
    raw = raw[~raw.stock_id.isin({str(s) for s in d["ids"]})]
    ids, place = sorted(raw.stock_id.unique()), {day: n for n, day in enumerate(d["days"])}
    raw = raw[raw.trade_date.isin(place)]
    row, col = raw.trade_date.map(place).to_numpy(), raw.stock_id.map({s: n for n, s in enumerate(ids)}).to_numpy()
    x = {}
    for f, name in zip(("o", "h", "l", "c", "amt", "vol"), ("adj_open", "adj_high", "adj_low", "adj_close", "amount", "volume")):
        x[f] = np.full((len(place), len(ids)), np.nan)
        x[f][row, col] = raw[name].to_numpy(float)
    for j in range(len(ids)):
        on = np.flatnonzero(np.isfinite(x["c"][:, j]))
        fresh = len(on) and on[0] >= 5                                       # not there when the data began: no limits on its first five days
        close = x["c"][on, j].copy()
        for n in range(len(on) - 1, 0, -1):
            move = close[n] / close[n - 1] - 1
            if abs(move) > (.07 if d["days"][on[n]] < pd.Timestamp("2015-06-01") else .10) + .015 and not (fresh and n < 5):
                for f in "ohlc":
                    x[f][:on[n], j] *= 1 + move
    return SimpleNamespace(days=d["days"], ids=ids, t0=d["t0"], **x)


def weeks_of(kind):
    """For every stock its weekly highs and lows from 2010 on, once for each account span: {key: ({stock: {monday: (high, low)}}, [mondays with trading])}."""
    early = pd.read_pickle(LOCAL / "lin_round56" / "early.pkl")
    e = SimpleNamespace(days=early.index, ids=[str(s) for s in early.c.columns], h=early.h.to_numpy(float), l=early.l.to_numpy(float), c=early.c.to_numpy(float))
    chain, out = [e], {}
    for key in KEYS:
        chain.append(bars(key, kind))
        new, scale, stop, spans = chain[-1], {s: 1. for s in chain[-1].ids}, None, []
        for n in range(len(chain) - 1, -1, -1):
            part = chain[n]
            spans.append((part, stop, dict(scale)))
            if n:
                old = chain[n - 1]
                where = {day: k for k, day in enumerate(old.days)}
                a, b = {s: k for k, s in enumerate(old.ids)}, {s: k for k, s in enumerate(part.ids)}
                level = {}
                for s in scale:
                    if s in a and s in b:
                        both = [part.c[k, b[s]] / old.c[where[day], a[s]] for k, day in enumerate(part.days) if day in where and np.isfinite(part.c[k, b[s]]) and np.isfinite(old.c[where[day], a[s]])][:5] if part.days[0] <= old.days[-1] else []
                        if both:
                            level[s] = scale[s] * float(np.median(both))
                scale, stop = level, part.days[0]
        table, opened = {s: {} for s in new.ids}, set()
        for part, stop, scale in spans:
            col = {s: k for k, s in enumerate(part.ids)}
            for k, day in enumerate(part.days):
                if stop is not None and day >= stop:
                    break
                w = monday(day)
                opened.add(w)
            use = len(part.days) if stop is None else int((part.days < stop).sum())
            marks = np.array([monday(day) for day in part.days[:use]])
            for s, factor in scale.items():
                hi, lo = part.h[:use, col[s]] * factor, part.l[:use, col[s]] * factor
                for w in np.unique(marks[np.isfinite(hi)]):
                    on = marks == w
                    a, b = table[s].get(w, (-np.inf, np.inf))
                    table[s][w] = (max(a, np.nanmax(hi[on])), min(b, np.nanmin(lo[on])))
        out[key] = table, sorted(opened)
    return out


def look_back(table, opened, week, close):
    """Going back week by week from the one before: how many were lower in a row, where the line is and how long ago it was set."""
    k, cleared, line, base, low, seen, never = opened.index(week), 0, -np.inf, 0, np.inf, 0, True
    known = [w for w in table if w < week]
    record = k - opened.index(min(known))
    deepest = np.inf
    for back in range(1, record + 1):
        high, bottom = table.get(opened[k - back], (np.nan, np.nan))
        if high >= close:
            never = False
            break
        cleared = back
        if back <= 52:
            deepest = min(deepest, bottom) if bottom == bottom else deepest
            if high > line:
                line, base, low = high, back, deepest
    return dict(cleared=cleared, never=never, record=record, base=base, depth=100 * (low / line - 1))


# ---------- the plain market outside electronics ----------

def outside(key):
    """What an evening needs of the other companies; the state of the market is that of the electronics."""
    x, m = bars(key, "others"), ready(key)
    T, J = x.c.shape
    last = x.c.copy()
    for t in range(1, T):
        last[t] = np.where(np.isnan(last[t]), last[t - 1], last[t])
    before = np.vstack([np.full((1, J), np.nan), last[:-1]])
    with np.errstate(invalid="ignore"):
        trades = (x.o > 0) & (x.amt > 0) & (x.vol > 0)
        enter, sell = trades & (x.h > x.l), trades & ~((x.h == x.l) & ((x.c <= before * .905) | np.isnan(before)))
    marks = np.array([monday(day) for day in x.days])
    weeks = np.unique(marks)
    top = np.array([np.fmax.reduce(x.h[marks == w]) for w in weeks])
    sales = pd.read_pickle(LOCAL / "lin_round43" / "archive.pkl")
    sales = sales[sales.stock.isin(x.ids)]
    now = {(s, a.year * 12 + a.month): (r, y) for s, a, r, y in zip(sales.stock, sales.month, sales.revenue, sales.last_year)}
    found = np.zeros((len(m.t), J), bool)
    for k, i in enumerate(m.t):
        if not m.above[i]:
            continue
        w = int(np.flatnonzero(weeks == marks[i])[0])
        with np.errstate(invalid="ignore"):
            ok = (x.c[i] > x.c[i - 49:i + 1].mean(axis=0)) & (x.amt[i - 19:i + 1].mean(axis=0) >= 20e6) & (x.c[i] > top[w - 12:w].max(axis=0)) & enter[i + 1]
        month = x.days[i].year * 12 + x.days[i].month - (1 if x.days[i].day > 15 else 2)
        for j in np.flatnonzero(ok):
            opening = next((x.o[t, j] for t in range(i - 3, i + 1) if t >= 0 and marks[t] == marks[i] and np.isfinite(x.o[t, j])), np.nan)
            sold = [now.get((x.ids[j], month - n), (np.nan, np.nan)) for n in range(3)]
            if x.c[i, j] > opening and all(a > 0 and b > 0 for a, b in sold) and sold[0][0] > sold[0][1] and 100 * (sum(a for a, _ in sold) / sum(b for _, b in sold) - 1) >= 20:
                found[k, j] = True
    return SimpleNamespace(key=key, days=x.days, ids=x.ids, t0=x.t0, t=m.t, o=x.o, l=x.l, last=last, sell=sell, above=m.above, weak=m.weak, stop=np.full(J, -1), breakout=found, revenue=found)


def found(case):
    """Every breakout of one group of stocks with its trade, its line and how far it ran."""
    key, kind = case
    m = ready(key) if kind == "electronics" else outside(key)
    tables, opened = weeks_of(kind)[key]
    plain = bars(key, kind)
    place = {s: n for n, s in enumerate(plain.ids)}
    out = []
    for k, i in enumerate(m.t):
        for j in np.flatnonzero(m.breakout[k] & m.revenue[k]) if m.above[i] else ():
            v, _ = trade(m, int(i), int(j), True, True)
            run = 100 * (max(m.last[i + 1:i + 61, j]) / (m.o[i + 1, j] * 1.001) - 1) if i + 61 <= len(m.days) else np.nan
            c = plain.c[i - 60:i + 1, place[m.ids[j]]]
            moves = [100 * (b / a - 1) for a, b in zip(c[:-1], c[1:]) if a == a and b == b]
            move = float(np.std(moves, ddof=1)) if len(moves) >= 40 else np.nan
            owner = dict(fits=bool(m.pattern[k, j]), core=bool(m.core[j])) if kind == "electronics" else {}
            out.append(dict(market=kind, day=m.days[i], stock=m.ids[j], ret=100 * (v[-1] - 1), ran=run, move=move, price=m.o[i + 1, j], end=m.days[-1], **owner, **look_back(tables[m.ids[j]], opened, monday(m.days[i]), m.last[i, j])))
    return pd.DataFrame(out)


def shuffled(evening, real, seed):
    """The same marks on every evening, but on random breakouts."""
    u, fake = np.random.default_rng(seed).random(len(evening)), [False] * len(evening)
    where = {}
    for x, k in enumerate(evening):
        where.setdefault(k, []).append(x)
    for at in where.values():
        for old, new in zip(at, sorted(at, key=lambda x: u[x])):
            fake[new] = real[old]
    return fake


def next_high(x):
    """For every breakout that was no yearly high: the first later one of the same stock that is, within 26 weeks."""
    out, half = [], pd.Timedelta(weeks=26)
    for stock, d in x.groupby("stock"):
        rows = sorted(d.to_dict("records"), key=lambda r: r["day"])
        for n, r in enumerate(rows):
            if r["year"] or r["day"] > r["end"] - half:
                continue
            later = next((y for y in rows[n + 1:] if y["year"] and y["day"] <= r["day"] + half and y["end"] == r["end"]), None)
            out.append(dict(market=r["market"], day=r["day"], stock=stock, ret=r["ret"], fits=r["fits"], core=r["core"], next=later["day"] if later else pd.NaT, weeks=(later["day"] - r["day"]).days / 7 if later else np.nan,
                            dearer=100 * (later["price"] / r["price"] - 1) if later else np.nan, ret_next=later["ret"] if later else np.nan))
    return pd.DataFrame(out)


# ---------- evenings ----------

def gaps(x, mark, value):
    """{quarter: [difference of every evening that has both kinds]}"""
    out = {}
    for day, d in x[x[value].notna()].groupby("day"):
        a, b = d[value][d[mark]], d[value][~d[mark]]
        if len(a) and len(b):
            out.setdefault((day.year, (day.month + 2) // 3), []).append(sum(a) / len(a) - sum(b) / len(b))
    return out


def spread(x, draws=5000):
    """Mean of all evenings and the 95% range when whole quarters are drawn again, with the numbers the program draws."""
    names = sorted(x)
    total, size = np.array([sum(x[k]) for k in names]), np.array([len(x[k]) for k in names])
    means = [total[p].sum() / size[p].sum() for p in np.random.default_rng([56, 1]).integers(0, len(names), (draws, len(names)))]
    return total.sum() / size.sum(), *np.quantile(means, [.025, .975])


# ---------- accounts ----------

def wanted(m, rule, look, way, listed=None):
    """Place in the queue of every breakout a rule set may buy with one look back."""
    out = {}
    for k, i in enumerate(m.t):
        if not m.above[i]:
            continue
        ok = m.breakout[k] & m.revenue[k] & (m.core if rule == "E2" and listed is None else m.pattern[k] if rule == "Q" else True)
        for j in np.flatnonzero(ok if listed is None else ok & listed):
            d = look[m.days[i], m.ids[j]]
            year = d["never"] or d["cleared"] >= 52
            if way == "now" or way == "other" and not year or way in ("half", "year", "two") and (d["never"] or d["cleared"] >= dict(half=26, year=52, two=104)[way]):
                out[k, int(j)] = int(m.seeded[j]) if rule == "E2" else (2 if m.high[k, j] else 1) if m.foreign[k, j] else 0
    return out


def looks(key):
    x = pd.read_pickle(LOCAL / "lin_round56" / f"audit_{key}.pkl")
    return {(a, b): dict(cleared=c, never=n) for a, b, c, n in zip(x.day, x.stock, x.cleared, x.never)}


def account(case):
    """Accounts of one rule set with one look back, a few hundred at a time, and in how many of them every breakout was bought."""
    key, rule, way = case
    m, log = ready(key), {}
    got = summary(m, *books(m, wanted(m, rule, looks(key), way), MANY[way], log=log))
    return case, got, {(m.days[m.t[k]], m.ids[j]): n / MANY[way] for (k, j), n in log.items()}


def deletion(case):
    """Random breakouts of an evening take the place of those that are no yearly high."""
    key, rule, n = case
    m, look = ready(key), looks(key)
    order = wanted(m, rule, look, "now")
    names = list(order)
    real = [look[m.days[m.t[k]], m.ids[j]] for k, j in names]
    real = [d["never"] or d["cleared"] >= 52 for d in real]
    if n >= 0:
        real = shuffled([k for k, _ in names], real, [56, 2, RULES.index(rule), KEYS.index(key), n])
    x = summary(m, *books(m, {c: order[c] for c, ok in zip(names, real) if ok}, FEW))
    return case, {seg: np.median(v[0]) for seg, v in x.items()}


def one_list(case):
    key, rule, n = case
    m, look = ready(key), looks(key)
    if rule == "E2":
        mine = random_list(m, n)
    else:
        turn = np.random.default_rng([56, 3, KEYS.index(key), n]).permutation(len(m.ids))
        mine = np.zeros(len(m.ids), bool)
        mine[turn[:len(turn) // 2]] = True
    a, b = (summary(m, *books(m, wanted(m, rule, look, way, mine), FEW)) for way in ("now", "year"))
    return case, {seg: dict(now=np.median(a[seg][0]), year=np.median(b[seg][0]), more=np.median(b[seg][0] - a[seg][0]), deeper=np.median(b[seg][1] - a[seg][1])) for seg in a}


def after_the_fact(mine, r, check):
    """The tables that were added after the results were known."""
    fake = r("noise").set_index(["market", "set"])
    for kind in KINDS:
        x = mine[mine.market == kind].reset_index(drop=True)
        for n in (0, 57, 199):
            got = spread(gaps(x.assign(year=shuffled(list(x.day), list(x.year), [56, 4, n])), "year", "ret"), 1000)
            for name, y in zip(("gap", "low", "high"), got):
                check(f"{kind} 隨機標籤 {n} {name}", fake[name][kind, n], y)
    for _, v in r("sturdy").iterrows():
        x = mine[mine.market == v.market]
        if v.what == "隨機標籤":
            f = np.sort(fake.gap[v.market][lambda d: d.index >= 0].to_numpy())
            real = spread(gaps(x, "year", "ret"))[0]
            got = dict(evenings=len(f), gap=sum(f) / len(f), low=np.quantile(f, .025), high=np.quantile(f, .975), better=100 * sum(f >= real) / len(f))
        else:
            if v.what.startswith("漲幅最多算"):
                x = x.assign(ret=[min(a, float(v.what.split()[-1].rstrip("%"))) for a in x.ret])
            elif v.what.startswith("拿掉大贏家"):
                best = {}
                for s, a in zip(x.stock, x.ret):
                    best[s] = max(a, best.get(s, -np.inf))
                gone = sorted(best, key=best.get)[-int(v.what.split()[1]):]
                x = x[[s not in gone for s in x.stock]]
            elif v.what.startswith("不算"):
                x = x[[d.year != int(v.what.split()[1]) for d in x.day]]
            else:
                assert v.what == "原本"
            g = gaps(x, "year", "ret")
            every = [a for d in g.values() for a in d]
            got = dict(zip(("gap", "low", "high"), spread(g)), evenings=len(every), better=100 * sum(a > 0 for a in every) / len(every))
        for name, y in got.items():
            check(f"{v.market} {v.what} {name}", v[name], y)
    for _, v in r("nature").iterrows():
        x = mine[mine.market == v.market]
        x = x.assign(own=x.ran / (x.move * 60 ** .5))
        a, b = x[x[v["mark"]]], x[~x[v["mark"]]]
        g = gaps(x, v["mark"], "own")
        got = dict(zip(("gap", "low", "high"), spread(g)), move=a.move.median(), move_rest=b.move.median(), own=a.own.mean(), own_rest=b.own.mean(), evenings=sum(map(len, g.values())))
        for name, y in got.items():
            check(f"{v.market} {v['mark']} 對自己的波動 {name}", v[name], y)
    w = next_high(mine).sort_values(["market", "day", "stock"]).reset_index(drop=True)
    t = r("waited", parse_dates=["day", "next"], dtype=dict(stock=str)).sort_values(["market", "day", "stock"]).reset_index(drop=True)
    check("等一年新高：筆數", len(t), len(w))
    check("等一年新高：日期和股票", "一樣", "一樣" if t[["market", "day", "stock", "next"]].equals(w[["market", "day", "stock", "next"]]) else "不同")
    for name in ("ret", "weeks", "dearer", "ret_next"):
        check(f"等一年新高 {name} 最大差異", 0., float((t[name] - w[name]).abs().max()))
    for _, v in r("waiting").iterrows():
        if v.market == "others" and v.group != "全部":
            continue                                                          # the pattern score and the official list are not worked out again for them
        x = w[w.market == v.market]
        x = x[x.fits == True] if v.group.startswith("研究基準") else x[x.core == True] if v.group.startswith("正式策略") else x
        made = x.next.notna()
        got = dict(breakouts=len(x), made=100 * sum(made) / len(x), weeks=x.weeks[made].median(), dearer=x.dearer[made].mean(), dearer_middle=x.dearer[made].median(), never=x.ret[~made].mean(), now=x.ret[made].mean(), later=x.ret_next[made].mean(),
                   sum_now=x.ret.sum() / len(x), sum_later=x.ret_next[made].sum() / len(x))
        for name, y in got.items():
            check(f"{v.market} {v.group} 等一年新高 {name}", v[name], y)


def run(workers=6):
    rows = []

    def check(what, theirs, mine, close=1e-6):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close or (np.isnan(theirs) and np.isnan(mine))
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name, **q: pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)
    with ProcessPoolExecutor(workers) as pool:
        parts = list(pool.map(found, [(k, kind) for kind in KINDS for k in KEYS]))
        for k, x in zip(KEYS, parts):
            x.to_pickle(LOCAL / "lin_round56" / f"audit_{k}.pkl")
        first = [pool.submit(account, (k, rule, way)) for k in KEYS[::-1] for rule in RULES for way in WAYS]
        second = [pool.submit(deletion, (k, rule, n)) for k in KEYS[::-1] for rule in RULES for n in SETS]
        third = [pool.submit(one_list, (k, rule, n)) for k in KEYS[::-1] for rule in RULES for n in LISTS]
        first, second, third = ([f.result() for f in x] for x in (first, second, third))
    mine = pd.concat(parts).sort_values(["market", "day", "stock"]).reset_index(drop=True)
    t = r("breakouts", parse_dates=["day"], dtype=dict(stock=str)).sort_values(["market", "day", "stock"]).reset_index(drop=True)
    for kind in KINDS:
        a, b = t[t.market == kind].reset_index(drop=True), mine[mine.market == kind].reset_index(drop=True)
        check(f"{kind} 突破筆數", len(a), len(b))
        check(f"{kind} 突破的日期和股票", "一樣", "一樣" if a[["day", "stock"]].equals(b[["day", "stock"]]) else "不同")
        for c in ("ret", "ran", "depth"):
            check(f"{kind} {c} 最大差異", 0., float((a[c] - b[c]).abs().max()))
            check(f"{kind} {c} 缺值不同的筆數", 0, int((a[c].isna() != b[c].isna()).sum()))
        for c in ("cleared", "never", "record", "base"):
            check(f"{kind} {c} 不同的筆數", 0, int((a[c] != b[c]).sum()))
    mine["year"], mine["long"] = mine.never | (mine.cleared >= 52), mine.base >= 12
    mine["flat"] = mine.long & (mine.depth >= -30)
    c, sides = r("compared").set_index(["market", "mark", "value", "period"]), {}
    for (kind, mark, value, period), v in c.iterrows():
        a, z = {"全部": ("2012", "2027"), "2012-16": ("2012", "2017"), "2017-23": ("2017", "2024"), "2024-26": ("2024", "2027"), WHOLE: ("2017", "2027")}[period]
        x = gaps(mine[(mine.market == kind) & (mine.day >= a) & (mine.day < z)], mark, value)
        mean, low, high = spread(x)
        check(f"{kind} {mark} {value} {period} 週四數", v.evenings, sum(map(len, x.values())))
        for name, y in zip(("gap", "low", "high"), (mean, low, high)):
            check(f"{kind} {mark} {value} {period} {name}", v[name], y)
        if period == "全部":
            sides[kind, mark, value] = 1 if low > 0 else -1 if high < 0 else 0
    for _, v in r("ages").iterrows():
        x = mine[mine.market == v.market]
        x = x[{"1–3 週": x.base <= 3, "4–11 週": (x.base > 3) & (x.base < 12), "12–25 週": (x.base >= 12) & (x.base < 26), "26–52 週": x.base >= 26, "久盤，最深 30% 以內": x.flat, "久盤，跌得更深": x.long & (x.depth < -30),
               "一年新高": x.year, "沒創一年新高": ~x.year, "全部": x.base > 0}[v.group]]
        for name, y in dict(breakouts=len(x), ret=x.ret.mean(), middle=x.ret.median(), win=100 * (x.ret > 0).mean(), ran=x.ran.mean(), ran_middle=x.ran.median(), surge=100 * (x.ran.dropna() >= 50).mean()).items():
            check(f"{v.market} {v.group} {name}", v[name], y)
    accounts, w, lists = r("accounts_all"), r("deleted").set_index(["rule", "set", "segment"]), r("lists").set_index(["rule", "n", "segment"])
    for (key, rule, way), got, _ in first:
        for seg, v in got.items():
            d = accounts[(accounts.rule == rule) & (accounts.way == way) & (accounts.segment == seg) & (accounts.seed < MANY[way])].sort_values("seed")
            for name, y in zip(("cagr", "mdd", "entries"), v):
                check(f"{rule} {way} {seg} {name}：{MANY[way]} 個帳戶最大差異", 0., float(np.abs(d[name].to_numpy() - y).max()))
    for (key, rule, n), got in second:
        for seg, y in got.items():
            check(f"{rule} 隨機刪除 {n} {seg}", w.cagr[rule, n, seg], y)
    for (key, rule, n), got in third:
        for seg, v in got.items():
            for name, y in v.items():
                check(f"{rule} 名單 {n} {seg} {name}", lists[name][rule, n, seg], y)
    a = r("answers").iloc[0]
    one, ran, pay = ([sides[kind, *q] for kind in KINDS] for q in (("year", "ret"), ("long", "ran"), ("long", "ret")))
    label = "一年新高比較好" if one == [1, 1] else "看不穩" if 1 in one else "反而比較差" if -1 in one else "看不出來"
    check("第一問", a.year, label)
    check("第二問：衝得多兇", a.runs, {(1, 1): "說得對", (-1, -1): "相反"}.get(tuple(ran), "看不出來"))
    check("第二問：賺不賺", a.pays, {(1, 1): "多賺", (-1, -1): "少賺"}.get(tuple(pay), "看不出來"))
    v, w, x = r("gates").set_index(["rule", "gate"]), r("deleted"), r("lists")
    for rule in RULES:
        side = {way: {s: accounts[(accounts.rule == rule) & (accounts.way == way) & (accounts.segment == s)].sort_values("seed") for s in (*ERAS, WHOLE)} for way in ("now", "year")}
        more = {s: side["year"][s].cagr.to_numpy() - side["now"][s].cagr.to_numpy() for s in (*ERAS, WHOLE)}
        d = w[(w.rule == rule) & (w.segment == WHOLE)]
        y = x[x.rule == rule]
        got = {"多數順序賺更多": 100 * np.mean(more[WHOLE] > 1e-8), "三個時期都沒有少賺": min(np.median(more[s]) for s in ERAS), "回檔沒有變深": min(side["year"][s].mdd.median() - side["now"][s].mdd.median() for s in ERAS),
               "不是碰巧": 100 * np.mean(d[d.set >= 0].cagr < d[d.set < 0].cagr.item() - 1e-8), "換名單也有用": 100 * np.mean(y[y.segment == WHOLE].more > 1e-8)}
        ok = [got["多數順序賺更多"] >= 75, got["三個時期都沒有少賺"] >= -1e-8, got["回檔沒有變深"] >= -1 - 1e-8, got["不是碰巧"] >= 95, got["換名單也有用"] >= 80 and all(y[y.segment == s].more.median() >= -1e-8 for s in ERAS)]
        for (gate, value), passed in zip(got.items(), ok):
            check(f"{rule} 標準：{gate}", v.value[rule, gate], float(value))
            check(f"{rule} 標準：{gate}，過不過", float(v.passed[rule, gate]), float(passed))
        check(f"{rule} 決定", v.decision[rule, "不是碰巧"], "建議放進前瞻紀錄" if all(ok) and label == "一年新高比較好" else "不改")
    after_the_fact(mine, r, check)
    log, single = {case: x for case, _, x in first}, {(a, b): v for a, b, v in zip(mine.day[mine.market == "electronics"], mine.stock[mine.market == "electronics"], mine.ret[mine.market == "electronics"])}
    t = r("changes", parse_dates=["day"], dtype=dict(stock=str))
    for key in KEYS:
        for rule in RULES:
            a, b = log[key, rule, "now"], log[key, rule, "year"]
            got = {c: (b.get(c, 0) - a.get(c, 0)) * single[c] / 10 for c in {*a, *b} if abs(a.get(c, 0) - b.get(c, 0)) > 1e-8}
            d = t[(t.account == key) & (t.rule == rule)]
            check(f"{key} {rule} 買賣有變的筆數", len(d), len(got))
            check(f"{key} {rule} 每一筆的影響，最大差異", 0., max(abs(v - got[c]) for *c, v in zip(d.day, d.stock, d.effect) for c in [tuple(c)]))
    t = pd.DataFrame(rows)
    t.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig", float_format="%.8f")
    print(t[~t.same].to_string(index=False) if not t.same.all() else "", "same", int(t.same.sum()), "of", len(t))


if __name__ == "__main__":
    run(*map(int, sys.argv[1:]))
