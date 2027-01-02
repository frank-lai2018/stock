"""Batched, self-financing portfolio with separate core and add-on proceeds."""
from concurrent.futures import ProcessPoolExecutor
from collections import defaultdict
import numpy as np
import pandas as pd
import research_lin_round26 as s


def components(v,legs):
    if v.startswith("Half"):
        return .5,([] if v=="HalfOnly" else [(.5,legs["10"])])
    if v.startswith("Pyr"):
        return .6,[(.25,legs["10"]),(.15,legs["next"])]
    return 1.,[]


def capacity_orders(priority,ids):
    return ids[np.argsort(-priority[:,ids],axis=1)]


def simulate(task):
    key,mode,slots,v=task
    kind="opening" if mode=="opening" else "regular"
    dates,t0,t,paths,n,legs=pd.read_pickle(s.CACHE/f"{key}_{kind}.pkl")
    drops=pd.read_csv(s.prev.prev.prev.r22.prev.OUT/"excluded.csv",dtype={"stock":str}).stock if mode=="exclude5" else []
    ids=np.flatnonzero(~t.stock.isin(drops))
    b=t.entry.to_numpy()
    z=t.exit.to_numpy()
    j=t.j.to_numpy()
    rid=t.r9_idx.to_numpy()
    R,T,N=s.r.N,len(dates),len(t)
    seeds=np.arange(R)
    priority=2*t.tier.to_numpy()+np.vstack([np.random.default_rng(seed).random(n)[rid] for seed in seeds])
    new,adds=defaultdict(list),defaultdict(list)
    cash_rule=v in s.CASH
    threshold=s.THRESHOLDS.get(v,"10")
    for k in ids:
        new[b[k]].append(k)
        leg=legs[k][threshold]
        if cash_rule and leg and (v!="F3Weak" or t.F3.iat[k]==1):
            adds[leg.entry].append(k)
    invested=np.zeros((R,T))
    lock=np.zeros_like(invested)
    credit=np.zeros((R,T+1))
    pnl=np.zeros_like(invested)
    equity=np.ones_like(invested)
    amount=np.zeros((R,N))
    addsize=np.zeros_like(amount)
    free=np.zeros((R,T+1),int)
    until=np.full((R,int(j.max())+1),-1,int)
    cash=np.ones(R)
    held=np.zeros(R,int)
    missed=np.zeros(R,int)
    count=np.zeros(R,int)
    early=np.zeros(R,int)
    profit=np.zeros(R)
    extra=np.zeros(R)
    winner=np.zeros(R)
    strong=np.zeros(R,int)

    def add_trade(k,who,allocation,leg,reserved):
        a=leg.entry
        path=leg.weak if v.endswith("Weak") else leg.hold
        end=a+len(path)
        mv=allocation[:,None]*path
        invested[who,a:end]+=mv
        pnl[who,a:end]+=allocation[:,None]*np.diff(path,prepend=1.)
        payout=allocation*path[-1]
        if reserved:
            lock[who,b[k]:a]+=allocation[:,None]
            lock[who,end:z[k]+1]+=payout[:,None]
            credit[who,z[k]+1]+=payout
        else:
            credit[who,end]+=payout
        count[who]+=1
        if v.endswith("Weak") and leg.early:
            early[who]+=1
        profit[who]+=payout-allocation
        extra[who]+=allocation*(path[-1]-leg.hold[-1])
        if paths[k][-1]>=1.50:
            strong[who]+=1
            winner[who]+=payout-allocation

    def open_new(day):
        if day not in new:
            return
        slot=equity[:,day-1]/slots
        order=capacity_orders(priority,np.array(new[day]))
        for k in order.T:
            available=(held<slots)&(cash>=slot*s.r.pf.MIN_FILL)&(until[seeds,j[k]]<day)
            who=seeds[available]
            choose=k[available]
            alloc=np.minimum(cash[who],slot[who])
            cash[who]-=alloc
            held[who]+=1
            until[who,j[choose]]=z[choose]
            free[who,z[choose]+1]+=1
            amount[who,choose]=alloc
        for k in new[day]:
            who=np.flatnonzero(amount[:,k]>0)
            if not len(who):
                continue
            full=amount[who,k]
            w,pieces=components(v,legs[k])
            core=w*full
            invested[who,day:z[k]+1]+=core[:,None]*paths[k]
            credit[who,z[k]+1]+=core*paths[k][-1]
            spare=1.-w
            for weight,leg in pieces:
                if leg:
                    spare-=weight
                    add_trade(k,who,weight*full,leg,True)
            if spare>1e-10:
                unused=spare*full
                lock[who,day:z[k]+1]+=unused[:,None]
                credit[who,z[k]+1]+=unused

    def open_add(day):
        if day not in adds:
            return
        for k in capacity_orders(priority,np.array(adds[day])).T:
            desired=amount[seeds,k]*.5
            funded=cash>=desired
            missed[:]+=((desired>0)&~funded)
            buy=(desired>0)&funded
            cash[buy]-=desired[buy]
            addsize[buy,k[buy]]=desired[buy]
        for k in adds[day]:
            who=np.flatnonzero(addsize[:,k]>0)
            if len(who):
                add_trade(k,who,addsize[who,k],legs[k][threshold],False)

    assert t0>0
    for day in range(t0,T):
        cash+=credit[:,day]
        held-=free[:,day]
        if v=="FirstWeak":
            open_add(day)
        open_new(day)
        if cash_rule and v!="FirstWeak":
            open_add(day)
        equity[:,day]=cash+invested[:,day]+lock[:,day]
        assert cash.min()>=-1e-10 and held.max()<=slots and held.min()>=0
    expected=1+components(v,legs[0])[0]*(amount@t.ret.to_numpy())+profit
    np.testing.assert_allclose(equity[:,-1],expected,atol=1e-9,rtol=0)
    np.testing.assert_allclose(pnl.sum(axis=1),profit,atol=1e-9,rtol=0)
    # Attribute annualized performance additively using daily portfolio log growth.
    y=(dates[-1]-dates[t0-1]).days/365.25
    scale=equity[:,t0-1:-1]
    daily=equity[:,t0:]/scale-1
    log=np.log1p(daily)
    weights=np.divide(log,daily,out=np.ones_like(log),where=daily!=0)
    annual=log.sum(axis=1)/y
    factor=np.divide(np.expm1(annual),annual,out=np.ones_like(annual),where=annual!=0)
    add_contrib=100*((pnl[:,t0:]/scale)*weights).sum(axis=1)/y*factor
    exp=100*(invested[:,t0:]/equity[:,t0:]).mean(axis=1)
    stats=pd.DataFrame(dict(mode=mode,slots=slots,variant=v,seed=seeds,key=key,
                            entries=(amount>0).sum(axis=1),adds=count,missed=missed,early=early,exposure=exp,
                            add_points=add_contrib,add_net=profit,early_gain=extra,winners=strong,winner_net=winner))
    spans=[(seg,a,end) for seg,k,a,end in s.r.pf.SEGMENTS if k==key and
           ((mode=="regular" and slots==10) or seg==s.FULL)]
    data=pd.DataFrame([dict(mode=mode,slots=slots,variant=v,seed=seed,segment=seg,
                            **s.r.pf.seg_metrics(equity[seed],dates,a,end))
                       for seg,a,end in spans for seed in seeds])
    if slots==10 and mode=="regular":
        if v=="Layer":
            np.save(s.CACHE/f"daily_{key}.npy",equity)
        np.savez_compressed(s.CACHE/f"fills_{key}_{v}.npz",core=amount>0,added=addsize>0)
    pd.to_pickle((data,stats),cache(task))
    print(*task,flush=True)


def cache(task):
    return s.CACHE/("sim_"+"_".join(map(str,task))+".pkl")


def tasks():
    return [(key,mode,slots,v) for key,*_ in reversed(s.r.pf.ACCOUNTS)
            for mode in (s.prev.MODES if key==s.FULL else ("regular",))
            for slots in ((10,5,20) if mode=="regular" and key==s.FULL else (10,)) for v in s.RULES]


def run():
    with ProcessPoolExecutor(max_workers=4) as pool:
        list(pool.map(simulate,tasks()))


if __name__=="__main__":
    run()
