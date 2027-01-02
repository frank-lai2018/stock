"""Independent check of round 57: prices, foreign buying, revenue highs and industries of the companies outside electronics are read again from the raw files on this machine,
and the pool, the rules, the accounts, the coefficients, the ranges, the labels and every table are worked out again with plain loops, without importing the programs of rounds 52, 56 and 57."""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
import csv
import json
import math
import re
import sys

import numpy as np
import pandas as pd

from research_lin_round51_audit import DATA_DIR, critical, spread
from research_lin_round52_audit import KEYS, PERIODS, RULES, SPANS, books, labels, marks, ready, summary
from research_lin_round56_audit import bars

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL, RAW = HERE / "research" / "lin_round57", HERE / ".local", Path(DATA_DIR)
GROUPS = ("others", "no_sea", "survivors")
TECH = {"半導體業", "電子零組件業", "電腦及週邊設備業", "光電業", "通信網路業", "其他電子業", "資訊服務業", "電子通路業", "數位雲端"}
SEA = "航運業"
CODE = re.compile(r"\d{4}")
CHANGE, SAME = (2013, 1), (2015, 1)                                       # revenue is consolidated from the first month on; from the second on, so are the 24 months before
NAMED = (0, 15, 112, 127)
SOME = dict(others=(5, 18, 31, 44, 57, 70, 83, 96, 103, 111, 119, 122, 125), no_sea=(0, 15, 44, 83, 111, 127), survivors=(0, 15, 44, 83, 111, 127))
LOOKS = dict(main=(40, True, False), hold20=(20, True, False), hold60=(60, True, False), below=(40, False, False), split=(40, True, True))   # days held, TAIEX above its season line, foreign buying and revenue high apart
SETS = (0, 57, 199)
MERGED = {"生技醫療業": "生技醫療", "金融業": "金融保險", "觀光餐旅": "觀光事業", "油電燃氣業": "油電燃氣"}


# ---------- raw files ----------

def month_number(y, m):
    return y * 12 + m - 1


def offices():
    """{(stock, month): (industry, revenue, revenue a year before)} from the official monthly files, as every company was labelled at the time."""
    x = pd.read_pickle(LOCAL / "lin_round43" / "archive.pkl").sort_values(["stock", "month"], kind="stable")
    rows = [(s, month_number(m.year, m.month), re.sub("類$", "", i).replace("周邊", "週邊"), r, y, k)
            for s, m, i, r, y, k, n in zip(x.stock, x.month, x.industry, x.revenue, x.last_year, x.market, x.name) if not re.search("-(KY)?創", n) and s != "6854"]
    rows = [r for r in rows if r[2] != "管理股票"]
    out = {}
    for n, (s, m, label, now, ago, source) in enumerate(rows):
        if source == "value" and m == month_number(2021, 12):                # that file was printed with wrong headings: the label of the month before, or after
            near = [rows[k][2] for k in (n - 1, n + 1) if 0 <= k < len(rows) and rows[k][0] == s]
            label = near[0] if near else label
        out[s, m] = label, now, ago
    return out


def number(text):
    return float(str(text).replace(",", ""))


def foreign(ids, days):
    """Net shares bought by foreign investors: the file of every stock, and the daily files of the exchanges where there are any."""
    col, row = {s: n for n, s in enumerate(ids)}, {d.strftime("%Y-%m-%d"): n for n, d in enumerate(days)}
    out = np.full((len(days), len(ids)), np.nan)
    for s, j in col.items():
        path = RAW / "Fundamentals" / s / f"{s}_institutional.csv"
        if path.exists():
            with open(path, encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f):
                    if r["date"] in row:
                        out[row[r["date"]], j] = number(r["Foreign_Investor_net"] or "nan")
    for folder in sorted((RAW / "Chips").iterdir()):
        if folder.name not in row:
            continue
        listed, counter = folder / "TWSE_T86.csv", folder / "TPEX_inst.json"
        lines = []
        if listed.exists():
            lines += [r for r in csv.reader(re.sub(r'(^|,)="', r'\1"', listed.read_bytes().decode("big5", "ignore"), flags=re.M).splitlines()) if len(r) >= 19]
        if counter.exists():
            x = json.loads(counter.read_bytes().decode("utf-8", "ignore"))
            lines += [r for r in (x["tables"][0].get("data") if x.get("tables") else x.get("data")) or [] if len(r) >= 20]
        for r in lines:
            j = col.get(r[0].strip())
            if j is not None:
                out[row[folder.name], j] = number(r[4])
    return out


def revenue_highs(sales, ids):
    """{month: which stocks sold more than in each of the 24 months before}. Months before 2013 are put on the consolidated basis with what was known by then."""
    first, same, out = month_number(*CHANGE), month_number(*SAME), {}
    known = {m for _, m in sales}
    for m in range(min(known) + 24, max(known) + 1):
        on = np.zeros(len(ids), bool)
        for j, s in enumerate(ids):
            now = lambda k: sales.get((s, k), (np.nan, np.nan))[0]
            ago = lambda k: sales.get((s, k), (np.nan, np.nan))[1]
            past = [now(k) for k in range(m - 24, m)]
            if not all(v == v for v in past) and m >= same or now(m) != now(m):
                continue
            if first <= m < same:
                if m < first + 12:                                         # this year against last year, on both bases, for the months out so far
                    pairs = [(ago(k), now(k - 12)) for k in range(first, m + 1)]
                    pairs = [(a, b) for a, b in pairs if a == a and b == b]
                    ratio = sum(a for a, _ in pairs) / sum(b for _, b in pairs) if pairs else np.nan
                    past = [now(k) * (ratio if k < first else 1) for k in range(m - 24, m)]
                else:                                                      # the figures of a year before as printed a year later
                    past = [ago(k + 12) if k < first else now(k) for k in range(m - 24, m)]
            on[j] = all(v == v for v in past) and now(m) > max(past)
        out[m] = on
    return out


def raw(key):
    """Prices, revenue, foreign buying and industries of the companies outside electronics, from the raw files."""
    x, d, office = bars(key, "others"), pd.read_pickle(LOCAL / "lin_round43" / f"{key}.pkl"), offices()
    outside = {k: v for k, v in office.items() if v[0] not in TECH}
    named = {s for s, _ in outside}
    at = [n for n, s in enumerate(x.ids) if s in named]
    ids, T = [x.ids[n] for n in at], len(x.days)
    month = [month_number(day.year, day.month) - (1 if day.day > 15 else 2) for day in x.days]
    industry = np.array([[outside.get((s, m), ("",))[0] for s in ids] for m in month])
    mine = set(ids)
    sales = {k: tuple(a if a > 0 else np.nan for a in v[1:]) for k, v in outside.items() if k[0] in mine}
    months = range(min(m for _, m in sales), max(m for _, m in sales) + 1)
    index = pd.DatetimeIndex([pd.Timestamp(m // 12, m % 12 + 1, 1) for m in months])
    now, ago = (pd.DataFrame([[sales.get((s, m), (np.nan, np.nan))[k] for s in ids] for m in months], index=index, columns=ids) for k in (0, 1))
    return SimpleNamespace(days=x.days, ids=ids, t0=x.t0, data={f: pd.DataFrame(getattr(x, f)[:, at]) for f in ("o", "h", "l", "c", "amt", "vol")}, level=1., tw=d["tw"], then=industry != "",
                           sales=SimpleNamespace(now=now, ago=ago), flow=foreign(ids, x.days), origin=np.full(len(ids), "ours"), printed=sales, month=month, industry=industry)


def prepare(key):
    """Marks of the companies outside electronics, worked out by the loops of round 52's audit from these raw files."""
    e = raw(key)
    highs = revenue_highs(e.printed, e.ids)
    m = marks(key, e, np.array([highs.get(k, np.zeros(len(e.ids), bool)) for k in e.month]), ([], []))
    m |= dict(own=m["weak"], weak=ready(key).weak, industry=e.industry[m["t"]])
    pd.to_pickle(m, LOCAL / "lin_round57" / f"audit_{key}.pkl")
    return key


@lru_cache(maxsize=2)
def market(who, key):
    if who == "electronics":
        return ready(key)
    if who == "survivors":
        m, origin = ready(key), pd.read_pickle(LOCAL / "lin_round43" / f"{key}.pkl")["origin"]
        m.pool = m.pool & (np.asarray(origin) != "absent")
        return m
    m = SimpleNamespace(**pd.read_pickle(LOCAL / "lin_round57" / f"audit_{key}.pkl"))
    if who == "no_sea":
        m.pool = m.pool & (m.industry != SEA)
    if who == "own":
        m.weak = m.own
    if who == "both":
        a = ready(key)
        side = lambda f: np.concatenate([getattr(a, f), getattr(m, f)], axis=-1)
        return SimpleNamespace(key=key, days=a.days, t0=a.t0, t=a.t, above=a.above, weak=a.weak, ids=[*a.ids, *m.ids], **{f: side(f) for f in ("o", "l", "last", "sell", "stop", "pool", "breakout", "revenue", "pattern", "foreign", "high")})
    return m


def cells(key):
    """How many marks differ from those of the program, inside the pool."""
    m, p = market("others", key), pd.read_pickle(LOCAL / "lin_round57" / f"others_{key}.pkl")
    rows = [("股票名單不同的家數", len(set(m.ids) ^ {str(s) for s in p["ids"]}))]
    at = [m.ids.index(str(s)) for s in p["ids"]]
    rows.append(("週四與大盤狀態不同的天數", int((p["t"] != m.t).sum() + (p["above"][m.t0:] != m.above[m.t0:]).sum() + (p["bear"][m.t0 - 1:] != m.weak[m.t0 - 1:]).sum())))
    rows.append(("自己的指數轉弱日不同的天數", int((p["own"][m.t0 - 1:] != m.own[m.t0 - 1:]).sum())))
    pool = m.pool[:, at]
    rows.append(("底池不同的股票數", int((p["pool"] != pool).sum())))
    rows += [(f"{name} 不同的股票數", int((p[name] != getattr(m, name)[:, at] & pool).sum())) for name in ("breakout", "revenue", "pattern")]
    layer = np.where(m.foreign, np.where(m.high, 2, 1), 0)[:, at]
    rows.append(("買進順序不同的股票數", int(((p["tier"] != layer) & pool).sum())))
    rows.append(("產業不同的股票數", int(((p["industry"] != m.industry[:, at]) & pool).sum())))
    return [(f"{key} {what}", n) for what, n in rows]


# ---------- accounts ----------

def account(case):
    """Every account of one combination in one group, and the growth of the average one by quarter."""
    who, key, on, n = case
    m = market(who, key)
    curves, counts = books(m, on, n)
    quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
    ends = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])]
    level = np.log(curves[:, [m.t0 - 1, *ends]]).mean(axis=0)
    return case, summary(m, curves, counts), pd.Series(np.diff(level), index=quarter[ends])


# ---------- stock by stock ----------

def later(m, i, j, hold):
    """Percent from the open after evening i to the first open `hold` days later at which the stock can be sold."""
    on = np.flatnonzero(m.sell[i + 1 + hold:, j])
    return 100 * ((m.o[i + 1 + hold + on[0], j] if len(on) else m.last[-1, j]) / m.o[i + 1, j] - 1)


def solve(columns, y):
    """Coefficients by the normal equations; a trait that fewer than three stocks have, or lack, is left out."""
    fine = [c for c, x in enumerate(columns) if (x > 0).sum() >= 3 and (x == 0).sum() >= 3]
    a = np.column_stack([np.ones(len(y)), *[columns[c].astype(float) for c in fine]])
    b = np.linalg.pinv(a.T @ a) @ (a.T @ y)
    return {c: b[1 + n] for n, c in enumerate(fine)}


def evenings(case):
    """One row of coefficients for every Thursday; a set number shuffles the revenue marks among the stocks of the evening."""
    who, key, tag = case
    m, (hold, above, split), rows = market(who, key), LOOKS.get(tag, LOOKS["main"]), []
    fake = np.random.default_rng([43, 2, tag]) if isinstance(tag, int) else None
    names = ("breakout", "revenue", "pattern", *(("foreign", "high") if split else ("order",)))
    for k, i in enumerate(m.t):
        if i + 1 + hold >= len(m.days) or bool(m.above[i]) != above:
            continue
        j = np.flatnonzero(m.pool[k])
        y = np.array([later(m, i, x, hold) for x in j])
        sold = m.revenue[k, j] if fake is None else fake.permutation(m.revenue[k, j])
        layer = np.where(m.foreign[k, j], np.where(m.high[k, j], 2, 1), 0)
        three = m.breakout[k, j] & sold & m.pattern[k, j]
        columns = [m.breakout[k, j], sold, m.pattern[k, j], *((m.foreign[k, j], m.high[k, j]) if split else (layer,))]
        rows.append(dict(who=who, what=tag, day=m.days[i + 1], together=y[three].mean() - y.mean() if three.any() else np.nan, **{names[c]: v for c, v in solve(columns, y).items()}))
    return pd.DataFrame(rows)


def bought(key):
    """Breakouts with revenue and pattern above the season line against the pool of their evening."""
    m, rows = market("others", key), []
    for k, i in enumerate(m.t):
        if m.above[i] and i + 41 < len(m.days):
            pool = {x: later(m, i, x, 40) for x in np.flatnonzero(m.pool[k])}
            rows += [(m.days[i + 1], m.ids[x], m.industry[k, x], v, sum(pool.values()) / len(pool)) for x, v in pool.items() if m.breakout[k, x] and m.revenue[k, x] and m.pattern[k, x]]
    return pd.DataFrame(rows, columns=["day", "stock", "industry", "ret", "pool"])


# ---------- answers ----------

def advantage(q):
    """All seven rules against random buying: points a year with the 95% range, the three periods and the label."""
    a, b = q["127"].to_numpy(), q["0"].to_numpy()
    d, n = a - b, len(q)
    era = np.array([PERIODS[0] if int(s[:4]) < 2017 else PERIODS[1] if int(s[:4]) < 2024 else PERIODS[2] for s in q.index])
    half = critical(n - 1, .05) * math.sqrt(((d - d.mean()) ** 2).sum() * n / (n - 1)) / n
    turn = lambda v, on: 100 * 4 * v * (math.exp(4 * a[on].mean()) - math.exp(4 * b[on].mean())) / (4 * a[on].mean() - 4 * b[on].mean())
    every = np.ones(n, bool)
    parts = {p: d[era == p].mean() for p in PERIODS}
    out = dict(gain=turn(d.mean(), every), low=turn(d.mean() - half, every), high=turn(d.mean() + half, every), **{f"gain_{p}": turn(v, era == p) for p, v in parts.items()})
    return out, "沒有用" if d.mean() <= 0 else "有用" if d.mean() > half and min(parts.values()) > 0 else "看不出來"


def run(workers=6):
    rows = []

    def check(what, theirs, mine, close=1e-6):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close or (np.isnan(theirs) and np.isnan(mine))
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name, folder=OUT, **q: pd.read_csv(folder / f"{name}.csv", encoding="utf-8-sig", **q)
    main = [("others", k, s, 1000) for k in KEYS[::-1] for s in (*NAMED, *(127 ^ 1 << b for b in range(7)))] + [(who, k, s, 1000) for who in ("own", "both") for k in KEYS[::-1] for s in (0, 127)]
    some = [(who, k, s, 300) for who in GROUPS for k in KEYS[::-1] for s in SOME[who]]
    looks = [(who, k, tag) for who in GROUPS for tag in (LOOKS if who == "others" else ("main",)) for k in KEYS] + [("others", k, n) for n in SETS for k in KEYS]
    with ProcessPoolExecutor(workers) as pool:
        list(pool.map(prepare, KEYS))
        first, second = [pool.submit(account, c) for c in main + some], [pool.submit(evenings, c) for c in looks]
        third, fourth = [pool.submit(bought, k) for k in KEYS], [pool.submit(cells, k) for k in KEYS]
        first, second, third, fourth = ([f.result() for f in x] for x in (first, second, third, fourth))
    for what, n in (x for part in fourth for x in part):
        check(what, 0, n)
    # accounts
    kept, t = {case: spans for case, spans, _ in first}, r("accounts").set_index(["who", "on", "segment"])
    for (who, key, on, n), spans in kept.items():
        for p, x in spans.items() if n == 1000 else ():
            base = kept[who, key, 127, 1000][p]
            got = dict(zip(("cagr", "mdd", "entries"), np.median(x, axis=1)), change=np.median(x[0] - base[0]), deeper=np.median(x[1] - base[1]), better=100 * np.mean(x[0] - base[0] > 1e-8))
            for c, v in got.items():
                check(f"{who} 組合 {on} {p} {c}", float(t.loc[(who, on, p), c]), float(v))
    quarters = {who: r(f"quarters_{who}").set_index("quarter") for who in GROUPS} | dict(electronics=r("quarters_filled", LOCAL.parent / "research" / "lin_round52").set_index("quarter"))
    middle = {who: r(f"middle_{who}") for who in GROUPS}
    for (who, key, on, n), spans, growth in first:
        if n == 300:
            check(f"{who} 組合 {on} {key} 每季平均成長，最大差異", 0., float(np.abs(quarters[who][str(on)].reindex(growth.index) - growth).max()), 1e-7)
            m = middle[who][middle[who].on == on].set_index("segment")
            for p, x in spans.items():
                check(f"{who} 組合 {on} {p} 年化、回檔、筆數中位數，最大差異", 0., float(np.abs(m.loc[p, ["cagr", "mdd", "entries"]].to_numpy(float) - np.median(x, axis=1)).max()))
    # stock by stock
    d, s = pd.concat(second, ignore_index=True), r("stocks")
    era = np.where(d.day < pd.Timestamp("2017-01-01"), PERIODS[0], np.where(d.day < pd.Timestamp("2024-01-01"), PERIODS[1], PERIODS[2]))
    for (who, what, key), g in s[s.evenings > 0].groupby(["who", "what", "key"], sort=False):
        worst, on = 0., (d.who == who) & (d.what == what) & d[key].notna()
        for x in g.itertuples():
            v = d[on & ((x.period == "全部") | (era == x.period))]
            worst = max(worst, abs(x.evenings - len(v)), *np.abs(np.array([x.value, x.low, x.high]) - spread(v[key].to_numpy(), np.ones(len(v)), v.day, .01)))
        check(f"個股 {who} {what} {key} 平均與範圍，最大差異", 0., float(worst), 1e-4)
    f = r("fake").set_index("set")
    for n in SETS:
        v = d[(d.what == n) & d.revenue.notna()]
        for c, x in zip(("value", "low", "high"), spread(v.revenue.to_numpy(), np.ones(len(v)), v.day, .01)):
            check(f"隨機標記 {n} {c}", float(f[c][n]), float(x), 1e-4)
    check("隨機標記範圍沒包含零的組數", int(f.out.sum()), int(((f.low > 0) | (f.high < 0)).sum()))
    # whole set, labels, conclusion
    w = r("whole").set_index("who")
    whole = {}
    for who, q in quarters.items():
        got, whole[who] = advantage(q)
        for c, v in got.items():
            check(f"{who} 整套規則減隨便買 {c}", float(w[c][who]), v, 1e-4)
        check(f"{who} 整套規則減隨便買 判定", w.label[who], whole[who])
    one, v = s[(s.what == "main") & (s.period == "全部")].set_index(["who", "key"]), r("verdict").set_index(["who", "key"])
    mine = {who: labels(quarters[who], middle[who], one.loc[who]) for who in GROUPS}
    for who, x in mine.items():
        for k in RULES:
            check(f"{who} {k} 判定", v.verdict[who, k], x.verdict[k])
            check(f"{who} {k} 降低風險", bool(v.calmer[who, k]), bool(x.calmer[k]))
            check(f"{who} {k} 貢獻、範圍、情境、時期、回檔，最大差異", 0., float(np.abs(v.loc[(who, k), x.columns[2:]].to_numpy(float) - x.loc[k, x.columns[2:]].to_numpy(float)).max()), 1e-4)
    old = lambda name: r(name, LOCAL.parent / "research" / "lin_round52")
    e = old("stocks_filled")
    before = labels(quarters["electronics"], old("factorial_filled"), e[(e.what == "main") & (e.period == "全部")].set_index("key"))
    five = [k for k in RULES if before.verdict[k] == "站得住"]
    good = [k for k in five if mine["others"].verdict[k] in ("站得住", "可能有用")]
    word = "規則本身有用" if whole["others"] == "有用" and len(good) >= 4 else "離開電子股就沒用" if whole["others"] == "沒有用" or len(good) <= 1 else "只有一部分換產業也有用"
    a = r("answers").iloc[0]
    check("電子股站得住的規則數", 5, len(five))
    check("結論", a.conclusion, word)
    check("換產業也過的規則", a.kept, "、".join(good))
    # added after the results were known: settings with and without buying breakouts only
    t = r("settings").set_index(["who", "key", "breakouts_only"])
    check("搭配表的列數", len(t), 4 * 6 * 2)
    for who, q in quarters.items():
        year = [400 * sum(q[str(on)]) / len(q) for on in range(128)]
        for bit, k in enumerate(RULES[1:], 1):
            for first in (True, False):
                more = [year[on + (1 << bit)] - year[on] for on in range(128) if not on >> bit & 1 and (on % 2 == 1) == first]
                for c, v in dict(settings=len(more), better=sum(x > 0 for x in more), gain=sum(more) / len(more)).items():
                    check(f"{who} {k} {'只買突破' if first else '不限突破'} {c}", float(t.loc[(who, k, first), c]), float(v))
    # industries
    b, t = r("breakouts", dtype=dict(stock=str), parse_dates=["day"]).sort_values(["day", "stock"]).reset_index(drop=True), pd.concat(third).sort_values(["day", "stock"]).reset_index(drop=True)
    check("各產業突破筆數", len(b), len(t))
    check("各產業突破的日期、股票、產業", "一樣", "一樣" if b[["day", "stock", "industry"]].equals(t[["day", "stock", "industry"]]) else "不同")
    check("各產業突破的報酬，最大差異", 0., float(np.abs(b[["ret", "pool"]].to_numpy() - t[["ret", "pool"]].to_numpy()).max()))
    groups = {}
    for x in t.itertuples():
        groups.setdefault(MERGED.get(x.industry, x.industry), []).append((x.ret, x.ret - x.pool))
    small = [p for k, x in groups.items() if len(x) < 100 for p in x]
    groups = {k: x for k, x in groups.items() if len(x) >= 100} | {"其餘小類合計": small, "全部": [p for x in groups.values() for p in x]}
    i = r("industries").set_index("industry")
    check("產業名單", "、".join(sorted(i.index)), "、".join(sorted(groups)))
    for k, x in groups.items():
        for c, y in dict(breakouts=len(x), ret=sum(a for a, _ in x) / len(x), gap=sum(b for _, b in x) / len(x), better=100 * sum(b > 0 for _, b in x) / len(x)).items():
            check(f"產業 {k} {c}", float(i[c][k]), float(y))
    x = pd.DataFrame(rows)
    x.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig", float_format="%.8f")
    print(x[~x.same].to_string(index=False) if not x.same.all() else "", "same", int(x.same.sum()), "of", len(x))


if __name__ == "__main__":
    run(*map(int, sys.argv[1:]))
