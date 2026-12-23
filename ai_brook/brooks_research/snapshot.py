"""Read-only snapshot. Local cache is ignored by Git."""
import os
from pathlib import Path
import psycopg2
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent
target = ROOT/'cache'
target.mkdir(exist_ok=True)
repo=Path(os.environ.get('STOCK_ROOT') or Path(__file__).resolve().parents[2])
dsn=os.getenv('DATABASE_URL') or dotenv_values(repo/'stockselect/backend/.env').get('DATABASE_URL') or dotenv_values(repo/'.env')['DATABASE_URL']
db=psycopg2.connect(dsn,options='-c default_transaction_read_only=on -c statement_timeout=300000',connect_timeout=6)
db.set_session(readonly=True)
with db.cursor() as cur:
    for name,sql in {
      'index':"select trade_date,close from market_index where index_id='TWSE' and trade_date between '2014-01-01' and '2026-12-22' order by trade_date",
      'daily':"""select p.stock_id,trade_date,open,high,low,close,volume,amount,adj_factor
        from price_daily p join stock s using(stock_id)
        where security_type='stock' and market in ('上市','上櫃') and p.stock_id ~ '^[0-9]{4}$'
        and trade_date between '2014-01-01' and '2026-12-22' order by p.stock_id,trade_date"""
    }.items():
        with (target/(name+'.tmp')).open('wb') as f:
            cur.copy_expert(f"COPY ({sql}) TO STDOUT WITH CSV HEADER",f)
        (target/(name+'.tmp')).replace(target/(name+'.csv'))
        print(name,cur.rowcount,flush=True)
db.close()
