"""第五十九階段：整籃要不要停損。規則見 goal80/protocol.md 的亥之五十九。

用法：python book_nostop.py basket | account | others　需要先有 book_crate.py save 的 17 個檔案
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
NS=sys.argv[1:];sys.argv=['book_crate.py','_']
from book_crate import *
CUT={'停損 30%':.30,'停損 40%，現行':.40,'停損 50%':.50,'不停損':9.};net=lambda q:q*.999/1.001-.006
def two(z,s,last,good,sig,a1,a2,S):
    """S1 籃占淨值 a1、C1 籃占 a2 的帳戶，兩種籃子用同樣的停損。"""
    N=last-s+1;cash=np.ones(N);hold=np.zeros(N);busy={'S1':-1,'C1':-1};n=0
    for e in sorted(set(z['K'])|set(sig)):
        if e<s or e+1>last:continue
        for kind,share,P in (('S1',a1,z['K'].get(e) if e in good else None),('C1',a2,sig.get(e))):
            if P is None or share<=0 or busy[kind]>e:continue
            B,O=P;m=min(len(B),last-e);x,d,h=leave(B[:m],O[:m],z['we'][e+1:e+1+m],G44,S);amt=min(share*(cash[e-s]+hold[e-s]),cash[e-s])
            if amt<=1e-6:continue
            f=e+d if h<4 else last+1;cash[e+1-s:]-=amt;k=min(f,last+1)-e-1;hold[e+1-s:e+1-s+k]+=amt*net(B[:k]);busy[kind]=f;n+=1
            if h<4:cash[f-s:]+=amt*net(x)
    return cash+hold,n
def signals_(z,nm,C1P):
    D=np.asarray(z['dates']).astype(str);mk='台股' if nm[:2]=='台股' else nm;E=sorted(z['K']);o={}
    for e in C1P:
        if e['市場']==mk and D[0]<=e['日']<=D[-1]:
            t=int(np.searchsorted(D,e['日'],side='right'))-1
            if E[0]<=t:o[t]=(e['B'],e['O'])
    return o
if __name__=='__main__':
    table()
    if NS[0]=='basket':
        R=[]
        for nm in SIX:
            z=load_(nm);n=len(z['dates']);we=z['we']
            for t in z['m'].t[z['m'].good]:
                if t+961>=n:continue
                B,O=z['K'][t];r=dict(樣本=nm,月份=z['dates'][t][:7])
                for k,S in CUT.items():x,d,h=leave(B,O,we[t+1:t+1+len(B)],G44,S);r[k]=COST(x);r[k+'日']=d;r[k+'因']=h
                R.append(r)
        z=pd.DataFrame(R);z.to_csv(OUT/'nostop.csv',index=False,encoding='utf-8-sig',float_format='%.4f');y=z.月份.str[:4].astype(int);G={'挑選':z.樣本.isin(ALL),'驗證':z.樣本.isin(NEW7),'全部':pd.Series(True,index=z.index),'1997–2000':(y>=1997)&(y<=2000),'2006–2007':(y>=2006)&(y<=2007),'台股':z.樣本.str[:2]=='台股'};t=pd.DataFrame([dict(停損=k,**{g:T_(z[k][m]) for g,m in G.items()},停損次數=int((z[k+'因']==2).sum()),最差=round(z[k].min()*100,1),天數=round(z[k+'日'].mean())) for k in CUT]);t.to_csv(OUT/'nostop_summary.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False))
    if NS[0]=='account':
        C1P=[e for k in range(7) for e in pd.read_pickle(cache/f'book_c1_paths_{k}.pkl')];R=[]
        for nm in SIX:
            z=load_(nm);last=z['last'];good=set(z['m'].t[z['m'].good]);sig=signals_(z,nm,C1P);D=z['dates']
            for s in [t for t in sorted(z['K']) if t<last][:12:3]:
                y=(pd.Timestamp(D[last])-pd.Timestamp(D[s])).days/365.25
                for k,S in CUT.items():
                    for lab,a1,a2 in (('一次一籃，全部資金',1.,0),('S1 籃 70%、C1 籃 30%',.7,.3)):nav,n=two(z,s,last,good,sig,a1,a2,S);a,b=quality(nav,y);R.append(dict(樣本=nm,帳戶=lab,停損=k,起始=D[s][:7],年化=a,回撤=b,籃數=n))
        a=pd.DataFrame(R);a.to_csv(OUT/'nostop_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=a.groupby(['帳戶','停損','樣本'],sort=False)[['年化','回撤']].mean();print(g.groupby(['帳戶','停損'],sort=False).mean().round(2).assign(比=lambda v:(v.年化/v.回撤.abs()).round(3)).to_string());u=g.unstack('停損');print(u.round(1).loc['一次一籃，全部資金'].reindex(SIX).to_string());b=g.xs('停損 40%，現行',level='停損')
        for k in CUT:
            if k!='停損 40%，現行':c=g.xs(k,level='停損');d=c-b;print(k,{l:(round(v.年化.mean(),2),round(v.回撤.mean(),2),f'年化較高 {int((v.年化>1e-6).sum())}、較低 {int((v.年化<-1e-6).sum())}') for l,v in d.groupby(level=0,sort=False)})
    if NS[0]=='others':
        o=[];C1P=[e for k in range(7) for e in pd.read_pickle(cache/f'book_c1_paths_{k}.pkl')]
        for k,S in CUT.items():r=[COST(leave(e['B'],e['O'],e['we'],G44,S)[0]) for e in C1P];o.append(dict(對象='C1，59 次進場',停損=k,結果=T_(r),最差=round(min(r)*100,1)))
        sys.argv=['book_touch.py','_']
        from book_touch import indexes
        from book_early import series8,signals
        S_={**indexes(),**{k:v[0] for k,v in series8().items() if v[0] is not None and len(v[0])>=2500}};L=[]
        for nm,s in S_.items():
            v=s.to_numpy(float);we=week_end(s.index.to_numpy(str));seen=set()
            for T,a,b,m in signals(s):
                if a is None or a in seen or a+961>=len(v):continue
                seen.add(a);L.append((v[a+1:a+963]/v[a],we[a+1:a+963]))
        for k,S in CUT.items():r=[COST(leave(q,q,w,G44,S)[0]) for q,w in L];o.append(dict(對象=f'C1，36 個指數 {len(L)} 次',停損=k,結果=T_(r),最差=round(min(r)*100,1)))
        for lab,f in (('G1，美股 ETF','book_etf.pkl'),('G1，34 個指數','book_etf_long.pkl')):
            U=pd.read_pickle(cache/f);n=len(U['dates'])
            for k,S in CUT.items():r=[COST(leave(v[0],v[1],U['we'][t+1:t+1+len(v[0])],G44,S)[0]) for t,v in U['K'].items() if t+961<n];o.append(dict(對象=f'{lab} {len(r)} 籃',停損=k,結果=T_(r),最差=round(min(r)*100,1)))
        t=pd.DataFrame(o);t.to_csv(OUT/'nostop_others.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False))
