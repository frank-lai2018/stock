"""Independent checks for round 48. Share prices, signal data and round 43 trade paths;
reconstruct 60-day highs, group queues, daily account balances, the titles and the single trades by plain loops.
"""
from collections import defaultdict
from datetime import date
import numpy as np
import pandas as pd
import research_lin_round48 as q

b = q.b


def direct_score(close, i):
    if i < 19:
        return np.nan
    count = 0
    for day in range(i-19, i+1):
        past = [v for v in close[max(0,day-60):day] if np.isfinite(v)]
        if len(past)<40 or not np.isfinite(close[day]):
            return np.nan
        count += int(close[day] > max(past))
    return count


def replay(t, paths, queue, first, n):
    eq, cash, held, buys = np.ones(n), 1., {}, set()
    stock = list(t.stock)
    for day in range(first,n):
        for name,(end,value) in list(held.items()):
            if day > end:
                cash += value[-1]
                del held[name]
        unit = eq[day-1]*.10
        for k in queue.get(day, ()):
            if len(held)>=10 or cash<unit*.5:
                break
            if stock[k] in held:
                continue
            size = min(cash,unit)
            cash -= size
            held[stock[k]] = day + len(paths[k])-1, paths[k]*size
            buys.add(k)
        eq[day] = cash + sum(values[day-end-1] for end,values in held.values())
    return eq, buys


def queue(t, ranks, apply):
    """Replace only the corresponding slots of the original daily queue."""
    result = {}
    by_day = defaultdict(list)
    for row in t.itertuples():
        by_day[row.i+1].append(row)
    for entry, rows in by_day.items():
        order = sorted(rows,key=lambda r:(r.layer,ranks[r.Index]),reverse=True)
        if apply:
            buckets = defaultdict(list)
            for k,r in enumerate(order):
                if pd.notna(r.sector) and np.isfinite(r.highs):
                    buckets[r.sector,r.layer].append(k)
            for (sector,_), slots in buckets.items():
                if sum(r.sector==sector for r in rows if pd.notna(r.sector)) >= 3:
                    ranked = sorted((order[k] for k in slots),key=lambda r:-r.highs)
                    for k,r in zip(slots,ranked):
                        order[k] = r
        result[entry] = [int(r.path) for r in order if r.fillable]
    return result


def audit(key, paired, signals):
    m = b.market(key,b.STEPS[-1])
    bars = m.b.c.to_numpy()
    trades = b.candidates(m)
    rows = []
    for rule in ("Q","E2"):
        all_trades, legs = b.trades(m,*trades,rule)
        t = signals[(signals.rule==rule)&signals.day.isin(m.days[m.t0:])].copy()
        t["i"] = m.days.get_indexer(t.day)
        t["j"] = pd.Index(m.ids).get_indexer(t.stock)
        assert t.j.min() >= 0
        expected = [direct_score(bars[:,j], i) for i,j in zip(t.i,t.j)]
        np.testing.assert_allclose(expected,t.highs,equal_nan=True)
        for setting in ("main","exclude5"):
            z = t.copy()
            if setting=="exclude5":
                z = z[~z.stock.isin(["3081","3680","5386","8210","4961"])]
            z = z.reset_index(drop=True)
            ids = {(r.day,r.stock):r.Index for r in all_trades.itertuples()}
            z["path"] = [ids.get((d,s),-1) for d,s in zip(z.day,z.stock)]
            np.testing.assert_array_equal(z.path>=0,z.fillable)
            draws = b.luck(z,1000)
            for seed in (0,48,999):
                base, _ = replay(all_trades,legs,queue(z,draws[seed],False),m.t0,len(m.days))
                eq, buys = replay(all_trades,legs,queue(z,draws[seed],True),m.t0,len(m.days))
                for seg,a,end in b.spans_of(key):
                    f = b.pf.seg_metrics(eq,m.days,a,end)
                    old = b.pf.seg_metrics(base,m.days,a,end)
                    count = sum(pd.Timestamp(a)<=m.days[all_trades.entry.iat[k]]<pd.Timestamp(end) for k in buys)
                    target = paired.loc[(rule,setting,seg,seed)]
                    err = np.max(np.abs(np.array([f["cagr"], f["mdd"],f["cagr"]-old["cagr"],f["mdd"]-old["mdd"],count])
                              - target[["cagr","mdd","gain","risk","entries"]].to_numpy(float)))
                    assert err < 1e-7, (key,rule,setting,seed,seg,err)
                    rows.append(dict(rule=rule,setting=setting,seed=seed,segment=seg,error=err))
        print(key,rule,len(t),"scores and daily replay OK",flush=True)
    return rows


def audit_titles(saved):
    """Every newly named stock that surged, against the surging stocks of its industry that he had not named lately."""
    shows, m, f = q.titles.setup()
    a = b.fetch.archive()
    a = a[a.tech & (a.month>="2025-01-01")]                                     # after the misprinted file of December 2021
    label = {(r.month.year,r.month.month,r.stock):r.industry for r in a.itertuples()}
    days, ids, last, rows = list(m.days), list(m.ids), {}, []
    for k,show in enumerate(shows):
        for sid in show.stocks:
            new = k>=20 and k-last.get(sid,-99)>20
            last[sid] = k
            i = sum(d<=show.day for d in days)-1
            if not new or sid not in ids or not (f.ready[i,ids.index(sid)] and m.day[i,ids.index(sid)]>=.09):
                continue
            y, month = days[i].year, days[i].month-(1 if days[i].day>15 else 2)
            y, month = (y,month) if month>0 else (y-1,month+12)
            sector, mine = label.get((y,month,sid)), direct_score(m.c[:,ids.index(sid)],i)
            named = {x for z in shows[k-20:k+1] for x in z.stocks}
            other = [direct_score(m.c[:,j],i) for j,x in enumerate(ids) if sector and x not in named
                     and label.get((y,month,x))==sector and f.ready[i,j] and m.day[i,j]>=.09]
            other = [x for x in other if x==x]
            if sector is None or mine!=mine or len(other)<2:
                continue
            best = max(other+[mine])
            rows.append((show.day,sid,mine,len(other),sum(other)/len(other),
                         100*sum(1 if x<mine else .5 if x==mine else 0 for x in other)/len(other),
                         100*(mine==best)/(other+[mine]).count(best),100/(len(other)+1)))
    assert [r[:2] for r in rows]==list(zip(saved.day,saved.stock))
    np.testing.assert_allclose([r[2:] for r in rows],saved[["highs","peers","peer_mean","win","first","random"]],atol=1e-7)
    print("titles",len(rows),"OK",flush=True)


def audit_single(signals, saved):
    """Most new highs against the rest of the same day, industry and layer; groups count alike within a day, days within a period."""
    for rule in ("Q","E2"):
        rows = [r for r in signals[signals.rule==rule].itertuples() if isinstance(r.sector,str)]
        hot, groups, daily = defaultdict(int), defaultdict(list), defaultdict(list)
        for r in rows:
            hot[r.day,r.sector] += 1
        for r in rows:
            if hot[r.day,r.sector]>=3 and r.highs==r.highs and r.fillable:
                groups[r.day,r.sector,r.layer].append((r.highs,100*r.ret))
        for (day,_,_),g in groups.items():
            best = max(h for h,_ in g)
            lead, rest = [v for h,v in g if h==best], [v for h,v in g if h<best]
            if rest:
                daily[day.date()].append((sum(lead)/len(lead),sum(rest)/len(rest)))
        for key in b.LABEL:
            for seg,a,z in b.spans_of(key):
                x = {d:v for d,v in daily.items() if date.fromisoformat(a)<=d<date.fromisoformat(z)}
                gaps = [sum(p-r for p,r in v)/len(v) for v in x.values()]
                want = saved[(saved.rule==rule)&(saved.segment==seg)].iloc[0]
                assert (sum(map(len,x.values())),len(x))==(want.groups,want.days)
                assert abs(sum(gaps)/len(gaps)-want.gap)<1e-6 and abs(100*sum(g>0 for g in gaps)/len(gaps)-want.better)<1e-6
    print("single trades OK",flush=True)


if __name__=="__main__":
    paired = q.read("paired").set_index(["rule","setting","segment","seed"])
    signals = q.read("signals",dtype={"stock":str},parse_dates=["day"])
    audit_titles(q.read("titles",dtype={"stock":str},parse_dates=["day"]))
    audit_single(signals,q.read("single"))
    q.save(pd.DataFrame([row for key in b.LABEL for row in audit(key,paired,signals)]),"audit")
