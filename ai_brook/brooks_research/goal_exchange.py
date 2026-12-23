"""Every listed stock on selected dates from the exchanges' public daily tables, including names delisted later.

Two hosts are queried in parallel, one request at a time per host with a pause. Responses are cached.
"""
import json,sys,time,ssl,urllib.request,urllib.parse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import truststore
cache=Path(__file__).resolve().parent/'cache'/'exchange';cache.mkdir(exist_ok=True)
CTX=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
def get(name,url,pause):
    f=cache/(name+'.json')
    if f.exists():return json.loads(f.read_text(encoding='utf-8'))
    for k in range(3):
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
            with urllib.request.urlopen(req,timeout=25,context=CTX) as r:j=json.loads(r.read().decode('utf-8','ignore'))
            f.write_text(json.dumps(j,ensure_ascii=False),encoding='utf-8');time.sleep(pause);return j
        except Exception as e:print('retry',name,str(e)[:80],flush=True);time.sleep(6*(k+1))
    return None
def twse(day,kind):
    d=day.replace('-','')
    if kind=='price':return get(f'twse_price_{d}',f'https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={d}&type=ALLBUT0999&response=json',3.2)
    return get(f'twse_value_{d}',f'https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?date={d}&selectType=ALL&response=json',3.2)
def tpex(day,kind):
    d=urllib.parse.quote(day.replace('-','/'),safe='')
    if kind=='price':return get(f'tpex_price_{day.replace("-","")}',f'https://www.tpex.org.tw/www/zh-tw/afterTrading/otc?date={d}&type=EW&id=&response=json',2.2)
    return get(f'tpex_value_{day.replace("-","")}',f'https://www.tpex.org.tw/www/zh-tw/afterTrading/peQryDate?date={d}&cate=&response=json',2.2)
def fetch(jobs):
    """jobs: list of (day, kind). Returns when both hosts are done."""
    with ThreadPoolExecutor(2) as pool:
        a=pool.submit(lambda:[twse(*j) for j in jobs]);b=pool.submit(lambda:[tpex(*j) for j in jobs]);return a.result(),b.result()
if __name__=='__main__':
    a,b=fetch([(sys.argv[1],'price'),(sys.argv[1],'value')])
    for nm,x in [('twse',a),('tpex',b)]:
        for k in x:
            t=k.get('tables') if k else None
            print(nm,k.get('stat') if k else None,[(z.get('title','')[:34],len(z.get('data') or []),(z.get('fields') or [])[:17]) for z in (t or [k]) if z and (z.get('data'))][:12])
            for z in (t or [k]):
                if z and z.get('data') and len(z['data'])>300:print('   ',z['data'][0][:17])
