"""強哥研究第十五輪。規格見 research/lin_round15/design.md，僅供離線研究。"""
import sys as _sys; from pathlib import Path as _Path; [_sys.path.insert(0, _p) for _p in (str(_Path(__file__).resolve().parents[1]), str(_Path(__file__).resolve().parent)) if _p not in _sys.path]
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "research" / "lin_round15"
CACHE = ROOT / ".local" / "lin_v2" / "neck"
ETF = OUT / "0050.csv"
PERIODS = {"2012-16": ("old", 2012, 2017), "2017-23": ("new", 2017, 2024),
           "2024-26": ("new", 2024, 2027)}
ALL = "2012-26"
NAMES = dict(S1="光頭長紅", S2="光腳長黑", S3="低檔錘子", S4="高檔流星", S5="多頭中繼紡錘",
             T1="過前高", T2="破前低", T3="低檔多頭吞噬", T4="高檔空頭吞噬", T5="低檔貫穿線",
             T6="高檔烏雲蓋頂", R1="低檔晨星", R2="高檔夜星", R3="紅三兵", R4="三隻烏鴉",
             R5="一紅吃三黑", R6="高檔兩黑夾一紅", B2="錘子後過高", B3="錘子後連兩次過高",
             H2="流星後破低", H3="流星後連兩次破低")
BEAR = {"S2", "S4", "T2", "T4", "T6", "R2", "R4", "R6", "H2", "H3"}
STEPS = {"底部": ["S3", "B2", "B3"], "頭部": ["S4", "H2", "H3"]}


def fetch_etf(env):
    from dotenv import load_dotenv
    load_dotenv(env)
    from app import db
    tmp = ETF.with_suffix(".part")
    with db._cursor() as cur, tmp.open("wb") as f:
        cur.copy_expert("""COPY (SELECT trade_date AS day, adj_open AS o, adj_high AS h,
            adj_low AS l, adj_close AS c FROM price_daily WHERE stock_id='0050'
            AND trade_date BETWEEN '2011-06-01' AND '2026-12-18' ORDER BY trade_date)
            TO STDOUT WITH CSV HEADER""", f)
    tmp.replace(ETF)


def lag(x, n=1):
    return x.shift(n, fill_value=False) if x.dtypes.iloc[0] == bool else x.shift(n)


def signals(o, h, l, c, liquid, peers=None):
    """One row per trading session. All inputs and outputs are day × security frames."""
    p, op = lag(c), lag(o)
    span = h - l
    body = (c - o).abs()
    top, bottom = np.maximum(c, o), np.minimum(c, o)
    up, down = h - top, bottom - l
    red, black = c > o, c < o
    eps = 1e-10  # Inclusive boundaries on decimal prices
    long = body + eps >= .04 * p
    small = (span > 0) & (body <= .30 * span + eps)
    lo, hi = l.rolling(60).min(), h.rolling(60).max()
    low = (hi > lo) & (c <= lo + .25 * (hi - lo) + eps) & (c < lag(c, 5))
    high = (hi > lo) & (c >= lo + .75 * (hi - lo) - eps) & (c > lag(c, 5))
    ma = c.rolling(20).mean()
    bull = (c > ma) & (ma > lag(ma, 5))

    def wick(a, b):
        return ((span + eps >= .03 * p) & (a + eps >= 2 * body) &
                (a + eps >= .5 * span) & (b <= .2 * span + eps))

    s = dict(S1=red & long & (up <= .1 * span + eps),
             S2=black & long & (down <= .1 * span + eps),
             S3=lag(low) & wick(down, up), S4=lag(high) & wick(up, down),
             S5=lag(bull) & small & (span + eps >= .02 * p) &
             (np.minimum(up, down) + eps >= .25 * span) & (l >= lag(l)))
    engulf = (o <= lag(bottom)) & (c >= lag(top))
    strong = body + eps >= .02 * p
    mid = (op + p) / 2
    s.update(T1=c > lag(h), T2=c < lag(l),
             T3=lag(low, 2) & lag(black) & red & engulf & strong,
             T4=lag(high, 2) & lag(red) & black & (c <= op) & (o >= p) & strong,
             T5=lag(low, 2) & lag(black & long) & (o < lag(l)) & (c > mid) & (c < op),
             T6=lag(high, 2) & lag(red & long) & (o > lag(h)) & (c < mid) & (c > op))

    def three(color, shadow, advancing):
        good = color & (body + eps >= .015 * p) & (shadow <= .3 * span + eps)
        follow = good & advancing & (o >= lag(bottom)) & (o <= lag(top))
        return lag(good, 2) & lag(follow) & follow

    s.update(R1=lag(low, 3) & lag(black & long, 2) & lag(small & (top < p)) & red & (c > lag(mid)),
             R2=lag(high, 3) & lag(red & long, 2) & lag(small & (bottom > p)) & black & (c < lag(mid)),
             R3=three(red, up, c > p), R4=three(black, down, c < p),
             R5=lag(black, 3) & lag(black, 2) & lag(black) & red &
             (o <= p.rolling(3).min()) & (c >= op.rolling(3).max()),
             R6=lag(high, 3) & lag(black, 2) & lag(red) & black & (c < lag(p)) & (c < op))
    s = {k: v & liquid for k, v in s.items()}
    for (first, second, third), trigger in zip(STEPS.values(), ("T1", "T2")):
        s[second] = lag(s[first]) & s[trigger]
        s[third] = lag(s[second]) & s[trigger]
    if peers is not None:
        ret = np.floor((c / p - 1) * 100 + eps)
        size = np.floor(body / p * 100 + eps)
        prior = np.floor((c / lag(c, 5) - 1) * 20 + eps)
        for k, group, bucket in [
                ("S1", red & long, size), ("S2", black & long, size),
                ("S3", lag(low) & (span + eps >= .03 * p), lag(prior)),
                ("T3", lag(low, 2) & lag(black) & red & strong, lag(prior, 2))]:
            peers[k] = (group & liquid, ret, bucket)
    return s


def matched(o, masks, peers):
    out = []
    five = o.shift(-6) / o.shift(-1) - 1
    for code, (eligible, ret, bucket) in peers.items():
        i, j = np.nonzero((eligible & five.notna()).to_numpy())
        frame = pd.DataFrame(dict(day=o.index[i], hit=masks[code].to_numpy()[i, j],
                                  ret=ret.to_numpy()[i, j], bucket=bucket.to_numpy()[i, j],
                                  raw=five.to_numpy()[i, j]))
        frame["control"] = frame.raw.where(~frame.hit)
        means = frame.groupby(["day", "ret", "bucket"]).control.transform("mean")
        frame["excess"] = frame.raw - means
        use = frame[frame.hit & frame.excess.notna()]
        by_day = use.groupby("day").agg(n=("raw", "size"), raw=("raw", "mean"), excess=("excess", "mean"))
        out.append(by_day.reset_index().assign(code=code, hold=5))
    return pd.concat(out, ignore_index=True)


def daily(o, c, liquid, masks, etf=False):
    """Call per period after pattern detection, so future prices cannot cross a boundary."""
    parts = []
    gap = (o.shift(-1) / c - 1).where(liquid)
    gap_base = np.nanmean(gap.to_numpy()) if etf else gap.mean(axis=1)
    gap_diff = gap.sub(gap_base, axis=0).to_numpy()
    for hold in (0, 1, 5, 20):
        raw = (o.shift(-1) / c if hold == 0 else o.shift(-1-hold) / o.shift(-1)) - 1
        values = raw.where(liquid).to_numpy()
        if etf:
            base = np.full(len(o), np.nanmean(values))
        else:
            base = raw.where(liquid).mean(axis=1).to_numpy()
        for code, mask in masks.items():
            i, j = np.nonzero(mask.to_numpy() & np.isfinite(values))
            count = np.bincount(i, minlength=len(o))
            ix = count > 0
            mean = np.bincount(i, weights=values[i, j], minlength=len(o))[ix] / count[ix]
            overnight = np.bincount(i, weights=gap_diff[i, j], minlength=len(o))[ix] / count[ix]
            parts.append(pd.DataFrame(dict(day=o.index[ix], code=code, hold=hold, n=count[ix], gap=overnight,
                                           raw=mean, excess=mean-base[ix])))
    return pd.concat(parts, ignore_index=True)


def t_stats(x, clock, hold):
    n = len(x)
    if n < 2:
        return np.nan, np.nan
    z = np.zeros(clock[-1] + 1)
    z[clock] = x - x.mean()
    ss = z @ z
    hac = ss + sum(2 * (1 - k / hold) * (z[k:] @ z[:-k]) for k in range(1, hold))
    return tuple(x.mean() * np.sqrt(n * (n-1) / v) if v > 0 else np.nan for v in (ss, hac))


def summarize(events, dates):
    rows = []
    for period in [*PERIODS, ALL]:
        data = events if period == ALL else events[events.period == period]
        groups = {(k, h): g for (k, h), g in data.groupby(["code", "hold"])}
        for code in NAMES:
            for hold in (0, 1, 5, 20):
                g = groups.get((code, hold), data.iloc[:0])
                t, nw = t_stats(g.excess.to_numpy(), dates.get_indexer(g.day), hold)
                rows.append(dict(period=period, code=code, name=NAMES[code], hold=hold, days=len(g),
                                 signals=g.n.sum(), raw=g.raw.mean(), excess=g.excess.mean(),
                                 gap=g.gap.mean() if "gap" in g else np.nan,
                                 t=t, nw=nw, positive=(g.excess > 0).mean() if len(g) else np.nan))
    return pd.DataFrame(rows)


def decisions(summary, etf=False):
    five = summary[summary.hold == 5]
    means = five.pivot(index="code", columns="period", values="excess")
    full = five[five.period == ALL].set_index("code")
    rows = []
    for k in NAMES:
        if k[0] not in "STR":
            continue
        sign = -1 if k in BEAR else 1
        same = (means.loc[k, list(PERIODS)] * sign > 0).all()
        rows.append(dict(code=k, name=NAMES[k], direction=sign, consistent=same,
                         passed=None if etf else same and sign * full.loc[k, "t"] >= 3))
    if not etf:
        for name, keys in STEPS.items():
            f, _, last = keys
            signed = means.loc[keys] * (-1 if f in BEAR else 1)
            better = (signed.loc[last, list(PERIODS)] > signed.loc[f, list(PERIODS)]).all()
            rows.append(dict(code=keys[-1], name=name+"階梯", direction=-1 if f in BEAR else 1,
                             consistent=better, passed=better and (signed[ALL].diff().iloc[1:] > 0).all()))
    return pd.DataFrame(rows)


def run():
    prices = pd.read_csv(ETF, index_col="day", parse_dates=["day"])
    results = {"stocks": [], "etf": []}
    checks = []
    calendar = pd.DatetimeIndex([])
    for label in ("old", "new"):
        bars = pd.read_pickle(CACHE / (label + ".pkl"))
        calendar = calendar.union(bars.index)
        for kind in results:
            if kind == "stocks":
                o, h, l, c = (bars[k] for k in "ohlc")
                liquid = bars.amt.rolling(20).mean() >= 20e6
            else:
                e = prices.reindex(bars.index)
                o, h, l, c = (e[[k]].set_axis(["0050"], axis=1) for k in "ohlc")
                liquid = c.notna()
            peers = {} if kind == "stocks" else None
            masks = signals(o, h, l, c, liquid, peers)
            for period, (lab, start, stop) in PERIODS.items():
                if lab != label:
                    continue
                ix = (o.index.year >= start) & (o.index.year < stop)
                d = daily(o[ix], c[ix], liquid[ix], {k: m[ix] for k, m in masks.items()}, kind == "etf")
                results[kind].append(d.assign(period=period))
                if peers:
                    groups = {k: tuple(a[ix] for a in v) for k, v in peers.items()}
                    checks.append(matched(o[ix], {k: masks[k][ix] for k in peers}, groups).assign(period=period))
            del masks
    compare = summarize(pd.concat(checks, ignore_index=True), calendar)
    compare[(compare.hold == 5) & compare.code.isin(["S1", "S2", "S3", "T3"])].drop(columns="gap").to_csv(
        OUT / "matched.csv", encoding="utf-8-sig", index=False, float_format="%.9f")
    for kind, segments in results.items():
        events = pd.concat(segments, ignore_index=True)
        summary = summarize(events, calendar)
        verdict = decisions(summary, kind == "etf")
        for suffix, df in [("summary", summary), ("verdict", verdict)]:
            df.to_csv(OUT / f"{kind}_{suffix}.csv", encoding="utf-8-sig", index=False, float_format="%.9f")
        print(kind, verdict.to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch-env", help="Read 0050 from PostgreSQL with this .env before running")
    args = parser.parse_args()
    if args.fetch_env:
        fetch_etf(args.fetch_env)
    run()

