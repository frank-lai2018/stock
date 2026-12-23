"""A40/A80 with fixed pre-entry filters, including separate universe replays."""
from engine import *
from audit import equity
from evaluate import CASES
from factor_data import TECH
out=root/'factors'
out.mkdir(exist_ok=True)
periods={**PHASES,'continuous':('2016','2027')}
def flags(d,lagday=0):
    f=d['foreign'+str(lagday)]>0
    m=d['margin'+str(lagday)]<=0
    c=f&m
    t=d['trust'+str(lagday)]>0
    g=(d.sector20>0)&(d.pctile>=.70)
    return {'base':d.id>=0,'C':c,'T':t,'G':g,'CT':c&t,'CG':c&g,'TG':t&g,
            'any2':(c&t)|(c&g)|(t&g),'CTG':c&t&g,'F':f,'M':m}
def pool_masks(d):
    return {'all':d.id>=0,'tech':d.tech,'expanded':d.expanded}
def interval(x):
    months=pd.DataFrame({'month':x.signal_date.str[:7],'wins':x.ret>0,'r':x.ret*100,'n':1}).groupby('month').sum().to_numpy()
    if len(months)<2:return {}
    rng=np.random.default_rng(416)
    b=months[rng.integers(0,len(months),size=(5000,len(months)))].sum(axis=1)
    v=np.percentile(b[:,:2]/b[:,2:]*[100,1],[2.5,97.5],axis=0)
    return dict(win_lo=v[0,0],win_hi=v[1,0],mean_lo=v[0,1],mean_hi=v[1,1])
def run():
    source=pd.read_pickle(cache/'factor_features.pkl')
    rows=[];yearly=[];records=[];stress=[];coverage=[]
    for phase,(start,last) in periods.items():
        t0,t1=dates.searchsorted([start,last])
        g=source[(source.t>=t0)&(source.t<t1-82)].copy()
        for pool,eligible in pool_masks(g).items():
            sub=g[eligible]
            coverage.append(dict(phase=phase,pool=pool,n=len(sub),**{k:int(sub[k].notna().sum()) for k in ['foreign0','trust0','margin0','pctile']}))
        for case in ['A40','A80']:
            cfg=CASES[case][1]
            d=single(g,cfg,t1)
            normal,prior=flags(d),flags(d,1)
            for pool,eligible in pool_masks(d).items():
                for rule,flag in normal.items():
                    ids=dict(case=case,phase=phase,pool=pool,rule_id=rule)
                    mask=eligible&flag
                    x=select(d[mask],2,10)
                    assert len(x)>0 and x.ret.notna().all()
                    eq,_=equity(x,t0,t1)
                    rows.append({**ids,**stats(x),**eq,'candidates':int(mask.sum()),'stocks':x.stock_id.nunique(),
                        'worst':x.ret.min()*100,'hold':(x.exit-x.entry+1).mean(),**(interval(x) if phase=='test' else {})})
                    for yr,sub in x.groupby(x.signal_date.str[:4]):
                        yearly.append({**ids,'year':yr,**stats(sub)})
                    if phase=='test':
                        y=select(d[eligible&prior[rule]],2,10)
                        z=select(d[mask])
                        for name,w in [('extra40bp',x.assign(ret=x.ret-.004)),('flow_lag1',y),('uncapped',z)]:
                            stress.append(dict(**ids,variant=name,**stats(w)))
                    x['entry_date']=dates[x.entry];x['exit_date']=dates[x.exit]
                    x['entry_raw']=bars[x.i,0,x.entry]
                    x['exit_raw']=(1+x.ret+.006)*1.001/.999*x.entry_raw*bars[x.i,6,x.entry]/bars[x.i,6,x.exit]
                    for key in ['C','T','G']:x[key]=normal[key].loc[x.index]
                    x['net_pct']=100*x.ret
                    x['sector_pct']=100*x.sector20
                    x['rank_pct']=100*x.pctile
                    x=x.assign(**ids)
                    records.append(x[list(ids)+['stock_id','name','industry','signal_date','entry_date','exit_date','entry_raw','exit_raw','reason','net_pct','C','T','G','foreign0','margin0','trust0','sector_pct','rank_pct','amount']])
        print(phase,'done',flush=True)
    summary=pd.DataFrame(rows)
    base=summary[summary.rule_id=='base'].set_index(['case','phase','pool'])
    for col in ['win','mean','total','mdd']:
        summary['delta_'+col]=summary[col]-summary.join(base[[col]].rename(columns={col:'b'}),on=['case','phase','pool']).b
    for name,frame in [('summary',summary),('yearly',pd.DataFrame(yearly)),('stress',pd.DataFrame(stress)),('coverage',pd.DataFrame(coverage)),('trades',pd.concat(records,ignore_index=True))]:
        frame.to_csv(out/(name+'.csv'),index=False,encoding='utf-8-sig',float_format='%.8f')
    print(summary.query("phase=='test' and pool!='expanded'")[['case','pool','rule_id','n','wins','win','mean','pf','total','mdd']].round(2).to_string(index=False))
if __name__=='__main__':run()
