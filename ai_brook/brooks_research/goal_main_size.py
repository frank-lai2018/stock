"""How large should each main-strategy position be? The published ranking against 500 random same-day picks, with a cash limit.

Usage: python goal_main_size.py
"""
from gi_protect_paths import *
from goal_steps import wide
SIZES=[.04,.06,.08,.10];OUT80=root/'goal80'
def grow(pick,entry,out,step,ret,w,start,end):
    """Each buy is w of the previous close's equity, limited to cash. Money from a sale is usable from the next session."""
    flow=np.zeros(end);amount=[];gain=0.;seen=0;held=[];real=0.;full=0
    for k in pick:
        b=entry[k];gain+=flow[seen:b].sum();seen=b;still=[]
        for z,a,r in held:
            if z<b:real+=a*r
            else:still.append((z,a,r))
        held=still;cash=1+real-sum(a for _,a,_ in held);a=min(w*(1+gain),max(cash,0.));full+=a<w*(1+gain)*.999;flow[b:out[k]+1]+=a*step[k];held.append((out[k],a,ret[k]))
    return 1+np.cumsum(flow[start:]),full
def work(seeds):
    d=signals();t,w,p,b=RULES[BASE];g=dict(exits(d,t,w,b))[p];x,start,end=next((x,s,e) for ph,po,x,s,e in split(g) if (ph,po)==('continuous','expanded'));cols=[x[c].tolist() for c in ('i','t','exit','ok')];entry=x.entry.tolist();ret=x.ret.tolist();step=steps(x);when,stock,size=x.t.to_numpy(),x.i.to_numpy(),x.amount.to_numpy();rows=[];curves={}
    for s in seeds:
        order=np.lexsort((np.random.default_rng(9000+s).random(len(x)),when) if s else (stock,-size,when)).tolist();pick=quick(order,*cols)
        for v in SIZES:
            nav,full=grow(pick,entry,cols[2],step,ret,v,start,end);yrs=(pd.Timestamp(dates[end-1])-pd.Timestamp(dates[start])).days/365.25;rows.append(dict(draw=s,size=round(v*100),n=len(pick),cagr=(nav[-1]**(1/yrs)-1)*100,mdd=(nav/np.maximum.accumulate(nav)-1).min()*100,end=nav[-1]*1e6,short=full))
            y=pd.Series(nav,index=pd.to_datetime(dates[start:end]));e=y.groupby(y.index.year).last();curves[s,round(v*100)]=(e/e.shift(1).fillna(1.)-1)*100
    return rows,curves
if __name__=='__main__':
    wide()
    with ProcessPoolExecutor(3) as pool:parts=list(pool.map(work,[list(range(k,DRAWS+1,3)) for k in range(3)]))
    q=pd.DataFrame([r for p,_ in parts for r in p]);C={k:v for _,c in parts for k,v in c.items()};old=pd.read_csv(OUT/'summary.csv').query("pool=='expanded' and phase=='continuous'").set_index('rule').loc[BASE];a=q[(q.draw==0)&(q['size']==4)].iloc[0];assert abs(a.end-1e6-old.profit_ntd)<2 and abs(a.mdd-old.mdd)<1e-6,(a.end,old.profit_ntd)
    o=[]
    for v,g in q.groupby('size'):
        r=g[g.draw==0].iloc[0];m=g[g.draw>0];o.append(dict(每檔=f'{v}%',照成交額年化=r.cagr,照成交額回撤=r.mdd,期末=r.end,現金不足筆數=r.short,隨機年化中位=m.cagr.median(),隨機年化低=m.cagr.quantile(.025),隨機年化高=m.cagr.quantile(.975),隨機回撤中位=m.mdd.median(),隨機回撤最差=m.mdd.quantile(.025)))
    z=pd.DataFrame(o);print('主策略每檔資金比例，2016-01-04 起，最多 10 檔');print(z.round(1).to_string(index=False));z.to_csv(OUT80/'main_size.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    y=pd.DataFrame({'照成交額 4%':C[0,4],'照成交額 10%':C[0,10],'隨機中位 10%':pd.concat([C[s,10] for s in range(1,DRAWS+1)],axis=1).median(axis=1)});print('各年報酬');print(y.round(0).astype(int).T.to_string())
