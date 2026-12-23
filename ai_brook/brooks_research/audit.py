"""Continuous replay, liquidity controls, raw-price checks, and illustrative equity."""
from evaluate import *

def equity(x,start,end):
    # Use 4% of preceding closing NAV per position, mark all positions net of costs.
    pnl=np.zeros(end)
    count=np.zeros(end)
    for a in x.sort_values('entry').itertuples():
        b,z,i=a.entry,a.exit,a.i
        assert z<end and b>=start
        capital=.04*(1+pnl[b-1])
        p=bars[i,3,b:z+1]*bars[i,6,b:z+1]
        ref=bars[i,0,b]*bars[i,6,b]
        mark=pd.Series(p).ffill().fillna(ref).to_numpy()*.999/(ref*1.001)-1-.006
        mark[-1]=a.ret
        pnl[b:z+1]+=capital*mark
        pnl[z+1:]+=capital*a.ret
        count[b:z+1]+=1
    assert count.max()<=10
    nav=1+pnl[start:end]
    return dict(total=100*(nav[-1]-1),mdd=100*(nav/np.maximum.accumulate(nav)-1).min(),held=count[start:end].mean(),
                index_total=100*(m[end-1]/m[start]-1)),nav

def placebo(g,cfg,end,threshold):
    # For each actual trade select closest 10 same-date non-signal stocks by avg amount.
    pool=pools()
    ii=[];tt=[];trade=[]
    for t,z in g.groupby('t'):
        can=np.flatnonzero(pool[:,t]>=threshold)
        can=np.setdiff1d(can,exclude.get(t,[]))
        if not len(can):continue
        amt=bars[can,5,t-19:t+1].mean(axis=1)
        for idx,a in z.iterrows():
            near=can[np.argsort(abs(np.log(amt/a.amount)))[:10]]
            ii.extend(near);tt.extend([t]*len(near));trade.extend([idx]*len(near))
    r=simulate(np.array(ii),np.array(tt),end,*cfg)
    r['trade']=trade
    return r.groupby('trade').ret.mean().reindex(g.index)

def continuous(case):
    name,cfg=CASES[case]
    d=pd.read_pickle(cache/'signals.pkl')
    d=d[(d.t>=dates.searchsorted('2016'))&(d.t<len(dates)-cfg[2]-2)].copy()
    d['id']=d.i*len(dates)+d.t
    g=next(g for k,g in groups(d) if k==name) if case!='C' else d[d.rule==name]
    return select(single(g,cfg,len(dates)),3 if case=='C' else 2,10)

if __name__=='__main__':
    results=[];curves=[];years=[]
    for case,(name,cfg) in CASES.items():
        g,end=universe('test',case)
        exclude=g.groupby('t').i.apply(list).to_dict()
        x=select(single(g,cfg,end),3 if case=='C' else 2,10)
        x['base']=placebo(x,cfg,end,1 if case=='C' else 2)
        start=dates.searchsorted('2024')
        a,nav=equity(x,start,end)
        curves.append(pd.DataFrame(dict(case=case,date=dates[start:end],nav=nav,market=m[start:end]/m[start])))
        results.append(dict(case=case,variant='test',**stats(x),**a,match=x.base.mean()*100,
                            matched=x.base.notna().sum(),edge=(x.ret-x.base).mean()*100,**ci(x)))
        y=continuous(case)
        a,_=equity(y,dates.searchsorted('2016'),end)
        results.append(dict(case=case,variant='continuous',**stats(y),**a))
        results.append(dict(case=case,variant='carry_2024',**stats(y[y.t>=start])))
        for year,w in y.groupby([d[:4] for d in dates[y.t]]):
            years.append(dict(case=case,year=year,**stats(w)))
        # Unconditioned replay with same regime and volatility filters, take most liquid.
        avail=pools()>=(1 if case=='C' else 2)
        fast=pd.Series(m).rolling(20).mean().to_numpy()
        calendar=(np.arange(end)>=start)&(np.arange(end)<end-(32 if case=='C' else 82))
        if case.startswith('A'):calendar &= bull&(fast>lag(fast,5))
        if case=='C':calendar &= panic
        r,t=np.nonzero(avail&calendar)
        amt=np.zeros(len(r))
        for j in range(20):amt+=bars[r,5,t-j]/20
        v=pd.DataFrame(dict(i=r,t=t,amount=amt,id=r*len(dates)+t))
        v=v.sort_values('amount',ascending=False).groupby('t').head(13)
        z=select(single(v,cfg,end),3 if case=='C' else 2,10)
        a,_=equity(z,start,end)
        results.append(dict(case=case,variant='liquid',**stats(z),**a))
    res=pd.DataFrame(results)
    print(res.iloc[:,:17].round(2).to_string(index=False))
    res.to_csv(root/'audit.csv',index=False)
    pd.concat(curves).to_csv(root/'curves.csv',index=False)
    pd.DataFrame(years).to_csv(root/'continuous_years.csv',index=False)
