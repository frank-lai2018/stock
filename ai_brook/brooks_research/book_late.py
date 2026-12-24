"""第六十階段：S1 籃晚幾天買有沒有關係。規則見 goal80/protocol.md 的亥之六十。

用法：python book_late.py run 樣本 | show　樣本為 book_now 的十個與 book_abroad2 的七個
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
LA=sys.argv[1:];sys.argv=['book_lots.py','_']
from book_lots import *
SIX=ALL+NEW7;T_=lambda v:f'{(np.asarray(v,float)>0).mean()*100:.1f}/{np.mean(v)*100:+.1f}' if len(v) else '—'
if __name__=='__main__':
    table();t0=time.time()
    if LA[0]=='run':
        nm=LA[1];p,we,A,good,last=setup(nm);R=[]
        def go(i,t):
            i=i[p.can[i,t+1]]
            if len(i)<15 or t+961>=p.n:return np.nan
            o,c=(np.asarray(x) for x in p.paths(i,np.full(len(i),t),962)[2:]);x,d,h=leave(c.mean(0),o.mean(0),we[t+1:t+963],G44,9.);return COST(x)
        G=[t for t in sorted(good) if t+961+20<p.n];F={k:calm_at(p,[t+k for t in G],20) for k in (5,10,15)}
        for t in G:
            r=dict(樣本=nm,月份=p.dates[t][:7])
            for k in (0,5,10,15,20):r[f'月底名單，第 {k+1} 日買']=go(A[t],t+k)
            for k in (5,10,15):r[f'第 {k} 日重新選股']=go(F[k][t+k],t+k) if t+k in F[k] else np.nan
            R.append(r)
        pd.DataFrame(R).to_pickle(cache/f'book_late_{SIX.index(nm)}.pkl');print(nm,len(R),round(time.time()-t0),'秒')
    if LA[0]=='show':
        z=pd.concat([pd.read_pickle(cache/f'book_late_{k}.pkl') for k in range(17)],ignore_index=True);z.to_csv(OUT/'late.csv',index=False,encoding='utf-8-sig',float_format='%.4f');C=[c for c in z if c not in ('樣本','月份')];a,b=z.樣本.isin(ALL),z.樣本.isin(NEW7);W=lambda v:(v.dropna()>0).mean()*100;t=pd.DataFrame([dict(做法=c,籃=int(z[c].notna().sum()),全部=T_(z[c].dropna()),挑選=T_(z[c][a].dropna()),驗證=T_(z[c][b].dropna()),台股=T_(z[c][z.樣本.str[:2]=='台股'].dropna()),最差=round(z[c].min()*100,1),可接受=all(W(z[c][m])>=W(z[C[0]][m])-1.5 and z[c][m].mean()>=z[C[0]][m].mean()-.015 for m in (a,b))) for c in C]);t.to_csv(OUT/'late_summary.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False))
