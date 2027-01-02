"""Round 121. Where should the money go that holds no stock: cash as today, or 0050?
Ways, comparisons and gates were fixed first in research/lin_round121/design.md before any return of this round was computed.
Settings, weekdays and drawn numbers are those of round 62; no database writes, and nothing official changes."""
import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

import research_lin_round29 as r29
import research_lin_round53 as r53
import research_lin_round63 as r63
import research_lin_round67 as r67

r64, r62, r61, r60, r57, r52 = r67.r64, r67.r62, r67.r61, r67.r60, r67.r57, r67.r52
FULL, LABEL, SPANS, WHO = r62.FULL, r62.LABEL, r62.SPANS, r61.WHO
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round121"
CACHE = r57.CACHE.parent / "lin_round121"
RULES = ("always", "rules")
WAYS = dict(now="現行，閒錢放現金", always="一律放 0050", rules="照大盤規則放 0050")
FUND_BUY, FUND_SELL, DEPOSIT = 1 + .001425 + .001, 1 - .001425 - .001 - .001, 1.   # fee and slippage; the sale also pays the tax of funds; percent a year, described only
COLS = ["cagr", "mdd", "entries", "stock", "fund"]


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- 0050 and when to hold it ----------

def fund(days):
    """Open and close of 0050 with dividends, and whether it traded. While it was halted for the split the price stands still."""
    e = pd.read_csv(r29.ETF, parse_dates=["date"]).set_index("date").sort_index()[["adj_open", "adj_close"]]
    traded = days.isin(e.index)
    halted = days[~traded]
    assert ((halted >= r29.HALT[0]) & (halted <= r29.HALT[1])).all()
    e = e.reindex(days)
    close = e.adj_close.ffill()
    return e.adj_open.fillna(close).to_numpy(), close.to_numpy(), np.asarray(traded)


def follows(above, bear):
    """Hold 0050 after an evening on which TAIEX stands above its line, until an evening on which the market exit sells everything."""
    out, on = np.zeros(len(above), bool), False
    for i, (a, b) in enumerate(zip(above, bear)):
        on = bool(a) or on and not b
        out[i] = on
    return out


def held(m, way):
    """Evenings after which idle money belongs in 0050."""
    return dict(now=np.zeros(len(m.days), bool), always=np.ones(len(m.days), bool)).get(way) if way != "rules" else follows(m.above, m.bear)


# ---------- accounts ----------

def books(m, x, lots, sleeves, prices, n=r62.N, buy=FUND_BUY, sell=FUND_SELL):
    """The accounts of r67.side_by_side for one market, whose idle money follows the sleeves: evenings after which it belongs in a fund with these prices.
    Returns equity, purchases, and the parts of the equity in stocks and in the fund: sleeves by accounts by days."""
    G = len(sleeves)
    slots, loss, fall, T, N = x["slots"], x["stop"] / 100, x["trail"] / 100, len(m.days), G * n
    opening_f, close_f, traded = prices
    on = np.repeat(np.stack(sleeves), n, axis=0)
    rows, week, want = np.arange(N), {int(i) + 1: k for k, i in enumerate(m.t)}, r67.chosen(m)
    stock, day = np.full((N, slots), -1), np.zeros((N, slots), int)
    paid, peak, money = np.ones((N, slots)), np.zeros((N, slots)), np.zeros((N, slots))
    late, hit, freed = (np.zeros((N, slots), bool) for _ in range(3))
    cash, parked, back, place = np.ones(N), np.zeros(N), np.zeros(N), np.full(m.pool.shape[1], -1)
    equity, bought = np.ones((N, T)), np.zeros((N, T), np.int8)
    part, share = np.zeros((N, T), np.float32), np.zeros((N, T), np.float32)
    for d in range(m.t0, T):
        cash += back
        parked *= opening_f[d] / close_f[d - 1]
        ready = cash + (parked * sell if traded[d] else 0)
        stock[freed] = -1
        k = week.get(d)
        if k is not None and m.above[m.t[k]]:
            j, drawn = lots(k)
            ok = want[k, j]
            free = (stock < 0).sum(axis=1)
            most = min(int(free.max()), int(ok.sum()))
            if most:
                u = np.tile(np.where(ok, drawn + 2 * m.tier[k, j], -np.inf), (G, 1))
                place[j] = np.arange(len(j))
                at = np.where(stock >= 0, place[stock], -1)
                place[j] = -1
                a, b = np.nonzero(at >= 0)
                u[a, at[a, b]] = -np.inf
                best = np.argpartition(-u, most - 1, axis=1)[:, :most]
                best = np.take_along_axis(best, np.argsort(-np.take_along_axis(u, best, axis=1), axis=1), axis=1)
                target = equity[:, d - 1] / slots
                for r in range(most):
                    who = np.flatnonzero((free > r) & np.isfinite(u[rows, best[:, r]]) & (ready >= target * r52.FILL))
                    if not len(who):
                        break
                    s, c = (stock[who] < 0).argmax(axis=1), j[best[who, r]]
                    spend = np.minimum(target[who], ready[who])
                    first = np.minimum(spend, cash[who])
                    ready[who] -= spend
                    cash[who] -= first
                    parked[who] = np.maximum(parked[who] - (spend - first) / sell, 0)
                    stock[who, s], day[who, s], money[who, s], paid[who, s], peak[who, s] = c, d, spend, m.o[d, c] * r52.BUY, m.o[d, c]
                    late[who, s], hit[who, s] = False, False
                    bought[who, d] += 1
        if traded[d]:
            go = on[:, d - 1]
            parked, cash = np.where(go, parked + cash / buy, 0), np.where(go, 0, cash + parked * sell)
        parked *= close_f[d] / opening_f[d]
        full = stock >= 0
        j = np.where(full, stock, 0)
        can, opening, close = full & m.sell[d][j], m.o[d][j], m.close[d][j]
        due = ((late | bool(m.bear[d - 1])) & (day < d)) | hit
        stop = paid * (1 - loss)
        with np.errstate(invalid="ignore"):
            under, gap_down = m.low[d][j] <= stop, opening <= stop
        first = can & (due | gap_down)
        sold = first | (can & under)
        price = np.where(first, opening, stop)
        late = full & ~can & (due | under)
        rest = full & ~sold
        peak = np.where(rest, np.maximum(peak, close), peak)
        hit = rest & (close <= peak * (1 - fall))
        over = rest & (m.final[j] == d)
        price = np.where(sold, price, close)
        value = np.where(full, money * (price * r52.SELL / paid - r52.COST), 0.)
        freed = sold | over
        back = np.where(freed, value, 0).sum(axis=1)
        equity[:, d] = cash + parked * sell + value.sum(axis=1)
        part[:, d], share[:, d] = np.where(freed, 0, value).sum(axis=1) / equity[:, d], parked * sell / equity[:, d]
    return tuple(v.reshape(G, n, T) for v in (equity, bought, part, share))


# ---------- fair comparisons ----------

def yearly_rate(path, years):
    return 100 * (path[:, -1] ** (1 / years) - 1)


def thinned(path, depth, steps=9):
    """r53.diluted with false position (Illinois) in place of halving: the part of the money with which an account falls as deep as `depth`, and its path."""
    daily = path[:, 1:] / path[:, :-1] - 1
    a, b, last = np.zeros(len(path)), np.ones(len(path)), np.zeros(len(path), int)
    over, short = -depth, r53.falls(path) - depth                          # how much shallower than wanted with nothing, how much deeper with everything
    enough = short >= 0
    short = np.where(enough, -1., short)
    for _ in range(steps):
        s = (a * short - b * over) / (short - over)
        gap = r53.falls(r53.mixed(daily, s)) - depth
        up = gap >= 0
        a, b = np.where(up, s, a), np.where(up, b, s)
        over, short = np.where(up, gap, np.where(last == -1, over / 2, over)), np.where(up, np.where(last == 1, short / 2, short), gap)
        last = np.where(up, 1, -1)
    share = np.where(enough, 1., a)
    return share, r53.mixed(daily, share)


def blended(now, etf, less, more):
    """0050 bought with a fixed part of the money and the rest under today's rules, set back every day without costs, so that on average as much is in the market as in the new accounts.
    now: paths that start at 1, etf: the path of 0050, less and more: average part of the money in the market today and in the new way."""
    part = np.clip((more - less) / np.maximum(1 - less, 1e-12), 0, 1)[:, None]
    daily = (1 - part) * (now[:, 1:] / now[:, :-1] - 1) + part * (etf[1:] / etf[:-1] - 1)
    return part[:, 0], np.column_stack([np.ones(len(now)), np.cumprod(1 + daily, axis=1)])


def measure(m, got, close_f):
    """The middle account of every way in every stretch, and of its two comparisons: only so much of it that it falls as deep as today, and the simple blend."""
    rows, base = [], got["now"]
    for name, a, z in r52.stretches(m.key):
        lo, hi = m.days.searchsorted(pd.to_datetime([a, z]))
        years = (m.days[hi - 1] - m.days[lo - 1]).days / 365.25
        cut = lambda e: e[:, lo - 1:hi] / e[:, [lo - 1]]
        etf, now = close_f[lo - 1:hi] / close_f[lo - 1], cut(base[0])
        deep = r53.falls(now)
        for way, (equity, bought, part, share) in got.items():
            path, stock, idle = cut(equity), part[:, lo:hi].mean(axis=1), share[:, lo:hi].mean(axis=1)
            kinds = {way: (path, bought[:, lo:hi].sum(axis=1), stock, idle)}
            if way != "now":
                keep, thin = thinned(path, deep)
                fixed, mix = blended(now, etf, base[2][:, lo:hi].mean(axis=1), stock + idle)
                kinds |= {f"{way}_even": (thin, kinds[way][1], keep * stock, keep * idle), f"{way}_mix": (mix, base[1][:, lo:hi].sum(axis=1), (1 - fixed) * base[2][:, lo:hi].mean(axis=1), fixed)}
            for k, (p, e, s, f) in kinds.items():
                rows.append(dict(segment=name, way=k, **{c: float(np.median(v)) for c, v in zip(COLS, (yearly_rate(p, years), 100 * r53.falls(p), e, 100 * s, 100 * f))}))
    return pd.DataFrame(rows)


def idle_when(m, part):
    """Average percent of the money of today's accounts that holds no stock, by the state of the market the evening before, and how much of all idle money that is."""
    span = np.arange(m.t0, len(m.days))
    state = np.where(m.above[span - 1], "above", np.where(m.bear[span - 1], "bear", "between"))
    idle = 100 * (1 - part[:, span].mean(axis=0))
    return pd.DataFrame([dict(state=s, days=int((state == s).sum()), idle=float(idle[state == s].mean()), of_all=100 * float(idle[state == s].sum() / idle.sum())) for s in ("above", "between", "bear")])


def trial(case):
    who, key, rows = case
    out, grown, when, zs = [], {}, [], [r61.market(who, key, x, r61.DAYS[x["day"]]) for x in rows]
    lots, prices = r67.shared_lots(zs), fund(zs[0].days)
    for x, m in zip(rows, zs):
        sleeves = {w: held(m, w) for w in WAYS}
        got = dict(zip(WAYS, zip(*books(m, x, lots, list(sleeves.values()), prices))))
        out.append(measure(m, got, prices[1]).assign(who=who, n=x["n"], account=key, switches=int((np.diff(sleeves["rules"][m.t0 - 1:].astype(int)) != 0).sum())))
        when.append(idle_when(m, got["now"][2]).assign(who=who, n=x["n"], account=key))
        for way in WAYS:
            grown[way, x["n"]] = r52.quarters(m, got[way][0])
    return pd.concat(out, ignore_index=True), who, key, pd.DataFrame(grown), pd.concat(when, ignore_index=True)


# ---------- is the program right? ----------

def sane(case):
    """A fund whose price never moves and costs nothing changes nothing; accounts that buy no stock are 0050 less one purchase."""
    who, key, x = case
    m = r61.market(who, key, x, r61.DAYS[x["day"]])
    prices, T = fund(m.days), len(m.days)
    still = np.ones(T), np.ones(T), np.ones(T, bool)
    a = books(m, x, r67.shared_lots([m]), [held(m, w) for w in WAYS], still, buy=1, sell=1)[0]
    empty = type(m)(**vars(m) | dict(breakout=np.zeros_like(m.breakout)))
    b = books(empty, x, r67.shared_lots([empty]), [held(m, "always")], prices)[0][0]
    want = prices[1][m.t0:] / prices[0][m.t0] / FUND_BUY * FUND_SELL
    return dict(who=who, account=key, n=x["n"], still=float(np.abs(a[1:] / a[0] - 1).max()), only_fund=float(np.abs(b[:, m.t0:] / want - 1).max()))


def work(case):
    return sane(case) if isinstance(case[2], dict) else trial(case)


def parts(step=10, some=None):
    rows = r62.settings().to_dict("records")[:some]
    by_day = sorted(rows, key=lambda x: (x["day"], x["n"]))
    return [(who, k, rows[i]) for k in LABEL for who in WHO for i in (0, 1)] + [(who, k, by_day[a:a + step]) for k in list(LABEL)[::-1] for who in WHO for a in range(0, len(rows), step)]


def everything(workers, some=None):
    done, cases = [], parts(some=some)
    with ProcessPoolExecutor(workers) as pool:
        for r in pool.map(work, cases, chunksize=1):
            done.append(r)
            if len(done) % 25 == 0:
                print(len(done), "of", len(cases), flush=True)
    save(pd.DataFrame([r for r in done if isinstance(r, dict)]), "sane")
    runs = [r for r in done if not isinstance(r, dict)]
    d = pd.concat([r[0] for r in runs], ignore_index=True)
    save(d, "results")
    x = d[d.way == "now"].merge(r64.stored_now(), on=["who", "n", "segment"], suffixes=("", "_old"))
    save(x.groupby("who").apply(lambda g: pd.Series(dict(runs=len(g), **{k: (g[k] - g[f"{k}_old"]).abs().max() for k in ("cagr", "mdd", "entries")})), include_groups=False).reset_index(), "same_as_before")
    save(pd.concat([r[4] for r in runs], ignore_index=True), "idle")
    for who in WHO:
        pd.concat([pd.concat([r[3] for r in runs if r[1:3] == (who, k)], axis=1).sort_index(axis=1) for k in LABEL]).to_pickle(CACHE / f"quarters_{who}.pkl")


# ---------- looked at after the results: why does the second way earn less? ----------

def timed(days, above, bear, a, z, cost=True):
    """0050 alone, held after the evenings of the two market rules: yearly return and deepest fall from a to z, and the round trips a year."""
    opening, close, traded = fund(days)
    on, lo, hi = follows(above, bear), *days.searchsorted(pd.to_datetime([a, z]))
    buy, sell, cash, units, path, trips = FUND_BUY if cost else 1, FUND_SELL if cost else 1, 1., 0., [1.], 0
    for d in range(lo, hi):
        if traded[d] and on[d - 1] and not units:
            units, cash = cash / buy / opening[d], 0.
        elif traded[d] and not on[d - 1] and units:
            units, cash, trips = 0., units * opening[d] * sell, trips + 1
        path.append(cash + units * close[d] * sell)
    years, path = (days[hi - 1] - days[lo - 1]).days / 365.25, np.array(path)
    return dict(cagr=100 * (path[-1] ** (1 / years) - 1), mdd=100 * float(r53.falls(path[None])[0]), trips=trips / years, held=100 * float(on[lo - 1:hi - 1].mean()))


def free(case):
    """The same accounts if buying and selling 0050 cost nothing."""
    who, key, rows = case
    out = []
    for x in rows:
        m = r61.market(who, key, x, r61.DAYS[x["day"]])
        prices = fund(m.days)
        got = dict(zip(WAYS, zip(*books(m, x, r67.shared_lots([m]), [held(m, w) for w in WAYS], prices, buy=1, sell=1))))
        out.append(measure(m, got, prices[1]).query("way in @WAYS").assign(who=who, n=x["n"]))
    return pd.concat(out, ignore_index=True)


def extra(workers, every=10):
    rows, alone = r62.settings().to_dict("records")[::every], []
    with ProcessPoolExecutor(workers) as pool:
        d = pd.concat(pool.map(free, [(who, k, rows[a:a + 5]) for k in list(LABEL)[::-1] for who in ("Q", "E2") for a in range(0, len(rows), 5)], chunksize=1), ignore_index=True)
    paid = read("results").merge(d[["who", "n", "way", "segment", "cagr", "mdd"]], on=["who", "n", "way", "segment"], suffixes=("", "_free"))
    paid = paid[paid.way != "now"].merge(paid.loc[paid.way == "now", ["who", "n", "segment", "cagr"]], on=["who", "n", "segment"], suffixes=("", "_now"))
    paid = paid.assign(change=paid.cagr - paid.cagr_now, change_free=paid.cagr_free - paid.cagr_now)
    save(paid.groupby(["who", "way", "segment"], sort=False)[["change", "change_free"]].median().assign(sets=len(rows)).reset_index(), "free")
    for line in sorted(r62.settings().market.unique()):
        for key in LABEL:
            m = r61.market("Q", key, r62.NOW | dict(market=int(line)), "thu")
            alone += [dict(line=int(line), segment=s, cost=c, **timed(m.days, m.above, m.bear, a, z, c)) for s, a, z in r52.stretches(key) for c in (True, False)]
    save(pd.DataFrame(alone), "alone")
    return read("free"), read("alone")


# ---------- summary ----------

def yearly():
    """Mean log growth of all settings, year by year, in percent."""
    out = []
    for who in WHO:
        g = pd.read_pickle(CACHE / f"quarters_{who}.pkl").T.groupby(level=0).mean().T
        out.append((100 * g.groupby(g.index.str[:4]).sum()).reindex(columns=list(WAYS)).rename_axis("year").reset_index().assign(who=who))
    return pd.concat(out, ignore_index=True)


def gates(d, y, etf):
    level, rows = d.groupby(["who", "way", "segment"]).mdd.median(), []
    for rule in RULES:
        a, even, mix = r63.against(d, rule), r63.against(d, f"{rule}_even"), r63.against(d, rule, f"{rule}_mix")
        middle, same, over = (v.groupby(["who", "segment"]).cagr.median() for v in (a, even, mix))
        for who in ("Q", "E2"):
            x, g = a[(a.who == who) & (a.segment == FULL)].cagr, y[y.who == who]
            values = (("大多數數字都賺更多", 100 * float((x > r61.EPS).mean()), lambda v: v >= r61.SHARE), ("三個時期都沒有少賺", min(middle[who, s] for s in SPANS), lambda v: v >= -r61.EPS),
                      ("回檔沒有比 0050 深", min(level[who, rule, s] - etf.mdd[s] for s in SPANS), lambda v: v >= -r61.EPS), ("不是碰巧", 100 * r61.flipped(g[rule] - g.now), lambda v: v < 100 * r61.SURE),
                      ("換一群股票也有用", min(middle["others", s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS), ("跌得一樣深也比較好", min(same[who, s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS),
                      ("贏過簡單混搭", min(over[who, s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS))
            rows += [dict(rule=rule, who=who, gate=k, value=v, passed=bool(ok(v))) for k, v, ok in values]
    return pd.DataFrame(rows)


def middles(d):
    """Middle difference and percent of settings that are better: against today, scaled to the same fall, and against the blend."""
    out = []
    for rule in RULES:
        for way, base in ((rule, "now"), (f"{rule}_even", "now"), (rule, f"{rule}_mix")):
            g = r63.against(d, way, base).groupby(["who", "segment"], sort=False)
            out.append(g[["cagr", "mdd", "entries"]].median().assign(better=100 * g.cagr.apply(lambda v: (v > r61.EPS).mean())).reset_index().assign(way=way, base=base))
    return pd.concat(out, ignore_index=True)


def levels(d, etf):
    """The middle setting of every way, and how many settings beat 0050."""
    g = d.groupby(["who", "way", "segment"], sort=False)
    return g[COLS].median().assign(ahead=[100 * float((v.cagr > etf.cagr[k[2]]).mean()) for k, v in g], shallower=[100 * float((v.mdd > etf.mdd[k[2]]).mean()) for k, v in g]).reset_index()


def summarize():
    d, y, etf, i = read("results"), yearly(), r60.benchmark(), read("idle")
    idle = i.groupby(["who", "account", "state"], sort=False)[["days", "idle", "of_all"]].mean().reset_index()
    l = levels(d, etf)
    deposit = l[l.way == "now"].assign(more=lambda v: DEPOSIT * (100 - v.stock) / 100)[["who", "segment", "stock", "more"]]
    for name, t in (("sane", read("sane")), ("same_as_before", read("same_as_before")), ("years", y), ("gates", gates(d, y, etf)), ("against", middles(d)), ("levels", l), ("idle_by_state", idle), ("deposit", deposit)):
        save(t, name)
        yield read(name)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["accounts", "summary", "extra"])
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--some", type=int)                                     # only the first settings, to try the program
    a = p.parse_args()
    for folder in (OUT, CACHE):
        folder.mkdir(parents=True, exist_ok=True)
    if a.stage == "accounts":
        everything(a.workers, a.some)
    else:
        for x in summarize() if a.stage == "summary" else extra(a.workers):
            print(x.round(3).to_string(index=False), "\n")
