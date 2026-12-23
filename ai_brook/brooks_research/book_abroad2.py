"""第三十三階段：第二批沒看過的市場。規則見 goal80/protocol.md 的亥之三十三。

用法：python book_abroad2.py members | fetch 0 3、fetch 1 3、fetch 2 3 | build 市場 | run 市場 | show | boot
市場為 韓國、印度、東南亞、拉丁美洲、北歐、美國中型、美國小型
"""
import json,re,sys,time,urllib.request
from pathlib import Path
import numpy as np,pandas as pd
if len(sys.argv)<2:sys.exit(__doc__)
TWO=sys.argv[1:];root=Path(__file__).resolve().parent;cache=root/'cache';BOX=cache/'abroad2'
INDEX={'韓國':'^KS11','印度':'^BSESN','東南亞':'^STI','拉丁美洲':'^BVSP','北歐':'^OMX','美國中型':'^GSPC','美國小型':'^GSPC'};NEW7=list(INDEX)
# 代號結尾：(20 日均成交額下限, 股價下限)，沒有結尾的是美股
FLOOR={'KS':(5e9,1000),'NS':(2.5e8,10),'SI':(6.5e6,.5),'KL':(1.8e7,.5),'JK':(5e10,100),'BK':(1.6e8,1),'SA':(1.2e7,1),'MX':(6e7,1),'CO':(3e7,1),'HE':(4.5e6,1),'OL':(3.5e7,1),'':(5e6,5)}
last_part=lambda s:s.split(':')[-1].strip();add=lambda x,f=last_part:(lambda s:f(s)+x)
PAGES=[('韓國','KOSPI_200','Symbol',add('.KS',lambda s:last_part(s).zfill(6))),('印度','NIFTY_50','Symbol',add('.NS')),('印度','NIFTY_Next_50','Symbol',add('.NS')),('東南亞','Straits_Times_Index','Stock symbol',add('.SI')),('東南亞','FTSE_Bursa_Malaysia_KLCI','Stock Code',add('.KL',lambda s:last_part(s).zfill(4))),('東南亞','LQ45','Ticker',add('.JK')),('東南亞','SET50_Index_and_SET100_Index','Symbol',add('.BK')),('拉丁美洲','List_of_companies_listed_on_B3','Ticker',add('.SA')),('拉丁美洲','Indice_de_Precios_y_Cotizaciones','Symbol',add('.MX',lambda s:re.sub(r'[\s./*]','',last_part(s)))),('北歐','OMX_Copenhagen_25','Ticker symbol',add('.CO',lambda s:re.sub(r'\s+','-',last_part(s)))),('北歐','OMX_Helsinki_25','Ticker',lambda s:last_part(s) if s.strip().endswith('.HE') else last_part(s)+'.HE'),('北歐','OBX_Index','Ticker symbol',add('.OL')),('美國中型','List_of_S%26P_400_companies','Symbol',lambda s:s.strip().replace('.','-')),('美國小型','List_of_S%26P_600_companies','Symbol',lambda s:s.strip().replace('.','-'))]
def members():
    """目前的成分股名單，取自 Wikipedia。"""
    from book_abroad import read,tables
    BOX.mkdir(parents=True,exist_ok=True);rows=[]
    for mk,page,col,f in PAGES:
        t=read('https://en.wikipedia.org/wiki/'+page).decode('utf-8');best=[]
        for r in tables(t):
            h=next((k for k,x in enumerate(r[:2]) if any(col.lower()==y.lower() for y in x)),None)
            if h is None:continue
            c=next(k for k,y in enumerate(r[h]) if col.lower()==y.lower());v=[x[c].replace('\xa0',' ') for x in r[h+1:] if len(x)>c and x[c]]
            if len(v)>len(best):best=v
        got=list(dict.fromkeys(f(re.sub(r'\[.*?\]','',x)) for x in best));print(mk,page,len(got),got[:5],flush=True);rows+=[(mk,page,s) for s in got];time.sleep(.5)
    pd.DataFrame(rows,columns=['market','page','symbol']).drop_duplicates('symbol').to_csv(BOX/'_members.csv',index=False)
def fetch(part,parts):
    """日線與還原收盤，取自 Yahoo Finance，1990 年起。已下載的略過。"""
    from book_abroad import read
    m=pd.read_csv(BOX/'_members.csv');todo=[*dict.fromkeys(INDEX.values()),*m.symbol][part::parts];fail=0;t0=time.time()
    for s in todo:
        f=BOX/f"{s.replace('^','_')}.npz"
        if f.exists():continue
        try:
            j=json.loads(read(f'https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(s)}?period1=631152000&period2=1798000000&interval=1d',1))['chart']['result'][0];q=j['indicators']['quote'][0];a=j['indicators'].get('adjclose',[{'adjclose':q['close']}])[0]['adjclose'];v=lambda x:np.array([np.nan if y is None else y for y in x],float);g=j['meta'].get('gmtoffset',0);d=pd.to_datetime(np.array(j['timestamp'])+g,unit='s').strftime('%Y%m%d').astype(int).to_numpy();np.savez_compressed(f,d=d,o=v(q['open']),h=v(q['high']),l=v(q['low']),c=v(q['close']),v=v(q['volume']),a=v(a));fail=0
        except Exception as e:
            fail+=1;print(s,type(e).__name__,str(e)[:60],flush=True)
            if fail>=12:print('連續失敗，停止');break
        time.sleep(.35)
    print(part,'完成',round(time.time()-t0),'秒',flush=True)
def own_calendar(live,V,tail):
    """各交易所用自己的交易日計算「近 250 日交易 245 日」與 20 日均成交額。多國合併時假日不同，用聯集的行事曆會讓股票都不合格。"""
    from book_lib import roll
    full=np.zeros(live.shape,bool);amt=np.full(live.shape,np.nan,'float32');T=np.array(tail);pos=np.arange(live.shape[1])
    for x in dict.fromkeys(tail):
        g=T==x;c=live[g].sum(0);day=c>=.3*pd.Series(c).rolling(250,min_periods=1).max().to_numpy();day&=c>0;k=np.flatnonzero(day);at=np.searchsorted(k,pos,side='right')-1;ok=at>=0;a=roll(live[g][:,k].astype('float32'),250,'sum')>=245;b=pd.DataFrame(V[g][:,k].T).rolling(20,min_periods=15).mean().to_numpy('float32').T;f=np.zeros((g.sum(),live.shape[1]),bool);f[:,ok]=a[:,at[ok]];w=np.full(f.shape,np.nan,'float32');w[:,ok]=b[:,at[ok]];full[g]=f;amt[g]=w
    return full,amt
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8');what=TWO[0]
    if what=='members':members()
    if what=='fetch':fetch(int(TWO[1]),int(TWO[2]))
    if what=='build':
        # 整理方式與 book_abroad 相同，成交額與股價下限依代號結尾
        from book_lib import roll
        m=pd.read_csv(BOX/'_members.csv')
        for mk in TWO[1:]:
            g=np.load(BOX/f"{INDEX[mk].replace('^','_')}.npz");raw={};t0=time.time()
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
            tail=[s.rsplit('.',1)[1] if '.' in s else '' for s in raw];least=np.array([FLOOR[x][0] for x in tail],'float32')[:,None];floor=np.array([FLOOR[x][1] for x in tail],'float32')[:,None]
            o,h,l,c=(P[x] for x in 'ohlc');h=np.fmax(h,np.fmax(o,c));l=np.fmin(l,np.fmin(o,c));live=np.isfinite(c);last=pd.DataFrame(c.T).ffill().to_numpy('float32').T;prev=np.full_like(last,np.nan);prev[:,1:]=last[:,:-1];jump=(np.nan_to_num(np.abs(c/prev-1))>.105).astype('float32');full,amt=own_calendar(live,V,tail);okm=full&(amt>=least)&(R>=floor)&(roll(jump,60,'max')<1);can=live&(np.abs(o/prev-1)<.5);txt=pd.to_datetime(days.astype(str)).strftime('%Y-%m-%d').to_numpy(str)
            np.savez(cache/f'book_y{NEW7.index(mk)}.npz',o=o,h=h,l=l,c=c,last=last,ok=okm,can=can,amount=amt,value=V,dates=txt,codes=np.array(list(raw)),index=index);y=pd.Series(txt).str[:4];pd.DataFrame(fault,columns=['symbol','date','pct']).to_csv(BOX/f'_fault_{NEW7.index(mk)}.csv',index=False);print(mk,'股票',len(raw),'/',int((m.market==mk).sum()),'交易日',n,txt[0],txt[-1],'假漲跌',len(fault),fault[:3],'年底合格',{k:int(okm[:,v].sum()) for k,v in y.groupby(y).apply(lambda q:q.index[-1]).items() if int(k)%4==0},round(time.time()-t0),'秒',flush=True)
    if what=='run':
        mk=TWO[1];sys.argv=['book_now.py','_']
        from book_now import *
        t0=time.time();p=Panel(f'y{NEW7.index(mk)}');ok=np.isfinite(p.index);p.index=pd.Series(p.index).ffill().to_numpy();first=int(np.argmax(ok));p.allow=np.ones(p.n,bool);p.buy=np.ones(p.n,bool);p.lo,p.hi,p.name='1990','2099',mk;g=SPEED['中'];d=p.dates[first:].astype(str);v=p.index[first:];st=months(d,v);st.index=st.index.str[:7];i,t=trades(p,960,free=True);keep=t>=first+250;i,t=i[keep],t[keep];r,n,_,_,h=full(p,i,t,g,.40);z=pd.DataFrame(dict(池='S1，不看大盤',r=r,days=n,how=h,low=deepest(p,i,t,n),date=p.dates[t],code=p.codes[i].astype(str)));rng=np.random.default_rng(11);I=[];Q=[];C=calm_at(p,month_ends(p),1)
        for x in sorted(C):
            if x<first+250 or x+961>=p.n:continue
            o=np.flatnonzero(p.ok[:,x]&p.can[:,x+1]);c=rng.choice(o,min(30,len(o)),replace=False);I.append(c);Q+=[x]*len(c)
        a=np.concatenate(I);b=np.array(Q);w=p.entry(a,b,960);a,b=a[w],b[w];r,n,_,_,h=full(p,a,b,g,.40);y=pd.DataFrame(dict(池='隨機',r=r,days=n,how=h,low=np.nan,date=p.dates[b],code=p.codes[a].astype(str)));we=week_end(p.dates);rows=[]
        for x in sorted(set(t)):e=p.index[x];s=slice(x+1,x+961);q=p.index[s]/e;M=tuple(k[None].astype('float32') for k in (q,q,np.r_[1.,q[:-1]],q));r,n,_,_,h=play(M,p.allow[None,s],we[None,s],None,(g,g),0,None,S=.40);rows.append(dict(池='當地指數',r=r[0],days=n[0],how=h[0],low=q[:n[0]].min()-1,date=p.dates[x],code=''))
        z=pd.concat([z,y,pd.DataFrame(rows)],ignore_index=True);z['市場']=mk;z['m']=z.date.str[:7];z=z.join(st,on='m');z['舊']=(z.run<20)&(z.gap>=10);z['新']=z.舊&~((z.ago<10)&(z.prev>=15));z.to_pickle(cache/f'book_abroad2_{NEW7.index(mk)}.pkl');print(mk,z.groupby('池').size().to_dict(),z.date.min(),z.date.max(),'可買月份',z[z.新].date.nunique(),'/',z.date.nunique(),round(time.time()-t0),'秒')
    if what=='show':
        from book_lib import table,OUT
        table();z=pd.concat([pd.read_pickle(cache/f'book_abroad2_{k}.pkl') for k in range(7) if (cache/f'book_abroad2_{k}.pkl').exists()],ignore_index=True);z['w']=z.r>0;f=lambda x:f'{x.w.mean()*100:.1f}/{x.r.mean()*100:+.1f}' if len(x) else '—';z['e']=np.select([z.date<'2001',z.date<'2008',z.date<'2015'],['1991–2000','2001–2007','2008–2014'],'2015–2022');E=['1991–2000','2001–2007','2008–2014','2015–2022'];o=[]
        for mk in [*z.市場.unique(),'合計']:
            x=z if mk=='合計' else z[z.市場==mk];s=x[x.池=='S1，不看大盤'];n=s[s.新];rnd=x[(x.池=='隨機')&x.新];ix=x[(x.池=='當地指數')&x.新];l=n.r[n.r<=0];o.append(dict(市場=mk,起=x.date.min()[:7],筆數=len(n),月份=n.drop_duplicates(['市場','date']).shape[0],S1=f(n),隨機=f(rnd),不看大盤=f(s),原條件=f(s[s.舊]),當地指數=f(ix),**{e:f(n[n.e==e]) if (n.e==e).sum()>=30 else '—' for e in E},虧損平均=l.mean()*100,最差=n.r.min()*100,天數=n.days.mean(),_s=n.w.mean()*100,_r=n.r.mean()*100,_q=rnd.w.mean()*100,_a=s.w.mean()*100))
        t=pd.DataFrame(o);t.to_csv(OUT/'abroad2.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.drop(columns=['_s','_r','_q','_a']).round(1).to_string(index=False));b=t[t.市場!='合計'];print('(甲) 達標市場',int(((b._s>=80)&(b._r>=10)).sum()),'(乙) 高於隨機',int((b._s>b._q).sum()),'(丙) 大盤條件有幫助',int((b._s>b._a).sum()),'/',len(b));s=z[z.池=='S1，不看大盤'];only=s[s.舊&~s.新];print('只因 15 個月條件排除',only.drop_duplicates(['市場','date']).shape[0],'個月份',f(only),{k:f'{f(v)}({v.date.nunique()})' for k,v in only.groupby('市場')},'其他可買',f(s[s.新]))
    if what=='account':
        # 20 檔帳戶，四個起始月，和一直持有當地指數比較
        mk=TWO[1];sys.argv=['book_now.py','_']
        from book_now import *
        from book_mix import together,quality
        t0=time.time();p=Panel(f'y{NEW7.index(mk)}');first=int(np.argmax(np.isfinite(p.index)));p.index=pd.Series(p.index).ffill().to_numpy();p.allow=np.ones(p.n,bool);st=months(p.dates[first:].astype(str),p.index[first:]);st.index=st.index.str[:7];C=calm_at(p,month_ends(p),60);use={}
        for t,v in C.items():
            if t<first+250:continue
            x=st.loc[p.dates[t][:7]];ok=x.run<20 and x.gap>=10 and not (x.ago<10 and x.prev>=15);use[t]=v if ok else []
        rows=[]
        for t in sorted(use)[:12:3]:nav,T,O,u,_=together(p,use,t,p.n-1);y=(pd.Timestamp(p.dates[-1])-pd.Timestamp(p.dates[t])).days/365.25;r,q=quality(nav,y);a,b=quality(p.index[t:]/p.index[t],y);rows.append(dict(市場=mk,起始=p.dates[t][:7],年化=r,最大回撤=q,指數年化=a,指數回撤=b,平均投入=u.mean()*100,已結束=len(T),勝率=(T.r>0).mean()*100,每筆=T.r.mean()*100))
        pd.DataFrame(rows).to_pickle(cache/f'book_abroad2_acc_{NEW7.index(mk)}.pkl');print(mk,round(time.time()-t0),'秒')
    if what=='accshow':
        from book_lib import table,OUT
        table();t=pd.concat([pd.read_pickle(cache/f'book_abroad2_acc_{k}.pkl') for k in range(7)]);t.to_csv(OUT/'abroad2_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=t.groupby('市場',sort=False).mean(numeric_only=True);print(g.round(1).to_string());print('平均',g.mean().round(1).to_dict(),'回撤較小',int((g.最大回撤>g.指數回撤).sum()),'年化較高',int((g.年化>g.指數年化).sum()))
    if what=='boot':
        # 以進場年份重抽 5,000 次。全部沒看過的樣本：第一批六個市場、1993–2000 年台股、第二批七個市場
        a=pd.concat([pd.read_pickle(cache/f'book_abroad2_{k}.pkl') for k in range(7)]);s=a[(a.池=='S1，不看大盤')&a.新].assign(q='S1');r=a[(a.池=='隨機')&a.新].assign(q='隨機');n=a[a.池=='S1，不看大盤'].assign(q='不看大盤');x=pd.concat([s,r,n],ignore_index=True)[['q','date','r','市場']];rng=np.random.default_rng(5)
        def rate(z,key,Y):g=z[z.q==key].assign(y=z.date.str[:4],w=z.r>0).groupby('y').agg(n=('r','size'),w=('w','sum'),s=('r','sum')).reindex(Y).fillna(0);return g.to_numpy(float)
        Y=sorted(x.date.str[:4].unique());Q=rng.integers(0,len(Y),(5000,len(Y)));f=lambda k:(lambda g:(g[Q][:,:,1].sum(1)/g[Q][:,:,0].sum(1)*100,g[Q][:,:,2].sum(1)/g[Q][:,:,0].sum(1)*100))(rate(x,k,Y));A,B,C=f('S1'),f('隨機'),f('不看大盤');R=lambda v:np.quantile(v,[.05,.95]).round(1)
        print('S1 勝率',R(A[0]),'每筆',R(A[1]),'｜減隨機',np.median(A[0]-B[0]).round(1),R(A[0]-B[0]),'｜減不看大盤',np.median(A[0]-C[0]).round(1),R(A[0]-C[0]));o=pd.concat([pd.read_pickle(cache/f'book_abroad_{k}.pkl') for k in range(6)]);o=o[o.池=='S1'];t=pd.read_pickle(cache/'book_nineties.pkl');t=t[t.池=='S1'].assign(市場='台股 1990 年代');z=pd.concat([o,t,s],ignore_index=True)[['市場','date','r']].assign(q='S1');Y=sorted(z.date.str[:4].unique());Q=rng.integers(0,len(Y),(5000,len(Y)));g=rate(z,'S1',Y);print('全部沒看過的樣本',len(z),round((z.r>0).mean()*100,1),round(z.r.mean()*100,1),'九成範圍',R(g[Q][:,:,1].sum(1)/g[Q][:,:,0].sum(1)*100),R(g[Q][:,:,2].sum(1)/g[Q][:,:,0].sum(1)*100));y=z.assign(y=z.date.str[:4]).groupby('y').r.agg(筆數='size',勝率=lambda v:(v>0).mean()*100,每筆=lambda v:v.mean()*100).round(0);print(y.T.to_string())
