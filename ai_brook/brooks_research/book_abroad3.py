"""第七十階段：第三批沒看過的樣本，隨機抽股票代號，檢驗 S1 整籃的最終規則。規則見 goal80/protocol.md 的亥之七十。

用法：python book_abroad3.py members | fetch 0 3、fetch 1 3、fetch 2 3 | build 市場 | run 市場 | show
市場為 中國、日本隨機、香港隨機。資料存在 cache/abroad3/，只當數字讀取
"""
import json,random,re,sys,time,urllib.request
from pathlib import Path
import numpy as np,pandas as pd
if len(sys.argv)<2:sys.exit(__doc__)
THR=sys.argv[1:];root=Path(__file__).resolve().parent;cache=root/'cache';BOX3=cache/'abroad3'
# 市場：(指數檔, 成交額下限, 股價下限, [(代號範圍, 結尾, 抽幾個)])
NEW3={'中國':('indexes/000001.SS',3e7,2,[([f'{k}' for k in range(600000,601000)],'.SS',450),([f'{k:06d}' for k in range(1,1000)],'.SZ',250)]),'日本隨機':('abroad/_N225',5e8,100,[([str(k) for k in range(1700,9998)],'.T',1000)]),'香港隨機':('abroad/_HSI',4e7,1,[([f'{k:04d}' for k in range(1,4000)],'.HK',700)])}
def members3():
    """隨機抽代號，排除前兩批用過的股票。"""
    BOX3.mkdir(parents=True,exist_ok=True);used=set()
    for f in (cache/'abroad/_members.csv',cache/'abroad2/_members.csv'):used|=set(pd.read_csv(f).symbol.astype(str))
    rng=random.Random(2026);rows=[]
    for mk,(_,_,_,draws) in NEW3.items():
        for pool,tail,k in draws:c=rng.sample(pool,k);got=[x+tail for x in c if x+tail not in used];print(mk,tail,'抽',k,'排除用過的',k-len(got));rows+=[(mk,s) for s in got]
    pd.DataFrame(rows,columns=['market','symbol']).to_csv(BOX3/'_members.csv',index=False)
def fetch3(part,parts):
    """日線與還原收盤。沒有資料或不是普通股的代號記在 _none_*.txt，不再重抓。"""
    m=pd.read_csv(BOX3/'_members.csv');todo=m.symbol.tolist()[part::parts];log=BOX3/f'_none_{part}.txt';none=set(log.read_text().split()) if log.exists() else set();fail=0;t0=time.time();n=0
    for s in todo:
        f=BOX3/f'{s}.npz'
        if f.exists() or s in none:continue
        try:
            j=json.loads(urllib.request.urlopen(urllib.request.Request(f'https://query1.finance.yahoo.com/v8/finance/chart/{s}?period1=631152000&period2=1798000000&interval=1d',headers={'User-Agent':'Mozilla/5.0'}),timeout=40).read())['chart']['result'][0];t=j.get('timestamp') or []
            if len(t)<300 or j['meta'].get('instrumentType')!='EQUITY':none.add(s);log.write_text('\n'.join(sorted(none)));time.sleep(.3);continue
            q=j['indicators']['quote'][0];a=j['indicators'].get('adjclose',[{'adjclose':q['close']}])[0]['adjclose'];v=lambda x:np.array([np.nan if y is None else y for y in x],float);d=pd.to_datetime(np.array(t)+j['meta'].get('gmtoffset',0),unit='s').strftime('%Y%m%d').astype(int).to_numpy();np.savez_compressed(f,d=d,o=v(q['open']),h=v(q['high']),l=v(q['low']),c=v(q['close']),v=v(q['volume']),a=v(a));fail=0;n+=1
        except urllib.error.HTTPError as e:
            if e.code==404:none.add(s);log.write_text('\n'.join(sorted(none)));fail=0
            else:fail+=1;print(s,e.code,flush=True);time.sleep(20*fail)
        except Exception as e:fail+=1;print(s,type(e).__name__,str(e)[:60],flush=True);time.sleep(5*fail)
        if fail>=6:print('連續失敗，停止');break
        time.sleep(.3)
    print(part,'完成，新抓',n,'沒有資料',len(none),round(time.time()-t0),'秒',flush=True)
def build3(mk,part=1.):
    """整理成面板。part 為成交額下限的倍數。中國 1997 年起單日還原變動超過 12% 視為沒有還原的股本變動，以 0 計。"""
    from book_lib import roll
    ix,least,floor,_=NEW3[mk];g=np.load(cache/f'{ix}.npz');m=pd.read_csv(BOX3/'_members.csv');raw={}
    for s in m.symbol[m.market==mk]:
        f=BOX3/f'{s}.npz'
        if not f.exists():continue
        z=np.load(f);ok=(z['c']>0)&(z['v']>0)&(z['a']>0)&np.isfinite(z['o'])&(z['o']>0)&(z['h']>0)&(z['l']>0);d=z['d'][ok]
        if len(d)<300:continue
        _,u=np.unique(d,return_index=True);raw[s]={k:z[k][ok][u] for k in 'dohlcva'}
    cnt=pd.Series(np.concatenate([v['d'] for v in raw.values()])).value_counts().sort_index();peak=cnt.rolling(250,min_periods=1).max();gd=g['d'][g['c']>0];days=np.array(sorted(set(cnt.index[cnt>=.3*peak])|(set(gd)&set(cnt.index))));n=len(days);index=pd.Series(g['c'][g['c']>0],index=gd);index=index[~index.index.duplicated()].reindex(sorted(set(days)|set(gd))).ffill().reindex(days).to_numpy(float);P={k:np.full((len(raw),n),np.nan,'float32') for k in 'ohlc'};R=np.full((len(raw),n),np.nan,'float32');V=np.zeros((len(raw),n),'float32');fault=[]
    for q,(s,z) in enumerate(raw.items()):
        j=np.searchsorted(days,z['d']);w=j<n;w&=days[np.minimum(j,n-1)]==z['d'];j=j[w];k=(z['a']/z['c'])[w];c=z['c'][w]*k;r=np.r_[0,c[1:]/c[:-1]-1];bad=(r>1)|(r<-.6)
        if mk=='中國':bad|=(np.abs(r)>.12)&(days[j]>=19970101)
        fault+=[(s,int(days[x]),round(float(y)*100)) for x,y in zip(j[bad],r[bad])];k=k*np.cumprod(np.where(bad,1/(1+r),1.))
        for x in 'ohlc':P[x][q,j]=z[x][w]*k
        R[q,j]=z['c'][w];V[q,j]=(z['c']*z['v'])[w]
    o,h,l,c=(P[x] for x in 'ohlc');h=np.fmax(h,np.fmax(o,c));l=np.fmin(l,np.fmin(o,c));live=np.isfinite(c);last=pd.DataFrame(c.T).ffill().to_numpy('float32').T;prev=np.full_like(last,np.nan);prev[:,1:]=last[:,:-1];jump=(np.nan_to_num(np.abs(c/prev-1))>.105).astype('float32');amt=pd.DataFrame(V.T).rolling(20,min_periods=15).mean().to_numpy('float32').T;okm=(roll(live.astype('float32'),250,'sum')>=245)&(amt>=least*part)&(R>=floor)&(roll(jump,60,'max')<1)&live;can=live&(np.abs(o/prev-1)<.5);txt=pd.to_datetime(days.astype(str)).strftime('%Y-%m-%d').to_numpy(str);tag=f'z{list(NEW3).index(mk)}'+('' if part==1 else 'b');np.savez(cache/f'book_{tag}.npz',o=o,h=h,l=l,c=c,last=last,ok=okm,can=can,amount=amt,value=V,dates=txt,codes=np.array(list(raw)),index=index);y=pd.Series(txt).str[:4];pd.DataFrame(fault,columns=['symbol','date','pct']).to_csv(BOX3/f'_fault_{tag}.csv',index=False);print(mk,tag,'股票',len(raw),'/',int((m.market==mk).sum()),'交易日',n,txt[0],txt[-1],'修正的單日變動',len(fault),'年底合格',{k:int(okm[:,v].sum()) for k,v in y.groupby(y).apply(lambda q:q.index[-1]).items()},flush=True)
def run3_(mk,tag):
    """每個月底：S1 前 20 檔、前 10 檔、隨機籃、指數與各自管理。"""
    sys.argv=['book_lots.py','_']
    from book_lots import Panel,calm_at,month_ends,months,week_end,full,leave,COST,G44
    p=Panel(tag);p.allow=np.ones(p.n,bool);we=week_end(p.dates);f=int(np.argmax(np.isfinite(p.index)));v=pd.Series(p.index).ffill().to_numpy(float);st=months(p.dates[f:].astype(str),v[f:]);st.index=st.index.str[:7];A={t:i for t,i in calm_at(p,month_ends(p),20).items() if t>=f+250};R=[];rng=np.random.default_rng(7)
    for t,i in sorted(A.items()):
        m=p.dates[t][:7];i=i[p.can[i,t+1]] if t+1<p.n else []
        if len(i)<15 or m not in st.index or st.index.get_loc(m)<19:continue
        x=st.loc[m];r=dict(市場=mk,面板=tag,月份=m,連續=int(x.run),結束後=int(x.gap15),允許=bool(x.run<20 and x.gap15>=10),檔=len(i),合格=int((p.ok[:,t]&p.can[:,t+1]).sum()));L=min(962,p.n-1-t);w=we[t+1:t+1+L]
        def go(c):o,b=(np.asarray(y,float).mean(0) for y in p.paths(c,np.full(len(c),t),L)[2:]);y,d,h=leave(b,o,w,G44,9.);return (COST(y),d,b[:d].min()-1) if h!=4 else (np.nan,d,np.nan)
        if L<962:continue
        r['籃'],r['日'],r['深']=go(i);r['前10'],r['前10日'],r['前10深']=go(i[:10]);ok=np.flatnonzero(p.ok[:,t]&p.can[:,t+1]);z=[go(rng.choice(ok,min(20,len(ok)),replace=False)) for _ in range(3)];r['隨機勝'],r['隨機'],r['隨機深']=np.mean([a>0 for a,*_ in z]),np.mean([a for a,*_ in z]),np.mean([c for *_,c in z]);q=v[t+1:t+963]/v[t];y,d,_=leave(q,q,w,G44,9.);r['指數']=COST(y);e=full(p,i,np.full(len(i),t),G44,.40);r['各自勝'],r['各自']=(e[0]>0).mean(),e[0].mean();R.append(r)
    pd.DataFrame(R).to_pickle(cache/f'book_abroad3_{tag}.pkl');print(mk,tag,'月份',len(R),'允許',sum(r['允許'] for r in R))
def show3():
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',250);z=pd.concat([pd.read_pickle(f) for f in sorted(cache.glob('book_abroad3_z*.pkl'))],ignore_index=True);z.to_csv(root/'goal80/abroad3.csv',index=False,encoding='utf-8-sig',float_format='%.4f');main=z[z.面板.str.len()==2];W=lambda v:(v>0).mean()*100;T=lambda v:f'{W(v):.1f}/{v.mean()*100:+.1f}' if len(v) else '—';rows=[]
    def line(k,x):a=x[x.允許];b=x[~x.允許];return dict(組=k,籃=len(a),S1籃=T(a.籃),最差=a.籃.min()*100,賠錢平均=a.籃[a.籃<=0].mean()*100,日=a.日.mean(),前10檔=T(a.前10),隨機籃=f'{a.隨機勝.mean()*100:.1f}/{a.隨機.mean()*100:+.1f}',S1深=a.深.median()*100,隨機深=a.隨機深.median()*100,指數=T(a.指數),各自管理=f'{a.各自勝.mean()*100:.1f}/{a.各自.mean()*100:+.1f}',不允許籃=len(b),不允許=T(b.籃),合格中位=x.合格.median())
    for k,x in main.groupby('市場',sort=False):rows.append(line(k,x))
    rows.append(line('合計',main));rows+=[line(k+'，成交額三分之一',x) for k,x in z[z.面板.str.len()==3].groupby('市場',sort=False)];t=pd.DataFrame(rows).set_index('組');t.to_csv(root/'goal80/abroad3_summary.csv',encoding='utf-8-sig',float_format='%.2f');print(t.round(1).T.to_string());a=main[main.允許];g=[x for _,x in a.groupby('市場')];A=W(a.籃)>=85 and a.籃.mean()>=.12;B=sum(W(x.籃)>=80 and x.籃.mean()>=.10 for x in g)>=2;C=sum(x.深.median()>x.隨機深.median() for x in g)>=2;D=W(a.籃)>W(main[~main.允許].籃);print('(甲)',A,'(乙)',B,'(丙)',C,'(丁)',D);y=a.月份.str[:4];print(a.groupby(['市場',y]).籃.agg(lambda v:f'{W(v):.0f}/{v.mean()*100:+.0f}({len(v)})').unstack(0).fillna('').to_string())
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if THR[0]=='members':members3()
    if THR[0]=='fetch':fetch3(int(THR[1]),int(THR[2]))
    if THR[0]=='build':build3(THR[1],1/3 if len(THR)>2 else 1.)
    if THR[0]=='run':run3_(THR[1],f"z{list(NEW3).index(THR[1])}"+('b' if len(THR)>2 else ''))
    if THR[0]=='show':show3()
