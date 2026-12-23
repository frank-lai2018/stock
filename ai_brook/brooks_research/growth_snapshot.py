"""Only institutional flow and published revenues for the existing B signal universe."""
from signals import cache
import pandas as pd
import os,psycopg2
from pathlib import Path
from dotenv import dotenv_values
repo=Path(os.environ.get('STOCK_ROOT') or Path(__file__).resolve().parents[2])
dsn=os.getenv('DATABASE_URL') or dotenv_values(repo/'stockselect/backend/.env').get('DATABASE_URL') or dotenv_values(repo/'.env')['DATABASE_URL']
db=psycopg2.connect(dsn,options='-c default_transaction_read_only=on -c statement_timeout=180000',connect_timeout=6)
db.set_session(readonly=True,isolation_level='REPEATABLE READ')
cur=db.cursor()
ids=pd.read_pickle(cache/'exit_B2.pkl').stock_id.astype(str).unique().tolist()
for k,sql in {
    'sales':"""SELECT stock_id,revenue_month,revenue,available_date FROM monthly_revenue
             WHERE stock_id=ANY(%s) AND revenue_month BETWEEN '2014-01-01' AND '2026-05-01'""",
    'ratios':"""SELECT stock_id,action_date,share_ratio FROM corp_action
             WHERE stock_id=ANY(%s) AND action_date BETWEEN '2014-01-01' AND '2026-06-24'
             AND share_ratio IS NOT NULL AND share_ratio>0 AND share_ratio<>1""",
    'flows':"""SELECT stock_id,trade_date,trust_net,foreign_net,foreign_dealer_net FROM inst_trades
             WHERE stock_id=ANY(%s) AND trade_date BETWEEN '2014-01-01' AND '2026-06-24'"""
}.items():
    with (cache/(k+'.partial')).open('wb') as f:
        cur.copy_expert(cur.mogrify('COPY ('+sql+') TO STDOUT WITH CSV HEADER',(ids,)).decode('utf-8'),f)
    (cache/(k+'.partial')).replace(cache/(k+'.csv'))
    print(k,cur.rowcount,flush=True)
db.close()
