"""Round 66. Are higher-priced stocks better supported by institutions, and does excluding low-priced penny/copper stocks help?
Definitions, questions and gates were fixed first in research/lin_round66/design.md before any return of this round was computed.
Actual unadjusted daily share price is daily turnover divided by daily share volume; settings and weekdays are those of round 62. No database writes, nothing official changes."""
import argparse
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from stock_paths import DATA_DIR

import research_lin_round62 as r62
import research_lin_round63 as r63
import research_lin_round64 as r64

r61, r60, r57, r52 = r62.r61, r62.r60, r62.r57, r62.r52
b43 = r61.b43
FULL, LABEL, SPANS, ALL, NOW = r62.FULL, r62.LABEL, r62.SPANS, r62.ALL, r62.NOW
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round66"
CACHE = r57.CACHE.parent / "lin_round66"
GROUPS = dict(electronics="電子股", others="非電子股")
WHO = r61.WHO                                                               # Q, E2, others
SEED, FAKES, FEW = 66, 1000, 3
AFTER = (5, 20, 40, 60)
FLOORS = (20, 30, 50)
CUTS = (20, 30, 50, 100)
CLAIMS = ("above_30", "double")
WAYS = dict(now="現行規則", no_low="不買低價股", no_low_random="隨便少買一樣多檔")
SAMPLE_STOCKS = ("2330", "2454", "3105", "8069", "1101", "2603")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- unadjusted daily share price (NTD / share) ----------

def raw_market(who, key):
    return r57.outside(key) if who == "others" else b43.market(key, b43.STEPS[-1])


def unadjusted_price(m):
    """Actual unadjusted daily average price (NTD/share) = daily amount (NTD) / daily volume (shares)."""
    amt = m.b.amt.to_numpy(float)
    vol = m.b.vol.to_numpy(float)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where((amt > 0.) & (vol > 0.), amt / vol, np.nan)


def verify_raw_prices():
    """Cross-check `amount / volume` against raw unadjusted open/high/low/close in `<DATA_DIR>/<stock>/<stock>_adj.csv`."""
    m_e, m_o = raw_market("electronics", FULL), raw_market("others", FULL)
    p_e, p_o = unadjusted_price(m_e), unadjusted_price(m_o)
    rows = []
    for s in SAMPLE_STOCKS:
        path = Path(DATA_DIR) / s / f"{s}_adj.csv"
        if not path.exists():
            continue
        m, p = (m_e, p_e) if s in m_e.ids else (m_o, p_o)
        j = list(m.ids).index(s)
        mine = pd.Series(p[:, j], index=m.days, name="vwap").dropna()
        raw = pd.read_csv(path, parse_dates=["date"]).set_index("date")
        raw = raw.loc[raw.index.intersection(mine.index)]
        v = mine.loc[raw.index].to_numpy(float)
        lo, hi, cl = raw["low"].to_numpy(float), raw["high"].to_numpy(float), raw["close"].to_numpy(float)
        ok = (cl > 0) & np.isfinite(v)
        v, lo, hi, cl = v[ok], lo[ok], hi[ok], cl[ok]
        inside = float(((v >= lo * .999) & (v <= hi * 1.001)).mean()) * 100.
        rel = np.abs(v / cl - 1.) * 100.
        rows.append(dict(stock=s, days=int(ok.sum()), inside_hl_pct=inside,
                         median_diff_pct=float(np.median(rel)), max_diff_pct=float(rel.max())))
    return pd.DataFrame(rows)


def candidate_cells(who, key):
    """All daily candidate stock-evenings (TAIEX > 60d MA, turnover >= 20M, 12w breakout + 50d MA, revenue >= 20%) with actual price and log 20d turnover."""
    m = raw_market(who, key)
    z = r61.market("others" if who == "others" else "Q", key, NOW, "daily")
    assert list(m.ids) == list(z.ids) and (m.days == z.days).all()
    px = unadjusted_price(m)[z.t]
    amt20 = m.b.amt.rolling(20).mean().to_numpy(float)[z.t]
    cand = z.above[z.t][:, None] & z.breakout & z.revenue & np.isfinite(px) & (px > 0.) & np.isfinite(amt20) & (amt20 > 0.)
    after = {f"after_{h}": r52.afterwards(z, h) for h in AFTER}
    k_idx, j_idx = np.nonzero(cand)
    out = dict(
        k=k_idx, j=j_idx,
        day=z.days[z.t[k_idx]],
        quarter=z.days[z.t[k_idx]].to_period("Q").astype(str),
        price=px[k_idx, j_idx],
        size=np.log(amt20[k_idx, j_idx]),
    )
    for h in AFTER:
        out[f"after_{h}"] = after[f"after_{h}"][k_idx, j_idx]
    return pd.DataFrame(out)


def prepare():
    for who in GROUPS:
        for key in LABEL:
            m = raw_market(who, key)
            np.savez_compressed(CACHE / f"price_{who}_{key}.npz", ids=np.array(m.ids, str), price=unadjusted_price(m))
            candidate_cells(who, key).to_pickle(CACHE / f"cells_{who}_{key}.pkl")
    save(verify_raw_prices(), "price_check")
    return [(who, key) for who in GROUPS for key in LABEL]


# ---------- part one: stock-by-stock regressions ----------

def within_evening(v, evening):
    count = np.bincount(evening)
    if v.ndim == 2:
        tot = np.stack([np.bincount(evening, col) for col in v.T], axis=1)
        return v - (tot / count[:, None])[evening]
    return v - (np.bincount(evening, v) / count)[evening]


def residualize(v, evening, z_ctrl):
    wv = within_evening(v, evening)
    if z_ctrl is None:
        return wv
    inv = np.linalg.pinv(z_ctrl.T @ z_ctrl)
    return wv - z_ctrl @ (inv @ (z_ctrl.T @ wv))


def quarter_reg(g, kind, cut, col_y, use_ctrl=True, n_fakes=0, rng=None):
    """Within-evening regression of forward return `col_y` on `price >= cut` (or `log2(price)`), optionally controlling for log(20d turnover) and its square."""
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

    ev = pd.factorize(sub.k)[0]
    y = sub[col_y].to_numpy(float)
    if use_ctrl:
        s = sub["size"].to_numpy(float) - sub["size"].mean()
        z_ctrl = within_evening(np.column_stack([s, s * s]), ev)
        inv = np.linalg.pinv(z_ctrl.T @ z_ctrl)
        ry = within_evening(y, ev)
        ry = ry - z_ctrl @ (inv @ (z_ctrl.T @ ry))
        wf = within_evening(f, ev)
        rf = wf - z_ctrl @ (inv @ (z_ctrl.T @ wf))
    else:
        z_ctrl = inv = None
        ry = within_evening(y, ev)
        rf = within_evening(f, ev)

    den = float(rf @ rf)
    if den <= 1e-12:
        return None
    val = float((rf @ ry) / den)
    high_mean = float(y[px >= float(cut or 30.)].mean()) if (px >= float(cut or 30.)).any() else np.nan
    low_mean = float(y[px < float(cut or 30.)].mean()) if (px < float(cut or 30.)).any() else np.nan

    fakes = None
    if n_fakes > 0:
        idx = np.argsort(rng.random((n_fakes, len(f))), axis=1)
        f_mat = f[idx].T                                                    # len(f) x n_fakes
        wf_m = within_evening(f_mat, ev)
        rf_m = wf_m - z_ctrl @ (inv @ (z_ctrl.T @ wf_m)) if use_ctrl else wf_m
        den_m = (rf_m * rf_m).sum(axis=0)
        fakes = np.where(den_m > 1e-12, (rf_m.T @ ry) / np.where(den_m > 1e-12, den_m, 1.), 0.)
    return dict(high_n=high_n, low_n=low_n, high_mean=high_mean, low_mean=low_mean, value=val, fakes=fakes)


def all_specs():
    """(name, kind, cut, hold, controlled, is_claim)"""
    out = [("above_30", "cut", 30, 40, True, True), ("double", "double", 0, 40, True, True)]
    out += [(f"above_{c}", "cut", c, 40, True, False) for c in CUTS if c != 30]
    out += [(f"above_30", "cut", 30, h, True, False) for h in AFTER if h != 40]
    out += [("double", "double", 0, h, True, False) for h in AFTER if h != 40]
    out += [("raw_30", "cut", 30, 40, False, False), ("raw_double", "double", 0, 40, False, False)]
    return out


def stock_study():
    rows, luck = [], []
    specs = all_specs()
    for who in GROUPS:
        df = pd.concat([pd.read_pickle(CACHE / f"cells_{who}_{k}.pkl") for k in LABEL], ignore_index=True)
        for name, kind, cut, h, ctrl, is_claim in specs:
            for qtr, g in df.groupby("quarter"):
                rng = np.random.default_rng([SEED, 1, list(GROUPS).index(who), CLAIMS.index(name), int(qtr[:4]), int(qtr[-1])]) if is_claim else None
                res = quarter_reg(g, kind, cut, f"after_{h}", ctrl, FAKES if is_claim else 0, rng)
                if res is None:
                    continue
                rows.append(dict(who=who, name=name, kind=kind, cut=cut, hold=h, controlled=ctrl, quarter=qtr,
                                 high_n=res["high_n"], low_n=res["low_n"],
                                 high_mean=res["high_mean"], low_mean=res["low_mean"], value=res["value"]))
                if is_claim:
                    luck.append(dict(who=who, name=name, quarter=qtr, value=res["fakes"]))
    q_df = pd.DataFrame(rows)
    save(q_df, "quarters")

    sum_rows = []
    for (who, name, kind, cut, hold, ctrl), g in q_df.groupby(["who", "name", "kind", "cut", "hold", "controlled"], sort=False):
        for p_name, v in [("全部", g), *g.groupby(r52.span_of(g.quarter))]:
            mean_v, low_v, high_v = r63.spread(v.value)
            tot_n = float((v.high_n + v.low_n).sum())
            sum_rows.append(dict(
                who=who, name=name, kind=kind, cut=cut, hold=hold, controlled=ctrl, period=p_name,
                quarters=len(v), high_n=int(v.high_n.sum()), low_n=int(v.low_n.sum()),
                low_share=100. * float(v.low_n.sum()) / tot_n if tot_n else 0.,
                high_mean=float(v.high_mean.mean()), low_mean=float(v.low_mean.mean()),
                value=float(mean_v), low=float(low_v), high=float(high_v),
            ))
    s_df = pd.DataFrame(sum_rows)
    save(s_df, "comparisons")

    main = s_df[s_df.name.isin(CLAIMS) & (s_df.hold == 40) & s_df.controlled & (s_df.period == "全部")].copy()
    main["side"] = [r63.side(lo, hi, 1) for lo, hi in zip(main.low, main.high)]
    save(main, "claims")

    mx = main.set_index(["name", "who"]).side
    ans_rows = []
    for c in CLAIMS:
        es, os_ = str(mx.loc[(c, "electronics")]), str(mx.loc[(c, "others")])
        ans_rows.append(dict(claim=c, electronics=es, others=os_, answer=r63.answer(es, os_)))
    save(pd.DataFrame(ans_rows), "answers")

    fake_rows = []
    for c in CLAIMS:
        good = {}
        for who in GROUPS:
            mat = np.stack([r["value"] for r in luck if (r["who"], r["name"]) == (who, c)])
            _, lo, _ = r63.spread(mat)
            good[who] = lo > 0
        fake_rows.append(dict(claim=c, electronics=100. * float(good["electronics"].mean()),
                              others=100. * float(good["others"].mean()),
                              both=100. * float(np.logical_and(good["electronics"], good["others"]).mean())))
    save(pd.DataFrame(fake_rows), "fake")

    hp, hs = his_prices()
    save(hp, "his_prices")
    save(hs, "his_summary")
    return read("claims"), read("answers"), read("fake"), read("his_summary"), read("price_check")


def his_prices():
    """Actual unadjusted share price of his 128 buy/add slips on purchase day vs electronics breakout+revenue candidates over the same period."""
    slips = pd.read_csv(OUT.parent / "lin_round49" / "slips.csv", dtype=str, encoding="utf-8-sig")
    buys = slips[slips.act.isin(["buy", "add"])].drop_duplicates(["day", "stock"]).copy()
    m_e, m_o = raw_market("electronics", FULL), raw_market("others", FULL)
    p_e, p_o = unadjusted_price(m_e), unadjusted_price(m_o)
    rows = []
    for r in buys.itertuples():
        m, p = (m_e, p_e) if r.stock in m_e.ids else (m_o, p_o)
        j = list(m.ids).index(r.stock)
        ts = pd.Timestamp(r.day)
        if ts in m.days:
            i = m.days.get_loc(ts)
        else:
            i = m.days.searchsorted(ts, side="right") - 1
        px = float(p[i, j])
        if not np.isfinite(px):
            valid = np.flatnonzero(np.isfinite(p[:i + 1, j]))
            px = float(p[valid[-1], j]) if len(valid) else np.nan
        rows.append(dict(day=r.day, stock=r.stock, name=r.name, act=r.act, price=px))
    hp = pd.DataFrame(rows)

    cands = pd.read_pickle(CACHE / f"cells_electronics_{FULL}.pkl")
    first_day = pd.Timestamp(hp.day.min())
    same_span = cands[cands.day >= first_day].price.to_numpy(float)
    all_span = cands.price.to_numpy(float)
    his_v = hp.price.dropna().to_numpy(float)

    def stats(tag, v):
        return dict(
            group=tag, count=len(v), median=float(np.median(v)),
            under_20=100. * float((v < 20.).mean()),
            under_30=100. * float((v < 30.).mean()),
            under_50=100. * float((v < 50.).mean()),
            over_100=100. * float((v >= 100.).mean()),
        )

    hs = pd.DataFrame([
        stats("his_slips", his_v),
        stats("candidates_2025_26", same_span),
        stats("candidates_2017_26", all_span),
    ])
    return hp, hs


# ---------- part two: 500-setting accounts with random same-count control ----------

def settings():
    """The 500 settings of round 62, with low-price floors (20, 30, 50 NTD) dealt evenly and at random."""
    z, rng = r62.settings(), np.random.default_rng([SEED, 2])
    floors = np.array(FLOORS)[rng.permutation(np.arange(len(z)) % len(FLOORS))]
    return z.assign(floor=floors)


def price_flags(who, key):
    grp = "others" if who == "others" else "electronics"
    with np.load(CACHE / f"price_{grp}_{key}.npz") as f:
        return dict(ids=f["ids"], price=f["price"])


def drawn_same(on, many, days, n):
    out = np.zeros(on.shape, bool)
    for d in np.flatnonzero(many):
        u = np.random.default_rng([SEED, 3, int(n), days[d].toordinal()]).random(on.shape[1])
        out[d, np.argsort(np.where(on[d], u, 2.), kind="stable")[:int(many[d])]] = True
    return out


def left_out(z, a, floor, n):
    on = r61.wanted(z)
    px = a["price"][z.t]
    with np.errstate(invalid="ignore"):
        low_px = on & np.isfinite(px) & (px < float(floor))
    return low_px, drawn_same(on, low_px.sum(axis=1), z.days[z.t], n)


def run_way(m, x):
    return r64.accounts64(m, r62.N, slots=x["slots"], loss=x["stop"] / 100., fall=x["trail"] / 100.,
                          gain_pct=float("inf"), extra_pct=0, use_half=False, use_wide=False)


def trial(case):
    who, key, rows = case
    a, out, grown = price_flags(who, key), [], {}
    for x in rows:
        z = r61.market(who, key, x, r61.DAYS[x["day"]])
        assert (z.ids == a["ids"]).all()
        low_px, some = left_out(z, a, x["floor"], x["n"])
        wanted_cnt, out_cnt = int(r61.wanted(z).sum()), int(low_px.sum())
        for way, mask in (("no_low", low_px), ("no_low_random", some)):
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
    save(settings()[["n", "day", "floor"]], "settings")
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
    a, twin = against(d, "no_low"), against(d, "no_low", "no_low_random")
    mid = a.groupby(["who", "segment"])[["cagr", "mdd"]].median()
    over = twin.groupby(["who", "segment"]).cagr.median()
    for who in ("Q", "E2"):
        x, g = a[(a.who == who) & (a.segment == FULL)].cagr, y[y.who == who]
        p = r61.flipped(g.no_low - g.now)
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
    for way, base in (("no_low", "now"), ("no_low_random", "now"), ("no_low", "no_low_random")):
        a = against(d, way, base)
        g = a.groupby(["who", "segment"], sort=False)
        out.append(g[["cagr", "mdd", "entries"]].median().assign(
            better=100. * g.cagr.apply(lambda v: (v > r61.EPS).mean())
        ).reset_index().assign(way=way, base=base))
    return pd.concat(out, ignore_index=True)


def by_floor(d, z):
    out = []
    for way, base in (("no_low", "now"), ("no_low", "no_low_random")):
        a = against(d, way, base).merge(z[["n", "floor"]], on="n")
        g = a.groupby(["who", "segment", "floor"], sort=False)[["cagr", "mdd"]].median().reset_index()
        out.append(g.assign(way=way, base=base))
    return pd.concat(out, ignore_index=True)


def touched(res, z):
    x = res[res.way == "no_low"].drop_duplicates(["who", "n", "account"]).merge(z[["n", "floor"]], on="n")
    x = x.assign(left=100. * x["out"] / x.wanted)
    all_f = x.groupby(["who", "account"], as_index=False)[["wanted", "left"]].mean().assign(floor=0)
    by_f = x.groupby(["who", "account", "floor"], as_index=False)[["wanted", "left"]].mean()
    return pd.concat([all_f, by_f], ignore_index=True)


def second():
    d, y, z = all_accounts(), yearly(), settings()
    save(y, "years")
    save(gates(d, y), "gates")
    save(middles(d), "against")
    save(by_floor(d, z), "by_floor")
    save(touched(read("results"), z), "touched")
    return read("gates"), read("against"), read("by_floor"), read("touched"), read("same_as_before")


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
