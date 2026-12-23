"""Selected B3 sensitivity, including eligibility order and entry-month grouping."""
from b_run import *
def review():
    summary=pd.read_csv(OUT/'summary.csv')
    d=pd.read_pickle(cache/'exit_B3.pkl')
    rows=[];detail=[]
    for phase in ('test','continuous'):
        t0,t1=dates.searchsorted(periods[phase])
        a=d[(d.t>=t0)&(d.t<t1-122)]
        for pool,flt in [('all','TG'),('tech','TG'),('expanded','TG'),('expanded','CG')]:
            g=a[pool_masks(a)[pool]&flags(a)[flt]]
            for cap in [1,2,3]:
                x=select(g,cap,10)
                alloc,nav,eq=portfolio(x,t0,t1)
                r=x.ret.to_numpy()
                month=x.groupby(x.signal_date.str[:7]).ret.agg(['sum','count',lambda v:(v>0).sum()])
                v=month.reindex(pd.period_range(dates[t0][:7],dates[t1-123][:7],freq='M').astype(str),fill_value=0).to_numpy()
                sel=(np.random.default_rng(947).integers(len(v),size=(5000,(len(v)+2)//3,1))+np.arange(3))%len(v)
                b=v[sel.reshape(5000,-1)[:,:len(v)]].sum(axis=1)
                lo,hi=np.nanpercentile(100*b[:,[0,2]]/np.where(b[:,1:2]>0,b[:,1:2],np.nan),[2.5,97.5],axis=0)
                rows.append(dict(phase=phase,pool=pool,filter_id=flt,cap=cap,**measures(r),**eq,
                            mean_lo=lo[0],mean_hi=hi[0],win_lo=lo[1],win_hi=hi[1]))
                if cap==2:
                    original=summary.query("phase==@phase and pool==@pool and filter_id==@flt and strategy=='B3'").iloc[0]
                    assert len(x)==original.n and eq['profit_ntd']==original.profit_ntd
                    x=x.assign(phase=phase,pool=pool,filter_id=flt,entry_date=dates[x.entry],exit_date=dates[x.exit],
                               allocated_ntd=alloc,pnl_ntd=alloc*r,net_pct=100*r,entry_price=bars[x.i,0,x.entry],exit_price=x.final/bars[x.i,6,x.exit])
                    detail.append(x[['phase','pool','filter_id','stock_id','name','industry','signal_date','entry_date','entry_price',
                                'exit_date','exit_price','reason','allocated_ntd','pnl_ntd','net_pct','foreign0','trust0','margin0','sector20','pctile']])
    s=pd.DataFrame(rows)
    s.to_csv(OUT/'B3_risk.csv',index=False,encoding='utf-8-sig')
    pd.concat(detail).to_csv(OUT/'B3_trades.csv',index=False,encoding='utf-8-sig')
    print(s[['phase','pool','filter_id','cap','n','win','mean','total','mean_lo','mean_hi','win_lo','win_hi']].round(2).to_string(index=False))
if __name__=='__main__':review()
