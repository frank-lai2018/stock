"""第四十二階段：大盤條件對 S1 帳戶有沒有幫助。規則見 goal80/protocol.md 的亥之四十二。

用法：python book_gate.py run 樣本 | show　樣本為 book_now 的十個與 book_abroad2 的七個
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
GATE=sys.argv[1:];sys.argv=['book_own.py','_']
from book_own import *
from book_mix import together,quality
RULES={'甲 不看大盤':(999,None),'乙 現行 20':(20,10),'丙 24':(24,10),'丁 30':(30,10),'戊 只等待':(999,10)}
if __name__=='__main__':
    table();t0=time.time()
    if GATE[0]=='run':
        nm=GATE[1]
        if nm in NEW7:p=Panel(f'y{NEW7.index(nm)}');first=int(np.argmax(np.isfinite(p.index)));v=pd.Series(p.index).ffill().to_numpy(float);d,v=p.dates[first:].astype(str),v[first:];lo=p.dates[min(first+250,p.n-1)];hi='2099'
        else:p,d,v=sample_(nm);lo,hi={'台股old':('2000-12','2011'),'台股new':('2010-12','2099'),'台股90':('1993','2001'),'美股':('1984-12','2099')}.get(nm,('1990','2099'))
        p.allow=np.ones(p.n,bool);st=months(d,v);st.index=st.index.str[:7];C={t:x for t,x in calm_at(p,month_ends(p),60).items() if lo<=p.dates[t]<hi};end=int(np.flatnonzero(p.dates<'2001')[-1]) if nm=='台股90' else p.n-1;S=[t for t in sorted(C) if t<end][:12:3];rows=[]
        for lab,(top,wait) in RULES.items():
            use={}
            for t,x in C.items():s=st.loc[p.dates[t][:7]];use[t]=x if s.run<top and (wait is None or s.gap15>=wait) else []
            for t in S:nav,T,O,u,_=together(p,use,t,end);y=(pd.Timestamp(p.dates[end])-pd.Timestamp(p.dates[t])).days/365.25;r,q=quality(nav,y);rows.append(dict(樣本=nm,條件=lab,起始=p.dates[t][:7],年化=r,最大回撤=q,投入=u.mean()*100,交易數=len(T),勝率=(T.r>0).mean()*100 if len(T) else np.nan,可買月份=sum(bool(len(x)) for k,x in use.items() if k>=t)/sum(k>=t for k in use)*100))
        pd.DataFrame(rows).to_pickle(cache/f'book_gate_{(ALL+NEW7).index(nm)}.pkl');x=pd.DataFrame(rows).groupby('條件',sort=False)[['年化','最大回撤']].mean().round(1);print(nm,len(S),'個起始月',x.to_dict('index')['乙 現行 20'],round(time.time()-t0),'秒')
    if GATE[0]=='show':
        t=pd.concat([pd.read_pickle(cache/f'book_gate_{k}.pkl') for k in range(17)],ignore_index=True);t.to_csv(OUT/'gate.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=t.groupby(['樣本','條件'],sort=False)[['年化','最大回撤','投入','交易數','勝率','可買月份']].mean();g['比']=g.年化/g.最大回撤.abs();N=list(RULES);A=ALL+NEW7;f=lambda c:g[c].unstack()[N].reindex(A)
        for c in ('年化','最大回撤','比'):x=f(c);print('\n'+c);print(x.round(2 if c=='比' else 1).to_string());print('平均',x.mean().round(2).to_dict())
        print('\n其他平均');print(pd.DataFrame({c:f(c).mean() for c in ('投入','可買月份','交易數','勝率')}).round(1).T.to_string());b='乙 現行 20';a,q,r=f('年化'),f('最大回撤'),f('比')
        for n in N:
            if n!=b:print(n,'年化差',round((a[n]-a[b]).mean(),2),'回撤差',round((q[n]-q[b]).mean(),2),'比不低於現行的樣本',int((r[n]>=r[b]-1e-9).sum()),'年化較高',int((a[n]>a[b]).sum()),'回撤較小',int((q[n]>q[b]).sum()),'通過',bool((a[n]-a[b]).mean()>=.5 and (q[n]-q[b]).mean()>=-1 and (r[n]>=r[b]-1e-9).sum()>=11))
