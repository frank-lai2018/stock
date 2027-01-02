"""Summarize predeclared comparisons; run after research_lin_round25.py."""
import numpy as np
import pandas as pd
import research_lin_round25 as s


def verify(df):
    ids=["mode","segment","variant","seed"]
    measures=["cagr","total","mdd","sharpe","vol"]
    old=pd.read_csv(s.prev.OUT/"seeds.csv")
    res=pd.read_csv(s.prev.OUT/"reserve_seeds.csv").assign(variant="Reserve")
    def select(x):
        return x[x.variant.isin(s.REFS)].set_index(ids)[measures].sort_index()
    pd.testing.assert_frame_equal(select(df[df.slots==10]),select(pd.concat([old,res])),
                                  check_exact=False,atol=s.prev.EPS,rtol=0)


def summarize(df):
    rows=[]
    for (mode,slots,seg),block in df.groupby(["mode","slots","segment"]):
        data={v:g.set_index("seed").sort_index() for v,g in block.groupby("variant")}
        for v in s.RULES:
            x=data[v]
            assert x.index.tolist()==list(range(s.r.N))
            row=dict(mode=mode,slots=slots,segment=seg,variant=v,
                     **x[["cagr","mdd","sharpe"]].median().to_dict())
            for base in ["Layer","Reserve","LateBurst","Wait"]:
                delta=s.paired(x.cagr,data[base].cagr)
                risk=s.paired(x.mdd,data[base].mdd)
                row.update({"gain"+base:delta.median(),"risk"+base:risk.median(),
                            "beat"+base:100*(delta>0).mean()})
                if base=="Layer":
                    row.update(p05=delta.quantile(.05),p95=delta.quantile(.95))
            rows.append(row)
    return pd.DataFrame(rows)


def verdict(acc):
    rows=[]
    for v in s.RULES[1:]:
        block=acc[acc.variant==v].set_index(["mode","slots","segment"])
        def pick(mode="regular",slots=10,seg=s.FULL):
            return block.loc[(mode,slots,seg)]
        a=pick()
        main=dict(gain=a.gainLayer>0,beat=a.beatLayer>=75,risk=a.riskLayer>=0,
                  periods=all(pick(seg=p).gainLayer>=0 for p in s.PERIODS),opening=pick("opening").gainLayer>0)
        ext=dict(exclude5=pick("exclude5").gainLayer>0,slots5=pick(slots=5).gainLayer>=0,
                 slots20=pick(slots=20).gainLayer>=0)
        passed=all(main.values())
        rows.append(dict(variant=v,original=passed,robust=passed and all(ext.values()),
                         failed="|".join(k for k,x in {**main,**ext}.items() if not x),**main,**ext))
    return pd.DataFrame(rows)


def matched():
    frames=[]
    for key,*_ in s.r.pf.ACCOUNTS:
        _,_,t,*_=pd.read_pickle(s.prev.CACHE/f"{key}_regular.pkl")
        assert t.r9_idx.is_unique
        _,count=pd.read_pickle(s.cache((key,"regular",10,"Layer")))
        x=t[t.d120.notna()].copy()
        x["fills"]=count[x.r9_idx.to_numpy()]
        x["Top"]=s.flag(x,"Top")
        x["delta"]=100*(x.d117-x.now_common)
        x["clean"]=False
        for seg,g in x.groupby("segment"):
            x.loc[g.index,"clean"]=s.prev.prev.r22.prev.nonoverlap(g.stock.to_numpy(),g.entry.to_numpy())
        frames.append(x[["segment","day","stock",*s.SUBSETS,"now_common","d117","delta","fills","clean"]])
    return pd.concat(frames,ignore_index=True)


def score(x):
    rows=[]
    for seg in (*s.PERIODS,s.ALL,s.FULL):
        if seg==s.ALL:
            g=x
        elif seg==s.FULL:
            g=x[x.segment!=s.PERIODS[0]]
        else:
            g=x[x.segment==seg]
        for k in ("All",*s.CHOICES):
            if k=="All":
                b=g
            else:
                col,yes=s.CHOICES[k]
                b=g[g[col].eq(1).eq(yes)]
            rows.append(dict(segment=seg,group=k,n=len(b),stocks=b.stock.nunique(),used=int(b.fills.gt(0).sum()),
                             trades=b.fills.sum()/s.r.N,immediate=100*b.now_common.mean(),delay=100*b.d117.mean(),
                             avg=b.delta.mean(),median=b.delta.median(),days=b.day.nunique(),
                             day=b.groupby("day").delta.mean().mean(),clean=b.loc[b.clean,"delta"].mean(),
                             selected=np.average(b.delta,weights=b.fills) if b.fills.sum() else np.nan))
    out=pd.DataFrame(rows)
    gates=[]
    for k,g in out.groupby("group"):
        q=g.set_index("segment")
        parts=q.loc[list(s.PERIODS)]
        delta=np.r_[parts.avg,q.loc[s.ALL,["day","clean","selected"]].astype(float)]
        state=("small" if parts.n.min()<30 else "positive" if (delta>s.prev.EPS).all()
               else "negative" if (delta<-s.prev.EPS).all() else "mixed")
        gates.append(dict(group=k,direction=state))
    return out,pd.DataFrame(gates)


def main():
    data=pd.concat([pd.read_pickle(s.cache(task))[0] for task in s.tasks()],ignore_index=True)
    verify(data)
    acc=summarize(data)
    gates=verdict(acc)
    pairs=matched()
    events,direction=score(pairs)
    for name,d in [("seeds",data),("accounts",acc),("verdict",gates),("pairs",pairs),
                   ("events",events),("direction",direction)]:
        s.save(d,name)
    print(acc.pivot(index="variant",columns=["mode","slots","segment"],values="gainLayer").round(2).to_string())
    print(gates.iloc[:,:4].to_string(index=False))
    print(events[events.segment==s.ALL].merge(direction).round(2).to_string(index=False))


if __name__=="__main__":
    main()
