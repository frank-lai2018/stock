"""Offline Lin study: training selection and locked out-of-time evaluation. No live signals."""
import sys as _sys; from pathlib import Path as _Path; [_sys.path.insert(0, _p) for _p in (str(_Path(__file__).resolve().parents[1]), str(_Path(__file__).resolve().parent)) if _p not in _sys.path]
import argparse
import json
import math
from collections import defaultdict

import numpy as np
import pandas as pd

from research_lin_weekly import thursdays
from pathlib import Path
from app import db

DATA = Path(__file__).resolve().parents[1] / ".local" / "lin_v2"
QUERIES = {
    "sector": "SELECT stock_id,industry FROM stock WHERE security_type='stock'",
    "sales": """SELECT stock_id,revenue_month,revenue,available_date FROM monthly_revenue
                WHERE revenue_month BETWEEN '2015-01-01' AND '2026-11-01'""",
    "bars": """SELECT trade_date,stock_id,adj_open,adj_high,adj_low,adj_close,amount,volume
               FROM price_daily JOIN stock USING(stock_id)
               WHERE security_type='stock' AND trade_date BETWEEN '2016-06-01' AND '2026-12-18'
               AND adj_open>0 AND adj_low>0 AND adj_high>0 AND adj_close>0""",
}


def extract(folder=DATA, queries=QUERIES):
    folder.mkdir(parents=True, exist_ok=True)
    for name, query in queries.items():
        tmp = folder / (name + ".part")
        with db._cursor() as cur, tmp.open("wb") as handle:
            cur.copy_expert("COPY (" + query + ") TO STDOUT WITH CSV HEADER", handle)
        tmp.replace(folder / (name + ".csv"))


SPLIT = pd.Timestamp("2024-01-01")
# Both partitions require the full holding window before entry, even for early stops.
# name -> (market sessions from entry open to exit open, target, stop)
EXITS = {
    "5d": (5, None, None), "20d": (20, None, None), "60d": (60, None, None),
    "20d_8_8": (20, .08, .08), "20d_6_8": (20, .06, .08),
    "60d_12_8": (60, .12, .08),
    # Second training pass: wider swing exits. Keep the validation set sealed.
    "60d_12_15": (60, .12, .15), "60d_15_20": (60, .15, .20),
    "60d_20_20": (60, .20, .20),
}


def read_csv(folder, name, dates=()):
    return pd.read_csv(folder / (name + ".csv"), dtype={"stock_id": str},
                       parse_dates=list(dates) or None)


def growth_table(sales):
    # Require the same 3 calendar months in both years, positive revenue, and
    # availability of all six records. An absent month cannot be forward-filled.
    s = sales.pivot(index="revenue_month", columns="stock_id", values="revenue")
    s = s.reindex(pd.date_range(s.index.min(), s.index.max(), freq="MS"))
    a = sales.pivot(index="revenue_month", columns="stock_id", values="available_date")
    a = a.reindex_like(s)
    cutoff = s.index + pd.DateOffset(months=1, days=14)
    s = s.where(a.le(cutoff, axis=0) & (s > 0))
    total = s.rolling(3).sum()
    return (s/s.shift(12)-1)*100, (total/total.shift(12)-1)*100


def sales_month(day, delay=0):
    return day.replace(day=1) - pd.DateOffset(months=(1 if day.day > 15 else 2) + delay)


def sector_ranks(c, industry):
    # Rank by median 20-session return. Require at least five peers incl. the stock.
    perf = (c/c.shift(20)-1)*100
    groups = perf.T.groupby(industry)
    median = groups.median().T.where(groups.count().T >= 5)
    return median, median.rank(axis=1, pct=True, method="average")


def past_weeks_high(high, weeks=12, closed="blank"):
    """前 weeks 個完整週的最高價，以該週週日為索引。整週休市（農曆年）的那一週：
    skip 不算一週，往前多取一週，每晚追蹤、網頁與第 52 輪以後的研究都這樣算；
    blank 當成缺一週，之後 12 週全部股票都沒有突破，只留給重現第 51 輪以前的回測數字。
    個股自己整週沒交易時，兩種都算不出來。"""
    week = high.resample("W-SUN").max()
    if closed == "skip":
        week = week[high.index.to_series().resample("W-SUN").count() > 0]
    elif closed != "blank":
        raise ValueError(f"closed={closed!r}")
    return week.rolling(weeks).max().shift(1)


def signals(bars, industry, growth, delay=0, start_year=2017, closed="blank"):
    o, h, c = bars.o, bars.h, bars.c
    strength, ranks = sector_ranks(c, industry)
    yoy, three = growth
    base = defaultdict(list)
    for year in range(max(start_year, o.index[0].year), o.index[-1].year+1):
        # Only a short overlap is needed to build the previous three weeks.
        history = bars.loc[f"{year-1}-11":f"{year}-12"]
        for d, sid, shadow, _ in thursdays(history, year, forward=False):
            base[d].append((sid, "retest", shadow))
    ceiling = past_weeks_high(h, closed=closed)
    liquid = bars.amt.rolling(20).mean() >= 20_000_000
    above50 = c > c.rolling(50).mean()
    records = []
    for i, d in enumerate(c.index):
        if d.year < start_year or d.weekday() != 3:
            continue
        top = ceiling.loc[d + pd.Timedelta(days=3)]
        opening = o.loc[d-pd.Timedelta(days=3):d].bfill().iloc[0]
        breakout = liquid.iloc[i] & above50.iloc[i] & (c.iloc[i] > top) & (c.iloc[i] > opening)
        items = base[d] + [(s, "breakout", False) for s in c.columns[breakout]]
        if not items:
            continue
        m = sales_month(d, delay)
        current = yoy.loc[m].to_dict() if m in yoy.index else {}
        rolling = three.loc[m].to_dict() if m in three.index else {}
        ret, rank = strength.loc[d].to_dict(), ranks.loc[d].to_dict()
        for sid, setup, shadow in items:
            group = industry.get(sid)
            records.append((i, c.columns.get_loc(sid), d, sid, setup, shadow, group,
                            ret.get(group, np.nan), rank.get(group, np.nan), m,
                            current.get(sid, np.nan), rolling.get(sid, np.nan)))
    return pd.DataFrame(records, columns="i j day stock setup shadow sector sector_ret rank_pct month yoy yoy3".split())


def market_arrays(bars):
    o, h, l, c, amt, vol = (bars[k].to_numpy() for k in ["o","h","l","c","amt","vol"])
    tradable = (o > 0) & (amt > 0) & (vol > 0)
    # Skip all flat sessions on entry; never assume a sale on a locked limit-down.
    prev = bars.c.ffill().shift(1).to_numpy()
    downward = (h == l) & ((c <= prev*.905) | np.isnan(prev))
    return o, h, l, tradable & (h > l), tradable & ~downward


def simulate(arrays, i, j, rule, end):
    """end is exclusive. Return outcome and adjusted prices, with no future marks."""
    o, h, l, enter, sell = arrays
    horizon, gain, loss = rule
    first = i + 1
    due = first + horizon
    if due >= end:
        return "censored", None, None, None
    if not enter[first, j]:
        return "skip", None, None, None
    buy = o[first, j]*1.001
    stop = buy*(1-loss) if loss else None
    target = buy*(1+gain) if gain else None
    delayed = False
    for k in range(first if loss else due, end):
        if not sell[k, j]:
            if stop and l[k, j] <= stop:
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
        net = 100*(price*.999/buy - 1 - .006)
        return reason, k, net, buy
    return "open", None, None, buy


def trade_table(events, arrays, dates, rule, end):
    rows = [simulate(arrays, i, j, rule, end) for i, j in zip(events.i, events.j)]
    out = events.copy()
    out[["reason","exit_i","net","buy_adj"]] = pd.DataFrame(rows, index=events.index)
    out["entry"] = [dates[i+1] if pd.notna(b) else pd.NaT for i,b in zip(out.i, out.buy_adj)]
    out["exit"] = [dates[int(k)] if pd.notna(k) else pd.NaT for k in out.exit_i]
    return out


def screen(table, config, mode="both"):
    setup, rank, growth, _ = config
    mask = table.setup.eq(setup)
    if mode in ("both", "sector"):
        mask &= (table.sector_ret > 0) & (table.rank_pct >= rank)
    if mode in ("both", "sales"):
        mask &= (table.yoy > 0) & (table.yoy3 >= growth)
    return table.loc[mask]


def independent(table):
    # Exclude any new entry while the same stock is still held.
    flat_from, keep = {}, []
    for row in table.itertuples():
        if row.i < flat_from.get(row.stock, 0):
            continue
        keep.append(row.Index)
        if pd.notna(row.exit_i):
            flat_from[row.stock] = row.exit_i
        elif row.reason == "open":
            flat_from[row.stock] = math.inf
    return table.loc[keep]


def stats(t):
    closed = t.dropna(subset=["net"])
    x = closed.net.astype(float)
    n, wins = len(x), int((x > 0).sum())
    p = wins/n if n else 0
    z = 1.96
    center = p + z*z/(2*max(n,1))
    err = z*math.sqrt((p*(1-p) + z*z/(4*max(n,1)))/max(n,1))
    ci = [round(100*(center+v)/(1+z*z/n),2) for v in (-err,err)] if n else []
    losses = -x[x < 0].sum()
    return dict(n=n, wins=wins, rate=round(p*100, 2), ci=ci,
                mean=round(x.mean(), 3) if n else None,
                median=round(x.median(), 3) if n else None,
                pf=round(x[x>0].sum()/losses, 3) if losses else None,
                worst=round(x.min(), 3) if n else None, dates=closed.day.nunique(),
                stocks=closed.stock.nunique(), skipped=int(t.reason.eq("skip").sum()),
                censored=int(t.reason.eq("censored").sum()), pending=int(t.reason.eq("open").sum()))


def training(events, arrays, dates):
    train = events[events.day < SPLIT]
    results = []
    for name, rule in EXITS.items():
        table = trade_table(train, arrays, dates, rule, dates.searchsorted(SPLIT))
        for setup in ["retest","breakout"]:
            for rank in [.5, 2/3]:
                for growth in [10,20]:
                    cfg = (setup, rank, growth, name)
                    sample = independent(screen(table, cfg))
                    metrics = stats(sample)
                    annual = [stats(y)["mean"] for _,y in sample.dropna(subset=["net"]).groupby(sample.day.dt.year)]
                    results.append(dict(config=cfg, positive_years=int(sum(x>0 for x in annual)), **metrics))
    # Select by Wilson lower bound among profitable rules with broad coverage.
    eligible = [r for r in results if r["n"] >= 100 and r["dates"] >= 40
                and r["mean"] > 0 and r["positive_years"] >= 4]
    if not eligible:
        raise ValueError("沒有符合樣本數與淨報酬門檻的訓練組合")
    best = max(eligible, key=lambda r: (r["ci"][0], r["mean"]))
    return best["config"], results


def load(folder=DATA):
    frame = read_csv(folder, "bars", ["trade_date"])
    frame.columns = ["day","stock","o","h","l","c","amt","vol"]
    bars = frame.pivot(index="day", columns="stock").sort_index()
    industry = read_csv(folder, "sector").set_index("stock_id").industry
    growth = growth_table(read_csv(folder, "sales", ["revenue_month","available_date"]))
    return bars, industry, growth


def annual(t):
    return {str(y): stats(g) for y, g in t.groupby(t.day.dt.year)}


def quarter_interval(t):
    """Resample whole signal quarters to reflect shared market conditions."""
    t = t.dropna(subset=["net"])
    counts = (t.net > 0).groupby(t.day.dt.to_period("Q")).agg(["sum","size"]).to_numpy()
    if len(counts) < 2:
        return []
    draws = np.random.default_rng(2330).integers(0, len(counts), (10000, len(counts)))
    wins, totals = counts[draws].sum(axis=1).T
    return np.percentile(100*wins/totals, [2.5,97.5]).round(2).tolist()


def evaluate(events, arrays, dates, cfg):
    table = trade_table(events, arrays, dates, EXITS[cfg[3]], len(dates))
    comparison = {}
    for setup in ("retest", "breakout"):
        for mode in ("weekly","sector","sales","both"):
            t = independent(screen(table, (setup, *cfg[1:]), mode))
            comparison[setup+"_"+mode] = stats(t)
    selected = independent(screen(table, cfg))
    return dict(comparison=comparison, yearly=annual(selected),
                quarter_ci=quarter_interval(selected)), selected


LOCKED = ("breakout", .5, 20, "60d_12_15")
SYMMETRIC = ("breakout", .5, 20, "60d_20_20")


def supplemental(folder, start, out, label):
    bars, industry, growth = load(folder)
    dates = bars.index
    arrays = market_arrays(bars)
    events = signals(bars, industry, growth, start_year=start)
    results = {}
    for name, cfg in (("locked", LOCKED), ("symmetric", SYMMETRIC)):
        report, selected = evaluate(events, arrays, dates, cfg)
        completed = selected.dropna(subset=["net"])
        report["last_signal"] = str(completed.day.max().date())
        report["mean_win"] = round(float(completed.loc[completed.net > 0,"net"].mean()), 3)
        report["mean_loss"] = round(float(completed.loc[completed.net < 0,"net"].mean()), 3)
        report["by_exit"] = completed.reason.value_counts().to_dict()
        report["daily_equal_mean"] = round(float(completed.groupby("day").net.mean().mean()), 3)
        results[name] = report
        if name == "symmetric":
            selected.drop(columns=["i","j","exit_i"]).to_csv(out/f"lin_growth_20_{label}.csv",
                index=False, encoding="utf-8-sig", float_format="%.6f", date_format="%Y-%m-%d")
    return results


def check_earlier(out, refresh=False):
    folder = DATA/"early"
    out.mkdir(parents=True, exist_ok=True)
    if refresh or not all((folder/(key+".csv")).is_file() for key in QUERIES):
        queries = dict(QUERIES)
        queries["bars"] = queries["bars"].replace("2016-06-01","2011-06-01").replace("2026-12-18","2016-12-31")
        queries["sales"] = queries["sales"].replace("2015-01-01","2010-01-01").replace("2026-11-01","2016-11-01")
        extract(folder, queries)
    results = dict(early=supplemental(folder, 2012, out, "early"),
                   recent=supplemental(DATA, 2024, out, "recent"))
    (out/"lin_growth_supplement.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")


def run(out):
    bars, industry, growth = load()
    dates = bars.index
    arrays = market_arrays(bars)
    events = signals(bars, industry, growth)
    cfg, training_grid = training(events, arrays, dates)
    validation = events[events.day >= SPLIT]
    report, selected = evaluate(validation, arrays, dates, LOCKED)
    # Delay the latest sales report by a further calendar month.
    delayed = validation.copy()
    delayed["month"] = delayed.month - pd.DateOffset(months=1)
    for label, series in zip(["yoy","yoy3"], growth):
        delayed[label] = [series.at[m,s] if s in series.columns else np.nan
                          for m,s in zip(delayed.month, delayed.stock)]
    checks = {}
    for name in ["5d","20d","60d","60d_12_8","60d_20_20","lag"]:
        subset = screen(delayed if name == "lag" else validation, LOCKED)
        rule = EXITS[LOCKED[-1] if name == "lag" else name]
        checks[name] = stats(independent(trade_table(subset, arrays, dates, rule, len(dates))))
    report.update(as_of=str(dates[-1].date()), split=str(SPLIT.date()), locked=LOCKED,
                  training_choice=cfg, training_grid=training_grid, sensitivity=checks)
    out.mkdir(exist_ok=True, parents=True)
    (out/"lin_growth_v1.json").write_text(json.dumps(report, ensure_ascii=False, indent=2,
                                                    allow_nan=False)+"\n", encoding="utf-8")
    selected.drop(columns=["i","j","exit_i"]).to_csv(out/"lin_growth_trades.csv", index=False,
        encoding="utf-8-sig", float_format="%.6f", date_format="%Y-%m-%d")
    print(json.dumps({k:v for k,v in report.items() if k != "training_grid"}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="重取指定期間的本機行情與營收")
    parser.add_argument("--out", type=Path, default=DATA)
    parser.add_argument("--earlier", action="store_true", help="加做 2012–2016 與 2024 起的對照")
    args = parser.parse_args()
    if args.refresh or not all((DATA/(key+".csv")).is_file() for key in QUERIES):
        extract()
    run(args.out)
    if args.earlier:
        check_earlier(args.out, args.refresh)
