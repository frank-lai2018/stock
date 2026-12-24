"""第二十二階段：把 S1 原封不動拿到六個沒看過的市場。

用法：python book_abroad.py members | fetch 0 3、fetch 1 3、fetch 2 3 | build | run 市場 | show
"""
import json,re,html,sys,time,urllib.request
import numpy as np,pandas as pd
from pathlib import Path
root=Path(__file__).resolve().parent;cache=root/'cache';BOX=cache/'abroad'
# 市場：(大盤指數, 成交額下限, 股價下限)　名單：(市場, 網頁, 欄名, 轉成 Yahoo 代號)
MARKET={'日本':('^N225',5e8,100),'英國':('^FTSE',3.5e8,50),'歐陸':('^GDAXI',4.5e6,1),'香港':('^HSI',4e7,1),'澳洲':('^AXJO',7e6,.5),'加拿大':('^GSPTSE',6.5e6,1)}   # 英國股價以便士計，成交額下限同乘 100
dot=lambda x:lambda s:s.strip() if re.search(r'\.(DE|PA|AS|SW|MC|MI|ST|BR|LS)$',s.strip()) else re.sub(r'[ .]+','-',s.strip())+x   # 已有交易所代碼的維持原樣
PAGES=[('日本','Nikkei_225',None,lambda s:s+'.T'),('英國','FTSE_100_Index','Ticker',lambda s:s.strip().rstrip('.').replace('.','-')+'.L'),('歐陸','DAX','Ticker',dot('.DE')),('歐陸','CAC_40','Ticker',dot('.PA')),('歐陸','AEX_index','Ticker',dot('.AS')),('歐陸','Swiss_Market_Index','Ticker',dot('.SW')),('歐陸','IBEX_35','Ticker',dot('.MC')),('歐陸','FTSE_MIB','Ticker',dot('.MI')),('歐陸','OMX_Stockholm_30','Ticker',dot('.ST')),('香港','Hang_Seng_Index','Ticker',lambda s:re.sub(r'\D','',s).zfill(4)+'.HK'),('澳洲','S%26P/ASX_200','Code',lambda s:s.strip()+'.AX'),('加拿大','S%26P/TSX_60','Symbol',lambda s:s.strip().replace('.','-')+'.TO')]
def read(u,tries=3):
    for k in range(tries):
        try:return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=40).read()
        except Exception:
            if k==tries-1:raise
            time.sleep(8*(k+1))
def tables(t):
    for x in re.findall(r'<table[^>]*>.*?</table>',t,re.S):
        yield [[html.unescape(re.sub(r'<[^>]+>','',re.sub(r'<sup.*?</sup>|<style.*?</style>','',c,flags=re.S))).strip() for c in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>',q,re.S)] for q in re.findall(r'<tr[^>]*>(.*?)</tr>',x,re.S)]
def members():
    BOX.mkdir(parents=True,exist_ok=True);rows=[]
    for mk,page,col,f in PAGES:
        t=read('https://en.wikipedia.org/wiki/'+page).decode('utf-8');got=[]
        if col is None:got=re.findall(r'topSearchStr=(\d{3}[0-9A-Z])\b',t)
        else:
            best=[]
            for r in tables(t):
                h=next((k for k,x in enumerate(r[:2]) if any(col.lower() in y.lower() for y in x)),None)
                if h is None:continue
                c=next(k for k,y in enumerate(r[h]) if col.lower() in y.lower());v=[x[c] for x in r[h+1:] if len(x)>c and x[c]]
                if len(v)>len(best):best=v
            got=best
        got=list(dict.fromkeys(f(re.sub(r'\[.*?\]','',x)) for x in got if x));print(mk,page,len(got),got[:4],flush=True);rows+=[(mk,page,s) for s in got];time.sleep(.5)
    pd.DataFrame(rows,columns=['market','page','symbol']).drop_duplicates('symbol').to_csv(BOX/'_members.csv',index=False)
def fetch(part,parts):
    m=pd.read_csv(BOX/'_members.csv');todo=[*(v[0] for v in MARKET.values()),*m.symbol][part::parts];fail=0
    for k,s in enumerate(todo):
        f=BOX/f"{s.replace('^','_')}.npz"
        if f.exists():continue
        try:
            j=json.loads(read(f'https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(s)}?period1=631152000&period2=1798000000&interval=1d',2))['chart']['result'][0];q=j['indicators']['quote'][0];a=j['indicators'].get('adjclose',[{'adjclose':q['close']}])[0]['adjclose'];v=lambda x:np.array([np.nan if y is None else y for y in x],float);g=j['meta'].get('gmtoffset',0);d=pd.to_datetime(np.array(j['timestamp'])+g,unit='s').strftime('%Y%m%d').astype(int).to_numpy();np.savez_compressed(f,d=d,o=v(q['open']),h=v(q['high']),l=v(q['low']),c=v(q['close']),v=v(q['volume']),a=v(a));fail=0
        except Exception as e:
            fail+=1;print(s,type(e).__name__,str(e)[:70],flush=True)
            if fail>=10:print('連續失敗，停止');break
        time.sleep(.5)
    print(part,'完成',flush=True)
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if sys.argv[1]=='members':members()
    if sys.argv[1]=='fetch':fetch(int(sys.argv[2]),int(sys.argv[3]))
    if sys.argv[1]=='build':
        # 整理成和台股相同格式的面板。交易日為當地指數有報價，或至少三成股票有成交的日子
        from book_lib import roll
        m=pd.read_csv(BOX/'_members.csv');only=sys.argv[2:] or list(MARKET)
        for mk in only:
            ix,least,floor=MARKET[mk];g=np.load(BOX/f"{ix.replace('^','_')}.npz");raw={}
            for s in m.symbol[m.market==mk]:
                f=BOX/f'{s}.npz'
                if not f.exists():continue
                z=np.load(f);ok=(z['c']>0)&(z['v']>0)&(z['a']>0)&np.isfinite(z['o'])&(z['o']>0)&(z['h']>0)&(z['l']>0);d=z['d'][ok]
                if len(d)<300:continue
                _,u=np.unique(d,return_index=True);raw[s]={k:z[k][ok][u] for k in 'dohlcva'}
            cnt=pd.Series(np.concatenate([v['d'] for v in raw.values()])).value_counts().sort_index();peak=cnt.rolling(250,min_periods=1).max();gd=g['d'][g['c']>0];days=np.array(sorted(set(cnt.index[cnt>=.3*peak])|(set(gd)&set(cnt.index))));n=len(days);index=pd.Series(g['c'][g['c']>0],index=gd);index=index[~index.index.duplicated()].reindex(sorted(set(days)|set(gd))).ffill().reindex(days).to_numpy(float)
            P={k:np.full((len(raw),n),np.nan,'float32') for k in 'ohlc'};R=np.full((len(raw),n),np.nan,'float32');V=np.zeros((len(raw),n),'float32');fault=[]
            for q,(s,z) in enumerate(raw.items()):
                j=np.searchsorted(days,z['d']);w=j<n;w&=days[np.minimum(j,n-1)]==z['d'];j=j[w];k=(z['a']/z['c'])[w];c=z['c'][w]*k;r=np.r_[0,c[1:]/c[:-1]-1];bad=(r>1)|(r<-.6);fault+=[(s,int(days[x]),round(float(y)*100)) for x,y in zip(j[bad],r[bad])];k=k*np.cumprod(np.where(bad,1/(1+r),1.))
                for x in 'ohlc':P[x][q,j]=z[x][w]*k
                R[q,j]=z['c'][w];V[q,j]=(z['c']*z['v'])[w]
            o,h,l,c=(P[x] for x in 'ohlc');h=np.fmax(h,np.fmax(o,c));l=np.fmin(l,np.fmin(o,c));live=np.isfinite(c);last=pd.DataFrame(c.T).ffill().to_numpy('float32').T;prev=np.full_like(last,np.nan);prev[:,1:]=last[:,:-1];jump=(np.nan_to_num(np.abs(c/prev-1))>.105).astype('float32');amt=pd.DataFrame(V.T).rolling(20,min_periods=15).mean().to_numpy('float32').T;okm=(roll(live.astype('float32'),250,'sum')>=245)&(amt>=least)&(R>=floor)&(roll(jump,60,'max')<1);can=live&(np.abs(o/prev-1)<.5);txt=pd.to_datetime(days.astype(str)).strftime('%Y-%m-%d').to_numpy(str)
            np.savez(cache/f'book_x{list(MARKET).index(mk)}.npz',o=o,h=h,l=l,c=c,last=last,ok=okm,can=can,amount=amt,value=V,dates=txt,codes=np.array(list(raw)),index=index);y=pd.Series(txt).str[:4];print(mk,'股票',len(raw),'/',int((m.market==mk).sum()),'交易日',n,txt[0],txt[-1],'假漲跌',len(fault),fault[:4],'年底合格',{k:int(okm[:,v].sum()) for k,v in y.groupby(y).apply(lambda q:q.index[-1]).items() if int(k)%5==0},flush=True)
    if sys.argv[1]=='run':
        mk=sys.argv[2];keep=sys.argv[:];sys.argv=['book_unify.py','_']
        from book_unify import *
        from book_us import crash
        t0=time.time();p=Panel(f'x{list(MARKET).index(mk)}');p.allow=~crash(p.index);p.buy=can_buy(p.dates,p.index);p.lo,p.hi,p.name='1990','2099',mk;g=SPEED['中'];ERA=lambda d:np.select([d<'2001',d<'2008',d<'2015'],['1991–2000','2001–2007','2008–2014'],'2015–2022');out=[];rng=np.random.default_rng(11)
        for cond in (True,False):i,t=trades(p,960,free=not cond);r,d,_,_,h=full(p,i,t,g,.40);out.append(pd.DataFrame(dict(池='S1' if cond else 'S1，不看大盤',r=r,days=d,how=h,date=p.dates[t],code=p.codes[i].astype(str))))
        I=[];Q=[]
        for x in [x for x in month_ends(p) if x>=249 and x+961<p.n and p.buy[x]]:
            ok=np.flatnonzero(p.ok[:,x]&p.can[:,x+1])
            if len(ok)>=20:c=rng.choice(ok,min(30,len(ok)),replace=False);I.append(c);Q+=[x]*len(c)
        a=np.concatenate(I);b=np.array(Q);w=p.entry(a,b,960);a,b=a[w],b[w];r,d,_,_,h=full(p,a,b,g,.40);out.append(pd.DataFrame(dict(池='隨機',r=r,days=d,how=h,date=p.dates[b],code=p.codes[a].astype(str))));rows=[];we=week_end(p.dates)
        for x in sorted(set(out[0].date)):
            x=int(np.searchsorted(p.dates,x));e=p.index[x];s=slice(x+1,x+961);v=p.index[s]/e;M=tuple(z[None].astype('float32') for z in (v,v,np.r_[1.,v[:-1]],v));r,d,_,_,h=play(M,p.allow[None,s],we[None,s],None,(g,g),0,None,S=.40);rows.append(dict(池='當地指數',r=r[0],days=d[0],how=h[0],date=p.dates[x],code=''))
        out.append(pd.DataFrame(rows));z=pd.concat(out,ignore_index=True);z['市場']=mk;z['e']=ERA(z.date.to_numpy(str));z.to_pickle(cache/f'book_abroad_{list(MARKET).index(mk)}.pkl');print(mk,z.groupby('池').size().to_dict(),round(time.time()-t0),'秒')
    if sys.argv[1]=='show':
        from book_lib import table,OUT
        table();z=pd.concat([pd.read_pickle(cache/f'book_abroad_{k}.pkl') for k in range(len(MARKET)) if (cache/f'book_abroad_{k}.pkl').exists()],ignore_index=True);f=lambda r:f'{(r>0).mean()*100:.1f}/{r.mean()*100:+.1f}';E=['1991–2000','2001–2007','2008–2014','2015–2022'];o=[]
        for (mk,q),x in z.groupby(['市場','池'],sort=False):l=x.r[x.r<=0];o.append(dict(市場=mk,池=q,筆數=len(x),月份=x.date.nunique(),勝率=(x.r>0).mean()*100,每筆=x.r.mean()*100,**{e:f(x[x.e==e].r) if (x.e==e).sum()>=30 or q=='當地指數' and (x.e==e).any() else '—' for e in E},虧損平均=l.mean()*100,最差=x.r.min()*100,天數=x.days.mean(),停損=(x.how==2).mean()*100))
        t=pd.DataFrame(o);t.to_csv(OUT/'abroad.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(1).to_string(index=False));w=t.pivot(index='市場',columns='池',values='勝率');v=t.pivot(index='市場',columns='池',values='每筆');print('(甲) 達標市場',int(((w['S1']>=80)&(v['S1']>=10)).sum()),'/',len(w),'(乙) 勝率高於隨機',int((w['S1']>w['隨機']).sum()),'(丙) 大盤條件有幫助',int((w['S1']>w['S1，不看大盤']).sum()))
        for q in ('S1','S1，不看大盤','隨機','當地指數'):x=z[z.池==q];print('六個市場合計',q,len(x),f(x.r),'各市場等權',f"{w[q].mean():.1f}/{v[q].mean():+.1f}")
    if sys.argv[1]=='boot':
        # 同一年進場的交易會一起漲跌，以進場年份為單位重抽 5,000 次，看 S1 減隨機、有無大盤條件的差距
        z=pd.concat([pd.read_pickle(cache/f'book_abroad_{k}.pkl') for k in range(len(MARKET))],ignore_index=True);z['y']=z.date.str[:4];z['w']=z.r>0;g=z.groupby(['池','y'])[['w','r']].agg(['sum','size']);Y=sorted(z.y.unique());rng=np.random.default_rng(5);q=rng.integers(0,len(Y),(5000,len(Y)))
        def rate(p,k):a=g.loc[p].reindex(Y).fillna(0);return a[(k,'sum')].to_numpy()[q].sum(1)/a[(k,'size')].to_numpy()[q].sum(1)*100
        for a,b in (('S1','隨機'),('S1','S1，不看大盤')):
            for k,nm in (('w','勝率'),('r','每筆')):d=rate(a,k)-rate(b,k);print(a,'減',b,nm,'中位數',round(np.median(d),1),'九成範圍',np.quantile(d,[.05,.95]).round(1),'大於 0 的機率',round((d>0).mean()*100,1))
        for k,nm in (('w','勝率'),('r','每筆')):print('S1',nm,'九成範圍',np.quantile(rate('S1',k),[.05,.95]).round(1))
        x=z[z.池=='S1'].groupby('y').r.agg(n='size',w=lambda v:(v>0).mean()*100);print('S1 逐年勝率',' '.join(f'{a[2:]}:{b:.0f}' for a,b in x.w.items()),'｜低於 75%',x[x.w<75].round(0).to_dict('index'))
    if sys.argv[1]=='exits':
        mk=sys.argv[2];sys.argv=['book_unify.py','_']
        from book_unify import *
        from book_us import crash
        p=Panel(f'x{list(MARKET).index(mk)}');p.allow=~crash(p.index);p.buy=can_buy(p.dates,p.index);p.lo,p.hi,p.name='1990','2099',mk;i,t=trades(p,960);acc={}
        for a in range(0,len(i),1500):
            w=slice(a,a+1500);M=p.paths(i[w],t[w],960);W=windows(p,t[w],960)
            for k,g in SPEED.items():
                for s,S in STOPS.items():acc.setdefault((k,s),[]).append(play(M,*W,None,(g,g),0,None,S=S)[0])
        pd.DataFrame([dict(市場=mk,時程=k,停損=s,n=len(i),w=(np.concatenate(v)>0).sum(),r=np.concatenate(v).sum(),worst=np.concatenate(v).min(),r9=(np.concatenate(v)>=.09).sum()) for (k,s),v in acc.items()]).to_pickle(cache/f'book_abroad_exit_{list(MARKET).index(mk)}.pkl')
    if sys.argv[1]=='exitshow':
        from book_lib import table,OUT
        table();z=pd.concat([pd.read_pickle(cache/f'book_abroad_exit_{k}.pkl') for k in range(len(MARKET))]);z['勝率']=z.w/z.n*100;z['每筆']=z.r/z.n*100;g=z.groupby(['時程','停損'],sort=False).agg(n=('n','sum'),w=('w','sum'),r=('r','sum'),最差=('worst','min'),最低市場勝率=('勝率','min'),最低市場每筆=('每筆','min'));g['勝率']=g.w/g.n*100;g['每筆']=g.r/g.n*100;t=g[['勝率','每筆','最低市場勝率','最低市場每筆','最差']].reset_index();t['最差']*=100;t.to_csv(OUT/'abroad_exits.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(1).to_string(index=False))
