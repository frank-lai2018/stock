"""Independent check of round 64: the 500 settings, profit targets and extra trail widths are dealt again, sampled accounts of all ways (plus old Wide30 and single-trade checks)
are simulated again with a per-trade plain-loop engine, the 11 partial-sale slips are checked directly from raw prices, and yearly growth, all 30 gates, the 4 insurance checks and
every summary table are worked out again without importing the programs of rounds 52, 57, 60, 61, 62, 63 and 64.
Run:  python -X utf8 -W ignore research_lin_round64_audit.py [workers]"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import csv
import itertools
import math
import os
import sys

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

from research_lin_round52_audit import summary
from research_lin_round60_audit import FULL, KEYS, PERIODS, TODAY, middle, seen, share
from research_lin_round61_audit import DAYS, company
from research_lin_round62_audit import dealt

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round64", HERE / ".local"
WHO = ("Q", "E2", "others")
WAYS = ("now", "half", "wide", "both")
RULES = ("half", "wide", "both")
SPANS = (*PERIODS, FULL)
GAINS, EXTRAS = (20, 30, 40), (5, 8, 10)
EVERY = 50


# ---------- settings ----------

def sets():
    base = dealt()
    rng = np.random.default_rng([64, 1])
    gains = [GAINS[k % 3] for k in rng.permutation(500)]
    extras = [EXTRAS[k % 3] for k in rng.permutation(500)]
    return {n: x | dict(gain=g, extra=e) for (n, x), g, e in zip(base.items(), gains, extras)}


# ---------- independent per-trade plain-loop engine ----------

def trade_path_64(m, i, j, stop_pct, trail_pct, gain_pct, extra_pct, use_half, use_wide):
    """Follow $1 invested at open d0 = i + 1 day by day with plain Python variables."""
    T, d0 = len(m.days), i + 1
    entry = float(m.o[d0, j])
    paid = entry * 1.001
    floor = paid * (1. - stop_pct / 100.)
    peak, rem = entry, 1.
    reached = half_due = halved = wanted = False
    half_day, half_cash = -1, 0.
    daily_val = []

    for d in range(d0, T):
        op, low, close, can = float(m.o[d, j]), float(m.l[d, j]), float(m.last[d, j]), bool(m.sell[d, j])
        wanted = wanted or (d > d0 and bool(m.weak[d - 1]))
        first = can and (wanted or op <= floor)

        if use_half and can and not first and half_due:
            half_day = d
            half_cash = .5 * (op * .999 / paid - .006)
            rem = .5
            halved = True
            half_due = False

        if can:
            if first:
                end_cash = rem * (op * .999 / paid - .006)
                daily_val.append(end_cash)
                return np.array(daily_val), True, reached, halved, half_day, half_cash, end_cash
            if low <= floor:
                end_cash = rem * (floor * .999 / paid - .006)
                daily_val.append(end_cash)
                return np.array(daily_val), True, reached, halved, half_day, half_cash, end_cash
        elif low <= floor:
            wanted = True

        c_val = rem * (close * .999 / paid - .006)
        daily_val.append(c_val)
        if m.stop[j] == d:
            return np.array(daily_val), True, reached, halved, half_day, half_cash, c_val

        peak = max(peak, close)
        if not reached and math.isfinite(gain_pct) and 100. * peak >= (100. + gain_pct) * entry - 1e-9:
            reached = True
            if use_half:
                half_due = True
        cur_trail = (trail_pct + extra_pct) / 100. if (use_wide and reached) else trail_pct / 100.
        wanted = wanted or (close <= peak * (1. - cur_trail))

    return np.array(daily_val), False, reached, halved, half_day, half_cash, daily_val[-1]


def books_64(m, x, way, n=200, details=False):
    """Simulate n accounts one by one using cached per-trade paths and explicit cash inflow schedules."""
    use_half, use_wide = way in ("half", "both"), way in ("wide", "both")
    T, slots, paths, todo = len(m.days), x["slots"], {}, []
    for k, i in enumerate(m.t):
        j = np.flatnonzero(m.ok[k]) if m.above[i] else ()
        if len(j):
            u = np.random.default_rng([62, 2, m.days[i].toordinal()]).random((n, len(m.ids)))[:, j].T + 2 * m.layer[k, j][:, None]
            todo.append((int(i), j, np.argsort(-u, axis=0)))

    curves, counts = np.ones((n, T)), np.zeros((n, T), int)
    n_trades = n_reached = n_halved = 0
    rec_list = []

    for a in range(n):
        cash_delta, pos_val = np.zeros(T + 1), np.zeros(T)
        cash, held, upto = 1., {}, 0
        for i, j, order in todo:
            d = i + 1
            cash_before_d = cash + cash_delta[upto + 1:d].sum()
            worth = cash_before_d + pos_val[d - 1]
            cash = cash_before_d + cash_delta[d]
            upto = d
            for v in [v for v, end in held.items() if end < d]:
                held.pop(v)
            for v in j[order[:, a]] if len(held) < slots else ():
                v = int(v)
                if v in held:
                    continue
                if len(held) >= slots or cash < worth / slots * .5:
                    break
                if (i, v) not in paths:
                    paths[i, v] = trade_path_64(m, i, v, x["stop"], x["trail"], x["gain"], x["extra"], use_half, use_wide)
                d_val, ended, rch, hlv, h_day, h_cash, e_cash = paths[i, v]
                money, end = min(worth / slots, cash), d + len(d_val) - 1
                cash -= money
                cash_delta[d] -= money
                pos_val[d:end + 1] += money * d_val
                if hlv:
                    pos_val[h_day] += money * h_cash
                    cash_delta[h_day + 1] += money * h_cash
                if ended:
                    cash_delta[end + 1] += money * e_cash
                held[v] = end if ended else T
                counts[a, d] += 1
                n_trades += 1
                n_reached += int(rch)
                n_halved += int(hlv)
                if details:
                    rec_list.append((d, v, ended, rch, hlv, h_cash, e_cash))
        curves[a] = (1. + np.cumsum(cash_delta[:T])) + pos_val

    rch_pct = 100. * n_reached / n_trades if n_trades else 0.
    hlv_pct = 100. * n_halved / n_trades if n_trades else 0.
    return curves, counts, rch_pct, hlv_pct, rec_list


def audit_account(case):
    who, key, n, x = case
    m = seen(company(who, key), x, who == "E2", x["day"])
    quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
    ends = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])]
    out = {}
    for way in RULES:
        curves, counts, rch, hlv, _ = books_64(m, x, way)
        level = np.log(curves[:, [m.t0 - 1, *ends]]).mean(axis=0)
        spans = {p: np.median(v, axis=1) for p, v in summary(m, curves, counts).items()}
        out[way] = (spans, pd.Series(np.diff(level), index=quarter[ends]), rch, hlv)
    return (who, key, n), out


def audit_old_wide30(case):
    who, key = case
    a = company(who, key)
    rows = []
    for d_idx, d_name in enumerate(DAYS):
        x = dict(TODAY) | dict(day=d_idx, gain=30, extra=5)
        m = seen(a, x, who == "E2", d_idx)
        base_c, base_cnt, *_ = books_64(m, x, "now")
        base_s = {p: np.median(v, axis=1) for p, v in summary(m, base_c, base_cnt).items()}
        for extra in (5, 10):
            cur_c, cur_cnt, *_ = books_64(m, x | dict(extra=extra), "wide")
            cur_s = {p: np.median(v, axis=1) for p, v in summary(m, cur_c, cur_cnt).items()}
            for p_name, vals in cur_s.items():
                rows.append(dict(who=who, day=d_name, extra=extra, segment=p_name,
                                 cagr=float(vals[0] - base_s[p_name][0]), mdd=float(vals[1] - base_s[p_name][1])))
    return rows


def audit_single_trades(case):
    who, key = case
    x = dict(TODAY) | dict(day=3, gain=30, extra=10)
    m = seen(company(who, key), x, who == "E2", 3)
    _, b_now, _, _, rec_now = books_64(m, x, "now", details=True)
    base_map = {(d, v): 100. * (ec - 1.) for d, v, _, _, _, _, ec in rec_now}
    reach = {}
    for g_lv in GAINS:
        _, _, _, _, recs = books_64(m, x | dict(gain=g_lv), "wide", details=True)
        fin = [rch for _, _, ended, rch, *_ in recs if ended]
        reach[f"reach_{g_lv}"] = 100. * sum(fin) / len(fin)
    _, b_half, _, _, rec_half = books_64(m, x, "half", details=True)
    fin_all = [hlv for _, _, ended, _, hlv, *_ in rec_half if ended]
    fin_hlv = [(d, v, hc) for d, v, ended, _, hlv, hc, _ in rec_half if ended and hlv]
    for d, v, _ in set((d, v, 0) for d, v, _ in fin_hlv):
        if (d, v) not in base_map:
            _, _, _, _, _, _, ec = trade_path_64(m, d - 1, v, x["stop"], x["trail"], float("inf"), 0, False, False)
            base_map[d, v] = 100. * (ec - 1.)
    half_rets = [100. * (2. * hc - 1.) for _, _, hc in fin_hlv]
    orig_rets = [base_map[d, v] for d, v, _ in fin_hlv]
    return dict(
        who=who, account=key,
        entries_now=float(np.median(b_now[:, m.t0:].sum(axis=1))),
        entries_half=float(np.median(b_half[:, m.t0:].sum(axis=1))),
        **reach,
        halved_share=100. * sum(fin_all) / len(fin_all),
        half_sold_ret=sum(half_rets) / len(half_rets),
        if_held_ret=sum(orig_rets) / len(orig_rets),
        given_up_on_half=sum(o - h for o, h in zip(orig_rets, half_rets)) / len(half_rets),
    )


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
    bad_sets = sum(any(int(st.loc[n, k]) != own[n][k] for k in ("day", "gain", "extra")) for n in own)
    check("設定表星期幾與獲利停利參數不同的組數", 0, bad_sets)

    # 2. Boundary check on independent engine itself
    m_b = seen(company("Q", "2012-16"), own[1], False, own[1]["day"])
    c_now, cnt_now, *_ = books_64(m_b, own[1], "now", n=10)
    c_inf, cnt_inf, *_ = books_64(m_b, own[1] | dict(gain=float("inf")), "both", n=10)
    c_w0, _ = books_64(m_b, own[1] | dict(extra=0), "wide", n=10)[:2]
    c_h, _ = books_64(m_b, own[1], "half", n=10)[:2]
    c_b0, _ = books_64(m_b, own[1] | dict(extra=0), "both", n=10)[:2]
    check("獨立核對引擎：門檻無限大與現行淨值最大差異", 0., float(np.abs(c_now - c_inf).max()), 1e-12)
    check("獨立核對引擎：門檻無限大與現行買進數差異", 0, int(np.abs(cnt_now - cnt_inf).sum()))
    check("獨立核對引擎：放寬 0 點與現行淨值最大差異", 0., float(np.abs(c_now - c_w0).max()), 1e-12)
    check("獨立核對引擎：賣一半放寬 0 點與單純賣一半最大差異", 0., float(np.abs(c_h - c_b0).max()), 1e-12)

    # 3. Sampled 500-setting accounts, old_wide30, and single_trades in parallel
    acc_cases = [(who, key, n, own[n]) for key in KEYS[::-1] for who in WHO for n in list(own)[::EVERY]]
    w30_cases = [(who, key) for who in WHO for key in KEYS]
    st_cases = [(who, key) for who in ("Q", "E2") for key in KEYS]
    with ProcessPoolExecutor(workers) as pool:
        f_w30 = [pool.submit(audit_old_wide30, c) for c in w30_cases]
        f_st = [pool.submit(audit_single_trades, c) for c in st_cases]
        done_acc = list(pool.map(audit_account, acc_cases, chunksize=1))
        done_w30 = [x for f in f_w30 for x in f.result()]
        done_st = [f.result() for f in f_st]

    res = r("results")
    check("結果表列數", len(res), 500 * 3 * 3 * 4)
    res_idx = res.set_index(["who", "way", "n", "segment"]).sort_index()
    q_growth = {who: pd.read_pickle(LOCAL / "lin_round64" / f"quarters_{who}.pkl") for who in WHO}
    for (who, key, n), ways_out in done_acc:
        for way, (spans, q_ser, rch, hlv) in ways_out.items():
            tag = f"{who} {way} 第 {n} 組"
            for p_name, vals in spans.items():
                row = res_idx.loc[(who, way, n, p_name)]
                check(f"{tag} {p_name} 年化、回檔、筆數最大差異", 0., float(np.abs(row[["cagr", "mdd", "entries"]].to_numpy(float) - vals).max()))
            row0 = res_idx.loc[(who, way, n, key)]
            check(f"{tag} {key} 達標與賣一半比例最大差異", 0., max(abs(float(row0["reached"]) - rch), abs(float(row0["halved"]) - hlv)))
            check(f"{tag} {key} 每季成長最大差異", 0., float(np.abs(q_growth[who][way, n].loc[q_ser.index] - q_ser).max()), 1e-7)

    # 4. Combine baseline `now` from round 62 (Q, others) and round 63 (E2)
    r62_res = pd.read_csv(HERE / "research" / "lin_round62" / "results.csv", encoding="utf-8-sig")
    r62_res = r62_res[r62_res.on == 127].assign(who=lambda d: d.who.map({"electronics": "Q", "others": "others"}), way="now")
    r63_e2 = pd.read_csv(HERE / "research" / "lin_round63" / "results.csv", encoding="utf-8-sig")
    r63_e2 = r63_e2[(r63_e2.who == "E2") & (r63_e2.way == "now")]
    cols = ["who", "way", "n", "segment", "cagr", "mdd", "entries"]
    all_acc = pd.concat([res[cols], r62_res[cols], r63_e2[cols]], ignore_index=True)
    acc_map = {(r_.who, r_.way, int(r_.n), r_.segment): (float(r_.cagr), float(r_.mdd), float(r_.entries)) for r_ in all_acc.itertuples()}

    # 5. Yearly growth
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

    # 6. Against, gates, insurance, by_choice, touched
    saved_against = r("against").set_index(["way", "who", "segment"])
    check("差距表列數", len(saved_against), 3 * 3 * 4)
    for rule in RULES:
        for who in WHO:
            for p_name in SPANS:
                diffs = [[acc_map[who, rule, n, p_name][c] - acc_map[who, "now", n, p_name][c] for n in own] for c in range(3)]
                row = saved_against.loc[(rule, who, p_name)]
                for c, col in enumerate(("cagr", "mdd", "entries")):
                    check(f"差距表 {rule} {who} {p_name} {col}", float(row[col]), middle(diffs[c]))
                check(f"差距表 {rule} {who} {p_name} better", float(row["better"]), share(diffs[0], lambda v: v > 1e-10))

    saved_gates = r("gates").set_index(["rule", "who", "gate"])
    check("五項標準表列數", len(saved_gates), 3 * 2 * 5)
    for rule in RULES:
        for who in ("Q", "E2"):
            cagr_full = [acc_map[who, rule, n, FULL][0] - acc_map[who, "now", n, FULL][0] for n in own]
            min_era = min(middle(acc_map[who, rule, n, p_][0] - acc_map[who, "now", n, p_][0] for n in own) for p_ in PERIODS)
            min_mdd = min(middle(acc_map[who, rule, n, p_][1] - acc_map[who, "now", n, p_][1] for n in own) for p_ in PERIODS)
            yr_diffs = [by_year[who][yr][rule] - by_year[who][yr]["now"] for yr in sorted(by_year[who])]
            p_flip = 100. * sum(sum(s * v for s, v in zip(signs, yr_diffs)) >= sum(yr_diffs) - 1e-10
                                for signs in itertools.product((1, -1), repeat=15)) / (2 ** 15)
            min_other = min(middle(acc_map["others", rule, n, p_][0] - acc_map["others", "now", n, p_][0] for n in own) for p_ in ("2012-16", FULL))
            expected = (
                ("大多數數字都賺更多", share(cagr_full, lambda v: v > 1e-10), lambda v: v >= 75),
                ("三個時期都沒有少賺", min_era, lambda v: v >= -1e-10),
                ("回檔沒有變深", min_mdd, lambda v: v >= -1 - 1e-10),
                ("不是碰巧", p_flip, lambda v: v < 5),
                ("換一群股票也有用", min_other, lambda v: v > 1e-10),
            )
            for gate_name, val, fn in expected:
                g_row = saved_gates.loc[(rule, who, gate_name)]
                check(f"{rule} {who} {gate_name} 數值", float(g_row["value"]), float(val))
                check(f"{rule} {who} {gate_name} 判定", str(bool(g_row["passed"])), str(bool(fn(val))))

    saved_ins = r("insurance").set_index(["rule", "who"])
    check("保險檢驗表列數", len(saved_ins), 2 * 2)
    for rule in ("half", "both"):
        for who in ("Q", "E2"):
            min_c = min(middle(acc_map[who, rule, n, p_][0] - acc_map[who, "now", n, p_][0] for n in own) for p_ in SPANS)
            m12 = middle(acc_map[who, rule, n, "2012-16"][1] - acc_map[who, "now", n, "2012-16"][1] for n in own)
            mf = middle(acc_map[who, rule, n, FULL][1] - acc_map[who, "now", n, FULL][1] for n in own)
            mo = middle(acc_map["others", rule, n, FULL][1] - acc_map["others", "now", n, FULL][1] for n in own)
            ok = min_c >= -.5 - 1e-10 and min(m12, mf) >= 2. - 1e-10 and mo >= 1. - 1e-10
            i_row = saved_ins.loc[(rule, who)]
            check(f"保險 {rule} {who} min_cagr", float(i_row["min_cagr"]), min_c)
            check(f"保險 {rule} {who} mdd_2017_26", float(i_row["mdd_2017_26"]), mf)
            check(f"保險 {rule} {who} passed", str(bool(i_row["passed"])), str(bool(ok)))

    saved_choice = r("by_choice").set_index(["rule", "kind", "who", "segment", "level"])
    check("依門檻與放寬幅度分組列數", len(saved_choice), 5 * 3 * 4 * 3)
    for rule in RULES:
        for kind, levels in (("gain", GAINS), ("extra", EXTRAS)):
            if rule == "half" and kind == "extra":
                continue
            for who in WHO:
                for p_name in SPANS:
                    for lv in levels:
                        c_vals = [acc_map[who, rule, n, p_name][0] - acc_map[who, "now", n, p_name][0] for n in own if own[n][kind] == lv]
                        m_vals = [acc_map[who, rule, n, p_name][1] - acc_map[who, "now", n, p_name][1] for n in own if own[n][kind] == lv]
                        row = saved_choice.loc[(rule, kind, who, p_name, lv)]
                        check(f"分組 {rule} {kind}={lv} {who} {p_name} cagr", float(row["cagr"]), middle(c_vals))
                        check(f"分組 {rule} {kind}={lv} {who} {p_name} mdd", float(row["mdd"]), middle(m_vals))

    saved_touch = r("touched").set_index(["who", "way", "account"])
    check("達標與賣一半比例表列數", len(saved_touch), 3 * 3 * 2)
    for (who, way, acct), g in res.drop_duplicates(["who", "way", "n", "account"]).groupby(["who", "way", "account"]):
        row = saved_touch.loc[(who, way, acct)]
        check(f"比例表 {who} {way} {acct} reached", float(row["reached"]), float(g.reached.mean()))
        check(f"比例表 {who} {way} {acct} halved", float(row["halved"]), float(g.halved.mean()))

    # 7. Descriptive tables: old_wide30, single_trades, his_halves, same_as_before
    saved_w30 = r("old_wide30").set_index(["view", "who", "extra", "segment"])
    w30_df = pd.DataFrame(done_w30)
    for (who, extra, seg), g in w30_df.groupby(["who", "extra", "segment"]):
        thu_row = g[g.day == "thu"].iloc[0]
        check(f"舊 Wide30 週四 {who} +{extra} {seg} cagr", float(saved_w30.loc[("thu", who, extra, seg), "cagr"]), float(thu_row.cagr))
        check(f"舊 Wide30 五天中位 {who} +{extra} {seg} cagr", float(saved_w30.loc[("five_days", who, extra, seg), "cagr"]), middle(g.cagr))

    saved_st = r("single_trades").set_index(["who", "account"])
    for item in done_st:
        row = saved_st.loc[(item["who"], item["account"])]
        for col in ("entries_now", "entries_half", "reach_20", "reach_30", "reach_40", "halved_share", "half_sold_ret", "if_held_ret", "given_up_on_half"):
            check(f"單筆拆解 {item['who']} {item['account']} {col}", float(row[col]), float(item[col]), 1e-5)

    saved_hh = r("his_halves", dtype=dict(stock=str))
    with open(HERE / "research" / "lin_round49" / "slips.csv", encoding="utf-8-sig", newline="") as f:
        raw_halves = [rec for rec in csv.DictReader(f) if rec["act"] == "half"]
    check("扣訊單獲利出一半筆數", len(saved_hh), len(raw_halves))
    d43 = pd.read_pickle(LOCAL / "lin_round43" / f"{FULL}.pkl")
    ids43 = [str(s) for s in d43["ids"]]
    o43 = d43["data"]["o"].to_numpy(float) * d43["level"]
    h43 = d43["data"]["h"].to_numpy(float) * d43["level"]
    l43 = d43["data"]["l"].to_numpy(float) * d43["level"]
    c43 = d43["data"]["c"].to_numpy(float) * d43["level"]
    amt43, vol43 = d43["data"]["amt"].to_numpy(float), d43["data"]["vol"].to_numpy(float)
    last43 = c43.copy()
    for t in range(1, len(d43["days"])):
        last43[t] = np.where(np.isnan(last43[t]), last43[t - 1], last43[t])
    with np.errstate(invalid="ignore"):
        sell43 = (o43 > 0) & (amt43 > 0) & (vol43 > 0)
        sell43[1:] &= ~((h43[1:] == l43[1:]) & ((c43[1:] <= last43[:-1] * .905) | np.isnan(last43[:-1])))
    for idx_r, rec in enumerate(raw_halves):
        row = saved_hh.iloc[idx_r]
        i = d43["days"].get_loc(pd.Timestamp(rec["day"]))
        j = ids43.index(rec["stock"])
        check(f"扣訊單第 {idx_r + 1} 筆 {rec['stock']} 當天漲跌", float(row["day_change"]), 100. * (last43[i, j] / last43[i - 1, j] - 1.))
        for h in (1, 5, 20):
            if i + 1 + h < len(d43["days"]):
                s = next((d for d in range(i + 1 + h, len(d43["days"])) if sell43[d, j]), None)
                px = last43[-1, j] if s is None else o43[s, j]
                want_h = 100. * (px / o43[i + 1, j] - 1.)
            else:
                want_h = float("nan")
            check(f"扣訊單第 {idx_r + 1} 筆 {rec['stock']} 後 {h} 日", float(row[f"after_{h}"]), want_h)

    same_b = r("same_as_before")
    check("與第 62、63 輪存檔核對列數", len(same_b), 6)
    check("與第 62、63 輪存檔最大差異", 0., float(same_b.gap.max()))

    out_df = pd.DataFrame(rows)
    out_df.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    return out_df


if __name__ == "__main__":
    a = run(int(sys.argv[1]) if len(sys.argv) > 1 else 2)
    print(a[~a.same].to_string(), f"\n{int(a.same.sum())} of {len(a)} the same")
