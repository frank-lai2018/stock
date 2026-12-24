"""第八十階段：S1 整籃改用 K 棒出場或進場。規則見 goal80/protocol.md 的亥之八十。

用法：python book_bar5.py run 樣本… | show
"""
import sys
CRT=sys.argv[1:];sys.argv=['x.py','_']
from types import SimpleNamespace
from book_bar2 import *
from book_basket import G44
from book_mix import quality
OUT=Path(__file__).resolve().parent/'goal80'
RULE={'E0':'現行目標 30→15%','E1':'月 K 空頭且有賺','E2':'月 K 空頭且賺 10%','E3':'週 K 空頭且賺 10%','E4':'日 K 空頭且賺 10%','E5':'達標後等週 K 空頭','E6':'達標後等月 K 空頭','E7':'每檔各自，月 K 空頭且有賺','N1':'等日 K 多頭才買','N2':'等週 K 多頭才買'};MAX=960;DAY={}
def path(p,f,i,s,L=MAX+2):
    """s 日收盤後決定、隔日開盤買進的整籃，之後每天的 開、高、低、收，相對於買價。"""
    a=s+1;e=p.o[i,a].astype(float)[:,None];return [(x[i,a:a+L]/e) for x in f]
def leave5(B,O,cond):
    """收盤符合條件，隔天開盤賣，最多 960 日。回傳 每天收盤的淨值倍數、賣出後的倍數、第幾天賣（沒賣出為 0）。"""
    m=min(len(B),MAX);k=np.flatnonzero(cond[:m])
    if len(k) and k[0]+1<len(O):return 1+COST(B[:k[0]+1]),1+COST(O[k[0]+1]),int(k[0])+2
    return 1+COST(B[:m]),1+COST(B[m-1]),m if m==MAX else 0
def run5(nm):
    p=panel(nm);n=p.n;z=pd.read_pickle(cache/f'bar_state_{S20.index(nm)}.pkl');mo=np.array([d[:7] for d in p.dates]);me={mo[t]:t for t in range(n)};last=int(np.flatnonzero(p.dates<'2001')[-1]) if nm=='台股90' else n-1
    live=np.isfinite(p.c)&np.isfinite(p.o)&np.isfinite(p.h)&np.isfinite(p.l);f=[np.where(live,x,p.last) for x in (p.o,p.h,p.l)]+[p.last];T=[me[m] for m in z['good'] if m in me and me[m]+3<n and m in z['S1']];Q=[np.full((len(T),n),np.nan,'float32') for _ in range(4)];I=[]
    for b,t in enumerate(T):
        i=z['S1'][mo[t]];i=i[p.ok[i,t]&p.can[i,t+1]];I.append(i);w=path(p,f,i,t)
        for q,x in zip(Q,w):q[b,t+1:t+1+x.shape[1]]=x.mean(0)
        a=max(t-649,1);pre=p.last[i,a-1:t].astype(float);r=[np.nanmean(x[i,a:t+1]/pre,axis=0) for x in f];c=np.nancumprod(r[3]);c=c/c[-1]*float((p.last[i,t]/p.o[i,t+1].astype(float)).mean());base=c/r[3]
        for q,x in zip(Q,r):q[b,a:t+1]=base*x
    q=SimpleNamespace(o=Q[0],h=Q[1],l=Q[2],c=Q[3],dates=p.dates,S=len(T),n=n);day=lambda m,end:(lambda y:(y.__setitem__((slice(None),end),m),y)[1])(np.zeros((len(T),n),bool));sig={}
    for k in 'DWM':((u,_),(v,_)),end=both(q,k);sig[k]=day(np.logical_or.reduce(list(u.values())),end),day(np.logical_or.reduce(list(v.values())),end)
    ((_,_),(v,_)),end=both(p,'M');own_=np.zeros((p.S,n),bool);own_[:,end]=np.logical_or.reduce(list(v.values()));X={k:{} for k in RULE};R=[]
    for b,t in enumerate(T):
        a=t+1;L=min(MAX+2,n-a);O,B=(q.o[b,a:a+L].astype(float),q.c[b,a:a+L].astype(float));net=COST(B);g=np.resize(G44,L);g[MAX:]=9;hit=B>=(1+g)*(1-EPS);bd,bw,bm=(sig[k][1][b,a:a+L] for k in 'DWM');after=np.maximum.accumulate(hit)
        for k,c in (('E0',hit),('E1',bm&(net>0)),('E2',bm&(net>=.1)),('E3',bw&(net>=.1)),('E4',bd&(net>=.1)),('E5',after&bw),('E6',after&bm)):X[k][t]=(t,*leave5(B,O,c))
        V,D=[],[]   # E7 每檔各自賣
        for j in I[b]:
            e=float(p.o[j,a]);c=COST(p.last[j,a:a+L].astype(float)/e);m=min(L,MAX);k=np.flatnonzero((own_[j,a:a+L]&(c>0))[:m]);v=1+c[:m];d=m if m==MAX else 0
            if len(k):
                y=k[0]+1
                while y<L and not(live[j,a+y] and not(p.h[j,a+y]==p.l[j,a+y] and p.o[j,a+y]/p.last[j,a+y-1]-1<=-.065)):y+=1
                if y<m:v=v.copy();v[y:]=1+COST(p.o[j,a+y]/e);d=y+1
            V.append(v);D.append(d)
        v=np.mean(V,0);d=0 if 0 in D else max(D);X['E7'][t]=(t,v[:max(d-1,1)] if d else v,float(v[-1]) if not d else float(v[min(d-1,len(v)-1)]),d)
        for k,s_ in (('N1','D'),('N2','W')):
            w=np.flatnonzero(sig[s_][0][b,t:t+20])
            if not len(w) or t+w[0]+3>=n:continue
            s=t+int(w[0]);i=I[b][p.can[I[b],s+1]]
            if len(i)<10:continue
            y=path(p,f,i,s);O2,B2=y[0].mean(0),y[3].mean(0);g=np.resize(G44,len(B2));g[MAX:]=9;X[k][t]=(s,*leave5(B2,O2,B2>=(1+g)*(1-EPS)))
        if t+961<n:DAY[(nm,mo[t])]=(B[:MAX+2].astype('float32'),O[:MAX+2].astype('float32'),bd[:MAX+2])
        if t+961<n:R.append(dict(樣本=nm,月份=mo[t],**{f'{k}{c}':v for k in RULE if t in X[k] and X[k][t][3] for c,v in (('',X[k][t][2]-1),('日',X[k][t][3]),('深',X[k][t][1].min()-1))}))
    A=[]
    for s in [me[m] for m in z['ends'] if m in me and me[m]<last][:12:3]:
        for k in RULE:
            nav=np.ones(last-s+1);cash=1.;free=s;cnt=0
            for t in sorted(X[k]):
                if t<free:continue
                e,v,w,d=X[k][t]
                if e+1>last:continue
                a=e+1-s;cnt+=1
                if d and e+d<=last:nav[a:a+d-1]=cash*v[:d-1];cash*=w;free=e+d;nav[free-s:]=cash
                else:m=min(len(v),last-e);nav[a:a+m]=cash*v[:m];nav[a+m:]=nav[a+m-1];break
            y=(pd.Timestamp(p.dates[last])-pd.Timestamp(p.dates[s])).days/365.25;a,b=quality(nav,y);A.append(dict(樣本=nm,做法=k,起始=p.dates[s][:7],年化=a,回撤=b,籃數=cnt))
    pd.to_pickle((pd.DataFrame(R),pd.DataFrame(A)),cache/f'bar_basket_{S20.index(nm)}.pkl');pd.to_pickle({k:v for k,v in DAY.items() if k[0]==nm},cache/f'bar_path_{S20.index(nm)}.pkl')   # 每籃的走勢與日 K 空頭訊號，第八十二階段使用
if __name__=='__main__':
    if not CRT:sys.exit(__doc__)
    table();t0=time.time()
    if CRT[0]=='run':
        for nm in CRT[1:]:run5(nm);print(nm,round(time.time()-t0),'秒',flush=True)
    if CRT[0]=='show':
        Z=[pd.read_pickle(cache/f'bar_basket_{k}.pkl') for k in range(20)];z=pd.concat([a for a,_ in Z],ignore_index=True);a=pd.concat([b for _,b in Z],ignore_index=True);z.to_csv(OUT/'bar_basket.csv',index=False,encoding='utf-8-sig',float_format='%.4f');a.to_csv(OUT/'bar_basket_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=a.groupby(['樣本','做法'],sort=False)[['年化','回撤']].mean();R=[]
        for lab,S in (('挑選',OLD),('台股',['台股90','台股old','台股new']),('驗證一',VAL[:7]),('驗證二',VAL[7:]),('全部',S20)):
            x=z[z.樣本.isin(S)];b=None
            for k in RULE:
                v=x[k].dropna();h=g.loc[S].xs(k,level='做法').mean();r=dict(組=lab,做法=k,名稱=RULE[k],籃=len(v),獲利=(v>0).mean()*100,平均=v.mean()*100,中位=v.median()*100,最差=v.min()*100,日=x[k+'日'].mean(),日中位=x[k+'日'].median(),深中位=x[k+'深'].median()*100,年化=h.年化,回撤=h.回撤);b=b or r;same=x.loc[v.index,'E0'];r['同月現行獲利'],r['同月現行平均']=(same>0).mean()*100,same.mean()*100
                if k[0]=='E':r['通過']=k!='E0' and r['獲利']>=b['獲利']-1 and (r['平均']>=b['平均']+3 and r['年化']>=b['年化']+.5 and r['回撤']>=b['回撤']-3 if lab=='挑選' else r['平均']>b['平均'] and r['年化']>=b['年化'])
                else:r['通過']=r['獲利']>=r['同月現行獲利'] and r['平均']>=r['同月現行平均'] and r['年化']>=b['年化']+(.5 if lab=='挑選' else 0)
                R.append(r)
        t=pd.DataFrame(R);t.to_csv(OUT/'bar_basket_summary.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
        for lab in t.組.unique():print('\n'+lab);print(t[t.組==lab].drop(columns='組').round(1).to_string(index=False))
