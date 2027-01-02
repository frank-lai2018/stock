"""Round 13 • four stock-level rules from the Oct–Dec 2026 stream transcripts. See research/lin_round13/design.md."""
from pathlib import Path
import argparse

import numpy as np
import pandas as pd

import research_lin_round12 as r12

pf, g, rg = r12.pf, r12.g, r12.pf.rg
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round13"
PERIODS = (("2012-16", "old", "2012-01-01", "2017-01-01"),
           ("2017-23", "new", "2017-01-01", "2024-01-01"),
           ("2024-26", "new", "2024-01-01", "2027-01-01"))
H20, H60 = g.EXITS["20d"], g.EXITS["60d"]
LONG_RED, NEAR_HIGH, WATCH = 0.05, 0.8, 10
GAP, GAP_WINDOW = 0.01, 20
REF_LO, REF_HI, SPACING, REF_PAD = 120, 20, 40, 3
BASE_CAP = 156


def save(frame, name):
    frame.to_csv(OUT / (name + ".csv"), index=False, float_format="%.6f", encoding="utf-8-sig")


def period_of(day, label=None):
    """Period of a signal day; with label, only periods served by that snapshot (avoids double counting 2016)."""
    for name, lab, a, z in PERIODS:
        if pd.Timestamp(a) <= day < pd.Timestamp(z) and label in (None, lab):
            return name
    return None


def load(label):
    b, s = pf.data.load(label)
    liquid = (b.amt.rolling(20).mean() >= 20e6).to_numpy()
    return b, s, g.market_arrays(b), liquid


def outcomes(events, arrays, dates, rule=H20):
    """Next-open entry, fixed horizon; drop censored/untradable, then de-overlap the same stock per group."""
    if events.empty:
        return events.assign(net=np.nan)
    t = g.trade_table(events.sort_values(["i", "j"]).reset_index(drop=True), arrays, dates, rule, len(dates))
    t = t.dropna(subset=["net"])
    parts = [g.independent(x.sort_values("i")) for _, x in t.groupby("group", sort=False)]
    return pd.concat(parts, ignore_index=True) if parts else t


# ---------- Line A: relative strength when the index breaks its neckline ----------

def neckline_events(close, lo=REF_LO, hi=REF_HI, spacing=SPACING):
    """Index closes below the lowest close of sessions [t-lo, t-hi] for the first time; returns (t, ref_index)."""
    c = np.asarray(close, float)
    out, last = [], -10**9
    below_prev = False
    for t in range(lo, len(c)):
        window = c[t - lo:t - hi + 1]
        k = int(np.argmin(window))
        below = c[t] < window[k]
        if below and not below_prev and t - last >= spacing:
            out.append((t, t - lo + k))
            last = t
        below_prev = below
    return out


def held_mask(cl, t, ref, pad=REF_PAD):
    """Per stock: True if every close after the ref window up to t stays above its own low around ref."""
    own = np.nanmin(cl[max(0, ref - pad):ref + pad + 1], axis=0)
    after = cl[ref + pad + 1:t + 1]
    lowest = np.nanmin(after, axis=0) if len(after) else np.full(cl.shape[1], np.inf)
    valid = np.isfinite(own) & np.isfinite(cl[t])
    return np.where(valid, lowest > own, np.nan)


def line_a(label, b, arrays, liquid):
    dates = b.c.index
    twse = rg.load_twse().reindex(dates).ffill().to_numpy()
    cl = b.c.to_numpy()
    rows = []
    for t, ref in neckline_events(twse):
        if period_of(dates[t], label) is None:
            continue
        held = held_mask(cl, t, ref)
        for j in np.flatnonzero(np.isfinite(held) & liquid[t]):
            rows.append(dict(i=t, j=j, stock=b.c.columns[j], event=dates[t], ref_day=dates[ref],
                             group="held" if held[j] else "broken"))
    ev = pd.DataFrame(rows)
    res = []
    for rule, tag in ((H20, "20d"), (H60, "60d")):
        x = outcomes(ev, arrays, dates, rule)
        res.append(x.assign(horizon=tag))
    return pd.concat(res, ignore_index=True)


# ---------- Line B: depth of the pullback after a long red candle ----------

def long_reds(b, liquid):
    o, h, l, c = (b[k].to_numpy() for k in ("o", "h", "l", "c"))
    span = h - l
    with np.errstate(invalid="ignore", divide="ignore"):
        body = (c - o) / o
        pos = np.where(span > 0, (c - l) / span, 0)
    prior_high = b.h.shift(1).rolling(20).max().to_numpy()
    return (body >= LONG_RED) & (pos >= NEAR_HIGH) & (c > prior_high) & liquid


def reattack(o, h, l, c, t0, j, watch=WATCH):
    """First close above the long red's high after at least one close below its close; returns (k, class)."""
    mid, low, top, close0 = (o[t0, j] + c[t0, j]) / 2, l[t0, j], h[t0, j], c[t0, j]
    pulled, min_low, min_close = False, np.inf, np.inf
    for k in range(t0 + 1, min(t0 + watch + 1, len(c))):
        if not np.isfinite(c[k, j]):
            continue
        min_low = min(min_low, l[k, j])
        if pulled and c[k, j] > top:
            if min_close < low:
                return k, "broken"
            return k, "shallow" if min_low >= mid else "deep"
        min_close = min(min_close, c[k, j])
        if c[k, j] < close0:
            pulled = True
    return None, None


def line_b(label, b, arrays, liquid):
    dates = b.c.index
    o, h, l, c = (b[k].to_numpy() for k in ("o", "h", "l", "c"))
    rows = []
    for t0, j in zip(*np.nonzero(long_reds(b, liquid))):
        if period_of(dates[t0], label) is None:
            continue
        rows.append(dict(i=t0, j=j, stock=b.c.columns[j], group="chase"))
        k, cls = reattack(o, h, l, c, t0, j)
        if k is not None and period_of(dates[k], label) is not None:
            rows.append(dict(i=k, j=j, stock=b.c.columns[j], group=cls))
    return outcomes(pd.DataFrame(rows), arrays, dates)


# ---------- Line C: gap retest ----------

def gap_tests(b, liquid, window=GAP_WINDOW):
    o, h, l, c = (b[k].to_numpy() for k in ("o", "h", "l", "c"))
    prev_high = np.vstack([np.full(h.shape[1], np.nan), h[:-1]])
    prior_close = b.c.shift(1).rolling(20).max().to_numpy()
    with np.errstate(invalid="ignore"):
        gaps = (l > prev_high * (1 + GAP)) & (c > prior_close) & liquid
    out = []
    for t0, j in zip(*np.nonzero(gaps)):
        top, bottom = l[t0, j], prev_high[t0, j]
        for k in range(t0 + 2, min(t0 + window + 1, len(c))):
            if np.isfinite(l[k, j]) and l[k, j] <= top:
                out.append((t0, k, j, "held" if c[k, j] >= bottom else "filled"))
                break
    return out


def line_c(label, b, arrays, liquid):
    dates = b.c.index
    rows = [dict(i=k, j=j, stock=b.c.columns[j], group=grp, gap_day=dates[t0])
            for t0, k, j, grp in gap_tests(b, liquid) if period_of(dates[k], label) is not None]
    return outcomes(pd.DataFrame(rows), arrays, dates)


# ---------- Line D: base length and extension of weekly breakouts ----------

def base_length(weekly_high, week_pos, ceiling, cap=BASE_CAP, first=0):
    """Weeks since a weekly high last exceeded the breakout ceiling, looking beyond the 12-week window.
    Weeks without trades (holidays, suspensions) are skipped; reaching the stock's first week means unknown."""
    for back in range(13, cap + 1):
        w = week_pos - back
        if w < max(first, 0):
            return np.nan
        if np.isfinite(weekly_high[w]) and weekly_high[w] > ceiling:
            return back
    return cap


def weekly_highs(b, early=None):
    """Weekly highs of b, extended backwards with the earlier snapshot rescaled on the overlapping closes."""
    wk = b.h.resample("W-SUN").max()
    if early is None:
        return wk
    overlap = b.c.index.intersection(early.c.index)
    scale = (b.c.loc[overlap] / early.c.loc[overlap].reindex(columns=b.c.columns)).median()
    old = early.h.resample("W-SUN").max().reindex(columns=b.c.columns) * scale
    return pd.concat([old[old.index < wk.index[0]], wk]).sort_index()


def dedup_exits(t):
    flat, keep = {}, []
    for r in t.sort_values("i").itertuples():
        if r.i < flat.get(r.stock, -1):
            continue
        keep.append(r.Index)
        flat[r.stock] = r.exit if r.closed else np.inf
    return t.loc[keep]


def line_d(key, label, b, arrays, early=None):
    bundle = pd.read_pickle(r12.CACHE / (key + ".pkl"))
    tc = bundle["pools"]["all"]["T15"][0].copy()
    dates = b.c.index
    wk = weekly_highs(b, early)
    ceiling = wk.rolling(12).max().shift(1)
    ma50 = b.c.rolling(50).mean().to_numpy()
    first = {j: int(np.argmax(np.isfinite(wk.iloc[:, j].to_numpy()))) for j in set(tc.j)}
    feats = []
    for r in tc.itertuples():
        d = dates[r.i]
        wlabel = d + pd.Timedelta(days=(6 - d.weekday()))
        pos = wk.index.get_loc(wlabel)
        top = ceiling.iat[pos, r.j]
        feats.append((base_length(wk.iloc[:, r.j].to_numpy(), pos, top, first=first[r.j]),
                      b.c.iat[r.i, r.j] / ma50[r.i, r.j] - 1))
    tc[["base_weeks", "extension"]] = feats
    tc = dedup_exits(tc)
    fixed = g.trade_table(tc[["i", "j"]].assign(stock=tc.stock.to_numpy()).reset_index(drop=True),
                          arrays, dates, H20, len(dates))
    tc["net20"] = fixed["net"].to_numpy()
    tc["day"] = dates[tc.i]
    tc["period"] = [period_of(d, label) for d in tc.day]
    return tc[tc.period.notna()]


# ---------- summaries and criteria ----------

def by_group(trades, key="group"):
    t = trades.dropna(subset=["net"]).copy()
    t["period"] = [period_of(d) for d in pd.to_datetime(t["day"])]
    out = t.groupby(["period", key]).net.agg(n="size", mean="mean", median="median",
                                             win=lambda x: 100 * (x > 0).mean()).reset_index()
    return t, out


def diff_by_period(summary, a, b):
    p = summary.pivot(index="period", columns="group", values="mean")
    return {per: float(p.loc[per, a] - p.loc[per, b]) if per in p.index and a in p and b in p else np.nan
            for per, *_ in PERIODS}


def quarter_share(trades, a, b):
    t = trades.copy()
    t["q"] = pd.to_datetime(t["day"]).dt.to_period("Q")
    m = t.groupby(["q", "group"]).net.mean().unstack()
    m = m.dropna(subset=[a, b]) if a in m and b in m else m.iloc[0:0]
    return float(100 * (m[a] > m[b]).mean()) if len(m) else np.nan, len(m)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    data = {label: load(label) for label in ("old", "new")}
    a_all, b_all, c_all, d_all = [], [], [], []
    for label, (b, s, arrays, liquid) in data.items():
        dates = b.c.index
        a = line_a(label, b, arrays, liquid)
        a["day"] = dates[a.i]
        a_all.append(a)
        bb = line_b(label, b, arrays, liquid)
        bb["day"] = dates[bb.i]
        b_all.append(bb)
        cc = line_c(label, b, arrays, liquid)
        cc["day"] = dates[cc.i]
        c_all.append(cc)
        print(label, "A", len(a), "B", len(bb), "C", len(cc), flush=True)
    for key, label in (("2012-16", "old"), ("2017-26", "new")):
        b, _, arrays, _ = data[label]
        d_all.append(line_d(key, label, b, arrays, early=data["old"][0] if label == "new" else None))
    A, B, C, D = (pd.concat(x, ignore_index=True) for x in (a_all, b_all, c_all, d_all))

    # Line A: per-event differences
    A["period"] = A.event.map(period_of)
    ev = A.groupby(["horizon", "event", "period", "group"]).net.agg(["mean", "size"]).unstack("group")
    ev.columns = [f"{s}_{g_}" for s, g_ in ev.columns]
    ev = ev.reset_index()
    ev["diff"] = ev.mean_held - ev.mean_broken
    save(ev, "a_events")
    a_sum = ev.groupby(["horizon", "period"]).agg(events=("diff", "size"), diff_mean=("diff", "mean"),
                                                   diff_pos_pct=("diff", lambda x: 100 * (x > 0).mean()),
                                                   held_mean=("mean_held", "mean"), broken_mean=("mean_broken", "mean"),
                                                   held_n=("size_held", "sum"), broken_n=("size_broken", "sum")).reset_index()
    save(a_sum, "a_summary")
    e20 = ev[ev.horizon.eq("20d")]
    a_pass = bool(all(e20[e20.period.eq(p)]["diff"].mean() > 0 for p, *_ in PERIODS if (e20.period == p).any())
                  and (e20["diff"] > 0).mean() >= 0.6)

    _, b_sum = by_group(B)
    save(b_sum, "b_summary")
    _, c_sum = by_group(C)
    save(c_sum, "c_summary")
    bd, cd = diff_by_period(b_sum, "shallow", "deep"), diff_by_period(c_sum, "held", "filled")
    bpos = b_sum[b_sum.group.eq("shallow")].set_index("period")["mean"]
    cpos = c_sum[c_sum.group.eq("held")].set_index("period")["mean"]
    b_pass = bool(all(v > 0 for v in bd.values()) and all(bpos.get(p, -1) > 0 for p, *_ in PERIODS))
    c_pass = bool(all(v > 0 for v in cd.values()) and all(cpos.get(p, -1) > 0 for p, *_ in PERIODS))

    # Line D: terciles within each period on closed T_trail15 trades
    rows = []
    censored = D.groupby("period").base_weeks.apply(lambda x: int(x.isna().sum())).to_dict()
    for period, x in D.groupby("period"):
        done = x[x.closed]
        for feat in ("base_weeks", "extension"):
            known = done.dropna(subset=[feat])
            q = pd.qcut(known[feat].rank(method="first"), 3, labels=["low", "mid", "high"])
            for lvl, y in known.groupby(q, observed=True):
                rows.append(dict(period=period, feature=feat, tercile=str(lvl), n=len(y),
                                 censored=censored.get(period, 0) if feat == "base_weeks" else 0,
                                 lo=float(y[feat].min()), hi=float(y[feat].max()),
                                 t15_mean=100 * y.ret.mean(), t15_median=100 * y.ret.median(),
                                 net20_mean=y.net20.mean(), gt50=int((y.ret > 0.5).sum())))
    d_sum = pd.DataFrame(rows)
    save(d_sum, "d_summary")
    piv = d_sum.pivot_table(index=["feature", "period"], columns="tercile", values="t15_mean")
    d1 = {p: float(piv.loc[("base_weeks", p), "high"] - piv.loc[("base_weeks", p), "low"]) for p, *_ in PERIODS}
    d2 = {p: float(piv.loc[("extension", p), "low"] - piv.loc[("extension", p), "high"]) for p, *_ in PERIODS}
    save(D[["day", "stock", "period", "base_weeks", "extension", "closed", "ret", "net20"]], "d_candidates")

    qb, nb = quarter_share(B, "shallow", "deep")
    qc, nc = quarter_share(C, "held", "filled")
    crit = pd.DataFrame([
        dict(line="A", criterion="大盤破頸線時守住自身低點者 20 日報酬較高", passed=a_pass,
             **{p: float(e20[e20.period.eq(p)]["diff"].mean()) for p, *_ in PERIODS},
             note=f"事件 {len(e20)}，正差 {100 * (e20['diff'] > 0).mean():.0f}%"),
        dict(line="B", criterion="長紅淺回檔再攻擊優於深回檔", passed=b_pass, **bd, note=f"季度勝出 {qb:.0f}%（{nb} 季）"),
        dict(line="C", criterion="缺口回測守住優於回補", passed=c_pass, **cd, note=f"季度勝出 {qc:.0f}%（{nc} 季）"),
        dict(line="D1", criterion="盤整最長三分之一優於最短", passed=all(v > 0 for v in d1.values()), **d1, note="T_trail15 平均淨報酬差"),
        dict(line="D2", criterion="乖離最小三分之一優於最大", passed=all(v > 0 for v in d2.values()), **d2, note="T_trail15 平均淨報酬差"),
    ])
    save(crit, "criteria")
    print(crit.to_string(index=False))


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    main()
