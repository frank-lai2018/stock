"""Sensitivity of the main strategy and three light overlays to start date and position limit.

starts.csv delays the first eligible signal by 0 to 248 sessions. slots.csv changes the maximum
number of simultaneous positions, with the published ranking and with shuffled same-day picks.
"""
from gi_protect import *
from gi_protect_paths import quick,steps,wealth
from concurrent.futures import ProcessPoolExecutor

CASES={BASE:(0,0,0,0),'T0-0_P0_B20':(0,0,0,20),'T0-0_P40_B0':(0,0,40,0),'T40-20_P0_B0':(40,20,0,0)}
SLOTS=[5,6,7,8,9,10,11,12,13,14,15,18,20];DRAWS=200

def load():
    d=signals();a={}
    for tag,(t,w,p,b) in CASES.items():
        g=dict(exits(d,t,w,b))[p]
        for ph,po,x,start,end in split(g):
            if (ph,po)==('continuous','expanded'):a[tag]=x
    x=a[BASE]
    ranked=np.lexsort((x.i,-x.amount,x.t))
    return a,{k:[v[c].tolist() for c in ('i','t','exit','ok')] for k,v in a.items()},ranked,start,end

def starts():
    a,lists,ranked,start,end=load()
    when=a[BASE].t.to_numpy();entry=a[BASE].entry.tolist();rows=[]
    step={k:steps(v) for k,v in a.items()};ret={k:v.ret.to_numpy() for k,v in a.items()}
    for off in range(0,250,2):
        order=ranked[when[ranked]>=start+off].tolist()
        for k in a:
            pick=quick(order,*lists[k]);r=ret[k][pick]
            nav=wealth(pick,entry,lists[k][2],step[k],start+off,end)
            rows.append(dict(first_day=dates[start+off],rule=k,n=len(r),win=(r>0).mean()*100,mean=r.mean()*100,
                profit_ntd=round((nav[-1]-1)*1e6),mdd=100*(nav/np.maximum.accumulate(nav)-1).min()))
    return rows

def slots(part):
    a,lists,ranked,_,_=load()
    when=a[BASE].t.to_numpy();ret={k:v.ret.to_numpy() for k,v in a.items()};rows=[]
    for m in part:
        for k in a:
            pick=quick(ranked.tolist(),*lists[k],slots=m);r=ret[k][pick]
            row=dict(slots=m,rule=k,picks='turnover',n=len(r),win=(r>0).mean()*100,mean=r.mean()*100)
            if m>10:
                # Was the trade opened with fewer than ten positions, or only thanks to the wider limit?
                t,out=np.array(lists[k][1])[pick],np.array(lists[k][2])[pick]
                extra=np.array([(out[:j]>t[j]).sum()>=10 for j in range(len(pick))])
                for tag,q in [('first10',r[~extra]),('extra',r[extra])]:row.update({tag+'_n':len(q),tag+'_win':(q>0).mean()*100,tag+'_mean':q.mean()*100})
            rows.append(row)
        got=[]
        for s in range(1,DRAWS+1):
            order=np.lexsort((np.random.default_rng(9000+s).random(len(when)),when)).tolist()
            r=ret[BASE][quick(order,*lists[BASE],slots=m)]
            got.append((len(r),(r>0).mean()*100,r.mean()*100))
        n,w,v=np.array(got).T
        rows.append(dict(slots=m,rule=BASE,picks='shuffled',n=np.median(n),win=np.median(w),mean=np.median(v),
            win_low=np.percentile(w,2.5),win_high=np.percentile(w,97.5),mean_low=np.percentile(v,2.5),mean_high=np.percentile(v,97.5),both=((w>=60)&(v>=10)).mean()*100))
    return rows

def run():
    with ProcessPoolExecutor(3) as pool:
        one=pool.submit(starts)
        two=[r for part in pool.map(slots,[SLOTS[::2],SLOTS[1::2]]) for r in part]
        s=pd.DataFrame(one.result())
    z=pd.DataFrame(two).sort_values(['picks','rule','slots'])
    q=pd.read_csv(OUT/'summary.csv').query("pool=='expanded' and phase=='continuous'").set_index('rule')
    for r in s[s.first_day==s.first_day.min()].itertuples():assert r.n==q.n[r.rule] and r.profit_ntd==q.profit_ntd[r.rule] and np.isclose(r.mdd,q.mdd[r.rule])
    for r in z[(z.slots==10)&(z.picks=='turnover')].itertuples():assert r.n==q.n[r.rule] and np.isclose(r.mean,q['mean'][r.rule])
    s.to_csv(OUT/'starts.csv',index=False,encoding='utf-8-sig',float_format='%.8f')
    z.to_csv(OUT/'slots.csv',index=False,encoding='utf-8-sig',float_format='%.8f')
    b=s[s.rule==BASE]
    print(b.first_day.nunique(),'start dates; both thresholds met in',((b.win>=60)&(b['mean']>=10)).sum())
    print(s.groupby('rule')[['win','mean','profit_ntd','mdd']].agg(['min','median','max']).round(2).to_string())
    m=s.pivot(index='first_day',columns='rule')
    for k in list(CASES)[1:]:print(k,{c:f"{(m[c][k]>m[c][BASE]+1e-9).mean()*100:.1f}% beat, median {(m[c][k]-m[c][BASE]).median():.2f}" for c in ['win','mean','profit_ntd','mdd']})
    pd.set_option('display.width',250);pd.set_option('display.max_columns',30)
    print(z[z.rule==BASE].round(2).to_string(index=False))
if __name__=='__main__':run()
