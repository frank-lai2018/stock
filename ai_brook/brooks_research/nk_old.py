"""第一百零二階段的追加驗證：用證交所 2005–2010 年的投信買賣超與當時的月營收，檢驗「接近一年高＋投信買超＋營收加速」。規則見 goal80/protocol.md 的亥之一百零二。

用法：python nk_old.py trust | finmind | status | run | show | stress 舊|新 | year
run 算出每種名單的進出與帳戶（先執行 nk_eps.py build 更新獲利資料），show 列出結果，
stress 檢查晚一天買、買貴、成本加倍與停損（舊為 2005–2010，新為 2012 年以後），year 合併三段期間逐年列出。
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
# ---------- 驗證 ----------
class Old(Earn):
    """2005–2010 年的上市電子股，含已下市公司。投信來自證交所，月營收與季財報來自 FinMind。"""
    pick=Data.pick
    def __init__(s):
        from book_history import LISTED,GONE
        super().__init__('台股old');n=s.n;D=s.dates;row={c:i for i,c in enumerate(s.codes)};day={d:j for j,d in enumerate(D)};v=np.zeros((s.S,n),'float32');t=np.full((s.S,n),np.nan,'float32');a=t.copy()
        for c,i in row.items():
            f=LISTED/f'{c}.json';f=f if f.exists() else GONE/f'{c}.json'
            for x in json.loads(f.read_text(encoding='utf-8')) if f.exists() else ():
                j=day.get(x['date'])
                if j is not None:v[i,j]=x['Trading_Volume']
            f=REV/f'{c}.json'
            if not f.exists():continue
            m={int(y)*12+int(k):float(z) for y,k,z in json.loads(f.read_text(encoding='utf-8'))}
            for k in sorted(m):   # 次月 10 日公布，45 個交易日內有效
                try:w=lambda b,q:sum(m[b-h] for h in range(q));z=(w(k,3)/w(k-12,3)-1)-(w(k,12)/w(k-12,12)-1)
                except (KeyError,ZeroDivisionError):z=np.nan
                y,q=divmod(k,12);y,q=(y,q+1) if q else (y-1,13);y,q=(y+1,q-12) if q>12 else (y,q);j=np.searchsorted(D,f'{y}-{q:02d}-10');a[i,j:j+45]=z
        for d,j in day.items():
            f=TRUST/f'{d}.json'
            if not f.exists():continue
            x=json.loads(f.read_text(encoding='utf-8'))
            if not x:continue
            t[:,j]=0
            for c,z in x.items():
                if c in row:t[row[c],j]=z
        av=roll(v,20,'mean',15);s.X=dict(近高=s.F['近高'],投信=rolled(t,5)/(av*5),加速=a,低波=-s.F['波動'],動能=s.F['一年']);s.base&=D>='2005-02';s.era=np.full(n,'2005–2010',object)
PLAN2={'主做法：近高＋投信＋營收加速，每天前 5':{},'同上，大盤不允許時':dict(allow=False),'只看近高':dict(keys=('近高',)),'只看投信':dict(keys=('投信',)),'只看營收加速':dict(keys=('加速',)),'近高＋投信':dict(keys=('近高','投信')),'近高＋營收加速':dict(keys=('近高','加速')),'不看 EPS':dict(eps=False),'每天前 3':dict(k=3),'每天前 10':dict(k=10),'每週前 20':dict(weekly=True,k=20),'抱 20 日':dict(way=(None,20)),'隨機買有賺錢的，每天 5 檔':dict(keys=())}
def run7():
    s=Old();o={lab:trades(s,**kw) for lab,kw in PLAN2.items()};A=[];SP=(('2005–2010','2005-02','2011'),('2005–2007','2005-02','2008'),('2008–2010','2008','2011'))
    for e,lo,hi in SP:
        for lab,al in (('大盤允許才買',True),('不管大盤',None)):
            for slots in (5,10,20):A.append(dict(期間=e,做法=lab,檔數=slots,**rate(account(s,lo,hi,slots,al))))
            A.append(dict(期間=e,做法=lab+'，隨機買有賺錢的',檔數=10,**rate(account(s,lo,hi,10,al,lambda t,k:s.pick(t,k=k,keys=())))))
        n=(s.dates>=lo)&(s.dates<hi);x=pd.Series(s.ix[n],index=s.dates[n]);A.append(dict(期間=e,做法='加權指數一直抱（不含息）',**rate(x/x.iloc[0])))
    u=s.ok&s.base[None];pd.to_pickle(dict(表=o,帳戶=pd.DataFrame(A),涵蓋={k:float(np.isfinite(v[u]).mean()) for k,v in (('獲利',s.q),('投信',s.X['投信']),('營收',s.X['加速']))}),cache/'nk_old.pkl');return {k:len(v) for k,v in o.items()}
def show7():
    z=pd.read_pickle(cache/'nk_old.pkl');print('有資料的比例',{k:round(v*100,1) for k,v in z['涵蓋'].items()});R=[]
    for lab,x in z['表'].items():
        for e,a,b in (('2005–2010','2005','2011'),('2005–2007','2005','2008'),('2008–2010','2008','2011')):R.append(dict(做法=lab,組=e,**grade(x[(x.日期>=a)&(x.日期<b)])))
    t=pd.DataFrame(R);t['格']=[f'{a:.1f}/{b:+.2f}（{c:.0f}/{d:+.1f}）{int(n)}筆 {h:.0f}日' if n>=30 else '—' for a,b,c,d,n,h in zip(t.勝率,t.平均,t.同日勝率,t.同日平均,t.筆數,t.日中位)];print('單筆勝率/每筆淨賺（同一天全部合格股票）筆數、持有中位');print(t.pivot(index='做法',columns='組',values='格').reindex(index=t.做法.drop_duplicates(),columns=['2005–2010','2005–2007','2008–2010']).to_string());print(z['帳戶'].round(1).to_string(index=False));t.drop(columns='格').to_csv(OUT/'nk_old.csv',index=False,encoding='utf-8-sig',float_format='%.2f');z['帳戶'].to_csv(OUT/'nk_old_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');return t
MAIN3='主做法：近高＋投信＋營收加速，每天前 5'
def stress(which):
    """計算後的穩健度檢查。停損以買價計算，同一天先碰到停損算停損。"""
    s=Old() if which=='舊' else Data('電子');n=s.n;days=np.flatnonzero(s.base&s.allow);g=up_to(.08);R=[];SP=(('2005–2010','2005','2011'),) if which=='舊' else (('2012–2015','2012','2016'),('2016 以後','2016','2099'))
    for lab,delay,slip,cost,stop in (('原做法',0,0,0,None),('晚一天買',1,0,0,None),('買貴 0.5%',0,.005,0,None),('買貴 1%',0,.01,0,None),('成本加倍',0,0,.008,None),*[(f'停損 {round(q*100)}%',0,0,0,q) for q in (.08,.10,.15,.20,.30)]):
        busy={};X=[]
        for t in days:
            b=t+1+delay
            if b>=n-41:continue
            for i in s.pick(t):
                if busy.get(i,-1)>t or not s.can[i,b]:continue
                e=float(s.O[i,b])*(1+slip);p=None
                for u in range(b,min(b+70,n)):
                    if s.stuck[i,u]:continue
                    o,h,l=float(s.O[i,u])/e,float(s.H[i,u])/e,float(s.L[i,u])/e
                    if u-b>=40:p=o;break
                    if stop and l<=1-stop:p=min(o,1-stop) if u>b else 1-stop;break
                    if h>=g:p=max(o,g) if u>b else g;break
                if p is None:p=float(s.C[i,min(b+69,n-1)])/e
                busy[i]=u;X.append((s.dates[t],COST(p)-cost))
        x=pd.DataFrame(X,columns=['d','r'])
        for e,lo,hi in SP:v=x[(x.d>=lo)&(x.d<hi)].r;R.append(dict(變化=lab,期間=e,筆數=len(v),勝率=(v>0).mean()*100,平均=v.mean()*100,最差=v.min()*100))
    t=pd.DataFrame(R);print(t.round(1).to_string(index=False));f=OUT/'nk_old_stress.csv';o=pd.read_csv(f) if f.exists() else t.iloc[:0];o=o[~o.期間.isin(t.期間)];pd.concat([o,t] if len(o) else [t],ignore_index=True).to_csv(f,index=False,encoding='utf-8-sig',float_format='%.2f')
def year():
    Z=[pd.read_pickle(cache/f'nk_data_run_電子_{k}.pkl') for k in (1,2)];x=pd.concat([pd.read_pickle(cache/'nk_old.pkl')['表'][MAIN3],[z['電子',MAIN3] for z in Z if ('電子',MAIN3) in z][0]],ignore_index=True);f=lambda u:dict(筆數=len(u),勝率=(u.r>0).mean()*100,每筆=u.r.mean()*100,同日勝率=u.w.mean()*100,同日每筆=u.m.mean()*100,每筆多賺=(u.r-u.m).mean()*100);t=pd.DataFrame([dict(年=k,**f(u)) for k,u in x.groupby(x.日期.str[:4])]+[dict(年='合計',**f(x))]);print(t.round(1).to_string(index=False));t.to_csv(OUT/'nk_old_year.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
if __name__=='__main__':
    if not NKO:sys.exit(__doc__)
    if NKO[0]=='trust':trust()
    if NKO[0]=='finmind':finmind()
    if NKO[0]=='run':t0=time.time();table();print(run7(),round(time.time()-t0),'秒')
    if NKO[0]=='show':show7()
    if NKO[0]=='stress':stress(NKO[1])
    if NKO[0]=='year':year()
    if NKO[0]=='status':d,c=days(),codes();print('投信',sum((TRUST/f'{x}.json').exists() for x in d),'/',len(d),'天；營收',sum((REV/f'{s}.json').exists() for s in c),'/',len(c),'；財報',sum((BOX/f'{s}.json').exists() for s in c),'/',len(c))
