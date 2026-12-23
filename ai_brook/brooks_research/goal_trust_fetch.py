"""Daily investment-trust net buying for exchange-listed stocks. Slow on purpose and restartable.

The database has no listed companies in this table before 2012-05-02, only over-the-counter ones.
Usage: python goal_trust_fetch.py [first day] [day after the last] [pause in seconds]
"""
import json,random,sys,time,urllib.request
from pathlib import Path
import pandas as pd
import truststore;truststore.inject_into_ssl()
root=Path(__file__).resolve().parent;out=root/'cache/twse_trust';out.mkdir(exist_ok=True)
first,last,pause=(sys.argv[1:]+['2005-01-01','2012-05-02','2.9'][len(sys.argv)-1:])[:3];days=[d for d in pd.read_csv(root/'cache/index_1997.csv').trade_date if first<=d<last];todo=[d for d in days if not (out/f'{d}.json').exists()];print('交易日',len(days),'待抓',len(todo),flush=True);bad=0
for k,d in enumerate(todo):
    try:
        r=urllib.request.Request(f'https://www.twse.com.tw/rwd/zh/fund/TWT44U?date={d.replace("-","")}&response=json',headers={'User-Agent':'Mozilla/5.0','Accept':'application/json'});j=json.loads(urllib.request.urlopen(r,timeout=30).read().decode('utf-8'))
        if j.get('stat')=='OK':
            y,m,q=d.split('-');assert f'{int(y)-1911:03d}年{m}月{q}日' in j['title'],(d,j['title']);rows=[[a[1].strip(),a[5].replace(',','')] for a in j['data']];(out/f'{d}.json').write_text(json.dumps(rows));bad=0
        else:(out/f'{d}.json').write_text('[]') if '沒有符合條件' in str(j.get('stat')) else None;print(d,j.get('stat'),flush=True)
    except Exception as e:
        bad+=1;print(d,type(e).__name__,str(e)[:80],flush=True);time.sleep(min(300,30*bad))
        if bad>=8:print('連續失敗，停止');sys.exit(1)
    if k%100==99:print(k+1,d,flush=True)
    time.sleep(float(pause)+random.random()*.8)
print('完成',len(list(out.glob('*.json'))))
