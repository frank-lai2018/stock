"""第九十六階段：電子股一起急跌時買跌最多的，短線賣出。規則見 goal80/protocol.md 的亥之九十六。

用法：python nk_panic.py build 樣本… | show [挑選] | more | now　樣本為 台股90、台股old、台股new、上櫃
build 算出每筆進出、等反轉 K 棒的版本、各種變化與帳戶。show 只寫「挑選」時不會顯示驗證樣本。
"""
import sys,time
PAN=sys.argv[1:];sys.argv=['x.py','_']
from nk_pull import *
from nk_book import shapes
WAY={'8%/20日':(.08,20),'抱10日':(None,10),'抱20日':(None,20),'10%/40日':(.10,40),'5%/20日':(.05,20)};MAIN2='8%/20日';TAIL=62
class Panic(Tech):
    """加上每天的急跌比例與書中的看漲型態。"""
    def __init__(s,nm,who=('半導體','其他電子')):
        super().__init__(nm,who);q=np.where(s.live,1,np.nan).astype('float32');s.kind,_=shapes(s.O*q,s.H*q,s.L*q,s.C*q);s.drop={};s.era=np.where(s.dates<'2001','驗證一',np.where(s.dates<'2016','挑選','驗證二')) if nm!='上櫃' else np.full(s.n,'上櫃',object)
    def fall(s,D):
        if D not in s.drop:s.drop[D]=s.C/lag(s.C,D)-1
        return s.drop[D]
    def wide(s,D=3,thr=.09):
        """每天合格電子股中，D 日跌 thr 以上的比例。合格不到 20 檔為 NaN。"""
        n=s.ok.sum(0);return np.where(n>=20,((s.fall(D)<=-thr)&s.ok).sum(0)/np.maximum(n,1),np.nan)
    def days(s,D=3,thr=.09,breadth=.10,allow=True,tail=TAIL):
        w=s.wide(D,thr);g=s.use&(np.arange(s.n)>=250)&(np.arange(s.n)<s.n-tail)&(w>=breadth)
        if allow is not None:g&=s.allow==allow
        return np.flatnonzero(g)
    def choose(s,t,D=3,thr=.09,k=20,how='跌最多'):
        """t 收盤後的名單，已去掉隔天開盤買不到的。"""
        m=s.fall(D)[:,t];i=np.flatnonzero(s.ok[:,t])
        if how=='全部':return i[s.can[i,t+1]]
        i=i[m[i]<=-thr];i=i[np.argsort(m[i],kind='stable')]
        if how=='跌較少':i=i[::-1]
        if how=='隨機':i=np.random.default_rng(t).permutation(i)
        i=i[:k];return i[s.can[i,t+1]]
def ledger(s,E,ways=WAY):
    """E 為 [(名單, 決定日)]。每筆一列，附各種出場的淨報酬與出場日。"""
    R=[]
    for i,t in E:
        if not len(i):continue
        d=dict(樣本=s.nm,組=s.era[t],t=t,日期=s.dates[t],i=i,代號=s.codes[i],跌幅=s.fall(3)[i,t])
        for x,(T,N) in ways.items():d[x],d['出'+x]=s.leave(i,t,T,N)
        R.append(pd.DataFrame(d))
    return pd.concat(R,ignore_index=True) if R else pd.DataFrame()
def wait(s,D,days=5):
    """恐慌日選出的股票，等書中的看漲型態出現（含當天共 6 日）才買。"""
    E={}
    for t in D:
        for i in s.choose(t):
            u=np.flatnonzero(s.kind[i,t:t+days+1])
            if len(u) and s.can[i,t+u[0]+1]:E.setdefault(int(t+u[0]),set()).add(int(i))
    return [(np.array(sorted(v)),u) for u,v in sorted(E.items())]
def bank(s,D,way,lo,hi,slots=20,pick=None,fee=0.):
    """帳戶：資金分成 slots 份，恐慌日用名單依序補滿空位，隔天開盤買。回傳年化、最大回撤、平均在場、買進次數。"""
    T,N=way;days=np.flatnonzero((s.dates>=lo)&(s.dates<hi));a,b=max(days[0],250),days[-1];cash=1.;hold={};nav=[];inn=[];plan=[];S=set(int(t) for t in D);c=0
    for t in range(a,b+1):
        for i,amt in plan:
            if s.can[i,t] and cash>1e-9:r,y=s.leave(np.array([i]),t-1,T,N);amt=min(amt,cash);cash-=amt;hold[i]=(amt,float(s.O[i,t]),int(y[0]),float(r[0])-fee);c+=1
        plan=[]
        for i in [i for i,v in hold.items() if v[2]==t]:v=hold.pop(i);cash+=v[0]*(1+v[3])
        val=cash+sum(v[0]*float(s.C[i,t])/v[1]*.994 for i,v in hold.items());nav.append(val);inn.append(1-cash/val)
        if t in S and t+1<=b and len(hold)<slots:plan=[(int(i),val/slots) for i in (pick or s.choose)(t,k=2*slots) if int(i) not in hold][:slots-len(hold)]
    y=(pd.Timestamp(s.dates[b])-pd.Timestamp(s.dates[a])).days/365.25;z,m=fact(np.array(nav),y);return dict(年化=z,最大回撤=m,在場=np.mean(inn)*100,買進=c,年數=y)
CHANGE={'比例 5%':dict(breadth=.05),'比例 15%':dict(breadth=.15),'比例 20%':dict(breadth=.20),'跌 8%':dict(thr=.08),'跌 10%':dict(thr=.10),'跌 12%':dict(thr=.12),'看 2 日':dict(D=2,thr=.075),'看 5 日':dict(D=5,thr=.12)}
def build2(nm):
    s=Panic(nm);D=s.days();o=dict(主=ledger(s,[(s.choose(t),t) for t in D]),全部=ledger(s,[(s.choose(t,how='全部'),t) for t in D]),等K棒=ledger(s,wait(s,D)),不允許=ledger(s,[(s.choose(t),t) for t in s.days(allow=False)]),沒恐慌=ledger(s,[(s.choose(t),t) for t in np.flatnonzero(s.use&s.allow&(np.arange(s.n)>=250)&(np.arange(s.n)<s.n-TAIL)&(s.wide()<.03))]))
    for lab,k in CHANGE.items():z={q:v for q,v in k.items() if q!='breadth'};o[lab]=ledger(s,[(s.choose(t,**z),t) for t in s.days(**k)])
    o['前 10 檔']=ledger(s,[(s.choose(t,k=10),t) for t in D]);o['急跌的全買']=ledger(s,[(s.choose(t,k=9999),t) for t in D]);o['跌較少的 20 檔']=ledger(s,[(s.choose(t,how='跌較少'),t) for t in D]);o['隨機 20 檔']=ledger(s,[(s.choose(t,how='隨機'),t) for t in D]);A=[]
    for lab,lo,hi in SPAN4[nm]:
        lo=max(lo,s.dates[250])
        for x,w in WAY.items():A.append(dict(期間=lab,出場=x,**bank(s,D,w,lo,hi)))
        n=(s.dates>=lo)&(s.dates<hi);ix=s.ix[n];z,m=fact(ix/ix[0],(pd.Timestamp(s.dates[n][-1])-pd.Timestamp(s.dates[n][0])).days/365.25);A.append(dict(期間=lab,出場='加權指數一直抱（不含息）',年化=z,最大回撤=m,在場=100.))
    w=s.wide();pd.to_pickle(dict(表=o,帳戶=pd.DataFrame(A),比例=pd.DataFrame(dict(日期=s.dates,比例=w,允許=s.allow,使用=s.use,組=s.era,合格=s.ok.sum(0)))),cache/f'nk_panic_{SAMPLE.index(nm)}.pkl');return o['主']
def waves(x,gap=10):
    """相隔超過 gap 個交易日算新的一波。"""
    d=x[['樣本','t']].drop_duplicates().sort_values(['樣本','t']);return ((d.樣本!=d.樣本.shift())|(d.t.diff()>gap)).cumsum().set_axis(pd.MultiIndex.from_frame(d))
def brief(x,ex,single=True):
    if not len(x):return {}
    x=x.sort_values(['樣本','t','i'],kind='stable').reset_index(drop=True);w=waves(x)
    if single:x=x[lone(x,'出'+ex)]
    r=x[ex];b=x.groupby(['樣本','t'])[ex].mean();g=x.groupby(w.reindex(pd.MultiIndex.from_frame(x[['樣本','t']])).to_numpy())[ex].mean();return dict(筆數=len(x),天數=len(b),波數=len(g),勝率=(r>0).mean()*100,平均=r.mean()*100,賺均=r[r>0].mean()*100,賠均=r[r<=0].mean()*100,最差=r.min()*100,日中位=(x['出'+ex]-x.t).median(),每波勝率=(g>0).mean()*100,每波平均=g.mean()*100)
def spread(x,ex,B=2000,seed=96):
    """以一波為單位重抽，算勝率與平均的 90% 範圍。"""
    x=x.sort_values(['樣本','t','i'],kind='stable').reset_index(drop=True);w=waves(x);x=x[lone(x,'出'+ex)];g=w.reindex(pd.MultiIndex.from_frame(x[['樣本','t']])).to_numpy();r=x[ex].to_numpy();u=np.unique(g);S=np.array([(r[g==k].sum(),(r[g==k]>0).sum(),(g==k).sum()) for k in u],float);z=np.random.default_rng(seed).integers(0,len(u),(B,len(u)));t=S[z].sum(1);return np.percentile(t[:,1]/t[:,2]*100,[5,95]),np.percentile(t[:,0]/t[:,2]*100,[5,95])
def load2():
    Z=[pd.read_pickle(cache/f'nk_panic_{k}.pkl') for k in range(4) if (cache/f'nk_panic_{k}.pkl').exists()];K=list(Z[0]['表']);return {k:pd.concat([z['表'][k] for z in Z if len(z['表'][k])],ignore_index=True) for k in K},pd.concat([z['帳戶'] for z in Z],ignore_index=True)
def show2(only):
    T,A=load2();cell=lambda v:f"{v['勝率']:.1f}/{v['平均']:+.1f}（{v['筆數']}筆 {v['波數']}波）" if v else '—';R=[]
    for lab in ('主','全部','等K棒','沒恐慌','不允許'):
        for ex in WAY:R.append(dict(做法={'主':'恐慌日買跌最多 20 檔','全部':'恐慌日買全部電子','等K棒':'等書中看漲型態才買','沒恐慌':'沒恐慌時買急跌股','不允許':'大盤不允許的恐慌日'}[lab],出場=ex,**{g:cell(brief(T[lab][T[lab].組==g],ex)) for g in only}))
    print('單筆勝率/每筆淨賺');print(pd.DataFrame(R).to_string(index=False));R=[]
    for g in only:
        for ex in WAY:x=T['主'][T['主'].組==g];v=brief(x,ex);a,b=spread(x,ex);R.append(dict(組=g,出場=ex,**v,勝率範圍=f'{a[0]:.0f}–{a[1]:.0f}',平均範圍=f'{b[0]:+.1f}–{b[1]:+.1f}'))
    R=pd.DataFrame(R);print('\n主要做法的細節（範圍以一波為單位重抽，90%）');print(R.round(1).to_string(index=False));print('\n帳戶');print((A if len(only)>1 else A[A.期間.str.startswith('挑選')]).round(1).to_string(index=False));return T,A,R
if __name__=='__main__':
    if not PAN:sys.exit(__doc__)
    table();t0=time.time()
    if PAN[0]=='build':
        for nm in PAN[1:]:x=build2(nm);print(nm,'筆數',len(x),round(time.time()-t0),'秒',flush=True)
    if PAN[0]=='show':
        T,A,R=show2(PAN[1:] or G4)
        if not PAN[1:]:R.to_csv(OUT/'nk_panic.csv',index=False,encoding='utf-8-sig',float_format='%.2f');A.to_csv(OUT/'nk_panic_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
    if PAN[0]=='more':   # 變化與逐年
        T,A=load2();R=[]
        for lab in ['主',*CHANGE,'前 10 檔','急跌的全買','跌較少的 20 檔','隨機 20 檔']:
            for ex in ('8%/20日','抱10日','抱20日'):
                for g in G4:v=brief(T[lab][T[lab].組==g],ex);R.append(dict(做法=lab,出場=ex,組=g,**v))
        R=pd.DataFrame(R);R.to_csv(OUT/'nk_panic_more.csv',index=False,encoding='utf-8-sig',float_format='%.2f');R['格']=[f'{a:.0f}/{b:+.1f}（{c:.0f}波）' for a,b,c in zip(R.勝率,R.平均,R.波數)]
        for ex in ('8%/20日','抱10日','抱20日'):print('\n出場',ex);print(R[R.出場==ex].pivot(index='做法',columns='組',values='格').reindex(R.做法.unique())[G4].to_string())
        x=T['主'];x=x[x.樣本!='上櫃'].copy();x['年']=x.日期.str[:4];Y=[dict(年=y,**{ex+k:v for ex in ('8%/20日','抱20日') for k,v in brief(q,ex).items() if k in ('筆數','波數','勝率','平均')}) for y,q in x.groupby('年')];Y=pd.DataFrame(Y);Y.to_csv(OUT/'nk_panic_year.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print('\n逐年');print(Y.round(1).to_string(index=False))
