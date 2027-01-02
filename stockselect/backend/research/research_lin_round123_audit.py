"""Independent check of round 123: the announcements are read again, custody and the three evenings are marked with plain loops, every stock-evening and every regression is worked out again from raw prices
with explicit dummy columns, sampled accounts of all five ways are kept one by one, and gates and tables are worked out again without importing the main program or the programs of rounds 52 to 70.
Run:  python -X utf8 -W ignore research_lin_round123_audit.py [workers]"""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
import datetime
import itertools
import json
import os
import re
import sys

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

from research_lin_round51_audit import critical
from research_lin_round52_audit import SPANS as DATES
from research_lin_round60_audit import FULL, KEYS, PERIODS, middle, seen, share
from research_lin_round61_audit import company
from research_lin_round62_audit import dealt
from research_lin_round63_audit import build_cells, prices_of
from research_lin_round121_audit import deepest, purse

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round123", HERE / ".local" / "lin_round123"
GROUPS, WHO, SPANS = ("electronics", "others"), ("Q", "E2", "others"), (*PERIODS, FULL)
CLAIMS, RULES, AFTER = ("released", "touched", "locked"), ("skip", "again"), (1, 5, 20, 40)
WAYS, FEW, EVERY = ("now", "skip", "skip_random", "again", "again_random"), 10, 100
CUTS = dict(today=(-7, -4, -2, 0, 2, 4, 7, 9.5), times=(.5, 1, 1.5, 2, 3, 5, 8), week=(-10, -5, 0, 5, 10, 20, 30), month=(-10, 0, 10, 20, 40, 60, 100), times5=(.5, 1, 1.5, 2, 3))


# ---------- custody ----------

@lru_cache(maxsize=1)
def locked_dates():
    """Per stock the calendar days inside an announced spell of at most 30 days, straight from the downloaded files."""
    out = {}
    for file in sorted([*LOCAL.glob("twse_*.json"), *LOCAL.glob("tpex_*.json")]):
        d = json.loads(file.read_text(encoding="utf8"))
        for r in (d if "data" in d else d["tables"][0])["data"] or []:
            stock = str(r[2]).strip()
            span = next((s for v in r[3:8] if len(s := re.findall(r"(\d{2,3})/(\d{2})/(\d{2})", str(v))) == 2 and len(str(v)) < 25), None)
            if len(stock) == 4 and stock.isdigit() and stock[0] != "0" and span:
                a, b = (datetime.date(int(y) + 1911, int(m), int(k)) for y, m, k in span)
                if 0 <= (b - a).days <= 30:
                    out.setdefault(stock, set()).update(a + datetime.timedelta(k) for k in range((b - a).days + 1))
    return out


def inside_of(days, ids):
    out, at = np.zeros((len(days), len(ids)), bool), locked_dates()
    dates = [d.date() for d in days]
    for j, s in enumerate(ids):
        mine = at.get(str(s))
        if mine:
            out[:, j] = [d in mine for d in dates]
    return out


def evenings(inside, low, close):
    """The three evenings of every spell, stock by stock."""
    out = {c: np.zeros(inside.shape, bool) for c in CLAIMS}
    for j in np.flatnonzero(inside.any(axis=0)):
        met = False
        for d in range(len(inside)):
            now, later = inside[d, j], d + 1 < len(inside) and inside[d + 1, j]
            if now and not (d and inside[d - 1, j]):
                met = False
            if now and d >= 4:
                line = sum(close[d - 4:d + 1, j]) / 5
                if not met and low[d, j] <= line * (1 + 1e-12) and close[d, j] >= line * (1 - 1e-12):
                    out["touched"][d, j] = met = True
            if now and not later and d + 1 < len(inside):
                out["released"][d, j] = True
            if later and not now:
                out["locked"][d, j] = True
    return out


# ---------- first part ----------

def yearly_gaps(case):
    who, key = case
    p = prices_of(who, key)
    x = build_cells(p, pd.DataFrame(index=p.days))
    last = pd.DataFrame(p.c).ffill().to_numpy()
    e = evenings(inside_of(p.days, p.ids), p.l, last)
    t = p.t0 + x.k.to_numpy()
    for c in CLAIMS:
        x[c] = e[c][t, x.j]
    x["year"] = [int(v[:4]) for v in x.quarter]
    rows, dummy = [], lambda v: (v[:, None] == np.unique(v)).astype(float)
    for h in AFTER:
        for quarter, g in x[x[f"after_{h}"].notna()].groupby("year"):
            some = [c for c in CLAIMS if g[c].sum() >= FEW]
            if not some:
                continue
            cut = {n: np.digitize(g[n].to_numpy(float), v) for n, v in CUTS.items()}
            s, w = g["size"].to_numpy(float) - g["size"].mean(), g.swing.to_numpy(float) - g.swing.mean()
            z = np.hstack([dummy(g.k.to_numpy()), dummy(cut["today"] * 100 + cut["times"]), dummy(cut["week"]), dummy(cut["month"]), dummy(cut["times5"]), np.column_stack([s, s * s, w, w * w])])
            y, inv = g[f"after_{h}"].to_numpy(float), np.linalg.pinv(z.T @ z)
            left = y - z @ (inv @ (z.T @ y))
            for c in some:
                f = g[c].to_numpy(float)
                zf = z.T @ f
                rows.append((who, c, h, quarter, int(f.sum()), len(g), float(f @ left / (f.sum() - zf @ (inv @ zf))), float(y[f > 0].mean())))
    return rows


# ---------- second part ----------

def picked(on, many, days, *seed):
    out = np.zeros(on.shape, bool)
    for d in range(len(on)):
        if many[d]:
            u = np.random.default_rng([123, *seed, days[d].toordinal()]).random(on.shape[1])
            for j in [j for j in np.argsort(u, kind="stable") if on[d, j]][:int(many[d])]:
                out[d, j] = True
    return out


def rest_of(a, x, official):
    """Everything today's rules ask for except the breakout itself."""
    on = np.array([a["days"][i].weekday() == x["day"] for i in a["t"]])
    f = lambda name: a[name][on]
    ok = f("base") & f(f"amount_{x['amount']}") & f(f"line_known_{x['line']}") & f(f"weeks_known_{x['weeks']}") & f(f"growth_{x['growth']}")
    return ok & (a["core"][None] if official else f("score") >= x["traits"])


def account(case):
    who, key, n, x = case
    a = company(who, key)
    m, inside = seen(a, x, who == "E2", x["day"]), inside_of(a["days"], a["ids"])
    T, days = len(m.days), [m.days[i] for i in m.t]
    up = np.array([bool(m.above[i]) for i in m.t])[:, None]
    want, rest = m.ok & up, rest_of(a, x, who == "E2") & up & ~m.ok
    later = np.array([inside[i + 1] if i + 1 < T else np.zeros(inside.shape[1], bool) for i in m.t])
    fresh = np.zeros(want.shape, bool)
    for k, i in enumerate(m.t):
        for back in range(5):                                                     # released on day i - back: in custody then, and free on every day since
            if i - back >= 0:
                fresh[k] |= inside[i - back] & ~np.any(inside[i - back + 1:i + 2], axis=0)
    lock, more = want & later, rest & fresh
    masks = dict(now=want, skip=want & ~lock, skip_random=want & ~picked(want, lock.sum(axis=1), days, 3, n), again=want | more, again_random=want | picked(rest & ~fresh, more.sum(axis=1), days, 4, n))
    out, growth = {}, {}
    quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
    ends = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])]
    for way, ok in masks.items():
        money, counts, *_ = purse(SimpleNamespace(**vars(m) | dict(ok=ok)), x, "now")
        for name, s, z in DATES[key]:
            on = np.flatnonzero((m.days >= s) & (m.days < z))
            lo, hi = on[0] - 1, on[-1] + 1
            years = (m.days[hi - 1] - m.days[lo]).days / 365.25
            out[way, name] = (middle([100 * ((v[hi - 1] / v[lo]) ** (1 / years) - 1) for v in money]), 100 * middle([deepest(v[lo:hi] / v[lo]) for v in money]), middle(counts[:, on].sum(axis=1).tolist()))
        growth[way] = pd.Series(np.diff(np.log(money[:, [m.t0 - 1, *ends]]).mean(axis=0)), index=quarter[ends])
    return (who, key, n), out, growth, dict(wanted=int(want.sum()), locked=int(lock.sum()), more=int(more.sum()))


def run(workers=4):
    rows = []

    def check(what, theirs, mine, close=1e-5):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name: pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig")
    own = dealt()
    with ProcessPoolExecutor(workers) as pool:
        first = pool.map(yearly_gaps, [(w, k) for w in GROUPS for k in KEYS[::-1]], chunksize=1)
        second = pool.map(account, [(w, k, n, own[n]) for k in KEYS[::-1] for w in WHO for n in list(own)[::EVERY]], chunksize=1)
        cells, books = [v for part in first for v in part], list(second)
    # first part
    q = {(v.who, v.name, int(v.after), int(v.year)): v for v in r("yearly_gaps").itertuples(index=False)}
    check("第一部分年數", len(q), len(cells))
    for who, c, h, quarter, events, stocks, value, mean in cells:
        v = q.get((who, c, h, quarter))
        if v is None:
            check(f"{who} {c} {h} {quarter} 少了一年", 0, 1)
            continue
        check(f"{who} {c} {h} {quarter} 發生次數", int(v.events), events)
        check(f"{who} {c} {h} {quarter} 股票數", int(v.stocks), stocks)
        check(f"{who} {c} {h} {quarter} 差距", v.value, value, 1e-4)
        check(f"{who} {c} {h} {quarter} 平均", v.mean, mean, 1e-4)
    span = lambda year: "2012-16" if year < 2017 else "2017-23" if year < 2024 else "2024-26"
    ranges = {}
    for v in r("comparisons").itertuples(index=False):
        mine = [x[6] for x in cells if (x[0], x[1], x[2]) == (v.who, v[1], v.after) and v.period in ("全部", span(x[3]))]
        mean = sum(mine) / len(mine)
        check(f"{v.who} {v[1]} {v.after} {v.period} 平均差距", v.value, mean, 1e-4)
        if len(mine) > 1:
            half = critical(len(mine) - 1, .01) * float(np.std(mine, ddof=1)) / len(mine) ** .5
            check(f"{v.who} {v[1]} {v.after} {v.period} 下限", v.low, mean - half, .005)
            check(f"{v.who} {v[1]} {v.after} {v.period} 上限", v.high, mean + half, .005)
            ranges[v.who, v[1], v.after, v.period] = mean - half, mean + half
    word = {(1, 1): "說對了", (-1, -1): "說反了", (1, 0): "只在電子股對", (0, 1): "只在非電子股對"}
    for v in r("judged").itertuples(index=False):
        side = [1 if ranges[w, v.claim, 20, "全部"][0] > 0 else -1 if ranges[w, v.claim, 20, "全部"][1] < 0 else 0 for w in GROUPS]
        check(f"{v.claim} 判定", str(v.answer), word.get(tuple(side), "看不出來"))
    # second part
    d = r("results")
    acc = {(v.who, v.way, int(v.n), v.segment): (v.cagr, v.mdd, v.entries) for v in d.itertuples()}
    many = d.drop_duplicates(["who", "n", "account"]).set_index(["who", "account", "n"])
    grown = {w: pd.read_pickle(LOCAL / f"quarters_{w}.pkl") for w in WHO}
    check("帳戶結果表列數", len(d), 500 * 3 * 5 * 4)
    for (who, key, n), out, growth, count in books:
        for (way, p), v in out.items():
            check(f"{who} 第 {n} 組 {way} {p} 三個數字最大差異", 0., max(abs(a - b) for a, b in zip(acc[who, way, n, p], v)))
        for way, v in growth.items():
            check(f"{who} 第 {n} 組 {way} {key} 每季成長最大差異", 0., float(np.abs(grown[who][way, n].loc[v.index] - v).max()), 1e-6)
        for k, v in count.items():
            check(f"{who} 第 {n} 組 {key} {k}", int(many.loc[(who, key, n), k]), v)
    minus = lambda who, way, base, p, k: [acc[who, way, n, p][k] - acc[who, base, n, p][k] for n in own]
    for v in r("against").itertuples():
        for k, what in enumerate(("cagr", "mdd", "entries")):
            check(f"差距 {v.way}-{v.base} {v.who} {v.segment} {what}", getattr(v, what), middle(minus(v.who, v.way, v.base, v.segment, k)))
        check(f"差距 {v.way}-{v.base} {v.who} {v.segment} 變好的組", v.better, share(minus(v.who, v.way, v.base, v.segment, 0), lambda q: q > 1e-10))
    y, by_year = r("years").set_index(["who", "year"]), {}
    for who in WHO:
        for way in WAYS:
            got = {}
            for q_ in grown[who].index:
                got[int(q_[:4])] = got.get(int(q_[:4]), 0.) + 100 * float(np.mean(grown[who][way].loc[q_].to_numpy()))
            by_year[who, way] = got
            check(f"{who} {way} 每年成長最大差異", 0., max(abs(float(y.loc[(who, k), way]) - v) for k, v in got.items()))
    signs, g = np.array(list(itertools.product((1, -1), repeat=15)), np.int8), r("gates").set_index(["rule", "who", "gate"])
    check("標準列數", len(g), 24)
    for rule in RULES:
        for who in ("Q", "E2"):
            change = np.array([by_year[who, rule][k] - by_year[who, "now"][k] for k in sorted(by_year[who, "now"])])
            low = lambda w, base, spans, k=0: min(middle(minus(w, rule, base, p, k)) for p in spans)
            for gate, v, passed in (("大多數數字都賺更多", share(minus(who, rule, "now", FULL, 0), lambda q: q > 1e-10), lambda q: q >= 75), ("三個時期都沒有少賺", low(who, "now", PERIODS), lambda q: q >= -1e-10),
                                    ("回檔沒有變深", low(who, "now", PERIODS, 1), lambda q: q >= -1 - 1e-10), ("不是碰巧", 100 * float(np.mean(signs @ change >= change.sum() - 1e-10)), lambda q: q < 5),
                                    ("換一群股票也有用", low("others", "now", ("2012-16", FULL)), lambda q: q > 1e-10), ("贏過隨便挑", low(who, f"{rule}_random", ("2012-16", FULL)), lambda q: q > 1e-10)):
                check(f"{rule} {who} {gate} 數值", float(g.loc[(rule, who, gate), "value"]), float(v))
                check(f"{rule} {who} {gate} 判定", str(bool(g.loc[(rule, who, gate), "passed"])), str(bool(passed(v))))
    s = r("same_as_before")
    check("和前輪存檔核對的筆數", float(s.runs.sum()), 6000.)
    check("和前輪存檔的最大差異", 0., float(s[["cagr", "mdd", "entries"]].max().max()))
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    return out


if __name__ == "__main__":
    a = run(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
    print(a[~a.same].head(60).to_string(), f"\n{int(a.same.sum())} of {len(a)} the same")
