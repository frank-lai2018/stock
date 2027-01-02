"""Round 12 • robustness of T_trail15: trail plateau, theme-list hindsight, winner dependence. See design.md."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse
import json

import numpy as np
import pandas as pd

import research_lin_round11 as r11

r10, r9, r8, pf, g = r11.r10, r11.r9, r11.r8, r11.pf, r11.g
ai = pf.ai
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round12"
CACHE = r8.CACHE.parent / "lin_round12"
N = 200
SEG_FULL = "2017-26"

TRAILS = (10, 12, 15, 18, 20, 25)
LINE_A = ("core", "X_dual60", *(f"T_trail{t}" for t in TRAILS))
UNIVERSES = ("ai9np", "nonai", "all")
LINE_B = tuple(f"{u}_{r}" for u in UNIVERSES for r in ("X", "T15"))
DROPS = (5, 10)
LINE_C = tuple(f"drop{k}_{r}" for k in DROPS for r in ("X", "T15"))
VARIANTS = (*LINE_A, *LINE_B, *LINE_C)
R11_SAME = ("core", "X_dual60", "T_trail15", "T_trail20")   # must reproduce Round 11 exactly


def parent(variant):
    if variant in ("core", "X_dual60"):
        return "core"
    if variant.startswith("T_trail"):
        return "X_dual60"
    head, rule = variant.rsplit("_", 1)
    if head == "ai9np" and rule == "X":
        return "X_dual60"                      # isolates the theme-priority effect
    return f"{head}_X"


def save(frame, name):
    frame.to_csv(OUT / (name + ".csv"), index=False, float_format="%.7f", encoding="utf-8-sig")


def ai9_members():
    m, _, _ = ai.load_l3_themes()
    return set().union(*(m[k] for k in ai.AI_HARDWARE_9))


def universe_mask(stocks, universe, members):
    inside = stocks.isin(members)
    return {"all": np.ones(len(stocks), dtype=bool), "nonai": ~inside.to_numpy(), "ai9": inside.to_numpy()}[universe]


def breakout_candidates(b, s, label, start, t0):
    """E2 entry rule over every tech stock in the snapshot, before account slots. Columns i j stock."""
    mt = pf.rg.market_regime_table(b, s, pf.rg.load_twse())
    folder = g.DATA / "early" if label == "old" else g.DATA
    gr = g.growth_table(g.read_csv(folder, "sales", ["revenue_month", "available_date"]))
    ind = g.read_csv(g.DATA, "sector").set_index("stock_id").industry
    sig = g.signals(b, ind, gr, start_year=int(start[:4]))
    x = sig[(sig.setup == "breakout") & (sig.i >= t0)]
    x = x[(x.yoy > 0) & (x.yoy3 >= 20) & mt.tw_above60.to_numpy()[x.i]]
    return x[["i", "j", "stock"]].sort_values(["i", "j"]).reset_index(drop=True)


def tradable(cands, enter):
    first = cands.i.to_numpy() + 1
    ok = first < len(enter)
    ok[ok] = enter[first[ok], cands.j.to_numpy()[ok]]
    return cands[ok].reset_index(drop=True)


def as_base(cands, dates, names):
    base = cands.copy()
    base["engine"], base["prio"] = "E2", 0
    base["r9_idx"] = np.arange(len(base))
    base["day"] = dates[base.i]
    base["name"] = base.stock.map(names)
    base["E_eq60"] = False
    return base[["engine", "i", "j", "prio", "r9_idx", "day", "stock", "name", "E_eq60"]]


def prepare(source):
    """Build the Round 12 bundle; upstream Round 8-11 caches are reused (built only when missing)."""
    key, label, start, stop = source
    path11 = r11.CACHE / (key + ".pkl")
    b11 = pd.read_pickle(path11) if path11.exists() else r11.prepare(source)
    b10 = pd.read_pickle(r10.CACHE / (key + ".pkl"))
    b, s = pf.data.load(label)
    dates = b.index
    assert dates.equals(b11["dates"])
    arrays = g.market_arrays(b)
    close = b.c.ffill().to_numpy()
    x_dual = b10["flags"]["X_dual60"].to_numpy()
    base_c = b10["core_c"]
    swing = dict(bear_exit=x_dual, horizon=None, gain=None, loss=0.20)
    fixed = dict(bear_exit=x_dual, horizon=60, gain=0.20, loss=0.20)

    ai9 = {v: b11["tables"][v] for v in ("core", "X_dual60", "T_trail15", "T_trail20")}
    for t in TRAILS:
        name = f"T_trail{t}"
        if name not in ai9:
            ai9[name] = r11.build_paths(base_c, arrays, close, trail=t / 100, **swing)

    # Line B: rebuild E2 candidates over the whole tech snapshot; the AI9 slice must equal Round 10's base.
    members = ai9_members()
    cands = tradable(breakout_candidates(b, s, label, start, b11["t0"]), arrays[3])
    in_ai = universe_mask(cands.stock, "ai9", members)
    mine = set(zip(cands.i[in_ai], cands.j[in_ai]))
    assert mine == set(zip(base_c.i, base_c.j)), "AI9 candidates differ from Round 10 core_c"
    names = dict(zip(b.c.columns, s["name"]))
    pools = {}
    for u in ("nonai", "all"):
        base_u = as_base(cands[universe_mask(cands.stock, u, members)].reset_index(drop=True), dates, names)
        pools[u] = dict(X=r11.build_paths(base_u, arrays, close, **fixed),
                        T15=r11.build_paths(base_u, arrays, close, trail=0.15, **swing))

    bundle = dict(dates=dates, T=b11["T"], t0=b11["t0"], bench=b11["bench"], len_c9=b11["len_c9"],
                  ai9=ai9, pools=pools, universe_sizes={u: int(pools[u]["X"][0].stock.nunique()) for u in pools}
                  | {"ai9": int(base_c.stock.nunique())})
    CACHE.mkdir(parents=True, exist_ok=True)
    pd.to_pickle(bundle, CACHE / (key + ".pkl"))
    return bundle


def top_winners(table, t0, k):
    """Stocks ranked by their best closed T_trail15 trade entered inside the account period."""
    done = table[table.closed & (table.entry >= t0)]
    best = done.groupby("stock").ret.max().sort_values(ascending=False, kind="stable")
    return list(best.index[:k])


def variant_data(bundle, variant, drops):
    """Return (candidates, paths, random_len, keep_priority)."""
    if variant in LINE_A:
        tc, tp = bundle["ai9"][variant]
        return tc.copy(), tp, bundle["len_c9"], True
    head, rule = variant.rsplit("_", 1)
    ai_name = "X_dual60" if rule == "X" else "T_trail15"
    if head == "ai9np":
        tc, tp = bundle["ai9"][ai_name]
        return tc.copy(), tp, bundle["len_c9"], False
    if head.startswith("drop"):
        tc, tp = bundle["ai9"][ai_name]
        keep = np.flatnonzero(~tc.stock.isin(drops[head]).to_numpy())
        return tc.iloc[keep].reset_index(drop=True), [tp[i] for i in keep], bundle["len_c9"], True
    tc, tp = bundle["pools"][head][rule]
    return tc.copy(), tp, len(tc), False


def simulate(task):
    key, variant, drops = task
    bundle = pd.read_pickle(CACHE / (key + ".pkl"))
    sub, paths, rand_len, keep_prio = variant_data(bundle, variant, drops)
    rank = sub["prio"].to_numpy().astype(float) if keep_prio else np.zeros(len(sub))
    return account_runs(key, variant, bundle, sub, paths, rand_len, rank)


def account_runs(key, variant, bundle, sub, paths, rand_len, rank):
    """200 seeded accounts for one candidate table. Priority = rank + U(0,1) keyed by the r9_idx column."""
    dates, T, t0 = bundle["dates"], bundle["T"], bundle["t0"]
    rand_idx = sub["r9_idx"].to_numpy()
    starts, exits = sub["entry"].to_numpy(), sub["exit"].to_numpy()
    closed, ret, hold = sub["closed"].to_numpy(), sub["ret"].to_numpy(), sub["hold_days"].to_numpy()
    spans = [(seg, *dates.searchsorted([pd.Timestamp(a), pd.Timestamp(z)]), a, z)
             for seg, k, a, z in pf.SEGMENTS if k == key]
    years = sorted(set(dates[t0:].year))
    bounds = dates.searchsorted(pd.to_datetime([str(y) for y in years + [years[-1] + 1]])) - 1

    daily, annual, contrib = [], [], {}
    for seed in range(N):
        sub["prio"] = rank + np.random.default_rng(seed).random(rand_len)[rand_idx]
        eq, fills = pf.run_account(sub, paths, T, 10, np.random.default_rng(seed), "rank", ("E2",), t0=t0)
        fill_idx = np.array([ci for ci, _, _ in fills], dtype=int)
        if abs(eq[-1] - 1.0 - sum(a * ret[ci] for ci, _, a in fills)) > 1e-9:
            raise AssertionError("Ledger mismatch")
        held = np.zeros(T)
        for ci, _, alloc in fills:
            e, k = starts[ci], exits[ci]
            last = k if closed[ci] else k + 1
            if last > e:
                held[e:last] += alloc * paths[ci][:last - e]
            contrib[sub.stock.iat[ci]] = contrib.get(sub.stock.iat[ci], 0.0) + alloc * ret[ci] / N
        for seg, lo, hi, a, z in spans:
            ins = fill_idx[(starts[fill_idx] >= lo) & (starts[fill_idx] < hi)]
            m = pf.seg_metrics(eq, dates, a, z)
            daily.append(dict(segment=seg, variant=variant, seed=seed, trades=len(ins),
                              avg_hold=float(hold[ins].mean()) if len(ins) else 0.0,
                              invested_pct=float((held[lo:hi] / eq[lo:hi]).mean() * 100.0),
                              calmar=m["cagr"] / abs(m["mdd"]) if m["mdd"] < 0 else np.nan, **m))
        annual.append((eq[bounds[1:]] / eq[bounds[:-1]] - 1.0) * 100.0)
    yearly = [dict(year=y, variant=variant, total=v) for y, v in zip(years, np.median(annual, axis=0))]
    contrib_rows = [dict(account=key, variant=variant, stock=k, contribution=v) for k, v in contrib.items()]
    print(key, variant, "ok", flush=True)
    return daily, yearly, contrib_rows


def trade_stats(bundles, drops):
    rows = []
    for seg, key, a, z in pf.SEGMENTS:
        bundle = bundles[key]
        lo, hi = bundle["dates"].searchsorted([pd.Timestamp(a), pd.Timestamp(z)])
        for variant in VARIANTS:
            tc, _, _, _ = variant_data(bundle, variant, drops)
            cohort = tc[(tc.i >= lo) & (tc.i < hi)]
            done = cohort[cohort.closed & (cohort.exit < hi)]
            rows.append(dict(segment=seg, variant=variant, stocks=cohort.stock.nunique(), cohort_n=len(cohort),
                             closed_n=len(done), win=100.0 * done.ret.gt(0).mean() if len(done) else np.nan,
                             mean=100.0 * done.ret.mean() if len(done) else np.nan,
                             median_hold=float(done.hold_days.median()) if len(done) else np.nan,
                             gt50_n=int((done.ret > 0.50).sum())))
    save(pd.DataFrame(rows), "trades")


def summarize(df, bench):
    ref = df.set_index(["variant", "segment", "seed"])[["cagr", "mdd"]]
    parents = df.variant.map(parent)
    pv = ref.loc[pd.MultiIndex.from_arrays([parents, df.segment, df.seed])].to_numpy()
    data = df.assign(parent=parents, gain_parent=df.cagr.to_numpy() - pv[:, 0], risk_parent=df.mdd.to_numpy() - pv[:, 1])
    data["beat_parent_pct"] = 100.0 * (data.gain_parent > 1e-10)
    save(data, "paired")
    by = data.groupby(["segment", "variant"])
    out = by[["cagr", "mdd", "total", "sharpe", "calmar", "trades", "avg_hold", "invested_pct",
              "gain_parent", "risk_parent"]].median()
    out["beat_parent_pct"] = by.beat_parent_pct.mean()
    acc = out.reset_index()
    acc["parent"] = acc.variant.map(parent)
    save(acc, "accounts")

    b0050 = float(bench.set_index("segment").loc[SEG_FULL, "cagr"])
    gp = acc.pivot(index="variant", columns="segment", values="gain_parent")
    full = acc[acc.segment.eq(SEG_FULL)].set_index("variant")
    rows = []
    for v in VARIANTS:
        ret_pass = bool(gp.loc[v, SEG_FULL] > 1e-10 and gp.loc[v, "2017-23"] >= -1e-10 and gp.loc[v, "2024-26"] >= -1e-10)
        rows.append(dict(variant=v, parent=parent(v), cagr_2017_26=full.loc[v, "cagr"], mdd_2017_26=full.loc[v, "mdd"],
                         sharpe_2017_26=full.loc[v, "sharpe"], gain_parent_2012_16=gp.loc[v, "2012-16"],
                         gain_parent_2017_23=gp.loc[v, "2017-23"], gain_parent_2024_26=gp.loc[v, "2024-26"],
                         gain_parent_2017_26=gp.loc[v, SEG_FULL], risk_parent_2017_26=full.loc[v, "risk_parent"],
                         beat_parent_pct=full.loc[v, "beat_parent_pct"], ret_pass=ret_pass and v != parent(v),
                         beat_0050=bool(full.loc[v, "cagr"] > b0050)))
    verdict = pd.DataFrame(rows).set_index("variant")
    save(verdict.reset_index(), "verdict")
    return verdict, acc


def criteria(verdict):
    v = verdict
    rows = [
        dict(line="A", criterion="鄰近參數 12%、18% 皆勝 X_dual60 且贏 0050",
             passed=bool(all(v.loc[k, "ret_pass"] and v.loc[k, "beat_0050"] for k in ("T_trail12", "T_trail18")))),
        dict(line="B1", criterion="非 AI 與全電子股池中 T15 皆勝同池固定停利",
             passed=bool(v.loc["nonai_T15", "ret_pass"] and v.loc["all_T15", "ret_pass"])),
        dict(line="B2", criterion="全電子股池（不用名單與優先序）T15 贏 0050", passed=bool(v.loc["all_T15", "beat_0050"])),
        dict(line="C", criterion="剔除前 5、前 10 檔飆股後 T15 仍勝同池固定停利",
             passed=bool(all(v.loc[f"drop{k}_T15", "gain_parent_2017_26"] > 1e-10 for k in DROPS))),
    ]
    frame = pd.DataFrame(rows)
    save(frame, "criteria")
    return frame


def check_round11(acc):
    ref = pd.read_csv(r11.OUT / "accounts.csv").set_index(["variant", "segment"])
    for v in R11_SAME:
        cur = acc[acc.variant.eq(v)].set_index("segment")
        for col in ("cagr", "mdd", "total", "sharpe"):
            np.testing.assert_allclose(cur[col].to_numpy(), ref.loc[v].loc[cur.index, col].to_numpy(), atol=1e-6, rtol=0)


def main(rebuild=False, workers=4):
    OUT.mkdir(parents=True, exist_ok=True)
    bundles, bench, bench_yr = {}, [], []
    for source in pf.ACCOUNTS:
        key = source[0]
        path = CACHE / (key + ".pkl")
        bundles[key] = prepare(source) if rebuild or not path.exists() else pd.read_pickle(path)
        bundle = bundles[key]
        dates, etf, t0 = bundle["dates"], bundle["bench"], bundle["t0"]
        for seg, acc_key, a, z in pf.SEGMENTS:
            if acc_key == key:
                m = pf.seg_metrics(etf, dates, a, z)
                bench.append(dict(segment=seg, calmar=m["cagr"] / abs(m["mdd"]), **m))
        for y in sorted(set(dates[t0:].year)):
            bench_yr.append(dict(year=y, variant="0050", total=pf.seg_metrics(etf, dates, str(y), str(y + 1))["total"]))
    bench = pd.DataFrame(bench)
    save(bench, "benchmark")

    new = bundles[SEG_FULL]
    ranked = top_winners(new["ai9"]["T_trail15"][0], new["t0"], max(DROPS))
    drops = {f"drop{k}": ranked[:k] for k in DROPS}
    (OUT / "drops.json").write_text(json.dumps(drops, ensure_ascii=False, indent=1), encoding="utf-8")
    sizes = [dict(account=k, **b["universe_sizes"]) for k, b in bundles.items()]
    save(pd.DataFrame(sizes), "universes")
    trade_stats(bundles, drops)

    tasks = [(key, v, drops) for key, *_ in pf.ACCOUNTS for v in VARIANTS]
    results, annual, contrib = [], list(bench_yr), []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for rows, yr, cr in pool.map(simulate, tasks):
            results.extend(rows)
            annual.extend(yr)
            contrib.extend(cr)
    df = pd.DataFrame(results)
    verdict, acc = summarize(df, bench)
    check_round11(acc)
    save(pd.DataFrame(annual), "annual")
    save(pd.DataFrame(contrib).sort_values(["account", "variant", "contribution"], ascending=[True, True, False]),
         "contribution")
    print(criteria(verdict).to_string(index=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rebuild", action="store_true", help="rebuild Round 12 caches")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    main(args.rebuild, args.workers)
