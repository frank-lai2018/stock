"""第三十二階段：大盤條件改看多數股票的方向。規則見 goal80/protocol.md 的亥之三十二。

用法：python book_breadth.py state 樣本 | pick　樣本同 book_now.py
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
WIDE_=sys.argv[1:];sys.argv=['book_now.py','_']
from book_now import *
from book_abroad import MARKET
LEAST={'台股old':2e7,'台股new':2e7,'台股90':2e7,'美股':5e6,**{k:v[1] for k,v in MARKET.items()}}
def typical(p,least):
    """每個月底：站在自己 20 個月 EMA 之上的股票比例、20 個月報酬中位數、等權月報酬。只看成交額達標而且近 20 日有交易的股票。"""
    me=month_ends(p);C=p.last[:,me].astype(float);alive=np.stack([np.isfinite(p.c[:,max(0,t-19):t+1]).any(1) for t in me],1);use=alive&(p.amount[:,me]>=least);E=pd.DataFrame(C.T).ewm(span=20,adjust=False,min_periods=20,ignore_na=False).mean().to_numpy(copy=True).T
    first=np.where(np.isfinite(C).any(1),np.isfinite(C).argmax(1),10**6);E[np.arange(C.shape[1])[None]-first[:,None]<19]=np.nan   # 每檔至少 20 個月資料
    ok=use&np.isfinite(E);n=ok.sum(0);above=np.where(n>=20,((C>E)&ok).sum(0)/np.maximum(n,1),np.nan);old=np.full_like(C,np.nan);old[:,20:]=C[:,:-20];r=np.where(use&np.isfinite(old),C/old-1,np.nan);k=np.isfinite(r).sum(0);med=np.where(k>=20,np.nanmedian(np.where(np.isfinite(r),r,np.nan),axis=0),np.nan)
    m=np.full(C.shape[1],np.nan)
    for j in range(1,C.shape[1]):
        q=use[:,j-1]&np.isfinite(C[:,j])&np.isfinite(C[:,j-1])
        if q.sum()>=20:m[j]=np.mean(C[q,j]/C[q,j-1]-1)
    return pd.DataFrame(dict(breadth=above,med20=med,ew=m,count=n),index=[p.dates[t][:7] for t in me])
def runs(c,least=15):
    """月線序列的連續月數與距離上次長走勢（least 個月以上）結束的月數。"""
    e=c.ewm(span=20,adjust=False,min_periods=20).mean();run=0;gap=999;R=[]
    for a,b in zip(c,e):
        if np.isfinite(b) and a>b:run+=1;gap=min(gap+1,999)
        else:gap=0 if run>=least else min(gap+1,999);run=0
        R.append((run if np.isfinite(b) else np.nan,gap))
    return pd.DataFrame(R,columns=['run','gap'],index=c.index)
if __name__=='__main__':
    table();t0=time.time()
    if WIDE_[0]=='state':nm=WIDE_[1];p,d,v=sample_(nm);x=typical(p,LEAST[nm]);x.to_pickle(cache/f'book_breadth_{ALL.index(nm)}.pkl');print(nm,len(x),x.index[0],x.index[-1],'廣度中位',round(x.breadth.median(),2),'平均檔數',round(x['count'].mean()),round(time.time()-t0),'秒');sys.exit()
    if WIDE_[0]=='pick':
        S={nm:pd.read_pickle(cache/f'book_breadth_{k}.pkl') for k,nm in enumerate(ALL)};tw=pd.concat([S['台股90'][lambda x:x.index<'2001'],S['台股old'][lambda x:(x.index>='2001')&(x.index<'2011')],S['台股new'][lambda x:x.index>='2011']]).ew;out=[]
        for k,nm in enumerate(ALL):
            z=pd.read_pickle(cache/f'book_now_{k}.pkl');x=S[nm].copy();ew=tw if nm[:2]=='台股' else x.ew;c=(1+ew.fillna(0)).cumprod();c=c[ew.notna().cummax()];q=runs(c).rename(columns={'run':'erun','gap':'egap'});x=x.join(q);d,v=sample_(nm)[1:] if nm in ('台股90','美股') else (None,None)
            if d is None:
                if nm[:2]=='台股':w=pd.read_csv(cache/'index_1997.csv');d,v=w.trade_date.to_numpy(str),w.close.to_numpy(float)
                else:f=np.load(cache/f'book_x{ALL.index(nm)-4}.npz');d,v=f['dates'].astype(str),f['index'].astype(float)
            if nm=='台股old':w=pd.read_csv(cache/'index_1990.csv');d,v=np.r_[w.trade_date[w.trade_date<'1997-07-02'].to_numpy(str),d],np.r_[w.close[w.trade_date<'1997-07-02'].to_numpy(float),v]
            s=pd.Series(v,index=d);i=s.groupby(s.index.str[:7]).last();y=pd.DataFrame(dict(i20=i/i.shift(20)-1));y['iup']=(i>i.ewm(span=20,adjust=False,min_periods=20).mean());z=z.join(x,on='m').join(y,on='m',rsuffix='_');out.append(z)
        z=pd.concat(out,ignore_index=True);z['w']=z.r>0;base=(z.run<20)&(z.gap>=10)&~((z.ago<10)&(z.prev>=15));eok=~(z.erun>=20)&~(z.egap<10)
        K={'現行':base,'甲 廣度背離':base&~(z.iup.astype(bool)&(z.breadth<.5)),'乙 等權指數取代':eok,'丙 兩者都允許':base&eok,'丁 報酬背離':base&~((z.i20>0)&(z.med20<0))};f=lambda q:f'{q.w.mean()*100:.1f}/{q.r.mean()*100:+.1f}';rows=[];B=z[base].groupby('樣本').w.mean()*100;N=len(z[base].drop_duplicates(['樣本','date']))
        for nm,g in K.items():x=z[g];q=x.groupby('樣本').w.mean()*100;rows.append(dict(條件=nm,合計=f(x),筆數=len(x),保留月份=round(len(x.drop_duplicates(['樣本','date']))/N*100),**{s:f(x[x.樣本==s]) if (x.樣本==s).any() else '—' for s in ALL},不低於現行一點=int(((q-B)>=-1).sum()),_w=x.w.mean()*100,_t=q.get('台股90',np.nan)))
        t=pd.DataFrame(rows);t['通過']=(t._w>=t._w[0]+1)&(t._t>=t._t[0]+5)&(t.不低於現行一點>=7)&(t.保留月份>=60);t.to_csv(OUT/'breadth_pick.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.drop(columns=['_w','_t']).T.to_string());z.to_pickle(cache/'book_breadth_all.pkl')
        for nm,g in list(K.items())[1:]:x=z[base&~g];print(nm,'擋下的月份',len(x.drop_duplicates(['樣本','date'])),f(x) if len(x) else '—',{s:f'{f(v)}({v.date.nunique()})' for s,v in x.groupby('樣本',sort=False)})
