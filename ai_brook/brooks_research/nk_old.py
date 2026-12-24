"""第一百零二階段的追加驗證：用證交所 2005–2010 年的投信買賣超與當時的月營收，檢驗「接近一年高＋投信買超＋營收加速」。規則見 goal80/protocol.md 的亥之一百零二。

用法：python nk_old.py trust | finmind | status | run | show
trust 每天一次抓證交所的投信買賣超彙總表（含當時還沒下市的公司），finmind 補上市電子股的月營收與季財報。兩者都可中斷續抓，晚上 8 點 50 分以後自動停止，避開每晚 21:20 的更新。
"""
import json,sys,time,urllib.error,urllib.request
NKO=sys.argv[1:];sys.argv=['x.py','_']
from nk_data import *
TRUST,REV=cache/'trust_old',cache/'revenue_old';STOP='20:50'
def late():return STOP<=time.strftime('%H:%M')<'22:30'
def days():
    d=np.load(cache/'nk_shelf_1.npz')['dates'].astype(str);return [x for x in d if '2005-01-01'<=x<'2011']
def trust():
    """證交所 TWT44U，每 4.5 秒一次。連續三次失敗就停止，避免被封鎖。"""
    TRUST.mkdir(exist_ok=True);todo=[d for d in days() if not (TRUST/f'{d}.json').exists()];print('待下載',len(todo),'天',flush=True);bad=0
    for k,d in enumerate(todo):
        if late():print('到停止時間',flush=True);break
        try:
            r=urllib.request.Request(f"https://www.twse.com.tw/rwd/zh/fund/TWT44U?date={d.replace('-','')}&response=json",headers={'User-Agent':'Mozilla/5.0'})
            with urllib.request.urlopen(r,timeout=30) as f:x=json.loads(f.read())
            if x.get('stat')=='OK' and x.get('date')==d.replace('-',''):(TRUST/f'{d}.json').write_text(json.dumps({r[1].strip():int(r[5].replace(',','')) for r in x['data']}),encoding='utf-8')
            else:print(d,x.get('stat'),x.get('date'),flush=True);(TRUST/f'{d}.json').write_text('{}',encoding='utf-8')
            bad=0
        except (urllib.error.URLError,OSError,ValueError) as e:
            bad+=1;print(d,type(e).__name__,str(e)[:100],flush=True)
            if bad>=3:print('連續失敗，停止',flush=True);break
            time.sleep(120)
        if k%100==0:print(k,d,time.strftime('%H:%M'),flush=True)
        time.sleep(4.5)
def codes():
    """台股old 樣本的上市電子股，含 2005 年以後下市的。"""
    z=np.load(cache/'nk_shelf_1.npz');ok=np.load(cache/'nk_shelf_1_elig.npy',mmap_mode='r');d=z['dates'].astype(str);return sorted(z['codes'].astype(str)[(z['group'].astype(str)=='電子')&ok[:,d>='2004-12'].any(1)])
def finmind():
    """月營收先抓，再抓季財報。每小時約 290 次。"""
    from book_delisted import get
    REV.mkdir(exist_ok=True);BOX.mkdir(exist_ok=True);c=codes();todo=[('r',s) for s in c if not (REV/f'{s}.json').exists()]+[('e',s) for s in c if not (BOX/f'{s}.json').exists()];print('待下載',len(todo),flush=True);bad=0
    for k,(w,s) in enumerate(todo):
        if late():print('到停止時間',flush=True);break
        try:
            if w=='r':x=[[r['revenue_year'],r['revenue_month'],r['revenue']] for r in get(dataset='TaiwanStockMonthRevenue',data_id=s,start_date='2001-01-01',end_date='2011-12-31')];(REV/f'{s}.json').write_text(json.dumps(x),encoding='utf-8')
            else:x=[[r['date'],r['type'],r['value'],r['origin_name']] for r in get(dataset='TaiwanStockFinancialStatements',data_id=s,start_date='1990-01-01',end_date='2026-12-31') if r['type'] in KEEP];(BOX/f'{s}.json').write_text(json.dumps(x,ensure_ascii=False),encoding='utf-8')
            bad=0
        except (urllib.error.URLError,RuntimeError,OSError,ValueError) as e:
            bad+=1;print(s,type(e).__name__,str(e)[:120],flush=True)
            if bad>=6:print('連續失敗，停止',flush=True);break
            time.sleep(300 if '402' in str(e) or 'limit' in str(e).lower() else 60)
        if k%25==0:print(k,w,s,time.strftime('%H:%M'),flush=True)
        time.sleep(WAIT)
if __name__=='__main__':
    if not NKO:sys.exit(__doc__)
    if NKO[0]=='trust':trust()
    if NKO[0]=='finmind':finmind()
    if NKO[0]=='status':d,c=days(),codes();print('投信',sum((TRUST/f'{x}.json').exists() for x in d),'/',len(d),'天；營收',sum((REV/f'{s}.json').exists() for s in c),'/',len(c),'；財報',sum((BOX/f'{s}.json').exists() for s in c),'/',len(c))
