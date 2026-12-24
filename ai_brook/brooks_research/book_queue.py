"""第六十八階段：大盤走過頭之後要等多久，等到的價格是高還是低。規則見 goal80/protocol.md 的亥之六十八。

用法：python book_queue.py run
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
QU=sys.argv[1:];sys.argv=['book_wait.py','_']
from book_wait import *
from book_early import series8,signals
FULL=list(LOTS)[0];FIVE=1200
def one(s):
    """一個指數的所有事件。"""
    v=s.to_numpy(float);d=s.index.to_numpy(str);st=months(d,v);st.index=st.index.str[:7];st=st[~st.index.duplicated(keep='last')];mo=pd.Series(d).str[:7].to_numpy();me=np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]);h=heat(s).to_numpy();run=st.run.reindex(mo[me]).to_numpy(float);gap=st.gap15.reindex(mo[me]).to_numpy(float);age=np.array([st.index.get_loc(m) if m in st.index else -1 for m in mo[me]]);good=(run<20)&(gap>=10)&(age>=19);C=sorted({a for _,a,_,_ in signals(s) if a is not None});K={int(t):(v[t+1:t+963]/v[t],)*2 for t in me if t+3<len(v)};R=[]
    def exit_(t):
        if t+961>=len(v):return np.nan
        _,_,x,_,_=deal(*K[int(t)],FULL);return net(x)-1
    def play(t0,ok):
        """從 t0 起五年，一次一筆、全部資金。"""
        end=t0+FIVE;nav=np.ones(FIVE+1);cash=1.;free=t0
        for t in me:
            if t<free or t>=end or t not in ok:continue
            m=min(962,end-t);q=v[t+1:t+1+m]/v[t];n,c,x,_,r=deal(q,q,FULL);a=int(t-t0);nav[a+1:a+1+len(r)]=cash*net(r)
            if n==0:nav[a+1+len(r):]=nav[a+len(r)];return nav
            cash*=net(x);free=t+n;nav[free-t0:]=cash
        return nav
    G=set(me[good]);W=set(me[age>=19])
    for k in np.flatnonzero(run==20):
        t0=int(me[k]);nxt=next((j for j in range(k+1,len(me)) if good[j]),None);r=dict(月份=mo[t0],指數點=v[t0],過熱=h[t0],立刻買=exit_(t0))
        if nxt is not None:
            t1=int(me[nxt]);c=next((x for x in C if t0<x<=t1),None);r.update(可買月份=mo[t1],等幾月=nxt-k,價格比=v[t1]/v[t0]-1,最低=v[t0:t1+1].min()/v[t0]-1,最高=v[t0:t1+1].max()/v[t0]-1,等到再買=exit_(t1))
            if c is not None:r.update(C1月份=mo[c],C1等幾月=int(np.searchsorted(me,c))-k,C1價格比=v[c]/v[t0]-1,C1結果=exit_(c))
        if t0+FIVE<len(v):
            for lab,ok in (('照規則',G),('立刻買帳戶',W)):n=play(t0,ok);r[lab]=(n[-1]**(1/5)-1)*100;r[lab+'回撤']=(n/np.maximum.accumulate(n)-1).min()*100
        R.append(r)
    return pd.DataFrame(R)
if __name__=='__main__':
    table();L=[]
    for g,S in (('新 21 個',{k:v[0] for k,v in series8().items()}),('舊 15 個',indexes())):
        for nm,s in S.items():
            if s is not None and len(s)>=2500:x=one(s[~s.index.duplicated()].sort_index());L.append(x.assign(資料=g,指數=nm))
    z=pd.concat([x for x in L if len(x)],ignore_index=True);z.to_csv(OUT/'queue.csv',index=False,encoding='utf-8-sig',float_format='%.4f');rows=[];f=lambda v:f'{v.median()*100:+.0f}%（{v.quantile(.25)*100:+.0f}～{v.quantile(.75)*100:+.0f}）'
    for lab,x in (*z.groupby('資料',sort=False),('合計',z),('過熱 45% 以上',z[z.過熱>=.45]),('台股',z[z.指數=='台股'])):
        y=x[x.價格比.notna()];p=x[x.照規則.notna()] if '照規則' in x else x[:0];b=x[x.立刻買.notna()];a=x[x.等到再買.notna()];c=x[x.C1結果.notna()];rows.append(dict(組=lab,事件=len(x),等到=len(y),等幾月中位=y.等幾月.median(),等幾月四分位=f'{y.等幾月.quantile(.25):.0f}–{y.等幾月.quantile(.75):.0f}',較低比例=(y.價格比<0).mean()*100,價格=f(y.價格比),最低=f(y.最低),立刻買=T_(b.立刻買),立刻買筆=len(b),等到再買=T_(a.等到再買),等到筆=len(a),有C1=int(x.C1月份.notna().sum()),C1結果=T_(c.C1結果) if len(c) else '—',帳戶數=len(p),照規則=p.照規則.mean(),照規則回撤=p.照規則回撤.mean(),立刻=p.立刻買帳戶.mean(),立刻回撤=p.立刻買帳戶回撤.mean(),照規則較好=(p.照規則>p.立刻買帳戶).mean()*100))
    t=pd.DataFrame(rows).set_index('組');t.to_csv(OUT/'queue_summary.csv',encoding='utf-8-sig',float_format='%.2f');print(t.round(1).T.to_string());q=t.iloc[:2];print('(a) 等到較低價格',bool((q.較低比例>=60).all()),'(b) 等待划算',bool(((q.照規則>=q.立刻-1)&(q.照規則回撤>=q.立刻回撤+5)).all()));print(z[z.指數=='台股'].drop(columns=['資料','指數']).round(2).T.to_string())
