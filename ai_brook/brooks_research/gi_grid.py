"""B3 exit grid for the unchanged industry leadership + trust cost entry."""
from b_run import bars, cache, root, dates, periods, portfolio, measures, flags, pool_masks, select
from b_engine import FIXED, dynamic
import numpy as np
import pandas as pd
from itertools import product

out=root/'gi_exits'
out.mkdir(exist_ok=True)
TP=[20,25,30,35,40,45,50,55,60,70,80,100]
SL=[6,8,10,12,14,16,18,20]
ref=(50,12)
keys=['phase','pool','tp','sl']

def signals():
    d=pd.read_pickle(cache/'exit_B3.pkl')
    a=pd.read_pickle(cache/'growth_features.pkl')
    d=d.merge(a[['id','close','trust_cost']],on='id',validate='one_to_one')
    return d[flags(d)['G']&(d.close>d.trust_cost)].sort_values(['t','amount','i'],ascending=[True,False,True]).reset_index(drop=True)

def replay(d,tp,sl):
    FIXED['grid']=(tp,sl,120)
    z=dynamic(d.i.to_numpy(),d.t.to_numpy(),len(dates),'grid',{})
    assert (z.id==d.id).all() and not (z.ok&z.ret.isna()).any()
    if (tp,sl)==ref:
        pd.testing.assert_frame_equal(d[z.columns],z,check_dtype=False)
    return d.drop(columns=z.columns).join(z)

def describe(x,start,end):
    r=x.ret.to_numpy()
    cash,nav,eq=portfolio(x,start,end)
    return dict(**measures(r),**eq,hold=(x.exit-x.entry+1).mean(),codes=x.stock_id.nunique(),
                target_n=(x.reason=='target').sum(),stop_n=(x.reason=='stop').sum(),
                time_n=(x.reason=='time').sum(),deferred_n=(x.reason=='deferred').sum(),
                stress_win=(r>.004).mean()*100,stress_mean=r.mean()*100-.4),cash,nav

def split(d):
    for phase,interval in periods.items():
        start,end=dates.searchsorted(interval)
        a=d[(d.t>=start)&(d.t<end-122)]
        assert not (a.ok&(a.exit>=end)).any()
        for pool,mask in pool_masks(a).items():
            yield phase,pool,a[mask],start,end

def grid():
    d=signals()
    baseline={(phase,pool):select(a,2,10).index for phase,pool,a,_,_ in split(d)}
    print('signals',len(d),flush=True)
    rows=[]
    for tp,sl in product(TP,SL):
        g=replay(d,tp,sl)
        for phase,pool,a,start,end in split(g):
            x=select(a,2,10)
            paired=g.loc[baseline[phase,pool]]
            stats,_,_=describe(x,start,end)
            rows.append(dict(phase=phase,pool=pool,tp=tp,sl=sl,**stats,
                shared=len(x.index.intersection(paired.index)),fixed_n=len(paired),
                fixed_win=(paired.ret>0).mean()*100,fixed_mean=paired.ret.mean()*100))
        if sl==SL[-1]:print('target',tp,flush=True)
    s=pd.DataFrame(rows)
    assert len(s)==1152 and not s.duplicated(keys).any()
    orig=pd.read_csv(root/'growth/summary.csv').query("filter_id=='G' and screen=='I' and strategy=='B3'").set_index(keys[:2]).sort_index()
    prior=s.query("tp==50 and sl==12").set_index(keys[:2]).sort_index()
    for k in ['n','win','wins','mean','mdd','total','profit_ntd','worst','over10']:
        assert np.allclose(prior[k],orig[k]),k
    print('baseline checks:',len(prior))
    s['passes']=(s.win>=60)&(s['mean']>=10)
    # Choose on the early sample before reviewing the later results.
    early=s.query("phase=='train'").sort_values(['pool','mean','win','mdd'],ascending=[True,False,False,False])
    choices=early[early.win>=60].drop_duplicates('pool')
    s['early_pick']=s.set_index(keys[1:]).index.isin(choices.set_index(keys[1:]).index)
    s.to_csv(out/'summary.csv',index=False,encoding='utf-8-sig')
    print(s[s.early_pick][keys+['n','win','mean','profit_ntd']].round(3).to_string(index=False))
    print(s.groupby(keys[:2]).passes.sum())
if __name__=='__main__':
    grid()
