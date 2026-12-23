"""Portfolio replays plus a matched-entry, independent-trade diagnostic."""
from b_engine import *
from factor_run import flags,pool_masks,periods
from engine import select
import sys
KEY=['phase','pool','filter_id','strategy']
def measures(r):
    n=len(r)
    gains=r[r>0]
    losses=r[r<=0]
    return {'n':n,'wins':len(gains),'win':100*len(gains)/n,'mean':100*r.mean(),
            'median':100*np.median(r),'over10':100*np.mean(r>.10),'n10':int((r>.10).sum()),
            'avg_win':100*gains.mean() if len(gains) else np.nan,
            'avg_loss':100*losses.mean() if len(losses) else np.nan,
            'pf':gains.sum()/(-losses.sum()) if losses.sum()<0 else np.nan,
            'worst':100*r.min(),'best':100*r.max(),'without_best':100*(r.sum()-r.max())/(n-1) if n>1 else np.nan}
def portfolio(x,start,end,src=bars):
    # P&L of each trade is marked net of all costs. Share the preceding close's NAV for same-day entries.
    pnl=np.zeros(end)
    qty=np.zeros(end)
    allocations=[]
    for i,b,z,r,k,hp in x[['i','entry','exit','ret','halfday','halfprice']].itertuples(index=False,name=None):
        assert start<b<=z<end
        capital=.04*(1+pnl[b-1])
        allocations.append(capital)
        ref=src[i,0,b]*src[i,6,b]
        mark=src[i,3,b:z+1]*src[i,6,b:z+1]
        if not np.isfinite(mark).all():
            mark=pd.Series(mark).ffill().fillna(ref).to_numpy(copy=True)
        if k>=0:
            mark[k-b:]=(mark[k-b:]+hp)/2
        mark=mark*.999/(ref*1.001)-1-.006
        mark[-1]=r
        pnl[b:z+1]+=capital*mark
        pnl[z+1:]+=capital*r
        qty[b:z+1]+=1
    assert qty.max()<=10
    nav=1+pnl[start:]
    assert np.isclose(nav[-1]-1,np.dot(allocations,x.ret))
    return np.array(allocations)*1e6,nav,{'profit_ntd':round(pnl[-1]*1e6),'total':pnl[-1]*100,
         'mdd':100*(nav/np.maximum.accumulate(nav)-1).min(),'avg_positions':qty[start:].mean()}
def run(phase):
    begin,finish=periods[phase]
    start,end=dates.searchsorted([begin,finish])
    stats=[];annual=[];rec=[];curves=[]
    for strategy in RULES:
        d=pd.read_pickle(cache/('exit_'+strategy+'.pkl'))
        d=d[(d.t>=start)&(d.t<end-122)].sort_values(['t','amount','i'],ascending=[True,False,True]).copy()
        assert not (d.ok&(d.exit>=end)).any()
        conditions=flags(d)
        for pool,eligible in pool_masks(d).items():
            for filt,selected in conditions.items():
                ids=dict(phase=phase,pool=pool,filter_id=filt,strategy=strategy)
                g=d[eligible&selected]
                paired=g[~g.t.duplicated() | (g.groupby('t').cumcount()==1)]
                paired=paired[paired.ok]
                x=select(g,2,10)
                al,nav,eq=portfolio(x,start,end)
                r=x.ret.to_numpy()
                stats.append({**ids,**measures(r),**eq,'hold':(x.exit-x.entry+1).mean(),
                    'positions':x.stock_id.nunique(),'days':x.t.nunique(),'halves':int((x.halfday>=0).sum()),
                    'deferred':int((x.reason=='deferred').sum()),'paired_n':len(paired),'paired_win':100*(paired.ret>0).mean(),
                    'paired_mean':100*paired.ret.mean(),'stress_win':100*np.mean(r>.004),'stress_mean':100*r.mean()-.4})
                for year,sub in x.groupby(x.signal_date.str[:4]):
                    annual.append({**ids,'year':year,**measures(sub.ret.to_numpy())})
                if phase in ('test','continuous') and filt in ('base','G','TG','CTG','T'):
                    if phase=='test':
                        curves.append(pd.DataFrame(dict(**ids,date=dates[start:end],nav_ntd=nav*1e6)))
                    x=x.assign(**ids)
                    x['entry_date']=dates[x.entry];x['exit_date']=dates[x.exit]
                    x['half_date']=np.where(x.halfday<0,'',dates[x.halfday])
                    x['entry_price']=bars[x.i,0,x.entry]
                    x['half_price']=x.halfprice/bars[x.i,6,x.halfday]
                    x['exit_price']=x.final/bars[x.i,6,x.exit]
                    x['net_pct']=r*100
                    x['allocated_ntd']=al
                    x['pnl_ntd']=r*al
                    rec.append(x[KEY+['stock_id','name','industry','signal_date','entry_date','entry_price','half_date',
                                        'half_price','exit_date','exit_price','reason','net_pct','allocated_ntd','pnl_ntd']])
    for label,obj in [('summary',pd.DataFrame(stats)),('yearly',pd.DataFrame(annual))]:
        obj.to_csv(cache/f'b_{phase}_{label}.csv',index=False,float_format='%.8f')
    if rec:pd.concat(rec).to_csv(OUT/(phase+'_trades.csv'),index=False,encoding='utf-8-sig',float_format='%.8f')
    if curves:pd.concat(curves).to_csv(OUT/'curves.csv',index=False,float_format='%.3f')
    print(phase,'finished',len(stats),flush=True)
def collect():
    for label in ['summary','yearly']:
        a=pd.concat([pd.read_csv(cache/f'b_{phase}_{label}.csv') for phase in periods],ignore_index=True)
        a.to_csv(OUT/(label+'.csv'),index=False,encoding='utf-8-sig',float_format='%.8f')
if __name__=='__main__':
    for phase in (sys.argv[1:] or ['test','train','validation','continuous','collect']):
        if phase=='collect':collect()
        else:run(phase)
