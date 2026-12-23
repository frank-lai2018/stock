"""用交易所每日股價重建 1992 年起的台股面板，含已下市公司，檢查沒看過的 1993–1999 年。

資料來自 book_delisted.py 的下載。每日漲跌對參考價計算，因此以 收盤 ÷（收盤 − 漲跌）連乘還原除權息與減資。
用法：python book_history.py build old|new | check | run
"""
import json,sys,time
from book_lib import *
LISTED,GONE=cache/'listed',cache/'delisted'
def read(f):
    """一檔股票的還原開高低收、原始收盤與成交金額，以日期為索引。"""
    x=json.loads(f.read_text(encoding='utf-8'))
    if not x:return None
    d=pd.DataFrame(x);d=d[(d.close>0)&(d.open>0)&(d['max']>0)&(d['min']>0)&(d.Trading_Volume>0)].drop_duplicates('date').set_index('date').sort_index()
    if len(d)<60:return None
    r=(d.close/(d.close-d.spread)-1).to_numpy(float);lim=np.where(d.index.to_numpy(str)>='2015-06-01',.11,.08);r=np.where(np.isfinite(r)&(np.abs(r)<=lim),r,0.);r[0]=0;k=np.cumprod(1+r)*d.close.iloc[0]/d.close.to_numpy(float)   # 除權息日的漲跌為 0，視為當天沒有變動
    return pd.DataFrame(dict(o=d.open*k,h=d['max']*k,l=d['min']*k,c=d.close*k,raw=d.close,v=d.Trading_money),index=d.index)
def panel(files,days,tag,gone=()):
    """整理成 Panel 格式。gone 為 {代號: 下市日}。"""
    n=len(days);P={k:[] for k in ('o','h','l','c','raw','v')};codes=[]
    for f in files:
        x=read(f)
        if x is None:continue
        j=np.searchsorted(days,x.index.to_numpy(str));w=(j<n);w&=days[np.minimum(j,n-1)]==x.index.to_numpy(str)
        if w.sum()<60:continue
        for k in P:a=np.full(n,np.nan if k!='v' else 0,'float32');a[j[w]]=x[k].to_numpy()[w];P[k].append(a)
        codes.append(f.stem)
    o,h,l,c,R,V=(np.array(P[k]) for k in ('o','h','l','c','raw','v'));live=np.isfinite(c);last=pd.DataFrame(c.T).ffill().to_numpy('float32').T;prev=np.full_like(last,np.nan);prev[:,1:]=last[:,:-1];jump=(np.nan_to_num(np.abs(c/prev-1))>.105).astype('float32');amt=pd.DataFrame(V.T).rolling(20,min_periods=15).mean().to_numpy('float32').T;gap=o/prev-1;limit=np.where(days>='2015-06-01',.095,.065)
    ok=(roll(live.astype('float32'),250,'sum')>=245)&(amt>=2e7)&(R>=10)&(roll(jump,60,'max')<1);can=live&~((h==l)&(gap>=limit[None]))&(np.abs(gap)<.5);end=np.full(len(codes),n,int)
    for i,s in enumerate(codes):
        if s in gone:end[i]=int(live[i].nonzero()[0][-1])   # 下市公司的最後成交日
    np.savez(cache/f'book_{tag}.npz',o=o,h=h,l=l,c=c,last=last,ok=ok,can=can,amount=amt,value=V,dates=days,codes=np.array(codes),end=end);print(tag,'股票',len(codes),'其中已下市',int((end<n).sum()),'交易日',n,days[0],days[-1]);y=pd.Series(days).str[:4];print('年底合格檔數',{k:int(ok[:,v].sum()) for k,v in y.groupby(y).apply(lambda q:q.index[-1]).items()})
def calendar(lo,hi,box=LISTED,k=60):
    """交易日曆：最早掛牌的 k 檔中，當天至少三成有成交。"""
    a=[]
    for f in sorted(box.glob('[1-9]*.json'))[:k]:a.append(pd.Series(1,index=sorted({q['date'] for q in json.loads(f.read_text(encoding='utf-8')) if q['close']>0})))
    s=pd.concat(a,axis=1).sum(axis=1);s=s[s>=.3*s.rolling(250,min_periods=1).max()];return s[(s.index>=lo)&(s.index<=hi)].index.to_numpy(str)
if __name__=='__main__':
    table();t0=time.time()
    if sys.argv[1]=='check':
        # 還原後的報酬和資料庫比對
        from goal_snapshot import pull
        for f in sorted(GONE.glob('_check_*.json')):
            s=f.stem[7:];x=read(f);q=pull(f"select trade_date::text d,close::float8*adj_factor::float8 a from price_daily where stock_id='{s}' and close>0 and trade_date between '2011-01-01' and '2026-12-22' order by 1").set_index('d').a;j=pd.concat([x.c.pct_change(),q.pct_change()],axis=1,keys=['a','b']).dropna();print(s,'共同日',len(j),'報酬差 0.1 點內',round(((j.a-j.b).abs()<.001).mean()*100,2),'%')
