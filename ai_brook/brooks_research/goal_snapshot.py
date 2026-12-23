"""Read-only 2010-2026 daily snapshot for the 80% win / +50% return feasibility study.

Local cache only. Listed companies in the database all still trade today, so delisted firms are missing.
Usage: python goal_snapshot.py [YYYY-MM-DD]. The published research ends on 2026-12-22; pass a later date
to refresh the stock lists.
"""
import os,io,sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np,pandas as pd,psycopg2
from dotenv import dotenv_values

root=Path(__file__).resolve().parent
cache=root/'cache';cache.mkdir(exist_ok=True)   # a fresh clone has no cache folder
END=os.environ.get('GOAL_END','2026-12-22')   # worker processes inherit the variable
FIELDS=['open','high','low','close','amount','adj_factor']

def connect():
    repo=Path(os.environ.get('STOCK_ROOT') or Path(__file__).resolve().parents[2])
    dsn=os.getenv('DATABASE_URL') or dotenv_values(repo/'stockselect/backend/.env').get('DATABASE_URL') or dotenv_values(repo/'.env')['DATABASE_URL']
    db=psycopg2.connect(dsn,options='-c default_transaction_read_only=on -c statement_timeout=120000',connect_timeout=6)
    db.set_session(readonly=True)
    return db

def pull(sql,**kw):
    db=connect();buf=io.BytesIO()
    with db.cursor() as cur:cur.copy_expert(f'COPY ({sql}) TO STDOUT WITH CSV HEADER',buf)
    db.close();buf.seek(0)
    return pd.read_csv(buf,**kw)

def fill(years):
    codes=np.load(cache/'long_codes.npy');days=pd.Index(np.load(cache/'long_dates.npy',allow_pickle=True))
    out=np.load(cache/'long.npy',mmap_mode='r+');rows=bad=0
    for y in years:
        d=pull(f"""select p.stock_id,trade_date,{','.join('p.'+f for f in FIELDS)} from price_daily p join stock s using(stock_id)
            where security_type='stock' and market in ('上市','上櫃') and p.stock_id ~ '^[0-9]{{4}}$'
            and trade_date between '{y}-01-01' and least(date '{y}-12-31',date '{END}')""",dtype={'stock_id':int,**{f:'float64' for f in FIELDS}})
        a=d[FIELDS].to_numpy();col=days.get_indexer(d.trade_date)
        good=np.isfinite(a).all(axis=1)&(a>0).all(axis=1)&(a[:,1]>=a[:,[0,3]].max(axis=1))&(a[:,2]<=a[:,[0,3]].min(axis=1))&(col>=0)
        out[codes.searchsorted(d.stock_id.to_numpy()[good]),:,col[good]]=a[good]
        rows+=len(d);bad+=int((~good).sum())
    out.flush()
    return rows,bad

def run():
    index=pull(f"select trade_date,close from market_index where index_id='TWSE' and trade_date<='{END}' order by 1")
    members=pull("select stock_id::int stock_id,name,industry,list_date,market from stock where security_type='stock' and market in ('上市','上櫃') and stock_id ~ '^[0-9]{4}$' order by 1")
    assert index.trade_date.is_monotonic_increasing and index.trade_date.is_unique and members.stock_id.is_unique
    index.to_csv(cache/'long_index.csv',index=False);members.to_csv(cache/'long_members.csv',index=False)
    np.save(cache/'long_dates.npy',index.trade_date.to_numpy(dtype=object),allow_pickle=True);np.save(cache/'long_codes.npy',members.stock_id.to_numpy())
    a=np.lib.format.open_memmap(cache/'long.npy',mode='w+',shape=(len(members),len(FIELDS),len(index)),dtype='float32')
    a[:]=np.nan;a.flush();del a
    years=list(range(2010,int(END[:4])+1))
    with ProcessPoolExecutor(3) as pool:got=list(pool.map(fill,[years[k::3] for k in range(3)]))
    a=np.load(cache/'long.npy',mmap_mode='r')
    print('stocks',len(members),'days',len(index),'rows',sum(r for r,_ in got),'removed',sum(b for _,b in got))
    live=np.isfinite(a[:,3]).sum(axis=0);print('stocks trading at each year end:',{index.trade_date[i][:4]:int(live[i]) for i in np.flatnonzero(index.trade_date.str[:4].ne(index.trade_date.str[:4].shift(-1)))})
if __name__=='__main__':
    if len(sys.argv)>1:END=os.environ['GOAL_END']=pd.Timestamp(sys.argv[1]).strftime('%Y-%m-%d')
    run()
