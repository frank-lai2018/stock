"""Per-trade results without a tight time limit: longer holds and three let-it-run exits."""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
from goal_basket import *
HOLDS=(360,480,600,720,960)
yearly=lambda total,days:((1+total)**(245/days)-1)*100

def outcome2(i,t,rule,H):
    """Return and sessions held for each stock. Triggers use earlier sessions' highs; gaps fill at the open."""
    i=np.asarray(i);e,u=fill(i,t);end=t+H;R=np.full(len(i),np.nan);D=np.full(len(i),np.nan);S=np.full(len(i),'time',dtype='<U6')
    if end>=n:return R,D,S
    for k in np.flatnonzero(u>0):
        a=slice(u[k],end+1);c=pd.Series(close[i[k],a]).ffill().to_numpy();o,h,l=(P[x][i[k],a] for x in ('open','high','low'));j=len(c)-1;px=c[-1]
        if rule in ('+50','+100'):
            goal=e[k]*(1.5 if rule=='+50' else 2);q=np.flatnonzero(h>=goal)
            if len(q):j,px=q[0],goal;S[k]='target'
        elif rule=='trail':
            peak=np.fmax.accumulate(np.where(np.isfinite(h),h,-np.inf));before=np.r_[-np.inf,peak[:-1]]
            q=np.flatnonzero((before>=1.5*e[k])&(l<=before*.75))
            if len(q):j=q[0];px=min(o[j],before[j]*.75);S[k]='trail'
        R[k]=COST(px/e[k]);D[k]=j+1
    return R,D,S
def summary(R,D):
    g=np.isfinite(R);r,d=R[g],D[g]
    return dict(n=len(r),win=(r>0).mean()*100,mean=r.mean()*100,median=np.median(r)*100,hit50=(r>=.485).mean()*100,days=d.mean())
if __name__=='__main__':
    E=[t for t in triggers(.25) if t+360<n];C=[next(u for u in range(t,n) if index[u]>ma60[u]) for t in E];rows=[]
    plan=[('time',H) for H in HOLDS]+[('+50',720),('+100',720),('trail',720)]
    for mode,S in (('觸發就買',E),('站上60日線',C)):
        for t0,t in zip(E,S):
            x=factors(t)
            for pool,i in (('20檔',chosen(x,CASES['大型低淨值比'])),('全部',x.i.to_numpy())):
                for rule,H in plan:
                    if t+H>=n:continue
                    rows.append(dict(mode=mode,crash=dates[t0][:4],pool=pool,rule=rule,hold=H,**summary(*outcome2(i,t,rule,H)[:2]),index=(index[t+H]/index[t+1]-1)*100))
    z=pd.DataFrame(rows);z.to_csv(OUT/'long_hold.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',240);pd.set_option('display.max_columns',30)
    four=['2011','2015','2020','2022'];q=z[z.crash.isin(four)]
    for pool in ('20檔','全部'):
        for mode in ('觸發就買','站上60日線'):
            o=[]
            for rule,H in plan:
                v=q[(q['mode']==mode)&(q.pool==pool)&(q.rule==rule)&(q.hold==H)].set_index('crash').reindex(four)
                o.append(dict(出場={'time':f'抱{H}日','+50':'漲50%賣','+100':'漲100%賣','trail':'漲50%後回落25%'}[rule],勝率=' / '.join(f'{a:.0f}' for a in v.win),均值=' / '.join(f'{a:+.0f}' for a in v['mean']),平均勝率=v.win.mean(),平均均值=v['mean'].mean(),賺到五成=v.hit50.mean(),平均天數=v.days.mean(),年化=yearly(v['mean'].mean()/100,v.days.mean()),都達標=int(((v.win>=80)&(v['mean']>=50)).sum())))
            print(f'\n{pool}｜{mode}｜2011/2015/2020/2022');print(pd.DataFrame(o).round(1).to_string(index=False))
