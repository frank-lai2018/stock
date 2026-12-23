"""E1: the H2 exit on the 0050 ETF, one position at a time, and the whole market as a benchmark for stock selection.

Usage: python goal_h2_etf.py [official|long|variants|yahoo|c1]
"""
import sys
from goal_steps import *
from goal_data import cache,OUT
from goal_snapshot import pull
def etf(code):
    q=pull(f"select trade_date::text d,(open*adj_factor)::float8 o,(high*adj_factor)::float8 h,(low*adj_factor)::float8 l,(close*adj_factor)::float8 c from price_daily where stock_id='{code}' and close>0 order by 1");return q
def every(days,o,h,l,c,first,last):
    """Buy at the first open after each month end, exit by the H2 rule. A block of LIMIT sessions must exist."""
    m=pd.Series(days).str[:7];ends=[int(k) for k in m.index[m.ne(m.shift(-1))] if first<=days[k]<last and k+LIMIT<len(days)];out=[]
    for t in ends:
        e=o[t+1];s=slice(t+1,t+LIMIT+1);M=tuple(np.asarray(v[s],float)[None]/e for v in (h,l,o,c));x=M[1][0]
        for nm in FINAL:r,d,u,_=h2(M,days[t+1:t+LIMIT+1],nm);out.append(dict(規則=nm,date=days[t],r=r[0],d=d[0],u=u[0],low=float(np.min(x[:d[0]]))))
    return pd.DataFrame(out)
def cycle(days,o,h,l,c,first,name='H2',share=.5,add=True,g=None,limit=LIMIT):
    """One position at a time: half the money, the other half at -15%, and a new start at the month end after each sale."""
    m=pd.Series(days).str[:7];ends=[int(k) for k in m.index[m.ne(m.shift(-1))]][:-1];n=len(days);nav=np.ones(n);cash=1.;T=[];t=next(k for k in ends if days[k]>=first);start=t
    while True:
        L=min(LIMIT,n-1-t);e=o[t+1];s=slice(t+1,t+L+1);M=tuple(np.asarray(v[s],float)[None]/e for v in (h,l,o,c));x=dips(days[t+1:t+L+1]) if add else np.zeros(L);r,d,u,won=play(*M,CURVES[FINAL[name]] if g is None else g,x);d,u,r=int(d[0]),int(u[0]),float(r[0]);a=cash*share;k=np.flatnonzero(M[1][0]<=np.where(x>0,1-x,-np.inf)*(1+EPS));k=int(k[0]) if u==2 else L+9;p2=min(M[2][0][k],1-.15) if u==2 else 1.;avg=2/(1+1/p2) if u==2 else 1.
        for j in range(d):q=M[3][0][j];nav[t+1+j]=cash+(a*COST(q) if j<k else 2*a*COST(q/avg))
        cash+=a*u*r;nav[t+d]=cash;T.append(dict(訊號=days[t],買進=days[t+1],加碼=days[t+1+k] if u==2 else '',賣出=days[t+d],日數=d,份=u,報酬=r*100,狀態='達標' if won[0] else '期滿' if L==LIMIT else '未平倉'));nxt=[k_ for k_ in ends if k_>=t+d]
        if not nxt or not won[0] and L<LIMIT:nav[t+d:]=cash;break
        nav[t+d:nxt[0]+1]=cash;t=nxt[0]
    return nav[start:],pd.DataFrame(T),start
if __name__=='__main__':
    wide();
    if 'c1' in sys.argv:
        # The eight C1 signals with the market instead of twenty stocks.
        t=pd.read_csv(OUT/'c1_trades_30.csv',encoding='utf-8-sig');g=t.groupby('signal').agg(勝率=('net_pct',lambda v:(v>0).mean()*100),均值=('net_pct','mean'),最差=('net_pct','min'),天數=('sessions','mean'));s=pd.read_csv(cache/'index_1997.csv');v=s.close.to_numpy(float);di=s.trade_date.tolist();q=etf('0050');dq=q.d.tolist();rows=[]
        for day,x in g.iterrows():
            r_=dict(訊號日=day,C1勝率=x.勝率,C1均值=x.均值,C1最差=x.最差,C1天數=x.天數)
            for nm,dd,A in (('大盤',di,(np.r_[np.nan,v[:-1]],v,v,v)),('0050',dq,tuple(q[k].to_numpy() for k in 'ohlc'))):
                if day not in dd:continue
                k=dd.index(day);L=min(H,len(dd)-1-k);e=A[0][k+1];z=slice(k+1,k+L+1);M=tuple(np.asarray(w[z],float)[None]/e for w in (A[1],A[2],A[0],A[3]));a,b,_,w1=play(*M,CURVES['固定30']);c,d,u,w2=play(*M,CURVES['乙'],dips(dd[k+1:k+L+1]));r_.update({nm+'漲30%':a[0]*100,nm+'日':b[0],nm+'E1':c[0]*100,nm+'E1日':d[0]})
            rows.append(r_)
        t=pd.DataFrame(rows);print(t.round(1).to_string(index=False));print(t.drop(columns='訊號日').mean().round(1).to_string());t.to_csv(OUT/'c1_vs_market.csv',index=False,encoding='utf-8-sig',float_format='%.4f');sys.exit()
    if 'official' in sys.argv:
        # The E1 ledger, then the same trades from raw rows with a separate loop.
        from goal_h2_report import replay
        q=etf('0050');dd=q.d.tolist();A=tuple(q[k].to_numpy() for k in 'ohlc');stop=set(np.flatnonzero(unconfirmed(dd,True)));book={k:(a,b,c,d) for k,(a,b,c,d) in enumerate(zip(q.o,q.h,q.l,q.c))};at={d:k for k,d in enumerate(dd)}
        for nm in FINAL:
            nav,T,_=cycle(dd,*A,'2011',nm);bad=0
            for v in T.itertuples():
                t=at[v.訊號];ratio,d,ad=replay({k:x for k,x in book.items() if t<k<=min(t+LIMIT,len(dd)-1)},CURVES[FINAL[nm]],.15,t+1,t,LIMIT,stop);bad+=abs((ratio*.999/1.001-1.006)*100-v.報酬)>1e-6 or (v.狀態=='達標' and dd[d]!=v.賣出) or ((dd[ad] if ad is not None else '')!=v.加碼)
            T.columns=['signal','entry_date','add_date','exit_date','sessions','units','net_pct','status'];T.to_csv(OUT/('e1_trades.csv' if nm=='H2' else 'e1_high_trades.csv'),index=False,encoding='utf-8-sig',float_format='%.4f');print(nm,'逐筆重算',len(T),'筆，不符',bad);print(T.round(1).to_string(index=False))
        s=pd.read_csv(cache/'index_1997.csv');v=s.close.to_numpy(float);x=every(s.trade_date.tolist(),np.r_[np.nan,v[:-1]],v,v,v,'1997-07','2023');x=x[(x.規則=='H2')];x=x[unconfirmed(x.date)];print('大跌未確認時買大盤，不含息');print(x.assign(r=(x.r*100).round(1),low=((x.low-1)*100).round(1))[['date','r','d','u','low']].to_string(index=False));x.assign(r=x.r*100,low=(x.low-1)*100)[['date','r','d','u','low']].to_csv(OUT/'e1_unconfirmed.csv',index=False,encoding='utf-8-sig',float_format='%.4f');sys.exit()
    if 'yahoo' in sys.argv:
        # A second source for the ETF: Yahoo prices, adjusted for dividends and the 2025 split.
        import json,urllib.request,truststore;truststore.inject_into_ssl();from goal_h2_sim import yearly,deepest,span
        p=cache/'yahoo_0050.json'
        if not p.exists():p.write_bytes(urllib.request.urlopen(urllib.request.Request('https://query1.finance.yahoo.com/v8/finance/chart/0050.TW?period1=946684800&period2=1798000000&interval=1d',headers={'User-Agent':'Mozilla/5.0'}),timeout=30).read())
        j=json.loads(p.read_text())['chart']['result'][0];q=pd.DataFrame(j['indicators']['quote'][0]);q['adj']=j['indicators']['adjclose'][0]['adjclose'];q['d']=pd.to_datetime(j['timestamp'],unit='s').strftime('%Y-%m-%d');q=q[(q.close>0)&(q.volume>0)].drop_duplicates('d').reset_index(drop=True);k=q.adj/q.close;y=pd.DataFrame(dict(d=q.d,o=q.open*k,h=q.high*k,l=q.low*k,c=q.close*k));db=etf('0050');m=y.merge(db,on='d',suffixes=('','_db'));r1,r2=m.c/m.c.shift(1),m.c_db/m.c_db.shift(1)
        for d in m.d[(r1-r2).abs()>.2]:   # Yahoo leaves the 2025 split out before 2014: join the two parts with that day's true return
            w=float((r1/r2)[m.d==d].iloc[0]);y.loc[y.d<d,list('ohlc')]*=w;print('接回',d,'倍數',round(w,4))
        m=y.merge(db,on='d',suffixes=('','_db'));g=(m.c/m.c.shift(1)-m.c_db/m.c_db.shift(1)).abs();print('Yahoo',y.d.iloc[0],y.d.iloc[-1],len(y),'重疊',len(m),'日報酬差超過 0.5 個百分點的天數',int((g>.005).sum()),m.d[g>.005].tolist()[:12])
        x=every(y.d.tolist(),*(y[c].to_numpy() for c in 'ohlc'),'2008','2023');z=every(db.d.tolist(),*(db[c].to_numpy() for c in 'ohlc'),'2010','2023')
        for nm,w in (('Yahoo',x),('資料庫',z)):
            for k in FINAL:v=w[w.規則==k];print(nm,k,v.date.min(),len(v),f'{(v.r>0).mean()*100:.1f}% {v.r.mean()*100:+.1f}% 最差 {v.r.min()*100:+.1f}% {v.d.mean():.0f} 日 曾跌逾30% {(v.low<=.7).mean()*100:.0f}%')
        a=x[x.規則=='H2'].merge(z[z.規則=='H2'],on='date');print('相同月份',len(a),'報酬差中位數',round((a.r_x-a.r_y).abs().median()*100,2),'最大',round((a.r_x-a.r_y).abs().max()*100,2));print(x[(x.規則=='H2')&(x.date<'2009')].assign(r=lambda v:(v.r*100).round(1),low=lambda v:((v.low-1)*100).round(1))[['date','r','d','u','low']].to_string(index=False))
        for first in ('2008','2011'):
            nav,T,s0=cycle(y.d.tolist(),*(y[c].to_numpy() for c in 'ohlc'),first);w=span(y.d[s0],y.d.iloc[-1]);b=y.c.to_numpy()[s0:]/y.c[s0];n_=T[T.狀態!='未平倉'];print(first,'起，一次一筆：已結束',len(n_),'獲利',int((n_.報酬>0).sum()),f'平均 {n_.報酬.mean():+.1f}% 最差 {n_.報酬.min():+.1f}% 年化 {yearly(nav,w):.1f}% 回撤 {deepest(nav):.1f}%｜一直抱著 {yearly(b,w):.1f}% {deepest(b):.1f}%')
        T.to_csv(OUT/'e1_check_yahoo.csv',index=False,encoding='utf-8-sig',float_format='%.4f');sys.exit()
    if 'variants' in sys.argv:
        from goal_h2_sim import yearly,deepest,span
        s=pd.read_csv(cache/'index_1997.csv');v=s.close.to_numpy(float);days=s.trade_date.tolist();I=(np.r_[np.nan,v[:-1]],v,v,v);q=etf('0050');E=tuple(q[k].to_numpy() for k in 'ohlc');dq=q.d.tolist();st=crash_state();D=np.array(sorted(st));rows=[];acc=[];raw=[]
        R={'H2，跌15%加碼':(CURVES['乙'],True),'H2 時程，不加碼':(CURVES['乙'],False),'高報酬版，跌15%加碼':(CURVES['戊'],True),'高報酬版時程，不加碼':(CURVES['戊'],False),'漲 30% 賣，不加碼':(CURVES['固定30'],False),'漲 20% 賣，不加碼':(CURVES['固定20'],False)}
        for nm,dd,A,a in (('大盤 1997-07 起',days,I,'1997-07'),('0050 2010 起',dq,E,'2010')):
            m=pd.Series(dd).str[:7];ends=[int(k) for k in m.index[m.ne(m.shift(-1))] if dd[k]>=a and k+LIMIT<len(dd)]
            for k,(g,add) in R.items():
                o=[]
                for t in ends:
                    e=A[0][t+1];z=slice(t+1,t+LIMIT+1);M=tuple(np.asarray(w[z],float)[None]/e for w in (A[1],A[2],A[0],A[3]));x=dips(dd[t+1:t+LIMIT+1]) if add else 0.;p,d,u,_=play(*M,g,x);low=float(M[1][0][:d[0]].min());j=np.searchsorted(D,dd[t],side='right')-1;c=st[D[j]] if j>=0 else (None,False);o.append(dict(date=dd[t],r=p[0],d=d[0],u=u[0],low=low,state='大跌未確認' if c[0] and not c[1] else '大跌已確認' if c[0] else '其他'))
                w=pd.DataFrame(o);raw.append(w.assign(標的=nm,規則=k));rows.append(dict(標的=nm,規則=k,次數=len(w),勝率=(w.r>0).mean()*100,均值=w.r.mean()*100,虧損平均=w.r[w.r<=0].mean()*100,最差=w.r.min()*100,天數=w.d.mean(),曾跌逾30=(w.low<=.7).mean()*100))
            for k,(g,add) in R.items():
                nav,T,s0=cycle(dd,*A,a if nm.startswith('大盤') else '2011',share=.5 if add else 1.,add=add,g=g);w=span(dd[s0],dd[-1]);b=A[3][s0:]/A[3][s0];done=T[T.狀態!='未平倉'];acc.append(dict(標的=nm,規則=k,已結束=len(done),獲利=int((done.報酬>0).sum()),平均=done.報酬.mean(),最差=done.報酬.min(),年化=yearly(nav,w),回撤=deepest(nav),一直抱著=yearly(b,w),抱著回撤=deepest(b)))
        t=pd.DataFrame(rows);print('每個月底各買一次');print(t.round(1).to_string(index=False));t.to_csv(OUT/'h2_etf_rules.csv',index=False,encoding='utf-8-sig',float_format='%.4f');t=pd.DataFrame(acc);print('\n一次一筆的帳戶');print(t.round(1).to_string(index=False));t.to_csv(OUT/'h2_etf_cycle.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
        z=pd.concat(raw);z=z[z.規則=='H2，跌15%加碼'];w=z[z.標的=='大盤 1997-07 起'];w=w.assign(時期=np.select([w.date<'2000-06',w.date<'2001',w.date<'2011',w.date<'2017'],['1997-07 至 2000-05','2000-06 至 2000-12','2001 至 2010','2011 至 2016'],'2017 至 2022')).groupby('時期').apply(lambda v:pd.Series(dict(次數=len(v),勝率=(v.r>0).mean()*100,均值=v.r.mean()*100,最差=v.r.min()*100,天數=v.d.mean(),曾跌逾30=(v.low<=.7).mean()*100)),include_groups=False);print(w.round(1).to_string());w.to_csv(OUT/'e1_periods.csv',encoding='utf-8-sig',float_format='%.4f');f=lambda w:pd.Series(dict(次數=len(w),勝率=(w.r>0).mean()*100,均值=w.r.mean()*100,最差=w.r.min()*100,天數=w.d.mean(),曾跌逾30=(w.low<=.7).mean()*100));print('\n依大盤狀態');print(z.groupby(['標的','state']).apply(f,include_groups=False).round(1).to_string());b=z[(z.標的=='大盤 1997-07 起')&(z.r<=0)];print('虧損的進場月',b[['date','r','d']].assign(r=(b.r*100).round(1)).to_string(index=False));sys.exit()
    if 'long' in sys.argv:
        s=pd.read_csv(cache/'index_1997.csv');v=s.close.to_numpy(float);days=s.trade_date.tolist();I=(np.r_[np.nan,v[:-1]],v,v,v);x=every(days,*I,'1997','2023');z=pd.read_pickle(cache/'h2_years.pkl');g=lambda a,b,k:x[(x.規則==k)&(x.date>=a)&(x.date<b)];f=lambda r:f'{(r>0).mean()*100:.1f}%／{r.mean()*100:+.1f}%';o=[]
        for a,b in (('1997-07','2000-06'),('2000-06','2001'),('2001','2010-12'),('2010-12','2017'),('2017','2023')):
            w=z[(z.date>=a)&(z.date<b)];q=g(a,b,'H2');q=q[q.date.isin(set(w.date))] if len(w) else q;o.append(dict(進場=f'{a}～{b}',月數=len(q),大盤H2=f(q.r),大盤最差=q.r.min()*100,大盤天數=q.d.mean(),大盤跌逾30=(q.low<=.7).mean()*100,H2選股=f(w.r2) if len(w) else '—',選股最差=w.r2.min()*100 if len(w) else np.nan,選股天數=w.d2.mean() if len(w) else np.nan))
        t=pd.DataFrame(o);print('大盤為指數不含息、只看收盤');print(t.round(1).to_string(index=False));t.to_csv(OUT/'h2_vs_market.csv',index=False,encoding='utf-8-sig',float_format='%.4f');q=g('1997','2001','H2');print(q.groupby(q.date.str[:4]).r.agg(['size',lambda v:(v>0).mean()*100,lambda v:v.mean()*100]).round(1).to_string())
        from goal_h2_sim import yearly,deepest,span
        rows=[]
        for nm,dd,A,first in (('0050 含息',None,None,'2011'),('大盤指數不含息',days,I,'1997-07'),('大盤指數不含息',days,I,'2000-01'),('大盤指數不含息',days,I,'2001'),('大盤指數不含息',days,I,'2011')):
            if dd is None:q=etf('0050');dd=q.d.tolist();A=tuple(q[k].to_numpy() for k in 'ohlc')
            for k in FINAL:
                nav,T,s0=cycle(dd,*A,first,k);w=span(dd[s0],dd[-1]);bh=A[3][s0:]/A[3][s0];done=T[T.狀態!='未平倉'];rows.append(dict(標的=nm,起點=dd[s0],規則=k,已結束=len(done),獲利=int((done.報酬>0).sum()),平均=done.報酬.mean(),最差=done.報酬.min(),年化=yearly(nav,w),回撤=deepest(nav),一直抱著年化=yearly(bh,w),一直抱著回撤=deepest(bh)))
                if nm.startswith('0050') and k=='H2' or first=='2000-01' and k=='H2':print(nm,first);print(T.round(1).to_string(index=False))
        t=pd.DataFrame(rows);print(t.round(1).to_string(index=False));t.to_csv(OUT/'h2_etf_account.csv',index=False,encoding='utf-8-sig',float_format='%.4f');sys.exit()
    rows=[];keep=[]
    s=pd.read_csv(cache/'index_1997.csv');v=s.close.to_numpy(float);x=every(s.trade_date.tolist(),np.r_[np.nan,v[:-1]],v,v,v,'2001','2023');x['標的']='大盤指數，不含息，只看收盤';keep.append(x)   # bought at the close of the month end
    for code,nm in (('0050','0050 含息'),('0056','0056 含息'),('2412','中華電，供比較')):
        q=etf(code);print(nm,q.d.iloc[0],q.d.iloc[-1],len(q));x=every(q.d.tolist(),*(q[k].to_numpy() for k in 'ohlc'),'2001','2023');x['標的']=nm;keep.append(x)
    q=pd.concat(keep);q['era']=np.where(q.date<'2011','01–10',np.where(q.date<'2017','11–16','17–22'))
    f=lambda w:pd.Series(dict(筆數=len(w),勝率=(w.r>0).mean()*100,均值=w.r.mean()*100,虧損平均=w.r[w.r<=0].mean()*100,最差=w.r.min()*100,天數=w.d.mean(),加碼=(w.u==2).mean()*100,曾跌逾30=(w.low<=.7).mean()*100))
    t=q.groupby(['標的','規則','era'],sort=False).apply(f,include_groups=False);print(t.round(1).to_string());a=q.groupby(['標的','規則'],sort=False).apply(f,include_groups=False);print(a.round(1).to_string());a.to_csv(OUT/'h2_etf.csv',encoding='utf-8-sig',float_format='%.4f')
    # Same months for H2 stocks and 0050.
    z=pd.read_pickle(cache/'h2_years.pkl');y=q[(q.標的=='0050 含息')&(q.規則=='H2')].set_index('date');w=z[z.date.isin(y.index)];print('相同月份',w.date.nunique(),'H2 選股',f'{(w.r2>0).mean()*100:.1f}% {w.r2.mean()*100:+.1f}% {w.d2.mean():.0f}日','0050',f'{(y.r[y.index.isin(w.date)]>0).mean()*100:.1f}% {y.r[y.index.isin(w.date)].mean()*100:+.1f}% {y.d[y.index.isin(w.date)].mean():.0f}日')
