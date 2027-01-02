"""Round 65. Should loss-making companies (operating income <= 0) be excluded even when their chart breakout and revenue growth qualify?
Definitions, questions and gates were fixed first in research/lin_round65/design.md before any return of this round was computed.
Quarterly financial tables and statutory deadlines are those of round 58; settings and weekdays are those of round 62. No database writes, nothing official changes."""
import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

import research_lin_round58 as r58
import research_lin_round62 as r62
import research_lin_round63 as r63
import research_lin_round64 as r64

r61, r60, r57, r52 = r62.r61, r62.r60, r62.r57, r62.r52
b43 = r61.b43
FULL, LABEL, SPANS, ALL, NOW = r62.FULL, r62.LABEL, r62.SPANS, r62.ALL, r62.NOW
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round65"
CACHE = r57.CACHE.parent / "lin_round65"
GROUPS = dict(electronics="電子股", others="非電子股")
WHO = r61.WHO                                                               # Q, E2, others
SEED, FAKES, FEW = 65, 1000, 3
AFTER = (5, 20, 40, 60)
KINDS = ("last_q", "four_q")
KIND_NAME = dict(last_q="最新一季本業虧損", four_q="近四季合計本業虧損")
WAYS = dict(now="現行規則", profit="剔除本業虧損股", profit_random="隨便少買一樣多檔")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- quarterly operating income (in NTD, zero lookahead via statutory deadlines) ----------

def single_operating(df):
    """Single-quarter operating income in NTD from official pre-2013 cumulative tables (which are in thousands of NTD); NaN if revenue <= 0 or prior season missing."""
    s = r58.singles(df)
    s = s[s.revenue > 0]
    return (1000. * s.operating).groupby([s.quarter, s.stock]).last().unstack()


def operating_tables():
    """Two tables (quarters x stocks) of operating income in NTD:
    - last_q: single-quarter operating income of the quarter
    - four_q: sum of four consecutive quarters on the same reporting basis"""
    o = pd.read_pickle(r58.CACHE / "official.pkl")
    d = pd.read_pickle(r58.CACHE / "database.pkl")
    g = pd.read_pickle(r58.CACHE / "delisted.pkl").rename(columns=dict(Revenue="revenue", GrossProfit="gross", OperatingIncome="operating"))
    d, g = (x.assign(quarter=pd.PeriodIndex(pd.to_datetime(x.quarter), freq="Q")) for x in (d, g))

    group = single_operating(o[o.table == r58.GROUP])
    alone = single_operating(o[o.table == r58.ALONE])
    filed = o[o.table == r58.GROUP]
    filed_tab = pd.crosstab(pd.PeriodIndex.from_fields(year=filed.year, quarter=filed.season, freq="Q"), filed.stock)

    since_df = d[(d.quarter >= r58.CHANGE) & (d.revenue > 0)]
    since = since_df.groupby([since_df.quarter, since_df.stock]).operating.last().unstack()
    gone_b_df = g[(g.quarter < r58.CHANGE) & (g.revenue > 0)]
    gone_before = gone_b_df.groupby([gone_b_df.quarter, gone_b_df.stock]).operating.last().unstack()
    gone_a_df = g[(g.quarter >= r58.CHANGE) & (g.revenue > 0)]
    gone_after = gone_a_df.groupby([gone_a_df.quarter, gone_a_df.stock]).operating.last().unstack()

    quarters = pd.period_range("2010Q1", max(t.index[-1] for t in (group, alone, since, gone_after) if len(t)), freq="Q")
    stocks = pd.Index(sorted(set().union(*(t.columns for t in (group, alone, since, gone_before, gone_after)))), name="stock")
    group, alone, since, gone_before, gone_after = (t.reindex(index=quarters, columns=stocks) for t in (group, alone, since, gone_before, gone_after))
    filed_2012 = (filed_tab.reindex(index=pd.period_range("2012Q1", "2012Q4", freq="Q"), columns=stocks, fill_value=0) > 0).any(axis=0)
    alone_no_sub = alone.where(np.broadcast_to(~filed_2012.to_numpy(), alone.shape))

    pre_mask = np.broadcast_to((quarters < r58.CHANGE)[:, None], group.shape)
    cons_pre = group.fillna(gone_before).fillna(alone_no_sub)
    cons_post = since.fillna(gone_after)
    cons = cons_pre.where(pre_mask, cons_post)
    solo = alone.where(pre_mask, np.nan)

    last_q = cons.fillna(solo)
    four_q = cons.rolling(4, min_periods=4).sum().fillna(solo.rolling(4, min_periods=4).sum())
    return dict(last_q=last_q, four_q=four_q)


def align_operating(days, ids, tables):
    """Align operating income tables to trading days using the newest quarter whose statutory deadline is strictly before each day."""
    quarters = tables["last_q"].index
    at, _ = r58.newest(days, quarters)
    out = {}
    for k, tab in tables.items():
        arr = tab.reindex(columns=[str(s) for s in ids]).to_numpy(float)[at]
        with np.errstate(invalid="ignore"):
            out[f"known_{k}"] = np.isfinite(arr)
            out[f"loss_{k}"] = np.isfinite(arr) & (arr <= 0.)
    return out


def raw_market(who, key):
    return r57.outside(key) if who == "others" else b43.market(key, b43.STEPS[-1])


def candidate_cells(who, key, tables):
    """All daily candidate stock-evenings: TAIEX above 60-day MA, turnover >= 20M, 12-week breakout + 50-day MA, and revenue growth >= 20%."""
    z = r61.market("others" if who == "others" else "Q", key, NOW, "daily")
    cand = z.above[z.t][:, None] & z.breakout & z.revenue
    aligned = align_operating(z.days[z.t], z.ids, tables)
    after = {f"after_{h}": r52.afterwards(z, h) for h in AFTER}
    if who == "electronics":
        d43 = pd.read_pickle(b43.CACHE / f"{key}.pkl")
        origin_map = {str(s): str(o) for s, o in zip(d43["ids"], d43["origin"])}
        survivor = np.array([origin_map.get(str(s), "ours") != "absent" for s in z.ids], bool)
    else:
        survivor = np.ones(len(z.ids), bool)
    k_idx, j_idx = np.nonzero(cand)
    rows = dict(
        k=k_idx, j=j_idx,
        day=z.days[z.t[k_idx]],
        quarter=z.days[z.t[k_idx]].to_period("Q").astype(str),
        survivor=survivor[j_idx],
    )
    for name in KINDS:
        rows[f"known_{name}"] = aligned[f"known_{name}"][k_idx, j_idx]
        rows[f"profit_{name}"] = np.where(aligned[f"known_{name}"][k_idx, j_idx],
                                          (~aligned[f"loss_{name}"][k_idx, j_idx]).astype(float), np.nan)
    for h in AFTER:
        rows[f"after_{h}"] = after[f"after_{h}"][k_idx, j_idx]
    return pd.DataFrame(rows)


def prepare():
    tables = operating_tables()
    pd.to_pickle(tables, CACHE / "operating_tables.pkl")
    for who in GROUPS:
        for key in LABEL:
            m = raw_market(who, key)
            aligned = align_operating(m.days, m.ids, tables)
            np.savez_compressed(CACHE / f"op_{who}_{key}.npz", ids=np.array(m.ids, str), **aligned)
            candidate_cells(who, key, tables).to_pickle(CACHE / f"cells_{who}_{key}.pkl")
    return [(who, key) for who in GROUPS for key in LABEL]


# ---------- part one: stock-by-stock comparison ----------

def within_evening(v, evening):
    count = np.bincount(evening)
    if v.ndim == 2:
        tot = np.stack([np.bincount(evening, col) for col in v.T], axis=1)
        return v - (tot / count[:, None])[evening]
    return v - (np.bincount(evening, v) / count)[evening]


def quarter_effect(g, col_p, col_y, n_fakes=0, rng=None):
    """Within-evening OLS coefficient of `profit` (1 = profitable, 0 = loss-making) on forward return `col_y` in one quarter."""
    sub = g[g[col_p].notna() & g[col_y].notna()]
    p = sub[col_p].to_numpy(float)
    n_prof, n_loss = int((p == 1.).sum()), int((p == 0.).sum())
    if n_prof < FEW or n_loss < FEW:
        return None
    ev = pd.factorize(sub.k)[0]
    y = sub[col_y].to_numpy(float)
    wp, wy = within_evening(p, ev), within_evening(y, ev)
    denom = float(wp @ wp)
    if denom <= 1e-12:
        return None
    val = float((wp @ wy) / denom)
    fakes = None
    if n_fakes > 0:
        # Shuffle the profit/loss labels across the candidate rows of the quarter
        idx = np.argsort(rng.random((n_fakes, len(p))), axis=1)
        p_mat = p[idx].T                                                    # len(p) x n_fakes
        wp_mat = within_evening(p_mat, ev)
        den_m = (wp_mat * wp_mat).sum(axis=0)
        fakes = np.where(den_m > 1e-12, (wp_mat.T @ wy) / np.where(den_m > 1e-12, den_m, 1.), 0.)
    return dict(quarters_ok=1, profit_n=n_prof, loss_n=n_loss, profit_mean=float(y[p == 1.].mean()),
                loss_mean=float(y[p == 0.].mean()), value=val, fakes=fakes)


def stock_study():
    rows, luck = [], []
    for who in GROUPS:
        df = pd.concat([pd.read_pickle(CACHE / f"cells_{who}_{k}.pkl") for k in LABEL], ignore_index=True)
        variants = [("all", df)] + ([("survivors", df[df.survivor])] if who == "electronics" else [])
        for sample, sub_df in variants:
            for kind in KINDS:
                for h in AFTER:
                    if sample == "survivors" and h != 40:
                        continue
                    is_main = (sample == "all" and h == 40)
                    for qtr, g in sub_df.groupby("quarter"):
                        rng = np.random.default_rng([SEED, 1, list(GROUPS).index(who), KINDS.index(kind), int(qtr[:4]), int(qtr[-1])]) if is_main else None
                        res = quarter_effect(g, f"profit_{kind}", f"after_{h}", FAKES if is_main else 0, rng)
                        if res is None:
                            continue
                        rows.append(dict(who=who, sample=sample, kind=kind, hold=h, quarter=qtr,
                                         profit_n=res["profit_n"], loss_n=res["loss_n"],
                                         profit_mean=res["profit_mean"], loss_mean=res["loss_mean"], value=res["value"]))
                        if is_main:
                            luck.append(dict(who=who, kind=kind, quarter=qtr, value=res["fakes"]))
    q_df = pd.DataFrame(rows)
    save(q_df, "quarters")

    sum_rows = []
    for (who, sample, kind, hold), g in q_df.groupby(["who", "sample", "kind", "hold"], sort=False):
        for p_name, v in [("全部", g), *g.groupby(r52.span_of(g.quarter))]:
            mean_v, low_v, high_v = r63.spread(v.value)
            sum_rows.append(dict(
                who=who, sample=sample, kind=kind, hold=hold, period=p_name,
                quarters=len(v), profit_n=int(v.profit_n.sum()), loss_n=int(v.loss_n.sum()),
                loss_share=100. * float(v.loss_n.sum()) / float((v.profit_n + v.loss_n).sum()),
                profit_mean=float(v.profit_mean.mean()), loss_mean=float(v.loss_mean.mean()),
                value=float(mean_v), low=float(low_v), high=float(high_v),
            ))
    s_df = pd.DataFrame(sum_rows)
    save(s_df, "comparisons")

    main = s_df[(s_df["sample"] == "all") & (s_df.hold == 40) & (s_df.period == "全部")].copy()
    main["side"] = [r63.side(lo, hi, 1) for lo, hi in zip(main.low, main.high)]
    save(main, "claims")

    ans_rows = []
    mx = main.set_index(["kind", "who"]).side
    for kind in KINDS:
        e_side, o_side = str(mx.loc[(kind, "electronics")]), str(mx.loc[(kind, "others")])
        ans_rows.append(dict(kind=kind, electronics=e_side, others=o_side, answer=r63.answer(e_side, o_side)))
    save(pd.DataFrame(ans_rows), "answers")

    fake_rows = []
    for kind in KINDS:
        good = {}
        for who in GROUPS:
            mat = np.stack([r["value"] for r in luck if (r["who"], r["kind"]) == (who, kind)])
            _, lo, _ = r63.spread(mat)
            good[who] = lo > 0
        fake_rows.append(dict(kind=kind, electronics=100. * float(good["electronics"].mean()),
                              others=100. * float(good["others"].mean()),
                              both=100. * float(np.logical_and(good["electronics"], good["others"]).mean())))
    save(pd.DataFrame(fake_rows), "fake")
    save(his_slips(), "his_slips")
    return read("claims"), read("answers"), read("fake"), read("his_slips")


def his_slips():
    """Check how often the stocks he bought in research/lin_round49/slips.csv were loss-making on the evening before purchase."""
    slips = pd.read_csv(OUT.parent / "lin_round49" / "slips.csv", dtype=str, encoding="utf-8-sig")
    buys = slips[slips.act.isin(["buy", "add"])].drop_duplicates(["day", "stock"]).copy()
    tables = pd.read_pickle(CACHE / "operating_tables.pkl")
    m_e = raw_market("electronics", FULL)
    days = m_e.days
    rows = []
    for r in buys.itertuples():
        ts = pd.Timestamp(r.day)
        prev_idx = days.searchsorted(ts, side="left") - 1
        if prev_idx < 0:
            continue
        prev_day = days[prev_idx]
        at, _ = r58.newest(pd.DatetimeIndex([prev_day]), tables["last_q"].index)
        q_per = tables["last_q"].index[at[0]]
        v1 = tables["last_q"].at[q_per, r.stock] if r.stock in tables["last_q"].columns else np.nan
        v4 = tables["four_q"].at[q_per, r.stock] if r.stock in tables["four_q"].columns else np.nan
        rows.append(dict(
            day=r.day, stock=r.stock, name=r.name, act=r.act, report_quarter=str(q_per),
            op_last_q=float(v1) if np.isfinite(v1) else np.nan,
            op_four_q=float(v4) if np.isfinite(v4) else np.nan,
            loss_last_q=bool(np.isfinite(v1) and v1 <= 0.),
            loss_four_q=bool(np.isfinite(v4) and v4 <= 0.),
        ))
    return pd.DataFrame(rows)


# ---------- part two: 500-setting accounts with random same-count control ----------

def settings():
    """The 500 settings of round 62, half dealt `last_q` (250) and half `four_q` (250) at random."""
    z, rng = r62.settings(), np.random.default_rng([SEED, 2])
    kinds = np.array(KINDS)[rng.permutation(np.arange(len(z)) % len(KINDS))]
    return z.assign(kind=kinds)


def op_flags(who, key):
    grp = "others" if who == "others" else "electronics"
    with np.load(CACHE / f"op_{grp}_{key}.npz") as f:
        return {k: f[k] for k in f.files}


def drawn_same(on, many, days, n):
    out = np.zeros(on.shape, bool)
    for d in np.flatnonzero(many):
        u = np.random.default_rng([SEED, 3, int(n), days[d].toordinal()]).random(on.shape[1])
        out[d, np.argsort(np.where(on[d], u, 2.), kind="stable")[:int(many[d])]] = True
    return out


def left_out(z, a, kind, n):
    on = r61.wanted(z)
    losing = on & a[f"loss_{kind}"][z.t]
    return losing, drawn_same(on, losing.sum(axis=1), z.days[z.t], n)


def run_way(m, x):
    return r64.accounts64(m, r62.N, slots=x["slots"], loss=x["stop"] / 100., fall=x["trail"] / 100.,
                          gain_pct=float("inf"), extra_pct=0, use_half=False, use_wide=False)


def trial(case):
    who, key, rows = case
    a, out, grown = op_flags(who, key), [], {}
    for x in rows:
        z = r61.market(who, key, x, r61.DAYS[x["day"]])
        assert (z.ids == a["ids"]).all()
        losing, some = left_out(z, a, x["kind"], x["n"])
        wanted_cnt = int(r61.wanted(z).sum())
        out_cnt = int(losing.sum())
        for way, mask in (("profit", losing), ("profit_random", some)):
            m = r57.narrowed(z, ~mask)
            eq, b = run_way(m, x)
            out.append(
                r52.measure(m, eq, b).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index()
                .assign(who=who, way=way, n=x["n"], account=key, wanted=wanted_cnt, out=out_cnt)
            )
            grown[way, x["n"]] = r52.quarters(m, eq)
    return pd.concat(out, ignore_index=True), who, key, pd.DataFrame(grown)


def check_baseline(case):
    who, key, rows, _ = case
    base = r64.stored_now().query("who == @who")
    out = []
    for x in rows:
        z = r61.market(who, key, x, r61.DAYS[x["day"]])
        eq, b = run_way(z, x)
        out.append(r52.measure(z, eq, b).groupby("segment")[["cagr", "mdd", "entries"]].median().assign(n=x["n"]))
    merged = pd.concat(out).reset_index().merge(base, on=["n", "segment"], suffixes=("", "_old"))
    gap = float(np.max([(merged[k] - merged[f"{k}_old"]).abs().max() for k in ("cagr", "mdd", "entries")]))
    return dict(who=who, account=key, runs=len(merged), gap=gap)


def parts(step=10):
    rows = settings().to_dict("records")
    whole = [(who, k, rows[a:a + step]) for k in list(LABEL)[::-1] for who in WHO for a in range(0, len(rows), step)]
    checks = [(who, k, rows[:10], None) for k in LABEL for who in WHO]
    return whole + checks


def work(case):
    return check_baseline(case) if len(case) == 4 else trial(case)


def everything(workers):
    save(settings()[["n", "day", "kind"]], "settings")
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(work, parts(), chunksize=1))
    save(pd.DataFrame([r for r in done if isinstance(r, dict)]), "same_as_before")
    runs = [r for r in done if not isinstance(r, dict)]
    save(pd.concat([r[0] for r in runs], ignore_index=True), "results")
    for who in WHO:
        pd.concat([pd.concat([r[3] for r in runs if r[1:3] == (who, k)], axis=1).sort_index(axis=1) for k in LABEL]).to_pickle(CACHE / f"quarters_{who}.pkl")


# ---------- judgements and summary ----------

def all_accounts():
    cols = ["who", "way", "n", "segment", "cagr", "mdd", "entries"]
    return pd.concat([read("results")[cols], r64.stored_now()[cols]], ignore_index=True)


def against(d, way, base="now"):
    x = d[d.way.isin([way, base])].pivot(index=["who", "n", "segment"], columns="way", values=["cagr", "mdd", "entries"])
    return pd.DataFrame({k: x[k][way] - x[k][base] for k in ("cagr", "mdd", "entries")}).reset_index()


def growth(who):
    q = pd.read_pickle(CACHE / f"quarters_{who}.pkl")
    if who == "E2":
        old = pd.read_pickle(r63.CACHE / "quarters_E2.pkl")["now"]
    else:
        old = pd.read_pickle(r62.CACHE / f"quarters_{'others' if who == 'others' else 'electronics'}.pkl").xs(ALL, axis=1, level=1)
    return pd.concat([q, pd.concat({"now": old}, axis=1)], axis=1)


def yearly():
    out = []
    for who in WHO:
        g = growth(who).T.groupby(level=0).mean().T
        g = 100. * g.groupby(g.index.str[:4]).sum()
        out.append(g[list(WAYS)].rename_axis("year").reset_index().assign(who=who))
    return pd.concat(out, ignore_index=True)


def gates(d, y):
    rows = []
    a, twin = against(d, "profit"), against(d, "profit", "profit_random")
    mid = a.groupby(["who", "segment"])[["cagr", "mdd"]].median()
    over = twin.groupby(["who", "segment"]).cagr.median()
    for who in ("Q", "E2"):
        x, g = a[(a.who == who) & (a.segment == FULL)].cagr, y[y.who == who]
        p = r61.flipped(g.profit - g.now)
        checks = (
            ("大多數數字都賺更多", 100. * float((x > r61.EPS).mean()), lambda v: v >= r61.SHARE),
            ("三個時期都沒有少賺", min(float(mid.cagr[who, s]) for s in SPANS), lambda v: v >= -r61.EPS),
            ("回檔沒有變深", min(float(mid.mdd[who, s]) for s in SPANS), lambda v: v >= -r61.DEEPER - r61.EPS),
            ("不是碰巧", 100. * p, lambda v: v < 100. * r61.SURE),
            ("換一群股票也有用", min(float(mid.cagr["others", s]) for s in ("2012-16", FULL)), lambda v: v > r61.EPS),
            ("贏過隨便挑", min(float(over[who, s]) for s in ("2012-16", FULL)), lambda v: v > r61.EPS),
        )
        rows += [dict(who=who, gate=name, value=val, passed=bool(fn(val))) for name, val, fn in checks]
    return pd.DataFrame(rows)


def middles(d):
    out = []
    for way, base in (("profit", "now"), ("profit_random", "now"), ("profit", "profit_random")):
        a = against(d, way, base)
        g = a.groupby(["who", "segment"], sort=False)
        out.append(g[["cagr", "mdd", "entries"]].median().assign(
            better=100. * g.cagr.apply(lambda v: (v > r61.EPS).mean())
        ).reset_index().assign(way=way, base=base))
    return pd.concat(out, ignore_index=True)


def by_kind(d, z):
    out = []
    for way, base in (("profit", "now"), ("profit", "profit_random")):
        a = against(d, way, base).merge(z[["n", "kind"]], on="n")
        g = a.groupby(["who", "segment", "kind"], sort=False)[["cagr", "mdd"]].median().reset_index()
        out.append(g.assign(way=way, base=base))
    return pd.concat(out, ignore_index=True)


def touched(res, z):
    x = res[res.way == "profit"].drop_duplicates(["who", "n", "account"]).merge(z[["n", "kind"]], on="n")
    x = x.assign(left=100. * x["out"] / x.wanted)
    all_k = x.groupby(["who", "account"], as_index=False)[["wanted", "left"]].mean().assign(kind="all")
    by_k = x.groupby(["who", "account", "kind"], as_index=False)[["wanted", "left"]].mean()
    return pd.concat([all_k, by_k], ignore_index=True)


def second():
    d, y, z = all_accounts(), yearly(), settings()
    save(y, "years")
    save(gates(d, y), "gates")
    save(middles(d), "against")
    save(by_kind(d, z), "by_kind")
    save(touched(read("results"), z), "touched")
    return read("gates"), read("against"), read("by_kind"), read("touched"), read("same_as_before")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["prepare", "stocks", "accounts", "summary"])
    p.add_argument("--workers", type=int, default=2)
    a = p.parse_args()
    for folder in (OUT, CACHE):
        folder.mkdir(parents=True, exist_ok=True)
    if a.stage == "prepare":
        print(prepare())
    elif a.stage == "stocks":
        for x in stock_study():
            print(x.round(3).to_string(index=False), "\n")
    elif a.stage == "accounts":
        everything(a.workers)
    else:
        for x in second():
            print(x.round(3).to_string(index=False), "\n")
