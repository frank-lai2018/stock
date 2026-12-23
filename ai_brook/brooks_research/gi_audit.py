"""Recheck shortlisted exits and quantify sensitivity to capacity and trade clustering."""
from gi_grid import *
from b_checks import check_path

def audit(configs):
    data=signals()
    local=pd.read_csv(out/'local.csv').query("tp==0")
    s=pd.concat([pd.read_csv(out/'summary.csv'),local]).set_index(keys)
    trades=[];capacity=[];curves=[];checked=0
    for tp,sl in sorted(configs):
        g=replay(data,tp or 1000000,sl)
        if tp==0:assert not (g.reason=='target').any()
        seen=set()
        for phase,pool,a,start,end in split(g):
            if pool!='expanded':continue
            ids=dict(phase=phase,pool=pool,tp=tp,sl=sl)
            row=s.loc[phase,pool,tp,sl]
            for cap in (1,2,3):
                x=select(a,cap,10)
                stats,cash,nav=describe(x,start,end)
                capacity.append(dict(**ids,cap=cap,**stats))
                if cap!=2:continue
                assert all(np.isclose(row[k],v) for k,v in stats.items())
                assert (x.close>x.trust_cost).all() and (x.pctile>=.7).all() and (x.sector20>0).all()
                assert (x.t+1==x.entry).all() and (x.exit>=x.entry).all()
                assert x.groupby('entry').size().max()<=2 and (x.groupby('stock_id').exit.shift().fillna(0)<x.entry).all()
                for r in x.itertuples():
                    if r.id in seen:continue
                    check_path('grid',r)
                    checked+=1
                    seen.add(r.id)
                curves.append(pd.DataFrame(dict(**ids,date=dates[start:end],nav_ntd=nav*1e6)))
                z=x.assign(**ids,entry_date=dates[x.entry],exit_date=dates[x.exit],entry_price=bars[x.i,0,x.entry],
                          exit_price=x.final/bars[x.i,6,x.exit],net_pct=x.ret*100,hold=x.exit-x.entry+1,
                          allocation_ntd=cash,pnl_ntd=cash*x.ret)
                assert abs(z.pnl_ntd.sum()-row.profit_ntd)<=.51
                trades.append(z[keys+['stock_id','name','industry','signal_date','close','trust_cost','entry_date','entry_price','exit_date','exit_price','reason','hold','net_pct','allocation_ntd','pnl_ntd']])
    print('independent paths',checked,flush=True)
    log=pd.concat(trades,ignore_index=True)
    log['year']=log.signal_date.str[:4]
    yearly=log.groupby(keys+['year']).agg(n=('net_pct','size'),win=('net_pct',lambda v:100*(v>0).mean()),mean=('net_pct','mean'),pnl_ntd=('pnl_ntd','sum')).reset_index()
    intervals=[]
    for phase,a in log.groupby('phase'):
        start,end=dates.searchsorted(periods[phase])
        months=pd.period_range(dates[start][:7],dates[end-123][:7],freq='M').astype(str)
        rng=np.random.default_rng(781)
        picks=(rng.integers(0,len(months),size=(5000,(len(months)+2)//3,1))+np.arange(3))%len(months)
        picks=picks.reshape(5000,-1)[:,:len(months)]
        dist={}
        for pair,u in a.groupby(['tp','sl']):
            grouped=u.groupby(u.signal_date.str[:7]).agg(n=('net_pct','size'),wins=('net_pct',lambda x:100*(x>0).sum()),gain=('net_pct','sum')).reindex(months,fill_value=0)
            m=grouped.to_numpy()[picks].sum(axis=1)
            dist[pair]=m[:,1:]/np.where(m[:,0:1]>0,m[:,0:1],np.nan)
        for pair,v in dist.items():
            lo,hi=np.nanpercentile(v-dist[ref],[2.5,97.5],axis=0)
            intervals.append(dict(phase=phase,tp=pair[0],sl=pair[1],delta_win_low=lo[0],delta_win_high=hi[0],delta_mean_low=lo[1],delta_mean_high=hi[1]))
    for name,df in [('trades',log),('yearly',yearly),('capacity',pd.DataFrame(capacity)),('curves',pd.concat(curves)),('intervals',pd.DataFrame(intervals))]:
        df.to_csv(out/(name+'.csv'),index=False,encoding='utf-8-sig',float_format='%.8f')

if __name__=='__main__':
    audit({ref,(55,12),(70,12),(80,10),(80,12),(80,14),(80,16),(100,12),(0,12)})
