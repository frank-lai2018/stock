"""Final figures for the +30% exit: H1 across eras and regimes, C1 per crash, ledgers and benchmarks."""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
import sys
import goal_h1_final as hf
from goal_h1_final import *
def pct_(r):r=r[np.isfinite(r)];return f'{(r>0).mean()*100:.1f}% / {r.mean()*100:+.1f}% (n={len(r)})'
def h1():
    from goal_lib import index,drawdown
    p=full_panel();R=ranks(p);S=R['離高點跌幅小']+R['波動低'];m=picks(p,S,10);r,d,_=score(p,30,0,720);date=p.date;t=p.t.to_numpy();ma=lambda k:pd.Series(index).rolling(k).mean().to_numpy()
    print('H1 每月10檔 漲30%',pct_(r[m]),'｜全部合格股票',pct_(r),'｜停損40%',pct_(score(p,30,40,720)[0][m]));y=pd.DataFrame(dict(y=date[m].str[:4],r=r[m])).dropna().groupby('y').r
    print('2011–2023 各年勝率',y.agg(lambda v:(v>0).mean()*100).round(0).to_dict())
    for a,b,nm in (('2000','2017','2011–16'),('2017','2020','2017–19'),('2020','2030','2020–23')):print('  ',nm,pct_(r[m&(date>=a)&(date<b)]))
    dd=drawdown[t];above=index[t]>ma(240)[t]
    for nm,w in (('大盤距高點10%內',dd<.1),('回落10–20%',(dd>=.1)&(dd<.2)),('回落20%以上',dd>=.2),('站上240日線',above),('低於240日線',~above)):print('  ',nm,pct_(r[m&w]))
    z=pd.read_pickle(cache/'h1_bear.pkl');z=z[(z.rule=='接近高點＋低波動')&(z.tp==30)&(z.days==720)&(z.date<'2011')]
    for sl in (0,40):q=z[z.sl==sl];print('2001–2010',f'停損{sl}',pct_(q.r.to_numpy()),'虧損平均',round(q.r[q.r<=0].mean()*100,1),'最差',round(q.r.min()*100,1))
    print('2001–2010 各年勝率',z[z.sl==0].groupby(z.date.str[:4]).r.agg(lambda v:(v>0).mean()*100).round(0).to_dict())
    hf.TPX=30;x=ledger(p,S,30,20);print('H1 帳本 SQL 核對',hf.verify(x));x.drop(columns=['t','i','u','end','path']).to_csv(OUT/'h1_trades.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    f=lambda v:f"{len(v)} 筆 勝率 {(v.net_pct>0).mean()*100:.1f}% 均值 {v.net_pct.mean():+.1f}% 獲利均 {v.net_pct[v.net_pct>0].mean():+.1f}% 虧損均 {v.net_pct[v.net_pct<=0].mean():+.1f}% 最差 {v.net_pct.min():+.1f}% 天數 {v.sessions.mean():.0f}";print('已結束',f(x[x.status!='未平倉']));print('含未平倉',f(x),x.status.value_counts().to_dict())
    from goal_snapshot import pull
    e=pull("select trade_date,close*adj_factor c from price_daily where stock_id='0050' and trade_date>='2010-12-31' order by 1").set_index('trade_date').c
    for s0 in ('2011-01-01','2016-01-01'):
        a=int(np.searchsorted(dates,s0));q=x if s0<'2012' else ledger(p,S,30,20,s0);nav,c,mdd=account(q,20,a);b=e[e.index>=s0]/e[e.index<s0].iloc[-1];yr=(pd.Timestamp(b.index[-1])-pd.Timestamp(s0)).days/365.25
        print(s0,f'H1 年化 {c:.1f}% 回撤 {mdd:.1f}% ｜ 0050 含息 年化 {(b.iloc[-1]**(1/yr)-1)*100:.1f}% 回撤 {(b/b.cummax()-1).min()*100:.1f}%')
    q=p[(p.t==p.t.max())].assign(s=S[p.t==p.t.max()]).nlargest(10,'s');print('名單預覽',dates[p.t.max()],[(int(codes[i]),NAMES.get(int(codes[i]))) for i in q.i])
def c1():
    import goal_c1 as c;c.K=('limit',.3,0);c.CAP=720
    tr,_=c.ledger();tr['reason']=tr.reason.replace({'翻倍':'達標'});n_=0
    tr.loc[(tr.net_pct>28.5)&(tr.sessions<720),'reason']='達標'
    from goal_snapshot import pull
    for r in tr[tr.signal>'2010'].itertuples():
        q=pull(f"select trade_date,open*adj_factor o,high*adj_factor h,close*adj_factor c from price_daily where stock_id='{r.stock_id}' and trade_date between '{r.entry_date}' and '{r.exit_date}' order by 1")
        if q.trade_date[0]!=r.entry_date:continue
        e=q.o[0]
        if r.reason=='達標':assert q.h.iloc[-1]>=1.3*e*(1-1e-6) and (q.h.iloc[:-1]<1.3*e*(1+1e-6)).all(),r;v=1.3
        else:assert (q.h<1.3*e*(1+1e-6)).all(),r;v=q.c.iloc[-1]/e
        assert abs((v*.999/1.001-1.006)*100-r.net_pct)<.05,r;n_+=1
    tr.to_csv(OUT/'c1_trades_30.csv',index=False,encoding='utf-8-sig',float_format='%.4f');g=tr.groupby('signal').agg(勝率=('net_pct',lambda v:(v>0).mean()*100),均值=('net_pct','mean'),最差=('net_pct','min'),天數=('sessions','mean'));print('C1 漲30% SQL 核對',n_);print(g.round(1).to_string());print('合計',len(tr),(tr.net_pct>0).mean()*100,tr.net_pct.mean(),'虧損均',tr.net_pct[tr.net_pct<=0].mean(),tr.reason.value_counts().to_dict())
if __name__=='__main__':{'h1':h1,'c1':c1}[sys.argv[1]]()
