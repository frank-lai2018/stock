"""Why does the main strategy fail before 2016? SQL replay, other published exits, each condition, and random stocks.

Usage: python goal_main_why.py sql | parts new | parts db
"""
from goal_main_oos import *
def line(r):r=np.asarray(r,float);r=r[np.isfinite(r)];return dict(n=len(r),勝率=(r>0).mean()*100,均值=r.mean()*100,中位數=np.median(r)*100)
if __name__=='__main__':
    wide();what=sys.argv[1]
    if what=='sql':
        # A plain loop over raw prices. Tick rounding moves a fill by less than one tick, hence the tolerance.
        from goal_snapshot import pull
        t=pd.read_csv(OUT/'main_2011_2015.csv');bad=0;worst=0;cal=database()['dates'];at={d:k for k,d in enumerate(cal)}
        for v in t.itertuples():
            q=pull(f"select trade_date::text d,(open*adj_factor)::float8 o,(high*adj_factor)::float8 h,(low*adj_factor)::float8 l,(close*adj_factor)::float8 c from price_daily where stock_id='{v.stock_id}' and trade_date>='{v.entry_date}' and close>0 order by 1 limit 130");e=q.o[0];assert q.d[0]==v.entry_date and at[v.entry_date]==at[v.signal_date]+1;out=None
            for r in q.itertuples():
                k=at[r.d]-at[v.entry_date]+1
                if r.o>=1.8*e or (r.l>.88*e and r.h>=1.8*e):out=1.8;break
                if r.l<=.88*e:out=min(r.o,.88*e)/e;break
                if k>=120:out=r.c/e;break
            got=(out*.999/1.001-1.006)*100;gap=abs(got-v.net_pct);worst=max(worst,gap);bad+=gap>1.
            if gap>1.:print('  差距較大',v.stock_id,v.signal_date,v.reason,round(v.net_pct,2),round(got,2),r.d,v.exit_date)
        print('SQL 重算',len(t),'筆，差距超過 1 個百分點',bad,'最大',round(worst,2));print(t.reason.value_counts().to_dict())
    if what=='parts':
        new=sys.argv[2]=='new';p=official() if new else database();days=p['dates'];a,b=np.searchsorted(days,['2016','2027'] if new else ['2011','2016']);b=b-122 if new else b;n=p['bars'].shape[2];d=candidates(p);tag='2016–2026' if new else '2011–2015';rows=[]
        s=d[(d.t>=a)&(d.t<b)&d['pass']].reset_index(drop=True)
        for nm,cfg in {'停利80／停損12／120日，主策略':(80,12,120),'停利50／停損12／120日':(50,12,120),'不停利／停損12／120日':(10**4,12,120),'停利30／停損10／120日':(30,10,120),'停利20／停損8／120日':(20,8,120)}.items():
            FIXED['grid']=cfg;x=s.join(dynamic(s.i.to_numpy(),s.t.to_numpy(),n,'grid',{},src=p['bars']).drop(columns='id'));k=choose(range(len(x)),x);rows.append(dict(期間=tag,做法=nm,**{f'買進{c}':v for c,v in line(x.ret[k]).items()},**{f'全部{c}':v for c,v in line(x.ret[x.ok]).items()}))
        FIXED['grid']=(80,12,120);z=pd.DataFrame(rows);print(z.round(1).to_string(index=False));z.to_csv(OUT/f'main_exits_{"2016" if new else "2011"}.csv',index=False,encoding='utf-8-sig',float_format='%.4f');rows=[]
        # Each entry condition, all signals, against random pool stocks on the same dates.
        bars,m,ind=p['bars'],p['index'],np.asarray(p['industry']);T=[];V=[];sg.panic=np.zeros(len(m),bool)
        for i in range(0,len(bars),80):s_,avg,vol,valid=compute(bars[i:i+80]);r,t=np.nonzero(s_['TREND']);T.append(pd.DataFrame(dict(i=i+r,t=t,amount=avg[r,t],atr=vol[r,t])));V.append(valid)
        V=np.concatenate(V);T=pd.concat(T,ignore_index=True);pool=np.isin(ind,list(POOL));ma=lambda k:pd.Series(m).rolling(k).mean().to_numpy();good=(m>ma(60))&(ma(20)>lag(ma(20),5));w=lambda q:q[(q.t>=a)&(q.t<b)];run=lambda q:(lambda z:z.ret[z.ok])(dynamic(q.i.to_numpy(),q.t.to_numpy(),n,'grid',{},src=bars));base=w(T[pool[T.i]]).reset_index(drop=True)
        rng=np.random.default_rng(5);days_=np.sort(s.t.unique());r1=[];r2=[]
        for t in days_:c=np.flatnonzero(V[:,t]&pool);r1+=[(i,t) for i in rng.choice(c,min(8,len(c)),replace=False)]
        for t in rng.choice(np.arange(a,b),400,replace=False):c=np.flatnonzero(V[:,t]&pool);r2+=[(i,t) for i in rng.choice(c,min(8,len(c)),replace=False)] if len(c) else []
        f=lambda v:pd.DataFrame(v,columns=['i','t']);R={'隨便一天、隨便買同池股票':f(r2),'訊號當天、隨便買同池股票':f(r1),'拉回訊號':base,'＋大盤向上＋低波動':base[good[base.t]&(base.atr<=.035)],'＋強勢族群':w(d),'＋投信成本線，即主策略':w(d[d['pass']])}
        for k,q in R.items():rows.append(dict(期間=tag,條件=k,**line(run(q))))
        z=pd.DataFrame(rows);print(z.round(1).to_string(index=False));z.to_csv(OUT/f'main_conditions_{"2016" if new else "2011"}.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
