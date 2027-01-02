"""Exploratory reconciliation of Wait versus Layer. No changes to decision gates."""
import numpy as np
import pandas as pd
import research_lin_round24 as s


def log_weight(x):
    return np.divide(np.log1p(x),x,out=np.ones_like(x),where=x!=0)


def trace(sub,legs,fills,eq,targets):
    """Audit the account after allocating that open, before crediting exits."""
    buy,day,amount=map(np.asarray,zip(*fills))
    end=sub.exit.to_numpy()[buy]
    code=sub.j.to_numpy()[buy]
    for k in targets:
        t=sub.entry.iat[k]
        active=(day<=t)&(end>=t)
        before=active&(day<t)
        if k in buy:
            reason="filled"
        elif sub.j.iat[k] in code[before]:
            reason="held"
        elif active.sum()>=10:
            reason="full_before" if before.sum()>=10 else "full_after"
        else:
            used=sum(amount[h]*legs[buy[h]][t-day[h]-1] for h in np.flatnonzero(before))
            cash=eq[t-1]-used-amount[day==t].sum()
            assert cash<eq[t-1]*s.r.pf.MIN_FILL/10+1e-9
            reason="cash"
        yield (sub.r9_idx.iat[k],t,reason)


def replay(dates,t0,n,seed,setup,years,targets):
    sub,legs,rank,_=setup
    sub["prio"]=rank+np.random.default_rng(seed).random(n)[sub.r9_idx.to_numpy()]
    eq,fills=s.r.pf.run_account(sub,legs,len(dates),10,np.random.default_rng(seed),"rank",("E2",),t0=t0)
    base=np.r_[1.,eq[:-1]]
    scale=log_weight(eq/base-1)/base/years
    parts=[]
    for k,day,weight in fills:
        p=legs[k]
        delta=np.diff(p,prepend=1.)
        parts.append((k,weight*(delta@scale[day:day+len(p)])))
    sel=sub.iloc[[k for k,_ in parts]][["r9_idx","ret"]].copy()
    sel["log"]=np.array([v for _,v in parts])
    np.testing.assert_allclose(sel.log.sum(),np.log(eq[-1])/years,atol=1e-10)
    return sel.set_index("r9_idx"),100*np.expm1(sel.log.sum()),list(trace(sub,legs,fills,eq,targets))


def main():
    dates,t0,t,paths,n,waits,out=pd.read_pickle(s.CACHE/f"{s.FULL}_regular.pkl")
    rules=["Layer","Wait"]
    ref=pd.read_csv(s.OUT/"seeds.csv").query("mode=='regular' and segment==@s.FULL").set_index(["variant","seed"])
    years=(dates[-1]-dates[t0-1]).days/365.25
    setups=[s.strategy(t,paths,waits,out,v) for v in rules]
    info=t.set_index("r9_idx")
    assert info.index.is_unique
    top=pd.read_csv(s.prev.r22.prev.OUT/"excluded.csv",dtype={"stock":str}).stock
    rows=[]
    stocks=[]
    audit=[]
    focus=info.index[info.stock.eq("3680")]
    targets=[np.flatnonzero(x[0].r9_idx.isin(focus)) for x in setups]
    for seed in range(s.r.N):
        (a,c1,ta),(b,c2,tb)=[replay(dates,t0,n,seed,x,years,y) for x,y in zip(setups,targets)]
        for v,logs in zip(rules,[ta,tb]):
            for rid,entry,reason in logs:
                audit.append(dict(variant=v,signal=info.day.at[rid],entry=dates[entry],reason=reason))
        for v,c in zip(rules,[c1,c2]):
            np.testing.assert_allclose(c,ref.loc[(v,seed),"cagr"],rtol=0,atol=1e-8)
        # One common scaling factor per pair converts additive annual log contributions to CAGR points.
        diff=b.log.sum()-a.log.sum()
        factor=(c2-c1)/diff if abs(diff)>1e-12 else 100+c1
        frame=info[["stock","burst","d117","now_common"]].join(a.add_suffix("_a")).join(b.add_suffix("_b"))
        frame=frame[frame.ret_a.notna()|frame.ret_b.notna()].copy()
        frame["shared"]=frame.ret_a.notna()&frame.ret_b.notna()
        frame["gain"]=factor*(frame.log_b.fillna(0)-frame.log_a.fillna(0))
        np.testing.assert_allclose(frame.gain.sum(),c2-c1,atol=1e-8)
        perstock=frame.groupby("stock").gain.sum().rename("gain").reset_index()
        stocks.append(perstock.assign(seed=seed,excluded=perstock.stock.isin(top)))
        for (burst,shared),g in frame.groupby(["burst","shared"]):
            row=dict(seed=seed,burst=bool(burst),shared=shared,gain=g.gain.sum(),
                     top_gain=g.gain[g.stock.isin(top)].sum(),gap=c2-c1)
            for v,k in zip(rules,["a","b"]):
                ret=g["ret_"+k].dropna()
                row.update({v:len(ret),v+"_50":int((ret>=.50).sum()),v+"_100":int((ret>=1).sum()),
                            v+"_sum":100*ret.sum()})
            rows.append(row)
    counts=pd.DataFrame(audit).groupby(["signal","variant","entry","reason"]).size().unstack(fill_value=0)
    print(counts.head(8).to_string())
    s.save(counts.reset_index(),"trace_3680")
    groups=pd.DataFrame(rows)
    assert len(groups)==4*s.r.N
    s.save(groups,"attribution")
    stk=pd.concat(stocks).groupby(["stock","excluded"]).gain.sum()/s.r.N
    s.save(stk.sort_values().reset_index(),"by_stock")
    print(groups.groupby(["burst","shared"]).mean().T.round(3))
    print(stk.sort_values().head(10))
    print("common 2017-26",t.d117.count(),100*t.now_common.mean(),100*t.d117.mean())
    print("2017-26 signals",int(t.burst.sum()),t.can_delay.sum())


if __name__=="__main__":
    main()
