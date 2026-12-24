"""第七十三階段：用含下市公司的美股產業百年資料檢驗 S1 整籃規則。規則見 goal80/protocol.md 的亥之七十三。

用法：python book_century.py run | account
資料為 Ken French 資料庫的 49 個產業日報酬（CRSP），已轉成 cache/french/ind49.npz
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
CE=sys.argv[1:];sys.argv=['book_etf.py','_']
from book_etf import *
from book_early import signals
ERA5=[('1929–1945',1929,1945),('1946–1965',1946,1965),('1966–1984',1966,1984),('1985–2004',1985,2004),('2005–2022',2005,2022)]
def load49():
    """回傳 日期、產業名稱、含息累積淨值（還沒開始的為 NaN）、標普 500 價格。"""
    z=np.load(cache/'french/ind49.npz');d=pd.to_datetime(z['d'].astype(str)).strftime('%Y-%m-%d').to_numpy(str);r=z['r'].T;M=np.full(r.shape,np.nan)
    for q in range(len(r)):f=int(np.argmax(np.isfinite(r[q])));M[q,f:]=np.cumprod(1+np.nan_to_num(r[q,f:]))
    s=indexes()['標普 500'];s=s[~s.index.duplicated()].sort_index();ix=s.reindex(sorted(set(s.index)|set(d))).ffill().reindex(d).to_numpy(float);return d,z['names'].tolist(),M,ix
def state_(d,v):
    f=int(np.argmax(np.isfinite(v)));st=months(d[f:],v[f:]);st.index=st.index.str[:7];st=st[~st.index.duplicated(keep='last')];k=np.arange(len(st));return st.assign(ok=(st.run<20)&(st.gap15>=10)&(k>=19),seen=k>=19)
def baskets(d,M,ix):
    """每個月底的各種籃子。回傳結果表與 {做法: {t: 走勢}}。"""
    we=week_end(d);mo=pd.Series(d).str[:7].to_numpy();sp=state_(d,ix);S=[state_(d,m) for m in M];rng=np.random.default_rng(7);R=[];K={'A':{},'B':{},'指數':{}};n=len(d)
    for t in np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]):
        m=mo[t]
        if m not in sp.index or not sp.seen.loc[m] or t+3>=n:continue
        E=np.array([q for q in range(len(M)) if np.isfinite(M[q,t-250])]);C=np.array([q for q in E if m in S[q].index and S[q].ok.loc[m]],int);go=lambda c:(M[c,t+1:t+963]/M[c,t][:,None]).mean(0);x=sp.loc[m];r=dict(月份=m,大盤允許=bool(x.ok),連續=int(x.run),產業=len(E),允許產業=len(C));P={'A':go(s1_rank(M,E,t)[:5]),'全部產業':go(E),'指數':ix[t+1:t+963]/ix[t]}
        if len(C)>=3:c=s1_rank(M,C,t)[:5];P['B']=go(c);r['B名單']=' '.join(str(q) for q in c)
        for k in K:
            if k in P:K[k][int(t)]=(P[k],P[k])
        if t+961<n:
            for k,B in P.items():y,q,_=leave(B,B,we[t+1:t+1+len(B)],G44,9.);r[k]=COST(y);r[k+'日']=q;r[k+'深']=B[:q].min()-1
            v=[COST(leave(b,b,we[t+1:t+1+len(b)],G44,9.)[0]) for b in (go(rng.choice(E,5,replace=False)) for _ in range(3))];r['隨機']=np.mean(v);r['隨機勝']=np.mean(np.array(v)>0)
        R.append(r)
    return pd.DataFrame(R),K,sp,we
if __name__=='__main__':
    table();d,nm,M,ix=load49();z,K,sp,we=baskets(d,M,ix);y=z.月份.str[:4].astype(int)
    if CE[0]=='run':
        z['B名單']=z.B名單.map(lambda s:' '.join(nm[int(q)] for q in s.split()) if isinstance(s,str) else '');z.to_csv(OUT/'century.csv',index=False,encoding='utf-8-sig',float_format='%.4f');f=z[z.A.notna()];y=f.月份.str[:4].astype(int);rows=[]
        def line(k,m):a=f[m&f.大盤允許];b=f[m&~f.大盤允許];c=f[m&f.B.notna()];e=c[~c.大盤允許];g=lambda x:f'{T_(x)} ({len(x)})' if len(x) else '—';return dict(期間=k,A=g(a.A),A最差=a.A.min()*100,A深=a.A深.median()*100,隨機5=f'{a.隨機勝.mean()*100:.1f}/{a.隨機.mean()*100:+.1f}',全部產業=T_(a.全部產業),標普=T_(a.指數),不允許A=g(b.A),B全部=g(c.B),B大盤允許=g(c[c.大盤允許].B),B大盤不允許=g(e.B),B最差=c.B.min()*100)
        rows=[line('合計',y>0)]+[line(k,(y>=a)&(y<=b)) for k,a,b in ERA5]+[line('1929–1975',y<=1975),line('1976–2022',y>=1976)];t=pd.DataFrame(rows).set_index('期間');t.to_csv(OUT/'century_summary.csv',encoding='utf-8-sig',float_format='%.2f');print(t.round(1).T.to_string());a=f[f.大盤允許];ok=[W_(x)>=80 and x.mean()>=.10 for x in (a.A[(y[a.index]>=p)&(y[a.index]<=q)] for _,p,q in ERA5)];print('標準 A',W_(a.A)>=85 and a.A.mean()>=.12,ok,'→',bool(W_(a.A)>=85 and a.A.mean()>=.12 and sum(ok)>=4));c=f[f.B.notna()];e=c[~c.大盤允許];h=[e.B[y[e.index]<=1975],e.B[y[e.index]>=1976]];print('標準 B',W_(c.B)>=85 and c.B.mean()>=.12,[bool(W_(x)>=80 and x.mean()>=.10) for x in h])
        print('A 虧損的買進年',a[a.A<=0].月份.str[:4].value_counts().sort_index().to_dict());print('B 虧損的買進年',c[c.B<=0].月份.str[:4].value_counts().sort_index().to_dict());s=pd.Series(ix,index=d);s=s[s.notna()];o=int(np.argmax(np.isfinite(ix)));Q=[]
        for T,b,_,m in signals(s):
            if b is None:continue
            t=b+o
            if t+961>=len(d) or any(q[0]==d[t] for q in Q):continue
            E=[q for q in range(len(M)) if np.isfinite(M[q,t-250])];B=(M[s1_rank(M,E,t)[:5],t+1:t+963]/M[s1_rank(M,E,t)[:5],t][:,None]).mean(0);u=leave(B,B,we[t+1:t+1+len(B)],G44,9.);v=ix[t+1:t+963]/ix[t];w=leave(v,v,we[t+1:t+1+len(v)],G44,9.);Q.append((d[t],round(COST(u[0])*100,1),u[1],round(COST(w[0])*100,1),w[1],round((B[:u[1]].min()-1)*100,1)))
        q=pd.DataFrame(Q,columns=['C1訊號','S1前5產業','日','標普','標普日','途中最深']);q.to_csv(OUT/'century_c1.csv',index=False,encoding='utf-8-sig');print(q.to_string(index=False));print('C1',T_(q.S1前5產業/100),T_(q.標普/100),len(q))
    if CE[0]=='account':
        mk=np.load(cache/'french/ind49.npz');R=[];n=len(d);E0=[t for t in sorted(K['A']) if sp.ok.loc[d[t][:7]]]
        def nav_(P,s,e):
            """從 s 起一次一籃，到 e 為止。"""
            nav=np.ones(e-s+1);cash=1.;free=s
            for t in sorted(P):
                if t<free or t+1>e:continue
                b=P[t][0][:e-t];x,q,h=leave(b,b,we[t+1:t+1+len(b)],G44,9.);j=q-1 if h<3 else q;nav[t+1-s:t+1-s+j]=cash*(b[:j]*.999/1.001-.006)
                if h==4:nav[t+1-s+j:]=nav[t-s+j];break
                cash*=x*.999/1.001-.006;free=t+q;nav[free-s:]=cash
            return nav
        ok=lambda P:{t:v for t,v in P.items() if sp.ok.loc[d[t][:7]]};W={'A 大盤條件，前 5 個產業':ok(K['A']),'不看條件，前 5 個產業':K['A'],'B 產業各看自己的條件':K['B'],'大盤條件，買標普':ok(K['指數'])}
        for lab,a,b in [('1929–2026',1929,2026)]+ERA5:
            s0=int(np.flatnonzero((np.array([int(x[:4]) for x in d])>=a)&(np.arange(n)>=min(K['A'])))[0]);e=int(np.flatnonzero(np.array([int(x[:4]) for x in d])<=b)[-1]);yr=(pd.Timestamp(d[e])-pd.Timestamp(d[s0])).days/365.25
            for k,P in W.items():R.append(dict(期間=lab,做法=k,**dict(zip(('年化','回撤'),quality(nav_(P,s0,e),yr)))))
            for k,v in (('一直持有標普，不含息',ix),('一直持有全部產業，含息',None)):
                if v is None:g=np.isfinite(M[:,s0]);r_=(M[g][:,s0+1:e+1]/M[g][:,s0:e]-1).mean(0);v=np.cumprod(np.r_[1.,1+r_])
                else:v=v[s0:e+1]/v[s0]
                R.append(dict(期間=lab,做法=k,**dict(zip(('年化','回撤'),quality(v,yr)))))
        t=pd.DataFrame(R);t.to_csv(OUT/'century_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.assign(v=t.apply(lambda q:f'{q.年化:.1f}/{q.回撤:.1f}',axis=1)).pivot(index='做法',columns='期間',values='v')[[x for x,*_ in [('1929–2026',)]+ERA5]].to_string())
