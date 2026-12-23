"""B80 的使用細節：每月買幾檔、換日子買、每檔資金怎麼分。

用法：python book_robust.py rank | offset 0 3 5（可分開平行執行）| offshow
"""
import sys,time
from book_far import *
def calm_at(p,T,k=10):
    """指定交易日的 H2 選股排名。"""
    r=np.full_like(p.last,np.nan);r[:,1:]=p.last[:,1:]/p.last[:,:-1]-1;out={}
    for t in T:
        if t<249 or t+1>=p.n:continue
        i=np.flatnonzero(p.ok[:,t]&p.can[:,t+1])
        if len(i)<20:continue
        s=pd.Series(-np.nanstd(r[i][:,t-59:t+1],axis=1)).rank(pct=True).to_numpy()+pd.Series(p.last[i,t]/np.nanmax(p.last[i][:,t-249:t+1],axis=1)).rank(pct=True).to_numpy();out[int(t)]=i[np.argsort(-s,kind='stable')[:k]]
    return out
def panels():
    from book_us import crash
    w=pd.read_csv(cache/'index_1997.csv');tw=pd.Series(can_buy(w.trade_date.to_numpy(str),w.close),index=w.trade_date.to_numpy(str))
    for tag,lo,hi in (('old','2001','2011'),('new','2011','2099'),('us','1985','2099')):
        p=Panel(tag);p.allow=~crash(p.index) if tag=='us' else crash_levels(p)>0;p.buy=can_buy(p.dates,p.index) if tag=='us' else tw.reindex(p.dates).fillna(True).to_numpy(bool);p.lo,p.hi=lo,hi;p.name='美股' if tag=='us' else '台股';yield p
def b80(p,i,t):
    """B80 週收盤停損版的結果。大盤條件由呼叫端處理。"""
    i,t=np.asarray(i),np.asarray(t);va=np.lib.stride_tricks.sliding_window_view(np.r_[p.allow,np.ones(480,bool)],480);vw=np.lib.stride_tricks.sliding_window_view(np.r_[week_end(p.dates),np.zeros(480,bool)],480);out=[plan_stop(p.paths(i[k:k+3000],t[k:k+3000],480),va[t[k:k+3000]+1],vw[t[k:k+3000]+1],.15,2,.30,GOALS['20%'],'week') for k in range(0,len(i),3000)];return pd.DataFrame(dict(zip(('r','days','units'),(np.concatenate(v) for v in zip(*out)))))
def label(p,t):
    d=p.dates[t];return np.select([d<'1995',d<'2003',d<'2010',d<'2017'],['美 85–94','美 95–02','美 03–09','美 10–16'],'美 17–24') if p.name=='美股' else np.where(d>='2023','2023–24',era(d))
def month_ends(p):m=pd.Series(p.dates).str[:7];return np.flatnonzero(m.ne(m.shift(-1)))
def table_of(z,by):
    E=['2001–10','2011–15','2016–19','2020 起','2023–24','美 85–94','美 95–02','美 03–09','美 10–16','美 17–24'];g=z.groupby([by,'e']).r;a=(g.agg(lambda v:(v>0).mean())*100).unstack()[E];b=(g.mean()*100).unstack()[E];t=pd.DataFrame({e:[f'{x:.0f}/{y:+.1f}' for x,y in zip(a[e],b[e])] for e in E},index=a.index)
    for m in ('台股','美股'):v=z[z.市場==m].groupby(by).r;t[m+'合計']=[f'{x:.1f}/{y:+.1f}' for x,y in zip(v.agg(lambda q:(q>0).mean())*100,v.mean()*100)]
    return t
if __name__=='__main__':
    table();t0=time.time();rows=[]
    if sys.argv[1]=='rank':
        for p in panels():
            R=calm_at(p,month_ends(p),50);T=[t for t in R if p.lo<=p.dates[t]<p.hi and t+481<p.n and p.buy[t]];i=np.concatenate([R[t] for t in T]);t=np.repeat(T,[len(R[k]) for k in T]);n=np.concatenate([np.arange(len(R[k])) for k in T]);g=p.entry(i,t,480);x=b80(p,i[g],t[g]);x['e']=label(p,t[g]);x['市場']=p.name;x['名次']=pd.cut(n[g],[-1,4,9,19,29,49],labels=['1–5','6–10','11–20','21–30','31–50']).astype(str);rows.append(x)
        z=pd.concat(rows,ignore_index=True);t=table_of(z,'名次').reindex(['1–5','6–10','11–20','21–30','31–50']);print(t.to_string());t.to_csv(OUT/'b80_rank_groups.csv',encoding='utf-8-sig')
    if sys.argv[1]=='offset':
        for p in panels():
            for k in [int(v) for v in sys.argv[2:]]:
                T=[t+k for t in month_ends(p) if t+k+481<p.n and p.lo<=p.dates[t]<p.hi and p.buy[t+k]];R=calm_at(p,T,10);i=np.concatenate(list(R.values()));t=np.repeat(list(R),[len(v) for v in R.values()]);g=p.entry(i,t,480);x=b80(p,i[g],t[g]);x['e']=label(p,t[g]);x['市場']=p.name;x['延後']=k;rows.append(x)
        for k,x in pd.concat(rows,ignore_index=True).groupby('延後'):x.to_pickle(cache/f'b80_offset_{k}.pkl')
    if sys.argv[1]=='offshow':z=pd.concat([pd.read_pickle(f) for f in cache.glob('b80_offset_*.pkl')],ignore_index=True);t=table_of(z,'延後').sort_index();print(t.to_string());t.to_csv(OUT/'b80_offset.csv',encoding='utf-8-sig')
    print(round(time.time()-t0),'秒')
