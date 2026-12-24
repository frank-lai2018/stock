"""最近進場、還沒跑完期限的名單，目前的狀態。這些月份沒有參與過任何規則挑選。

用法：python book_recent.py [起始年月，預設 2025-01]
"""
import sys
from book_account import *
H2=dict(R=.15,K=1,S=0,goal='遞減30→10',L=960)
def status(p,i,t,R,K,S,goal,L):
    """走到資料最後一天為止。回傳 狀態、淨報酬（未結束以最後收盤計算）、已持有天數、份數。"""
    al=crash_levels(p)>0;out=[]
    for a,b in zip(i,t):
        n=min(L,p.n-1-b);s=slice(b+1,b+1+n);e=p.o[a,b+1];live=np.isfinite(p.c[a,s]);M=tuple(v[None].astype('float32') for v in (np.where(live,p.h[a,s]/e,-np.inf),np.where(live,p.l[a,s]/e,np.inf),np.where(live,p.o[a,s],p.last[a,s])/e,p.last[a,s]/e));r,d,u=plan(M,al[None,s],R,K,S,GOALS[goal]);hit=d[0]<n or n==L
        # 最後一天剛好停利或停損也算結束
        w='未結束' if not hit else ('停利' if r[0]>.08 else ('停損' if S and r[0]<0 else '期滿'))
        if w=='未結束' and n:
            q,_,_=plan(tuple(v[:,:n] for v in M),al[None,s],R,K,S,GOALS[goal]);w='停利' if M[0][0,-1]>=(1+GOALS[goal][n-1])*(1-1e-6) and u[0]==1 else w
        out.append((w,float(r[0]),int(d[0]),int(u[0])))
    return pd.DataFrame(out,columns=['狀態','r','days','units'])
if __name__=='__main__':
    table();since=sys.argv[1] if len(sys.argv)>1 else '2025-01';p=Panel('new');rank=monthly_calm(p);T=[t for t in sorted(rank) if p.dates[t][:7]>=since];i=np.concatenate([rank[t][:10] for t in T]);t=np.repeat(T,[len(rank[k][:10]) for k in T]);print('資料到',p.dates[-1],'｜進場',p.dates[T[0]+1],'至',p.dates[T[-1]+1],'共',len(i),'筆');rows=[]
    from book_far import can_buy
    w=pd.read_csv(cache/'index_1997.csv');can=pd.Series(can_buy(w.trade_date.to_numpy(str),w.close),index=w.trade_date.to_numpy(str)).reindex(p.dates[t]).fillna(True).to_numpy(bool);print('B80 因大盤條件不買的月底',sorted({str(d) for d in p.dates[t[~can]]}));allI,allT=i,t
    for nm,k in (('B80',RULE),('寬停損',WIDE),('H2',H2)):
        i,t=(allI[can],allT[can]) if nm=='B80' else (allI,allT);x=status(p,i,t,**k);x['m']=p.dates[t];done=x[x.狀態!='未結束'];op=x[x.狀態=='未結束'];rows.append(dict(做法=nm,停利=int((x.狀態=='停利').sum()),停損=int((x.狀態=='停損').sum()),未結束=len(op),已結束勝率=(done.r>0).mean()*100,已結束平均=done.r.mean()*100,未結束平均=op.r.mean()*100,目前全部勝率=(x.r>0).mean()*100,目前全部平均=x.r.mean()*100,最差=x.r.min()*100));y=x.assign(q=pd.PeriodIndex(x.m,freq='Q').astype(str)).groupby('q').agg(筆數=('r','size'),停利=('狀態',lambda v:(v=='停利').sum()),停損=('狀態',lambda v:(v=='停損').sum()),目前勝率=('r',lambda v:(v>0).mean()*100),目前平均=('r',lambda v:v.mean()*100));print('\n'+nm);print(y.round(1).T.to_string())
        x.assign(stock_id=p.codes[i].astype(str),signal=p.dates[t]).drop(columns='m').to_csv(OUT/f"recent_{ {'B80':'b80','寬停損':'b80_wide','H2':'h2'}[nm]}.csv",index=False,encoding='utf-8-sig',float_format='%.4f')
    print();print(pd.DataFrame(rows).round(1).to_string(index=False));idx=pd.read_csv(cache/'long_index.csv');print('同期指數',round((idx.close.iloc[-1]/idx.close[idx.trade_date<=p.dates[T[0]]].iloc[-1]-1)*100,1),'%；距最高收盤',round((idx.close.iloc[-1]/idx.close.max()-1)*100,1),'%')
