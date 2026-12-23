"""第三十一階段：E1 要不要也看大盤條件。規則見 goal80/protocol.md 的亥之三十一。

用法：python book_e1_when.py run
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
WHEN=sys.argv[1:];sys.argv=['book_now.py','_']
from book_now import *
from goal_e1_world import MARKETS,closes
from goal_steps import play as one_step,CURVES,LIMIT
def series_():
    """八個海外指數與加權指數，加權指數 1990 至 2004 年為官方日曆。"""
    a=pd.read_csv(cache/'index_1990.csv').set_index('trade_date').close;b=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;return {**{nm:closes(k) for k,nm in MARKETS.items()},'台股':pd.concat([a,b[b.index>a.index[-1]]])}
def flags(s):
    """大跌未確認的日子，以前一日收盤判斷。第一年的高點由第一天算起。"""
    v=s.to_numpy(float);dd=(1-s/s.rolling(250,min_periods=1).max()).to_numpy();ma=s.rolling(60).mean().to_numpy();no=np.zeros(len(v)+1,bool);on=ok=False
    for k in range(len(v)):
        if not on and dd[k]>=.25:on,ok=True,False
        elif on and dd[k]<=.05:on=False
        if on and not ok and v[k]>ma[k]:ok=True
        no[k+1]=on and not ok
    return no
def state(s):
    """每個月底能不能買，以及屬於哪一種狀態。"""
    m=months(s.index,s.to_numpy());m=m[~m.index.duplicated()];late=pd.Series(np.select([m.run>=20,(m.ago<10)&(m.prev>=20),(m.ago<10)&(m.prev>=15)],['過頭','結束後，20 個月以上','結束後，15–19 個月'],'可以買'),index=m.index);late.iloc[:20]='可以買';return late
if __name__=='__main__':
    table();S=series_();o=[];rows=[]
    if WHEN[0]=='run':
        for nm,s in S.items():
            v=s.to_numpy(float);d=s.index.to_numpy(str);no=flags(s);st=state(s);at={x:k for k,x in enumerate(d)};lo=0 if nm=='台股' else 250
            for day,g in st.iloc[:-1].items():
                t=at[day]
                if t<lo or t+LIMIT>=len(v):continue
                q=v[t+1:t+LIMIT+1][None]/v[t];r,n,u,_=one_step(q,q,np.c_[1.,q[:,:-1]],q,CURVES['乙'],np.where(no[t+1:t+LIMIT+1],0.,.15));o.append(dict(市場=nm,date=day,組=g,r=r[0],d=n[0],low=q[0,:n[0]].min()-1))
        z=pd.DataFrame(o);z['w']=z.r>0;z.to_csv(OUT/'e1_when.csv',index=False,encoding='utf-8-sig',float_format='%.4f');f=lambda x:f'{x.w.mean()*100:.1f}/{x.r.mean()*100:+.1f}' if len(x) else '—';z['可']=z.組=='可以買'
        for nm,x in [*z.groupby('市場',sort=False),('海外合計',z[z.市場!='台股']),('全部',z)]:rows.append(dict(市場=nm,次數=len(x),可以買=f(x[x.可]),不可買=f(x[~x.可]),**{g:f(x[x.組==g]) for g in ('過頭','結束後，20 個月以上','結束後，15–19 個月')},可買比例=round(x.可.mean()*100),差=(x[x.可].w.mean()-x[~x.可].w.mean())*100,每筆差=(x[x.可].r.mean()-x[~x.可].r.mean())*100))
        t=pd.DataFrame(rows);t.to_csv(OUT/'e1_when_groups.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(1).to_string(index=False));b=t.iloc[:9];print('勝率較高的市場',int((b.差>0).sum()),'/ 9','合計差',round(t.差.iloc[-1],1),'每筆差',round(t.每筆差.iloc[-1],1))
