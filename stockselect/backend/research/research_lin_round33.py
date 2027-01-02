"""Day-matched E1 study. Only the research/lin_round33 directory is written."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import research_lin_forward as f

OUT = f.ROOT / "research" / "lin_round33"
PERIODS = {"old": [("2012-16", "2012", "2017")],
           "new": [("2017-23", "2017", "2024"), ("2024-26", "2024", "2026-12-19")]}
ASOF = pd.Timestamp("2026-12-22")
FEATURES = ["r1", "r20", "drawdown", "amount"]
GAPS = ["gap_" + k for k in FEATURES]
METRICS = ["signal", "market", "sector_mean", "control", "vs_market", "vs_sector", "delta", "win", "control_win"]
EPS = 1e-8  # Equal target/stop fills can differ by a few floating-point ulps.


def save(df, name):
    df.to_csv(OUT / (name + ".csv"), index=False, encoding="utf-8-sig", float_format="%.9f")


def features(b):
    c = b.c
    return [x.to_numpy() for x in (c / c.shift(1) - 1, c / c.shift(20) - 1,
                                   c / c.rolling(60).max() - 1, b.amt.rolling(20).mean())]


def match(raw, sectors, ids, signals):
    """No prices or trade statuses after the signal day are passed to this function."""
    ok = np.isfinite(raw).all(axis=1) & (raw[:, 3] >= 20e6)
    ranks = pd.DataFrame(raw[ok]).rank(pct=True).to_numpy()
    z = np.full_like(raw, np.nan, dtype=float)
    z[ok] = ranks
    others = ok.copy()
    others[signals] = False
    pool = np.flatnonzero(others)
    pool = pool[np.argsort(ids[pool])]
    pairs = {}
    for j in signals:
        peers = pool[sectors[pool] == sectors[j]]
        if ok[j] and len(peers):
            gaps = z[j] - z[peers]
            order = np.argsort((gaps**2).sum(axis=1), kind="stable")
            pairs[j] = (peers[order[0]], gaps[order[0]], peers[order[:5]])
    return pairs, pool


def study(b, s, events, period, end, live=False):
    ids, sectors = b.c.columns.to_numpy(), np.asarray(s["sector"])
    arrays = tuple(a[:end] for a in f.g.market_arrays(b))
    close = b.c.ffill().to_numpy()[:end]
    xs = features(b)
    rows = []
    for i, group in events.groupby("i"):
        js = group.j.to_numpy()
        assert len(set(js)) == len(js) and group.action.nunique() == 1
        day = str(b.index[i].date())
        action = group.action.iloc[0]
        base = dict(period=period, day=day, i=i, action=action, count=len(js))
        if not live and i + 61 >= end:
            rows.extend(dict(**base, stock=ids[j], status="short") for j in js)
            continue
        pairs, pool = match(np.column_stack([x[i] for x in xs]), sectors, ids, js)
        outcomes = {j: f.forward_outcome(arrays, close, i, j) for j in np.r_[pool, js]}
        net = np.full(len(ids), np.nan)
        for j, result in outcomes.items():
            net[j] = result.get("net", result.get("mark", np.nan) if live else np.nan)
        filled = pool[np.isfinite(net[pool])]
        for j in js:
            r = outcomes[j]
            row = dict(**base, stock=ids[j], sector=sectors[j], trade=r["status"], signal=net[j], exit_i=r.get("exit_i"),
                       reason=r.get("reason"), status="no_match")
            rows.append(row)
            if j not in pairs:
                continue
            k, gap, nearest = pairs[j]
            row.update(peer=ids[k], peer_trade=outcomes[k]["status"], control=net[k],
                       tight=bool(np.abs(gap).max() <= .20), **dict(zip(GAPS, gap)))
            if not np.isfinite([net[j], net[k]]).all():
                row.update(status="pending" if live and r["status"] == "pending" else "incomplete")
                continue
            market = net[filled].mean()
            sector = net[filled[sectors[filled] == sectors[j]]].mean()
            for n in (3, 5):
                if len(nearest) >= n:
                    row[f"delta{n}"] = net[j] - net[nearest[:n]].mean()
            row.update(status="marked" if live else "paired", market=market, sector_mean=sector,
                       vs_market=net[j]-market, vs_sector=net[j]-sector, delta=net[j]-net[k],
                       win=100*int(net[j] > 0), control_win=100*int(net[k] > 0))
    return pd.DataFrame(rows)


def history():
    parts = []
    for label, periods in PERIODS.items():
        b, s = f.data.load(label)
        mt = f.rg.market_regime_table(b, {}, pd.Series(0., index=b.index))
        ev = f.n.detect(b, s["y"], s["y3"], periods[0][1], periods[-1][2])
        ev = ev[(ev.kind == "trend") & (mt.mkt_dd.to_numpy()[ev.i] <= f.PULLBACK)].copy()
        ev["action"] = np.where(mt.eq_up.to_numpy()[ev.i], "buy", "skip")
        for period, start, stop in periods:
            lo, hi = b.index.searchsorted([pd.Timestamp(start), pd.Timestamp(stop)])
            part = study(b, s, ev[ev.i.between(lo, hi-1)], period, hi)
            print(period, part.status.value_counts().to_dict(), flush=True)
            parts.append(part)
    return pd.concat(parts, ignore_index=True)


def snapshot(root):
    log = root / "research" / "lin_forward"
    b, s = f.data.load("new", cache=root / ".local" / "lin_forward" / "neck")
    b = b.loc[:ASOF]
    assert b.index[-1] == ASOF
    reg = pd.read_csv(log / "forward_log.csv", dtype={"stock": str}, parse_dates=["signal_day"])
    ev = reg[(reg.engine == "E1") & reg.genuine & (reg.signal_day <= ASOF)].copy()
    ev["i"] = b.index.get_indexer(ev.signal_day)
    ev["j"] = b.c.columns.get_indexer(ev.stock)
    assert ev.i.min() >= 0 and ev.j.min() >= 0
    for r in ev.itertuples():
        now = pd.Timestamp(r.recorded_at)
        assert f.is_genuine(r.signal_day, r.data_last_day, now)
        assert now >= r.signal_day.tz_localize(f.TZ) + pd.Timedelta(hours=13, minutes=30)
    x = study(b, s, ev, "posthoc", len(b), live=True)
    x["day"] = pd.to_datetime(x.day)
    pivots = []
    for day, group in ev.groupby("signal_day"):
        # Truncate at the original close before checking the dates of both lows.
        t = f.n.detect(b.loc[:day], s["y"], s["y3"], day)
        t = t[t.kind == "trend"].copy()
        assert sorted(t.stock) == sorted(group.stock)
        for col, field in [("left", "p1"), ("right", "p2"), ("confirmed", "t0")]:
            t[col] = b.index[t[field]]
        pivots.append(t[["day","stock","left","right","confirmed","over_neck"]])
    x = x.merge(pd.concat(pivots), on=["day","stock"], validate="1:1")
    x = x.merge(ev[["signal_day", "stock", "recorded_at", "name"]], left_on=["day", "stock"],
                right_on=["signal_day", "stock"], validate="1:1").drop(columns="signal_day")
    official = pd.read_csv(log / "forward_eval.csv", dtype={"stock": str}, parse_dates=["signal_day"])
    if set(official.as_of) == {str(ASOF.date())}:
        y = official[(official.engine == "E1") & official.genuine].set_index(["signal_day", "stock"])
        z = x.rename(columns={"day": "signal_day"}).set_index(["signal_day", "stock"]).loc[y.index]
        assert len(z) == len(x) and (z.trade == y.status).all()
        np.testing.assert_allclose(z.signal.round(2), y.net.fillna(y.mark), atol=1e-8, equal_nan=True)
        print("verified forward evaluations", len(z))
    return x


def spaced_days(d):
    prev = {}
    keep = []
    for row in d.sort_values("day").itertuples():
        key = row.period, row.action
        if row.i > prev.get(key, -100) + 61:
            keep.append(row.day)
            prev[key] = row.i
    return keep


def bootstrap(d):
    a = d.groupby(d.day.str[:4]).delta.agg(["sum", "size"]).to_numpy()
    blocks = np.random.default_rng(33).integers(0, len(a), (5000, len(a)))
    totals = a[blocks].sum(axis=1)
    return np.percentile(totals[:, 0]/totals[:, 1], [2.5, 97.5])


def diagnostics(hist):
    ref = pd.read_csv(OUT.parent / "lin_regime" / "regime_switches.csv")
    ref = ref[ref.rule == "60d_20_20"].set_index(["period", "switch"])
    checked, results = [], []
    for (period, act), group in hist[hist.trade == "closed"].groupby(["period","action"]):
        c = f.g.independent(group.sort_values("i", kind="stable"))
        target = ref.loc[(period, "eq_up" if act == "buy" else "eq_down")]
        got = [len(c), round(100*(c.signal > 0).mean(),1), round(c.signal.mean(),2)]
        np.testing.assert_allclose(got, [target.n, target.win, target["mean"]])
        checked.append(dict(period=period, action=act, n=len(c), win=got[1], mean=got[2]))
        for how, x, field in [("dedup", c, "delta"), ("nearest3", group, "delta3"),
                              ("nearest5", group, "delta5")]:
            e = x.dropna(subset=[field])
            for d, sub in e.groupby("day"):
                results.append(dict(period=period, action=act, method=how, day=d,
                                    pairs=len(sub), delta=sub[field].mean()))
    save(pd.DataFrame(checked), "round6_check")
    df = pd.DataFrame(results)
    all_periods = pd.concat([df, df.assign(period="all")])
    stats = all_periods.groupby(["action","method","period"],as_index=False).agg(
        pairs=("pairs","sum"), days=("day","size"), delta=("delta","mean"))
    save(stats, "diagnostics")


def summarize(x):
    paired = x[x.status == "paired"].copy()
    d = paired.groupby(["period", "action", "day", "i"], as_index=False).agg(
        **{k:(k, "mean") for k in METRICS}, pairs=("stock","size"), peers=("peer","nunique"))
    d["spaced"] = d.day.isin(spaced_days(d))
    rows = []
    for act, events in paired.groupby("action"):
        for period in [*events.period.unique(), "all"]:
            e = events if period == "all" else events[events.period == period]
            for method, subset in [("main", e), ("per_pair", e), ("tight", e[e.tight.eq(True)]),
                                   ("spaced", e[e.day.isin(d.day[d.spaced])])]:
                days = subset.groupby("day")[METRICS].mean().reset_index()
                avg = (subset if method == "per_pair" else days)[METRICS].mean()
                row = dict(action=act, period=period, method=method, pairs=len(subset), days=len(days),
                           years=days.day.str[:4].nunique(), positive_days=100*(days.delta>EPS).mean(),
                           ahead=int((days.delta > EPS).sum()), tied=int((days.delta.abs() <= EPS).sum()), **avg)
                if period == "all" and method == "main":
                    row["low"], row["high"] = bootstrap(days)
                rows.append(row)
    return d, pd.DataFrame(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--forward-root", type=Path, help="Read-only backend checkout containing the nightly cache")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    if args.forward_root:
        live = snapshot(args.forward_root)
        save(live, "forward_posthoc")
        print(live.groupby(["day","action","trade"]).signal.agg(["size","mean"]))
    hist = history()
    save(hist, "history")
    days, summary = summarize(hist)
    save(days, "days")
    save(summary, "summary")
    diagnostics(hist)
    print(summary[summary.method == "main"].round(3).to_string(index=False))
