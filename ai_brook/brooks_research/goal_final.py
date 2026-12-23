"""All crashes since 2000 under one set of exits. Every trade is counted from its own entry price.

2001 and 2002 use Yahoo prices of surviving companies and rank by turnover only. 2008 uses every company
listed at the time with closes sampled every fifth session until 2010. 2011 onward is daily. The 2025 crash is
unfinished, so its open trades are valued at the last close.
"""
import sys,warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
import goal_2008_path as g8,goal_2000 as g0
from goal_2008_path import *
from goal_hold import yearly
CAP=720
def apply(M,kind,a=0,b=0):
    h,l,o,c=M;r=np.arange(len(c));before=np.c_[np.full(len(c),-np.inf),np.fmax.accumulate(h,axis=1)[:,:-1]]
    if kind=='limit':hit=h>=1+a;px=np.full_like(c,1+a)
    elif kind=='trail':hit=(before>=1+a)&(l<=before*(1-b));px=np.minimum(o,before*(1-b))
    else:hit=np.zeros_like(c,bool);px=c
    any_=hit.any(axis=1);j=np.where(any_,hit.argmax(axis=1),c.shape[1]-1);return COST(np.where(any_,px[r,j],c[r,j])),j
def sources(mode,k=20):
    """(label, path matrices, rows of the top k picks, session count per column)"""
    out=[];s=pd.read_csv(cache/'index_1997.csv').trade_date.tolist();a0=s.index('2000-01-04');cal=s[a0:a0+1480];names,A=g0.load(cal);c=pd.DataFrame(A['close'].T).ffill(limit=10).to_numpy().T
    for day in (('2000-08-30','2002-08-05') if mode=='now' else ('2001-01-09','2002-10-23')):
        t=cal.index(day);amt=np.nanmean(A['value'][:,max(0,t-19):t+1],axis=1);gap=A['open'][:,t+1]/c[:,t]-1
        i=np.flatnonzero((amt>=2e7)&np.isfinite(A['open'][:,t+1])&~((A['high'][:,t+1]==A['low'][:,t+1])&(gap>=.065))&(np.abs(gap)<.5));e=A['open'][i,t+1][:,None];w=slice(t+1,t+CAP+1)
        C=pd.DataFrame(c[i][:,w]/e).ffill(axis=1).to_numpy();f=lambda k:np.where(np.isfinite(A[k][i][:,w]),A[k][i][:,w]/e,C);out.append((day,(f('high'),f('low'),f('open'),C),np.argsort(-amt[i])[:k],np.arange(1,CAP+1)))
    day='2008-07-02' if mode=='now' else '2009-01-05';x,C,days,_,_=g8.rebuild(day,CAP);C=pd.DataFrame(C).ffill(axis=1).to_numpy();q=(x.amount.rank(pct=True)+x.pbr.where(x.pbr>0).rank(pct=True,ascending=False).fillna(0)).to_numpy();out.append((day,(C,)*4,np.argsort(-q,kind='stable')[:k],np.asarray(days)))
    for t0 in triggers(.25):
        t=t0 if mode=='now' else next((u for u in range(t0,n) if index[u]>ma60[u]),None)
        if t is None or t+300>=n:continue
        x=factors(t);i=x.i.to_numpy();e,u=fill(i,t);i=i[u>0];H=min(CAP,n-1-t);top=chosen(x,CASES['大型低淨值比'],k);out.append((dates[t],matrix(i,t,H),np.flatnonzero(np.isin(i,top)),np.arange(1,H+1)))
    return out
RULES14=[('limit',a,0) for a in (.5,.75,1.,1.5)]+[('trail',a,b) for a in (.5,.75,1.) for b in (.2,.25,.3)]+[('time',0,0)]
name14=lambda k:{'limit':f'漲{k[1]*100:.0f}%全賣','trail':f'漲{k[1]*100:.0f}%後回落{k[2]*100:.0f}%','time':'抱滿720日'}[k[0]]
if __name__=='__main__':
    g8.ex=pull("select stock_id::int stock_id,action_date::text action_date,prev_close/ref_price f from corp_action where kind='div' and action_date between '2008-07-01' and '2010-01-04' and stock_id ~ '^[1-9][0-9]{3}$' and prev_close>0 and ref_price>0")
    mode=sys.argv[1];rows=[]
    for day,M,top,days in sources(mode):
        for k in RULES14:
            R,j=apply(M,*k)
            for pool,g in (('全部',np.arange(len(R))),('20檔',top)):
                r=R[g];rows.append(dict(entry=day,pool=pool,rule=name14(k),n=len(r),win=(r>0).mean()*100,mean=r.mean()*100,hit50=(r>=.485).mean()*100,worst=r.min()*100,days=days[j[g]].mean(),lowest=(np.nanmin(np.nanmean(M[3][g],axis=0))-1)*100))
    z=pd.DataFrame(rows);assert z[['win','mean']].notna().all().all();z.to_csv(OUT/f'all_crashes_{mode}.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',250);pd.set_option('display.max_columns',40)
    for pool in ('20檔','全部'):
        q=z[z.pool==pool];g=q.groupby('rule',sort=False).agg(勝率=('win','mean'),均值=('mean','mean'),最低勝率=('win','min'),最低均值=('mean','min'),單次逾五成=('mean',lambda v:(v>=50).sum()),天數=('days','mean'));g['年化']=yearly(g['均值']/100,g['天數']);print(mode,pool,q.entry.nunique(),'次');print(g.round(1).to_string())
        W=q.pivot(index='entry',columns='rule',values='win');V=q.pivot(index='entry',columns='rule',values='mean');res=[]
        for d in W.index:
            w,v=W.drop(d).mean(),V.drop(d).mean();good=v[w>=80];b=(good if len(good) else v).idxmax();res.append((d,b,W.loc[d,b],V.loc[d,b]))
        print('  留一法挑出場：',[(d[:4],b,round(a),round(m)) for d,b,a,m in res],'平均',round(np.mean([r[2] for r in res]),1),round(np.mean([r[3] for r in res]),1))
    print(z[(z.pool=='20檔')&z.rule.isin(['漲100%全賣','漲50%後回落25%','抱滿720日'])].pivot(index='entry',columns='rule',values=['win','mean','days']).round(0).to_string());print(z[(z.rule=='抱滿720日')].pivot(index='entry',columns='pool',values=['lowest','n']).round(1).to_string())
