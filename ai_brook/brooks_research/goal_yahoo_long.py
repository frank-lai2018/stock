"""Yahoo prices 2000-2013 for currently listed TWSE companies that listed before 2008. Survivors only."""
import json,time,urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
root=Path(__file__).resolve().parent;box=root/'cache/yahoo2013';box.mkdir(exist_ok=True)
def fetch(code):
    f=box/f'{code}.json'
    if f.exists():return 1
    u=f'https://query1.finance.yahoo.com/v8/finance/chart/{code}.TW?period1=946684800&period2=1388448000&interval=1d&events=div%2Csplit'
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=25) as r:f.write_bytes(r.read())
            time.sleep(.25);return 1
        except Exception as e:
            if '404' in str(e):return 0
            time.sleep(3*(k+1))
    return 0
if __name__=='__main__':
    m=pd.read_csv(root/'cache/long_members.csv');want=m[(m.market=='上市')&(m.list_date<'2008-01-01')].stock_id.tolist()
    with ThreadPoolExecutor(3) as pool:print('下載',sum(pool.map(fetch,want)),'/',len(want))
