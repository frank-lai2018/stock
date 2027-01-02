"""Independent check of round 69: contract liabilities are read again report by report, revenue is added up month by month, the regressions are solved with one column per evening,
and his slips, sampled accounts, yearly growth, gates and every table are worked out again without importing the programs of rounds 52, 57, 58 and 60 to 69.
Run:  python -X utf8 -W ignore research_lin_round69_audit.py [workers]"""
from bisect import bisect_left
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
import csv
import itertools
import json
import math
import os
import sys

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

from research_lin_round52_audit import summary
from research_lin_round60_audit import FULL, KEYS, middle, seen, share
from research_lin_round61_audit import company
from research_lin_round62_audit import dealt
from research_lin_round64_audit import books_64
from research_lin_round66_audit import raw_price_and_amt20
from research_lin_round68_audit import answer, held_of, reach, side, span_of

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round69", HERE / ".local"
GROUPS, WHO, PERIODS = ("electronics", "others"), ("Q", "E2", "others"), ("2017-23", "2024-26")
SPANS, LEAST, CLAIMS, AFTER = (*PERIODS, FULL), (0, 20, 50), ("much", "more"), (5, 20, 40, 60)
SEED, FAKES, OLDEST, EVERY = 69, 1000, 10, 50
LEVELS = dict(more=1.2, more_0=1., more_50=1.5)


# ---------- reports and revenue ----------

def deadline(year, q):
    return pd.Timestamp(*{1: (year, 5, 15), 2: (year, 8, 14), 3: (year, 11, 14), 4: (year + 1, 3, 31)}[q])


@lru_cache(maxsize=1)
def filed():
    """(company, year, quarter): contract liabilities; and the deadlines of all quarters."""
    out = {}
    for f in (LOCAL / "lin_round69" / "balance").glob("*.json"):
        for day, item, value, _ in json.loads(f.read_text(encoding="utf-8"))["rows"]:
            y, m = int(day[:4]), int(day[5:7])
            if item == "CurrentContractLiabilities" and y >= 2018 and value >= 0:
                out.setdefault((f.stem, y, m // 3), float(value))
    last = max(k[1:] for k in out)
    quarters = [(y, q) for y in range(2018, last[0] + 1) for q in range(1, 5) if (y, q) <= last]
    return out, quarters, [deadline(*q) for q in quarters]


@lru_cache(maxsize=1)
def sold():
    x = pd.concat([pd.read_pickle(LOCAL / "lin_round43" / "archive.pkl")])
    return {(r.stock, (r.month.year * 12 + r.month.month - 1)): 1000. * r.revenue for r in x[["stock", "month", "revenue"]].itertuples() if r.revenue == r.revenue}


def last_month(day):
    """The newest month whose revenue counts: until the fifteenth it is the one before the last, as in all rounds."""
    m = day.year * 12 + day.month - 1
    return m - (1 if day.day > 15 else 2)


@lru_cache(maxsize=2)
def orders_of(grp):
    a = company("Q" if grp == "electronics" else "others", FULL)
    value, quarters, ends = filed()
    revenue, ids, days = sold(), [str(s) for s in a["ids"]], a["days"]
    out = {k: np.full((len(days), len(ids)), np.nan) for k in ("level", "ratio", "added")}
    memo = {}
    for i, day in enumerate(days):
        k = bisect_left(ends, day) - 1
        if k < 0 or (day - ends[k]).days > 140:
            continue
        month = last_month(day)
        if (k, month) not in memo:
            rows = np.full((3, len(ids)), np.nan)
            y, q = quarters[k]
            for j, s in enumerate(ids):
                now, ago = value.get((s, y, q)), value.get((s, y - 1, q))
                if now is None:
                    continue
                twelve = [revenue.get((s, month - n)) for n in range(12)]
                total = sum(twelve) if None not in twelve else 0
                if total > 0:
                    rows[0, j] = 100 * now / total
                if ago is not None:
                    rows[1, j] = now / ago if ago > 0 else math.inf if now > 0 else 0
                    if total > 0:
                        rows[2, j] = 100 * (now - ago) / total
            memo[k, month] = rows
        for n, c in enumerate(("level", "ratio", "added")):
            out[c][i] = memo[k, month][n]
    return out | dict(ids=ids)


# ---------- stock by stock ----------

def cells(grp):
    a, h, o = company("Q" if grp == "electronics" else "others", FULL), held_of(grp, FULL), orders_of(grp)
    _, ids, price, amount = raw_price_and_amt20(grp, FULL)
    assert ids == h["ids"] == o["ids"]
    f, T, J = lambda n: a[n], len(a["days"]), len(ids)
    want = f("base") & f("amount_20") & f("line_known_50") & f("weeks_known_12") & f("line_50") & f("weeks_12") & f("rises") & f("growth_20") & a["above_60"][a["t"]][:, None] & (amount[a["t"]] > 0)
    nxt = np.full((T + 1, J), T)
    for t in range(T - 1, -1, -1):
        nxt[t] = np.where(a["sell"][t], t, nxt[t + 1])
    out = []
    for k, j in np.argwhere(want):
        i, row = int(a["t"][k]), {}
        if a["days"][i] <= deadline(2018, 1):
            continue
        for hold in AFTER:
            row[f"after_{hold}"] = math.nan
            if i + 1 + hold < T:
                s = nxt[i + 1 + hold, j]
                row[f"after_{hold}"] = 100 * ((a["last"][-1, j] if s == T else a["o"][s, j]) / a["o"][i + 1, j] - 1)
        p = [v for v in price[max(0, i - 1 - OLDEST):i, j][::-1] if v == v]
        out.append(dict(k=int(k), day=a["days"][i], size=math.log(amount[i, j]), level=o["level"][i, j], ratio=o["ratio"][i, j], added=o["added"][i, j], cap=math.log(h["issued"][i, j] * p[0]) if p and h["issued"][i, j] == h["issued"][i, j] else math.nan, **row))
    return grp, pd.DataFrame(out)


def feature(g, name):
    if name == "much":
        return g.level.map(lambda v: math.log2(min(max(v, .1), 50)) if v == v else math.nan)
    if name == "added":
        return g.added.map(lambda v: min(max(v, -10), 10) if v == v else math.nan)
    return g.ratio.map(lambda v: float(v >= LEVELS[name]) if v == v else math.nan)


def solved(g, name, hold, kind, rng=None):
    """The slope from one big least-squares problem: a column for every evening, the ones that are taken out, and the feature."""
    x = feature(g, name)
    ok = x.notna() & g[f"after_{hold}"].notna() & (g.cap.notna() if kind == "cap" else True)
    g, x = g[ok], x[ok].to_numpy(float)
    if len(g) < 6:
        return None
    evening = g.k.to_numpy()
    D = (evening[:, None] == np.unique(evening)[None, :]).astype(float)
    s = g["size"].to_numpy(float) - g["size"].mean()
    Z = np.column_stack([D, *(() if kind == "plain" else (s, s * s)), *((g.cap.to_numpy(float) - g.cap.mean(),) if kind == "cap" else ())])
    y = g[f"after_{hold}"].to_numpy(float)
    many = x[np.argsort(rng.random((FAKES, len(x))), axis=1)].T if rng else np.zeros((len(x), 0))
    left = np.column_stack([x, y, many])
    left = left - Z @ np.linalg.lstsq(Z, left, rcond=None)[0]
    a, b, m = left[:, 0], left[:, 1], left[:, 2:]
    if a @ a <= 1e-9:
        return None
    square = (m * m).sum(axis=0)
    return len(g), D.shape[1], float(a @ b / (a @ a)), np.where(square > 1e-9, m.T @ b / np.where(square > 1e-9, square, 1), 0)


def compare(case):
    d, grp, name, hold, kind = case
    main, out = name in CLAIMS and (hold, kind) == (40, "amount"), []
    for q, g in d.groupby([f"{v.year}Q{v.quarter}" for v in d.day]):
        rng = np.random.default_rng([SEED, 1, GROUPS.index(grp), CLAIMS.index(name), int(q[:4]), int(q[-1])]) if main else None
        r = solved(g, name, hold, kind, rng)
        if r:
            out.append((grp, name, hold, kind, q, *r))
    return out


# ---------- accounts ----------

def sets():
    order = np.random.default_rng([SEED, 2]).permutation(500)
    return {n: x | dict(least=LEAST[k % 3]) for (n, x), k in zip(dealt().items(), order)}


def account(case):
    who, n, x = case
    o, m = orders_of("others" if who == "others" else "electronics"), seen(company(who, FULL), x, who == "E2", x["day"])
    want, loose, some = m.ok & m.above[m.t][:, None], np.zeros(m.ok.shape, bool), np.zeros(m.ok.shape, bool)
    for k, i in enumerate(m.t):
        js = np.flatnonzero(want[k])
        bad = [j for j in js if o["ratio"][i, j] < 1 + x["least"] / 100]
        loose[k, bad] = True
        if bad:
            u = np.random.default_rng([SEED, 3, n, m.days[i].toordinal()]).random(len(m.ids))
            some[k, sorted(js, key=lambda j: u[j])[:len(bad)]] = True
    quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
    ends, out = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])], {}
    for way, drop in (("no_orders", loose), ("no_orders_random", some)):
        v = seen(company(who, FULL), x, who == "E2", x["day"])
        v.ok = m.ok & ~drop
        curves, counts, *_ = books_64(v, x | dict(gain=float("inf"), extra=0), "now")
        out[way] = {p: np.median(b, axis=1) for p, b in summary(v, curves, counts).items()}, pd.Series(np.diff(np.log(curves[:, [m.t0 - 1, *ends]]).mean(axis=0)), index=quarter[ends]), (int(want.sum()), int(loose.sum()))
    return (who, n), out


def run(workers=2):
    rows = []

    def check(what, theirs, mine, close=1e-6):
        same = theirs == mine if isinstance(theirs, str) else theirs == mine or abs(theirs - mine) <= close or (np.isnan(theirs) and np.isnan(mine))
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name, folder=OUT, **q: pd.read_csv(folder / f"{name}.csv", encoding="utf-8-sig", **q)
    own = sets()
    views = [(c, 40, "amount") for c in CLAIMS] + [(c, h, "amount") for c in CLAIMS for h in (5, 20, 60)] + [(c, 40, k) for c in CLAIMS for k in ("plain", "cap")] + [(c, 40, "amount") for c in ("more_0", "more_50", "added")]
    with ProcessPoolExecutor(workers) as pool:
        waiting = [pool.submit(account, (who, n, own[n])) for who in WHO for n in list(own)[::EVERY]]
        mine = dict(pool.map(cells, GROUPS))
        quarters = [x for v in pool.map(compare, [(mine[g], g, *v) for v in views for g in GROUPS]) for x in v]
        done = [f.result() for f in waiting]

    # contract liabilities
    cover = r("coverage").set_index("who")
    for g in GROUPS:
        o, d = orders_of(g), mine[g]
        with np.load(LOCAL / "lin_round69" / f"orders_{g}.npz") as f:
            for c in ("level", "ratio", "added"):
                a, b = f[c], o[c]
                check(f"{g} {c} 有沒有數字不同的格數", 0, int((np.isnan(a) != np.isnan(b)).sum()))
                check(f"{g} {c} 無限大不同的格數", 0, int((np.isinf(a) != np.isinf(b)).sum()))
                fine = np.isfinite(a) & np.isfinite(b)
                check(f"{g} {c} 最大相對差異", 0., float((np.abs(a[fine] - b[fine]) / np.maximum(1, np.abs(b[fine]))).max()), 1e-9)
        row, later = cover.loc[g], d[d.day > deadline(2019, 1)]
        known = d.ratio.dropna()
        for c, v in dict(cells=len(d), no_level=100 * d.level.isna().mean(), later=len(later), no_ratio=100 * later.ratio.isna().mean(), **{f"level_{p}": np.nanpercentile(d.level, p) for p in (25, 50, 75, 90)}, **{f"not_{v}": 100 * (known < 1 + v / 100).mean() for v in LEAST}).items():
            check(f"{g} {c}", float(row[c]), float(v))
    s = r("same_source").iloc[0]
    base, mineq = pd.read_pickle(LOCAL / "lin_round69" / "database.pkl"), filed()[0]
    got = [(mineq.get((x.stock_id, pd.Timestamp(x.period_date).year, pd.Timestamp(x.period_date).quarter)), x.value) for x in base.itertuples() if pd.Timestamp(x.period_date).year >= 2018 and any((x.stock_id, y, q) in mineq for y in range(2018, 2027) for q in range(1, 5))]
    check("和資料庫都有的筆數", int(s["rows"]), len(got))
    check("和資料庫不同的筆數", int(s.different), sum(a is not None and abs(a - b) > .5 for a, b in got))
    check("資料庫有、這輪沒有的筆數", int(s.absent), sum(a is None for a, _ in got))

    # stock by stock
    q = r("quarters").set_index(["who", "claim", "hold", "control", "quarter"])
    check("逐季比較列數", len(q), len(quarters))
    worst = np.zeros(3)
    for g, name, hold, kind, quarter, n, evenings, value, _ in quarters:
        v = q.loc[(g, name, hold, kind, quarter)]
        worst = np.maximum(worst, [abs(v.stocks - n), abs(v.evenings - evenings), abs(v.value - value)])
    for what, v in zip(("股票數", "晚上數", "差距"), worst):
        check(f"逐季比較 {what} 最大差異", 0., float(v), 1e-5)
    s, sides, luck = r("comparisons").set_index(["who", "claim", "hold", "control", "span"]), {}, {}
    for name, hold, kind in views:
        for g in GROUPS:
            x = [v for v in quarters if v[:4] == (g, name, hold, kind)]
            for span in ("全部", *PERIODS):
                some = [v for v in x if span == "全部" or span_of(pd.Period(v[4]).start_time) == span]
                row = s.loc[(g, name, hold, kind, span)]
                check(f"比較 {g} {name} {hold} 天 {kind} {span} 季數", int(row.quarters), len(some))
                for c, v in zip(("value", "low", "high"), reach([v[7] for v in some])):
                    check(f"比較 {g} {name} {hold} 天 {kind} {span} {c}", float(row[c]), float(v))
            if name in CLAIMS and (hold, kind) == (40, "amount"):
                _, low, high = reach([v[7] for v in x])
                sides[name, g], luck[name, g] = side(low, high), reach(np.stack([v[8] for v in x]))[1] > 0
    j, a, f = r("claims").set_index(["claim", "who"]), r("answers").set_index("claim"), r("fake").set_index("claim")
    for name in CLAIMS:
        for g in GROUPS:
            check(f"{name} {g} 方向", str(j.side[name, g]), sides[name, g])
            check(f"假世界 {name} {g}", float(f.loc[name, g]), 100 * float(luck[name, g].mean()), .11)
        both_right = 100 * float((luck[name, "electronics"] & luck[name, "others"]).mean())
        check(f"假世界 {name} 兩群都對", float(f.loc[name, "both"]), both_right, .11)
        check(f"假世界 {name} 不超過 1%", 1, int(both_right <= 1))
        check(f"{name} 結論", str(a.answer[name]), answer(sides[name, "electronics"], sides[name, "others"]))

    # his slips
    with open(HERE / "research" / "lin_round49" / "slips.csv", encoding="utf-8-sig", newline="") as file:
        buys = sorted({(x["day"], x["stock"]) for x in csv.DictReader(file) if x["act"] in ("buy", "add")})
    got = []
    for g in GROUPS:
        o, days = orders_of(g), company("Q" if g == "electronics" else "others", FULL)["days"]
        for day, stock in buys:
            if stock in o["ids"]:
                i = min(int(days.searchsorted(pd.Timestamp(day))), len(days) - 1)
                got.append((day, stock, *(float(o[c][i, o["ids"].index(stock)]) for c in ("level", "ratio"))))
    got = pd.DataFrame(got, columns=["day", "stock", "level", "ratio"]).drop_duplicates(["day", "stock"])
    c = mine["electronics"]
    his = r("his").set_index("group")
    for name, v in (("his", got), ("candidates", c[c.day >= pd.Timestamp(got.day.min())])):
        known = v.ratio.dropna()
        for col, value in dict(count=len(v), listed=100 * v.level.notna().mean(), level=v.level.median(), known=len(known), **{f"more_{x}": 100 * (known >= 1 + x / 100).mean() for x in LEAST}).items():
            check(f"扣訊單對照 {name} {col}", float(his.loc[name, col]), float(value))

    # settings and sampled accounts
    z, res = r("settings").set_index("n"), r("results")
    check("設定不同的組數", 0, sum((z.day[n], z.least[n]) != (v["day"], v["least"]) for n, v in own.items()))
    check("帳戶結果表列數", len(res), 500 * 2 * 3 * 3)
    at = res.set_index(["who", "way", "n", "segment"]).sort_index()
    grown = {who: pd.read_pickle(LOCAL / "lin_round69" / f"quarters_{who}.pkl") for who in WHO}
    for (who, n), ways in done:
        for way, (spans, g, (wanted, left)) in ways.items():
            tag = f"{who} {way} 第 {n} 組"
            for p, v in spans.items():
                check(f"{tag} {p} 年化、回檔、筆數最大差異", 0., float(np.abs(at.loc[(who, way, n, p), ["cagr", "mdd", "entries"]].to_numpy(float) - v).max()))
            row = at.loc[(who, way, n, FULL)]
            check(f"{tag} 想買和剔除的次數差異", 0, abs(int(row.wanted) - wanted) + abs(int(row["out"]) - left))
            check(f"{tag} 每季成長最大差異", 0., float(np.abs(grown[who][way, n].loc[g.index] - g).max()), 1e-7)

    # tables
    a = pd.read_csv(HERE / "research" / "lin_round62" / "results.csv", encoding="utf-8-sig").query("on == 127")
    b = pd.read_csv(HERE / "research" / "lin_round63" / "results.csv", encoding="utf-8-sig").query("who == 'E2' and way == 'now'")
    cols = ["who", "way", "n", "segment", "cagr", "mdd", "entries"]
    acc = {(v.who, v.way, int(v.n), v.segment): (v.cagr, v.mdd, v.entries) for v in pd.concat([res[cols], a.assign(who=a.who.replace("electronics", "Q"), way="now")[cols], b[cols]]).itertuples()}
    minus = lambda who, way, base, p, k, some=own: [acc[who, way, n, p][k] - acc[who, base, n, p][k] for n in some]
    y, by_year = r("years").set_index(["who", "year"]), {}
    for who in WHO:
        old = pd.read_pickle(LOCAL / "lin_round63" / "quarters_E2.pkl")["now"] if who == "E2" else pd.read_pickle(LOCAL / "lin_round62" / f"quarters_{'others' if who == 'others' else 'electronics'}.pkl").xs(127, axis=1, level=1)
        for way in ("now", "no_orders", "no_orders_random"):
            t, total = old if way == "now" else grown[who][way], {}
            for k in t.index:
                if int(k[:4]) >= 2017:
                    total[int(k[:4])] = total.get(int(k[:4]), 0.) + 100 * float(np.mean(t.loc[k].to_numpy()))
            by_year[who, way] = total
            check(f"{who} {way} 每年成長最大差異", 0., max(abs(float(y.loc[(who, k), way]) - v) for k, v in total.items()))
    g, m, fl, tc = (r(n).set_index(k) for n, k in (("gates", ["who", "gate"]), ("against", ["way", "base", "who", "segment"]), ("by_least", ["way", "base", "who", "segment", "least"]), ("touched", ["who", "least"])))
    for what, table, many in (("六項標準", g, 12), ("差距", m, 27), ("門檻", fl, 81), ("剔除", tc, 12)):
        check(f"{what}表列數", len(table), many)
    for way, base in (("no_orders", "now"), ("no_orders_random", "now"), ("no_orders", "no_orders_random")):
        for who in WHO:
            for p in SPANS:
                for least in (None, *LEAST):
                    some = [n for n, v in own.items() if least in (None, v["least"])]
                    row = m.loc[(way, base, who, p)] if least is None else fl.loc[(way, base, who, p, least)]
                    for k, col in enumerate(("cagr", "mdd", "entries")):
                        check(f"差距 {way}-{base} {who} {p} {'全部' if least is None else least} {col}", float(row[col]), middle(minus(who, way, base, p, k, some)))
                    check(f"差距 {way}-{base} {who} {p} {'全部' if least is None else least} 變好的組", float(row.better), share(minus(who, way, base, p, 0, some), lambda v: v > 1e-10))
    one = res[res.way == "no_orders"].drop_duplicates(["who", "n"])
    for (who, least), row in tc.iterrows():
        v = one[(one.who == who) & one.n.map(lambda n: least in (-1, own[int(n)]["least"]))]
        check(f"剔除比例 {who} {least}", float(row.left), float((100 * v["out"] / v.wanted).mean()))
    signs = np.array(list(itertools.product((1, -1), repeat=8)), np.int8)
    for who in ("Q", "E2"):
        change = np.array([by_year[who, "no_orders"][k] - by_year[who, "now"][k] for k in range(2019, 2027)])
        low = lambda w, base, k=0: min(middle(minus(w, "no_orders", base, p, k)) for p in PERIODS)
        for gate, v, ok in (("大多數數字都賺更多", share(minus(who, "no_orders", "now", FULL, 0), lambda q: q > 1e-10), lambda q: q >= 75), ("兩個時期都沒有少賺", low(who, "now"), lambda q: q >= -1e-10), ("回檔沒有變深", low(who, "now", 1), lambda q: q >= -1 - 1e-10),
                            ("不是碰巧", 100 * float(np.mean(signs @ change >= change.sum() - 1e-10)), lambda q: q < 5), ("換一群股票也有用", low("others", "now"), lambda q: q > 1e-10), ("贏過隨便挑", low(who, "no_orders_random"), lambda q: q > 1e-10)):
            check(f"{who} {gate} 數值", float(g.loc[(who, gate), "value"]), float(v))
            check(f"{who} {gate} 判定", str(bool(g.loc[(who, gate), "passed"])), str(bool(ok(v))))
    s = r("same_as_before")
    check("和前輪存檔核對的列數", len(s), 3)
    check("和前輪存檔的最大差異", 0., float(s.gap.max()))
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    return out


if __name__ == "__main__":
    a = run(int(sys.argv[1]) if len(sys.argv) > 1 else 2)
    print(a[~a.same].to_string(), f"\n{int(a.same.sum())} of {len(a)} the same")
