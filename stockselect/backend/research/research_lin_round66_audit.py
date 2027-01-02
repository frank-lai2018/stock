"""Independent check of round 66: actual unadjusted daily share prices (turnover / volume) and 20-day rolling turnovers are rebuilt from raw price archives,
cross-checked against raw unadjusted close/high/low CSV files, and every stock-by-stock explicit-dummy regression, permutation false-positive rate, his member buy slips,
sampled 500-setting accounts with random same-count deletions, yearly growth, all 12 gates and every summary table are worked out again without importing the programs
of rounds 52, 57, 60, 61, 62, 63, 64, 65 and 66.
Run:  python -X utf8 -W ignore research_lin_round66_audit.py [workers]"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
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

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from stock_paths import DATA_DIR

from research_lin_round51_audit import critical
from research_lin_round52_audit import summary
from research_lin_round56_audit import bars
from research_lin_round60_audit import FULL, KEYS, PERIODS, middle, seen, share
from research_lin_round61_audit import company
from research_lin_round62_audit import dealt
from research_lin_round64_audit import books_64

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round66", HERE / ".local"
GROUPS, WHO = ("electronics", "others"), ("Q", "E2", "others")
WAYS = ("now", "no_low", "no_low_random")
FLOORS, CUTS, CLAIMS = (20, 30, 50), (20, 30, 50, 100), ("above_30", "double")
SPANS, AFTER = (*PERIODS, FULL), (5, 20, 40, 60)
SAMPLE_STOCKS = ("2330", "2454", "3105", "8069", "1101", "2603")
SEED, FAKES, FEW, EVERY = 66, 1000, 3, 50


# ---------- settings ----------

def sets():
    base = dealt()
    rng = np.random.default_rng([SEED, 2])
    floors = [FLOORS[k % len(FLOORS)] for k in rng.permutation(500)]
    return {n: x | dict(floor=int(fl)) for (n, x), fl in zip(base.items(), floors)}


# ---------- independent unadjusted daily prices and 20-day turnovers ----------

@lru_cache(maxsize=4)
def raw_price_and_amt20(grp, key):
    """Return (days, ids, price_matrix, amt20_matrix) directly from raw bars archives."""
    a = company("Q" if grp == "electronics" else "others", key)
    b = bars(key, grp)
    ids_a = [str(s) for s in a["ids"]]
    if grp == "electronics":
        assert b.ids == ids_a
        amt, vol = b.amt, b.vol
    else:
        pos = {s: idx for idx, s in enumerate(b.ids)}
        at = [pos[s] for s in ids_a]
        amt, vol = b.amt[:, at], b.vol[:, at]
    assert (b.days == a["days"]).all()

    T, J = amt.shape
    px = np.full((T, J), np.nan)
    ok = np.isfinite(amt) & np.isfinite(vol) & (amt > 0.) & (vol > 0.)
    px[ok] = amt[ok] / vol[ok]

    amt20 = np.full((T, J), np.nan)
    fin = np.isfinite(amt)
    z_amt = np.where(fin, amt, 0.)
    c_val = np.vstack([np.zeros((1, J)), np.cumsum(z_amt, axis=0)])
    c_cnt = np.vstack([np.zeros((1, J), int), np.cumsum(fin.astype(int), axis=0)])
    win_cnt = c_cnt[20:] - c_cnt[:-20]
    win_sum = c_val[20:] - c_val[:-20]
    amt20[19:] = np.where(win_cnt == 20, win_sum / 20., np.nan)
    return a["days"], ids_a, px, amt20


def check_raw_csv_prices():
    days_e, ids_e, px_e, _ = raw_price_and_amt20("electronics", FULL)
    days_o, ids_o, px_o, _ = raw_price_and_amt20("others", FULL)
    out = {}
    for s in SAMPLE_STOCKS:
        path = Path(DATA_DIR) / s / f"{s}_adj.csv"
        if not path.exists():
            continue
        if s in ids_e:
            days, px_col = days_e, px_e[:, ids_e.index(s)]
        else:
            days, px_col = days_o, px_o[:, ids_o.index(s)]
        d_map = {d.strftime("%Y-%m-%d"): px_col[i] for i, d in enumerate(days) if math.isfinite(px_col[i])}
        inside_cnt, diffs = 0, []
        with open(path, encoding="utf-8-sig", newline="") as f:
            for rec in csv.DictReader(f):
                dt = rec["date"][:10]
                if dt not in d_map:
                    continue
                cl = float(rec["close"] or 0.)
                lo = float(rec["low"] or 0.)
                hi = float(rec["high"] or 0.)
                v = float(d_map[dt])
                if cl <= 0. or not math.isfinite(v):
                    continue
                if lo * .999 <= v <= hi * 1.001:
                    inside_cnt += 1
                diffs.append(abs(v / cl - 1.) * 100.)
        n_d = len(diffs)
        out[s] = (n_d, 100. * inside_cnt / n_d, float(np.median(diffs)), float(max(diffs)))
    return out


# ---------- part one: candidate cells and explicit dummy-column regressions ----------

def build_candidates(case):
    grp, key = case
    a = company("Q" if grp == "electronics" else "others", key)
    days, ids, px_all, amt20_all = raw_price_and_amt20(grp, key)
    on = np.ones(len(a["t"]), bool)
    f = lambda name: a[name][on]
    pool = f("base") & f("amount_20") & f("line_known_50") & f("weeks_known_12")
    breakout = pool & f("line_50") & f("weeks_12") & f("rises")
    revenue = f("growth_20")
    px_ev = px_all[a["t"]]
    a20_ev = amt20_all[a["t"]]
    cand = a["above_60"][a["t"]][:, None] & breakout & revenue & np.isfinite(px_ev) & (px_ev > 0.) & np.isfinite(a20_ev) & (a20_ev > 0.)

    T, J = len(days), len(ids)
    next_sale = np.full((T, J), T, int)
    for t in range(T - 1, -1, -1):
        next_sale[t] = np.where(a["sell"][t], t, next_sale[t + 1] if t + 1 < T else T)

    rows = []
    for k, j in np.argwhere(cand):
        i = int(a["t"][k])
        d_ts = days[i]
        aft = {}
        for h in AFTER:
            if i + 1 + h < T:
                s = next_sale[i + 1 + h, j]
                exit_px = a["last"][-1, j] if s == T else a["o"][s, j]
                aft[f"after_{h}"] = 100. * (exit_px / a["o"][i + 1, j] - 1.)
            else:
                aft[f"after_{h}"] = math.nan
        rows.append(dict(
            k=int(k), j=int(j), day=d_ts, quarter=f"{d_ts.year}Q{d_ts.quarter}",
            price=float(px_ev[k, j]), size=math.log(float(a20_ev[k, j])), **aft,
        ))
    return grp, key, pd.DataFrame(rows)


def ols_explicit_dummies(g, kind, cut, col_y, controlled, n_fakes=0, rng=None):
    sub = g[g[col_y].notna()]
    if len(sub) < 2 * FEW:
        return None
    px = sub.price.to_numpy(float)
    if kind == "double":
        f = np.log2(px)
        high_n, low_n = int((px >= 30.).sum()), int((px < 30.).sum())
    else:
        flag = px >= float(cut)
        high_n, low_n = int(flag.sum()), int((~flag).sum())
        if high_n < FEW or low_n < FEW:
            return None
        f = flag.astype(float)

    ks = sub.k.to_numpy(int)
    uniq_k = np.unique(ks)
    D = (ks[:, None] == uniq_k[None, :]).astype(float)
    if controlled:
        s = sub["size"].to_numpy(float) - float(sub["size"].mean())
        Z = np.column_stack([D, s, s * s])
    else:
        Z = D

    y = sub[col_y].to_numpy(float)
    fy = np.column_stack([f, y])
    coef, *_ = np.linalg.lstsq(Z, fy, rcond=None)
    res = fy - Z @ coef
    rf, ry = res[:, 0], res[:, 1]
    den = float(rf @ rf)
    if den <= 1e-12:
        return None
    val = float((rf @ ry) / den)
    c_ref = float(cut or 30.)
    hi_m = float(y[px >= c_ref].mean()) if (px >= c_ref).any() else math.nan
    lo_m = float(y[px < c_ref].mean()) if (px < c_ref).any() else math.nan

    fakes = None
    if n_fakes > 0:
        idx = np.argsort(rng.random((n_fakes, len(f))), axis=1)
        f_mat = f[idx].T
        c_m, *_ = np.linalg.lstsq(Z, f_mat, rcond=None)
        rf_m = f_mat - Z @ c_m
        den_m = (rf_m * rf_m).sum(axis=0)
        fakes = np.where(den_m > 1e-12, (rf_m.T @ ry) / np.where(den_m > 1e-12, den_m, 1.), 0.)
    return high_n, low_n, hi_m, lo_m, val, fakes


def all_specs():
    out = [("above_30", "cut", 30, 40, True, True), ("double", "double", 0, 40, True, True)]
    out += [(f"above_{c}", "cut", c, 40, True, False) for c in CUTS if c != 30]
    out += [("above_30", "cut", 30, h, True, False) for h in AFTER if h != 40]
    out += [("double", "double", 0, h, True, False) for h in AFTER if h != 40]
    out += [("raw_30", "cut", 30, 40, False, False), ("raw_double", "double", 0, 40, False, False)]
    return out


# ---------- part two: sampled 500-setting accounts ----------

def pick_random(on, many, days, n):
    out = np.zeros(on.shape, bool)
    for d in np.flatnonzero(many):
        u = np.random.default_rng([SEED, 3, int(n), days[d].toordinal()]).random(on.shape[1])
        out[d, np.argsort(np.where(on[d], u, 2.), kind="stable")[:int(many[d])]] = True
    return out


def audit_account(case):
    who, key, n, x = case
    grp = "others" if who == "others" else "electronics"
    m = seen(company(who, key), x, who == "E2", x["day"])
    _, ids_p, px_all, _ = raw_price_and_amt20(grp, key)
    assert [str(s) for s in m.ids] == ids_p
    wanted = m.ok & m.above[m.t][:, None]
    px_ev = px_all[m.t]
    with np.errstate(invalid="ignore"):
        low_px = wanted & np.isfinite(px_ev) & (px_ev < float(x["floor"]))
    some = pick_random(wanted, low_px.sum(axis=1), m.days[m.t], n)
    quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
    ends = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])]
    x_plain = x | dict(gain=float("inf"), extra=0)
    out = {}
    for way, drop in (("no_low", low_px), ("no_low_random", some)):
        m_sub = seen(company(who, key), x, who == "E2", x["day"])
        m_sub.ok = m.ok & ~drop
        curves, counts, *_ = books_64(m_sub, x_plain, "now")
        level = np.log(curves[:, [m.t0 - 1, *ends]]).mean(axis=0)
        spans = {p: np.median(v, axis=1) for p, v in summary(m_sub, curves, counts).items()}
        out[way] = (spans, pd.Series(np.diff(level), index=quarter[ends]), int(wanted.sum()), int(low_px.sum()))
    return (who, key, n), out


def spread_of(vals):
    v = np.asarray(vals, float)
    n = v.shape[0]
    mean = v.mean(axis=0)
    half = critical(n - 1, .01) * v.std(axis=0, ddof=1) / math.sqrt(n)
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
    bad_sets = sum(int(st.loc[n, "day"]) != own[n]["day"] or int(st.loc[n, "floor"]) != own[n]["floor"] for n in own)
    check("設定表星期幾與低價門檻不同的組數", 0, bad_sets)

    # 2. Direct check of price_{grp}_{key}.npz and price_check.csv
    for grp in GROUPS:
        for key in KEYS:
            _, ids_m, px_m, _ = raw_price_and_amt20(grp, key)
            with np.load(LOCAL / "lin_round66" / f"price_{grp}_{key}.npz") as f:
                ids_p = [str(s) for s in f["ids"]]
                px_p = f["price"]
            check(f"實際股價快取 {grp} {key} 股票數", len(ids_p), len(ids_m))
            check(f"實際股價快取 {grp} {key} 空值位置不符格數", 0, int((np.isnan(px_p) != np.isnan(px_m)).sum()))
            fin = np.isfinite(px_m)
            max_rel = float((np.abs(px_p[fin] - px_m[fin]) / np.maximum(1., np.abs(px_m[fin]))).max())
            check(f"實際股價快取 {grp} {key} 最大相對誤差", 0., max_rel, 1e-12)

    pchk = r("price_check", dtype=dict(stock=str)).set_index("stock")
    mine_pchk = check_raw_csv_prices()
    check("未還原股價抽查股票數", len(pchk), len(mine_pchk))
    for s, (n_d, in_hl, med_d, max_d) in mine_pchk.items():
        row = pchk.loc[s]
        check(f"股價抽查 {s} 天數", int(row["days"]), n_d)
        check(f"股價抽查 {s} 落於高低價內比例", float(row["inside_hl_pct"]), in_hl)
        check(f"股價抽查 {s} 收盤差距中位數", float(row["median_diff_pct"]), med_d)
        check(f"股價抽查 {s} 收盤最大差距", float(row["max_diff_pct"]), max_d)

    # 3. Parallel execution of Part 1 candidates and Part 2 sampled accounts
    cand_cases = [(grp, key) for grp in GROUPS for key in KEYS]
    acc_cases = [(who, key, n, own[n]) for key in KEYS[::-1] for who in WHO for n in list(own)[::EVERY]]
    with ProcessPoolExecutor(workers) as pool:
        f_cands = [pool.submit(build_candidates, c) for c in cand_cases]
        done_acc = list(pool.map(audit_account, acc_cases, chunksize=1))
        done_cands = [f.result() for f in f_cands]

    # 4. Verify Part 1: quarters, comparisons, claims, answers, fake, his_prices, his_summary
    cand_by_grp = {grp: pd.concat([df for w, _, df in done_cands if w == grp], ignore_index=True) for grp in GROUPS}
    mine_q, luck = [], []
    specs = all_specs()
    for grp in GROUPS:
        df = cand_by_grp[grp]
        for name, kind, cut, h, ctrl, is_claim in specs:
            for qtr, g in df.groupby("quarter"):
                rng = np.random.default_rng([SEED, 1, GROUPS.index(grp), CLAIMS.index(name), int(qtr[:4]), int(qtr[-1])]) if is_claim else None
                res = ols_explicit_dummies(g, kind, cut, f"after_{h}", ctrl, FAKES if is_claim else 0, rng)
                if res is None:
                    continue
                hi_n, lo_n, hi_m, lo_m, val, fakes = res
                mine_q.append(dict(who=grp, name=name, kind=kind, cut=cut, hold=h, controlled=ctrl, quarter=qtr,
                                   high_n=hi_n, low_n=lo_n, high_mean=hi_m, low_mean=lo_m, value=val))
                if is_claim:
                    luck.append((grp, name, fakes))
    mine_q_df = pd.DataFrame(mine_q)
    saved_q = r("quarters")
    check("逐季個股比較表列數", len(saved_q), len(mine_q_df))
    mq = saved_q.merge(mine_q_df, on=["who", "name", "kind", "cut", "hold", "controlled", "quarter"], suffixes=("", "_mine"))
    check("逐季個股比較表對齊列數", len(mq), len(saved_q))
    for col in ("high_n", "low_n", "high_mean", "low_mean", "value"):
        check(f"逐季個股比較表 {col} 最大差異", 0., float((mq[col] - mq[f"{col}_mine"]).abs().max()), 1e-6)

    saved_comp = r("comparisons").set_index(["who", "name", "kind", "cut", "hold", "controlled", "period"])
    comp_cnt = 0
    for (grp, name, kind, cut, h, ctrl), g in mine_q_df.groupby(["who", "name", "kind", "cut", "hold", "controlled"], sort=False):
        for p_name, v in [("全部", g), *[(p, g[[span_label(q_) == p for q_ in g.quarter]]) for p in PERIODS]]:
            if not len(v):
                continue
            comp_cnt += 1
            mv, lv, hv = spread_of(v.value.to_numpy(float))
            row = saved_comp.loc[(grp, name, kind, cut, h, ctrl, p_name)]
            if abs(float(row["value"]) - float(mv)) > 1e-6 or abs(float(row["low"]) - float(lv)) > 1e-6 or abs(float(row["high"]) - float(hv)) > 1e-6:
                check(f"比較表 {grp} {name} {h} {ctrl} {p_name}", float(row["value"]), float(mv))
    check("比較表總列數", len(saved_comp), comp_cnt)

    saved_claims = r("claims").set_index(["name", "who"])
    saved_ans = r("answers").set_index("claim")
    for c_name, kind, cut in (("above_30", "cut", 30), ("double", "double", 0)):
        sides = {}
        for grp in GROUPS:
            row = saved_comp.loc[(grp, c_name, kind, cut, 40, True, "全部")]
            s = side_of(float(row["low"]), float(row["high"]))
            sides[grp] = s
            check(f"主判定 {c_name} {grp} 差距", float(saved_claims.loc[(c_name, grp), "value"]), float(row["value"]))
            check(f"主判定 {c_name} {grp} 方向", str(saved_claims.loc[(c_name, grp), "side"]), s)
        check(f"主判定 {c_name} 總結論", str(saved_ans.loc[c_name, "answer"]), answer_of(sides["electronics"], sides["others"]))

    saved_fake = r("fake").set_index("claim")
    for c_name in CLAIMS:
        good = {}
        for grp in GROUPS:
            mat = np.stack([fk for g_w, nm, fk in luck if (g_w, nm) == (grp, c_name)])
            _, lo_m, _ = spread_of(mat)
            good[grp] = lo_m > 0
            check(f"假世界 {c_name} {grp} 誤判率", float(saved_fake.loc[c_name, grp]), 100. * float(good[grp].mean()))
        both_rate = 100. * float(np.logical_and(good["electronics"], good["others"]).mean())
        check(f"假世界 {c_name} 兩群皆對誤判率", float(saved_fake.loc[c_name, "both"]), both_rate)
        check(f"假世界 {c_name} 兩群皆對不超過 1%", 1, int(both_rate <= 1.0 + 1e-9))

    saved_hp = r("his_prices", dtype=dict(stock=str))
    saved_hs = r("his_summary").set_index("group")
    with open(HERE / "research" / "lin_round49" / "slips.csv", encoding="utf-8-sig", newline="") as f:
        raw_buys, seen_keys = [], set()
        for rec in csv.DictReader(f):
            if rec["act"] in ("buy", "add") and (rec["day"], rec["stock"]) not in seen_keys:
                seen_keys.add((rec["day"], rec["stock"]))
                raw_buys.append(rec)
    days_e, ids_e, px_e, _ = raw_price_and_amt20("electronics", FULL)
    days_o, ids_o, px_o, _ = raw_price_and_amt20("others", FULL)
    check("扣訊單買進筆數", len(saved_hp), len(raw_buys))
    mine_hp = []
    max_hp_diff = 0.
    for idx_s, rec in enumerate(raw_buys):
        s = rec["stock"]
        days_s, px_col = (days_e, px_e[:, ids_e.index(s)]) if s in ids_e else (days_o, px_o[:, ids_o.index(s)])
        ts = pd.Timestamp(rec["day"])
        i = days_s.get_loc(ts) if ts in days_s else days_s.searchsorted(ts, side="right") - 1
        px_v = float(px_col[i])
        if not math.isfinite(px_v):
            valid = np.flatnonzero(np.isfinite(px_col[:i + 1]))
            px_v = float(px_col[valid[-1]]) if len(valid) else math.nan
        mine_hp.append(px_v)
        max_hp_diff = max(max_hp_diff, abs(float(saved_hp.iloc[idx_s]["price"]) - px_v))
    check("扣訊單買進當日實際股價最大差異", 0., max_hp_diff, 1e-6)

    cands_full = [df for grp, key, df in done_cands if (grp, key) == ("electronics", FULL)][0]
    first_ts = pd.Timestamp(min(rec["day"] for rec in raw_buys))
    pools = dict(
        his_slips=np.array([v for v in mine_hp if math.isfinite(v)], float),
        candidates_2025_26=cands_full[cands_full.day >= first_ts].price.to_numpy(float),
        candidates_2017_26=cands_full.price.to_numpy(float),
    )
    for tag, arr in pools.items():
        row = saved_hs.loc[tag]
        check(f"股價分布 {tag} 筆數", int(row["count"]), len(arr))
        check(f"股價分布 {tag} 中位數", float(row["median"]), float(np.median(arr)))
        check(f"股價分布 {tag} 不到 30 元比例", float(row["under_30"]), 100. * float((arr < 30.).mean()))
        check(f"股價分布 {tag} 100 元以上比例", float(row["over_100"]), 100. * float((arr >= 100.).mean()))

    # 5. Verify Part 2: sampled accounts, quarters, years, gates, against, by_floor, touched, same_as_before
    res = r("results")
    check("帳戶結果表列數", len(res), 500 * 3 * 2 * 4)
    res_idx = res.set_index(["who", "way", "n", "segment"]).sort_index()
    q_growth = {who: pd.read_pickle(LOCAL / "lin_round66" / f"quarters_{who}.pkl") for who in WHO}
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
    for way, base in (("no_low", "now"), ("no_low_random", "now"), ("no_low", "no_low_random")):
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
        cagr_full = [acc_map[who, "no_low", n, FULL][0] - acc_map[who, "now", n, FULL][0] for n in own]
        min_era = min(middle(acc_map[who, "no_low", n, p_][0] - acc_map[who, "now", n, p_][0] for n in own) for p_ in PERIODS)
        min_mdd = min(middle(acc_map[who, "no_low", n, p_][1] - acc_map[who, "now", n, p_][1] for n in own) for p_ in PERIODS)
        yr_diffs = [by_year[who][yr]["no_low"] - by_year[who][yr]["now"] for yr in sorted(by_year[who])]
        p_flip = 100. * sum(sum(s * v for s, v in zip(signs, yr_diffs)) >= sum(yr_diffs) - 1e-10
                            for signs in itertools.product((1, -1), repeat=15)) / (2 ** 15)
        min_other = min(middle(acc_map["others", "no_low", n, p_][0] - acc_map["others", "now", n, p_][0] for n in own) for p_ in ("2012-16", FULL))
        min_twin = min(middle(acc_map[who, "no_low", n, p_][0] - acc_map[who, "no_low_random", n, p_][0] for n in own) for p_ in ("2012-16", FULL))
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

    saved_bf = r("by_floor").set_index(["way", "base", "who", "segment", "floor"])
    check("依門檻分組表列數", len(saved_bf), 2 * 3 * 4 * 3)
    for way, base in (("no_low", "now"), ("no_low", "no_low_random")):
        for who in WHO:
            for p_name in SPANS:
                for fl in FLOORS:
                    c_vals = [acc_map[who, way, n, p_name][0] - acc_map[who, base, n, p_name][0] for n in own if own[n]["floor"] == fl]
                    m_vals = [acc_map[who, way, n, p_name][1] - acc_map[who, base, n, p_name][1] for n in own if own[n]["floor"] == fl]
                    row = saved_bf.loc[(way, base, who, p_name, fl)]
                    check(f"門檻 {way}-{base} {who} {p_name} {fl} cagr", float(row["cagr"]), middle(c_vals))
                    check(f"門檻 {way}-{base} {who} {p_name} {fl} mdd", float(row["mdd"]), middle(m_vals))

    saved_tc = r("touched").set_index(["who", "account", "floor"])
    check("剔除比例表列數", len(saved_tc), 3 * 2 * 4)
    uniq = res[res.way == "no_low"].drop_duplicates(["who", "n", "account"])
    for (who, acct), g in uniq.groupby(["who", "account"]):
        row0 = saved_tc.loc[(who, acct, 0)]
        check(f"剔除表 {who} {acct} 全部 wanted", float(row0["wanted"]), float(g.wanted.mean()))
        check(f"剔除表 {who} {acct} 全部 left", float(row0["left"]), float((100. * g["out"] / g.wanted).mean()))
        for fl in FLOORS:
            sub = g[g.n.map(lambda n_: own[int(n_)]["floor"] == fl)]
            row_f = saved_tc.loc[(who, acct, fl)]
            check(f"剔除表 {who} {acct} {fl} 元 left", float(row_f["left"]), float((100. * sub["out"] / sub.wanted).mean()))

    same_b = r("same_as_before")
    check("與前輪存檔核對列數", len(same_b), 6)
    check("與前輪存檔最大差異", 0., float(same_b.gap.max()))

    out_df = pd.DataFrame(rows)
    out_df.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    return out_df


if __name__ == "__main__":
    a = run(int(sys.argv[1]) if len(sys.argv) > 1 else 2)
    print(a[~a.same].to_string(), f"\n{int(a.same.sum())} of {len(a)} the same")
