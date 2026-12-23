"""B80：平穩強勢股加上作者的八成做法。逐年、鄰近參數、保留樣本、壓力測試與大盤對照。

用法：python book_b80.py near | years | hold | y2000 | market
"""
import sys,time
from book_plan import *
RULE=dict(R=.15,K=2,S=.30,goal='20%',L=480)   # 跌 15% 加碼兩倍金額，跌 30% 全部停損，漲 20% 賣出，最長 480 日
WIDE=dict(R=.20,K=1,S=.60,goal='20%',L=960)   # 寬停損：跌 20% 加碼一倍，跌 60% 全部停損，漲 20% 賣出，最長 960 日
def picks(p,lo,hi,L=480,k=10):
    """每月最後交易日的 H2 選股前 k 檔，需有完整 L 日資料。"""
    from book_account import monthly_calm   # 只需要 250 日歷史，包含每個面板最早的月份
    r={t:v[:k] for t,v in monthly_calm(p).items()};d=pd.DataFrame(dict(i=np.concatenate(list(r.values())),t=np.repeat(list(r),[len(v) for v in r.values()])));d['date']=p.dates[d.t];return d[(d.date>=lo)&(d.date<hi)&(d.t+L+1<p.n)].reset_index(drop=True)
def apply(p,i,t,R=.15,K=2,S=.30,goal='20%',L=480,step=3000):
    i,t=np.asarray(i),np.asarray(t);can_add=getattr(p,'allow',None);can_add=crash_levels(p)>0 if can_add is None else can_add;allow=np.lib.stride_tricks.sliding_window_view(np.r_[can_add,np.ones(960,bool)],L);out=[]
    for k in range(0,len(i),step):w=slice(k,k+step);out.append(plan(p.paths(i[w],t[w],L),allow[t[w]+1],R,K,S,GOALS[goal]))
    return pd.DataFrame(dict(zip(('r','days','units'),(np.concatenate(v) for v in zip(*out)))))
def brief(x):
    l=x.r[x.r<=0];return dict(筆數=len(x),勝率=(x.r>0).mean()*100,每筆平均=x.r.mean()*100,虧損平均=l.mean()*100 if len(l) else np.nan,最差=x.r.min()*100,天數=x.days.mean(),加碼比例=(x.units>1).mean()*100,資金加權=(x.r*x.units).sum()/x.units.sum()*100)
def load(L=480,lo='2001',hi='2099'):
    """兩個面板合併的 H2 選股訊號與規則結果。"""
    out=[]
    for tag,a,b in (('old',max(lo,'2001'),min(hi,'2011')),('new',max(lo,'2011'),hi)):
        if a<b:p=Panel(tag);d=picks(p,a,b,L);out.append((p,d))
    return out
FILTERS=['收盤在均線上','均線向上','兩者都成立','不是空頭主導']
def market_state():
    """加權指數每週的四種方向條件，以該週最後一個交易日為索引。"""
    s=pd.read_csv(cache/'index_1997.csv');d=pd.to_datetime(s.trade_date);k=d.dt.isocalendar();w=s.assign(k=k.year*100+k.week).groupby('k').agg(d=('trade_date','last'),c=('close','last')).set_index('d').c;e=w.ewm(span=20,adjust=False,min_periods=20).mean();a=w>e;b=e>e.shift(5)
    return pd.DataFrame({FILTERS[0]:a,FILTERS[1]:b,FILTERS[2]:a&b,FILTERS[3]:~((w<e)&(w.shift()<e.shift())&(e<e.shift(5)))})
def state_at(f,dates):
    """每個交易日收盤時，最近一根已完成週線的狀態。週線在該週最後一個交易日完成。"""
    j=np.searchsorted(f.index.to_numpy(str),np.asarray(dates,dtype=str),'right')-1;return pd.DataFrame({k:np.where(j>=0,f[k].to_numpy()[np.maximum(j,0)],False) for k in f}).astype(bool)
if __name__=='__main__':
    table();what=sys.argv[1];t0=time.time()
    if what=='near':
        z=pd.read_csv(OUT/'book_plan.csv');z=z[(z.who=='訊號')&(z.entry=='H2選股')&(z.fail==0)];g=z.groupby(['L','R','K','S','goal']).agg(最低勝率=('win','min'),最低均值=('mean','min'),虧損=('loss','mean'),最差=('worst','min'),天數=('days','mean')).reset_index()
        for L in (480,960):
            q=g[(g.L==L)&g.S.isin([.2,.3,.4,.45,.6])].copy();q['格']=(q.最低勝率*100).round(0).astype(int).astype(str)+'/'+(q.最低均值*100).round(1).astype(str);q['達標']=(q.最低勝率>=.8)&(q.最低均值>=.1);print(f'\n最長 {L} 日，四個時期中最低的勝率／每筆平均');print(q.pivot(index=['S','R','K'],columns='goal',values='格')[list(GOALS)].to_string());print('達標組數',int(q.達標.sum()),'/',len(q))
    if what=='years':
        # 每月 10 檔的逐年結果，緊停損與寬停損各一張
        for nm,k in (('緊停損30%',RULE),('寬停損60%',WIDE)):
            a=pd.concat([pd.concat([d,apply(p,d.i,d.t,**k)],axis=1) for p,d in load(k['L'])],ignore_index=True);a['era']=np.where(a.date>='2023','2023–24',era(a.date.to_numpy(str)));t=pd.DataFrame([dict(年=y,**brief(x)) for y,x in a.groupby(a.date.str[:4])]);t.to_csv(OUT/f"b80_by_year_{nm[:3]}.csv",index=False,encoding='utf-8-sig',float_format='%.2f');print(nm);print(pd.DataFrame([dict(時期=y,**brief(x)) for y,x in a.groupby('era')]+[dict(時期='合計',**brief(a))]).round(1).to_string(index=False));print('逐年勝率',' '.join(f"{y[2:]}:{w:.0f}" for y,w in zip(t.年,t.勝率)));w=a[a.r>0];print('獲利交易落在 +9% 至 +50% 的比例',round(((w.r>=.09)&(w.r<=.5)).mean()*100,1),'｜全部交易',round(((a.r>=.09)&(a.r<=.5)).mean()*100,1))
    if what=='y2000':
        # 2000 年泡沫：股價從 2000-01-04 開始，最高收盤改用 100 至 250 日
        p=Panel('old');r=np.full_like(p.last,np.nan);r[:,1:]=p.last[:,1:]/p.last[:,:-1]-1;m=pd.Series(p.dates).str[:7];rows=[]
        for t in np.flatnonzero(m.ne(m.shift(-1)))[5:12]:
            w=slice(max(0,t-249),t+1);i=np.flatnonzero((np.isfinite(p.c[:,t-99:t+1]).sum(axis=1)>=95)&(p.amount[:,t]>=2e7)&(np.nanmax(np.abs(r[:,t-59:t+1]),axis=1)<=.105)&p.can[:,t+1]);s=pd.Series(-np.nanstd(r[i][:,t-59:t+1],axis=1)).rank(pct=True)+pd.Series(p.last[i,t]/np.nanmax(p.last[i][:,w],axis=1)).rank(pct=True);o=i[np.argsort(-s.to_numpy(),kind='stable')]
            for nm,q in (('H2 選股',o[:10]),('全部合格',o)):rows.append(apply(p,q,np.full(len(q),t),**RULE).assign(池=nm,月=p.dates[t]))
        q=pd.concat(rows);print('2000 年 6 至 12 月底進場');print(pd.DataFrame([dict(池=k,**brief(x)) for k,x in q.groupby('池')]).round(1).to_string(index=False));print(q[q.池=='H2 選股'].groupby('月').r.agg(勝率=lambda v:(v>0).mean()*100,均值=lambda v:v.mean()*100).round(0).T.to_string())
    if what=='market':
        # 同樣規則買大盤或 0050。大盤只有收盤價、不含息
        from goal_h2_etf import etf
        from goal_steps import dips
        s=pd.read_csv(cache/'index_1997.csv');v=s.close.to_numpy(float);q=etf('0050');rows=[]
        for nm,days,(o,h,l,c) in (('大盤指數',s.trade_date.to_numpy(str),(np.r_[np.nan,v[:-1]],v,v,v)),('0050 含息',q.d.to_numpy(str),tuple(q[k].to_numpy(float) for k in 'ohlc'))):
            m=pd.Series(days).str[:7];n=len(days);L=RULE['L'];al=dips(days)>0
            for t in np.flatnonzero(m.ne(m.shift(-1))):
                if t+L+1>=n or days[t]<'1997-07':continue
                e=c[t] if nm=='大盤指數' else o[t+1];w=slice(t+1,t+L+1);M=tuple(x[None,w].astype('float32')/e for x in (h,l,o,c));r,d,u=plan(M,al[None,w],RULE['R'],RULE['K'],RULE['S'],GOALS[RULE['goal']]);rows.append(dict(標的=nm,date=days[t],r=r[0],days=d[0],units=u[0]))
        z=pd.DataFrame(rows);z['era']=np.where(z.date<'2001','1997–2000',np.where(z.date>='2023','2023–24',era(z.date.to_numpy(str))));print(pd.DataFrame([dict(標的=a,時期=b,**brief(x)) for (a,b),x in z.groupby(['標的','era'])]).round(1).to_string(index=False));print(pd.DataFrame([dict(標的=a,**brief(x)) for a,x in z.groupby('標的')]).round(1).to_string(index=False))
    if what=='filter':
        f=market_state();rows=[];keep={}
        for tag,a,b in (('old','2000-06','2011'),('new','2011','2099')):
            p=Panel(tag);d=picks(p,a,b);q=state_at(f,p.dates)
            base=apply(p,d.i,d.t,**RULE);x=pd.concat([d,base],axis=1)
            for k in q:x[k]=q[k].to_numpy()[d.t]
            x['tag']=tag;x['kk']=np.arange(len(x));keep[tag]=(p,d,q);rows.append(x)
        z=pd.concat(rows,ignore_index=True);z['era']=np.where(z.date<'2001','2000 下半年',np.where(z.date>='2023','2023–24',era(z.date.to_numpy(str))));o=[]
        for k in ('不設條件',*FILTERS):
            for e,x in z.groupby('era'):y=x if k=='不設條件' else x[x[k]];o.append(dict(條件=k,時期=e,保留月份=y.date.nunique()/x.date.nunique()*100,**brief(y)) if len(y) else dict(條件=k,時期=e,保留月份=0))
        t=pd.DataFrame(o);print(t.pivot(index='條件',columns='時期',values=['勝率','每筆平均','保留月份']).reindex(['不設條件',*FILTERS]).round(1).to_string());t.to_csv(OUT/'b80_filter.csv',index=False,encoding='utf-8-sig',float_format='%.3f')
        y=z.assign(y=z.date.str[:4]);print('\n各年勝率／平均／月份數');print(pd.DataFrame({k:(y if k=='不設條件' else y[y[k]]).groupby('y').apply(lambda v:f"{(v.r>0).mean()*100:.0f}/{v.r.mean()*100:+.0f}/{v.date.nunique()}",include_groups=False) for k in ('不設條件',*FILTERS)}).fillna('—').to_string())
    if what=='width':
        # 停損寬度與第二份倍數，連同最差年份。2000 年下半年另外選股
        sets=[(.15,1,0,'遞減30→10',960),(.15,2,0,'遞減30→10',960),(.15,2,0,'20%',960),(.15,1,.30,'20%',480),(.15,2,.30,'20%',480),(.15,2,.45,'20%',960),(.15,2,.45,'遞減30→10',960),(.20,2,.60,'20%',960),(.20,2,.60,'遞減30→10',960),(.20,1,.60,'遞減30→10',960)];rows=[]
        P=load(960);old=P[0][0];r=np.full_like(old.last,np.nan);r[:,1:]=old.last[:,1:]/old.last[:,:-1]-1;m=pd.Series(old.dates).str[:7];q=[]
        for t in np.flatnonzero(m.ne(m.shift(-1)))[5:12]:
            w=slice(max(0,t-249),t+1);i=np.flatnonzero((np.isfinite(old.c[:,t-99:t+1]).sum(axis=1)>=95)&(old.amount[:,t]>=2e7)&(np.nanmax(np.abs(r[:,t-59:t+1]),axis=1)<=.105)&old.can[:,t+1]);s=pd.Series(-np.nanstd(r[i][:,t-59:t+1],axis=1)).rank(pct=True)+pd.Series(old.last[i,t]/np.nanmax(old.last[i][:,w],axis=1)).rank(pct=True);q+=[(j,t) for j in i[np.argsort(-s.to_numpy(),kind='stable')[:10]]]
        for R,K,S,g,L in sets:
            a=pd.concat([pd.concat([d,apply(p,d.i,d.t,R,K,S,g,L)],axis=1) for p,d in P],ignore_index=True);a['era']=era(a.date.to_numpy(str));b=apply(old,[x[0] for x in q],[x[1] for x in q],R,K,S,g,L);f=lambda x:f"{(x.r>0).mean()*100:.0f}/{x.r.mean()*100:+.1f}";c=brief(a);y=a.date.str[:4]
            rows.append(dict(做法=f"跌{R*100:.0f}%加{K}倍｜{'不停損' if not S else f'停損{S*100:.0f}%'}｜{g}｜{L}日",**{e:f(a[a.era==e]) for e in ERAS},合計=f(a),**{'2000下':f(b),'2007':f(a[y=='2007']),'2008':f(a[y=='2008'])},虧損平均=c['虧損平均'],最差=c['最差'],天數=c['天數'],資金加權=c['資金加權']))
        t=pd.DataFrame(rows);print(t.round(1).to_string(index=False));t.to_csv(OUT/'b80_width.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
