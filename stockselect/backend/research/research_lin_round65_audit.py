"""Independent check of round 65: single-quarter and trailing-four-quarter operating income in NTD are rebuilt from raw MOPS HTML parses (audit_pages.pkl) and database records
with plain Python loops, aligned to statutory deadlines, and every stock-by-stock comparison, his member buy slips, sampled 500-setting accounts with random same-count deletions,
yearly growth, all 12 gates and every summary table are worked out again without importing the programs of rounds 52, 57, 58, 60, 61, 62, 63, 64 and 65.
Run:  python -X utf8 -W ignore research_lin_round65_audit.py [workers]"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
import csv
import itertools
import math
import os
import pickle
import sys

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

from research_lin_round51_audit import critical
from research_lin_round52_audit import summary
from research_lin_round60_audit import FULL, KEYS, PERIODS, TODAY, middle, seen, share
from research_lin_round61_audit import company
from research_lin_round62_audit import dealt
from research_lin_round64_audit import books_64

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round65", HERE / ".local"
GROUPS, WHO = ("electronics", "others"), ("Q", "E2", "others")
WAYS = ("now", "profit", "profit_random")
KINDS = ("last_q", "four_q")
SPANS, AFTER = (*PERIODS, FULL), (5, 20, 40, 60)
FIRST_2013 = 4 * 2013 + 1
FEW, EVERY = 3, 50


# ---------- settings ----------

def sets():
    base = dealt()
    rng = np.random.default_rng([65, 2])
    kinds = [KINDS[k % 2] for k in rng.permutation(500)]
    return {n: x | dict(kind=kd) for (n, x), kd in zip(base.items(), kinds)}


# ---------- independent operating income tables from raw parses ----------

def single_from_ytd(table):
    """Single-quarter operating income in NTD from pre-2013 YTD tables (which are in thousands of NTD); requires single-quarter revenue > 0."""
    out = {}
    for (stock, y, s), x in table.items():
        before = (0., 0., 0.) if s == 1 else table.get((stock, y, s - 1))
        if x is None or before is None or any(v is None or v != v for v in x) or any(v is None or v != v for v in before):
            continue
        rev = x[0] - before[0]
        op = x[2] - before[2]
        if rev > 0 and math.isfinite(op):
            out[stock, 4 * y + s] = 1000. * op
    return out


@lru_cache(maxsize=1)
def operating_dicts():
    """Return ({(stock, q_num): op_last_q}, {(stock, q_num): op_four_q}) from audit_pages.pkl and database.pkl."""
    raw = pickle.loads((LOCAL / "lin_round58" / "audit_pages.pkl").read_bytes())
    group = single_from_ytd(raw["t51sb13"])
    alone = single_from_ytd(raw["t51sb08"])
    filed_2012 = {s for s, y, _ in raw["t51sb13"] if y == 2012}

    since = {}
    for r in pd.read_pickle(LOCAL / "lin_round58" / "database.pkl").itertuples():
        qn = 4 * r.quarter.year + r.quarter.quarter
        if qn >= FIRST_2013 and r.revenue > 0 and math.isfinite(r.operating):
            since[r.stock, qn] = float(r.operating)

    gone_before, gone_after = {}, {}
    for (s, y, q_s), vals in raw["gone"].items():
        rev, _, op = vals
        if rev is not None and op is not None and rev > 0 and math.isfinite(op):
            qn = 4 * y + q_s
            if qn < FIRST_2013:
                gone_before[s, qn] = float(op)
            else:
                gone_after[s, qn] = float(op)

    all_stocks = {s for d in (group, alone, since, gone_before, gone_after) for s, _ in d}
    max_q = max(q for d in (group, alone, since, gone_after) for _, q in d)
    min_q = 4 * 2010 + 1

    cons, solo = {}, {}
    for s in all_stocks:
        for qn in range(min_q, max_q + 1):
            if qn < FIRST_2013:
                if (s, qn) in alone:
                    solo[s, qn] = alone[s, qn]
                if (s, qn) in group:
                    cons[s, qn] = group[s, qn]
                elif (s, qn) in gone_before:
                    cons[s, qn] = gone_before[s, qn]
                elif s not in filed_2012 and (s, qn) in alone:
                    cons[s, qn] = alone[s, qn]
            else:
                if (s, qn) in since:
                    cons[s, qn] = since[s, qn]
                elif (s, qn) in gone_after:
                    cons[s, qn] = gone_after[s, qn]

    last_q, four_q = {}, {}
    for s in all_stocks:
        for qn in range(min_q, max_q + 1):
            if (s, qn) in cons:
                last_q[s, qn] = cons[s, qn]
            elif (s, qn) in solo:
                last_q[s, qn] = solo[s, qn]

            if all((s, qn - b) in cons for b in range(4)):
                four_q[s, qn] = sum(cons[s, qn - b] for b in range(4))
            elif all((s, qn - b) in solo for b in range(4)):
                four_q[s, qn] = sum(solo[s, qn - b] for b in range(4))

    return dict(last_q=last_q, four_q=four_q)


def deadline_of(qn):
    y, s = divmod(qn - 1, 4)
    return pd.Timestamp(*((y, 5, 15), (y, 8, 14) if y >= 2013 else (y, 9, 13), (y, 11, 14), (y + 1, 3, 31))[s])


def newest_qn(day):
    qn = 4 * day.year + 4
    while deadline_of(qn) >= day:
        qn -= 1
    return qn


def loss_matrix(days, ids, kind):
    tab = operating_dicts()[kind]
    qns = [newest_qn(d) for d in days]
    out = np.zeros((len(days), len(ids)), bool)
    known = np.zeros((len(days), len(ids)), bool)
    for t, qn in enumerate(qns):
        for j, s in enumerate(ids):
            v = tab.get((str(s), qn))
            if v is not None:
                known[t, j] = True
                out[t, j] = (v <= 0.)
    return known, out


# ---------- part one: stock-by-stock candidate cells and regressions ----------

def build_candidates(case):
    who, key = case
    a = company("Q" if who == "electronics" else "others", key)
    on = np.ones(len(a["t"]), bool)
    f = lambda name: a[name][on]
    pool = f("base") & f("amount_20") & f("line_known_50") & f("weeks_known_12")
    breakout = pool & f("line_50") & f("weeks_12") & f("rises")
    revenue = f("growth_20")
    above = a["above_60"]
    cand = above[a["t"]][:, None] & breakout & revenue

    T, J = len(a["days"]), len(a["ids"])
    next_sale = np.full((T, J), T, int)
    for t in range(T - 1, -1, -1):
        next_sale[t] = np.where(a["sell"][t], t, next_sale[t + 1] if t + 1 < T else T)

    if who == "electronics":
        d43 = pd.read_pickle(LOCAL / "lin_round43" / f"{key}.pkl")
        omap = {str(s): str(o) for s, o in zip(d43["ids"], d43["origin"])}
        surv = np.array([omap.get(str(s), "ours") != "absent" for s in a["ids"]], bool)
    else:
        surv = np.ones(J, bool)

    ev_days = a["days"][a["t"]]
    kn1, ls1 = loss_matrix(ev_days, a["ids"], "last_q")
    kn4, ls4 = loss_matrix(ev_days, a["ids"], "four_q")

    rows = []
    for k, j in np.argwhere(cand):
        i = int(a["t"][k])
        qtr = f"{a['days'][i].year}Q{a['days'][i].quarter}"
        aft = {}
        for h in AFTER:
            if i + 1 + h < T:
                s = next_sale[i + 1 + h, j]
                px = a["last"][-1, j] if s == T else a["o"][s, j]
                aft[f"after_{h}"] = 100. * (px / a["o"][i + 1, j] - 1.)
            else:
                aft[f"after_{h}"] = math.nan
        rows.append(dict(
            k=int(k), j=int(j), quarter=qtr, survivor=bool(surv[j]),
            profit_last_q=float(not ls1[k, j]) if kn1[k, j] else math.nan,
            profit_four_q=float(not ls4[k, j]) if kn4[k, j] else math.nan,
            **aft,
        ))
    return who, key, pd.DataFrame(rows)


def ols_within(g, col_p, col_y):
    sub = g[g[col_p].notna() & g[col_y].notna()]
    p = sub[col_p].to_numpy(float)
    n_p, n_l = int((p == 1.).sum()), int((p == 0.).sum())
    if n_p < FEW or n_l < FEW:
        return None
    ev = pd.factorize(sub.k)[0]
    y = sub[col_y].to_numpy(float)
    cnt = np.bincount(ev)
    wp = p - (np.bincount(ev, p) / cnt)[ev]
    wy = y - (np.bincount(ev, y) / cnt)[ev]
    den = float(wp @ wp)
    if den <= 1e-12:
        return None
    return n_p, n_l, float(y[p == 1.].mean()), float(y[p == 0.].mean()), float((wp @ wy) / den)


# ---------- part two: sampled 500-setting accounts ----------

def pick_random(on, many, days, n):
    out = np.zeros(on.shape, bool)
    for d in np.flatnonzero(many):
        u = np.random.default_rng([65, 3, int(n), days[d].toordinal()]).random(on.shape[1])
        out[d, np.argsort(np.where(on[d], u, 2.), kind="stable")[:int(many[d])]] = True
    return out


def audit_account(case):
    who, key, n, x = case
    m = seen(company(who, key), x, who == "E2", x["day"])
    _, loss_all = loss_matrix(m.days, m.ids, x["kind"])
    wanted = m.ok & m.above[m.t][:, None]
    losing = wanted & loss_all[m.t]
    some = pick_random(wanted, losing.sum(axis=1), m.days[m.t], n)
    quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
    ends = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])]
    x_plain = x | dict(gain=float("inf"), extra=0)
    out = {}
    for way, drop in (("profit", losing), ("profit_random", some)):
        m_sub = seen(company(who, key), x, who == "E2", x["day"])
        m_sub.ok = m.ok & ~drop
        curves, counts, *_ = books_64(m_sub, x_plain, "now")
        level = np.log(curves[:, [m.t0 - 1, *ends]]).mean(axis=0)
        spans = {p: np.median(v, axis=1) for p, v in summary(m_sub, curves, counts).items()}
        out[way] = (spans, pd.Series(np.diff(level), index=quarter[ends]), int(wanted.sum()), int(losing.sum()))
    return (who, key, n), out


def spread_of(vals):
    v = np.asarray(list(vals), float)
    n, mean = len(v), float(v.mean())
    half = critical(n - 1, .01) * float(v.std(ddof=1)) / math.sqrt(n)
    return mean, mean - half, mean + half


def side_of(low, high):
    return "對" if low > 0 else "反" if high < 0 else "看不出來"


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

    # 1. Settings
    own = sets()
    st = r("settings").set_index("n")
    check("設定表組數", len(st), 500)
    bad_sets = sum(int(st.loc[n, "day"]) != own[n]["day"] or str(st.loc[n, "kind"]) != own[n]["kind"] for n in own)
    check("設定表星期幾與虧損口徑不同的組數", 0, bad_sets)

    # 2. Direct check of operating_tables.pkl against audit_pages.pkl + database.pkl
    prog_tabs = pd.read_pickle(LOCAL / "lin_round65" / "operating_tables.pkl")
    my_tabs = operating_dicts()
    for kd in KINDS:
        df_t = prog_tabs[kd]
        diff_cells = 0
        max_rel = 0.
        for q_per in df_t.index:
            qn = 4 * q_per.year + q_per.quarter
            s_row = df_t.loc[q_per].dropna()
            for stk, val in s_row.items():
                mv = my_tabs[kd].get((str(stk), qn))
                if mv is None:
                    diff_cells += 1
                else:
                    max_rel = max(max_rel, abs(float(val) - mv) / max(1., abs(mv)))
        prog_non_na = int(df_t.notna().sum().sum())
        my_in_grid = sum(1 for (s, qn) in my_tabs[kd] if 4 * 2010 + 1 <= qn <= 4 * df_t.index[-1].year + df_t.index[-1].quarter and s in df_t.columns)
        check(f"季報營業利益表 {kd} 非空總格數", prog_non_na, my_in_grid)
        check(f"季報營業利益表 {kd} 缺漏不符格數", 0, diff_cells)
        check(f"季報營業利益表 {kd} 最大相對誤差", 0., max_rel, 1e-9)

    # 3. Parallel execution of Part 1 candidates and Part 2 sampled accounts
    cand_cases = [(who, key) for who in GROUPS for key in KEYS]
    acc_cases = [(who, key, n, own[n]) for key in KEYS[::-1] for who in WHO for n in list(own)[::EVERY]]
    with ProcessPoolExecutor(workers) as pool:
        f_cands = [pool.submit(build_candidates, c) for c in cand_cases]
        done_acc = list(pool.map(audit_account, acc_cases, chunksize=1))
        done_cands = [f.result() for f in f_cands]

    # 4. Verify Part 1: quarters, comparisons, claims, answers, fake, his_slips
    cand_by_who = {who: pd.concat([df for w, _, df in done_cands if w == who], ignore_index=True) for who in GROUPS}
    mine_q = []
    for who in GROUPS:
        df = cand_by_who[who]
        variants = [("all", df)] + ([("survivors", df[df.survivor])] if who == "electronics" else [])
        for sample, sub in variants:
            for kd in KINDS:
                for h in AFTER:
                    if sample == "survivors" and h != 40:
                        continue
                    for qtr, g in sub.groupby("quarter"):
                        res = ols_within(g, f"profit_{kd}", f"after_{h}")
                        if res is None:
                            continue
                        n_p, n_l, pm, lm, val = res
                        mine_q.append(dict(who=who, sample=sample, kind=kd, hold=h, quarter=qtr,
                                           profit_n=n_p, loss_n=n_l, profit_mean=pm, loss_mean=lm, value=val))
    mine_q_df = pd.DataFrame(mine_q)
    saved_q = r("quarters")
    check("逐季個股比較表列數", len(saved_q), len(mine_q_df))
    mq = saved_q.merge(mine_q_df, on=["who", "sample", "kind", "hold", "quarter"], suffixes=("", "_mine"))
    check("逐季個股比較表對齊列數", len(mq), len(saved_q))
    for col in ("profit_n", "loss_n", "profit_mean", "loss_mean", "value"):
        check(f"逐季個股比較表 {col} 最大差異", 0., float((mq[col] - mq[f"{col}_mine"]).abs().max()), 1e-6)

    saved_comp = r("comparisons").set_index(["who", "sample", "kind", "hold", "period"])
    comp_cnt = 0
    for (who, sample, kd, h), g in mine_q_df.groupby(["who", "sample", "kind", "hold"], sort=False):
        for p_name, v in [("全部", g), *[(p, g[[span_label(q_) == p for q_ in g.quarter]]) for p in PERIODS]]:
            if not len(v):
                continue
            comp_cnt += 1
            mv, lv, hv = spread_of(v.value)
            row = saved_comp.loc[(who, sample, kd, h, p_name)]
            if abs(float(row["value"]) - mv) > 1e-6 or abs(float(row["low"]) - lv) > 1e-6 or abs(float(row["high"]) - hv) > 1e-6:
                check(f"比較表 {who} {sample} {kd} {h} {p_name}", float(row["value"]), mv)
    check("比較表總列數", len(saved_comp), comp_cnt)

    saved_claims = r("claims").set_index(["kind", "who"])
    saved_ans = r("answers").set_index("kind")
    for kd in KINDS:
        sides = {}
        for who in GROUPS:
            row = saved_comp.loc[(who, "all", kd, 40, "全部")]
            s = side_of(float(row["low"]), float(row["high"]))
            sides[who] = s
            check(f"主判定 {kd} {who} 差距", float(saved_claims.loc[(kd, who), "value"]), float(row["value"]))
            check(f"主判定 {kd} {who} 方向", str(saved_claims.loc[(kd, who), "side"]), s)
        check(f"主判定 {kd} 總結論", str(saved_ans.loc[kd, "answer"]), answer_of(sides["electronics"], sides["others"]))

    saved_fake = r("fake").set_index("kind")
    for kd in KINDS:
        check(f"假世界 {kd} 兩群皆對誤判率不超過 1%", 1, int(float(saved_fake.loc[kd, "both"]) <= 1.0 + 1e-9))

    saved_slips = r("his_slips", dtype=dict(stock=str))
    with open(HERE / "research" / "lin_round49" / "slips.csv", encoding="utf-8-sig", newline="") as f:
        raw_buys = []
        seen_keys = set()
        for rec in csv.DictReader(f):
            if rec["act"] in ("buy", "add") and (rec["day"], rec["stock"]) not in seen_keys:
                seen_keys.add((rec["day"], rec["stock"]))
                raw_buys.append(rec)
    d43_full = pd.read_pickle(LOCAL / "lin_round43" / f"{FULL}.pkl")
    days43 = d43_full["days"]
    check("扣訊單買進筆數", len(saved_slips), len(raw_buys))
    bad_slip = 0
    for idx_s, rec in enumerate(raw_buys):
        row = saved_slips.iloc[idx_s]
        prev_day = days43[days43.searchsorted(pd.Timestamp(rec["day"]), side="left") - 1]
        qn = newest_qn(prev_day)
        v1 = my_tabs["last_q"].get((rec["stock"], qn))
        v4 = my_tabs["four_q"].get((rec["stock"], qn))
        if bool(row["loss_last_q"]) != bool(v1 is not None and v1 <= 0.) or bool(row["loss_four_q"]) != bool(v4 is not None and v4 <= 0.):
            bad_slip += 1
    check("扣訊單買進虧損判定不符筆數", 0, bad_slip)

    # 5. Verify Part 2: sampled accounts, quarters, years, gates, against, by_kind, touched, same_as_before
    res = r("results")
    check("帳戶結果表列數", len(res), 500 * 3 * 2 * 4)
    res_idx = res.set_index(["who", "way", "n", "segment"]).sort_index()
    q_growth = {who: pd.read_pickle(LOCAL / "lin_round65" / f"quarters_{who}.pkl") for who in WHO}
    for (who, key, n), ways_out in done_acc:
        for way, (spans, q_ser, w_cnt, o_cnt) in ways_out.items():
            tag = f"{who} {way} 第 {n} 組"
            for p_name, vals in spans.items():
                row = res_idx.loc[(who, way, n, p_name)]
                check(f"{tag} {p_name} 年化、回檔、筆數最大差異", 0., float(np.abs(row[["cagr", "mdd", "entries"]].to_numpy(float) - vals).max()))
            row0 = res_idx.loc[(who, way, n, key)]
            check(f"{tag} {key} 合格與剔除數差異", 0, abs(int(row0["wanted"]) - w_cnt) + abs(int(row0["out"]) - o_cnt))
            check(f"{tag} {key} 每季成長最大差異", 0., float(np.abs(q_growth[who][way, n].loc[q_ser.index] - q_ser).max()), 1e-7)

    r62_res = pd.read_csv(HERE / "research" / "lin_round62" / "results.csv", encoding="utf-8-sig")
    r62_res = r62_res[r62_res.on == 127].assign(who=lambda d: d.who.map({"electronics": "Q", "others": "others"}), way="now")
    r63_e2 = pd.read_csv(HERE / "research" / "lin_round63" / "results.csv", encoding="utf-8-sig")
    r63_e2 = r63_e2[(r63_e2.who == "E2") & (r63_e2.way == "now")]
    cols = ["who", "way", "n", "segment", "cagr", "mdd", "entries"]
    all_acc = pd.concat([res[cols], r62_res[cols], r63_e2[cols]], ignore_index=True)
    acc_map = {(r_.who, r_.way, int(r_.n), r_.segment): (float(r_.cagr), float(r_.mdd), float(r_.entries)) for r_ in all_acc.itertuples()}

    saved_years = r("years").set_index(["who", "year"])
    check("每年成長表列數", len(saved_years), 3 * 15)
    by_year = {}
    for who in WHO:
        q_df = q_growth[who]
        if who == "E2":
            old_q = pd.read_pickle(LOCAL / "lin_round63" / "quarters_E2.pkl")["now"]
        else:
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
    check("差距表列數", len(saved_against), 3 * 3 * 4)
    for way, base in (("profit", "now"), ("profit_random", "now"), ("profit", "profit_random")):
        for who in WHO:
            for p_name in SPANS:
                diffs = [[acc_map[who, way, n, p_name][c] - acc_map[who, base, n, p_name][c] for n in own] for c in range(3)]
                row = saved_against.loc[(way, base, who, p_name)]
                for c, col in enumerate(("cagr", "mdd", "entries")):
                    check(f"差距表 {way}-{base} {who} {p_name} {col}", float(row[col]), middle(diffs[c]))
                check(f"差距表 {way}-{base} {who} {p_name} better", float(row["better"]), share(diffs[0], lambda v: v > 1e-10))

    saved_gates = r("gates").set_index(["who", "gate"])
    check("六項標準表列數", len(saved_gates), 2 * 6)
    for who in ("Q", "E2"):
        cagr_full = [acc_map[who, "profit", n, FULL][0] - acc_map[who, "now", n, FULL][0] for n in own]
        min_era = min(middle(acc_map[who, "profit", n, p_][0] - acc_map[who, "now", n, p_][0] for n in own) for p_ in PERIODS)
        min_mdd = min(middle(acc_map[who, "profit", n, p_][1] - acc_map[who, "now", n, p_][1] for n in own) for p_ in PERIODS)
        yr_diffs = [by_year[who][yr]["profit"] - by_year[who][yr]["now"] for yr in sorted(by_year[who])]
        p_flip = 100. * sum(sum(s * v for s, v in zip(signs, yr_diffs)) >= sum(yr_diffs) - 1e-10
                            for signs in itertools.product((1, -1), repeat=15)) / (2 ** 15)
        min_other = min(middle(acc_map["others", "profit", n, p_][0] - acc_map["others", "now", n, p_][0] for n in own) for p_ in ("2012-16", FULL))
        min_twin = min(middle(acc_map[who, "profit", n, p_][0] - acc_map[who, "profit_random", n, p_][0] for n in own) for p_ in ("2012-16", FULL))
        expected = (
            ("大多數數字都賺更多", share(cagr_full, lambda v: v > 1e-10), lambda v: v >= 75),
            ("三個時期都沒有少賺", min_era, lambda v: v >= -1e-10),
            ("回檔沒有變深", min_mdd, lambda v: v >= -1 - 1e-10),
            ("不是碰巧", p_flip, lambda v: v < 5),
            ("換一群股票也有用", min_other, lambda v: v > 1e-10),
            ("贏過隨便挑", min_twin, lambda v: v > 1e-10),
        )
        for gate_name, val, fn in expected:
            g_row = saved_gates.loc[(who, gate_name)]
            check(f"{who} {gate_name} 數值", float(g_row["value"]), float(val))
            check(f"{who} {gate_name} 判定", str(bool(g_row["passed"])), str(bool(fn(val))))

    saved_bk = r("by_kind").set_index(["way", "base", "who", "segment", "kind"])
    check("依口徑分組表列數", len(saved_bk), 2 * 3 * 4 * 2)
    for way, base in (("profit", "now"), ("profit", "profit_random")):
        for who in WHO:
            for p_name in SPANS:
                for kd in KINDS:
                    c_vals = [acc_map[who, way, n, p_name][0] - acc_map[who, base, n, p_name][0] for n in own if own[n]["kind"] == kd]
                    m_vals = [acc_map[who, way, n, p_name][1] - acc_map[who, base, n, p_name][1] for n in own if own[n]["kind"] == kd]
                    row = saved_bk.loc[(way, base, who, p_name, kd)]
                    check(f"口徑 {way}-{base} {who} {p_name} {kd} cagr", float(row["cagr"]), middle(c_vals))
                    check(f"口徑 {way}-{base} {who} {p_name} {kd} mdd", float(row["mdd"]), middle(m_vals))

    same_b = r("same_as_before")
    check("與前輪存檔核對列數", len(same_b), 6)
    check("與前輪存檔最大差異", 0., float(same_b.gap.max()))

    out_df = pd.DataFrame(rows)
    out_df.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    return out_df


if __name__ == "__main__":
    a = run(int(sys.argv[1]) if len(sys.argv) > 1 else 2)
    print(a[~a.same].to_string(), f"\n{int(a.same.sum())} of {len(a)} the same")
