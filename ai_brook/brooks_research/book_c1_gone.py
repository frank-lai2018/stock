"""第十五階段：C1 補上已下市公司。用交易所訊號日公告的全市場淨值比，把當時所有公司一起排名。

用法：python book_c1_gone.py
"""
import json,sys
from goal_final import *
import goal_2000 as g0
from goal_exchange import fetch
from book_history import read,GONE
from book_delisted import names
SELL=((.2,'漲20%'),(.3,'漲30%'),(.5,'漲50%'),(1.,'漲一倍'));NAME_=members.set_index('stock_id').name.to_dict()
DAYS=['2012-01-10','2015-10-06','2020-04-29','2022-11-11','2025-05-14']
def number(v):
    try:return float(str(v).replace(',',''))
    except ValueError:return np.nan
def book_value(day):
    """當天全市場的股價淨值比，含之後下市的公司。"""
    a,b=fetch([(day,'value')]);out={}
    for tb in (a[0],(b[0].get('tables') or [b[0]])[0]):
        f=tb['fields'];k=f.index('股價淨值比')
        for r in tb['data']:out[str(r[0]).strip()]=number(r[k])
    return pd.Series(out)
def gone_paths(day,H):
    """訊號日仍在交易、後來下市的四位數股票：20 日均額、收盤價與進場後的相對價格路徑。買進規則同 fill，鎖漲停順延，最多等 5 日。"""
    t=int(np.searchsorted(dates,day));cal=np.asarray(dates);now=set(codes.tolist());rows=[]
    for s,(d,nm) in names().items():
        if d<=day or int(s) in now or not (GONE/f'{s}.json').exists():continue
        x=read(GONE/f'{s}.json')
        if x is None or day not in x.index:continue
        y=x.reindex(cal[max(0,t-249):t+1+H]);k=min(249,t);amt=x.v[:day].tail(20).mean()
        if y.c.iloc[:k+1].notna().sum()<min(245,k-4) or amt<2e7 or x.raw[day]<10:continue
        c=y.c.ffill().to_numpy();o,h,l=(y[q].to_numpy() for q in 'ohl');u=None
        for j in range(k+1,min(k+6,len(c))):
            if not np.isfinite(o[j]):continue
            gap=o[j]/c[j-1]-1;lim=.095 if cal[t+j-k]>='2015-06-01' else .065
            if not (h[j]==l[j] and gap>=lim) and abs(gap)<.5:u=j;break
        if u is None:continue
        e=o[u];w=slice(k+1,None);live=np.arange(k+1,len(c))>=u;f=lambda v:np.where(live&np.isfinite(v[w]),v[w]/e,np.where(live,c[w]/e,np.nan));rows.append(dict(stock_id=int(s),name=nm,gone=d,amount=amt,M=tuple(f(v) for v in (h,l,o,c))))
    return rows
def early():
    """2001 與 2002 年兩次。只依成交額排名，補上 2004 年以後才下市、當時為上市的公司。"""
    s=pd.read_csv(cache/'index_1997.csv').trade_date.tolist();a0=s.index('2000-01-04');cal=s[a0:a0+1480];codes0,A=g0.load(cal);c=pd.DataFrame(A['close'].T).ffill(limit=10).to_numpy().T;twse={r[2] for r in json.loads((GONE/'_twse.json').read_text(encoding='utf-8'))};out=[]
    for day in ('2001-01-09','2002-10-23'):
        t=cal.index(day);amt=np.nanmean(A['value'][:,max(0,t-19):t+1],axis=1);gap=A['open'][:,t+1]/c[:,t]-1;i=np.flatnonzero((amt>=2e7)&np.isfinite(A['open'][:,t+1])&~((A['high'][:,t+1]==A['low'][:,t+1])&(gap>=.065))&(np.abs(gap)<.5));e=A['open'][i,t+1][:,None];w=slice(t+1,t+CAP+1);C=pd.DataFrame(c[i][:,w]/e).ffill(axis=1).to_numpy();f=lambda k:np.where(np.isfinite(A[k][i][:,w]),A[k][i][:,w]/e,C);M=tuple(f(k) for k in ('high','low','open'))+(C,);G=[]
        for q,(d,nm) in names().items():
            if q not in twse or d<=day or not (GONE/f'{q}.json').exists():continue
            x=read(GONE/f'{q}.json')
            if x is None or day not in x.index or cal[t+1] not in x.index:continue
            am=x.v[:day].tail(20).mean();y=x.reindex(cal[t:t+CAP+1]);cc=y.c.ffill().to_numpy();g=y.o.iloc[1]/cc[0]-1
            if am<2e7 or x.raw[day]<10 or (y.h.iloc[1]==y.l.iloc[1] and g>=.065) or abs(g)>=.5:continue
            e1=y.o.iloc[1];G.append(dict(stock_id=int(q),name=nm,gone=d,amount=am,M=tuple(np.where(np.isfinite(y[k].to_numpy()[1:]),y[k].to_numpy()[1:]/e1,cc[1:]/e1) for k in ('h','l','o'))+(cc[1:]/e1,)))
        out.append((day,np.asarray(codes0)[i],amt[i],M,G))
    return out
if __name__=='__main__':
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',230);out=[];led=[]
    for day in DAYS:
        t=int(np.searchsorted(dates,day));H=min(CAP,n-1-t);x=factors(t);i=x.i.to_numpy();e,u=fill(i,t);x=x[u>0].reset_index(drop=True);M=matrix(x.i.to_numpy(),t,H);v=book_value(day);G=gone_paths(day,H);g=pd.DataFrame([{k:r[k] for k in ('stock_id','name','gone','amount')} for r in G]);g['pbr']=g.stock_id.astype(str).map(v);g['pbr']=g.pbr.where(g.pbr>0)
        same=x.stock_id.astype(str).map(v);both=same.notna()&x.pbr.notna();gap=(same-x.pbr)[both].abs()
        A=pd.concat([x[['stock_id','amount','pbr']].assign(gone=''),g],ignore_index=True);s=A.amount.rank(pct=True)+A.pbr.rank(pct=True,ascending=False).fillna(0);old=np.argsort(-(x.amount.rank(pct=True)+x.pbr.rank(pct=True,ascending=False).fillna(0)).to_numpy(),kind='stable')[:20];new=np.argsort(-s.to_numpy(),kind='stable')[:20];N=len(x);full=tuple(np.vstack([M[k]]+[r['M'][k][None] for r in G]) for k in range(4))
        for a,lab in SELL:
            R,j=apply(full,'limit',a)
            for nm,k in (('20檔，原本',old),('20檔，含下市',new),('全部，原本',np.arange(N)),('全部，含下市',np.arange(len(A)))):r=R[k];out.append(dict(訊號日=day,賣出=lab,組合=nm,檔數=len(r),勝率=(r>0).mean()*100,均值=r.mean()*100,虧損平均=r[r<=0].mean()*100 if (r<=0).any() else np.nan,最差=r.min()*100,天數=(j[k]+1).mean()))
            if a==.3:
                for k in new:led.append(dict(signal=day,stock_id=A.stock_id[k],name=A.name[k] if isinstance(A.name[k],str) else '',delisted=A.gone[k],net_pct=R[k]*100,sessions=j[k]+1,is_new=k not in old))
        print(day,'存活',N,'下市',len(G),'有淨值比',int(g.pbr.notna().sum()),'｜淨值比與資料庫差 0.02 內',round((gap<=.021).mean()*100,1),'%','｜新選入的下市公司',[(A.name[k],A.gone[k],round(float(apply(tuple(m[k:k+1] for m in full),'limit',.3)[0][0])*100,1)) for k in new if k>=N])
    for day,cd,am,M,G in early():
        N=len(cd);full=tuple(np.vstack([M[k]]+[r['M'][k][None] for r in G]) for k in range(4));aa=np.r_[am,[r['amount'] for r in G]];old=np.argsort(-am)[:20];new=np.argsort(-aa)[:20];nm=[NAME_.get(int(v),'') for v in cd]+[r['name'] for r in G];gd=['']*N+[r['gone'] for r in G];sid=list(cd)+[r['stock_id'] for r in G]
        for a,lab in SELL:
            R,j=apply(full,'limit',a)
            for q,k in (('20檔，原本',old),('20檔，含下市',new),('全部，原本',np.arange(N)),('全部，含下市',np.arange(len(aa)))):r=R[k];out.append(dict(訊號日=day,賣出=lab,組合=q,檔數=len(r),勝率=(r>0).mean()*100,均值=r.mean()*100,虧損平均=r[r<=0].mean()*100 if (r<=0).any() else np.nan,最差=r.min()*100,天數=(j[k]+1).mean()))
            if a==.3:led+=[dict(signal=day,stock_id=int(sid[k]),name=nm[k],delisted=gd[k],net_pct=R[k]*100,sessions=j[k]+1,is_new=k not in old) for k in new]
        print(day,'存活',N,'下市',len(G),'｜新選入的下市公司',[(nm[k],gd[k],round(float(apply(tuple(m[k:k+1] for m in full),'limit',.3)[0][0])*100,1)) for k in new if k>=N])
    z=pd.DataFrame(out);z.to_csv(OUT/'c1_gone.csv',index=False,encoding='utf-8-sig',float_format='%.2f');pd.DataFrame(led).to_csv(OUT/'c1_gone_trades.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
    for lab in [v for _,v in SELL]:
        w=z[z.賣出==lab];print('\n'+lab);print(w.assign(格=[f'{a:.0f}/{b:+.1f}' for a,b in zip(w.勝率,w.均值)]).pivot(index='訊號日',columns='組合',values='格')[['20檔，原本','20檔，含下市','全部，原本','全部，含下市']].to_string());print(w.groupby('組合',sort=False)[['勝率','均值','虧損平均','最差']].agg({'勝率':'mean','均值':'mean','虧損平均':'mean','最差':'min'}).round(1).to_string())
