"""第七十一階段：S1 籃抱到一半時的勝算。規則見 goal80/protocol.md 的亥之七十一。

用法：python book_hold.py run
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
HO=sys.argv[1:];sys.argv=['book_wait.py','_']
from book_wait import *
FULL=list(LOTS)[0];DAYS=(60,120,240,480,720);BINS=[-9,-.3,-.2,-.1,0,.1,9];LAB=['跌 30% 以上','跌 20–30%','跌 10–20%','跌 0–10%','漲 0–10%','漲 10% 以上'];DROP=(.1,.2,.3,.4,.5)
def feel(B,O):
    """一籃在各檢查日的狀態與最後結果。x 為賣出倍數，d 為賣出日。"""
    d,_,x,_,_=deal(B,O,FULL);r=dict(最後=net(x)-1,日=d);p=B[:960]
    for D in DAYS:
        live=d>D;r[f'{D}']=p[D-1]-1 if live else np.nan;r[f'{D}後']=x/p[D-1]-1 if live else np.nan
    for q in DROP:
        k=np.flatnonzero(p[:min(d,960)]<=1-q+1e-9);r[f'跌{int(q*100)}']=k[0]+1 if len(k) else np.nan;r[f'跌{int(q*100)}後']=x/p[k[0]]-1 if len(k) else np.nan
    for g in (.11,.20):s,_,y,_,_=one_goal(B,O,g);r[f'目標{int(g*100)}日']=s
    return r
def one_goal(B,O,g):
    k=np.flatnonzero(B[:959]>=(1+g)*(1-EPS));return (int(k[0])+2,1,O[k[0]+1],0,0) if len(k) and k[0]+1<len(O) else (960,1,B[959],0,0)
def tables_(z,tag):
    g=z.批=='挑選';A=[];C=[];f=lambda v:f'{(v>0).mean()*100:.0f}/{v.mean()*100:+.1f}' if len(v) else '—'
    for D in DAYS:
        for lo,hi,l in zip(BINS,BINS[1:],LAB):
            m=(z[f'{D}']>lo)&(z[f'{D}']<=hi);x=z[m];a,b=x[g[m]],x[~g[m]]
            if len(x):A.append(dict(資料=tag,第幾日=D,目前=l,籃=len(x),獲利=W_(x.最後),最後平均=x.最後.mean()*100,之後變化=x[f'{D}後'].mean()*100,還要抱=(x.日-D).mean(),挑選=f'{f(a.最後)} ({len(a)})',驗證=f'{f(b.最後)} ({len(b)})',挑選之後=a[f'{D}後'].mean()*100,驗證之後=b[f'{D}後'].mean()*100,該賣=len(a)>=50 and len(b)>=30 and a[f'{D}後'].mean()<0 and b[f'{D}後'].mean()<0))
    for q in DROP:
        k=f'跌{int(q*100)}';m=z[k].notna();x=z[m];a,b=x[g[m]],x[~g[m]]
        if len(x):C.append(dict(資料=tag,曾經跌到=f'−{int(q*100)}%',比例=m.mean()*100,籃=len(x),獲利=W_(x.最後),最後平均=x.最後.mean()*100,之後變化=x[k+'後'].mean()*100,還要抱=(x.日-x[k]).mean(),挑選=f'{f(a.最後)} ({len(a)})',驗證=f'{f(b.最後)} ({len(b)})',該賣=len(a)>=50 and len(b)>=30 and a[k+'後'].mean()<0 and b[k+'後'].mean()<0))
    return pd.DataFrame(A),pd.DataFrame(C)
if __name__=='__main__':
    table();R=[]
    for nm in SIX:
        z=load_(nm);n=len(z['dates'])
        for r in z['m'].itertuples():
            if r.good and r.t+961<n:R.append(dict(樣本=nm,批='挑選' if nm in ALL else '驗證',月份=r.date[:7],**feel(*z['K'][r.t])))
    z=pd.DataFrame(R);z.to_csv(OUT/'hold.csv',index=False,encoding='utf-8-sig',float_format='%.4f');tw=z[z.樣本.str[:2]=='台股'];o=[tables_(z,'17 個樣本'),tables_(tw,'台股')]
    from book_early import series8
    Q=[]
    for g,S in (('驗證',{k:v[0] for k,v in series8().items()}),('挑選',indexes())):
        for nm,s in S.items():
            if s is None or len(s)<2500:continue
            s=s[~s.index.duplicated()].sort_index();v=s.to_numpy(float);d=s.index.to_numpy(str);st=months(d,v);st.index=st.index.str[:7];st=st[~st.index.duplicated(keep='last')];mo=pd.Series(d).str[:7].to_numpy()
            for t in np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]):
                if t+961>=len(v) or mo[t] not in st.index or st.index.get_loc(mo[t])<19:continue
                x=st.loc[mo[t]]
                if x.run<20 and x.gap15>=10:q=v[t+1:t+963]/v[t];Q.append(dict(樣本=nm,批=g,月份=mo[t],**feel(q,q)))
    i=pd.DataFrame(Q);o.append(tables_(i,'36 個指數'));A=pd.concat([a for a,_ in o]);C=pd.concat([c for _,c in o]);A.to_csv(OUT/'hold_time.csv',index=False,encoding='utf-8-sig',float_format='%.2f');C.to_csv(OUT/'hold_drop.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
    for t in ('17 個樣本','台股','36 個指數'):print(A[A.資料==t].drop(columns='資料').round(1).to_string(index=False));print(C[C.資料==t].drop(columns='資料').round(1).to_string(index=False));print()
    P=[.1,.25,.5,.75,.9];q=pd.DataFrame({k:x[c].quantile(P) for k,x,c in (('現行，17 樣本',z,'日'),('漲 11%，17 樣本',z,'目標11日'),('漲 20%，17 樣本',z,'目標20日'),('現行，台股',tw,'日'),('漲 11%，台股',tw,'目標11日'),('現行，指數',i,'日'))}).T;q.to_csv(OUT/'hold_days.csv',encoding='utf-8-sig',float_format='%.0f');print(q.round(0).to_string());print('該賣的狀況',A[A.該賣][['資料','第幾日','目前']].to_dict('records'),C[C.該賣][['資料','曾經跌到']].to_dict('records'))
