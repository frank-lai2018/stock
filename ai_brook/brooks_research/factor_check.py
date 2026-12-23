"""Reconcile prior run, pools, filter flags, exposures and linked month differences."""
from factor_run import *
s=pd.read_csv(out/'summary.csv')
z=pd.read_csv(out/'trades.csv')
prior=pd.read_csv(root/'trades.csv')
keys=['case','phase','pool','rule_id']
assert len(s)==264 and not s.duplicated(keys).any()
g=pd.read_pickle(cache/'factor_features.pkl')
raw=pd.read_csv(cache/'factor_snapshot.csv').set_index(['stock_id','date'])
for r in g.iloc[::73].itertuples():
    w=raw.loc[[(r.stock_id,k) for k in dates[r.t-5:r.t+1]]]
    assert np.allclose([w.foreign.iloc[1:].sum(min_count=5),w.trust.iloc[1:].sum(min_count=5),w.margin.iloc[-1]-w.margin.iloc[0]],[r.foreign0,r.trust0,r.margin0],equal_nan=True)
members=pd.read_csv(cache/'members.csv').set_index('stock_id').loc[codes]
for t in sorted(g.t.unique())[::35]:
    p=(bars[:,3,t]*bars[:,6,t])/(bars[:,3,t-20]*bars[:,6,t-20])-1
    by=pd.Series(p,index=codes).groupby(members.industry)
    scores=by.median().where(by.count()>=5)
    sel=g[g.t==t]
    assert np.allclose(sel.industry.map(scores),sel.sector20,equal_nan=True)
    assert np.allclose(sel.industry.map(scores.rank(pct=True)),sel.pctile,equal_nan=True)
assert (z.C==((z.foreign0>0)&(z.margin0<=0))).all()
assert (z['T']==(z.trust0>0)).all()
assert (z.G==((z.sector_pct>0)&(z.rank_pct>=70))).all()
for pool,mask in pool_masks(g).items():
    assert set(z[z.pool==pool].stock_id)<=set(g[mask].stock_id)
assert (z.entry_date>z.signal_date).all() and (z.exit_date>=z.entry_date).all()
tot=s.set_index(keys)
for key,x in z.groupby(keys):
    case,phase,pool,rule=key
    a=tot.loc[key]
    assert a.n==len(x) and a.wins==(x.net_pct>0).sum() and abs(a['mean']-x.net_pct.mean())<1e-6
    assert x.groupby('signal_date').size().max()<=2
    assert (x.groupby('stock_id').exit_date.shift().fillna('')<x.entry_date).all()
    use=np.bincount(dates.searchsorted(x.entry_date),minlength=len(dates)+1)-np.bincount(dates.searchsorted(x.exit_date)+1,minlength=len(dates)+1)
    assert use.cumsum().max()<=10
    if rule in ['C','T','G','CT','CG','TG','CTG']:assert x[list(rule)].all().all()
    if rule=='any2':assert x[['C','T','G']].sum(axis=1).min()>=2
    if rule=='base' and pool=='all' and phase!='continuous':
        p=prior[(prior.phase==phase)&(prior.case==case)]
        assert np.array_equal(p.stock_id,x.stock_id) and np.array_equal(p.signal_date,x.signal_date)
        assert np.allclose(p.ret*100,x.net_pct)
print('checks passed',len(z),'rows',len(s),'scenarios')
d=z[z.phase=='test'].copy()
d['month']=d.signal_date.str[:7]
d['win']=100*(d.net_pct>0)
months=pd.period_range('2024-01','2026-08',freq='M').astype(str)
rng=np.random.default_rng(861)
sel=((rng.integers(len(months),size=(5000,11,1))+np.arange(3))%len(months)).reshape(5000,-1)[:,:len(months)]
def boot(x):
    vals=x.groupby('month').agg(win=('win','sum'),mean=('net_pct','sum'),n=('net_pct','size')).reindex(months,fill_value=0).to_numpy()
    a=vals[sel].sum(axis=1)
    return a[:,:2]/np.where(a[:,2:]!=0,a[:,2:],np.nan)
comparisons=[]
for (case,pool),w in d.groupby(['case','pool']):
    base=boot(w[w.rule_id=='base'])
    for rule,x in w.groupby('rule_id'):
        b=boot(x)-base
        interval=np.nanpercentile(b,[2.5,97.5],axis=0).flatten()
        comparisons.append(dict(case=case,pool=pool,rule_id=rule,**dict(zip(['win_delta_lo','mean_delta_lo','win_delta_hi','mean_delta_hi'],interval))))
result=pd.DataFrame(comparisons)
result.to_csv(out/'comparisons.csv',index=False)
print(result.query("rule_id in ['G','TG','CTG']").round(2).to_string(index=False))
d.groupby(['case','pool','rule_id','industry'],dropna=False).agg(n=('stock_id','size'),avg_net_pct=('net_pct','mean'),win_pct=('win','mean')).to_csv(out/'industries.csv',encoding='utf-8-sig')
