"""Round 26. Precompute dated add-on orders independently of the allocation engine."""
from typing import NamedTuple
import numpy as np
import pandas as pd
import research_lin_round25 as prev

r=prev.r
FULL,PERIODS,ALL=prev.FULL,prev.PERIODS,prev.ALL
OUT=prev.OUT.parent/"lin_round26"
CACHE=prev.CACHE.parent/"lin_round26"
RESERVED=("HalfOnly","HalfHold","HalfWeak","PyrHold","PyrWeak")
CASH=("CashHold","CashWeak","EarlyWeak","LateWeak","F3Weak","FirstWeak","TimeWeak")
RULES=("Layer",*RESERVED,*CASH)
THRESHOLDS={"EarlyWeak":"5","LateWeak":"20","TimeWeak":"time"}
paired=prev.paired


class Leg(NamedTuple):
    entry:int
    exit:int
    hold:np.ndarray
    weak:np.ndarray

    @property
    def early(self):
        return len(self.weak)<len(self.hold) or abs(self.weak[-1]-self.hold[-1])>1e-10


def save(df,name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.10f")


def trigger(path,threshold,start=0):
    if threshold=="time":
        return 5 if len(path)>5 else None
    hit=np.flatnonzero(path[start:-1]>=1+int(threshold)/100)
    return int(hit[0])+start+1 if len(hit) else None


def build_leg(path,op,close,can_buy,can_sell,pending,offset,first):
    # Relative day zero is the original entry. Original sale price is encoded in path[-1].
    if offset is None or pending[offset] or not can_buy[offset] or op[offset]<=op[0]*1.001*.80:
        return None
    b=op[offset]
    hold=(path[offset:]+.006)*(op[0]/b)-.006
    peak=np.maximum.accumulate(np.maximum(b,close[offset:-1]))
    warn=np.flatnonzero(close[offset:-1]<=peak*.92)
    weak=hold
    if len(warn):
        begin=offset+warn[0]+1
        days=np.flatnonzero(can_sell[begin:])
        if len(days):
            z=begin+days[0]
            weak=hold[:z-offset+1].copy()
            weak[-1]=op[z]*.999/(b*1.001)-.006
    return Leg(first+offset,first+len(path)-1,hold,weak)


def make_legs(path,op,cl,lo,buy,sell,bear,first):
    stop=op[0]*1.001*.8
    peak=np.maximum.accumulate(np.maximum(op[0],cl))
    alerts=(cl<=peak*.85)|bear|((~sell)&(lo<=stop))
    pending=np.r_[False,np.logical_or.accumulate(alerts[:-1])]
    def create(threshold,start=0):
        return build_leg(path,op,cl,buy,sell,pending,trigger(path,threshold,start),first)
    legs={key:create(key) for key in ("5","10","20","time")}
    legs["next"]=create("20",legs["10"].entry-first) if legs["10"] else None
    return legs


def prepare():
    CACHE.mkdir(exist_ok=True)
    for key,label,*_ in r.pf.ACCOUNTS:
        b,_=r.pf.data.load(label)
        original=r.g.market_arrays(b)
        close=b.c.ffill()
        bear=pd.read_pickle(r.r12.r10.CACHE/f"{key}.pkl")["flags"]["X_dual60"]
        assert bear.index.equals(b.index)
        for kind in (["regular","opening"] if key==FULL else ["regular"]):
            dates,t0,t,paths,n,*_=pd.read_pickle(prev.prev.CACHE/f"{key}_{kind}.pkl")
            assert dates.equals(b.index) and t.r9_idx.is_unique
            o,_,l,enter,sell=original
            if kind=="opening":
                enter,sell=r.open_masks(o,close.shift().to_numpy())
            cl=close.to_numpy()
            legs=[]
            j=b.c.columns.get_indexer(t.stock)
            assert j.min()>=0
            for k,row in enumerate(t.itertuples()):
                a,z=row.entry,row.exit
                ix=(slice(a,z+1),j[k])
                assert z-a+1==len(paths[k])
                assert np.allclose(paths[k][:-1],cl[ix][:-1]*.999/(o[a,j[k]]*1.001)-.006,rtol=1e-8)
                items=make_legs(paths[k],o[ix],cl[ix],l[ix],enter[ix],sell[ix],bear.to_numpy()[a:z+1],a)
                for v in items.values():
                    if v:
                        assert a<v.entry<=z and v.exit==z and len(v.weak)<=len(v.hold)
                        if v.entry==z and row.closed:
                            assert row.reason=="stop", (row.reason,row.day)
                legs.append(items)
            pd.to_pickle((dates,t0,t,paths,n,legs),CACHE/f"{key}_{kind}.pkl")
            print(key,kind,len(t),flush=True)


if __name__=="__main__":
    import research_lin_round26
    research_lin_round26.prepare()
