"""Independent check of round 63: the 500 settings and surge thresholds are dealt again, raw margin balances are read from the saved database and FinMind tables,
every cell of every evening and all 33 quarter-by-quarter regressions are solved again from raw prices with explicit dummy columns, and sampled accounts for all five ways,
yearly growth, all 24 gates and every summary table are worked out again with plain loops, without importing the programs of rounds 52, 57, 60, 61, 62 and 63.
Run:  python -X utf8 -W ignore research_lin_round63_audit.py [workers]"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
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

from research_lin_round51_audit import critical
from research_lin_round52_audit import summary
from research_lin_round56_audit import bars
from research_lin_round57_audit import TECH, offices
from research_lin_round60_audit import FULL, KEYS, PERIODS, middle, seen, share
from research_lin_round61_audit import company
from research_lin_round62_audit import dealt

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round63", HERE / ".local"
GROUPS, WHO = ("electronics", "others"), ("Q", "E2", "others")
WAYS = ("now", "skip", "skip_random", "sell", "sell_random")
RULES, SPANS = ("skip", "sell"), (*PERIODS, FULL)
AFTER, SKIPS, SELLS = (1, 5, 20, 40), (7, 10, 15), (10, 15, 20)
LEAST, FEW, RECENT, EVERY = 500, 10, 120, 50
BINS = dict(today=(-7, -4, -2, 0, 2, 4, 7, 9.5), times=(.5, 1, 1.5, 2, 3, 5, 8), week=(-10, -5, 0, 5, 10, 20),
            month=(-10, 0, 10, 20, 40), times5=(.5, 1, 1.5, 2, 3), gap=(.5, 1, 2, 3, 5, 7))
CLAIMS = dict(killed=("surged", 10, "day", -1), fly=("washed", 10, "after_20", 1),
              switch=("sour", 15, "after_20", -1), shaky=("surged", 10, "shake", 1))
SAMPLE = dict(killed="opened high", switch="not up")
OTHER = dict(surged=(7, 15, 20), washed=(7, 15, 20), sour=(10, 20, 30))
NAMED = (("1802", "2026-12-11"), ("1802", "2026-12-14"), ("2454", "2026-11-23"),
         ("1815", "2026-11-02"), ("2303", "2026-11-24"), ("3105", "2026-11-02"))


# ---------- settings and margin balances ----------

def sets():
    """The 500 settings of round 62, with skip and sell thresholds dealt by seed [63, 2]."""
    base = dealt()
    rng = np.random.default_rng([63, 2])
    skips = [SKIPS[k % 3] for k in rng.permutation(500)]
    sells = [SELLS[k % 3] for k in rng.permutation(500)]
    return {n: x | dict(skip=a, sell=b) for (n, x), a, b in zip(base.items(), skips, sells)}


@lru_cache(maxsize=1)
def balances():
    parts = [pd.read_pickle(LOCAL / "lin_round63" / f"{name}.pkl") for name in ("database", "delisted")]
    return pd.concat(parts, ignore_index=True).pivot(index="day", columns="stock", values="balance")


def prices_of(who, key):
    """Adjusted daily bars and membership of electronics or non-electronics, directly from the local price archives."""
    d = pd.read_pickle(LOCAL / "lin_round43" / f"{key}.pkl")
    if who == "electronics":
        ids = [str(s) for s in d["ids"]]
        x = {f: d["data"][f].to_numpy(float) * (d["level"] if f in "ohlc" else 1.) for f in ("o", "h", "l", "c", "amt", "vol")}
        return SimpleNamespace(days=d["days"], ids=ids, t0=int(d["t0"]), then=np.asarray(d["then"], bool), names=list(d["names"]), **x)
    x, office = bars(key, "others"), offices()
    outside = {k: v for k, v in office.items() if v[0] not in TECH}
    named = {s for s, _ in outside}
    at = [n for n, s in enumerate(x.ids) if s in named]
    ids = [x.ids[n] for n in at]
    month = [day.year * 12 + day.month - 1 - (1 if day.day > 15 else 2) for day in x.days]
    then = np.array([[outside.get((s, m), ("",))[0] != "" for s in ids] for m in month], bool)
    archive = pd.read_pickle(LOCAL / "lin_round43" / "archive.pkl").sort_values("month").groupby("stock").name.last()
    names = [str(archive.get(s, "")) for s in ids]
    return SimpleNamespace(days=x.days, ids=ids, t0=int(x.t0), then=then, names=names,
                           **{f: getattr(x, f)[:, at] for f in ("o", "h", "l", "c", "amt", "vol")})


# ---------- part one: cells and explicit dummy regressions ----------

def all_jobs():
    out = [(c, kind, p, SAMPLE.get(c, "all"), what, True) for c, (kind, p, what, _) in CLAIMS.items()]
    out += [(c, kind, q, SAMPLE.get(c, "all"), what, False) for c, (kind, _, what, _) in CLAIMS.items() for q in OTHER[kind]]
    out += [("chance", "surged", p, "opened high", "below", False) for p in (10, *OTHER["surged"])]
    out += [("opening", "surged", 10, "all", "gap", False)]
    out += [("path", kind, p, "not up" if kind == "sour" else "all", f"after_{h}", False)
            for kind, p in (("surged", 10), ("washed", 10), ("sour", 15)) for h in AFTER]
    return out


def build_cells(p, w):
    """Every stock-evening in the pool, worked out with explicit arrays and plain loops for forward sales."""
    T, J = len(p.days), len(p.ids)
    bal = w.reindex(index=p.days, columns=p.ids).to_numpy(float)
    last = p.c.copy()
    for t in range(1, T):
        last[t] = np.where(np.isnan(last[t]), last[t - 1], last[t])
    with np.errstate(invalid="ignore", divide="ignore"):
        trades = (p.o > 0) & (p.amt > 0) & (p.vol > 0)
        sell = trades.copy()
        sell[0] &= p.h[0] > p.l[0]
        sell[1:] &= ~((p.h[1:] == p.l[1:]) & ((p.c[1:] <= last[:-1] * .905) | np.isnan(last[:-1])))
        today = np.vstack([np.full((1, J), np.nan), 100 * (last[1:] / last[:-1] - 1)])
    amt0 = np.nan_to_num(p.amt, nan=0.)
    next_sale = np.full((T, J), T, int)
    for t in range(T - 1, -1, -1):
        next_sale[t] = np.where(sell[t], t, next_sale[t + 1] if t + 1 < T else T)
    rows = []
    for k, i in enumerate(range(p.t0, T - 1)):
        qtr = f"{p.days[i].year}Q{(p.days[i].month - 1) // 3 + 1}"
        window = p.amt[i - 19:i + 1]
        usual = amt0[i - 20:i].mean(axis=0)
        earlier = amt0[i - 24:i - 4].mean(axis=0)
        recent5 = amt0[i - 4:i + 1].mean(axis=0)
        swings = np.abs(today[i - 20:i])
        n_swings = np.isfinite(swings).sum(axis=0)
        ok = (p.then[i] & np.isfinite(window).all(axis=0) & (window.mean(axis=0) >= 20e6)
              & np.isfinite(p.c[i]) & np.isfinite(p.o[i + 1]) & np.isfinite(today[i])
              & np.isfinite(last[i - 5]) & np.isfinite(last[i - 20])
              & (usual > 0) & (earlier > 0) & (n_swings >= 10))
        for j in np.flatnonzero(ok):
            day_ret = 100 * (p.c[i + 1, j] / p.o[i + 1, j] - 1) if np.isfinite(p.c[i + 1, j]) else math.nan
            shake = math.nan
            if i + 5 < T and np.isfinite(today[i + 1:i + 6, j]).all():
                shake = float(np.abs(today[i + 1:i + 6, j]).mean())
            after = {}
            for h in AFTER:
                if i + 1 + h < T:
                    s = next_sale[i + 1 + h, j]
                    after[f"after_{h}"] = 100 * ((last[-1, j] if s == T else p.o[s, j]) / p.o[i + 1, j] - 1)
                else:
                    after[f"after_{h}"] = math.nan
            rows.append(dict(
                k=k, j=int(j), quarter=qtr, now=bal[i, j], before=bal[i - 1, j], week_before=bal[i - 5, j],
                today=today[i, j], week=100 * (last[i, j] / last[i - 5, j] - 1), month=100 * (last[i, j] / last[i - 20, j] - 1),
                times=amt0[i, j] / usual[j], times5=recent5[j] / earlier[j], size=math.log(usual[j]),
                swing=float(np.nanmean(swings[:, j])), gap=100 * (p.o[i + 1, j] / last[i, j] - 1),
                day=day_ret, below=math.nan if math.isnan(day_ret) else 100. * (day_ret < 0), shake=shake, **after
            ))
    return pd.DataFrame(rows)


def design_matrix(g, gap):
    """Explicit one-hot dummy matrix for evenings, crossed today-change and volume, past returns/volumes, size and swing."""
    dummy = lambda v: (v[:, None] == np.unique(v)).astype(float)
    cut = lambda name: np.digitize(g[name].to_numpy(float), BINS[name])
    cols = [dummy(g.k.to_numpy()), dummy(cut("today") * 100 + cut("times")), dummy(cut("week")), dummy(cut("month")), dummy(cut("times5"))]
    s, sw = g["size"].to_numpy(float) - g["size"].mean(), g.swing.to_numpy(float) - g.swing.mean()
    cols.append(np.column_stack([s, s * s, sw, sw * sw]))
    if gap:
        cols.append(dummy(cut("gap")))
    return np.hstack(cols)


def quarter_study(case):
    """Solve every comparison on one group and span using explicit dummy matrices; check pinv against direct lstsq on sampled quarters."""
    who, key = case
    x = build_cells(prices_of(who, key), balances())
    jobs = pd.DataFrame(all_jobs(), columns=["name", "kind", "size", "sample", "what", "claim"])
    jobs["base"] = np.where(jobs.kind == "sour", "week", "day")
    rows, luck, direct_checks = [], [], []
    for (sample, what, base), sub in jobs.groupby(["sample", "what", "base"], sort=False):
        col_base = x.week_before if base == "week" else x.before
        ok = np.isfinite(x.now) & (col_base >= LEAST) & x[what].notna()
        if sample == "opened high":
            ok &= x.gap > 0
        elif sample == "not up":
            ok &= x.week <= 0
        d = x[ok]
        for q_idx, (quarter, g) in enumerate(d.groupby("quarter")):
            z = design_matrix(g, sample == "opened high")
            y = g[what].to_numpy(float)
            inv = np.linalg.pinv(z.T @ z)
            ry = y - z @ (inv @ (z.T @ y))
            now = g.now.to_numpy(float)
            b = (g.week_before if base == "week" else g.before).to_numpy(float)
            for j in sub.itertuples():
                flag = (100 * now <= (100 - j.size) * b) if j.kind == "washed" else (100 * now >= (100 + j.size) * b)
                events = int(flag.sum())
                if events < FEW:
                    continue
                f = flag.astype(float)
                zf = z.T @ f
                val = float((f @ ry) / (events - float(zf @ (inv @ zf))))
                if q_idx == 0 and j.claim:
                    lstsq_val = float(np.linalg.lstsq(np.column_stack([f, z]), y, rcond=None)[0][0])
                    direct_checks.append((f"{who} {quarter} {j.name} pinv 與 lstsq 直接解差異", 0., abs(val - lstsq_val)))
                rows.append(dict(who=who, name=j.name, kind=j.kind, size=j.size, what=what, quarter=quarter,
                                 events=events, stocks=len(g), value=val, mean=float(y[flag].mean())))
                if j.claim:
                    cell = np.digitize(g.today.to_numpy(float), BINS["today"]) * 10 + np.digitize(g.times.to_numpy(float), BINS["times"])
                    rng = np.random.default_rng([2063, GROUPS.index(who), list(CLAIMS).index(j.name), int(quarter[:4]), int(quarter[-1])])
                    many = 400
                    f_mat = np.zeros((len(g), many), float)
                    for c in np.unique(cell[flag]):
                        at = np.flatnonzero(cell == c)
                        cnt = int((flag & (cell == c)).sum())
                        picks = at[np.argpartition(rng.random((many, len(at))), cnt - 1, axis=1)[:, :cnt]]
                        f_mat[picks, np.arange(many)[:, None]] = 1.
                    zf_m = z.T @ f_mat
                    vals = (f_mat.T @ ry) / (events - (zf_m * (inv @ zf_m)).sum(axis=0))
                    luck.append((who, j.name, quarter, vals))
    return pd.DataFrame(rows), luck, direct_checks


# ---------- part two: plain-loop accounts with skip and alarm ----------

def margin_arrays(days, ids):
    bal = balances().reindex(index=days, columns=[str(s) for s in ids]).to_numpy(float)
    before = np.vstack([np.full((1, len(ids)), np.nan), bal[:-1]])
    week_before = np.vstack([np.full((5, len(ids)), np.nan), bal[:-5]])
    return bal, before, week_before


def pick_random(on, many, days, *seed):
    out = np.zeros(on.shape, bool)
    for d in np.flatnonzero(many):
        u = np.random.default_rng([63, *seed, days[d].toordinal()]).random(on.shape[1])
        out[d, np.argsort(np.where(on[d], u, 2.), kind="stable")[:int(many[d])]] = True
    return out


def trade_path(m, i, j, stop, trail, bell=None):
    T, paid, value, wanted = len(m.days), m.o[i + 1, j] * 1.001, [], False
    peak, floor = m.o[i + 1, j], paid * (1 - stop / 100)
    for d in range(i + 1, T):
        op, low, close, can = m.o[d, j], m.l[d, j], m.last[d, j], m.sell[d, j]
        wanted = wanted or (d > i + 1 and (bool(m.weak[d - 1]) or (bell is not None and bool(bell[d - 1, j]))))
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


def run_books(m, x, ok_mask, bell=None, n=200):
    T, slots, paths, todo = len(m.days), x["slots"], {}, []
    for k, i in enumerate(m.t):
        j = np.flatnonzero(ok_mask[k]) if m.above[i] else ()
        if len(j):
            u = np.random.default_rng([62, 2, m.days[i].toordinal()]).random((n, len(m.ids)))[:, j].T + 2 * m.layer[k, j][:, None]
            todo.append((int(i), j, np.argsort(-u, axis=0)))
    curves, counts = np.ones((n, T)), np.zeros((n, T), int)
    sales_total, sales_alarm = 0, 0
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
                    paths[i, v] = trade_path(m, i, v, x["stop"], x["trail"], bell)
                path, ended = paths[i, v]
                money, end = min(worth / slots, cash), d + len(path) - 1
                cash -= money
                gain[d:end + 1] += money * (path - 1)
                if ended:
                    after[end + 1] += money * (path[-1] - 1)
                    sales_total += 1
                    if bell is not None and bell[end - 1, v]:
                        sales_alarm += 1
                held[v] = (end if ended else T, money * path[-1])
                counts[a, d] += 1
        curves[a] = 1 + gain + np.cumsum(after[:T])
    alarm_pct = 0. if bell is None else 100. * sales_alarm / sales_total
    return curves, counts, alarm_pct


def audit_account(case):
    who, key, n, x = case
    a = company(who, key)
    m = seen(a, x, who == "E2", x["day"])
    bal, before, week_before = margin_arrays(m.days, m.ids)
    with np.errstate(invalid="ignore"):
        flat = np.vstack([np.zeros((5, len(m.ids)), bool), m.last[5:] <= m.last[:-5]])
        surged_all = np.isfinite(bal) & (before >= LEAST) & (100 * bal >= (100 + x["skip"]) * before)
        sour_all = np.isfinite(bal) & (week_before >= LEAST) & (100 * bal >= (100 + x["sell"]) * week_before) & flat
    wanted = m.ok & m.above[m.t][:, None]
    surged = wanted & surged_all[m.t]
    some_skip = pick_random(wanted, surged.sum(axis=1), m.days[m.t], 3, n)
    on_full = np.zeros(flat.shape, int)
    on_full[m.t] = wanted
    csum = np.cumsum(on_full, axis=0)
    recent = (csum - np.vstack([np.zeros((RECENT, len(m.ids)), int), csum[:-RECENT]])) > 0
    some_sell = pick_random(recent & flat, (sour_all & recent).sum(axis=1), m.days, 4, n)
    quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
    ends = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])]
    out = {}
    for way, mask, bell in (("now", m.ok, None), ("skip", m.ok & ~surged, None), ("skip_random", m.ok & ~some_skip, None),
                            ("sell", m.ok, sour_all), ("sell_random", m.ok, some_sell)):
        if who != "E2" and way == "now":
            continue
        curves, counts, alarm_pct = run_books(m, x, mask, bell)
        level = np.log(curves[:, [m.t0 - 1, *ends]]).mean(axis=0)
        spans = {p: np.median(v, axis=1) for p, v in summary(m, curves, counts).items()}
        left_cnt = int((surged if way == "skip" else some_skip).sum()) if way.startswith("skip") else 0
        out[way] = (spans, pd.Series(np.diff(level), index=quarter[ends]), int(wanted.sum()), left_cnt, alarm_pct)
    return (who, key, n), out


# ---------- whole audit ----------

def spread_of(vals):
    v = np.asarray(list(vals), float)
    n, mean = len(v), float(v.mean())
    half = critical(n - 1, .01) * float(v.std(ddof=1)) / math.sqrt(n)
    return mean, mean - half, mean + half


def side_of(low, high, sign):
    a, b = (low, high) if sign > 0 else (-high, -low)
    return "對" if a > 0 else "反" if b < 0 else "看不出來"


def answer_of(inside, outside):
    if inside == outside:
        return dict(對="說對了", 反="說反了").get(inside, "看不出來")
    return "只在電子股對" if (inside, outside) == ("對", "看不出來") else "只在非電子股對" if (inside, outside) == ("看不出來", "對") else "看不出來"


def span_label(qtr):
    return "2012-16" if qtr < "2017" else "2017-23" if qtr < "2024" else "2024-26"


def run(workers=2):
    rows = []

    def check(what, theirs, mine, close=1e-6):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close or (np.isnan(theirs) and np.isnan(mine))
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name, folder=OUT, **q: pd.read_csv(folder / f"{name}.csv", encoding="utf-8-sig", **q)

    # 1. Settings and FinMind raw JSON records
    own = sets()
    st = r("settings").set_index("n")
    check("設定表的組數", len(st), 500)
    bad_sets = sum(any(int(st.loc[n, k]) != own[n][k] for k in ("day", "skip", "sell")) for n in own)
    check("設定表星期幾與暴增門檻不同的組數", 0, bad_sets)

    delisted = pd.read_pickle(LOCAL / "lin_round63" / "delisted.pkl")
    fm_files = sorted((LOCAL / "lin_round63" / "finmind").glob("*.json"))
    for fp in fm_files[::25]:
        stock = fp.name.split("_")[1]
        recs = {(pd.Timestamp(rec["date"]), int(rec["MarginPurchaseTodayBalance"])) for rec in json.loads(fp.read_text("utf-8"))}
        sub = delisted[delisted.stock == stock]
        got_recs = set(zip(sub.day, sub.balance.astype(int)))
        check(f"下市股 {stock} FinMind 原始檔與整理表筆數", len(got_recs), len(recs))
        check(f"下市股 {stock} FinMind 原始檔與整理表差異筆數", 0, len(recs ^ got_recs))

    # 2. Parallel execution of Part 1 (all 4 group-spans) and Part 2 (every 50th setting across all 3 groups and 2 spans)
    part1_cases = [(who, key) for who in GROUPS for key in KEYS]
    part2_cases = [(who, key, n, own[n]) for key in KEYS[::-1] for who in WHO for n in list(own)[::EVERY]]
    with ProcessPoolExecutor(workers) as pool:
        f1 = [pool.submit(quarter_study, c) for c in part1_cases]
        done2 = list(pool.map(audit_account, part2_cases, chunksize=1))
        done1 = [f.result() for f in f1]

    # 3. Verify Part 1: quarters, comparisons, claims, answers, fake, named
    for part_checks in (d[2] for d in done1):
        for what, a, b in part_checks:
            check(what, a, b, 1e-8)
    mine_q = pd.concat([d[0] for d in done1], ignore_index=True)
    saved_q = r("quarters")
    check("逐季回歸表的列數", len(saved_q), len(mine_q))
    merged_q = saved_q.merge(mine_q, on=["who", "name", "kind", "size", "what", "quarter"], suffixes=("", "_mine"))
    check("逐季回歸表對齊列數", len(merged_q), len(saved_q))
    for col in ("events", "stocks", "value", "mean"):
        check(f"逐季回歸表 {col} 最大差異", 0., float((merged_q[col] - merged_q[f"{col}_mine"]).abs().max()), 1e-6)

    saved_comp = r("comparisons").set_index(["who", "name", "kind", "size", "what", "period"])
    comp_count = 0
    for (who, name, kind, size, what), g in mine_q.groupby(["who", "name", "kind", "size", "what"], sort=False):
        spans_g = [("全部", g)] + [(p, g[[span_label(q) == p for q in g.quarter]]) for p in PERIODS]
        for p, v in spans_g:
            if not len(v):
                continue
            comp_count += 1
            mean_v, low_v, high_v = spread_of(v.value)
            row = saved_comp.loc[(who, name, kind, size, what, p)]
            if abs(float(row["value"]) - mean_v) > 1e-6 or abs(float(row["low"]) - low_v) > 1e-6 or abs(float(row["high"]) - high_v) > 1e-6:
                check(f"比較表 {who} {name} {size} {what} {p}", float(row["value"]), mean_v)
            if int(row["quarters"]) != len(v) or int(row["events"]) != int(v.events.sum()):
                check(f"比較表 {who} {name} {size} {what} {p} 季數或次數", int(row["events"]), int(v.events.sum()))
            like_v = float((v["mean"] - v.value).mean())
            if abs(float(row["mean"]) - float(v["mean"].mean())) > 1e-6 or abs(float(row["like"]) - like_v) > 1e-6:
                check(f"比較表 {who} {name} {size} {what} {p} 平均或對照", float(row["like"]), like_v)
    check("比較表的總列數", len(saved_comp), comp_count)

    saved_claims = r("claims").set_index(["name", "who"])
    saved_ans = r("answers").set_index("claim")
    check("四句話表的列數", len(saved_claims), 8)
    for c, (kind, p, what, sign) in CLAIMS.items():
        sides = {}
        for who in GROUPS:
            row = saved_comp.loc[(who, c, kind, p, what, "全部")]
            s = side_of(float(row["low"]), float(row["high"]), sign)
            sides[who] = s
            c_row = saved_claims.loc[(c, who)]
            check(f"第 {c} 句 {who} 差距", float(c_row["value"]), float(row["value"]))
            check(f"第 {c} 句 {who} 方向判定", str(c_row["side"]), s)
        check(f"第 {c} 句 兩群總結論", str(saved_ans.loc[c, "answer"]), answer_of(sides["electronics"], sides["others"]))

    luck_items = [item for d in done1 for item in d[1]]
    saved_fake = r("fake").set_index("claim")
    for c, (*_, sign) in CLAIMS.items():
        good = {}
        for who in GROUPS:
            mat = np.stack([vals for w, name, _, vals in luck_items if (w, name) == (who, c)])
            means = mat.mean(axis=0)
            half = critical(len(mat) - 1, .01) * mat.std(axis=0, ddof=1) / math.sqrt(len(mat))
            good[who] = (means - half > 0) if sign > 0 else (means + half < 0)
            check(f"假世界 {c} {who} 誤判率（另抽 400 次，容許抽樣誤差）", float(saved_fake.loc[c, who]), 100. * float(good[who].mean()), 2.0)
        both_rate = 100. * float(np.logical_and(good["electronics"], good["others"]).mean())
        check(f"假世界 {c} 兩群皆對誤判率不超過 1%", 1, int(float(saved_fake.loc[c, "both"]) <= 1.0 + 1e-9 and both_rate <= 1.0 + 1e-9))

    saved_named = r("named", dtype=dict(stock=str), parse_dates=["day"]).set_index(["stock", "day"])
    check("點名六次暴增的列數", len(saved_named), len(NAMED))
    bal_table = balances()
    price_full = {who: prices_of(who, FULL) for who in GROUPS}
    for s, day_str in NAMED:
        ts = pd.Timestamp(day_str)
        p = price_full["electronics"] if s in price_full["electronics"].ids else price_full["others"]
        i, j = p.days.get_loc(ts), p.ids.index(s)
        b_now, b_prev = float(bal_table.at[ts, s]), float(bal_table.at[p.days[i - 1], s])
        r_named = saved_named.loc[(s, ts)]
        check(f"點名 {s} {day_str} 融資增幅", float(r_named["change"]), 100 * (b_now / b_prev - 1))
        check(f"點名 {s} {day_str} 隔天開高幅度", float(r_named["gap"]), 100 * (p.o[i + 1, j] / p.c[i, j] - 1))
        check(f"點名 {s} {day_str} 隔天開盤到收盤", float(r_named["after"]), 100 * (p.c[i + 1, j] / p.o[i + 1, j] - 1))

    # 4. Verify Part 2: sampled accounts, quarters, results, years, gates, against, by_size, touched, same_as_62
    res = r("results")
    check("帳戶結果表的列數", len(res), 500 * (4 + 4 + 5) * 4)
    res_idx = res.set_index(["who", "way", "n", "segment"]).sort_index()
    q_growth = {who: pd.read_pickle(LOCAL / "lin_round63" / f"quarters_{who}.pkl") for who in WHO}
    for (who, key, n), ways_out in done2:
        for way, (spans, q_ser, wanted_cnt, left_cnt, alarm_pct) in ways_out.items():
            tag = f"{who} {way} 第 {n} 組"
            for p_name, vals in spans.items():
                row = res_idx.loc[(who, way, n, p_name)]
                check(f"{tag} {p_name} 年化、回檔、筆數最大差異", 0., float(np.abs(row[["cagr", "mdd", "entries"]].to_numpy(float) - vals).max()))
            row0 = res_idx.loc[(who, way, n, key)]
            check(f"{tag} {key} 合格數、少買數、警報賣出比例最大差異", 0.,
                  max(abs(float(row0["wanted"]) - wanted_cnt), abs(float(row0["out"]) - left_cnt), abs(float(row0["alarm"]) - alarm_pct)))
            check(f"{tag} {key} 每季成長最大差異", 0., float(np.abs(q_growth[who][way, n].loc[q_ser.index] - q_ser).max()), 1e-7)

    # Combine round 62 baseline for Q and others
    r62_res = pd.read_csv(HERE / "research" / "lin_round62" / "results.csv", encoding="utf-8-sig")
    r62_res = r62_res[r62_res.on == 127].assign(who=lambda d: d.who.map({"electronics": "Q", "others": "others"}), way="now")
    all_acc = pd.concat([res[["who", "way", "n", "segment", "cagr", "mdd", "entries"]],
                         r62_res[["who", "way", "n", "segment", "cagr", "mdd", "entries"]]], ignore_index=True)
    acc_map = {(r_.who, r_.way, int(r_.n), r_.segment): (float(r_.cagr), float(r_.mdd), float(r_.entries)) for r_ in all_acc.itertuples()}

    saved_years = r("years").set_index(["who", "year"])
    check("每年成長表的列數", len(saved_years), 3 * 15)
    by_year = {}
    for who in WHO:
        q_df = q_growth[who]
        if who != "E2":
            old_q = pd.read_pickle(LOCAL / "lin_round62" / f"quarters_{'others' if who == 'others' else 'electronics'}.pkl").xs(127, axis=1, level=1)
            q_df = pd.concat([q_df, pd.concat({"now": old_q}, axis=1)], axis=1)
        yr_tot = defaultdict(lambda: {w: 0. for w in WAYS})
        for qtr in q_df.index:
            yr = int(qtr[:4])
            for w in WAYS:
                yr_tot[yr][w] += 100. * float(q_df[w].loc[qtr].mean())
        by_year[who] = yr_tot
        max_diff = max(abs(float(saved_years.loc[(who, yr), w]) - yr_tot[yr][w]) for yr in yr_tot for w in WAYS)
        check(f"{who} 每年成長表最大差異", 0., max_diff)

    saved_against = r("against").set_index(["way", "base", "who", "segment"])
    check("差距摘要表的列數", len(saved_against), 6 * 3 * 4)
    for rule in RULES:
        for way, base in ((rule, "now"), (f"{rule}_random", "now"), (rule, f"{rule}_random")):
            for who in WHO:
                for p_name in SPANS:
                    diffs = [[acc_map[who, way, n, p_name][c] - acc_map[who, base, n, p_name][c] for n in own] for c in range(3)]
                    row = saved_against.loc[(way, base, who, p_name)]
                    for c, col in enumerate(("cagr", "mdd", "entries")):
                        check(f"差距表 {way}-{base} {who} {p_name} {col}", float(row[col]), middle(diffs[c]))
                    check(f"差距表 {way}-{base} {who} {p_name} better", float(row["better"]), share(diffs[0], lambda v: v > 1e-10))

    saved_gates = r("gates").set_index(["rule", "who", "gate"])
    check("六項標準表的列數", len(saved_gates), 2 * 2 * 6)
    for rule in RULES:
        for who in ("Q", "E2"):
            cagr_full = [acc_map[who, rule, n, FULL][0] - acc_map[who, "now", n, FULL][0] for n in own]
            min_era = min(middle(acc_map[who, rule, n, p_][0] - acc_map[who, "now", n, p_][0] for n in own) for p_ in PERIODS)
            min_mdd = min(middle(acc_map[who, rule, n, p_][1] - acc_map[who, "now", n, p_][1] for n in own) for p_ in PERIODS)
            yr_diffs = [by_year[who][yr][rule] - by_year[who][yr]["now"] for yr in sorted(by_year[who])]
            p_flip = 100. * sum(sum(s * v for s, v in zip(signs, yr_diffs)) >= sum(yr_diffs) - 1e-10
                                for signs in itertools.product((1, -1), repeat=15)) / (2 ** 15)
            min_other = min(middle(acc_map["others", rule, n, p_][0] - acc_map["others", "now", n, p_][0] for n in own) for p_ in ("2012-16", FULL))
            min_twin = min(middle(acc_map[who, rule, n, p_][0] - acc_map[who, f"{rule}_random", n, p_][0] for n in own) for p_ in ("2012-16", FULL))
            expected = (
                ("大多數數字都賺更多", share(cagr_full, lambda v: v > 1e-10), lambda v: v >= 75),
                ("三個時期都沒有少賺", min_era, lambda v: v >= -1e-10),
                ("回檔沒有變深", min_mdd, lambda v: v >= -1 - 1e-10),
                ("不是碰巧", p_flip, lambda v: v < 5),
                ("換一群股票也有用", min_other, lambda v: v > 1e-10),
                ("贏過隨便挑", min_twin, lambda v: v > 1e-10),
            )
            for gate_name, val, fn in expected:
                g_row = saved_gates.loc[(rule, who, gate_name)]
                check(f"{rule} {who} {gate_name} 數值", float(g_row["value"]), float(val))
                check(f"{rule} {who} {gate_name} 判定", str(bool(g_row["passed"])), str(bool(fn(val))))

    saved_size = r("by_size").set_index(["rule", "who", "segment", "size"])
    check("依門檻分組表的列數", len(saved_size), 2 * 3 * 4 * 3)
    for rule, sizes in (("skip", SKIPS), ("sell", SELLS)):
        for who in WHO:
            for p_name in SPANS:
                for sz in sizes:
                    vals = [acc_map[who, rule, n, p_name][0] - acc_map[who, "now", n, p_name][0] for n in own if own[n][rule] == sz]
                    check(f"門檻表 {rule} {who} {p_name} {sz}%", float(saved_size.loc[(rule, who, p_name, sz), "cagr"]), middle(vals))

    saved_touch = r("touched").set_index(["who", "way", "account"])
    check("影響幅度表的列數", len(saved_touch), 3 * 4 * 2)
    uniq = res[res.way != "now"].drop_duplicates(["who", "way", "n", "account"])
    for (who, way, acct), g in uniq.groupby(["who", "way", "account"]):
        t_row = saved_touch.loc[(who, way, acct)]
        check(f"影響表 {who} {way} {acct} wanted", float(t_row["wanted"]), float(g.wanted.mean()))
        check(f"影響表 {who} {way} {acct} left", float(t_row["left"]), float((100 * g["out"] / g.wanted).mean()))
        check(f"影響表 {who} {way} {acct} alarm", float(t_row["alarm"]), float(g.alarm.mean()))

    same62 = r("same_as_62")
    check("與第 62 輪存檔核對列數", len(same62), 4)
    check("與第 62 輪存檔最大差異", 0., float(same62.gap.max()))

    out_df = pd.DataFrame(rows)
    out_df.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    return out_df


if __name__ == "__main__":
    a = run(int(sys.argv[1]) if len(sys.argv) > 1 else 2)
    print(a[~a.same].to_string(), f"\n{int(a.same.sum())} of {len(a)} the same")
