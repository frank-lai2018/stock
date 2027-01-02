"""Additional sensitivity checks. The original floating-point verdict stays in verdict.csv."""
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal, localcontext
from fractions import Fraction
import numpy as np
import pandas as pd
import research_lin_round22 as s


def replay(rank_order, dates, entry, end, stocks, legs, t0):
    """Independent Decimal portfolio with 10 slots. Order supplied by signal, then seed."""
    balance = prev = peak = Decimal(1)
    worst = Decimal(0)
    held, positions, fills = set(), [], []
    high = trough = high_at = flat = reset = t0-1
    for day in range(t0, len(dates)):
        if not positions:
            flat = day-1
        if day in rank_order:
            slot = prev/10
            for j in rank_order[day]:
                if len(positions)>=10 or balance < slot/2:
                    break
                if stocks[j] in held:
                    continue
                alloc = min(slot,balance)
                balance -= alloc
                positions.append((j,alloc))
                held.add(stocks[j])
                fills.append((day,j))
        value, carry = Decimal(0), []
        for j, alloc in positions:
            m = alloc*legs[j][day-entry[j]]
            if day==end[j]:
                balance += m
                held.remove(stocks[j])
            else:
                carry.append((j,alloc))
                value += m
        positions = carry
        prev = balance+value
        if prev >= peak:
            peak, high_at, reset = prev, day, flat
        dd = (prev/peak-1)*100
        if dd < worst:
            worst, high, trough, start = dd, high_at, day, reset
    return worst, (high,trough,start), fills


def exact_drawdown(h, fills, ends, paths):
    """Rebuild the peak and trough as exact ratios from the last all-cash reset."""
    peak, trough, flat = h
    cash = eq = top = Fraction(1)
    trades = {}
    for d, j in fills:
        if flat < d <= trough:
            trades.setdefault(d, []).append(j)
    held = []
    for d in range(flat+1, trough+1):
        slot = eq / 10
        for j in trades.get(d, []):
            assert cash >= slot/2
            amount = min(cash, slot)
            held.append((j, d, amount))
            cash -= amount
        value = Fraction(0)
        stay = []
        for j, start, amount in held:
            v = amount * Fraction.from_float(float(paths[j][d-start]))
            if ends[j] == d:
                cash += v
            else:
                value += v
                stay.append((j, start, amount))
        held = stay
        eq = cash + value
        if d == peak:
            top = eq
    return 100*(eq/top - 1)


def precise():
    dates, t0, t, p, n = s.prev.load(s.FULL, "tech", "regular")
    x = pd.read_pickle(s.CACHE / f"{s.FULL}_regular.pkl")
    legs = [[Decimal.from_float(float(v)) for v in path] for path in p]
    a, b, stocks = t.entry.tolist(), t.exit.tolist(), t.stock.tolist()
    raw = {v:pd.read_pickle(s.CACHE / f"sim_{s.FULL}_regular_{v}.pkl") for v in ("F3","Layer")}
    ref = {v:k[k.segment==s.FULL].set_index("seed") for v,k in raw.items()}
    ranks = {v:s.priority(x,v) for v in ref}
    rows = []
    with localcontext() as ctx:
        ctx.prec=60
        for seed in range(s.r.N):
            u = np.random.default_rng(seed).random(n)[t.r9_idx.to_numpy()]
            sims = {}
            for v in ref:
                rank = ranks[v]+u
                assert len(np.unique(rank))==len(rank)
                orders = {}
                for j in np.lexsort((-rank,t.entry.to_numpy())):
                    orders.setdefault(a[j],[]).append(int(j))
                ans = replay(orders,dates,a,b,stocks,legs,t0)
                assert abs(float(ans[0])-ref[v].loc[seed,"mdd"]) < 1e-9
                assert len(ans[2])==ref[v].loc[seed,"entries"]
                sims[v] = ans
            (d1, h1, f1), (d2, h2, f2) = sims.values()
            residual = d2-d1
            same = False
            if abs(residual) < Decimal("1e-40"):
                z1 = exact_drawdown(h1, f1, b, p)
                z2 = exact_drawdown(h2, f2, b, p)
                assert abs(float(z1)-float(d1)) < 1e-12 and abs(float(z2)-float(d2)) < 1e-12
                same = z1 == z2
                assert same
            rows.append(dict(seed=seed, f3=float(d1), layer=float(d2), residual=str(residual),
                             exact_tie=same, delta=0.0 if same else float(residual),
                             peak=dates[h2[0]].date(), trough=dates[h2[1]].date()))
    df = pd.DataFrame(rows)
    s.save(df,"precision")
    acc = pd.read_csv(s.OUT/"accounts.csv")
    target = (acc.variant=="Layer") & (acc["mode"]=="regular") & (acc.segment==s.FULL)
    acc.loc[target, "risk_F3"] = df.delta.median()
    gates = s.verdict(acc)
    s.save(gates[gates.variant=="Layer"],"layer_audit")
    print(df.delta.describe(), df.exact_tie.sum())
    print(df[df.delta.abs()<1e-8][["seed","residual","exact_tie"]].to_string(index=False))


def stress(task):
    variant, drop = task
    dates, t0, t, p, n = s.prev.load(s.FULL, "tech", "regular")
    x = pd.read_pickle(s.CACHE / f"{s.FULL}_regular.pkl")
    top = pd.read_csv(s.prev.OUT/"excluded.csv",dtype={"stock":str})
    keep = ~t.stock.isin(top.stock).to_numpy() if drop else np.ones(len(t),bool)
    legs = [p[k] for k in np.flatnonzero(keep)]
    sub = t[keep].reset_index(drop=True)
    years = np.unique(dates[t0:].year)
    edge = dates.searchsorted(pd.to_datetime([str(y) for y in [*years,years[-1]+1]]))-1
    span = np.diff(dates[edge].to_numpy()) / np.timedelta64(1,"D") / 365.25
    ret = sub.ret.to_numpy()
    rank = s.priority(x,variant)[keep]
    logs = []
    for seed in range(s.r.N):
        sub["prio"] = rank + np.random.default_rng(seed).random(n)[sub.r9_idx.to_numpy()]
        eq,fills = s.r.pf.run_account(sub,legs,len(dates),10,np.random.default_rng(seed),"rank",("E2",),t0=t0)
        assert abs(eq[-1]-1-sum(ret[j]*a for j,_,a in fills))<1e-9
        logs.append(np.diff(np.log(eq[edge])))
    return years,span,np.array(logs)


def run():
    tasks=[(v,k) for k in [False,True] for v in ["F3","Layer"]]
    with ProcessPoolExecutor(5) as executor:
        check = executor.submit(precise)
        sims=list(executor.map(stress,tasks))
        check.result()
    years,span = sims[0][:2]
    rows, yearly = [],[]
    for j in [0,2]:
        a,b = sims[j][2],sims[j+1][2]
        if not j:
            for year, u, v in zip(years,100*np.expm1(a.T),100*np.expm1(b.T)):
                yearly.append(dict(year=year,F3=np.median(u),Layer=np.median(v),
                                   gain=np.median(v-u),beat=100*(v>u).mean()))
        for omit in ([None] if j else [None,*years]):
            keep = np.ones(len(years),bool) if omit is None else years!=omit
            u,v = [100*np.expm1(z[:,keep].sum(axis=1)/span[keep].sum()) for z in [a,b]]
            rows.append(dict(scenario="exclude5" if j else ("base" if omit is None else f"omit{omit}"),
                             F3=np.median(u),Layer=np.median(v),gain=np.median(v-u),beat=100*(v>u).mean()))
    s.save(pd.DataFrame(rows),"stress")
    s.save(pd.DataFrame(yearly),"annual")


if __name__=="__main__":
    run()
