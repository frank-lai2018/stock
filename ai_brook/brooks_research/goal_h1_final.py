"""H1 as it would be traded: twenty slots refilled at each month end, valued to the latest close."""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
import sys
from goal_highwin import *
from goal_data import members,codes
NAMES=members.set_index('stock_id').name
def full_panel():
    f=cache/'goal_h1_recent.pkl';p=panel()
    if not f.exists():
        from goal_lib import ok,factors,n
        m=pd.Series(dates).str[:7];extra=[int(k) for k in m.index[m.ne(m.shift(-1))] if p.t.max()<k<n-1]
        x=[]
        for t in extra:g=factors(t);g['t']=t;g['date']=dates[t];x.append(table(np.flatnonzero(ok[:,t]),t).merge(g,on=['i','t'],validate='one_to_one'))
        pd.concat(x).to_pickle(f)
    z=pd.concat([p,pd.read_pickle(f)],ignore_index=True).sort_values(['t','i']).reset_index(drop=True);assert z.t.notna().all() and z.date.notna().all();z['t']=z.t.astype(int);return z
def trade_rows(q,tp,D=720):
    """Finished trades at their real exit; the rest at the last available close."""
    from goal_lib import close,fill,n
    out=[]
    for r in q.itertuples():
        e,u=fill(np.array([r.i]),r.t);k=getattr(r,f'tp{tp}');lim=min(D,r.horizon);hit=k<=lim;j=int(k if hit else lim);path=pd.Series(close[r.i,u[0]:r.t+j+1]).ffill().to_numpy()/e[0];g=1+tp/100 if hit else path[-1]
        out.append(dict(signal=r.date,stock_id=int(codes[r.i]),name=NAMES.get(int(codes[r.i]),''),entry_date=dates[u[0]],exit_date=dates[r.t+j],status='達標' if hit else ('期滿' if r.horizon>=D else '未平倉'),sessions=j,net_pct=(g*.999/1.001-1.006)*100,t=r.t,i=r.i,u=int(u[0]),end=r.t+j,path=path))
    return pd.DataFrame(out)
def ledger(p,S,tp,N,start='2011',D=720):
    held={};pick=[]
    for t,g in p.assign(s=S)[p.date>=start].groupby('t',sort=True):
        held={i:e for i,e in held.items() if e>t};room=N-len(held)
        if room<=0:continue
        for q in g[~g.i.isin(held)].nlargest(room,'s').itertuples():k=getattr(q,f'tp{tp}');held[q.i]=t+(k if k<=min(D,q.horizon) else D);pick.append(q.Index)
    return trade_rows(p.loc[pick],tp,D)
def account(x,N,start):
    n=len(dates);flow=np.zeros(n);gain=0.;seen=start
    for r in x.sort_values('u').itertuples():
        gain+=flow[seen:r.u].sum();seen=r.u;m=r.path*.999/1.001-1.006;m=m.copy();m[-1]=r.net_pct/100;flow[r.u:r.end+1]+=(1+gain)/N*np.diff(m,prepend=0.)
    nav=1+np.cumsum(flow[start:]);yrs=(pd.Timestamp(dates[-1])-pd.Timestamp(dates[start])).days/365.25;return nav,(nav[-1]**(1/yrs)-1)*100,(nav/np.maximum.accumulate(nav)-1).min()*100
def verify(x):
    from goal_snapshot import pull
    n_=0
    for r in x.itertuples():
        q=pull(f"select trade_date,open*adj_factor o,high*adj_factor h,close*adj_factor c from price_daily where stock_id='{r.stock_id}' and trade_date between '{r.entry_date}' and '{r.exit_date}' order by 1");e=q.o[0];g=1+TPX/100
        if r.status=='達標':assert q.h.iloc[-1]>=g*e*(1-1e-6) and (q.h.iloc[:-1]<g*e*(1+1e-6)).all(),r;v=g
        else:assert (q.h<g*e*(1+1e-6)).all(),r;v=q.c.iloc[-1]/e
        assert abs((v*.999/1.001-1.006)*100-r.net_pct)<.05;n_+=1
    return n_
if __name__=='__main__':
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',220);pd.set_option('display.max_columns',30)
    p=full_panel();R=ranks(p);S=R['離高點跌幅小']+R['波動低'];start=int(np.searchsorted(dates,'2011-01-01'));s=lambda v:f"{len(v)} 筆 勝率 {(v.net_pct>0).mean()*100:.1f}% 均值 {v.net_pct.mean():+.1f}% 虧損平均 {v.net_pct[v.net_pct<=0].mean():+.1f}% 最差 {v.net_pct.min():+.1f}% 天數 {v.sessions.mean():.0f}"
    q=p[picks(p,S,10)&(p.date>='2024').to_numpy()];x=trade_rows(q,25);x['half']=x.signal.str[:4]+np.where(x.signal.str[5:7]<'07','上','下');print('每月10檔，2024 年後進場，截至',dates[-1]);print(x.groupby('half').agg(n=('net_pct','size'),已達標=('status',lambda v:(v=='達標').mean()*100),目前勝率=('net_pct',lambda v:(v>0).mean()*100),目前均值=('net_pct','mean')).round(1).to_string());print('合計',s(x))
    idx=pd.read_csv(cache/'long_index.csv').close.to_numpy();b=idx[start:]/idx[start-1];print('指數',f'年化 {(b[-1]**(1/((pd.Timestamp(dates[-1])-pd.Timestamp(dates[start])).days/365.25))-1)*100:.1f}% 最大回撤 {(b/np.maximum.accumulate(b)-1).min()*100:.1f}%')
    for tp in (20,25,30,50):
        for N in (10,20,30):
            x=ledger(p,S,tp,N);done=x[x.status!='未平倉'];nav,c,m=account(x,N,start);print(f'漲{tp}% {N}名額 | 已結束 {s(done)} | 含未平倉 {len(x)} 筆 {(x.net_pct>0).mean()*100:.1f}% {x.net_pct.mean():+.1f}% | 年化 {c:.1f}% 回撤 {m:.1f}%')
    TPX=25;x=ledger(p,S,TPX,20);print('SQL 核對',verify(x),'筆');x.drop(columns=['t','i','u','end','path']).to_csv(OUT/'h1_trades.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    y=x.assign(y=x.signal.str[:4]).groupby('y').agg(n=('net_pct','size'),勝率=('net_pct',lambda v:(v>0).mean()*100),均值=('net_pct','mean')).round(0);print(y.T.to_string());print(x.status.value_counts().to_dict());print(x.nsmallest(5,'net_pct')[['signal','stock_id','name','status','net_pct']].round(1).to_string(index=False))
