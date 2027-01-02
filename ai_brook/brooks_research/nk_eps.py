"""第一百零一階段：不看型態，只買有賺錢（EPS 大於 0）、股價在一年高附近的領先電子股。規則見 goal80/protocol.md 的亥之一百零一。

用法：python nk_eps.py build | run 樣本 [電子|傳產] | show [組…] | shape [組…] | fetch [秒數] | status　樣本為 台股90、台股old、台股new、上櫃
build 整理每季獲利與公布日，run 算出每種名單的進出與帳戶，show 列出結果；只寫「挑選」時不會顯示驗證樣本，包含「驗證二」才會存檔。shape 看型態突破加上獲利條件的差別。
EPS 來自資料庫的 fundamentals_quarterly（2010 年第一季起，不含已下市公司）。fetch 從 FinMind 補更早的與已下市公司的，每小時約 290 檔，可中斷續抓，只送出資料集名稱、股票代號與日期。
"""
import json,sys,time
NKE=sys.argv[1:];sys.argv=['x.py','_']
from nk_panic import *
OUT=Path(__file__).resolve().parent/'goal80';BOX=cache/'income';KEEP=('EPS','IncomeAfterTax','Revenue','OperatingIncome');WAIT=12.5;FRESH=300;KEEPN=42   # 最後 42 個交易日的訊號還沒抱滿 40 日，不列入統計
# ---------- 獲利資料 ----------
def due(p):
    """每一季財報最晚要公布的日期。2012 年以前的期限較長。"""
    y,m=int(p[:4]),p[5:7];old=y<=2012;return {'03':f'{y}-05-15','06':f'{y}-08-31' if old else f'{y}-08-14','09':f'{y}-11-15' if old else f'{y}-11-14','12':f'{y+1}-04-30' if old else f'{y+1}-03-31'}[m]
def build():
    """每一檔每一季：公布日、單季稅後淨利（沒有就用 EPS）與近四季合計。資料庫優先，缺的用 FinMind。"""
    from goal_snapshot import pull
    a=pull("select stock_id c,period_date::text p,available_date::text d,coalesce(net_income::float8,eps::float8) v,eps::float8 eps from fundamentals_quarterly where eps is not null order by 1,2",dtype={'c':str});b=a.p.map(due);a['d']=a.d.where(a.d>=b,b);R=[]
    for g in (BOX.glob('*.json') if BOX.exists() else ()):
        x=json.loads(g.read_text(encoding='utf-8'));e={d:v for d,t,v,_ in x if t=='EPS'};w={d:v for d,t,v,_ in x if t=='IncomeAfterTax'};R+=[(g.stem,d,due(d),w.get(d,e[d]),e[d]) for d in sorted(e) if d[5:7] in ('03','06','09','12')]
    b=pd.DataFrame(R,columns=['c','p','d','v','eps']);k=set(zip(a.c,a.p));b=b[[q not in k for q in zip(b.c,b.p)]] if len(b) else b;x=pd.concat([a,b],ignore_index=True).sort_values(['c','p']).reset_index(drop=True);q=pd.PeriodIndex(x.p,freq='Q');x['q']=q.year*4+q.quarter;g=x.groupby('c');x['ttm']=np.where(x.q-g.q.shift(3)==3,g.v.rolling(4).sum().reset_index(level=0,drop=True),np.nan);x.to_pickle(cache/'earnings.pkl');return x
class Earn(Panic):
    """加上每天已經公布的最近一季與近四季獲利。沒有資料，或最近一季太舊，為 NaN。"""
    def __init__(s,nm,who=('半導體','其他電子')):
        super().__init__(nm,who);s.q=np.full((s.S,s.n),np.nan,'float32');s.y=s.q.copy();row={c:i for i,c in enumerate(s.codes)};D=s.dates;x=pd.read_pickle(cache/'earnings.pkl');x=x[x.c.isin(row)];end=(pd.to_datetime(x.p)+pd.Timedelta(days=FRESH)).dt.strftime('%Y-%m-%d')
        for c,a,b,v,t in zip(x.c,np.searchsorted(D,x.d.to_numpy(str)),np.searchsorted(D,end.to_numpy(str)),np.sign(x.v),np.sign(x.ttm)):i=row[c];s.q[i,a:],s.y[i,a:]=np.nan,np.nan;s.q[i,a:b],s.y[i,a:b]=v,t
        ix=pd.Series(taiex()).astype(float);s.dd=(ix/ix.rolling(60).max()-1).reindex(D).ffill().to_numpy();s.half=s.C/lag(s.C,120)-1;s.memo={};s.base=s.use&(np.arange(s.n)>=250)&(np.arange(s.n)<s.n-KEEPN);s.weekly=np.zeros(s.n,bool);s.weekly[s.week]=True
    def result(s,t,T,N,i=None):
        """t 隔天買，每一檔合格又買得到的股票的淨報酬與出場日。給 i 時只算這幾檔，不算當天平均。"""
        if i is not None:i=i[s.can[i,t+1]];a=np.full(s.S,np.nan);b=np.zeros(s.S,int);a[i],b[i]=s.leave(i,t,T,N) if len(i) else (np.nan,0);return a,b,np.nan,np.nan
        k=(t,T,N)
        if k not in s.memo:i=np.flatnonzero(s.ok[:,t]&s.can[:,t+1]);r,y=s.leave(i,t,T,N);a=np.full(s.S,np.nan);b=np.zeros(s.S,int);a[i],b[i]=r,y;s.memo[k]=(a,b,np.nanmean(a) if len(i) else np.nan,(r>0).mean() if len(i) else np.nan)
        return s.memo[k]
    def pick(s,t,k=5,who='賺錢',near=.95,rank='一年',cap=9.):
        m=s.ok[:,t]&(s.F['近高'][:,t]>=near)&(s.F['波動'][:,t]<=cap);m&={'賺錢':s.q[:,t]>0,'虧損':s.q[:,t]<=0,'近四季賺錢':s.y[:,t]>0,'不看':True,'有資料':np.isfinite(s.q[:,t])}[who];i=np.flatnonzero(m);v=(s.F['一年'] if rank=='一年' else s.half)[i,t];return i[np.argsort(-np.nan_to_num(v,nan=-9),kind='stable')][:k]
def account(s,lo,hi,slots,allow=None,pick=None):
    """資金分成 slots 份，每天照名單補滿空位，隔天開盤買。訊號算到資料最後一天，還沒出場的用收盤價計算。回傳淨值。"""
    T,N=WAYE;n=s.n;d=np.flatnonzero((s.dates>=lo)&(s.dates<hi));a,b=max(d[0],250),d[-1];cash=1.;hold={};nav=[];plan=[];pick=pick or s.pick
    for t in range(a,b+1):
        for i,amt in plan:
            if s.can[i,t] and cash>1e-9:r,y=s.leave(np.array([i]),t-1,T,N);y=int(y[0]);amt=min(amt,cash);cash-=amt;hold[i]=(amt,float(s.O[i,t]),n+9 if y==n-1 and n-1-t<N else y,float(r[0]))
        plan=[]
        for i in [i for i,v in hold.items() if v[2]==t]:v=hold.pop(i);cash+=v[0]*(1+v[3])
        val=cash+sum(v[0]*float(s.C[i,t])/v[1]*.994 for i,v in hold.items());nav.append(val)
        if t+1<=b and s.use[t] and len(hold)<slots and (allow is None or s.allow[t]==allow):plan=[(int(i),val/slots) for i in pick(t,k=2*slots) if int(i) not in hold][:slots-len(hold)]
    return pd.Series(nav,index=s.dates[a:b+1])
def rate(v):
    """年化與最大回撤（%）。"""
    y=(pd.Timestamp(v.index[-1])-pd.Timestamp(v.index[0])).days/365.25;return dict(年化=(v.iloc[-1]**(1/y)-1)*100,最大回撤=(v/v.cummax()-1).min()*100)
WAYE=(.08,40);RULE={'主規則':{},'主規則，指數拉回 2% 以上才買':dict(dip=-.02),'不看 EPS':dict(who='不看'),'不看 EPS，但要有資料':dict(who='有資料'),'近四季合計賺錢':dict(who='近四季賺錢'),'只買虧損公司':dict(who='虧損'),'主規則，大盤不允許時':dict(allow=False),'每天最多 3 檔':dict(k=3),'每天最多 10 檔':dict(k=10),'一年高 10% 以內':dict(near=.90),'一年高 2% 以內':dict(near=.98),'用半年漲幅排序':dict(rank='半年'),'波動 3% 以下':dict(cap=.03),'每週看一次':dict(weekly=True),'淨賺 5%，最多 20 日':dict(way=(.05,20)),'淨賺 6%，最多 30 日':dict(way=(.06,30)),'淨賺 8%，最多 20 日':dict(way=(.08,20)),'淨賺 10%，最多 40 日':dict(way=(.10,40)),'抱 20 日':dict(way=(None,20))}
def trades(s,dip=None,allow=True,weekly=False,way=WAYE,**kw):
    """每天收盤選股，隔天開盤買。同一檔還抱著就不重複買。"""
    days=np.flatnonzero(s.base&(s.allow==allow)&(s.dd<dip if dip is not None else True)&(s.weekly if weekly else True));busy={};R=[]
    for t in days:
        p=s.pick(t,**kw)
        if not len(p):continue
        r,y,m,w=s.result(t,*way,None if way in (WAYE,(None,20)) else p)
        for i in p:
            if np.isfinite(r[i]) and busy.get(i,-1)<=t:busy[i]=y[i];R.append((t,i,r[i],y[i]-t-1,m,w))
    x=pd.DataFrame(R,columns=['t','i','r','hold','m','w']);x['日期']=s.dates[x.t];x['代號']=s.codes[x.i];x['組']=s.era[x.t];x['樣本']=s.nm;return x
def run5(nm,only=None):
    o={}
    for g,who in (('電子',('半導體','其他電子')),('傳產',('傳產',))):
        if (nm=='上櫃' and g=='傳產') or (only and g!=only):continue
        s=Earn(nm,who)
        for lab,kw in RULE.items():
            if g=='傳產' and lab not in ('主規則','不看 EPS','只買虧損公司','主規則，指數拉回 2% 以上才買'):continue
            o[g,lab]=trades(s,**kw)
        if g=='電子':
            A=[]
            for lab,lo,hi in SPAN4[nm]:
                lo=max(lo,s.dates[250])
                for who_ in ('賺錢','不看'):
                    if who_=='賺錢' and not np.isfinite(s.q[:,(s.dates>=lo)&(s.dates<hi)]).any():continue
                    for slots in (5,10,20):A.append(dict(期間=lab,名單=who_,檔數=slots,**rate(account(s,lo,hi,slots,True,lambda t,k,w=who_:s.pick(t,k=k,who=w)))))
                n=(s.dates>=lo)&(s.dates<hi);x=s.ix[n];z,m=fact(x/x[0],(pd.Timestamp(s.dates[n][-1])-pd.Timestamp(s.dates[n][0])).days/365.25);A.append(dict(期間=lab,名單='加權指數一直抱（不含息）',年化=z,最大回撤=m))
            o['帳戶']=pd.DataFrame(A);u=s.ok&s.base[None];o['涵蓋']={e:float(np.isfinite(s.q[u&(s.era==e)[None]]).mean()) for e in np.unique(s.era[s.base])}
    pd.to_pickle(o,cache/f"nk_eps_{SAMPLE.index(nm)}{'b' if only=='傳產' else ''}.pkl");return {k:len(v) for k,v in o.items() if k in (('電子','主規則'),('傳產','主規則'))}
def grade(x):
    """單筆勝率、平均、同一天全部電子股的結果，以及依月份重抽的 90% 範圍。"""
    if len(x)<30:return dict(筆數=len(x))
    g=x.groupby(['樣本',x.日期.str[:7]]).r.agg(['sum','size']).to_numpy();z=np.random.default_rng(101).integers(0,len(g),(2000,len(g)));b=g[z,0].sum(1)/g[z,1].sum(1);return dict(筆數=len(x),月數=len(g),勝率=(x.r>0).mean()*100,平均=x.r.mean()*100,賺均=x.r[x.r>0].mean()*100,賠均=x.r[x.r<=0].mean()*100,最差=x.r.min()*100,日中位=x.hold.median(),同日勝率=x.w.mean()*100,同日平均=x.m.mean()*100,平均低=np.percentile(b,5)*100,平均高=np.percentile(b,95)*100)
def show5(only):
    Z=[pd.read_pickle(cache/f'nk_eps_{k}{b}.pkl') for b in ('','b') for k in range(4) if (cache/f'nk_eps_{k}{b}.pkl').exists()];R=[]
    for key in dict.fromkeys(k for z in Z for k in z):
        if not isinstance(key,tuple):continue
        x=pd.concat([z[key] for z in Z if key in z and len(z[key])],ignore_index=True)
        for e in only:R.append(dict(族群=key[0],做法=key[1],組=e,**grade(x[x.組==e])))
    t=pd.DataFrame(R);t['格']=[f'{a:.1f}/{b:+.2f}（{c:.0f}/{d:+.1f}）{int(n)}筆 {h:.0f}日' if n>=30 else '—' for a,b,c,d,n,h in zip(t.勝率,t.平均,t.同日勝率,t.同日平均,t.筆數,t.日中位)];print('單筆勝率/每筆淨賺（同一天全部合格股票）筆數、持有中位');print(t.pivot(index=['族群','做法'],columns='組',values='格').reindex(index=t[['族群','做法']].drop_duplicates().apply(tuple,axis=1),columns=only).to_string());print('有獲利資料的比例',{(k,e):round(v*100,1) for k,z in enumerate(Z) for e,v in z.get('涵蓋',{}).items() if e in only});a=pd.concat([z['帳戶'] for z in Z if '帳戶' in z],ignore_index=True);a=a[[any(str(v).startswith(e) for e in only) for v in a.期間]];print(a.round(1).to_string(index=False))
    if '驗證二' in only:t.drop(columns='格').to_csv(OUT/'nk_eps.csv',index=False,encoding='utf-8-sig',float_format='%.2f');a.to_csv(OUT/'nk_eps_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
    return t
def shape(only):
    """第一百階段的型態突破與好位置，分成賺錢、虧損與沒有獲利資料三種公司。"""
    import nk_shape as z
    e=pd.read_pickle(cache/'earnings.pkl');e['a']=pd.to_datetime(e.d);e=e.sort_values('a');x,y,_=z.everything(only);x['源']='型態';y['源']='沒有型態';x=pd.concat([x,y],ignore_index=True);k=pd.concat([pd.Series(np.load(cache/f'nk_shelf_{j}.npz')['codes'].astype(str)).rename('c').reset_index().assign(nm=n) for j,n in enumerate(SAMPLE)]);x=x.merge(k,left_on=['nm','i'],right_on=['nm','index'],how='left');x['日']=pd.to_datetime(x.date);x=pd.merge_asof(x.sort_values('日'),e[['c','a','p','v']],left_on='日',right_on='a',by='c');x.loc[(x.日-pd.to_datetime(x.p)).dt.days>FRESH,'v']=np.nan
    good=x.allow&(x.ixdd<-.02)&(x.near>=.95);good|=x.源=='沒有型態';R=[]
    for g in ('電子','傳產'):
        for lab,m,w in (('型態完成就買',x.源=='型態','8%/20日'),('好位置，不管有沒有型態',good,'8%/40日')):
            for who,q in (('賺錢',x.v>0),('虧損',x.v<=0),('沒有資料',x.v.isna()),('全部',x.v.isna()|x.v.notna())):
                for e_ in only:
                    v=z.score(x[m&q&(x.group==g)&(x.era==e_)],w);R.append(dict(族群=g,做法=lab,公司=who,出場=w,組=e_,**v))
    t=pd.DataFrame(R);t['格']=[f'{a:.1f}/{b:+.2f} {int(n)}' if n>=30 else '—' for a,b,n in zip(t.勝率,t.平均,t.筆數)];print(t.pivot(index=['族群','做法','公司'],columns='組',values='格').reindex(index=t[['族群','做法','公司']].drop_duplicates().apply(tuple,axis=1),columns=only).to_string())
    if '驗證二' in only:t.drop(columns='格').to_csv(OUT/'nk_eps_shape.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
# ---------- 補資料 ----------
def need():
    """要補的股票：先抓 2011 年後下市的電子股，再抓 1993–2000 年樣本、其他 2010 年以前的電子股，最後是傳產。"""
    from goal_snapshot import pull
    have=set(pull("select distinct stock_id from fundamentals_quarterly",dtype=str).stock_id);A={}
    for k,nm in enumerate(SAMPLE):
        z=np.load(cache/f'nk_shelf_{k}.npz');i=np.unique(pd.read_pickle(cache/f'nk_shape_{k}.pkl').i);c,g=z['codes'].astype(str)[i],z['group'].astype(str)[i];A[nm]={q:set(c[g==q]) for q in ('電子','傳產')}
    f=lambda q:[A['台股new'][q]-have,A['台股90'][q],A['台股old'][q]|A['上櫃'][q]];o=[];[o.extend(sorted(s-set(o))) for q in ('電子','傳產') for s in f(q)];return o
def fetch(limit=7000):
    """limit 秒後自行結束，重新執行會接續。"""
    from book_delisted import get
    import urllib.error
    BOX.mkdir(exist_ok=True);todo=[s for s in need() if not (BOX/f'{s}.json').exists()];print('待下載',len(todo),flush=True);t0=time.time();fail=0
    for k,s in enumerate(todo):
        if time.time()-t0>limit:print('時間到，下次接續',flush=True);break
        try:x=[[r['date'],r['type'],r['value'],r['origin_name']] for r in get(dataset='TaiwanStockFinancialStatements',data_id=s,start_date='1990-01-01',end_date='2026-12-31') if r['type'] in KEEP];(BOX/f'{s}.json').write_text(json.dumps(x,ensure_ascii=False),encoding='utf-8');fail=0
        except (urllib.error.URLError,RuntimeError,OSError,ValueError) as e:
            fail+=1;print(s,type(e).__name__,str(e)[:120],flush=True)
            if fail>=6:print('連續失敗，停止',flush=True);break
            time.sleep(300 if '402' in str(e) or 'limit' in str(e).lower() else 60)
        if k%25==0:print(k,s,time.strftime('%H:%M'),flush=True)
        time.sleep(WAIT)
if __name__=='__main__':
    if not NKE:sys.exit(__doc__)
    table();t0=time.time()
    if NKE[0]=='build':x=build();print('季數',len(x),'檔數',x.c.nunique(),x.p.min(),x.p.max(),'2010 年以前',int((x.p<'2010').sum()))
    if NKE[0]=='run':
        print(NKE[1:],run5(*NKE[1:3]),round(time.time()-t0),'秒',flush=True)
    if NKE[0]=='show':show5(NKE[1:] or ['挑選'])
    if NKE[0]=='shape':shape(NKE[1:] or ['挑選'])
    if NKE[0]=='fetch':fetch(int(NKE[1]) if len(NKE)>1 else 7000)
    if NKE[0]=='status':q=need();print('已下載',sum((BOX/f'{s}.json').exists() for s in q),'/',len(q))
