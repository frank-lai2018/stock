"""Compare screens on the B2 and B3 entry signals before ranking. No updates to the DB."""
import itertools
from b_run import *
DIR=root/'growth'
DIR.mkdir(exist_ok=True)
KEYS=['phase','pool','filter_id','strategy','screen']
BASES=['TG','CG','G','base']
def features(d):
    return d.merge(pd.read_pickle(cache/'growth_features.pkl').drop(columns=['stock_id','t','signal_date']),on='id',validate='one_to_one')
def tests(d):
    masks=dict(R=d.yoy>0,A=d.accel>0,M=d.strong,I=d.close>d.trust_cost,F=d.close>d.foreign_cost)
    choices={'original':np.ones(len(d),dtype=bool)}
    for n in range(4):
        for combo in itertools.combinations('RAM',n):
            mask=np.ones(len(d),dtype=bool)
            for k in combo:mask &= masks[k].to_numpy()
            prefix=''.join(combo)
            if n:choices[prefix]=mask
            for k in 'IF':choices[prefix+k]=mask&masks[k].to_numpy()
    if d.main_cost.notna().any():
        choices['X']=(d.close>d.main_cost).to_numpy()
        choices['RAMX']=choices['RAM']&choices['X']
    return choices
def run(phase):
    start,end=dates.searchsorted(periods[phase])
    rows=[];yearly=[];trades=[];cover=[];checks=[]
    for strategy in ['B2','B3']:
        d=features(pd.read_pickle(cache/('exit_'+strategy+'.pkl')))
        d=d[(d.t>=start)&(d.t<end-122)].sort_values(['t','amount','i'],ascending=[True,False,True]).reset_index(drop=True)
        f=flags(d)
        tests0=tests(d)
        for pool,univ in pool_masks(d).items():
            for base in BASES:
                mask=(univ&f[base]).to_numpy()
                ids=dict(phase=phase,pool=pool,filter_id=base,strategy=strategy)
                if strategy=='B2':
                    sub=d[mask]
                    cover.append(dict(phase=phase,pool=pool,filter_id=base,signals=len(sub),
                        **{k:int(sub[k].notna().sum()) for k in ['yoy','accel','trust_cost','foreign_cost','main_cost']},
                        **{k:int((mask&tests0[k]).sum()) for k in ['R','A','M','I','F','RAM','RAMI','RAMF']}))
                for name,yes in tests0.items():
                    keys=dict(**ids,screen=name)
                    g=d[mask&yes]
                    x=select(g,2,10)
                    if x.empty:
                        rows.append(dict(**keys,n=0));continue
                    r=x.ret.to_numpy()
                    allocated,nav,eq=portfolio(x,start,end)
                    rows.append(dict(**keys,signals=len(g),**measures(r),**eq,hold=(x.exit-x.entry+1).mean(),
                        n_codes=x.stock_id.nunique(),n_days=x.t.nunique(),stress_win=100*(r>.004).mean(),
                        stress_mean=100*r.mean()-.4))
                    if phase not in ['test','continuous']:continue
                    for yr,u in x.groupby(x.signal_date.str[:4]):
                        yearly.append(dict(**keys,year=yr,n=len(u),wins=int((u.ret>0).sum()),win=100*(u.ret>0).mean(),mean=100*u.ret.mean()))
                    if base in ['TG','CG'] and name in ['original','R','A','M','I','F','RA','RAM','RAMI','RAMF','RAMX','X']:
                        x=x.assign(**keys,entry_date=dates[x.entry],exit_date=dates[x.exit],net_pct=100*r,
                            allocation_ntd=allocated,pnl_ntd=allocated*r,entry_price=bars[x.i,0,x.entry],exit_price=x.final/bars[x.i,6,x.exit])
                        trades.append(x[KEYS+['stock_id','name','industry','signal_date','entry_date','exit_date','entry_price','exit_price',
                            'reason','net_pct','allocation_ntd','pnl_ntd','report_month','yoy','quarter_yoy','prior_yoy','accel','close','main_cost','trust_cost','foreign_cost','twse','ma20','ma60','ma120','ma60_before']])
                if phase in ['test','continuous'] and base in ('TG','CG'):
                    for label,mk in [('lag_month',(d.yoy_lag>0)&(d.accel_lag>0)&d.strong),('single_month',(d.yoy>0)&(d.mom_accel>0)&d.strong),
                                     ('trend240',(d.yoy>0)&(d.accel>0)&d.trend240),('higher_growth',(d.yoy>=10)&(d.accel>0)&d.strong)]:
                        for suffix,passed in [('',True),('I',tests0['I']),('F',tests0['F'])]:
                            x=select(d[mask&mk&passed],2,10)
                            if len(x):checks.append(dict(**ids,screen='RAM'+suffix,variant=label,**measures(x.ret.to_numpy())))
                    for suffix,col in [('I','trust_cost'),('F','foreign_cost')]:
                        x=select(d[mask&tests0['RAM']&d[col].notna()],2,10)
                        if len(x):checks.append(dict(**ids,screen='RAM'+suffix,variant='line_available',**measures(x.ret.to_numpy())))
    for name,data in [('summary',rows),('yearly',yearly),('coverage',cover),('sensitivity',checks)]:
        if data:pd.DataFrame(data).to_csv(cache/f'gr_{phase}_{name}.csv',index=False)
    if trades:pd.concat(trades,ignore_index=True).to_csv(DIR/(phase+'_trades.csv'),index=False,encoding='utf-8-sig',float_format='%.8f')
    print(phase,len(rows),flush=True)
def collect():
    for name in ['summary','yearly','coverage','sensitivity']:
        ff=['test','continuous'] if name in ['yearly','sensitivity'] else list(periods)
        z=pd.concat([pd.read_csv(cache/f'gr_{phase}_{name}.csv') for phase in ff],ignore_index=True)
        if name=='summary':
            keys=KEYS[:-1]
            for col in ['mean','win','total','mdd']:
                baseline=z[z.screen=='original'].set_index(keys)[col].rename('prior')
                z['delta_'+col]=z[col]-z.join(baseline,on=keys).prior
        z.to_csv(DIR/(name+'.csv'),index=False,encoding='utf-8-sig',float_format='%.8f')
if __name__=='__main__':
    for phase in sys.argv[1:] or ['test','validation','train','continuous','collect']:
        if phase=='collect':collect()
        else:run(phase)
