"""Independent check of round 121: sampled accounts are kept one by one with plain Python numbers and a separate purse of 0050, the two comparisons are solved another way,
and yearly growth, gates and every table are worked out again without importing the programs of rounds 52, 53, 57 and 60 to 70.
Run:  python -X utf8 -W ignore research_lin_round121_audit.py [workers]"""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
import itertools
import os
import sys

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

import research_lin_neck_data as source
from research_lin_round52_audit import SPANS as DATES
from research_lin_round60_audit import FULL, KEYS, PERIODS, middle, seen, share, trade
from research_lin_round61_audit import company
from research_lin_round62_audit import dealt

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round121", HERE / ".local"
WHO, RULES, SPANS = ("Q", "E2", "others"), ("always", "rules"), (*PERIODS, FULL)
COLS, EVERY = ("cagr", "mdd", "entries", "stock", "fund"), 100
FEE, SLIP, TAX = .001425, .001, .001


@lru_cache(maxsize=1)
def etf():
    """Raw prices of 0050 times their factor: {day: (open, close)}."""
    e = pd.read_csv(source.CSV_ROOT / "0050" / "0050_adj.csv", parse_dates=["date"])
    return {d: (o * f, c * f) for d, o, c, f in zip(e.date, e.open, e.close, e.cumfactor)}


def evenings(m, way):
    """After which evenings idle money belongs in 0050."""
    out, on = [], False
    for up, down in zip(m.above, m.weak):
        if up:
            on = True
        elif down:
            on = False
        out.append(way == "always" or way == "rules" and on)
    return out


def purse(m, x, way, n=200):
    """n accounts, one after the other: equity, purchases, and the money in stocks and in 0050 on every day."""
    T, slots, price, on = len(m.days), x["slots"], etf(), evenings(m, way)
    todo, paths = {}, {}
    for k, i in enumerate(m.t):
        j = np.flatnonzero(m.ok[k]) if m.above[i] else ()
        if len(j):
            u = np.random.default_rng([62, 2, m.days[i].toordinal()]).random((n, len(m.ids)))[:, j].T + 2 * m.layer[k, j][:, None]
            todo[int(i) + 1] = j, np.argsort(-u, axis=0)
    quotes, last = [], None
    for d in m.days:
        o, c = price.get(d, (last, last))
        quotes.append((o, c, d in price))
        last = c if c is not None else last
    money, counts, stocks, funds = np.ones((n, T)), np.zeros((n, T), int), np.zeros((n, T)), np.zeros((n, T))
    for a in range(n):
        cash, units, held, coming, worth = 1., 0., {}, 0., 1.              # held: stock -> [money put in, day bought, values, sold in the end]
        for d in range(m.t0, T):
            o, c, open_today = quotes[d]
            cash, coming = cash + coming, 0.
            if d in todo:
                j, order = todo[d]
                for v in j[order[:, a]]:
                    v = int(v)
                    if v in held:
                        continue
                    can = cash + (units * o * (1 - FEE - SLIP - TAX) if open_today else 0.)
                    if len(held) >= slots or can < worth / slots * .5:
                        break
                    if (d, v) not in paths:
                        paths[d, v] = trade(m, d - 1, v, x["stop"], x["trail"])
                    put = min(worth / slots, can)
                    if put > cash:
                        units = max(units - (put - cash) / (1 - FEE - SLIP - TAX) / o, 0.)
                        cash = 0.
                    else:
                        cash -= put
                    held[v] = [put, d, *paths[d, v][:2]]
                    counts[a, d] += 1
            if open_today:
                if on[d - 1]:
                    units, cash = units + cash / (1 + FEE + SLIP) / o, 0.
                else:
                    units, cash = 0., cash + units * o * (1 - FEE - SLIP - TAX)
            inside = 0.
            for v, (put, start, value, sold) in list(held.items()):
                if d - start == len(value) - 1 and sold:
                    coming += put * value[-1]
                    del held[v]
                else:
                    inside += put * value[d - start]
            fund = units * c * (1 - FEE - SLIP - TAX)
            worth = cash + coming + inside + fund
            money[a, d], stocks[a, d], funds[a, d] = worth, inside / worth, fund / worth
    return money, counts, stocks, funds, np.array([q[1] for q in quotes])


def deepest(v):
    return float((v / np.maximum.accumulate(v) - 1).min())


def scaled(path, depth):
    """Part of the money with which this account falls as deep as `depth`, found by the secant rule, and its last value."""
    r = path[1:] / path[:-1] - 1
    of = lambda s: np.concatenate([[1.], np.cumprod(1 + s * r)])
    if deepest(path) >= depth:
        return 1., of(1.)
    a, b = 0., 1.
    for _ in range(60):
        s = a + (b - a) * .5
        a, b = (s, b) if deepest(of(s)) >= depth else (a, s)
    return a, of(a)


def account(case):
    who, key, n, x = case
    m = seen(company(who, key), x, who == "E2", x["day"])
    got = {way: purse(m, x, way) for way in ("now", *RULES)}
    out, growth, base = {}, {}, got["now"]
    for name, s, z in DATES[key]:
        on = np.flatnonzero((m.days >= s) & (m.days < z))
        a, b = on[0] - 1, on[-1] + 1
        years = (m.days[b - 1] - m.days[a]).days / 365.25
        rate = lambda v: 100 * (v[-1] ** (1 / years) - 1)
        for way, (money, counts, stocks, funds, close) in got.items():
            rows = {way: [], f"{way}_even": [], f"{way}_mix": []}
            for k in range(len(money)):
                path, today = money[k, a:b] / money[k, a], base[0][k, a:b] / base[0][k, a]
                put, idle, old = stocks[k, on].mean(), funds[k, on].mean(), base[2][k, on].mean()
                rows[way].append((rate(path), 100 * deepest(path), counts[k, on].sum(), 100 * put, 100 * idle))
                if way != "now":
                    part, thin = scaled(path, deepest(today))
                    rows[f"{way}_even"].append((rate(thin), 100 * deepest(thin), counts[k, on].sum(), 100 * part * put, 100 * part * idle))
                    f = min(max((put + idle - old) / (1 - old), 0.), 1.)
                    e = close[a:b]
                    mix = np.concatenate([[1.], np.cumprod(1 + (1 - f) * (today[1:] / today[:-1] - 1) + f * (e[1:] / e[:-1] - 1))])
                    rows[f"{way}_mix"].append((rate(mix), 100 * deepest(mix), base[1][k, on].sum(), 100 * (1 - f) * old, 100 * f))
            out |= {(w, name): np.median(np.array(v), axis=0) for w, v in rows.items() if v}
    quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
    ends = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])]
    for way in got:
        growth[way] = pd.Series(np.diff(np.log(got[way][0][:, [m.t0 - 1, *ends]]).mean(axis=0)), index=quarter[ends])
    span = range(m.t0, len(m.days))
    state = ["above" if m.above[d - 1] else "bear" if m.weak[d - 1] else "between" for d in span]
    idle = {s: [100 - 100 * base[2][:, d].mean() for d, v in zip(span, state) if v == s] for s in ("above", "between", "bear")}
    on = evenings(m, "rules")
    return (who, key, n), out, growth, idle, sum(on[d] != on[d - 1] for d in span)


def run(workers=2):
    rows = []

    def check(what, theirs, mine, close=1e-6):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name, folder=OUT: pd.read_csv(folder / f"{name}.csv", encoding="utf-8-sig")
    own = dealt()
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(account, [(who, k, n, own[n]) for k in KEYS[::-1] for who in WHO for n in list(own)[::EVERY]], chunksize=1))
    res = r("results")
    check("帳戶結果表列數", len(res), 500 * 3 * 7 * 4)
    at, idle_table = res.set_index(["who", "way", "n", "segment"]).sort_index(), r("idle").set_index(["who", "account", "n", "state"]).sort_index()
    grown = {who: pd.read_pickle(LOCAL / "lin_round121" / f"quarters_{who}.pkl") for who in WHO}
    for (who, key, n), spans, growth, idle, moves in done:
        tag = f"{who} 第 {n} 組"
        for (way, p), v in spans.items():
            check(f"{tag} {way} {p} 五個數字最大差異", 0., float(np.abs(at.loc[(who, way, n, p), list(COLS)].to_numpy(float) - v).max()), 1e-5 if way == "now" else .005)   # the stored prices of 0050 are rounded, these are not
        for way, q in growth.items():
            check(f"{tag} {way} {key} 每季成長最大差異", 0., float(np.abs(grown[who][way, n].loc[q.index] - q).max()), 1e-7 if way == "now" else 1e-4)
        for s, v in idle.items():
            row = idle_table.loc[(who, key, n, s)]
            check(f"{tag} {key} {s} 天數", float(row.days), float(len(v)))
            check(f"{tag} {key} {s} 閒錢比例", float(row.idle), float(np.mean(v)), 1e-4)
            check(f"{tag} {key} {s} 占全部閒錢", float(row.of_all), 100 * float(sum(v) / sum(sum(k) for k in idle.values())), 1e-4)
        check(f"{tag} {key} 0050 進出次數", float(at.loc[(who, "rules", n, key), "switches"]), float(moves))

    # tables
    acc = {(v.who, v.way, int(v.n), v.segment): (v.cagr, v.mdd, v.entries, v.stock, v.fund) for v in res.itertuples()}
    minus = lambda who, way, base, p, k: [acc[who, way, n, p][k] - acc[who, base, n, p][k] for n in own]
    bench = pd.read_csv(HERE / "research" / "lin_round52" / "etf.csv", encoding="utf-8-sig").set_index("segment")
    prices = etf()
    for key in KEYS:
        for name, s, z in DATES[key]:
            days = sorted(d for d in prices if d < pd.Timestamp(z))
            on = [d for d in days if d >= pd.Timestamp(s)]
            path = np.array([prices[d][1] for d in [days[days.index(on[0]) - 1], *on]])
            years = (on[-1] - days[days.index(on[0]) - 1]).days / 365.25
            if on[-1] <= pd.Timestamp("2026-12-18"):
                check(f"0050 {name} 年化", float(bench.etf[name]), 100 * ((path[-1] / path[0]) ** (1 / years) - 1), .01)
                check(f"0050 {name} 最大回檔", float(bench.etf_mdd[name]), 100 * deepest(path), .01)
    y, by_year = r("years").set_index(["who", "year"]), {}
    for who in WHO:
        for way in ("now", *RULES):
            got = {}
            for q in grown[who].index:
                got[int(q[:4])] = got.get(int(q[:4]), 0.) + 100 * float(np.mean(grown[who][way].loc[q].to_numpy()))
            by_year[who, way] = got
            check(f"{who} {way} 每年成長最大差異", 0., max(abs(float(y.loc[(who, k), way]) - v) for k, v in got.items()))
    g, m, l = r("gates").set_index(["rule", "who", "gate"]), r("against").set_index(["way", "base", "who", "segment"]), r("levels").set_index(["who", "way", "segment"])
    for what, table, many in (("七項標準", g, 28), ("差距", m, 72), ("中間值", l, 84)):
        check(f"{what}表列數", len(table), many)
    for way, base in [v for u in RULES for v in ((u, "now"), (f"{u}_even", "now"), (u, f"{u}_mix"))]:
        for who in WHO:
            for p in SPANS:
                for k, col in enumerate(COLS[:3]):
                    check(f"差距 {way}-{base} {who} {p} {col}", float(m.loc[(way, base, who, p), col]), middle(minus(who, way, base, p, k)))
                check(f"差距 {way}-{base} {who} {p} 變好的組", float(m.loc[(way, base, who, p), "better"]), share(minus(who, way, base, p, 0), lambda v: v > 1e-10))
    for (who, way, p), row in l.iterrows():
        v = [acc[who, way, n, p] for n in own]
        for k, col in enumerate(COLS):
            check(f"中間值 {who} {way} {p} {col}", float(row[col]), middle([q[k] for q in v]))
        check(f"贏過 0050 {who} {way} {p}", float(row.ahead), share([q[0] for q in v], lambda q: q > bench.etf[p]))
        check(f"回檔比 0050 淺 {who} {way} {p}", float(row.shallower), share([q[1] for q in v], lambda q: q > bench.etf_mdd[p]))
    signs = np.array(list(itertools.product((1, -1), repeat=15)), np.int8)
    for rule in RULES:
        for who in ("Q", "E2"):
            change = np.array([by_year[who, rule][k] - by_year[who, "now"][k] for k in sorted(by_year[who, "now"])])
            low = lambda w, way, base, spans: min(middle(minus(w, way, base, p, 0)) for p in spans)
            two = ("2012-16", FULL)
            for gate, v, passed in (("大多數數字都賺更多", share(minus(who, rule, "now", FULL, 0), lambda q: q > 1e-10), lambda q: q >= 75), ("三個時期都沒有少賺", low(who, rule, "now", PERIODS), lambda q: q >= -1e-10),
                                    ("回檔沒有比 0050 深", min(middle([acc[who, rule, n, p][1] for n in own]) - bench.etf_mdd[p] for p in PERIODS), lambda q: q >= -1e-10), ("不是碰巧", 100 * float(np.mean(signs @ change >= change.sum() - 1e-10)), lambda q: q < 5),
                                    ("換一群股票也有用", low("others", rule, "now", two), lambda q: q > 1e-10), ("跌得一樣深也比較好", low(who, f"{rule}_even", "now", two), lambda q: q > 1e-10), ("贏過簡單混搭", low(who, rule, f"{rule}_mix", two), lambda q: q > 1e-10)):
                check(f"{rule} {who} {gate} 數值", float(g.loc[(rule, who, gate), "value"]), float(v))
                check(f"{rule} {who} {gate} 判定", str(bool(g.loc[(rule, who, gate), "passed"])), str(bool(passed(v))))
    s = r("same_as_before")
    check("和前輪存檔核對的筆數", float(s.runs.sum()), 6000.)
    check("和前輪存檔的最大差異", 0., float(s[["cagr", "mdd", "entries"]].max().max()))
    s = r("sane")
    check("0050 價格不變時的最大差異", 0., float(s.still.max()), 1e-9)
    check("只放 0050 時的最大差異", 0., float(s.only_fund.max()), 1e-9)
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    return out


if __name__ == "__main__":
    a = run(int(sys.argv[1]) if len(sys.argv) > 1 else 2)
    print(a[~a.same].head(60).to_string(), f"\n{int(a.same.sum())} of {len(a)} the same")
