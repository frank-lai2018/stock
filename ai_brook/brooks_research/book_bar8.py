"""第八十三階段：S1 整籃降低停利目標，抱短一點的代價。規則見 goal80/protocol.md 的亥之八十三。

用法：python book_bar8.py run 樣本… | show
"""
import sys
FAST=sys.argv[1:];sys.argv=['x.py','_']
from book_bar5 import *
OUT=Path(__file__).resolve().parent/'goal80';AIM={'現行 30→15%':None,'5%':.05,'8%':.08,'10%':.10,'12%':.12,'15%':.15,'20%':.20}
def run8(nm):
    p=panel(nm);n=p.n;z=pd.read_pickle(cache/f'bar_state_{S20.index(nm)}.pkl');mo=np.array([d[:7] for d in p.dates]);me={mo[t]:t for t in range(n)};last=int(np.flatnonzero(p.dates<'2001')[-1]) if nm=='台股90' else n-1;f=[np.where(np.isfinite(p.o)&np.isfinite(p.c),p.o,p.last),p.last];X={k:{} for k in AIM};R=[]
    for t in [me[m] for m in z['good'] if m in me and me[m]+3<n and m in z['S1']]:
        i=z['S1'][mo[t]];i=i[p.ok[i,t]&p.can[i,t+1]];O,B=(x.mean(0) for x in path(p,f,i,t));g=np.resize(G44,len(B));g[MAX:]=9;c=COST(B)
        for k,x in AIM.items():X[k][t]=(t,*leave5(B,O,B>=(1+g)*(1-EPS) if x is None else c>=x))
        if t+961<n:R.append(dict(樣本=nm,月份=mo[t],**{f'{k}{c_}':v for k in AIM for c_,v in (('',X[k][t][2]-1),('日',X[k][t][3]))}))
    A=[]
    for s in [me[m] for m in z['ends'] if m in me and me[m]<last][:12:3]:
        for k in AIM:
            nav=np.ones(last-s+1);cash=1.;free=s;cnt=0
            for t in sorted(X[k]):
                if t<free or t+1>last:continue
                _,v,w,d=X[k][t];a=t+1-s;cnt+=1
                if d and t+d<=last:nav[a:a+d-1]=cash*v[:d-1];cash*=w;free=t+d;nav[free-s:]=cash
                else:m=min(len(v),last-t);nav[a:a+m]=cash*v[:m];nav[a+m:]=nav[a+m-1];break
            y=(pd.Timestamp(p.dates[last])-pd.Timestamp(p.dates[s])).days/365.25;a,b=quality(nav,y);A.append(dict(樣本=nm,做法=k,起始=p.dates[s][:7],年化=a,回撤=b,每年籃數=cnt/y))
    pd.to_pickle((pd.DataFrame(R),pd.DataFrame(A)),cache/f'bar_fast_{S20.index(nm)}.pkl')
if __name__=='__main__':
    if not FAST:sys.exit(__doc__)
    table();t0=time.time()
    if FAST[0]=='run':
        for nm in FAST[1:]:run8(nm);print(nm,round(time.time()-t0),'秒',flush=True)
    if FAST[0]=='show':
        Z=[pd.read_pickle(cache/f'bar_fast_{k}.pkl') for k in range(20)];z=pd.concat([a for a,_ in Z],ignore_index=True);a=pd.concat([b for _,b in Z],ignore_index=True);z.to_csv(OUT/'bar_fast.csv',index=False,encoding='utf-8-sig',float_format='%.4f');g=a.groupby(['樣本','做法'],sort=False)[['年化','回撤','每年籃數']].mean();R=[]
        for lab,S in (('挑選',OLD),('台股',['台股90','台股old','台股new']),('驗證一',VAL[:7]),('驗證二',VAL[7:]),('全部',S20)):
            x=z[z.樣本.isin(S)]
            for k in AIM:v,d=x[k],x[k+'日'];h=g.loc[S].xs(k,level='做法').mean();R.append(dict(組=lab,做法=k,籃=len(v),勝率=(v>0).mean()*100,平均=v.mean()*100,最差=v.min()*100,日中位=d.median(),日均=d.mean(),內120=(d<=121).mean()*100,內240=(d<=241).mean()*100,年化=h.年化,回撤=h.回撤,每年籃數=h.每年籃數))
        t=pd.DataFrame(R);t.to_csv(OUT/'bar_fast_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f');b=t.set_index(['組','做法'])
        for k in list(AIM)[1:]:print(k,'通過',all(b.勝率[l][k]>=w for l,w in (('挑選',90),('台股',90),('驗證一',90),('驗證二',85))) and all(b.平均[l][k]>=10 for l in ('挑選','台股','驗證一','驗證二')) and all(b.日中位[l][k]<=b.日中位[l]['現行 30→15%']*2/3 and b.年化[l][k]>=b.年化[l]['現行 30→15%']-1 for l in ('挑選','台股')))
        for lab in t.組.unique():print('\n'+lab);print(t[t.組==lab].drop(columns='組').round(1).to_string(index=False))
