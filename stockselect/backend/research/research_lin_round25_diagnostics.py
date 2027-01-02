"""Exploratory breakdown on paired candidates. The original exit is a hindsight benchmark."""
import pandas as pd
import numpy as np
import research_lin_round25 as s


def decomposition(x):
    w=x.copy()
    w["price"]=100*(1+w.now_common+.006)*(1/(1+w.obs_return)-1)
    w["total"]=100*(w.d117-w.now_common)
    w["reset"]=w.total-w.price
    return w


def detail():
    frames=[]
    for key,*_ in s.r.pf.ACCOUNTS:
        _,_,t,*_=pd.read_pickle(s.prev.CACHE/f"{key}_regular.pkl")
        x=t[t.d120.notna()].copy()
        x["active"]=x.exit>x.i+4
        x["Top"]=s.flag(x,"Top")
        frames.append(x)
    return decomposition(pd.concat(frames,ignore_index=True))


def report(x):
    rows=[]
    for seg in [s.ALL,*s.PERIODS,s.FULL]:
        g=x if seg==s.ALL else x[x.segment!=s.PERIODS[0]] if seg==s.FULL else x[x.segment==seg]
        for k in ["All",*s.CHOICES]:
            if k=="All":
                y=g
            else:
                col,yes=s.CHOICES[k]
                y=g[g[col].eq(1).eq(yes)]
            z=y[y.active]
            rows.append(dict(segment=seg,group=k,n=len(y),active=len(z),early=len(y)-len(z),early_delta=y.loc[~y.active,'total'].mean(),observed=100*z.obs_return.mean(),
                             price=z.price.mean(),reset=z.reset.mean(),total=z.total.mean(),
                             cheaper=100*z.obs_return.lt(0).mean()))
    return pd.DataFrame(rows)


def retention():
    _,_,t,*_=pd.read_pickle(s.prev.CACHE/f"{s.FULL}_regular.pkl")
    rows=[]
    for slots in [5,10,20]:
        def counts(v):
            return pd.read_pickle(s.cache((s.FULL,"regular",slots,v)))[1][t.r9_idx.to_numpy()]
        base=counts("Layer")
        eligible=(base==s.r.N)&t.burst.eq(1)&t.can_delay
        for v in s.RULES:
            k=counts(v)
            rows.append(dict(slots=slots,variant=v,signals=int(eligible.sum()),
                             retained=100*k[eligible].mean()/s.r.N,never=int((k[eligible]==0).sum())))
    return pd.DataFrame(rows)


if __name__=="__main__":
    data=detail()
    result=report(data)
    a=data[data.A.eq(1)].copy()
    a["early"]=~a.active
    fields=["day","stock","early","reason","now_common","d117","obs_return","total"]
    s.save(a[fields].sort_values("total",ascending=False),"long_red")
    influence=a.groupby("stock").total.agg(["size","sum"])
    influence["without"]=(a.total.sum()-influence["sum"])/(len(a)-influence["size"])
    influence=influence.sort_values("sum",ascending=False)
    s.save(influence.reset_index(),"long_red_influence")
    for drop in [influence.head(2),influence.tail(2),pd.concat([influence.head(2),influence.tail(2)])]:
        print(list(drop.index),a.loc[~a.stock.isin(drop.index),"total"].mean())
    keep=retention()
    s.save(result,"decomposition")
    s.save(keep,"retention")
    print(result[result.group.isin(["OnlyA","OnlyS","OtherS"])].round(2).to_string(index=False))
    print(keep[keep.variant.isin(["Layer","Wait","Reserve","OnlyA","OtherS"])].round(2).to_string(index=False))
