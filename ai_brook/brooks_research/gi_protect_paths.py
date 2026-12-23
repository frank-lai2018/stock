"""How much of the result depends on which two candidates are bought each day?

Every draw shuffles the same-day ranking, then replays the identical slot limits. All rules
share the shuffled order within a draw, so their differences are paired.
"""
from gi_protect import *
from concurrent.futures import ProcessPoolExecutor

# The baseline, each single mechanism over its tested range, and the main combinations.
PICKS=[(0,0,0,0),(0,0,0,10),(0,0,0,20),(0,0,0,30),(0,0,20,0),(0,0,30,0),(0,0,40,0),(20,20,0,0),(30,15,0,0),(30,20,0,0),
       (40,15,0,0),(40,20,0,0),(0,0,40,20),(0,0,40,30),(40,20,40,0),(40,20,0,20),(40,20,40,20)]
RULES={name(*r):r for r in PICKS}
DRAWS=500;WORKERS=3

def quick(rank,i,t,out,ok,cap=2,slots=10):
    """Same rules as engine.select on plain lists. rank gives the buying priority."""
    busy={};held=[];keep=[];last=-1
    for k in rank:
        d=t[k]
        if d!=last:
            last=d;used=0
            held=[e for e in held if e>d];room=slots-len(held)
        if d<busy.get(i[k],0) or used>=room or used>=cap:continue
        used+=1
        if not ok[k]:continue
        keep.append(k);busy[i[k]]=out[k];held.append(out[k])
    return keep

def steps(x):
    """Daily P&L per unit of capital, net of all costs. Same marking as b_run.portfolio."""
    rows=[]
    for i,b,z,r,k,hp,ok in x[['i','entry','exit','ret','halfday','halfprice','ok']].itertuples(index=False,name=None):
        if not ok:rows.append(None);continue
        ref=bars[i,0,b]*bars[i,6,b]
        m=np.array(bars[i,3,b:z+1]*bars[i,6,b:z+1])
        if not np.isfinite(m).all():m=pd.Series(m).ffill().fillna(ref).to_numpy(copy=True)
        if k>=0:m[k-b:]=(m[k-b:]+hp)/2
        m=m*.999/(ref*1.001)-1-.006
        m[-1]=r
        rows.append(np.diff(m,prepend=0.))
    return rows

def wealth(pick,entry,out,step,start,end):
    """b_run.portfolio for one replay. Picks arrive in entry order, so earlier days are final."""
    flow=np.zeros(end);gain=0.;seen=0
    for k in pick:
        b=entry[k]
        gain+=flow[seen:b].sum();seen=b
        flow[b:out[k]+1]+=.04*(1+gain)*step[k]
    return 1+np.cumsum(flow[start:])

def chunk(seeds):
    d=signals();a={};area={}
    for tag,(t,w,p,b) in RULES.items():
        g=dict(exits(d,t,w,b))[p]
        for ph,po,x,start,end in split(g):
            if po!='expanded':continue
            if ph=='continuous':a[tag]=x
            area[ph]=(x.index,start,end)
    first=a[BASE]
    # A half sale never moves the final exit, so these rules share one selection per draw.
    lead={tag:name(t,w,0,b) for tag,(t,w,p,b) in RULES.items()}
    lists={tag:[a[tag][c].tolist() for c in ('i','t','exit','ok')] for tag in set(lead.values())}
    entry=first.entry.tolist()
    ret={tag:x.ret.to_numpy() for tag,x in a.items()}
    step={tag:steps(x) for tag,x in a.items()}
    when,stock,size=first.t.to_numpy(),first.i.to_numpy(),first.amount.to_numpy()
    rows=[]
    for ph,(index,start,end) in area.items():
        at=first.index.get_indexer(index)
        assert (at>=0).all()
        for s in seeds:
            # Draw 0 keeps the published turnover ranking.
            order=at[np.lexsort((np.random.default_rng(9000+s).random(len(at)),when[at]) if s else (stock[at],-size[at],when[at]))].tolist()
            chosen={tag:quick(order,*lists[tag]) for tag in lists}
            for tag in RULES:
                pick=chosen[lead[tag]]
                r=ret[tag][pick]
                nav=wealth(pick,entry,lists[lead[tag]][2],step[tag],start,end)
                rows.append(dict(phase=ph,draw=s,rule=tag,n=len(r),win=(r>0).mean()*100,mean=r.mean()*100,over1=(r>.01).mean()*100,
                    profit_ntd=round((nav[-1]-1)*1e6),mdd=100*(nav/np.maximum.accumulate(nav)-1).min()))
    return rows

def run():
    with ProcessPoolExecutor(WORKERS) as pool:
        rows=[r for part in pool.map(chunk,[list(range(k,DRAWS+1,WORKERS)) for k in range(WORKERS)]) for r in part]
    s=pd.DataFrame(rows).sort_values(['phase','draw','rule']).reset_index(drop=True)
    assert len(s)==4*(DRAWS+1)*len(RULES)
    q=pd.read_csv(OUT/'summary.csv').query("pool=='expanded'").set_index(['phase','rule'])
    real=s[s.draw==0].set_index(['phase','rule'])
    for k in ['n','win','mean','profit_ntd','mdd','over1']:assert np.allclose(real[k],q[k].reindex(real.index)),k
    out=[]
    for ph,mock in s[s.draw>0].groupby('phase'):
        base=mock[mock.rule==BASE].set_index('draw')
        for tag,g in mock.groupby('rule'):
            g=g.set_index('draw');row=dict(phase=ph,rule=tag,draws=len(g),both=((g.win>=60)&(g['mean']>=10)).mean()*100)
            for k in ['win','mean','over1','profit_ntd','mdd']:
                lo,mid,hi=np.percentile(g[k],[2.5,50,97.5]);d=g[k]-base[k]
                row.update({k+'_low':lo,k+'_mid':mid,k+'_high':hi,k+'_ranked':real[k][ph,tag],k+'_pctile':(g[k]<real[k][ph,tag]).mean()*100,
                            k+'_change':d.median(),k+'_beats':(d>1e-9).mean()*100})
            out.append(row)
    z=pd.DataFrame(out)
    z.to_csv(OUT/'paths.csv',index=False,encoding='utf-8-sig',float_format='%.8f')
    pd.set_option('display.width',250);pd.set_option('display.max_columns',60)
    print(len(real),'ranked replays matched',len(s),'replays')
    print(z[z.rule==BASE][['phase','both']+[k+x for k in ['win','mean','profit_ntd','mdd'] for x in ['_low','_mid','_high','_ranked','_pctile']]].set_index('phase').round(2).T.to_string())
    for ph in ['continuous','validation','test','train']:
        print(ph);print(z[z.phase==ph][['rule','both']+[k+x for k in ['win','mean','profit_ntd','mdd'] for x in ['_mid','_change','_beats']]].round(2).to_string(index=False))
if __name__=='__main__':run()
