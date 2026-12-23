"""Read-only flows, margin, valuation, quarterly and revenue snapshot for the goal study."""
from goal_snapshot import *

PANEL={'inst_trades':['trust_net','foreign_net'],'margin_trading':['margin_balance'],'valuation_daily':['per','pbr','dividend_yield']}
NAMES=[c for v in PANEL.values() for c in v]

def load(job):
    table,years=job
    codes=np.load(cache/'long_codes.npy');days=pd.Index(np.load(cache/'long_dates.npy',allow_pickle=True))
    out=np.load(cache/'long_extra.npy',mmap_mode='r+');cols=PANEL[table];at=[NAMES.index(c) for c in cols];rows=0
    for y in years:
        d=pull(f"select stock_id,trade_date,{','.join(cols)} from {table} where stock_id ~ '^[0-9]{{4}}$' and trade_date between '{y}-01-01' and '{y}-12-31'",dtype={'stock_id':int})
        k=np.minimum(codes.searchsorted(d.stock_id),len(codes)-1);j=days.get_indexer(d.trade_date);good=(codes[k]==d.stock_id.to_numpy())&(j>=0)
        for c,a in zip(cols,at):out[k[good],a,j[good]]=d[c].to_numpy('float32')[good]
        rows+=int(good.sum())
    out.flush()
    return table,rows

def run():
    n,m=len(np.load(cache/'long_codes.npy')),len(np.load(cache/'long_dates.npy',allow_pickle=True))
    a=np.lib.format.open_memmap(cache/'long_extra.npy',mode='w+',shape=(n,len(NAMES),m),dtype='float32');a[:]=np.nan;a.flush();del a
    years=list(range(2010,int(str(np.load(cache/'long_dates.npy',allow_pickle=True)[-1])[:4])+1))
    jobs=[(t,years[k::2]) for t in PANEL for k in range(2)]
    with ProcessPoolExecutor(3) as pool:
        for t,r in pool.map(load,jobs):print(t,r,flush=True)
    q=pull("select stock_id,period_date,available_date,revenue,gross_profit,operating_income,net_income,eps,total_equity,total_liabilities,total_assets,operating_cash_flow from fundamentals_quarterly where stock_id ~ '^[0-9]{4}$' order by 1,2")
    r=pull("select stock_id,revenue_month,revenue,available_date from monthly_revenue where stock_id ~ '^[0-9]{4}$' order by 1,2")
    q.to_pickle(cache/'long_quarter.pkl');r.to_pickle(cache/'long_revenue.pkl')
    print('quarters',len(q),'revenue rows',len(r))
    a=np.load(cache/'long_extra.npy',mmap_mode='r')
    for k,c in enumerate(NAMES):print(c,{y:int(np.isfinite(a[:,k,i]).sum()) for y,i in [('2011',300),('2015',1200),('2020',2500),('2026',m-1)]})
if __name__=='__main__':run()
