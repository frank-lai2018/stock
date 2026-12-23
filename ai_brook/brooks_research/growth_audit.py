"""Audit the exploratory B3/G/trust combination on the same period, including inventory availability."""
from growth_run import *
def check():
    orig=features(pd.read_pickle(cache/'exit_B3.pkl'))
    stats0=pd.read_csv(DIR/'summary.csv')
    rows=[];trades=[]
    for phase in ['test','continuous']:
        start,end=dates.searchsorted(periods[phase])
        g=orig[(orig.t>=start)&(orig.t<end-122)&orig.expanded&flags(orig)['G']].copy()
        have=g.trust_cost.notna()
        for name,mask in [('G',g.t>=0),('available',have),('above',g.close>g.trust_cost),('below',g.close<=g.trust_cost)]:
            for cap in [1,2,3,0]:
                y=select(g[mask],cap,10 if cap else 0)
                eq={}
                if cap:cash,nav,eq=portfolio(y,start,end)
                rows.append(dict(phase=phase,selection=name,cap=cap,**measures(y.ret.to_numpy()),**eq))
                if cap==2 and name in ['above','G']:
                    rule='I' if name=='above' else 'original'
                    q=stats0.query("phase==@phase and pool=='expanded' and filter_id=='G' and screen==@rule and strategy=='B3'").iloc[0]
                    assert eq['profit_ntd']==q.profit_ntd and len(y)==q.n
                    y=y.assign(phase=phase,selection=name,entry_date=dates[y.entry],exit_date=dates[y.exit],entry_price=bars[y.i,0,y.entry],
                        exit_price=y.final/bars[y.i,6,y.exit],net_pct=100*y.ret,allocation_ntd=cash,pnl_ntd=cash*y.ret)
                    trades.append(y[['phase','selection','stock_id','name','industry','signal_date','close','trust_cost','entry_date',
                                     'entry_price','exit_date','exit_price','reason','net_pct','allocation_ntd','pnl_ntd']])
    z=pd.concat(trades)
    z.to_csv(DIR/'candidate_trades.csv',index=False,encoding='utf-8-sig')
    r=pd.DataFrame(rows)
    r.to_csv(DIR/'candidate_checks.csv',index=False,encoding='utf-8-sig')
    print(r.query("cap==2 or selection=='above'")[['phase','selection','cap','n','win','mean','profit_ntd','mdd']].round(4).to_string(index=False))
    x=z.query("phase=='continuous' and selection=='above'")
    print(x.groupby('industry').net_pct.agg(['size','mean']).round(2))
    print(x.nsmallest(1,'net_pct').to_string(index=False))
if __name__=='__main__':check()
