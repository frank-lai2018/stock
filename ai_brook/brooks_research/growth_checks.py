"""Backtest integrity checks and matched-month resampling of differences vs. original."""
from growth_run import *
from signals import m
def check():
    g=pd.read_pickle(cache/'growth_features.pkl')
    raw=pd.read_csv(cache/'sales.csv')
    db=raw.set_index(['stock_id','revenue_month'])
    assert db.index.is_unique
    for r in g.iloc[::43].itertuples():
        at=pd.Timestamp(r.signal_date)
        month=pd.Timestamp(r.report_month+'-01')
        assert month+pd.DateOffset(months=1,days=15)<=at<month+pd.DateOffset(months=2,days=15)
        def value(offset):
            day=month-pd.DateOffset(months=offset)
            key=(r.stock_id,str(day.date()))
            if key not in db.index:return np.nan
            rev=db.loc[key]
            if rev.revenue<=0 or pd.Timestamp(rev.available_date)>day+pd.DateOffset(months=1,days=14):return np.nan
            return float(rev.revenue)
        def growth(j,n):
            return 100*(sum(value(q) for q in range(j,j+n))/sum(value(q+12) for q in range(j,j+n))-1)
        assert np.allclose([r.yoy,r.accel,r.yoy_lag,r.accel_lag],[growth(0,1),growth(0,3)-growth(3,3),growth(1,1),growth(1,3)-growth(4,3)],equal_nan=True)
        t=r.t
        assert np.isclose(r.ma60_before,m[t-79:t-19].mean()) and np.isclose(r.ma120,m[t-119:t+1].mean())
        assert np.isclose(r.close,bars[r.id//len(dates),3,t])
    s=pd.read_csv(DIR/'summary.csv')
    assert not s.duplicated(KEYS).any()
    old=pd.read_csv(root/'b_exits/summary.csv')
    keys=KEYS[:-1]
    prior=s[s.screen=='original'].set_index(keys)
    common=old.set_index(keys).loc[prior.index]
    for col in ['mean','win','n','wins','mdd','profit_ntd','total']:
        assert np.allclose(prior[col],common[col])
    print('prior portfolios verified',len(prior),'sales check rows',len(g.iloc[::43]))
    index=s.set_index(KEYS)
    statsrows=[]
    for phase in ['test','continuous']:
        z=pd.read_csv(DIR/(phase+'_trades.csv'))
        assert (z.entry_date>z.signal_date).all() and (z.exit_date>=z.entry_date).all()
        assert (z.signal_date<='2026-06-24').all()
        for key,x in z.groupby(KEYS):
            row=index.loc[key]
            assert row.n==len(x) and row.wins==(x.net_pct>0).sum()
            assert abs(row.profit_ntd-x.pnl_ntd.sum())<.51
            assert (x.groupby('stock_id').exit_date.shift().fillna('')<x.entry_date).all()
            assert x.groupby('entry_date').size().max()<=2
            held=np.bincount(dates.searchsorted(x.entry_date),minlength=len(dates)+1)-np.bincount(dates.searchsorted(x.exit_date)+1,minlength=len(dates)+1)
            assert held.cumsum().max()<=10
            if key[-1]=='original':continue
            for tag,passed in [('R',x.yoy>0),('A',x.accel>0),('M',(x.twse>x.ma20)&(x.ma20>x.ma60)&(x.ma60>x.ma120)&(x.ma60>x.ma60_before)),('I',x.close>x.trust_cost),('F',x.close>x.foreign_cost)]:
                if tag in key[-1]:assert passed.all()
        months=pd.period_range('2024-01' if phase=='test' else '2016-01','2026-06',freq='M').astype(str)
        rng=np.random.default_rng(815)
        picks=(rng.integers(len(months),size=(5000,(len(months)+2)//3,1))+np.arange(3))%len(months)
        picks=picks.reshape(5000,-1)[:,:len(months)]
        z['win']=100*(z.net_pct>0)
        for group,data in z.groupby(keys):
            dist={}
            for rule,x in data.groupby('screen'):
                a=x.groupby(x.signal_date.str[:7]).agg(n=('net_pct','size'),win=('win','sum'),net=('net_pct','sum')).reindex(months,fill_value=0).to_numpy()
                b=a[picks].sum(axis=1)
                dist[rule]=b[:,1:]/np.where(b[:,:1]>0,b[:,:1],np.nan)
            for rule,v in dist.items():
                lo,hi=np.nanpercentile(v,[2.5,97.5],axis=0)
                dl,dh=np.nanpercentile(v-dist['original'],[2.5,97.5],axis=0)
                statsrows.append(dict(**dict(zip(keys,group)),screen=rule,win_lo=lo[0],win_hi=hi[0],mean_lo=lo[1],mean_hi=hi[1],delta_win_lo=dl[0],delta_win_hi=dh[0],delta_mean_lo=dl[1],delta_mean_hi=dh[1]))
        print(phase,'portfolio rows',len(z))
    pd.DataFrame(statsrows).to_csv(DIR/'intervals.csv',index=False,encoding='utf-8-sig')
if __name__=='__main__':check()
