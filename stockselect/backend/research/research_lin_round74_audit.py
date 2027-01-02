"""Independent check of round 74. Every evening is worked out by itself from the copied tables, in windows that end that evening; the weights are checked by the slope of the likelihood,
which has to be zero at the right answer; places, hits, gates, the order of events and what followed the lists are counted again in plain loops.
Nothing is imported from the programs of rounds 38 to 74 but the table of nicknames in the titles.
Run:  python -X utf8 -W ignore research_lin_round74_audit.py [workers]"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
import bisect
import itertools
import math
import re
import sys

import numpy as np
import pandas as pd

from research_lin_round38 import ALIASES, EPISODES, NOISE

HERE = Path(__file__).resolve().parents[1]
OUT, CACHE, RESEARCH = HERE / "research" / "lin_round74", HERE / ".local" / "lin_round74", HERE / "research"
OLD = "amount bias foreign5 r1 rev_high volume r20 top60 gap r5 done".split()
NEW = [*OLD, *"trust5 margin20 foreign_own etfs rev_yoy price cap tech named20 ever slip peers5 peers_named".split()]
QUARTERS = ("2025Q4", "2026Q1", "2026Q2", "2026Q3", "2026Q4")
START = pd.Timestamp("2025-10-01")


def table(path, **q):
    return pd.read_csv(path, dtype={"stock_id": str, "stock": str, "industry": str}, encoding="utf-8-sig", **q)


@lru_cache(maxsize=1)
def raw():
    """The copied tables as arrays, days in rows and stocks in columns."""
    w = {}
    info = table(CACHE / "stocks.csv").set_index("stock_id")
    days = pd.DatetimeIndex(table(CACHE / "calendar.csv", parse_dates=["trade_date"]).trade_date)
    p = table(CACHE / "prices.csv", parse_dates=["trade_date"])
    p["stock_id"] = p.stock_id.str.strip()
    ids = sorted(p.stock_id.unique())
    fields = ["open", "high", "low", "close", "adj_open", "adj_high", "adj_low", "adj_close", "volume", "amount"]
    good = p[(p[fields] > 0).all(axis=1)]
    wide = lambda x, c, day="trade_date": x.pivot(index=day, columns="stock_id", values=c).reindex(index=days, columns=ids).to_numpy(float)
    for c in fields:
        w[c] = wide(good, c)
    for name, col in (("inst", "foreign_net"), ("inst", "trust_net"), ("margin", "margin_balance"), ("holding", "foreign_ratio"), ("holding", "shares_issued")):
        x = table(CACHE / f"{name}.csv", parse_dates=["trade_date"])
        w[col] = wide(x.assign(stock_id=x.stock_id.str.strip()).drop_duplicates(["trade_date", "stock_id"], keep="last"), col)
    v = table(CACHE / "revenue.csv", parse_dates=["revenue_month", "available_date"])
    w["revenue"] = {s: list(zip(g.available_date, g.revenue, g.yoy_pct)) for s, g in v.assign(stock_id=v.stock_id.str.strip()).sort_values(["stock_id", "revenue_month"]).groupby("stock_id")}
    e = table(CACHE / "etf.csv", parse_dates=["as_of"])
    w["etf"] = {k: {d: set(q.stock_id.str.strip()) for d, q in g.groupby("as_of")} for k, g in e.groupby("etf_id")}
    w |= dict(days=days, ids=ids, at={s: j for j, s in enumerate(ids)}, industry=np.array([str(info.industry.get(s, "")) if isinstance(info.industry.get(s, ""), str) else "" for s in ids]), names=info.name)
    w["last"] = pd.DataFrame(w["adj_close"]).ffill().to_numpy()
    w["shows"] = shows(info.name, ids)
    x = table(RESEARCH / "lin_round49" / "slips.csv", parse_dates=["day", "shown"])
    w["slips"] = x[x.act.isin(["buy", "add"])]
    w["groups"] = set(table(RESEARCH / "lin_round74" / "industries.csv").industry)
    return w


def shows(names, ids):
    """(day, codes) of every stream, in order."""
    known = {re.sub(r"[-*].*$", "", n).strip(): s for s, n in names.items() if isinstance(n, str) and s in set(ids)}
    rows, seen = [], set()
    for path in (RESEARCH / "lin_round38" / "titles.csv", OUT / "titles_more.csv"):
        for r in table(path).itertuples():
            if r.video in seen:
                continue
            seen.add(r.video)
            y, mo, d = re.search(r"(20\d\d)/(\d{1,2})/(\d{1,2})", r.title).groups()
            found = []
            for tag in re.findall(r"[#＃]\s*([^\s#＃]+)", r.title):
                if tag in NOISE:
                    continue
                s = EPISODES.get((r.video, tag)) or ALIASES.get(tag) or known.get(re.sub(r"-?(KY|ky)$", "", tag).rstrip("*"))
                if s and s not in found:
                    found.append(s)
            rows.append((pd.Timestamp(int(y), int(mo), int(d)), found))
    return sorted(rows, key=lambda r: r[0])


def rank(v, pool):
    """From -1 to 1 among the pool, equal values share the middle of their places; unknown is 0."""
    out, on = np.zeros(len(v)), pool & np.isfinite(v)
    if on.sum() > 1:
        values, which, count = np.unique(v[on], return_inverse=True, return_counts=True)
        below = np.cumsum(count) - count
        out[on] = (below + (count - 1) / 2)[which] / (on.sum() - 1) * 2 - 1
    return out


@lru_cache(maxsize=None)
def evening(t):
    """Pool, conditions and their ranks on the evening of day t."""
    w, now = raw(), raw()["days"][t]
    last, c = w["last"], w["adj_close"]
    window = lambda a, n: a[max(0, t - n + 1):t + 1]
    amount = np.nan_to_num(window(w["amount"], 20)).sum(axis=0) / 20
    moves = window(last, 61)[1:] / window(last, 61)[:-1] - 1 if t >= 60 else np.full((60, len(w["ids"])), np.nan)
    r1, r5, r20 = (last[t] / last[t - n] - 1 for n in (1, 5, 20))
    pool = np.isfinite(c[t]) & (np.isfinite(window(c, 60)).sum(axis=0) >= 55) & (amount >= 20e6) & np.isfinite(moves).all(axis=0) & np.isfinite(r20)
    pool[w["at"]["0050"]] = False
    traded, flow = window(w["volume"], 5), {}
    for k, col in (("foreign5", "foreign_net"), ("trust5", "trust_net")):
        x = window(w[col], 5)
        total = np.nan_to_num(traded).sum(axis=0)
        flow[k] = np.where((np.isfinite(x).sum(axis=0) >= 4) & (total > 0), np.nansum(x, axis=0) / np.where(total > 0, total, 1), np.nan)
    before = w["volume"][t - 20:t]
    usual = np.where(np.isfinite(before).sum(axis=0) >= 15, np.nansum(before, axis=0) / np.maximum(np.isfinite(before).sum(axis=0), 1), np.nan)
    high, old = window(w["adj_high"], 60), c[t - 60:t]
    top = np.where(np.isfinite(high).sum(axis=0) >= 40, np.nanmax(np.where(np.isfinite(high), high, -1), axis=0), np.nan)
    peak = np.where(np.isfinite(old).sum(axis=0) >= 40, np.nanmax(np.where(np.isfinite(old), old, -1), axis=0), np.nan)
    def carried(a, s):                                                      # the figure of that day, or of one of the five trading days before
        out = np.full(a.shape[1], np.nan)
        for k in range(5, -1, -1):
            out = np.where(np.isfinite(a[s - k]), a[s - k], out)
        return out
    debt, owed = carried(w["margin_balance"], t), carried(w["margin_balance"], t - 20)
    rev_high, rev_yoy = np.full(len(pool), np.nan), np.full(len(pool), np.nan)
    for j in np.flatnonzero(pool):
        x = [q for q in w["revenue"].get(w["ids"][j], []) if q[0] <= now]
        if x:
            past = [q[1] for q in x[-24:-1]]
            rev_high[j] = float(x[-1][1] > max(past)) if len(past) == 23 and not any(math.isnan(p) for p in past) else np.nan
            rev_yoy[j] = next((q[2] for q in x[::-1] if not math.isnan(q[2])), np.nan)       # a figure that is missing leaves the one before it in place
    funds = np.zeros(len(pool))
    for reports in w["etf"].values():
        d = max((d for d in reports if d <= now), default=None)
        if d is not None:
            for s in reports[d]:
                if s in w["at"]:
                    funds[w["at"][s]] += 1
    aired = [s for d, s in w["shows"] if d <= now]
    named = np.array([sum(s in x for x in aired[-20:]) for s in w["ids"]], float)
    ever, slip = {s for x in aired for s in x}, set(w["slips"][w["slips"].shown <= now].stock)
    peers5, peers_named = np.full(len(pool), np.nan), np.zeros(len(pool))
    for g in set(w["industry"]) - {""}:
        on = np.flatnonzero(w["industry"] == g)
        inside = [j for j in on if pool[j] and np.isfinite(r5[j])]
        total, count = sum(r5[j] for j in inside), int((named[on] > 0).sum())
        for j in on:
            own = j in inside
            if len(inside) - own > 0:
                peers5[j] = (total - (r5[j] if own else 0)) / (len(inside) - own)
            peers_named[j] = count - (named[j] > 0)
    v = dict(amount=amount, bias=last[t] / window(last, 20).mean(axis=0) - 1, r1=r1, r5=r5, r20=r20, volume=w["volume"][t] / usual, top60=last[t] / top - 1,
             gap=np.where(np.isfinite(w["low"][t]) & np.isfinite(w["high"][t - 1]), w["low"][t] > w["high"][t - 1], np.nan), done=np.where(np.isfinite(peak), c[t] > peak, np.nan), price=w["close"][t],
             margin20=np.where(owed > 0, debt / np.where(owed > 0, owed, 1) - 1, np.nan), foreign_own=carried(w["foreign_ratio"], t), cap=carried(w["shares_issued"], t) * w["close"][t], rev_high=rev_high, rev_yoy=rev_yoy,
             etfs=funds, tech=np.isin(w["industry"], list(w["groups"])).astype(float), named20=named, ever=np.array([s in ever for s in w["ids"]], float), slip=np.array([s in slip for s in w["ids"]], float), peers5=peers5, peers_named=peers_named, **flow)
    return pool, np.column_stack([rank(np.asarray(v[k], float), pool) for k in NEW]), named


def bought():
    """Purchases of his slips; the same stock within five trading days belongs to the first."""
    w, last, out = raw(), {}, []
    pos = {d: i for i, d in enumerate(w["days"])}
    x = w["slips"][w["slips"].day.isin(pos) & w["slips"].stock.isin(w["at"])].sort_values(["day", "stock"], kind="stable")
    for r in x.itertuples():
        t = pos[r.day]
        if t - last.get(r.stock, -99) > 5:
            last[r.stock] = t
            out.append(dict(kind="slip", stock=r.stock, t=t - 1, day=r.day, known=r.shown))
    return out


def day_index(d):
    return bisect.bisect_right(list(raw()["days"]), d) - 1


def happened():
    w, out, last = raw(), bought(), {}
    pairs = {(r["stock"], r["t"] + 1) for r in out}
    move = lambda t, j: w["last"][t, j] / w["last"][t - 1, j] - 1
    for i, (d, codes) in enumerate(w["shows"]):
        for s in codes:
            if i >= 20 and i - last.get(s, -10 ** 9) > 20 and s in w["at"]:
                t = day_index(d)
                if not any((s, k) in pairs for k in range(t - 5, t + 1)):
                    up = [k for k in (t - 2, t - 1, t) if move(k, w["at"][s]) >= .09]
                    out.append(dict(kind="title", stock=s, t=(up or [t])[0] - 1, day=w["days"][(up or [t])[0]], known=d))
            last[s] = i
    return out


def block(r, together):
    """His stock first, then all others he could have picked: ranks only."""
    pool, x, named = evening(r["t"])
    j = raw()["at"][r["stock"]]
    rest = [k for k in np.flatnonzero(pool) if k not in together[r["t"]] and (r["kind"] == "slip" or named[k] == 0)]
    return x[[j, *rest]]


def slope(case):
    """Slope of the penalised likelihood at the saved weights, and the size it has at zero weights for comparison."""
    way, month, weights, ridge = case
    first, keys = pd.Timestamp(month + "-01"), OLD if way == "old" else NEW
    cols, w = [NEW.index(k) for k in keys], np.array(weights)
    events = [r for r in happened() if r["known"] < first and evening(r["t"])[0][raw()["at"][r["stock"]]]]
    together = defaultdict(set)
    for r in events:
        together[r["t"]].add(raw()["at"][r["stock"]])
    g, zero = -ridge * w, np.zeros(len(w))
    for r in events:
        x = block(r, together)[:, cols]
        s = x @ w
        q = np.exp(s - s.max())
        g, zero = g + x[0] - q @ x / q.sum(), zero + x[0] - x.mean(axis=0)
    return dict(way=way, month=month, events=len(events), slope=float(np.abs(g).max()), before=float(np.abs(zero).max()))


def placed(case):
    """Places on the lists of one evening for the stocks asked about, for both ways, turnover and pocket."""
    t, stocks, weights = case
    pool, x, named = evening(t)
    amount, out = x[:, 0], []
    lists = {way: x[:, [NEW.index(k) for k in keys]] @ np.array(weights[way]) for way, keys in (("old", OLD), ("new", NEW))} | dict(amount=amount, pocket=named + (amount + 1) / 4)
    for s in stocks:
        j = raw()["at"][s]
        for way, v in lists.items():
            others = v[pool]
            place = 1 + int((others > v[j] + 1e-9).sum()) + (int((np.abs(others - v[j]) <= 1e-9).sum()) - 1) / 2 if pool[j] else 9999
            out.append(dict(t=t, stock=s, way=way, place=place))
    return out, t, {way: [raw()["ids"][j] for j in sorted(np.flatnonzero(pool), key=lambda j: (-v[j], j))[:20]] for way, v in lists.items()}, int(pool.sum())


def signs(gap):
    """Exact share of all sign patterns of the monthly gaps that reach the real sum."""
    gap = [float(v) for v in gap if v]
    totals = [sum(p) for p in itertools.product(*[(v, -v) for v in gap])] if len(gap) <= 16 else []
    return 100 * sum(v >= sum(gap) - 1e-9 for v in totals) / len(totals)


def check(workers):
    rows = []
    def same(what, program, own, close=1e-6):
        ok = (program == own) if isinstance(program, str) else (abs(float(program) - float(own)) <= close or (math.isnan(float(program)) and math.isnan(float(own))))
        rows.append(dict(what=what, program=program, audit=own, same=bool(ok)))
    w, e = raw(), happened()
    days = list(w["days"])
    saved = table(OUT / "events.csv", parse_dates=["day", "known"])
    a, b = {(r.kind, r.stock, r.day, r.known) for r in saved.itertuples()}, {(r["kind"], r["stock"], r["day"], r["known"]) for r in e}
    same("同樣的買進和標題新標", len(a), len(b))
    same("兩邊都有的", len(a & b), len(b))
    weights = table(OUT / "weights.csv")
    get = {(r.way, r.month): r for r in weights.itertuples() if r.way in ("old", "new")}
    cases = [(way, month, [getattr(r, k) for k in (OLD if way == "old" else NEW)], r.ridge) for (way, month), r in get.items()]
    d = table(OUT / "tests.csv", parse_dates=["day"])
    month_of = lambda t: (days[t + 1] if t + 1 < len(days) else days[t] + pd.offsets.BDay(1)).strftime("%Y-%m")
    need = defaultdict(set)
    for r in e:
        if r["day"] >= START:
            need[r["t"]].add(r["stock"])
    first = next(i for i, x in enumerate(days) if x >= START) - 1
    every = [t for t in range(first, len(days)) if t in need or (t - first) % 5 == 0 or t == len(days) - 1]
    asked = [(t, sorted(need.get(t, ())), {way: [getattr(get[way, month_of(t)], k) for k in keys] for way, keys in (("old", OLD), ("new", NEW))}) for t in every]
    with ProcessPoolExecutor(workers) as pool:
        slopes, places = pool.map(slope, sorted(cases, key=lambda c: c[1])[::-1]), list(pool.map(placed, asked, chunksize=4))
        for s in slopes:
            same(f"權重 {s['way']} {s['month']} 學了幾筆", int(getattr(get[s["way"], s["month"]], "events")), s["events"])
            same(f"權重 {s['way']} {s['month']} 斜率是零", 0, s["slope"], .05)
    lists, own, sizes = {t: x for _, t, x, _ in places}, {(q["t"], q["stock"], q["way"]): q["place"] for x, *_ in places for q in x}, {t: n for _, t, _, n in places}
    hit = defaultdict(list)
    for r in e:
        if r["day"] < START:
            continue
        g = d[(d.kind == r["kind"]) & (d.day == r["day"]) & (d.stock == r["stock"])].set_index("way")
        same(f"候選股檔數 {r['day'].date()} {r['stock']}", int(g.pool["new"]), sizes[r["t"]])
        for way in ("old", "new", "amount", "pocket"):
            p = own[r["t"], r["stock"], way]
            same(f"名次 {way} {r['day'].date()} {r['stock']}", g.position[way], p, 1.01)
            hit[r["kind"], way].append((r["day"], p <= 20, p, evening(r["t"])[2][w["at"][r["stock"]]] > 0, any(r["stock"] in s for k, s in w["shows"] if k <= days[r["t"]])))
    f = table(OUT / "found.csv").set_index(["kind", "part", "way"])
    for (kind, way), v in hit.items():
        share = lambda x: 100 * sum(q[1] for q in x) / len(x)
        same(f"前 20 名 {kind} {way}", f.top20[kind, "全部", way], share(v))
        for n in (10, 30, 50):
            same(f"前 {n} 名 {kind} {way}", f[f"top{n}"][kind, "全部", way], 100 * sum(q[2] <= n for q in v) / len(v))
        for q in QUARTERS:
            same(f"前 20 名 {kind} {way} {q}", f.top20[kind, q, way], share([x for x in v if str(pd.Period(x[0], "Q")) == q]))
        same(f"從沒標過的 {kind} {way}", f.top20[kind, "從沒標過", way], share([x for x in v if not x[4]]))
        same(f"從沒標過的幾筆 {kind} {way}", int(f.events[kind, "從沒標過", way]), sum(not x[4] for x in v))
        same(f"更早以前標過的 {kind} {way}", f.top20[kind, "更早以前標過", way], share([x for x in v if x[4] and not x[3]]))
        if kind == "slip":
            same(f"標過的 {way}", f.top20[kind, "買進前標過", way], share([x for x in v if x[3]]))
            same(f"沒標過的 {way}", f.top20[kind, "買進前沒標過", way], share([x for x in v if not x[3]]))
    g, gap = table(OUT / "verdict.csv").set_index("gate"), defaultdict(int)
    for way, sign in (("new", 1), ("old", -1)):
        for day, h, *_ in hit["slip", way]:
            gap[day.strftime("%Y-%m")] += sign * h
    chance, new = signs(gap.values()), [100 * sum(h for d, h, *_ in hit["slip", "new"] if str(pd.Period(d, "Q")) == q) / sum(str(pd.Period(d, "Q")) == q for d, *_ in hit["slip", "new"]) for q in QUARTERS]
    same("標準一，差幾點", g.value["新口味比舊口味好"], 100 * sum(gap.values()) / len(hit["slip", "new"]))
    same("標準一，碰巧的機會", g.other["新口味比舊口味好"], chance, .6)
    same("標準三，最差的一季", g.value["每一季都穩定"], min(new))
    done = [sum(gap.values()) > 0 and chance < 5, 100 * sum(h for _, h, *_ in hit["slip", "new"]) / len(hit["slip", "new"]) >= 50, min(new) >= 100 / 3, 100 * sum(h for _, h, *_ in hit["title", "new"]) / len(hit["title", "new"]) >= 100 / 3]
    for k, v in zip(g.index, done):
        same(f"過不過：{k}", str(g.passed[k]), str(v))
    # the order of things
    o = table(OUT / "order.csv", parse_dates=["day"]).set_index(["day", "stock"])
    told = [d for d, _ in w["shows"]]
    for r in bought():
        i, t, j = bisect.bisect_left(told, r["day"]), r["t"] + 1, w["at"][r["stock"]]
        same(f"買進前標過幾場 {r['day'].date()} {r['stock']}", int(o.before[r["day"], r["stock"]]), sum(r["stock"] in s for _, s in w["shows"][max(0, i - 20):i]))
        later = next((k for k in range(i, min(i + 20, len(told))) if r["stock"] in w["shows"][k][1]), None)
        u = None if later is None else day_index(told[later])
        same(f"隔幾天才標 {r['day'].date()} {r['stock']}", o.title_wait[r["day"], r["stock"]], math.nan if u is None else u - t)
        same(f"標出來前漲過 9% {r['day'].date()} {r['stock']}", o.rose[r["day"], r["stock"]], math.nan if u is None else float(any(w["last"][k, j] / w["last"][k - 1, j] - 1 >= .09 for k in range(t, u + 1))))
    # the newest list
    n = table(OUT / "tonight.csv")
    same("最後一晚的名單", " ".join(sorted(n.stock)), " ".join(sorted(lists[len(days) - 1]["new"])))
    for k in ("same_as_before", "nobody", "forgetful"):
        x = table(OUT / f"{k}.csv")
        same(f"防呆：{k}", 1, int(dict(same_as_before=lambda: x.in20[0] == x.in20[1], nobody=lambda: abs(x.hit.mean() - x.luck.mean()) < 1.5, forgetful=lambda: x.gap.max() < 1e-9 and x.pool_same.all())[k]()))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    a = check(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
    a.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    print(a[~a.same].to_string())
    print(int(a.same.sum()), "of", len(a), "the same")
