"""第六十三階段：S1 整籃先買一部分，跌了再買。規則見 goal80/protocol.md 的亥之六十三。

用法：python book_scale.py run
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
SC=sys.argv[1:];sys.argv=['book_heat.py','_']
from book_heat import *
# 名稱：每一批的資金比例與加碼門檻（第一批買價的倍數）
LOTS={'甲 一次買足':([1.],[]),'乙 一半，跌 15% 再一半':([.5,.5],[.85]),'丙 一半，跌 25% 再一半':([.5,.5],[.75]),'丁 三分之一，跌 15% 再三分之二':([1/3,2/3],[.85]),'戊 三等份，跌 15% 與 30%':([1/3]*3,[.85,.70])}
net=lambda q:q*.999/1.001-.006
def deal(B,O,name):
    """回傳（賣出第幾日、實際投入比例、投入部分的倍數、每日已投入比例、每日部位倍數）。日數 0 代表資料還沒走完。加碼與停利都在收盤判斷，隔日開盤成交。"""
    W,L=LOTS[name];n=min(len(B),960);unit=np.zeros(n);cost=np.zeros(n);u=W[0];c=W[0];k=0;add=set();U=np.empty(n);C=np.empty(n)
    # 逐批找加碼日：第一次收盤跌到門檻以下的隔日開盤
    days=[(0,W[0],1.)];p=0
    for w,x in zip(W[1:],L):
        j=np.flatnonzero(B[p:n]<=x*(1+EPS));
        if not len(j):break
        p=int(j[0])+p
        if p+1>=n:break
        days.append((p+1,w,float(O[p+1])));p+=1
    U[:]=0;C[:]=0
    for d,w,x in days:U[d:]+=w/x;C[d:]+=w
    ratio=B[:n]*U/C;hit=np.flatnonzero(ratio>=(1+G44[:n])*(1-EPS))
    if len(hit) and hit[0]+1<len(O) and hit[0]<959:
        s=int(hit[0])+1;q=[(d,w,x) for d,w,x in days if d<s];u=sum(w/x for _,w,x in q);c=sum(w for _,w,_ in q);return s+1,c,float(O[s])*u/c,C[:s],ratio[:s]
    return (960 if n==960 else 0),float(C[-1]),float(ratio[-1]),C,ratio
def account2(z,good,s,name):
    last=z['last'];nav=np.ones(last-s+1);cash=1.;E=sorted(z['K']);t=next((e for e in E if e>=s and e in good and e+1<=last),None);k=0
    while t is not None:
        B,O=z['K'][t];m=min(len(B),last-t);d,c,x,C,r=deal(B[:m],O[:m],name);v=C*net(r)+1-C;nav[t+1-s:t+1-s+len(v)]=cash*v
        if d==0:nav[t+1-s+len(v):]=nav[t-s+len(v)];break
        cash*=c*net(x)+1-c;k+=1;e0=t+d;nav[e0-s:]=cash;t=next((e for e in E if e>=e0 and e in good and e+1<=last),None)
    return nav,k
if __name__=='__main__':
    table();H=pd.read_csv(OUT/'heat.csv',encoding='utf-8-sig').set_index(['樣本','月份']).heat;R=[];A_=[]
    for nm in SIX:
        z=load_(nm);n=len(z['dates']);good=set(z['m'].t[z['m'].good]);starts=[t for t in sorted(z['K']) if t<z['last']][:12:3]
        for m in z['m'].itertuples():
            if m.t+961>=n:continue
            r=dict(樣本=nm,月份=m.date[:7],連續=m.run,結束後=m.gap,允許=m.good,過熱=H.get((nm,m.date[:7]),np.nan))
            for k in LOTS:d,c,x,_,_=deal(*z['K'][m.t],k);r[k]=net(x)-1;r[k[0]+'投']=c;r[k[0]+'日']=d
            R.append(r)
        for k in LOTS:
            for s in starts:nav,c=account2(z,good,s,k);y=(pd.Timestamp(z['dates'][z['last']])-pd.Timestamp(z['dates'][s])).days/365.25;A_.append(dict(樣本=nm,做法=k,起始=z['dates'][s][:7],**dict(zip(('年化','回撤'),quality(nav,y))),籃數=c))
    r=pd.DataFrame(R);r['組']=np.select([r.允許,r.連續>=40,r.連續>=30,r.連續>=20,r.結束後<=4,r.結束後<=9],['允許','走過頭 40 以上','走過頭 30–39','走過頭 20–29','結束後 0–4 個月','結束後 5–9 個月'],'其他');r.to_csv(OUT/'scale.csv',index=False,encoding='utf-8-sig',float_format='%.4f');a=pd.DataFrame(A_);a.to_csv(OUT/'scale_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=a.groupby(['樣本','做法'],sort=False)[['年化','回撤']].mean();rows=[];near=(r.連續>=20)&(r.過熱>=.45);tw=r.樣本.str[:2]=='台股'
    def line(x,k,**e):v=x[k];f=x[k[0]+'投'];w=v*f;return dict(**e,做法=k,籃=len(x),獲利=W_(v),投入報酬=v.mean()*100,預留報酬=w.mean()*100,賠錢平均=w[v<=0].mean()*100,最差=w.min()*100,加碼比例=(f>LOTS[k][0][0]+1e-9).mean()*100,日=x[k[0]+'日'].mean())
    for lab,S in (('挑選',ALL),('驗證',NEW7),('全部',SIX)):
        for k in LOTS:q=g.loc[S].xs(k,level='做法').mean();rows.append(dict(**line(r[r.允許&r.樣本.isin(S)],k,組=lab),年化=q.年化,回撤=q.回撤,比=q.年化/abs(q.回撤)))
    t=pd.DataFrame(rows);b=t.做法.map(lambda k:0);
    for lab in ('挑選','驗證'):
        m=t.組==lab;b=t[m].iloc[0];t.loc[m,'標準一']=(t[m].獲利>=b.獲利-1e-9)&(t[m].投入報酬>=15)&(t[m].賠錢平均>=b.賠錢平均+5)&(t[m].比>=1.1*b.比)&(t[m].做法!=b.做法)
    t.to_csv(OUT/'scale_allowed.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(2).to_string(index=False));print('\n台股三段，允許的月份');print(pd.DataFrame([line(r[r.允許&tw],k) for k in LOTS]).round(1).to_string(index=False));o=[]
    for G in ('走過頭 20–29','走過頭 30–39','走過頭 40 以上','結束後 0–4 個月','結束後 5–9 個月'):
        for k in LOTS:
            x=r[r.組==G];p,q=x[x.樣本.isin(ALL)],x[x.樣本.isin(NEW7)];ok=len(p)>=50 and len(q)>=50 and min(W_(p[k]),W_(q[k]))>=90 and min(p[k].mean(),q[k].mean())>=.12;o.append(dict(組=G,做法=k,籃=len(x),全部=T_(x[k]),挑選=T_(p[k]),驗證=T_(q[k]),台股=T_(x[tw][k]) if (tw&(r.組==G)).any() else '—',預留=round((x[k]*x[k[0]+'投']).mean()*100,1),通過=ok))
    for k in LOTS:x=r[near];o.append(dict(組='最接近現在',做法=k,籃=len(x),全部=T_(x[k]),挑選=T_(x[x.樣本.isin(ALL)][k]),驗證=T_(x[x.樣本.isin(NEW7)][k]),台股=T_(x[tw][k]),預留=round((x[k]*x[k[0]+'投']).mean()*100,1),通過=W_(x[k])>=85 and x[k].mean()>=.10))
    o=pd.DataFrame(o);o.to_csv(OUT/'scale_blocked.csv',index=False,encoding='utf-8-sig');print();print(o.to_string(index=False));h=a[a.樣本.str[:2]=='台股'].groupby(['做法','樣本'],sort=False)[['年化','回撤']].mean();print(h.apply(lambda q:f'{q.年化:.1f}/{q.回撤:.1f}',axis=1).unstack().to_string())
