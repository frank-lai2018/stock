"""第一百零二階段：K 線以外的資料（月營收、法人、融資、外資持股、本益比）對短線選股有沒有用。規則見 goal80/protocol.md 的亥之一百零二。

用法：python nk_data.py prep inst|margin|share|value|volume|revenue | run 電子|傳產 [1|2] | show [組…] | today [日期]
prep 從資料庫抓資料，整理成和股價面板（台股new）同樣排列的矩陣，run 算出各種名單的進出與帳戶，show 列出結果；只寫「挑選」時不會顯示驗證樣本。
today 只讀資料庫，列出最新一天（或指定日期）收盤後的名單與大盤條件。
資料庫的這些資料從 2010 年開始，法人從 2012 年起才完整，都不含已下市公司。
"""
import sys,time
NKD=sys.argv[1:];sys.argv=['x.py','_']
from nk_eps import *
box=lambda k:cache/f'nk_data_{k}.npy'
def frame():
    """要抓的股票與日期：台股new 樣本中的電子與傳產。"""
    z=np.load(cache/'nk_shelf_2.npz');c,g=z['codes'].astype(str),z['group'].astype(str);return c,z['dates'].astype(str),np.isin(g,['電子','傳產'])
def lay(q,cols,names,fill=None):
    """把長表排成（股票, 日期）矩陣存檔。fill='零' 表示從該股第一筆資料起，沒有紀錄的日子算 0；fill='沿用' 表示沿用前一天。"""
    c,d,_=frame();i=pd.Series(np.arange(len(c)),index=c).reindex(q.c).to_numpy();j=np.searchsorted(d,q.d.to_numpy(str));ok=(j<len(d));ok&=d[np.minimum(j,len(d)-1)]==q.d.to_numpy(str);i,j=i[ok].astype(int),j[ok]
    for a,b in zip(cols,names):
        m=np.full((len(c),len(d)),np.nan,'float32');m[i,j]=q[a].to_numpy('float32')[ok]
        if fill=='零':first=np.where(np.isfinite(m).any(1),np.isfinite(m).argmax(1),len(d));m[~np.isfinite(m)&(np.arange(len(d))[None]>=first[:,None])]=0
        if fill=='沿用':m=pd.DataFrame(m.T).ffill(limit=10).to_numpy('float32').T
        np.save(box(b),m)
def prep(what):
    from goal_snapshot import pull
    c,d,use=frame();L="stock_id = any('{"+','.join(c[use])+"}')";T={'c':str};t0=time.time()
    if what=='inst':q=pull(f"select stock_id c,trade_date::text d,foreign_net::float4 f,trust_net::float4 t,dealer_self_net::float4 s from inst_trades where {L}",dtype=T);lay(q,['f','t','s'],['foreign','trust','dealer'],'零')
    if what=='margin':q=pull(f"select stock_id c,trade_date::text d,(margin_balance*1000)::float4 m,(short_balance*1000)::float4 s from margin_trading where {L}",dtype=T);lay(q,['m','s'],['margin','short'],'沿用')
    if what=='share':q=pull(f"select stock_id c,trade_date::text d,foreign_ratio::float4 r,shares_issued::float4 n from shareholding where {L}",dtype=T);lay(q,['r','n'],['fratio','shares'],'沿用')
    if what=='value':q=pull(f"select stock_id c,trade_date::text d,per::float4 p,pbr::float4 b,dividend_yield::float4 y from valuation_daily where {L}",dtype=T);lay(q,['p','b','y'],['per','pbr','yield'],'沿用')
    if what=='volume':q=pull(f"select stock_id c,trade_date::text d,volume::float4 v from price_daily where {L} and trade_date>='2010-01-01'",dtype=T);lay(q,['v'],['volume'],'零')
    if what=='revenue':
        q=pull(f"select stock_id c,revenue_month::text m,available_date::text a,revenue::float8 v from monthly_revenue where {L} order by 1,2",dtype=T);q['k']=q.m.str[:4].astype(int)*12+q.m.str[5:7].astype(int);R=[]
        for s,x in q.groupby('c'):
            v=x.set_index('k').v;v=v.reindex(range(v.index[0],v.index[-1]+1));r3,r12=v.rolling(3).sum(),v.rolling(12).sum();z=pd.DataFrame(dict(y1=v/v.shift(12)-1,y3=r3/r3.shift(12)-1,y12=r12/r12.shift(12)-1,top=(v>=v.rolling(24,min_periods=24).max()).astype(float).where(v.rolling(24).count()>=24)));z['acc']=z.y3-z.y12;z=z.reindex(x.k);z['c']=s;z['a']=x.a.to_numpy();R.append(z)
        z=pd.concat(R);i=pd.Series(np.arange(len(c)),index=c).reindex(z.c).to_numpy().astype(int);j=np.searchsorted(d,z.a.to_numpy(str))
        for f in ('y1','y3','y12','top','acc','age'):
            m=np.full((len(c),len(d)),np.nan,'float32')
            for a,b,v in zip(i,j,z[f] if f!='age' else j):
                if b<len(d):m[a,b:b+45]=v if f!='age' else np.arange(len(m[a,b:b+45]))   # 超過 45 個交易日沒有新營收就當作沒有資料
            np.save(box('rev_'+f),m)
    return len(q),round(time.time()-t0)
# ---------- 選股 ----------
def rolled(m,k):
    """每檔近 k 日合計。當天沒有資料為 NaN。"""
    c=np.nancumsum(np.nan_to_num(m),1);o=np.full_like(m,np.nan);o[:,k:]=c[:,k:]-c[:,:-k];o[~np.isfinite(m)]=np.nan;return o
class Data(Earn):
    """加上法人與營收。每一項都只用當天收盤後已經公布的資料。"""
    def __init__(s,g='電子'):
        super().__init__('台股new',('半導體','其他電子') if g=='電子' else ('傳產',));s.g=g;L=lambda k:np.load(box(k),mmap_mode='r')[s.row].astype('float32');v=L('volume');av=roll(np.nan_to_num(v),20,'mean',15);fr=L('fratio');t=L('trust')
        s.X=dict(近高=s.F['近高'],投信=rolled(t,5)/(av*5),投信10=rolled(t,10)/(av*10),投信20=rolled(t,20)/(av*20),加速=L('rev_acc'),月增=L('rev_y1'),三月增=L('rev_y3'),外資持股=fr-lag(fr,60),動能=s.F['一年'],低波=-s.F['波動']);s.base&=s.dates>='2012';s.era=np.where(s.dates<'2016','挑選','驗證二')
    def pick(s,t,k=5,keys=('近高','投信','加速'),eps=True,near=0.,cap=9.):
        """各項在合格股票中的名次百分位相加，取最高的 k 檔。"""
        i=np.flatnonzero(s.ok[:,t]&((s.q[:,t]>0) if eps else True)&(s.F['近高'][:,t]>=near)&(s.F['波動'][:,t]<=cap))
        for a in keys:i=i[np.isfinite(s.X[a][i,t])]
        if len(i)<20 and not near:return i[:0]
        z=sum((pd.Series(s.X[a][i,t]).rank(pct=True).to_numpy() for a in keys),np.zeros(len(i))) if keys else np.random.default_rng(t).random(len(i));return i[np.argsort(-z,kind='stable')][:k]
KEY3=('近高','投信','加速');PLAN={'主做法：近高＋投信＋營收加速，每天前 5':{},'同上，大盤不允許時':dict(allow=False),'每週前 20':dict(weekly=True,k=20),'每週前 10':dict(weekly=True,k=10),'每天前 3':dict(k=3),'每天前 10':dict(k=10),'不看 EPS':dict(eps=False),'只看近高':dict(keys=('近高',)),'只看投信':dict(keys=('投信',)),'只看營收加速':dict(keys=('加速',)),'近高＋投信':dict(keys=('近高','投信')),'近高＋營收加速':dict(keys=('近高','加速')),'投信看 10 日':dict(keys=('近高','投信10','加速')),'投信看 20 日':dict(keys=('近高','投信20','加速')),'營收改用單月年增率':dict(keys=('近高','投信','月增')),'營收改用三個月年增率':dict(keys=('近高','投信','三月增')),'加上低波動':dict(keys=('近高','低波','投信','加速')),'加上外資持股增加':dict(keys=('近高','投信','加速','外資持股')),'一年高 5% 以內才買':dict(near=.95),'波動 3% 以下':dict(cap=.03),'淨賺 6%，最多 30 日':dict(way=(.06,30)),'淨賺 8%，最多 20 日':dict(way=(.08,20)),'淨賺 10%，最多 40 日':dict(way=(.10,40)),'抱 20 日':dict(way=(None,20)),'抱 40 日':dict(way=(None,40)),'隨機買有賺錢的，每天 5 檔':dict(keys=())}
def run6(g,part=None):
    """part 1 或 2 時只算一半，方便平行。"""
    s=Data(g);o={};K=list(PLAN);K=K if part is None else K[int(part)-1::2]
    for lab in K:o[g,lab]=trades(s,**PLAN[lab])
    if part in (None,'1'):
        A=[];SP=[('挑選','2012','2016'),('驗證二','2016','2099')];
        for e,lo,hi in SP:
            for lab,al in (('大盤允許才買',True),('不管大盤',None)):
                for slots in (5,10,20):A.append(dict(族群=g,組=e,做法=lab,檔數=slots,**rate(account(s,lo,hi,slots,al))))
                A.append(dict(族群=g,組=e,做法=lab+'，隨機買有賺錢的',檔數=10,**rate(account(s,lo,hi,10,al,lambda t,k:s.pick(t,k=k,keys=())))))
            n=(s.dates>=lo)&(s.dates<hi);x=s.ix[n];z,m=fact(x/x[0],(pd.Timestamp(s.dates[n][-1])-pd.Timestamp(s.dates[n][0])).days/365.25);A.append(dict(族群=g,組=e,做法='加權指數一直抱（不含息）',年化=z,最大回撤=m))
        o['帳戶']=pd.DataFrame(A)
    pd.to_pickle(o,cache/f'nk_data_run_{g}_{part or 0}.pkl');return {k[1]:len(v) for k,v in o.items() if isinstance(k,tuple)}
def show6(only):
    Z=[pd.read_pickle(f) for f in sorted(cache.glob('nk_data_run_*.pkl'))];R=[]
    for g in ('電子','傳產'):
        for lab in PLAN:
            x=[z[g,lab] for z in Z if (g,lab) in z]
            if x:R+=[dict(族群=g,做法=lab,組=e,**grade(x[0][x[0].組==e])) for e in only]
    t=pd.DataFrame(R);t['格']=[f'{a:.1f}/{b:+.2f}（{c:.0f}/{d:+.1f}）{int(n)}筆 {h:.0f}日' if n>=30 else '—' for a,b,c,d,n,h in zip(t.勝率,t.平均,t.同日勝率,t.同日平均,t.筆數,t.日中位)];print('單筆勝率/每筆淨賺（同一天全部合格股票）筆數、持有中位');print(t.pivot(index=['族群','做法'],columns='組',values='格').reindex(index=t[['族群','做法']].drop_duplicates().apply(tuple,axis=1),columns=only).to_string());a=pd.concat([z['帳戶'] for z in Z if '帳戶' in z],ignore_index=True);a=a[a.組.isin(only)];print(a.round(1).to_string(index=False))
    if len(only)==2:t.drop(columns='格').to_csv(OUT/'nk_data.csv',index=False,encoding='utf-8-sig',float_format='%.2f');a.to_csv(OUT/'nk_data_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
    return t
# ---------- 每天的名單 ----------
def ranked(as_of=None):
    """用資料庫算出某一天收盤後的分數。條件與研究相同，回傳日期、名單與合格檔數。"""
    from goal_snapshot import pull
    d0=as_of or pull("select max(trade_date)::text d from price_daily where stock_id='2330'").d[0];T={'c':str};q=pull(f"select p.stock_id c,s.name,p.trade_date::text d,p.close::float8*p.adj_factor::float8 k,p.high::float8*p.adj_factor::float8 h,p.close::float8 raw,p.volume::float8 v,p.amount::float8 a from price_daily p join stock s using(stock_id) where s.security_type='stock' and s.market in ('上市','上櫃') and p.stock_id ~ '^[1-9][0-9]{{3}}$' and p.close>0 and p.trade_date between '{d0}'::date-420 and '{d0}'",dtype=T);n=q.groupby('d').size();D=n.index[n>=.5*n.median()][-251:];assert D[-1]==d0,'這一天沒有股價';name=q.drop_duplicates('c').set_index('c').name;f=lambda x:q.pivot(index='c',columns='d',values=x).reindex(columns=D);C,H,R,V,A=f('k'),f('h'),f('raw'),f('v').fillna(0),f('a').fillna(0);last=C.ffill(axis=1);live=C.notna();g=groups(C.index.to_numpy(str))
    ok=(live.iloc[:,-250:].sum(1)>=245)&(A.iloc[:,-20:].mean(1)>=2e7)&(R.iloc[:,-1]>=10)&live.iloc[:,-1]&~((last/last.shift(axis=1)-1).abs()>.105).iloc[:,-60:].any(axis=1)&np.isin(g,['半導體','其他電子']);c=ok.index[ok];L="stock_id = any('{"+','.join(c)+"}')"
    e=pull(f"select distinct on (stock_id) stock_id c,period_date::text p,coalesce(net_income::float8,eps::float8) v,eps::float8 eps from fundamentals_quarterly where {L} and eps is not null and available_date<='{d0}' order by stock_id,period_date desc",dtype=T).set_index('c');e=e[(pd.Timestamp(d0)-pd.to_datetime(e.p)).dt.days<FRESH];t=pull(f"select stock_id c,trade_date::text d,trust_net::float8 t from inst_trades where {L} and trade_date between '{D[-5]}' and '{d0}'",dtype=T);assert (t.d==d0).any(),'這一天的法人資料還沒進資料庫';t=t.groupby('c').t.sum();m=pull(f"select stock_id c,revenue_month::text m,available_date::text a,revenue::float8 v from monthly_revenue where {L} and available_date<='{d0}' and revenue_month>='{d0}'::date-1200",dtype=T);z={}
    for k,x in m.groupby('c'):
        x=x.set_index(x.m.str[:4].astype(int)*12+x.m.str[5:7].astype(int));j=x.index.max()
        if np.searchsorted(D,d0)-np.searchsorted(D,x.a[j])>=45:continue
        try:w=lambda b,y:sum(x.v[b-i] for i in range(y));z[k]=(w(j,3)/w(j-12,3)-1)-(w(j,12)/w(j-12,12)-1)
        except (KeyError,ZeroDivisionError):pass
    x=pd.DataFrame(dict(名稱=name,收盤=R.iloc[:,-1],近高=last.iloc[:,-1]/H.where(live,last).iloc[:,-250:].max(axis=1),投信=t.reindex(c).fillna(0)/(V.iloc[:,-20:].mean(axis=1)*5),加速=pd.Series(z,dtype=float),EPS=e.eps,淨利=e.v)).reindex(c);x=x[(x.淨利>0)&x[list(KEY3)].notna().all(axis=1)];x['分數']=sum(x[k].astype('float32').rank(pct=True) for k in KEY3);return d0,x.sort_values('分數',ascending=False,kind='stable'),len(x)
def today(as_of=None):
    import nk_shape as z
    d0,x,n=ranked(as_of);from goal_snapshot import pull
    ix=z.taiex();q=pull(f"select trade_date::text d,close::float8 c from market_index where index_id='TWSE' and close>0 and trade_date<='{d0}' order by 1").set_index('d').c;ix=pd.concat([ix[ix.index<=d0],q[q.index>ix.index[-1]]]);p=z.phase(ix)[-1];print(f'{d0} 收盤後　加權指數 {ix.iloc[-1]:,.0f}　大盤條件：{"允許" if p in (0,1) else "不允許"}（{z.PHASE[p]}，月底才更新）');print(f'符合條件的電子股 {n} 檔，分數最高的 10 檔。規則只買前 5 檔，手上還有的不重複買：');y=x.head(10);print(pd.DataFrame(dict(代號=y.index,名稱=y.名稱.to_numpy(),收盤=y.收盤.to_numpy(),離一年高=[f'{(v-1)*100:.1f}%' for v in y.近高],投信五日買超占均量=[f'{v*100:.1f}%' for v in y.投信],營收加速=[f'{v*100:+.0f}' for v in y.加速],最近一季EPS=y.EPS.to_numpy(),分數=y.分數.round(2).to_numpy())).to_string(index=False));print('隔天開盤買，盤中漲到買價的 %.3f 倍就賣（扣成本淨賺 8%%），否則第 40 個交易日開盤賣，不停損。'%up_to(.08))
if __name__=='__main__':
    if not NKD:sys.exit(__doc__)
    table();t0=time.time()
    if NKD[0]=='run':print(NKD[1:],run6(*NKD[1:3]),round(time.time()-t0),'秒',flush=True)
    if NKD[0]=='show':show6(NKD[1:] or ['挑選'])
    if NKD[0]=='today':today(*NKD[1:2])
    if NKD[0]=='prep':
        for w in NKD[1:]:print(w,prep(w),'筆／秒',flush=True)
