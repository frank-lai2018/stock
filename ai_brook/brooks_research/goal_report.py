"""Write the final tables and recompute every basket trade straight from the database."""
import sys,warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
from goal_basket import *
from goal_snapshot import pull
RULE=CASES['大型低淨值比'];SAVE=dict(index=False,encoding='utf-8-sig',float_format='%.6f')
E=[t for t in triggers(.25) if t+360<n];C=[next(u for u in range(t,n) if index[u]>ma60[u]) for t in E]
MODES={'觸發就買':E,'站上60日線':C}
def stat(f):f=f[np.isfinite(f)];return len(f),(f>0).mean()*100,f.mean()*100,f.min()*100
def trades():
    rows=[];ev=[];m=members.set_index('stock_id')
    for mode,S in MODES.items():
        for t0,t in zip(E,S):
            x=factors(t);i=chosen(x,RULE)
            for H in (240,360,480):
                last=min(t+H,n-1);f=forward(i,t,H);a=forward(x.i.to_numpy(),t,H);q=path(i,t,H)
                k,w,v,b=stat(f);k2,w2,v2,_=stat(a)
                ev.append(dict(mode=mode,crash=dates[t0],signal=dates[t],hold=H,complete=t+H<n,n=k,win=w,mean=v,worst=b,lowest_mark=q.min()*100,pool_n=k2,pool_win=w2,pool_mean=v2,index_return=(index[last]/index[t+1]-1)*100))
                if H==360:
                    for s,r,u in zip(i,f,fill(i,t)[1]):rows.append(dict(mode=mode,crash=dates[t0],stock_id=codes[s],name=m.name[codes[s]],industry=m.industry[codes[s]],entry_date=dates[u],exit_date=dates[last],net_pct=r*100))
    return pd.DataFrame(ev),pd.DataFrame(rows)
def verify(tr):
    """Prices come from SQL, not from the arrays used by the study."""
    keys=pd.concat([tr[['stock_id','entry_date']].set_axis(['s','d'],axis=1),tr[['stock_id','exit_date']].set_axis(['s','d'],axis=1)]).drop_duplicates()
    want=','.join(f"('{s}',date '{d}')" for s,d in keys.itertuples(index=False))
    p=pull(f"""select k.s,k.d,p.trade_date,p.open*p.adj_factor o,p.close*p.adj_factor c from (values {want}) k(s,d)
        join lateral (select * from price_daily p where p.stock_id=k.s and p.trade_date<=k.d order by trade_date desc limit 1) p on true""",dtype={'s':int}).set_index(['s','d'])
    for r in tr.itertuples():
        a,b=p.loc[(r.stock_id,r.entry_date)],p.loc[(r.stock_id,r.exit_date)]
        assert a.trade_date==r.entry_date,(r.stock_id,r.entry_date)
        assert abs(((b.c/a.o)*.999/1.001-1.006)*100-r.net_pct)<.02,(r.stock_id,r.net_pct)
    return len(tr)
def loo(mode):
    S=MODES[mode];X={t:factors(t) for t in S};out=[]
    names=[r for r in RULES if all(X[t][RULES[r][0]].notna().mean()>.6 for t in S)];sets=[(r,) for r in names]+list(combinations(names,2))
    F={t:forward(np.arange(len(codes)),t,360) for t in S};T={s:[stat(F[t][chosen(X[t],s)])[1:3] for t in S] for s in sets}
    for k,t in enumerate(E):
        rest=[j for j in range(len(S)) if j!=k];sc={s:(np.mean([v[j][0] for j in rest]),np.mean([v[j][1] for j in rest])) for s,v in T.items()}
        ok2=[s for s in sc if sc[s][1]>=50] or list(sc);b=max(ok2,key=lambda s:sc[s]);out.append(dict(mode=mode,left_out=dates[t],chosen='＋'.join(b),others_win=sc[b][0],others_mean=sc[b][1],win=T[b][k][0],mean=T[b][k][1]))
    print(mode,'共',len(sets),'種；平均達標',sum(np.mean([a for a,_ in v])>=80 and np.mean([m for _,m in v])>=50 for v in T.values()),'；每次都達標',sum(all(a>=80 and m>=50 for a,m in v) for v in T.values()))
    return out
def near():
    out=[]
    for mode,S in MODES.items():
        X={t:factors(t) for t in S}
        for k in (10,15,20,30,50):
            for H in (240,300,360,420,480):
                v=[stat(forward(chosen(X[t],RULE,k),t,H)) for t in S];out.append(dict(mode=mode,stocks=k,hold=H,win=np.mean([a[1] for a in v]),mean=np.mean([a[2] for a in v]),worst_event_win=min(a[1] for a in v),worst_event_mean=min(a[2] for a in v)))
    return out
if __name__=='__main__':
    part=sys.argv[1] if len(sys.argv)>1 else 'trades'
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',230);pd.set_option('display.max_columns',30)
    if part=='trades':
        ev,tr=trades();print('SQL 逐筆核對',verify(tr));ev.to_csv(OUT/'events.csv',**SAVE);tr.to_csv(OUT/'basket_trades.csv',**SAVE)
        b=pd.read_csv(OUT/'bear_2008.csv');print(ev.round(1).to_string(index=False));z=ev[ev.hold==360].groupby('mode')[['win','mean','pool_win','pool_mean']].mean();print(z.round(1).to_string());print(b.to_string(index=False))
    if part=='loo':z=pd.DataFrame(loo('觸發就買')+loo('站上60日線'));z.to_csv(OUT/'leave_one_out.csv',**SAVE);print(z.round(0).to_string(index=False));print(z.groupby('mode')[['win','mean']].mean().round(1).to_string())
    if part=='near':z=pd.DataFrame(near());z.to_csv(OUT/'neighbours.csv',**SAVE);print(z[z['mode']=='站上60日線'].assign(r=lambda q:q.win.round(0).astype(int).astype(str)+'% '+q['mean'].round(0).astype(int).astype(str)+'%').pivot(index='stocks',columns='hold',values='r').to_string())
