"""第七十二階段：整籃賣的時候，十種選股方法的比較。規則見 goal80/protocol.md 的亥之七十二。

用法：python book_pick.py run 樣本 | show　樣本為十七個舊樣本，或 中國、日本隨機、香港隨機
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
PI=sys.argv[1:];sys.argv=['book_lots.py','_']
from book_lots import *
from book_abroad3 import NEW3
SIX=ALL+NEW7;ALL20=SIX+list(NEW3);WAY={'甲':'低波動＋近高點，現行 S1','乙':'一年漲最多＋近高點','丙':'半年漲最多＋近高點','丁':'強勢股回檔 5% 至 20%','戊':'窄幅盤整後接近突破','己':'跌深後站回均線','庚':'成交額最大','辛':'只看低波動','壬':'只看離高點近','癸':'高波動＋近高點'};T_=lambda v:f'{(np.asarray(v,float)>0).mean()*100:.1f}/{np.mean(v)*100:+.1f}' if len(v) else '—'
def setup_any(nm):
    """回傳 面板、可以買的月底、所有月底、帳戶最後一天。"""
    if nm in SIX:p,we,A,good,last=setup(nm);return p,sorted(good),sorted(A),last
    p=Panel(f'z{list(NEW3).index(nm)}b');p.allow=np.ones(p.n,bool);f=int(np.argmax(np.isfinite(p.index)));v=pd.Series(p.index).ffill().to_numpy(float);st=months(p.dates[f:].astype(str),v[f:]);st.index=st.index.str[:7];A=[]
    for t in month_ends(p):
        m=p.dates[t][:7]
        if t>=f+250 and t+1<p.n and m in st.index and st.index.get_loc(m)>=19 and (p.ok[:,t]&p.can[:,t+1]).sum()>=20:A.append((int(t),bool(st.run.loc[m]<20 and st.gap15.loc[m]>=10)))
    return p,[t for t,g in A if g],[t for t,_ in A],p.n-1
def choose(p,t,E20,E60):
    """月底 t 每一種選法的名單。只用當天以前的資料。"""
    i=np.flatnonzero(p.ok[:,t]&p.can[:,t+1]);c=p.last[i][:,t-250:t+1].astype(float);x=c[:,-1];pc=lambda v:pd.Series(v).rank(pct=True).to_numpy();vol=np.nanstd(c[:,-60:]/c[:,-61:-1]-1,axis=1);high=x/np.nanmax(c[:,-250:],axis=1);y1=x/c[:,0]-1;y6=x/c[:,-126]-1;box=np.nanmin(c[:,-120:],axis=1)/np.nanmax(c[:,-120:],axis=1);h60=x/np.nanmax(c[:,-60:],axis=1);h120=x/np.nanmax(c[:,-120:],axis=1);top=lambda s,m=None:(lambda q:i[q[np.argsort(-s[q],kind='stable')[:20]]])(np.arange(len(i)) if m is None else np.flatnonzero(m));a,b=E20[i,t],E60[i,t]
    return {'甲':top(pc(-vol)+pc(high)),'乙':top(pc(y1)+pc(high)),'丙':top(pc(y6)+pc(high)),'丁':top(y1,(pc(y1)>=2/3)&(x>b)&(h60<=.95)&(h60>=.80)),'戊':top(pc(box)+pc(h120)),'己':top(-high,(x>a)&(x>b)),'庚':top(p.amount[i,t]),'辛':top(-vol),'壬':top(high),'癸':top(pc(vol)+pc(high))}
if __name__=='__main__':
    table();t0=time.time()
    if PI[0]=='run':
        nm=PI[1];p,good,ends,last=setup_any(nm);we=week_end(p.dates);E20,E60=ema(p.last,20),ema(p.last,60);K={k:{} for k in WAY};R=[]
        for t in good:
            if t<250 or t+3>=p.n:continue
            r=dict(樣本=nm,月份=p.dates[t][:7]);L=min(962,p.n-1-t);w=we[t+1:t+1+L]
            for k,c in choose(p,t,E20,E60).items():
                if len(c)<15:continue
                o,b=(np.asarray(v,float).mean(0) for v in p.paths(c,np.full(len(c),t),L)[2:]);K[k][t]=(b,o)
                if L==962:x,d,_=leave(b,o,w,G44,9.);r[k]=COST(x);r[k+'日']=d;r[k+'深']=b[:d].min()-1
            if L==962:R.append(r)
        acc=[];starts=[t for t in ends if t<last][:12:3]
        for k in WAY:
            for s in starts:
                nav=np.ones(last-s+1);cash=1.;free=s;n=0
                for e in sorted(K[k]):
                    if e<free or e+1>last:continue
                    b,o=K[k][e];m=min(len(b),last-e);x,d,h=leave(b[:m],o[:m],we[e+1:e+1+m],G44,9.);q=d-1 if h<3 else d;nav[e+1-s:e+1-s+q]=cash*(b[:q]*.999/1.001-.006)
                    if h==4:nav[e+1-s+q:]=nav[e-s+q];free=last+9;continue
                    cash*=x*.999/1.001-.006;n+=1;free=e+d;nav[free-s:]=cash
                y=(pd.Timestamp(p.dates[last])-pd.Timestamp(p.dates[s])).days/365.25;a,b=quality(nav,y);acc.append(dict(樣本=nm,做法=k,起始=p.dates[s][:7],年化=a,回撤=b,籃數=n))
        pd.to_pickle((pd.DataFrame(R),pd.DataFrame(acc)),cache/f'book_pick_{ALL20.index(nm)}.pkl');print(nm,len(R),round(time.time()-t0),'秒')
    if PI[0]=='show':
        Z=[pd.read_pickle(cache/f'book_pick_{k}.pkl') for k in range(20)];z=pd.concat([a for a,_ in Z],ignore_index=True);a=pd.concat([b for _,b in Z],ignore_index=True);z.to_csv(OUT/'pick.csv',index=False,encoding='utf-8-sig',float_format='%.4f');a.to_csv(OUT/'pick_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=a.groupby(['樣本','做法'],sort=False)[['年化','回撤']].mean();rows=[];TW=['台股90','台股old','台股new']
        for lab,S in (('挑選',ALL),('驗證一',NEW7),('驗證二',list(NEW3)),('全部',ALL20),('台股',TW)):
            x=z[z.樣本.isin(S)];b=None
            for k in WAY:
                v=x[k].dropna();q=g.loc[S].xs(k,level='做法').mean();r=dict(組=lab,做法=k,名稱=WAY[k],籃=len(v),獲利=(v>0).mean()*100,平均=v.mean()*100,最差=v.min()*100,日=x[k+'日'].mean(),深中位=x[k+'深'].median()*100,年化=q.年化,回撤=q.回撤);b=b or r
                r['通過']=k!='甲' and r['獲利']>=b['獲利']-(.5 if lab=='挑選' else 1) and r['回撤']>=b['回撤']-3 and (r['平均']>=b['平均'] and r['年化']>=b['年化']+.5 if lab=='挑選' else r['年化']>=b['年化']);rows.append(r)
        t=pd.DataFrame(rows);t.to_csv(OUT/'pick_summary.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
        for lab in ('挑選','驗證一','驗證二','全部','台股'):print(lab);print(t[t.組==lab].drop(columns='組').round(1).to_string(index=False))
        s=t[(t.組=='挑選')&t.通過].sort_values('年化');print('挑選通過',s.做法.tolist());
        if len(s):c=s.做法.iloc[-1];print('選中',c,WAY[c],'驗證',t[(t.做法==c)&t.組.isin(['驗證一','驗證二'])].通過.tolist())
        h=g.loc[TW].apply(lambda q:f'{q.年化:.1f}/{q.回撤:.1f}',axis=1).unstack(0)[TW];print(h.to_string())
