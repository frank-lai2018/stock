"""補上已下市股票與 1992 年起的交易所股價，檢查 H2 與 B80 的結果偏樂觀多少。

用法：python book_delisted.py fetch     下載 2004 年起下市的股票，約 75 分鐘，可中斷續抓
      python book_delisted.py listed    下載仍上市櫃、2010 年以前掛牌的股票 1992 至 2013 年，約 5 小時，可中斷續抓
      python book_delisted.py status    下載進度
"""
import json,re,sys,time,urllib.error,urllib.parse,urllib.request
from pathlib import Path
root=Path(__file__).resolve().parent;BOX=root/'cache/delisted';WAIT=12.5   # 免費額度每小時 300 次
def get(**q):
    """FinMind 公開資料，只送出資料集名稱、股票代號與日期。"""
    r=urllib.request.Request('https://api.finmindtrade.com/api/v4/data?'+urllib.parse.urlencode(q),headers={'User-Agent':'Mozilla/5.0'})
    with urllib.request.urlopen(r,timeout=40) as f:x=json.loads(f.read())
    if x.get('status')!=200:raise RuntimeError(x.get('msg'))
    return x['data']
def names():
    """2004 年起下市的四位數股票。{代號: (下市日, 名稱)}"""
    f=BOX/'_list.json'
    if not f.exists():BOX.mkdir(parents=True,exist_ok=True);f.write_text(json.dumps(get(dataset='TaiwanStockDelisting'),ensure_ascii=False),encoding='utf-8')
    return {x['stock_id']:(x['date'],x['stock_name']) for x in sorted(json.loads(f.read_text(encoding='utf-8')),key=lambda x:x['date']) if re.fullmatch(r'[1-9]\d{3}',x['stock_id']) and x['date']>='2004'}
def listed():
    """仍上市櫃、2010 年以前掛牌的普通股，依掛牌日由早到晚。"""
    import csv
    with open(root/'cache/long_members.csv',encoding='utf-8-sig') as f:return [r['stock_id'] for r in sorted(csv.DictReader(f),key=lambda r:r['list_date'] or '9999') if r['list_date'] and r['list_date']<'2010-01-01']
def fetch(what='delisted',limit=7000):
    """what 為 delisted 或 listed。limit 秒後自行結束，重新執行會接續。"""
    box=BOX if what=='delisted' else root/'cache/listed';box.mkdir(parents=True,exist_ok=True);todo=[s for s in (names() if what=='delisted' else listed()) if not (box/f'{s}.json').exists()];print('待下載',len(todo),flush=True);fail=0;t0=time.time();span=('2000-01-01','2026-12-31') if what=='delisted' else ('1992-01-01','2013-12-31')
    for k,s in enumerate(todo):
        if time.time()-t0>limit:print('時間到，下次接續',flush=True);break
        try:x=get(dataset='TaiwanStockPrice',data_id=s,start_date=span[0],end_date=span[1]);(box/f'{s}.json').write_text(json.dumps(x),encoding='utf-8');fail=0
        except (urllib.error.URLError,RuntimeError,OSError,ValueError) as e:
            fail+=1;print(s,type(e).__name__,str(e)[:120],flush=True)
            if fail>=6:print('連續失敗，停止');break
            time.sleep(300 if '402' in str(e) or 'limit' in str(e).lower() else 60)
        if k%25==0:print(k,s,time.strftime('%H:%M'),flush=True)
        time.sleep(WAIT)
    status()
def status():
    for nm,box,q in (('已下市',BOX,list(names())),('仍上市櫃',root/'cache/listed',listed())):print(nm,sum((box/f'{s}.json').exists() for s in q),'/',len(q),flush=True)
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if sys.argv[1]=='fetch':fetch()
    if sys.argv[1]=='listed':fetch('listed')
    if sys.argv[1]=='status':status()
