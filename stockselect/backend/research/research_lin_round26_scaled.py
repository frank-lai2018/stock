"""Post-hoc comparison with a scaled daily benchmark. Uses realized mean exposures."""
import pandas as pd
import numpy as np
import research_lin_round26 as s
from research_lin_round26_sim import simulate, cache


def main():
    allrows=[]
    for key,*_ in s.r.pf.ACCOUNTS:
        task=(key,"regular",10,"Layer")
        simulate(task)
        dates,t0,*_=pd.read_pickle(s.CACHE/f"{key}_regular.pkl")
        base=np.load(s.CACHE/f"daily_{key}.npy")
        ret=base[:,1:]/base[:,:-1]-1
        _,ref=pd.read_pickle(cache(task))
        for v in s.RESERVED:
            actual,stats=pd.read_pickle(cache((key,"regular",10,v)))
            w=stats.exposure.to_numpy()/ref.exposure.to_numpy()
            assert (w<=1).all() and (w>0).all()
            eq=np.c_[np.ones(s.r.N),np.cumprod(1+w[:,None]*ret,axis=1)]
            for seg,k,a,z in s.r.pf.SEGMENTS:
                if k!=key:
                    continue
                sub=actual[actual.segment==seg].set_index("seed")
                for seed in range(s.r.N):
                    m=s.r.pf.seg_metrics(eq[seed],dates,a,z)
                    allrows.append(dict(variant=v,segment=seg,seed=seed,weight=w[seed],sim=m["cagr"],sim_mdd=m["mdd"],
                                        gain=sub.at[seed,"cagr"]-m["cagr"],risk=sub.at[seed,"mdd"]-m["mdd"]))
    scores=pd.DataFrame(allrows)
    s.save(scores,"scaled_seeds")
    out=scores.groupby(["segment","variant"])[["weight","sim","sim_mdd","gain","risk"]].median().reset_index()
    s.save(out,"scaled")
    print(out.round(3).to_string(index=False))


if __name__=="__main__":
    main()
