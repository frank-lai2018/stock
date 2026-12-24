"""第六十二階段：S1 整籃加上移動停利、分批停利、獲利保本。規則見 goal80/protocol.md 的亥之六十二。

用法：python book_trail.py run
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
TR=sys.argv[1:];sys.argv=['book_crate.py','_']
from book_crate import *
GIVE={'乙 移動停利，回吐四分之一':1/4,'丙 移動停利，回吐三分之一':1/3,'丁 移動停利，回吐二分之一':1/2};EMA_={'戊 跌破 20 日均線':20,'己 跌破 60 日均線':60};SAFE={'壬 漲過 10% 後跌回 2% 就賣':(1.10,1.02),'癸 漲過 15% 後跌回 5% 就賣':(1.15,1.05)}
NAMES=['甲 現行',*GIVE,*EMA_,'庚 先賣一半，另一半等 50% 或跌回 10%','辛 先賣一半，另一半回吐三分之一',*SAFE]
def first(m,k0=0):
    """k0 以後第一個成立的位置，沒有就是 −1。"""
    k=np.flatnonzero(m[k0:]);return int(k[0])+k0 if len(k) else -1
def parts(B,O,name):
    """一籃的賣出清單，每一項為（部位比例、第幾日賣、倍數）。資料不到 960 日而且還沒賣的，日數為 0。"""
    n=min(len(B),960);b=B[:n];g=G44[:n];hit=b>=(1+g)*(1-EPS);k0=first(hit);j=np.arange(n)
    def out(k,w):
        """收盤判斷的位置 k，下一個交易日開盤賣。"""
        if k>=0 and k+1<len(O) and k<959:return (w,k+2,float(O[k+1]))
        return (w,960,float(b[-1])) if n==960 else (w,0,float(b[-1]))
    def give(f):
        if k0<0:return -1
        top=np.maximum.accumulate(b[k0:]);return first(np.r_[np.zeros(k0,bool),b[k0:]<=1+(top-1)*(1-f)*(1+EPS)],k0+1)
    if name[0]=='甲':return [out(k0,1.)]
    if name in GIVE:return [out(give(GIVE[name]),1.)]
    if name in EMA_:
        if k0<0:return [out(-1,1.)]
        e=pd.Series(np.r_[1.,b]).ewm(span=EMA_[name],adjust=False).mean().to_numpy()[1:];return [out(first(b<e,k0),1.)]
    if name in SAFE:
        a,c=SAFE[name];arm=np.maximum.accumulate(b)>=a*(1-EPS);k1=first(arm&(b<=c*(1+EPS)));return [out(min(x for x in (k0,k1) if x>=0) if max(k0,k1)>=0 else -1,1.)]
    if k0<0:return [out(-1,1.)]
    if name[0]=='庚':m=(b>=1.5*(1-EPS))|(b<=1.10*(1+EPS));m[:k0+1]=False;return [out(k0,.5),out(first(m),.5)]
    return [out(k0,.5),out(give(1/3),.5)]
def account_(z,good,s,name):
    """一次一籃、全部資金。回傳淨值與完成籃數。"""
    last=z['last'];N=last-s+1;nav=np.ones(N);cash=1.;E=sorted(z['K']);t=next((e for e in E if e>=s and e in good and e+1<=last),None);k=0
    while t is not None:
        B,O=z['K'][t];m=min(len(B),last-t);P=parts(B[:m],O[:m],name);v=np.zeros(m);end=max(d for _,d,_ in P)
        for w,d,x in P:
            live=d-1 if d and d<960 else m if not d else d;v[:live]+=w*net(B[:live])
            if live<m:v[live:]+=w*net(x)
        if any(d==0 for _,d,_ in P):nav[t+1-s:]=cash*v;break
        nav[t+1-s:t+1-s+end]=cash*v[:end];cash*=sum(w*net(x) for w,_,x in P);k+=1;e0=t+end;nav[e0-s:]=cash;t=next((e for e in E if e>=e0 and e in good and e+1<=last),None)
    return nav,k
net=lambda q:q*.999/1.001-.006
if __name__=='__main__':
    table();R=[];A_=[]
    for nm in SIX:
        z=load_(nm);n=len(z['dates']);good=set(z['m'].t[z['m'].good]);E=sorted(z['K']);starts=[t for t in E if t<z['last']][:12:3]
        for t in sorted(good):
            if t+961>=n or t not in z['K']:continue
            B,O=z['K'][t];r=dict(樣本=nm,月份=z['dates'][t][:7])
            for a in NAMES:P=parts(B,O,a);r[a]=sum(w*COST(x) for w,_,x in P);r[a+'日']=sum(w*d for w,d,_ in P);r[a+'末']=max(d for _,d,_ in P)
            R.append(r)
        for a in NAMES:
            for s in starts:nav,k=account_(z,good,s,a);y=(pd.Timestamp(z['dates'][z['last']])-pd.Timestamp(z['dates'][s])).days/365.25;A_.append(dict(樣本=nm,做法=a,起始=z['dates'][s][:7],**dict(zip(('年化','回撤'),quality(nav,y))),籃數=k))
    r=pd.DataFrame(R);r.to_csv(OUT/'trail.csv',index=False,encoding='utf-8-sig',float_format='%.4f');a=pd.DataFrame(A_);a.to_csv(OUT/'trail_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=a.groupby(['樣本','做法'],sort=False)[['年化','回撤']].mean();rows=[]
    for lab,S in (('挑選',ALL),('驗證',NEW7),('全部',SIX)):
        x=r[r.樣本.isin(S)];b=None
        for k in NAMES:
            q=g.loc[S].xs(k,level='做法').mean();v=dict(組=lab,做法=k,籃=len(x),獲利=W_(x[k]),平均=x[k].mean()*100,中位=x[k].median()*100,最差=x[k].min()*100,日=x[k+'日'].mean(),最後日=x[k+'末'].mean(),年化=q.年化,回撤=q.回撤,比=q.年化/abs(q.回撤));b=b or v;v['通過']=k[0]!='甲' and v['獲利']>=b['獲利']-.5 and v['平均']>=b['平均']+1 and v['年化']>=b['年化']-1e-9 and v['回撤']>=b['回撤']-1;rows.append(v)
    t=pd.DataFrame(rows);t.to_csv(OUT/'trail_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(2).to_string(index=False));d=t[(t.組=='挑選')&t.通過];print('挑選通過',d.做法.tolist())
    if len(d):c=d.sort_values('平均').做法.iloc[-1];print('選中',c,'驗證通過',bool(t[(t.組=='驗證')&(t.做法==c)].通過.iloc[0]))
    y=r.月份.str[:4].astype(int);tw=r.樣本.str[:2]=='台股';print('\n分組');print(pd.DataFrame([{'做法':k,'台股 2001–2022':T_(r[k][tw&(r.樣本!='台股90')]),'台股 1993–2000':T_(r[k][r.樣本=='台股90']),'1997–2000 進場':T_(r[k][(y>=1997)&(y<=2000)]),'2006–2007 進場':T_(r[k][(y>=2006)&(y<=2007)])} for k in NAMES]).to_string(index=False));h=a[a.樣本.str[:2]=='台股'].groupby(['做法','樣本'],sort=False)[['年化','回撤']].mean();print(h.apply(lambda q:f'{q.年化:.1f}/{q.回撤:.1f}',axis=1).unstack().to_string())
