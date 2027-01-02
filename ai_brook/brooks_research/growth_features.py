"""Build daily features as of each signal in the prior B2/B3 snapshot."""
import sys,os
from signals import *
repo=Path(os.environ.get('STOCK_ROOT') or Path(__file__).resolve().parents[2])
sys.dont_write_bytecode=True
sys.path.insert(0,str(repo/'stockselect/backend'))
from app.services import wave_cost, main_cost
def build_costs(d):
    net=np.full((len(codes),len(dates),3),np.nan)
    di=pd.Index(dates)
    for chunk in pd.read_csv(cache/'flows.csv',chunksize=150000):
        idx=di.get_indexer(chunk.trade_date)
        valid=idx>=0
        net[np.searchsorted(codes,chunk.stock_id.to_numpy()[valid]),idx[valid]]=chunk[['trust_net','foreign_net','foreign_dealer_net']].to_numpy()[valid]
    ratios={}
    for row in pd.read_csv(cache/'ratios.csv').itertuples():
        g=ratios.setdefault(row.stock_id,{})
        g[row.action_date]=g.get(row.action_date,1)*row.share_ratio
    exact=main_cost.read(ids=[str(x) for x in d.stock_id.unique()],history=True)
    records=[]
    for i,x in d.groupby('i'):
        sid=int(codes[i])
        last=int(x.t.max())
        seq=[]
        main={p['date']:p for p in exact.get(str(sid),[])}
        for j in np.flatnonzero(np.isfinite(bars[i,3,:last+1])):
            o,h,l,c,v,a,f=bars[i,:,j]
            trust,foreign,fd=net[i,j]
            seq.append((dates[j],o,h,l,c,o*f,h*f,l*f,c*f,v,a,trust,foreign,fd))
        keys=('trade_date','open','high','low','close','adj_open','adj_high','adj_low','adj_close','volume','amount','trust_net','foreign_net','foreign_dealer_net')
        pts=wave_cost.compute_series((dict(zip(keys,vals)) for vals in seq),ratios.get(sid))
        points={q['date']:q for q in pts}
        for j,day in zip(x.id,x.signal_date):
            q=points[day]
            raw=main.get(day)
            cost=raw['cost'] if raw and raw['days']>=20 and abs(q['close']-raw['close'])<=.005 else None
            records.append([j,q['close'],q['trust_cost'],q['foreign_cost'],q['avwap'],cost])
    frame=pd.DataFrame(records,columns=['id','close','trust_cost','foreign_cost','avwap','main_cost'])
    frame.to_csv(cache/'growth_costs.csv',index=False)
    print('line availability',frame.count(),flush=True)
def revenue(d,delay=0):
    s=pd.read_csv(cache/'sales.csv',parse_dates=['revenue_month','available_date'])
    months=pd.date_range('2014-01-01','2026-05-01',freq='MS')
    v=s.pivot(index='revenue_month',columns='stock_id',values='revenue').reindex(months)
    av=s.pivot(index='revenue_month',columns='stock_id',values='available_date').reindex_like(v)
    valid=av.le(months+pd.DateOffset(months=1,days=14),axis=0)
    v=v.where((v>0)&valid)
    now=pd.to_datetime(d.signal_date)
    month=now.dt.to_period('M')-(1+(now.dt.day<=15).astype(int)+delay)
    r=months.get_indexer(month.dt.to_timestamp())
    k=v.columns.get_indexer(d.stock_id)
    assert r.min()>=17
    def take(x):
        return np.where(k>=0,x.to_numpy()[r,k],np.nan)
    year=100*(v/v.shift(12)-1)
    q=v.rolling(3).sum()
    smooth=100*(q/q.shift(12)-1)
    return pd.DataFrame(dict(id=d.id,report_month=month.astype(str),yoy=take(year),quarter_yoy=take(smooth),
        prior_yoy=take(smooth.shift(3)),accel=take(smooth-smooth.shift(3)),mom_accel=take(year-year.shift(1))))
def prepare(d):
    costs=pd.read_csv(cache/'growth_costs.csv')
    a=d[['id','stock_id','signal_date','t']].merge(costs,on='id',validate='one_to_one')
    for n in [0,1]:
        rev=revenue(a,n)
        if n:rev=rev.rename(columns={k:k+'_lag' for k in rev if k!='id'})
        a=a.merge(rev,on='id',validate='one_to_one')
    ix=a.t.to_numpy()
    for n in (20,60,120,240):
        v=pd.Series(m).rolling(n).mean().to_numpy()
        a[f'ma{n}']=v[ix]
        if n==60:a['ma60_before']=v[ix-20]
    a['twse']=m[ix]
    a['strong']=(a.ma20>a.ma60)&(a.ma60>a.ma120)&(a.ma60>a.ma60_before)&(a.twse>a.ma20)
    a['trend240']=(a.twse>a.ma240)&(a.ma60>a.ma120)
    a.to_pickle(cache/'growth_features.pkl')
    print(a.count(),flush=True)
if __name__=='__main__':
    d=pd.read_pickle(cache/'exit_B2.pkl')
    if '--reuse' not in sys.argv:build_costs(d)
    prepare(d)
