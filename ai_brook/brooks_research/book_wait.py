"""第六十五、六十六階段：S1 不能買的月份分批買，用指數與帳戶檢驗。規則見 goal80/protocol.md 的亥之六十五、六十六。

用法：python book_wait.py index | account
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
WT=sys.argv[1:];sys.argv=['book_scale.py','_']
from book_scale import *
GR=('走過頭 20–29','走過頭 30–39','走過頭 40 以上','結束後 0–4 個月','結束後 5–9 個月')
def group(run,gap):return np.select([(run<20)&(gap>=10),run>=40,run>=30,run>=20,gap<=4,gap<=9],['允許','走過頭 40 以上','走過頭 30–39','走過頭 20–29','結束後 0–4 個月','結束後 5–9 個月'],'其他')
def monthly(s):
    """一個指數每個月底買進，五種買法的結果。"""
    v=s.to_numpy(float);d=s.index.to_numpy(str);st=months(d,v);st.index=st.index.str[:7];st=st[~st.index.duplicated(keep='last')];mo=pd.Series(d).str[:7].to_numpy();h=heat(s).to_numpy();R=[]
    for t in np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]):
        if t+961>=len(v) or mo[t] not in st.index or st.index.get_loc(mo[t])<19:continue
        q=v[t+1:t+963]/v[t];x=st.loc[mo[t]];r=dict(月份=mo[t],連續=int(x.run),結束後=int(x.gap15),過熱=h[t])
        for k in LOTS:n,c,y,_,_=deal(q,q,k);r[k]=net(y)-1;r[k[0]+'投']=c;r[k[0]+'日']=n
        R.append(r)
    return pd.DataFrame(R)
def account3(z,good,s,mode):
    """mode：甲 只在允許的月份、乙 不允許的月份分批買、丙 不看條件。"""
    last=z['last'];nav=np.ones(last-s+1);cash=1.;E=sorted(z['K']);free=s;n=[0,0];A,B_=list(LOTS)[:2]
    for e in E:
        if e<free or e+1>last or (mode=='甲' and e not in good):continue
        way=B_ if mode=='乙' and e not in good else A;B,O=z['K'][e];m=min(len(B),last-e);d,c,x,C,r=deal(B[:m],O[:m],way);v=C*net(r)+1-C;nav[e+1-s:e+1-s+len(v)]=cash*v
        if d==0:nav[e+1-s+len(v):]=nav[e-s+len(v)];return nav,n
        cash*=c*net(x)+1-c;n[way==B_]+=1;free=e+d;nav[free-s:]=cash
    return nav,n
if __name__=='__main__':
    table()
    if WT[0]=='index':
        from book_early import series8
        L=[]
        for g,S in (('一 21 個新指數',{k:v[0] for k,v in series8().items()}),('二 15 個舊指數',indexes())):
            for nm,s in S.items():
                if s is not None and len(s)>=2500:L.append(monthly(s[~s.index.duplicated()].sort_index()).assign(資料=g,指數=nm))
        z=pd.concat(L,ignore_index=True);z['組']=group(z.連續.to_numpy(),z.結束後.to_numpy());z.to_csv(OUT/'wait_index.csv',index=False,encoding='utf-8-sig',float_format='%.4f');rows=[];good=[]
        for G in ('允許','不允許合計',*GR,'20 個月以上而且過熱','20–29 個月而且過熱'):
            m={'允許':z.組=='允許','不允許合計':z.組!='允許','20 個月以上而且過熱':(z.連續>=20)&(z.過熱>=.45),'20–29 個月而且過熱':(z.連續>=20)&(z.連續<30)&(z.過熱>=.45)}.get(G,z.組==G);r=dict(組=G)
            for g,x in z[m].groupby('資料'):r[g[0]+'筆']=len(x);r.update({f'{g[0]} {k[0]}':T_(x[k]) for k in LOTS});r[g[0]+'預留']=round((x[list(LOTS)[1]]*x['乙投']).mean()*100,1)
            o=[x[list(LOTS)[1]] for _,x in z[m].groupby('資料')];r['通過']='' if G in ('允許','20–29 個月而且過熱') else all(W_(v)>=85 and v.mean()>=.12 for v in o) if G=='不允許合計' else all(W_(v)>=80 for v in o);rows.append(r)
        t=pd.DataFrame(rows);t.to_csv(OUT/'wait_index_summary.csv',index=False,encoding='utf-8-sig');print(t.set_index('組').T.to_string());x=z[z.組!='允許'];k=list(LOTS)[1];y=x.月份.str[:4].astype(int);b=x[x[k]<=0];print('不允許、(乙) 虧損',len(b),'/',len(x),'平均',round(b[k].mean()*100,1),'依年份',b.groupby(b.月份.str[:4]).size().to_dict());print('各指數 (乙)',{a:T_(v[k]) for a,v in x.groupby('指數',sort=False)});q=z[(z.指數=='台股')&(z.組!='允許')];print('台股大盤 不允許',len(q),{a[0]:T_(q[a]) for a in LOTS},'過熱 45% 以上',{a[0]:T_(q[q.過熱>=.45][a]) for a in LOTS},int((q.過熱>=.45).sum()))
    if WT[0]=='account':
        R=[]
        for nm in SIX:
            z=load_(nm);good=set(z['m'].t[z['m'].good]);starts=[t for t in sorted(z['K']) if t<z['last']][:12:3]
            for mode in '甲乙丙':
                for s in starts:nav,n=account3(z,good,s,mode);y=(pd.Timestamp(z['dates'][z['last']])-pd.Timestamp(z['dates'][s])).days/365.25;R.append(dict(樣本=nm,做法=mode,起始=z['dates'][s][:7],**dict(zip(('年化','回撤'),quality(nav,y))),一次買足=n[0],分批=n[1]))
        a=pd.DataFrame(R);a.to_csv(OUT/'wait_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=a.groupby(['樣本','做法'])[['年化','回撤','一次買足','分批']].mean();print(g[['年化','回撤']].apply(lambda q:f'{q.年化:.1f}/{q.回撤:.1f}',axis=1).unstack().reindex(SIX).T.to_string())
        for lab,S in (('挑選',ALL),('驗證',NEW7),('全部',SIX)):print(lab);print(g.loc[S].groupby('做法').mean().assign(比=lambda q:q.年化/q.回撤.abs()).round(2).to_string())
        x=g.xs('乙',level='做法')-g.xs('甲',level='做法');T=['台股90','台股old','台股new'];print('年化差',round(x.年化.mean(),2),'回撤差',round(x.回撤.mean(),2),'年化較高',int((x.年化>0).sum()),'台股',x.loc[T].round(2).to_dict('index'),'通過',bool(x.年化.mean()>=.5 and x.回撤.mean()>=-2 and (x.年化[T]>=0).sum()>=2))
