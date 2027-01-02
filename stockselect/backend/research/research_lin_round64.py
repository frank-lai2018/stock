"""Round 64. When a stock is up, should half be sold to lock in gains, or should the trailing stop be widened to let winners run?
Questions, rules, thresholds and gates were fixed first in research/lin_round64/design.md before any return of this round was computed.
Settings and weekdays are those of round 62; the database is not touched, and nothing official changes."""
import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

import research_lin_round62 as r62
import research_lin_round63 as r63

r61, r60, r57, r52 = r62.r61, r62.r60, r62.r57, r62.r52
b43 = r61.b43
FULL, LABEL, SPANS, ALL, NOW = r62.FULL, r62.LABEL, r62.SPANS, r62.ALL, r62.NOW
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round64"
CACHE = r57.CACHE.parent / "lin_round64"
WHO = r61.WHO                                                               # Q, E2, others
SEED = 64
GAINS, EXTRAS = (20, 30, 40), (5, 8, 10)                                    # profit trigger (%) and trailing-stop widening (percentage points)
WAYS = dict(now="現行規則", half="先賣一半", wide="放寬停利", both="賣一半又放寬")
RULES = ("half", "wide", "both")
INSURANCE_WAYS = ("half", "both")
INSURANCE_LOSS, INSURANCE_MAIN, INSURANCE_OTHER = .5, 2., 1.                # max CAGR loss (pts), min MDD relief in electronics and outside


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- settings ----------

def settings():
    """The 500 settings of round 62, with profit targets (20/30/40%) and extra trail widths (5/8/10 pts) dealt evenly and at random."""
    z, rng = r62.settings(), np.random.default_rng([SEED, 1])
    deal = lambda v: np.array(v)[rng.permutation(np.arange(len(z)) % len(v))]
    return z.assign(gain=deal(GAINS), extra=deal(EXTRAS))


# ---------- accounts with half-sale and widened trailing stop ----------

def accounts64(m, n, slots=r52.SLOTS, loss=r52.LOSS, fall=r52.TRAIL, gain_pct=30, extra_pct=10,
               use_half=False, use_wide=False, numbers=r62.lots, log=None):
    """n accounts side by side with all seven baseline rules (on=127), plus optional half-sale and/or trailing-stop widening after reaching +gain_pct%."""
    BUY, SELL, COST, FILL = r52.BUY, r52.SELL, r52.COST, r52.FILL
    T, rows = len(m.days), np.arange(n)
    week = {int(i) + 1: k for k, i in enumerate(m.t)}
    stock, day = np.full((n, slots), -1, int), np.zeros((n, slots), int)
    entry, paid, peak = np.ones((n, slots)), np.ones((n, slots)), np.zeros((n, slots))
    money, initial, half_got = np.zeros((n, slots)), np.zeros((n, slots)), np.zeros((n, slots))
    reached = np.zeros((n, slots), bool)
    half_due, halved = np.zeros((n, slots), bool), np.zeros((n, slots), bool)
    late, hit, freed = np.zeros((n, slots), bool), np.zeros((n, slots), bool), np.zeros((n, slots), bool)
    cash, back = np.ones(n), np.zeros(n)
    equity, bought = np.ones((n, T)), np.zeros((n, T), np.int8)
    place = np.full(m.pool.shape[1], -1, int)
    m_o, m_low, m_close, m_sell, m_bear, m_final = m.o, m.low, m.close, m.sell, m.bear, m.final
    chosen_all = m.breakout & m.revenue & m.pattern
    extra = extra_pct / 100.
    has_inf_gain = not np.isfinite(gain_pct)

    for d in range(m.t0, T):
        cash += back
        back = np.zeros(n)
        if freed.any():
            stock[freed] = -1
            freed[:] = False
        k = week.get(d)
        if k is not None and m.above[m.t[k]]:
            j = np.flatnonzero(chosen_all[k])
            free = (stock < 0).sum(axis=1)
            most = min(int(free.max()), len(j))
            if most:
                u = numbers(m, k, j, n) + 2 * m.tier[k, j]
                place[j] = np.arange(len(j))
                at = np.where(stock >= 0, place[stock], -1)
                place[j] = -1
                x, y = np.nonzero(at >= 0)
                u[x, at[x, y]] = -np.inf
                best = np.argpartition(-u, most - 1, axis=1)[:, :most]
                best = np.take_along_axis(best, np.argsort(-np.take_along_axis(u, best, axis=1), axis=1), axis=1)
                target = equity[:, d - 1] / slots
                for r in range(most):
                    who = np.flatnonzero((free > r) & np.isfinite(u[rows, best[:, r]]) & (cash >= target * FILL))
                    if not len(who):
                        break
                    s, c = (stock[who] < 0).argmax(axis=1), j[best[who, r]]
                    spend = np.minimum(target[who], cash[who])
                    cash[who] -= spend
                    op_buy = m_o[d, c]
                    stock[who, s], day[who, s] = c, d
                    entry[who, s], paid[who, s], peak[who, s] = op_buy, op_buy * BUY, op_buy
                    money[who, s], initial[who, s], half_got[who, s] = spend, spend, 0.
                    reached[who, s] = half_due[who, s] = halved[who, s] = False
                    late[who, s] = hit[who, s] = False
                    bought[who, d] += 1

        held = stock >= 0
        if not held.any():
            equity[:, d] = cash
            continue

        j = np.where(held, stock, 0)
        can = held & m_sell[d][j]
        opening, close, low = m_o[d][j], m_close[d][j], m_low[d][j]
        due = late | (bool(m_bear[d - 1]) & (day < d)) | hit
        stop = paid * (1. - loss)
        with np.errstate(invalid="ignore"):
            under, gap = low <= stop, opening <= stop
        first = can & (due | gap)

        if use_half and half_due.any():
            half_now = can & ~first & half_due
            half_val = np.where(half_now, .5 * money * (opening * SELL / paid - COST), 0.)
            money = np.where(half_now, .5 * money, money)
            half_got += half_val
            halved |= half_now
            half_due &= ~half_now
            half_sum = half_val.sum(axis=1)
        else:
            half_sum = 0.

        sold = first | (can & under)
        price = np.where(first, opening, stop)
        late = held & ~can & (due | under)
        rest = held & ~sold
        over = rest & (m_final[j] == d)
        alive = rest & ~over
        peak = np.where(rest, np.maximum(peak, close), peak)

        if not has_inf_gain:
            with np.errstate(invalid="ignore"):
                now_reached = alive & ~reached & (100. * peak >= (100. + gain_pct) * entry - 1e-9)
            reached |= now_reached
            if use_half:
                half_due = (half_due | now_reached) & alive
        elif use_half:
            half_due &= alive

        eff_fall = np.where(reached, fall + extra, fall) if use_wide else fall
        with np.errstate(invalid="ignore"):
            hit = rest & (close <= peak * (1. - eff_fall))

        price = np.where(sold, price, close)
        value = np.where(held, money * (price * SELL / paid - COST), 0.)
        freed = sold | over
        back = half_sum + np.where(freed, value, 0.).sum(axis=1)
        equity[:, d] = cash + half_sum + value.sum(axis=1)

        if log is not None:
            for mask, when in ((freed, d), *(((held & ~freed, T),) if d == T - 1 else ())):
                if mask.any():
                    who_i, s_i = np.nonzero(mask)
                    tot_ret = (half_got[who_i, s_i] + value[who_i, s_i]) / initial[who_i, s_i] - 1.
                    log.append((np.full(len(who_i), when), who_i, stock[who_i, s_i], day[who_i, s_i],
                                tot_ret, reached[who_i, s_i].copy(), halved[who_i, s_i].copy(),
                                half_got[who_i, s_i] / initial[who_i, s_i]))
    return equity, bought


def played(z, x, way, log=None):
    use_half = way in ("half", "both")
    use_wide = way in ("wide", "both")
    return accounts64(z, r62.N, slots=x["slots"], loss=x["stop"] / 100., fall=x["trail"] / 100.,
                      gain_pct=x["gain"], extra_pct=x["extra"], use_half=use_half, use_wide=use_wide,
                      numbers=r62.lots, log=log)


# ---------- 500-setting runs ----------

def stored_now():
    """Baseline `now` for all 500 settings: Q and others from round 62, E2 from round 63."""
    q_oth = r63.old_accounts()
    e2 = r63.read("results").query("who == 'E2' and way == 'now'")[["who", "way", "n", "segment", "cagr", "mdd", "entries"]]
    return pd.concat([q_oth, e2], ignore_index=True)


def trial(case):
    who, key, rows = case
    out, grown = [], {}
    for x in rows:
        z = r61.market(who, key, x, r61.DAYS[x["day"]])
        for way in RULES:
            log = []
            equity, bought = played(z, x, way, log)
            reached_pct, halved_pct = trade_shares(log)
            out.append(
                r52.measure(z, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index()
                .assign(who=who, way=way, n=x["n"], account=key, reached=reached_pct, halved=halved_pct)
            )
            grown[way, x["n"]] = r52.quarters(z, equity)
    return pd.concat(out, ignore_index=True), who, key, pd.DataFrame(grown)


def trade_shares(log):
    if not log:
        return 0., 0.
    rch = np.concatenate([x[5] for x in log])
    hlv = np.concatenate([x[6] for x in log])
    return 100. * float(rch.mean()), 100. * float(hlv.mean())


def check_baseline(case):
    """Verify accounts64 with use_half=False, use_wide=False against stored results of rounds 62 and 63."""
    who, key, rows, _ = case
    base = stored_now().query("who == @who")
    out = []
    for x in rows:
        z = r61.market(who, key, x, r61.DAYS[x["day"]])
        eq, b = played(z, x, "now")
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
    save(settings()[["n", "day", "gain", "extra"]], "settings")
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(work, parts(), chunksize=1))
    save(pd.DataFrame([r for r in done if isinstance(r, dict)]), "same_as_before")
    runs = [r for r in done if not isinstance(r, dict)]
    save(pd.concat([r[0] for r in runs], ignore_index=True), "results")
    for who in WHO:
        pd.concat([pd.concat([r[3] for r in runs if r[1:3] == (who, k)], axis=1).sort_index(axis=1) for k in LABEL]).to_pickle(CACHE / f"quarters_{who}.pkl")


# ---------- judgements and descriptive tables ----------

def all_accounts():
    return pd.concat([read("results")[["who", "way", "n", "segment", "cagr", "mdd", "entries"]], stored_now()], ignore_index=True)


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
    """The five pre-registered conditions for all three exit ways in Q and E2."""
    rows = []
    for rule in RULES:
        a = against(d, rule)
        mid = a.groupby(["who", "segment"])[["cagr", "mdd"]].median()
        for who in ("Q", "E2"):
            x, g = a[(a.who == who) & (a.segment == FULL)].cagr, y[y.who == who]
            p = r61.flipped(g[rule] - g.now)
            checks = (
                ("大多數數字都賺更多", 100. * float((x > r61.EPS).mean()), lambda v: v >= r61.SHARE),
                ("三個時期都沒有少賺", min(float(mid.cagr[who, s]) for s in SPANS), lambda v: v >= -r61.EPS),
                ("回檔沒有變深", min(float(mid.mdd[who, s]) for s in SPANS), lambda v: v >= -r61.DEEPER - r61.EPS),
                ("不是碰巧", 100. * p, lambda v: v < 100. * r61.SURE),
                ("換一群股票也有用", min(float(mid.cagr["others", s]) for s in ("2012-16", FULL)), lambda v: v > r61.EPS),
            )
            rows += [dict(rule=rule, who=who, gate=name, value=val, passed=bool(fn(val))) for name, val, fn in checks]
    return pd.DataFrame(rows)


def insurance(d):
    """Check whether `half` or `both` qualifies as a cheap drawdown-reducing insurance."""
    rows = []
    for rule in INSURANCE_WAYS:
        mid = against(d, rule).groupby(["who", "segment"])[["cagr", "mdd"]].median()
        for who in ("Q", "E2"):
            min_cagr = min(float(mid.cagr[who, s]) for s in (*SPANS, FULL))
            mdd_12, mdd_full = float(mid.mdd[who, "2012-16"]), float(mid.mdd[who, FULL])
            mdd_oth = float(mid.mdd["others", FULL])
            ok = (min_cagr >= -INSURANCE_LOSS - r61.EPS
                  and min(mdd_12, mdd_full) >= INSURANCE_MAIN - r61.EPS
                  and mdd_oth >= INSURANCE_OTHER - r61.EPS)
            rows.append(dict(rule=rule, who=who, min_cagr=min_cagr, mdd_2012_16=mdd_12,
                             mdd_2017_26=mdd_full, mdd_others=mdd_oth, passed=bool(ok)))
    return pd.DataFrame(rows)


def middles(d):
    out = []
    for rule in RULES:
        a = against(d, rule)
        g = a.groupby(["who", "segment"], sort=False)
        out.append(g[["cagr", "mdd", "entries"]].median().assign(
            better=100. * g.cagr.apply(lambda v: (v > r61.EPS).mean())
        ).reset_index().assign(way=rule))
    return pd.concat(out, ignore_index=True)


def by_choice(d, z):
    """Differences split by profit trigger (20/30/40%) and by extra trail width (5/8/10 pts)."""
    out = []
    for rule in RULES:
        a = against(d, rule).merge(z[["n", "gain", "extra"]], on="n")
        for kind in ("gain", "extra"):
            if rule == "half" and kind == "extra":
                continue
            g = a.groupby(["who", "segment", kind], sort=False)[["cagr", "mdd"]].median().reset_index()
            out.append(g.rename(columns={kind: "level"}).assign(rule=rule, kind=kind))
    return pd.concat(out, ignore_index=True)


def touched(res):
    x = res.drop_duplicates(["who", "way", "n", "account"])
    return x.groupby(["who", "way", "account"], sort=False)[["reached", "halved"]].mean().reset_index()


# ---------- descriptive: old Wide30, single-trade decomposition, and his 11 half-sell slips ----------

def old_wide30():
    """Today's setting with gain=30% and extra=5 pts (exact Round 27 Wide30) or 10 pts, on Thursday and across all 5 weekdays."""
    rows = []
    for who in WHO:
        for key in LABEL:
            for d_idx, d_name in enumerate(r61.DAYS):
                x = dict(NOW) | dict(day=d_idx, gain=30, extra=5)
                z = r61.market(who, key, x, d_name)
                base_m = r52.measure(z, *played(z, x, "now")).groupby("segment")[["cagr", "mdd"]].median()
                for extra in (5, 10):
                    cur_m = r52.measure(z, *played(z, x | dict(extra=extra), "wide")).groupby("segment")[["cagr", "mdd"]].median()
                    diff = (cur_m - base_m).reset_index()
                    rows.append(diff.assign(who=who, day=d_name, extra=extra, base_cagr=base_m.cagr.to_numpy(), base_mdd=base_m.mdd.to_numpy()))
    t = pd.concat(rows, ignore_index=True)
    thu = t[t.day == "thu"].assign(view="thu").drop(columns="day")
    five = t.groupby(["who", "extra", "segment"], as_index=False)[["cagr", "mdd", "base_cagr", "base_mdd"]].median().assign(view="five_days")
    return pd.concat([thu, five], ignore_index=True)


def baseline_trade_ret(m, d0, j, loss, fall):
    """Exact net return (in %) of one trade bought at morning d0 if held to its baseline full exit (or end of span)."""
    T, paid = len(m.days), m.o[d0, j] * r52.BUY
    peak, stop, due = m.o[d0, j], paid * (1. - loss), False
    for d in range(d0, T):
        op, low, close, can = m.o[d, j], m.low[d, j], m.close[d, j], m.sell[d, j]
        due = due or (d > d0 and bool(m.bear[d - 1]))
        if can:
            if due or op <= stop:
                return 100. * (op * r52.SELL / paid - r52.COST - 1.)
            if low <= stop:
                return 100. * (stop * r52.SELL / paid - r52.COST - 1.)
        elif low <= stop:
            due = True
        if m.final[j] == d:
            return 100. * (close * r52.SELL / paid - r52.COST - 1.)
        peak = max(peak, close)
        due = due or (close <= peak * (1. - fall))
    return 100. * (m.close[-1, j] * r52.SELL / paid - r52.COST - 1.)


def single_trades():
    """With today's numbers on Thursdays: how often trades reach +20/30/40%, what the early-sold half gives up vs holding to baseline exit, and extra entries."""
    rows = []
    for who in ("Q", "E2"):
        for key in LABEL:
            x = dict(NOW) | dict(day=3, gain=30, extra=10)
            z = r61.market(who, key, x, "thu")
            log_now = []
            _, b_now = played(z, x, "now", log_now)
            sold0, _, stk0, day0, ret0, *_ = (np.concatenate([v[i] for v in log_now]) for i in range(8))
            base_ret = {(int(d), int(s)): 100. * float(r) for d, s, r in zip(day0, stk0, ret0)}
            rates = {}
            for g_lv in GAINS:
                lg = []
                played(z, x | dict(gain=g_lv), "wide", lg)
                rch = np.concatenate([v[5] for v in lg])
                sld = np.concatenate([v[0] for v in lg])
                rates[f"reach_{g_lv}"] = 100. * float(rch[sld < len(z.days)].mean())
            log_half = []
            _, b_half = played(z, x, "half", log_half)
            sold1, _, stk1, day1, ret1, _, hlv1, hgot1 = (np.concatenate([v[i] for v in log_half]) for i in range(8))
            fin1 = (sold1 < len(z.days)) & hlv1
            half_ret = 100. * (2. * hgot1[fin1] - 1.)
            for d, s in set(zip(day1[fin1].tolist(), stk1[fin1].tolist())):
                if (d, s) not in base_ret:
                    base_ret[d, s] = baseline_trade_ret(z, d, s, x["stop"] / 100., x["trail"] / 100.)
            orig_ret = np.array([base_ret[int(d), int(s)] for d, s in zip(day1[fin1], stk1[fin1])])
            rows.append(dict(
                who=who, account=key,
                entries_now=float(np.median(b_now[:, z.t0:].sum(axis=1))),
                entries_half=float(np.median(b_half[:, z.t0:].sum(axis=1))),
                **rates,
                halved_share=100. * float(hlv1[sold1 < len(z.days)].mean()),
                half_sold_ret=float(half_ret.mean()),
                if_held_ret=float(orig_ret.mean()),
                given_up_on_half=float((orig_ret - half_ret).mean()),
            ))
    return pd.DataFrame(rows)


def his_halves():
    """The 11 partial profit-taking slips in research/lin_round49/slips.csv and what the stocks did afterwards."""
    slips = pd.read_csv(OUT.parent / "lin_round49" / "slips.csv", dtype=str, encoding="utf-8-sig")
    halves = slips[slips.act == "half"].copy()
    m_e, m_o = b43.market(FULL, b43.STEPS[-1]), r57.outside(FULL)
    rows = []
    for r in halves.itertuples():
        m = m_e if r.stock in m_e.ids else m_o
        j = list(m.ids).index(r.stock)
        i = m.days.get_loc(pd.Timestamp(r.day))
        c, o, sell = m.close[:, j], m.arrays[0][:, j], m.arrays[4][:, j]
        day_chg = 100. * (c[i] / c[i - 1] - 1.)
        after = {}
        if i + 1 < len(m.days) and np.isfinite(o[i + 1]) and o[i + 1] > 0:
            for h in (1, 5, 20):
                if i + 1 + h < len(m.days):
                    sale = next((d for d in range(i + 1 + h, len(m.days)) if sell[d]), None)
                    px = c[-1] if sale is None else o[sale]
                    after[f"after_{h}"] = 100. * (px / o[i + 1] - 1.)
                else:
                    after[f"after_{h}"] = np.nan
        else:
            after = {f"after_{h}": np.nan for h in (1, 5, 20)}
        rows.append(dict(day=r.day, stock=r.stock, name=r.name, day_change=day_chg, **after, note=r.note))
    return pd.DataFrame(rows)


def summary():
    d, y, z = all_accounts(), yearly(), settings()
    save(y, "years")
    save(gates(d, y), "gates")
    save(insurance(d), "insurance")
    save(middles(d), "against")
    save(by_choice(d, z), "by_choice")
    save(touched(read("results")), "touched")
    save(old_wide30(), "old_wide30")
    save(single_trades(), "single_trades")
    save(his_halves(), "his_halves")
    return read("gates"), read("insurance"), read("against"), read("old_wide30"), read("single_trades"), read("his_halves"), read("same_as_before")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["accounts", "summary"])
    p.add_argument("--workers", type=int, default=2)
    a = p.parse_args()
    for folder in (OUT, CACHE):
        folder.mkdir(parents=True, exist_ok=True)
    if a.stage == "accounts":
        everything(a.workers)
    else:
        for x in summary():
            print(x.round(3).to_string(index=False), "\n")
