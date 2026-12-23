"""What each overlay changed: same 220 entries, swapped trades, and block-bootstrap ranges."""
from gi_protect import *
from gi_grid import periods
from b_run import portfolio

SHORT=['T0-0_P0_B20','T0-0_P0_B30','T0-0_P30_B0','T0-0_P40_B0','T40-20_P0_B0','T30-15_P0_B0',
       'T0-0_P40_B20','T0-0_P40_B30','T0-0_P30_B20','T40-20_P40_B0','T40-20_P0_B30','T40-20_P40_B30','T30-15_P30_B20']

def effect(x,ref):
    """Per-trade change in percentage points on identical entries."""
    d=(x.ret-ref.ret)*100
    up,down=d[d>1e-9],d[d<-1e-9]
    return dict(changed=len(up)+len(down),better=len(up),worse=len(down),gain_avg=up.mean(),cut_avg=down.mean(),
        gain_sum=up.sum(),cut_sum=down.sum(),net=d.mean(),loss_to_win=((ref.ret<=0)&(x.ret>0)).sum(),
        win_to_loss=((ref.ret>0)&(x.ret<=0)).sum(),fixed_win=(x.ret>0).mean()*100,fixed_mean=x.ret.mean()*100)

def blocks(phase,n=5000):
    """Three-month circular blocks of signal months, same seed and scheme as gi_audit."""
    start,end=dates.searchsorted(periods[phase])
    months=pd.period_range(dates[start][:7],dates[end-123][:7],freq='M').astype(str)
    rng=np.random.default_rng(781)
    pick=(rng.integers(0,len(months),size=(n,(len(months)+2)//3,1))+np.arange(3))%len(months)
    return months,pick.reshape(n,-1)[:,:len(months)]

def draw(x,months,pick):
    m=x.assign(m=x.signal_date.str[:7],w=(x.ret>0)*100.,r=x.ret*100,k=1.).groupby('m')[['k','w','r']].sum()
    a=m.reindex(months,fill_value=0).to_numpy()[pick].sum(axis=1)
    return a[:,1:]/np.where(a[:,:1]>0,a[:,:1],np.nan)

def run():
    d=signals()
    base=replay(d,80,12)
    ref={ph:select(a,2,10) for ph,po,a,_,_ in split(base) if po=='expanded'}
    # Every tradable signal bought once, ignoring position limits. A much larger, clustered sample.
    every={ph:a.index[a.ok] for ph,po,a,_,_ in split(base) if po=='expanded'}
    boot={ph:blocks(ph) for ph in ref}
    seed={ph:draw(ref[ph],*boot[ph]) for ph in ref}
    rows=[];rng=[];months=[]
    for (t,w),b in product(TRAILS,BREAKS):
        for p,g in exits(d,t,w,b):
            tag=name(t,w,p,b)
            # A half sale never moves the final exit, so the four partial settings share one selection.
            if not p:chosen={ph:select(a,2,10).index for ph,po,a,_,_ in split(g) if po=='expanded'}
            for ph,ix in chosen.items():
                x=g.loc[ix];r=ref[ph]
                start,end=dates.searchsorted(periods[ph])
                _,nav,_=portfolio(x,start,end)
                months.append(pd.DataFrame(dict(phase=ph,rule=tag,date=dates[start:end],nav_ntd=np.round(nav*1e6))).groupby(lambda k:dates[start+k][:7]).last())
                new=x.index.difference(r.index);gone=r.index.difference(x.index)
                rows.append(dict(phase=ph,rule=tag,**effect(g.loc[r.index],r),n=len(x),shared=len(x)-len(new),
                    added=len(new),added_mean=x.loc[new].ret.mean()*100,dropped=len(gone),dropped_mean=r.loc[gone].ret.mean()*100,
                    replay_mean=x.ret.mean()*100,all_n=len(every[ph]),all_win=(g.ret.loc[every[ph]]>0).mean()*100,all_mean=g.ret.loc[every[ph]].mean()*100))
                if tag in SHORT:
                    q=np.nanpercentile(draw(x,*boot[ph])-seed[ph],[2.5,97.5],axis=0)
                    rng.append(dict(phase=ph,rule=tag,delta_win=100*((x.ret>0).mean()-(r.ret>0).mean()),delta_win_low=q[0,0],delta_win_high=q[1,0],
                        delta_mean=100*(x.ret.mean()-r.ret.mean()),delta_mean_low=q[0,1],delta_mean_high=q[1,1]))
    e=pd.DataFrame(rows)
    s=pd.read_csv(OUT/'summary.csv').query("pool=='expanded'").set_index(['phase','rule'])
    z=e.set_index(['phase','rule'])
    assert len(e)==640 and np.allclose(z.fixed_mean,s.fixed_mean.reindex(z.index)) and np.allclose(z.replay_mean,s['mean'].reindex(z.index))
    e.to_csv(OUT/'paired.csv',index=False,encoding='utf-8-sig',float_format='%.8f')
    m=pd.concat(months,ignore_index=True)
    last=m.groupby(['phase','rule']).nav_ntd.last()-1e6
    assert np.allclose(last,s.profit_ntd.reindex(last.index),atol=1)
    m.to_csv(OUT/'monthly.csv',index=False,encoding='utf-8-sig',float_format='%.0f')
    i=pd.DataFrame(rng)
    i.to_csv(OUT/'intervals.csv',index=False,encoding='utf-8-sig',float_format='%.8f')
    pd.set_option('display.width',250);pd.set_option('display.max_columns',40)
    c=e[(e.phase=='continuous')&e.rule.isin(SHORT)]
    print(c.drop(columns=['phase','gain_sum','cut_sum']).round(2).to_string(index=False))
    print(i[i.phase=='continuous'].round(2).to_string(index=False))
    for ph in ref:
        q=e[e.phase==ph]
        print(ph,'fixed entries above base:',int((q.fixed_mean>100*ref[ph].ret.mean()+1e-9).sum()),'replay above base:',int((q.replay_mean>100*ref[ph].ret.mean()+1e-9).sum()),'all signals above base:',int((q.all_mean>q.all_mean.iloc[0]+1e-9).sum()),'of',len(q))
if __name__=='__main__':run()
