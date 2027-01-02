"""強哥「先畫頸線、再看右腳」的機械化研究版。只讀本機快取，不改正式選股。

一個 W 底（含底底高）由以下元素組成，全部只用訊號當天以前已確認的 K 棒：
  P  : 左腳前 60 根的最高點（下跌起點）
  L1 : 左腳，60 日新低
  N  : 兩腳之間最高點 = 頸線
  L2 : 右腳 / 第二隻腳，需不低於左腳（前低未破）、左 10 根最低、右 3 根未破，最早在 p2+3 確認
  下降趨勢線 : P 與 N 的連線（兩條線剛好在 N 交叉）

訊號（皆以隔日開盤進場）：
  confirm : 右腳確認當天，收盤仍在頸線下
  half    : 右腳確認後，收盤回到 L2~N 的一半以上，仍在頸線下
  trend   : 收盤站上下降趨勢線，仍在頸線下
  break   : 收盤突破頸線
  retest  : 突破後 20 根內回測頸線（低點 <= N*1.03）且收盤守住 N
另做舊支撐轉壓力的 reclaim：M 頭/頂部頸線跌破後，再收盤站回。
"""
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_growth as g
import research_lin_neck_data as data

OUT = Path(__file__).resolve().parents[1] / "research" / "lin_neck"
CACHE = g.DATA / "neck"

LEFT, RIGHT = 10, 3          # 右腳確認：左 10 根最低、右 3 根不破
SPAN = (10, 120)             # 兩腳距離
LOOKBACK = 60                # 左腳需為 60 日新低
DROP = .20                   # 左腳前的跌幅至少 20%（低位階）
HEIGHT = .08                 # 頸線至少高於底部 8%
TOL = 0.0                    # 預設右腳不低於左腳（前低未破）；敏感度另測 .03 與 .06
RETRACE = .5                 # 右腳至少回吐左腳反彈的一半
LIFE = 120                   # 右腳後 120 根仍未突破即作廢
RETEST = 20
KINDS = ["confirm", "half", "trend", "break", "retest", "reclaim"]


def pivot_lows(l, left=None, right=None):
    """p 是轉折低：l[p] <= 前 left 根，且 < 後 right 根。只在 p+right 之後才可使用。"""
    left, right = left or LEFT, right or RIGHT
    s = pd.Series(l)
    before = s.shift(1).rolling(left, min_periods=left).min()
    after = s[::-1].shift(1).rolling(right, min_periods=right).min()[::-1]
    ok = (s <= before) & (s < after)
    return np.flatnonzero(ok.to_numpy())


def pivot_highs(h, left=None, right=None):
    left, right = left or LEFT, right or RIGHT
    s = pd.Series(h)
    before = s.shift(1).rolling(left, min_periods=left).max()
    after = s[::-1].shift(1).rolling(right, min_periods=right).max()[::-1]
    return np.flatnonzero(((s >= before) & (s > after)).to_numpy())


def w_patterns(h, l, c):
    """回傳每個在 p2+RIGHT 當天成立的 W 底（未看任何確認日之後的資料）。"""
    out = []
    T = len(c)
    for p2 in pivot_lows(l):
        t0 = p2 + RIGHT
        lo, hi = p2 - SPAN[1], p2 - SPAN[0]
        if t0 >= T or lo < 0:
            continue
        seg = l[lo:hi + 1]
        if np.isnan(seg).any() or np.isnan(l[p2]):
            continue
        p1 = lo + int(np.argmin(seg))
        L1, L2 = l[p1], l[p2]
        if p1 - lo < 5 or p1 < LOOKBACK or L1 > np.nanmin(l[p1 - LOOKBACK:p1]):
            continue
        if L2 < L1 * (1 - TOL):
            continue
        if np.isnan(h[p1 + 1:p2]).all() or np.isnan(h[p1 - LOOKBACK:p1]).all():
            continue
        pn = p1 + 1 + int(np.nanargmax(h[p1 + 1:p2]))
        N = h[pn]
        base = min(L1, L2)
        if N / base - 1 < HEIGHT or (N - L2) < RETRACE * (N - L1):
            continue
        pk = p1 - LOOKBACK + int(np.nanargmax(h[p1 - LOOKBACK:p1]))
        P = h[pk]
        if P / L1 - 1 < DROP:
            continue
        if np.nanmax(c[p2:t0 + 1]) > N:      # 右腳確認前已突破，不屬右側
            continue
        out.append((p1, pn, p2, t0, pk, L1, N, L2, P))
    return out


def scan_events(o, h, l, c, v, pat):
    """從確認日 t0 往後掃，第一次符合即記錄。跌破右腳 L2 則形態失效。"""
    p1, pn, p2, t0, pk, L1, N, L2, P = pat
    T = len(c)
    stop = min(T, p2 + LIFE)
    seg = l[t0:stop]
    broken = np.flatnonzero(seg < L2)
    invalid = t0 + int(broken[0]) if len(broken) else stop
    closes = c[t0:invalid]
    up = np.flatnonzero(closes > N)
    brk = t0 + int(up[0]) if len(up) else None
    pre = brk if brk is not None else invalid
    ev = {}
    if c[t0] < N:
        ev["confirm"] = t0
    half = np.flatnonzero(c[t0:pre] >= L2 + .5 * (N - L2))
    if len(half):
        ev["half"] = t0 + int(half[0])
    slope = (N - P) / (pn - pk)
    if slope < 0 and pre > t0:
        k = np.arange(pn + 1, pre)
        line = N + (k - pn) * slope
        below = c[pn + 1:pre] < line
        # 先跌到線下，再於確認日之後收盤站上線
        seen = np.concatenate([[False], np.maximum.accumulate(below)[:-1]])
        hit = np.flatnonzero((c[pn + 1:pre] > line) & seen & (k >= t0))
        if len(hit):
            ev["trend"] = pn + 1 + int(hit[0])
    if brk is not None:
        ev["break"] = brk
        for t in range(brk + 1, min(T, brk + 1 + RETEST)):
            if c[t] < N * .97:
                break
            if l[t] <= N * 1.03 and c[t] >= N:
                ev["retest"] = t
                break
    return ev, invalid, brk


def top_reclaims(h, l, c):
    """舊頸線：兩個轉折高點之間的最低點 S。收盤跌破 S 後，再收盤站回 S 即記錄。"""
    out = []
    T = len(c)
    highs = pivot_highs(h)
    for a, b in zip(highs[:-1], highs[1:]):
        if not SPAN[0] <= b - a <= SPAN[1]:
            continue
        H1, H2 = h[a], h[b]
        if not H1 * .9 <= H2 <= H1 * 1.03:
            continue
        ps = a + int(np.nanargmin(l[a:b + 1]))
        S = l[ps]
        if max(H1, H2) / S - 1 < HEIGHT:
            continue
        start = b + RIGHT
        if start >= T:
            continue
        down = np.flatnonzero(c[start:min(T, b + LIFE)] < S * .99)
        if not len(down):
            continue
        d = start + int(down[0])
        tail = c[d + 1:min(T, d + 61)]
        back = np.flatnonzero(tail > S)
        if not len(back):
            continue
        r = d + 1 + int(back[0])
        if np.nanmin(l[d:r]) > S * .95:   # 跌破後至少再下探 5%，否則只是假跌破
            continue
        out.append((r, S, d, a, b, H1, H2))
    return out


def chip_arrays(chips):
    """由對齊日線矩陣計算訊號日已知的五日法人加總與五日／二十日融資比較（無前視）。"""
    f_net, t_net, m_bal = chips["f_net"], chips["t_net"], chips["m_bal"]
    f5 = pd.DataFrame(f_net).rolling(5, min_periods=5).sum().to_numpy()
    t5 = pd.DataFrame(t_net).rolling(5, min_periods=5).sum().to_numpy()
    mb = pd.DataFrame(m_bal)
    m5 = mb.shift(5).to_numpy()
    m20 = mb.shift(20).to_numpy()
    return dict(f5=f5, t5=t5, m0=m_bal, m5=m5, m20=m20)


def attach_chips(t, chips):
    ca = chip_arrays(chips)
    i, j = t.i.to_numpy(), t.j.to_numpy()
    t = t.copy()
    for col, mat in ca.items():
        t[col] = mat[i, j]
    t["chip_valid"] = np.isfinite(t.f5) & np.isfinite(t.m0) & np.isfinite(t.m5)
    t["chip20_valid"] = np.isfinite(t.f5) & np.isfinite(t.m0) & np.isfinite(t.m20)
    t["foreign_buy"] = np.isfinite(t.f5) & (t.f5 > 0)
    t["trust_buy"] = np.isfinite(t.t5) & (t.t5 > 0)
    t["margin_down"] = np.isfinite(t.m0) & np.isfinite(t.m5) & (t.m0 < t.m5)
    t["margin20_down"] = np.isfinite(t.m0) & np.isfinite(t.m20) & (t.m0 < t.m20)
    t["fm"] = t.chip_valid & t.foreign_buy & t.margin_down
    t["fm20"] = t.chip20_valid & t.foreign_buy & t.margin20_down
    return t


def detect(b, y, y3, start, stop=None, chips=None):
    """b: 單一期間的寬表 (o,h,l,c,amt,vol)。回傳每檔每個訊號一列。"""
    dates, ids = b.c.index, b.c.columns
    O, H, L, C, A, V = (b[k].to_numpy() for k in ["o", "h", "l", "c", "amt", "vol"])
    liquid = (b.amt.rolling(20).mean() >= 20e6).to_numpy()
    vavg = b.vol.shift(1).rolling(20).mean().to_numpy()
    ma60 = b.c.rolling(60).mean().to_numpy()
    first = dates.searchsorted(pd.Timestamp(start))
    last = len(dates) if stop is None else dates.searchsorted(pd.Timestamp(stop))
    rows = []
    for j in range(len(ids)):
        o, h, l, c, v = O[:, j], H[:, j], L[:, j], C[:, j], V[:, j]
        if np.isnan(c).all():
            continue
        for pat in w_patterns(h, l, c):
            p1, pn, p2, t0, pk, L1, N, L2, P = pat
            ev, invalid, brk = scan_events(o, h, l, c, v, pat)
            feet = np.nanmean(v[max(0, p2 - 2):p2 + 3]) / max(np.nanmean(v[max(0, p1 - 2):p1 + 3]), 1)
            for kind, i in ev.items():
                if not first <= i < last or not liquid[i, j]:
                    continue
                rows.append((kind, i, j, p1, pn, p2, t0, L1, N, L2, P, feet,
                             V[i, j] / vavg[i, j] if vavg[i, j] else np.nan,
                             C[i, j] / N - 1, C[i, j] > ma60[i, j], i - p2))
        for r, S, d, a, bb, H1, H2 in top_reclaims(h, l, c):
            if first <= r < last and liquid[r, j]:
                rows.append(("reclaim", r, j, a, bb, d, r, H1, S, H2, H1, np.nan,
                             V[r, j] / vavg[r, j] if vavg[r, j] else np.nan,
                             C[r, j] / S - 1, C[r, j] > ma60[r, j], r - d))
    t = pd.DataFrame(rows, columns="kind i j p1 pn p2 t0 L1 neck L2 P feet volume_ratio "
                     "over_neck above60 age".split())
    t = t.sort_values(["kind", "i", "j"]).drop_duplicates(["kind", "i", "j"]).reset_index(drop=True)
    t["day"] = dates[t.i]
    t["stock"] = ids[t.j]
    t["yoy"] = y[t.i, t.j]
    t["yoy3"] = y3[t.i, t.j]
    t["growth"] = (t.yoy > 0) & (t.yoy3 >= 20)
    if chips is not None and "f_net" in chips:
        t = attach_chips(t, chips)
    return t


def simulate_levels(arrays, i, j, stop_px, target_px, horizon, end):
    """與 g.simulate 同成本與跳空規則，但停損停利用價位（右腳下緣、等幅目標）。"""
    o, h, l, enter, sell = arrays
    first = i + 1
    due = first + horizon
    if due >= end:
        return "censored", None, None, None
    if not enter[first, j]:
        return "skip", None, None, None
    buy = o[first, j] * 1.001
    stop = max(stop_px, buy * .8)
    target = max(target_px, buy * 1.05)
    if buy <= stop:
        return "skip", None, None, None
    delayed = False
    for k in range(first, end):
        if not sell[k, j]:
            if l[k, j] <= stop:
                delayed = True
            continue
        op = o[k, j]
        if delayed or k >= due:
            price, reason = op, "delayed_stop" if delayed else "time"
        elif op <= stop:
            price, reason = op, "gap_stop"
        elif op >= target:
            price, reason = op, "gap_target"
        elif l[k, j] <= stop:
            price, reason = stop, "stop"
        elif h[k, j] >= target:
            price, reason = target, "target"
        else:
            continue
        return reason, k, 100 * (price * .999 / buy - 1 - .006), buy
    return "open", None, None, buy


def pattern_trades(events, arrays, dates, end, horizon=60):
    rows = []
    for e in events.itertuples():
        if e.kind == "reclaim":
            stop_px, target_px = e.neck * .95, e.neck * 1.15
        else:
            stop_px = e.L2 * .99
            target_px = e.neck + (e.neck - min(e.L1, e.L2))
        rows.append(simulate_levels(arrays, e.i, e.j, stop_px, target_px, horizon, end))
    out = events.copy()
    out[["reason", "exit_i", "net", "buy_adj"]] = pd.DataFrame(rows, index=events.index)
    out["entry"] = [dates[i + 1] if pd.notna(b) else pd.NaT for i, b in zip(out.i, out.buy_adj)]
    out["exit"] = [dates[int(k)] if pd.notna(k) else pd.NaT for k in out.exit_i]
    return out


def benchmark(b, arrays, horizon):
    """同日所有流動科技股、同持有期的等權淨報酬，用來算超額報酬。"""
    o = arrays[0]
    liquid = (b.amt.rolling(20).mean() >= 20e6).to_numpy()
    buy = np.roll(o, -1, axis=0) * 1.001
    sell = np.roll(o, -(1 + horizon), axis=0) * .999
    r = 100 * (sell / buy - 1 - .006)
    r[-(horizon + 1):] = np.nan
    r = np.where(liquid & np.isfinite(r), r, np.nan)
    cnt = np.isfinite(r).sum(axis=1)
    tot = np.nansum(r, axis=1)
    mean = np.where(cnt > 0, tot / np.maximum(cnt, 1), np.nan)
    return pd.Series(mean, index=b.c.index)


RULES = {"20d": ("fixed", g.EXITS["20d"]), "60d": ("fixed", g.EXITS["60d"]),
         "60d_20_20": ("fixed", g.EXITS["60d_20_20"]), "pattern": ("levels", 60)}


def backtest(events, b, arrays, end):
    dates = b.c.index
    bench = {h: benchmark(b, arrays, h) for h in (20, 60)}
    out = []
    for rule, (mode, spec) in RULES.items():
        if mode == "fixed":
            t = g.trade_table(events, arrays, dates, spec, end)
        else:
            t = pattern_trades(events, arrays, dates, end, spec)
        t["rule"] = rule
        if rule in ("20d", "60d"):
            t["excess"] = t.net - bench[int(rule[:-1])].reindex(t.day).to_numpy()
        out.append(t)
    return pd.concat(out, ignore_index=True)


def run_all():
    OUT.mkdir(parents=True, exist_ok=True)
    frames = []
    for label, start, stop in [("old", "2012-01-01", "2017-01-01"), ("new", "2017-01-01", None)]:
        b, s = data.load(label)
        dates = b.c.index
        arrays = g.market_arrays(b)
        ev = detect(b, s["y"], s["y3"], start, stop, chips=s)
        ev["sector"] = s["sector"][ev.j]
        print(label, "events", len(ev), ev.kind.value_counts().to_dict(), flush=True)
        t = backtest(ev, b, arrays, len(dates))
        t["era"] = label
        frames.append(t)
    trades = pd.concat(frames, ignore_index=True)
    trades.to_pickle(CACHE / "neck_trades.pkl")
    return trades


PERIODS = [("2012-16", "2012", "2017"), ("2017-23", "2017", "2024"), ("2024-26", "2024", "2027")]


def filters(t):
    out = {
        "all": t.index == t.index,
        "growth": t.growth,
        "quiet_foot": t.feet < 1,
        "growth_quiet": t.growth & (t.feet < 1),
        "vol15": t.volume_ratio >= 1.5,
        "growth_vol15": t.growth & (t.volume_ratio >= 1.5),
        "above60": t.above60,
        "growth_above60": t.growth & t.above60,
    }
    if "fm" in t:
        out.update(
            foreign_buy=t.foreign_buy,
            margin_down=t.margin_down,
            fm=t.fm,
            fm20=t.fm20,
        )
    return out


def row_stats(x):
    s = g.stats(x)
    closed = x.dropna(subset=["net"])
    s["excess"] = round(float(closed.excess.mean()), 3) if "excess" in closed and closed.excess.notna().any() else None
    s["equal_day"] = round(float(closed.groupby("day").net.mean().mean()), 3) if len(closed) else None
    return s


def summarize(trades):
    rows, kept = [], []
    for (kind, rule), t in trades.groupby(["kind", "rule"], sort=False):
        for name, mask in filters(t).items():
            for period, a, z in PERIODS:
                part = t[mask & (t.day >= a) & (t.day < z)].sort_values(["i", "j"], kind="stable")
                if part.empty:
                    continue
                part = g.independent(part)
                kept.append(part.assign(filter=name, period=period))
                rows.append(dict(kind=kind, rule=rule, filter=name, period=period, **row_stats(part)))
    return pd.DataFrame(rows), pd.concat(kept, ignore_index=True)


def yearly(kept, kind, rule, name):
    t = kept[(kept.kind == kind) & (kept.rule == rule) & (kept["filter"] == name)]
    return pd.DataFrame([dict(year=y, **row_stats(z)) for y, z in t.groupby(t.day.dt.year)])


def market_features(b):
    """以流動科技股等權指數代表大盤，兩個年代都能一致計算。"""
    liquid = b.amt.rolling(20).mean() >= 20e6
    ret = b.c.pct_change(fill_method=None).where(liquid.shift(1, fill_value=False))
    index = (1 + ret.mean(axis=1).fillna(0)).cumprod()
    stock60 = b.c / b.c.shift(60) - 1
    return dict(mkt_dd=index / index.rolling(60).max() - 1,
                mkt_trend=index / index.rolling(60).mean() - 1,
                rs60=stock60.sub(index / index.shift(60) - 1, axis=0))


def add_features(trades):
    parts = []
    for label in ("old", "new"):
        t = trades[trades.era == label].copy()
        if t.empty:
            continue
        b, _ = data.load(label)
        f = market_features(b)
        t["mkt_dd"] = f["mkt_dd"].to_numpy()[t.i]
        t["mkt_trend"] = f["mkt_trend"].to_numpy()[t.i]
        t["rs60"] = f["rs60"].to_numpy()[t.i, t.j]
        parts.append(t)
    t = pd.concat(parts)
    w = t.kind != "reclaim"
    t["higher_low"] = np.where(w, t.L2 / t.L1 - 1, np.nan)
    t["height"] = np.where(w, t.neck / np.minimum(t.L1, t.L2) - 1, np.nan)
    t["drop"] = np.where(w, t.P / t.L1 - 1, np.nan)
    t["span"] = t.p2 - t.p1
    return t


FEATURES = ["higher_low", "height", "drop", "span", "age", "volume_ratio", "feet",
            "over_neck", "rs60", "mkt_dd", "mkt_trend", "yoy3"]


def buckets(kept, kind, rule, target, train="2017-23", q=5):
    """以訓練期切點分五組，再套用到其他兩期，看方向是否一致。"""
    t = kept[(kept.kind == kind) & (kept.rule == rule) & (kept["filter"] == "all")]
    t = t.dropna(subset=[target])
    rows = []
    for f in FEATURES:
        base = t.loc[t.period == train, f].dropna()
        if base.nunique() < q:
            continue
        edges = np.unique(np.quantile(base, np.linspace(0, 1, q + 1)))
        edges[0], edges[-1] = -np.inf, np.inf
        for period, z in t.groupby("period"):
            cut = pd.cut(z[f], edges, labels=False)
            m = z.groupby(cut)[target].agg(["mean", "size"])
            win = z.groupby(cut).net.apply(lambda x: (x > 0).mean() * 100)
            for k in m.index:
                rows.append(dict(kind=kind, feature=f, period=period, bucket=int(k),
                                 lo=edges[int(k)], hi=edges[int(k) + 1], n=int(m.at[k, "size"]),
                                 mean=m.at[k, "mean"], win=win.at[k]))
    return pd.DataFrame(rows)


def episodes(days, gap=20):
    """相隔超過 gap 個日曆日即視為不同的大盤回檔段。"""
    d = pd.Series(sorted(set(days)))
    return (d.diff().dt.days > gap).cumsum().set_axis(d.values)


def block_ci(t, col="net", seed=2330):
    """以回檔段為單位重抽，避免同一段急跌的大量訊號被當成獨立樣本。"""
    t = t.dropna(subset=[col])
    if t.empty:
        return [np.nan, np.nan], [np.nan, np.nan], 0
    ep = episodes(t.day).reindex(t.day).to_numpy()
    g_ = pd.DataFrame(dict(ep=ep, win=(t.net > 0).to_numpy(), x=t[col].to_numpy())).groupby("ep")
    s = g_.agg(w=("win", "sum"), n=("win", "size"), x=("x", "sum"))
    k = len(s)
    if k < 2:
        return [np.nan, np.nan], [np.nan, np.nan], k
    draws = np.random.default_rng(seed).integers(0, k, (5000, k))
    n = s.n.to_numpy()[draws].sum(1)
    rate = 100 * s.w.to_numpy()[draws].sum(1) / n
    mean = s.x.to_numpy()[draws].sum(1) / n
    return np.percentile(rate, [2.5, 97.5]).round(1).tolist(), np.percentile(mean, [2.5, 97.5]).round(2).tolist(), k


def chip_pullback_study(trades_feat, dd=-.10, seed=2330):
    """檢驗大盤回檔時，五日外資買超與五日／二十日融資減少對趨勢線訊號的效果。"""
    rows, paired_rows = [], []
    groups = [
        ("all", lambda x: x.index == x.index),
        ("chip_valid", lambda x: x.chip_valid),
        ("foreign_buy", lambda x: np.isfinite(x.f5) & x.foreign_buy),
        ("foreign_not_buy", lambda x: np.isfinite(x.f5) & ~x.foreign_buy),
        ("margin_down", lambda x: np.isfinite(x.m0) & np.isfinite(x.m5) & x.margin_down),
        ("margin_up_flat", lambda x: np.isfinite(x.m0) & np.isfinite(x.m5) & ~x.margin_down),
        ("fm", lambda x: x.fm),
        ("not_fm", lambda x: x.chip_valid & ~x.fm),
        ("margin20_down", lambda x: np.isfinite(x.m0) & np.isfinite(x.m20) & x.margin20_down),
        ("fm20", lambda x: x.fm20),
        ("not_fm20", lambda x: x.chip20_valid & ~x.fm20),
    ]
    for rule in ("60d", "20d", "60d_20_20"):
        sub = trades_feat[(trades_feat.kind == "trend") & (trades_feat.rule == rule)]
        for mode in ("frozen_pb", "rule_pb", "pipeline_all"):
            for period, a, z in PERIODS:
                p = sub[(sub.day >= a) & (sub.day < z)].sort_values(["i", "j"], kind="stable")
                if mode == "pipeline_all":
                    base = g.independent(p)
                    base = base[base.mkt_dd <= dd]
                elif mode == "frozen_pb":
                    base = g.independent(p[p.mkt_dd <= dd])
                else:
                    base = p[p.mkt_dd <= dd]
                for gname, fn in groups:
                    part = base[fn(base)]
                    if mode == "rule_pb":
                        part = g.independent(part)
                    c = part.dropna(subset=["net"])
                    if c.empty:
                        continue
                    has_ex = "excess" in c and c.excess.notna().any()
                    w_ci, ex_ci, ep = block_ci(c, "excess" if has_ex else "net", seed=seed)
                    _, m_ci, _ = block_ci(c, "net", seed=seed)
                    rows.append(dict(
                        rule=rule, mode=mode, period=period, group=gname, n=len(c), episodes=ep,
                        win=round((c.net > 0).mean() * 100, 1), win_ci=w_ci,
                        mean=round(c.net.mean(), 2), median=round(c.net.median(), 2), mean_ci=m_ci,
                        excess=round(c.excess.mean(), 2) if has_ex else None,
                        med_excess=round(c.excess.median(), 2) if has_ex else None,
                        excess_ci=ex_ci if has_ex else None,
                    ))

    # 同日／同回檔段配對差額與向量化段落重抽 95% 區間（固定 60d 回檔進場點）
    sub60 = trades_feat[(trades_feat.kind == "trend") & (trades_feat.rule == "60d")]
    for tag, vcol, hcol in [("fm_5d", "chip_valid", "fm"), ("fm_20d", "chip20_valid", "fm20")]:
        for period, a, z in PERIODS:
            p = g.independent(sub60[(sub60.day >= a) & (sub60.day < z) & (sub60.mkt_dd <= dd)].sort_values(["i", "j"], kind="stable"))
            p = p[p[vcol]].dropna(subset=["net", "excess"]).copy()
            p["hit"] = p[hcol].astype(int)
            p["ep"] = episodes(p.day).reindex(p.day).to_numpy()
            by_day = p.groupby(["day", "hit"]).net.mean().unstack().dropna()
            d_diff = (by_day[1] - by_day[0]) if (0 in by_day and 1 in by_day) else pd.Series(dtype=float)
            by_ep = p.groupby(["ep", "hit"]).excess.mean().unstack().dropna()
            e_diff = (by_ep[1] - by_ep[0]) if (0 in by_ep and 1 in by_ep) else pd.Series(dtype=float)

            agg = p.assign(
                n1=p.hit, n0=1 - p.hit,
                s1=np.where(p.hit == 1, p.excess, 0.0),
                s0=np.where(p.hit == 0, p.excess, 0.0),
            ).groupby("ep").agg(n1=("n1", "sum"), n0=("n0", "sum"), s1=("s1", "sum"), s0=("s0", "sum"))
            k = len(agg)
            draws = np.random.default_rng(seed).integers(0, k, (5000, k))
            N1 = agg.n1.to_numpy()[draws].sum(1)
            N0 = agg.n0.to_numpy()[draws].sum(1)
            S1 = agg.s1.to_numpy()[draws].sum(1)
            S0 = agg.s0.to_numpy()[draws].sum(1)
            ok = (N1 > 0) & (N0 > 0)
            diff_draws = S1[ok] / N1[ok] - S0[ok] / N0[ok]
            diff_ci = np.percentile(diff_draws, [2.5, 97.5]).round(2).tolist() if ok.any() else [np.nan, np.nan]
            ex1 = p.loc[p.hit == 1, "excess"].mean()
            ex0 = p.loc[p.hit == 0, "excess"].mean()
            paired_rows.append(dict(
                scheme=tag, period=period,
                n_yes=int((p.hit == 1).sum()), n_no=int((p.hit == 0).sum()),
                excess_yes=round(float(ex1), 2), excess_no=round(float(ex0), 2),
                diff=round(float(ex1 - ex0), 2), diff_ci=diff_ci,
                same_day_n=int(len(d_diff)),
                same_day_diff=round(float(d_diff.mean()), 2) if len(d_diff) else None,
                same_ep_n=int(len(e_diff)),
                same_ep_diff=round(float(e_diff.mean()), 2) if len(e_diff) else None,
            ))
    return pd.DataFrame(rows), pd.DataFrame(paired_rows)


def active_patterns(b, asof=None, recent=10):
    """截至 asof 仍有效（右腳未破、尚未突破或剛突破）的 W 底，以及近期站回舊頸線者。"""
    dates, ids = b.c.index, b.c.columns
    last = len(dates) - 1 if asof is None else dates.get_loc(pd.Timestamp(asof))
    sub = b.iloc[:last + 1]
    O, H, L, C, V = (sub[k].to_numpy() for k in ["o", "h", "l", "c", "vol"])
    liquid = (sub.amt.rolling(20).mean() >= 20e6).to_numpy()[-1]
    rows = []
    for j in range(len(ids)):
        if not liquid[j]:
            continue
        o, h, l, c, v = O[:, j], H[:, j], L[:, j], C[:, j], V[:, j]
        for pat in w_patterns(h, l, c):
            p1, pn, p2, t0, pk, L1, N, L2, P = pat
            if last - p2 >= LIFE:
                continue
            ev, invalid, brk = scan_events(o, h, l, c, v, pat)
            if invalid <= last:
                continue
            if brk is not None and last - brk > recent:
                continue
            slope = (N - P) / (pn - pk)
            line = N + (last - pn) * slope
            rows.append(dict(stock=ids[j], state="break" if brk is not None else "right_side",
                             left=dates[p1].date(), neck_day=dates[pn].date(), right=dates[p2].date(),
                             L1=L1, L2=L2, neck=N, close=c[-1], to_neck=c[-1] / N - 1,
                             trend_line=line, above_trend=c[-1] > line,
                             **{k: dates[i].date() for k, i in ev.items()}))
        for r, S, d, a, bb, H1, H2 in top_reclaims(h, l, c):
            if last - r <= recent:
                rows.append(dict(stock=ids[j], state="reclaim", neck=S, close=c[-1],
                                 to_neck=c[-1] / S - 1, reclaim=dates[r].date(), breakdown=dates[d].date()))
    return pd.DataFrame(rows)


def sensitivity(changes, kinds=("trend", "confirm"), dd=-.10):
    """改一個形態參數重跑，只看大盤回檔時的 60 日固定持有，與同日全體比較。"""
    saved = {k: globals()[k] for k in changes}
    globals().update(changes)
    try:
        rows = []
        for label, start, stop, periods in [("old", "2012-01-01", "2017-01-01", [("2012-16", "2012", "2017")]),
                                            ("new", "2017-01-01", None, PERIODS[1:])]:
            b, s = data.load(label)
            arrays = g.market_arrays(b)
            ev = detect(b, s["y"], s["y3"], start, stop)
            ev = ev[ev.kind.isin(kinds)]
            mdd = market_features(b)["mkt_dd"].to_numpy()
            ev = ev[mdd[ev.i] <= dd]
            t = g.trade_table(ev, arrays, b.c.index, g.EXITS["60d"], len(b.c))
            t["excess"] = t.net - benchmark(b, arrays, 60).reindex(t.day).to_numpy()
            for kind in kinds:
                for period, a, z in periods:
                    part = t[(t.kind == kind) & (t.day >= a) & (t.day < z)].sort_values(["i", "j"])
                    part = g.independent(part).dropna(subset=["net"])
                    rows.append(dict(kind=kind, period=period, n=len(part),
                                     win=round((part.net > 0).mean() * 100, 1),
                                     mean=round(part.net.mean(), 2), excess=round(part.excess.mean(), 2)))
        return pd.DataFrame(rows)
    finally:
        globals().update(saved)


def episode_table(feat, dd=-.10, min_n=10):
    """回檔逾一成＋站上下降趨勢線（停利停損各 20%，最長 60 日）的逐段表現。"""
    parts = []
    sub = feat[(feat.kind == "trend") & (feat.rule == "60d_20_20")]
    for period, _, _ in PERIODS:
        z = sub[(sub.period == period) & (sub.mkt_dd <= dd)].dropna(subset=["net"])
        parts.append(z)
    all_z = pd.concat(parts, ignore_index=True).sort_values("day")
    all_z["ep"] = episodes(all_z.day).reindex(all_z.day).to_numpy()
    rows = []
    for _, grp in all_z.groupby("ep"):
        if len(grp) < min_n:
            continue
        d0, d1 = grp.day.min(), grp.day.max()
        span = d0.strftime("%Y/%m") if d0.strftime("%Y/%m") == d1.strftime("%Y/%m") else f"{d0.strftime('%Y/%m')}–{d1.strftime('%m')}"
        fm_g = grp[grp.fm] if "fm" in grp else pd.DataFrame()
        fm20_g = grp[grp.fm20] if "fm20" in grp else pd.DataFrame()
        rows.append(dict(
            span=span, start=str(d0.date()), end=str(d1.date()),
            n=len(grp), win=round((grp.net > 0).mean() * 100, 1), mean=round(grp.net.mean(), 1),
            fm_n=len(fm_g), fm_win=round((fm_g.net > 0).mean() * 100, 1) if len(fm_g) else None,
            fm20_n=len(fm20_g), fm20_win=round((fm20_g.net > 0).mean() * 100, 1) if len(fm20_g) else None,
        ))
    return pd.DataFrame(rows)


def write_outputs(trades):
    """把報告用到的彙總表與圖表資料全部寫進 research/lin_neck。"""
    OUT.mkdir(parents=True, exist_ok=True)
    summary, kept = summarize(trades)
    summary.to_csv(OUT / "neck_summary.csv", index=False)
    feat = add_features(kept[kept["filter"] == "all"])
    feat.to_pickle(CACHE / "neck_kept_feat.pkl")
    buckets_all = [buckets(feat, kind, rule, target).assign(rule=rule)
                   for kind in KINDS for rule, target in [("20d", "excess"), ("60d_20_20", "net")]]
    pd.concat(buckets_all).to_csv(OUT / "neck_buckets.csv", index=False)
    regime, dd_rows = [], []
    for kind in KINDS:
        for period, _, _ in PERIODS:
            base = feat[(feat.kind == kind) & (feat.period == period)].dropna(subset=["net"])
            t = base[base.rule == "60d"]
            for grp, z in [("calm", t[t.mkt_dd > -.10]), ("pullback", t[t.mkt_dd <= -.10])]:
                regime.append(dict(kind=kind, period=period, group=grp, n=len(z),
                                   win=round((z.net > 0).mean() * 100, 1), mean=round(z.net.mean(), 2),
                                   excess=round(z.excess.mean(), 2)))
            for rule in ("60d_20_20", "60d"):
                z = base[(base.rule == rule) & (base.mkt_dd <= -.10)]
                if len(z) < 5:
                    continue
                ci, mci, ep = block_ci(z)
                dd_rows.append(dict(kind=kind, rule=rule, period=period, n=len(z), episodes=ep,
                                    win=round((z.net > 0).mean() * 100, 1), win_ci=ci,
                                    mean=round(z.net.mean(), 2), mean_ci=mci,
                                    excess=round(z.excess.mean(), 2) if z.excess.notna().any() else None))
    pd.DataFrame(regime).to_csv(OUT / "neck_regime.csv", index=False)
    pd.DataFrame(dd_rows).to_csv(OUT / "neck_dd.csv", index=False)
    episode_table(feat).to_csv(OUT / "neck_episodes.csv", index=False)

    if "fm" in trades:
        trades_feat = add_features(trades[trades.kind == "trend"])
        chips_df, paired_df = chip_pullback_study(trades_feat)
        chips_df.to_csv(OUT / "neck_chips.csv", index=False)
        paired_df.to_csv(OUT / "neck_chips_paired.csv", index=False)

    bench = []
    for label, a, z in [("old", "2012", "2017"), ("new", "2017", "2024"), ("new", "2024", "2027")]:
        b, _ = data.load(label)
        r = benchmark_matrix(b, 60)
        dd = market_features(b)["mkt_dd"].to_numpy()
        inside = (b.c.index >= a) & (b.c.index < z)
        for name, sel in [("dd_le_10", inside & (dd <= -.10)), ("dd_gt_10", inside & (dd > -.10))]:
            x = r[sel]
            x = x[np.isfinite(x)]
            bench.append(dict(period=a + "-" + z, group=name, days=int(sel.sum()), n=len(x),
                              win=round((x > 0).mean() * 100, 1), mean=round(x.mean(), 2)))
    pd.DataFrame(bench).to_csv(OUT / "neck_bench.csv", index=False)
    b, s = data.load("new")
    one = b.loc[:, b.columns.get_level_values(1) == "3661"]
    h, l, c = (one[k].iloc[:, 0].to_numpy() for k in "hlc")
    d = one.index
    for p1, pn, p2, t0, pk, L1, N, L2, P in w_patterns(h, l, c):
        if d[p2] == pd.Timestamp("2026-11-06"):
            info = dict(p1=str(d[p1].date()), pn=str(d[pn].date()), p2=str(d[p2].date()),
                        t0=str(d[t0].date()), pk=str(d[pk].date()), L1=float(L1), N=float(N),
                        L2=float(L2), P=float(P), ipk=int(pk), ipn=int(pn))
    start = int(info["ipk"]) - 3
    pd.DataFrame(dict(day=d[start:].strftime("%Y-%m-%d"), c=c[start:], h=h[start:], l=l[start:],
                      i=np.arange(start, len(d)))).to_csv(OUT / "chart_3661.csv", index=False)
    (OUT / "chart_3661.json").write_text(json.dumps(info), encoding="utf-8")
    active = active_patterns(b, recent=5)
    last = len(b.c) - 1
    ids = b.c.columns
    if "name" in s:
        active["name"] = active.stock.map(pd.Series(s["name"], index=ids))
    active["yoy3"] = active.stock.map(pd.Series(s["y3"][last], index=ids))
    active["sector"] = active.stock.map(pd.Series(s["sector"], index=ids))
    if "f_net" in s:
        ca = chip_arrays(s)
        active["f5_lots"] = active.stock.map(pd.Series(ca["f5"][last] / 1000.0, index=ids)).round(1)
        active["t5_lots"] = active.stock.map(pd.Series(ca["t5"][last] / 1000.0, index=ids)).round(1)
        active["m5"] = active.stock.map(pd.Series(ca["m5"][last], index=ids))
        active["m20"] = active.stock.map(pd.Series(ca["m20"][last], index=ids))
        active["m0"] = active.stock.map(pd.Series(ca["m0"][last], index=ids))
    active.drop_duplicates().to_csv(OUT / "neck_active_20261218.csv", index=False, encoding="utf-8-sig")


def benchmark_matrix(b, horizon):
    """每檔流動科技股、每天進場持有 horizon 日的淨報酬矩陣。"""
    o = b.o.to_numpy()
    liquid = (b.amt.rolling(20).mean() >= 20e6).to_numpy()
    buy = np.roll(o, -1, axis=0) * 1.001
    sell = np.roll(o, -(1 + horizon), axis=0) * .999
    r = 100 * (sell / buy - 1 - .006)
    r[-(horizon + 1):] = np.nan
    return np.where(liquid & np.isfinite(r), r, np.nan)


if __name__ == "__main__":
    write_outputs(run_all())
