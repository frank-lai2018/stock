"""第九十六階段：大盤拉回時買強勢電子股的短線做法，並檢驗書中的 K 棒訊號有沒有加分。規則見 goal80/protocol.md 的亥之九十六。

用法：python nk_pull.py build 樣本… | show [挑選] | account 樣本… | now　樣本為 台股90、台股old、台股new、上櫃
build 每週檢查一次，算出每檔合格電子股的特徵與各種出場結果。show 只寫「挑選」時不會顯示驗證樣本。
"""
import sys,time
NKP=sys.argv[1:];sys.argv=['x.py','_']
from book_bar import *
from tw_group import groups
OUT=Path(__file__).resolve().parent/'goal80';SAMPLE=['台股90','台股old','台股new','上櫃'];G4=['挑選','驗證一','驗證二','上櫃']
EXIT={'5%/20日':(.05,20),'6%/20日':(.06,20),'6%/30日':(.06,30),'8%/40日':(.08,40),'抱20日':(None,20)};MAIN='6%/30日';M=70
PICK={'拉回強勢':'一年漲幅名次 − 近 3 日漲幅名次','近高拉回':'接近一年高點名次 − 近 3 日漲幅名次','S1':'低波動＋接近一年高點','全部':'全部合格電子股'}
up_to=lambda T:(1+T+.006)*1.001/.999   # 淨賺 T 需要的價格倍數
def taiex():
    """加權指數收盤，1990 年起。"""
    a=pd.read_csv(cache/'index_1990.csv').set_index('trade_date').close;b=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;return pd.concat([a[a.index<b.index[0]],b]).astype(float)
class Tech:
    """一個樣本的電子股（who 可改成其他族群）。沒有成交的日子用前一天收盤價代替，live 記錄當天有沒有成交。"""
    def __init__(s,nm,who=('半導體','其他電子')):
        p=Panel('otc') if nm=='上櫃' else panel(nm);s.nm=nm;s.dates=p.dates.astype(str)
        if nm=='上櫃':p.ok[np.nanmax(p.last,1)/np.nanmin(p.last,1)>1e5]=False;p.use=(s.dates>='2001-12')&(s.dates<'2011')
        k=np.flatnonzero(np.isin(groups(p.codes),who)&p.ok.any(1));s.row=k;s.codes=p.codes[k].astype(str);s.S,s.n=len(k),len(s.dates);s.live=np.isfinite(p.c[k]);s.C=p.last[k].astype('float32');s.O,s.H,s.L=(np.where(s.live,getattr(p,x)[k],s.C).astype('float32') for x in 'ohl');s.ok,s.can,s.use=p.ok[k],p.can[k],p.use;del p
        pre=lag(s.C);lim=np.where(s.dates<'2015-06-01',.065,.095);s.stuck=~s.live|((s.H==s.L)&(s.O/pre-1<=-lim[None]))   # 賣不掉的日子
        r=s.C/pre-1;s.F={'波動':roll(r,60,'std',50),'近高':s.C/roll(s.H,250,'max',200),'一年':s.C/lag(s.C,250)-1,'三日':s.C/lag(s.C,3)-1};ix=taiex();s.ix=ix.reindex(s.dates).ffill().to_numpy();s.ix20=(ix/ix.shift(20)-1).reindex(s.dates).ffill().to_numpy()
        z=pd.read_pickle(cache/f"bar_state_{0 if nm=='上櫃' else S20.index(nm)}.pkl");good=set(z['good']);mo=np.array([d[:7] for d in s.dates]);end=np.r_[mo[1:]!=mo[:-1],False];cur=None;s.allow=np.zeros(s.n,bool)   # 最後一天不當成月底，月份還沒走完
        for t in range(s.n):cur=mo[t] if end[t] else cur;s.allow[t]=cur in good
        w=pd.to_datetime(s.dates).isocalendar();key=(w.year*100+w.week).to_numpy();s.week=np.flatnonzero(np.r_[key[1:]!=key[:-1],True])
    def rank(s,t):
        """t 收盤時合格的股票，以及三種選法的名次分數（越大越好）。"""
        i=np.flatnonzero(s.ok[:,t]);q={k:pd.Series(v[i,t]).rank(pct=True).to_numpy() for k,v in s.F.items()};return i,{'拉回強勢':q['一年']-q['三日'],'近高拉回':q['近高']-q['三日'],'S1':q['近高']-q['波動']}
    def leave(s,i,t,T,N):
        """t 隔天開盤買，盤中碰到淨賺 T 就賣，否則第 N+1 個交易日開盤賣。回傳淨報酬與出場日。"""
        e=s.O[i,t+1].astype(float);j=np.arange(t+1,min(t+1+M,s.n));O,H,B=s.O[i][:,j]/e[:,None],s.H[i][:,j]/e[:,None],s.stuck[i][:,j];k=np.arange(len(i));late=~B&(np.arange(len(j))[None]>=N);d=np.where(late.any(1),late.argmax(1),len(j)-1);px=np.where(late.any(1),O[k,d],s.C[i,j[-1]]/e)
        if T is not None:g=up_to(T);hit=(H>=g)&~B;f=np.where(hit.any(1),hit.argmax(1),10**6);x=f<d;px=np.where(x,np.where(f==0,g,np.fmax(O[k,np.minimum(f,len(j)-1)],g)),px);d=np.where(x,f,d)
        return COST(px),t+1+d
def top(score,k):return np.argsort(-np.nan_to_num(score,nan=-9.),kind='stable')[:k]
def build(nm):
    s=Tech(nm);ev=pd.read_pickle(cache/f'nk_{SAMPLE.index(nm)}.pkl');ev=ev[ev.group=='電子'];mp=pd.Series(np.arange(s.S),index=s.row);ev['j']=mp.reindex(ev.i).to_numpy();sig={(int(a),int(b)):(int(k),bool(c),bool(d)) for a,b,k,c,d in zip(ev.j,ev.day,ev.kind,ev.d4,ev.book)};R=[]
    for t in s.week:
        if not s.use[t] or t<250 or t+M>=s.n:continue
        i,q=s.rank(t)
        if len(i)<20:continue
        k=20 if len(i)>=40 else 10;d={'t':t,'i':i,'買得到':s.can[i,t+1]}
        for w,v in q.items():a=np.zeros(len(i),int);u=top(v,k);a[u]=np.arange(1,k+1);d[w]=a
        for x,(T,N) in EXIT.items():d[x],y=s.leave(i,t,T,N);d['出'+x]=y.astype('int32')
        a=[sig.get((b,t),(0,False,False)) for b in i];d['型態'],d['順勢'],d['書']=(np.array(v) for v in zip(*a));R.append(pd.DataFrame(d))
    x=pd.concat(R,ignore_index=True);x['日期']=s.dates[x.t];x['允許']=s.allow[x.t];x['指數20']=s.ix20[x.t];x['組']='上櫃' if nm=='上櫃' else np.where(x.日期<'2001','驗證一',np.where(x.日期<'2016','挑選','驗證二'));x['樣本']=nm;x.to_pickle(cache/f'nk_pull_{SAMPLE.index(nm)}.pkl');return x
def lone(x,out):
    """同一檔還抱著就不重複買。x 已依時間排好。"""
    keep=np.zeros(len(x),bool);busy={}
    for q,(n,i,t,y) in enumerate(zip(x.樣本,x.i,x.t,x[out])):
        if busy.get((n,i),-1)<=t:keep[q]=True;busy[(n,i)]=y
    return keep
def table_of(z,who,cond,ex):
    x=z[cond&z.買得到];x=x if who=='全部' else x[x[who]>0];x=x[lone(x,'出'+ex)];r=x[ex];b=x.groupby(['樣本','t'])[ex].mean();h=x['出'+ex]-x.t
    return dict(筆數=len(x),週數=len(b),勝率=(r>0).mean()*100,平均=r.mean()*100,賺均=r[r>0].mean()*100,賠均=r[r<=0].mean()*100,最差=r.min()*100,日中位=h.median(),整籃勝率=(b>0).mean()*100,整籃平均=b.mean()*100) if len(x) else {}
STATE={'允許、指數20日跌':lambda z:z.允許&(z.指數20<=0),'允許、指數20日漲':lambda z:z.允許&(z.指數20>0),'不允許':lambda z:~z.允許}
def show(only):
    z=pd.concat([pd.read_pickle(cache/f'nk_pull_{k}.pkl') for k in range(4) if (cache/f'nk_pull_{k}.pkl').exists()],ignore_index=True);z=z[z.組.isin(only)].sort_values(['樣本','t','i'],kind='stable').reset_index(drop=True);R=[]
    for g in only:
        y=z[z.組==g].reset_index(drop=True)
        for st,f in STATE.items():
            for w in PICK:
                for ex in EXIT:
                    v=table_of(y,w,f(y),ex)
                    if v:R.append(dict(組=g,大盤=st,選法=w,出場=ex,**v))
    t=pd.DataFrame(R);t['格']=[f'{a:.1f}/{b:+.1f}（{n}筆 {d:.0f}日）' for a,b,n,d in zip(t.勝率,t.平均,t.筆數,t.日中位)]
    if len(only)>1:t.drop(columns='格').to_csv(OUT/'nk_pull.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
    for ex in EXIT:print('\n出場',ex,'單筆勝率/每筆淨賺（筆數、持有中位）');print(t[t.出場==ex].pivot(index=['大盤','選法'],columns='組',values='格').reindex(index=[(a,b) for a in STATE for b in PICK],columns=only).to_string())
    q=t[(t.出場==MAIN)&(t.大盤=='允許、指數20日跌')];print('\n主要出場的細節');print(q.drop(columns=['格','大盤','出場']).round(1).to_string(index=False))
    # 乙、書中訊號：同一天，有訊號的減沒有型態的
    R=[]
    for g in only:
        y=z[(z.組==g)&z.允許&z.買得到]
        for lab,m in (('有看漲型態',y.型態>0),('型態而且順大趨勢',(y.型態>0)&y.順勢),('符合書中條件',y.書)):
            for ex in (MAIN,'抱20日'):b=y[y.型態==0].groupby(['樣本','t'])[ex].mean();a=y[m].groupby(['樣本','t'])[ex].mean();d=(a-b).dropna()*100;R.append(dict(組=g,訊號=lab,出場=ex,次數=int(m.sum()),週數=len(d),每筆差=d.mean(),t值=d.mean()/d.std()*np.sqrt(len(d)),勝率=(y[m][ex]>0).mean()*100,沒有型態勝率=(y[y.型態==0][ex]>0).mean()*100))
    R=pd.DataFrame(R)
    if len(only)>1:R.to_csv(OUT/'nk_pull_signal.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
    print('\n乙、大盤允許時，有書中訊號的減同一天沒有型態的（百分點）');print(R.round(2).to_string(index=False));return z,t
# ---------- 帳戶 ----------
def account(s,who,ex,cond,slots=20,lo=None,hi=None):
    """分成 slots 份資金。每週檢查，符合條件就用名次在前、還沒持有的股票補滿空位，隔天開盤買。回傳每日淨值與在場比例。"""
    T,N=EXIT[ex];days=np.flatnonzero((s.dates>=lo)&(s.dates<hi));a,b=days[0],days[-1];chk=set(int(t) for t in s.week);cash=1.;hold={};nav=np.ones(len(days));inn=np.zeros(len(days));plan=[]
    for t in range(a,b+1):
        for i,amt in plan:   # 昨天決定，今天開盤買
            if s.can[i,t] and cash>1e-9:
                r,y=s.leave(np.array([i]),t-1,T,N);amt=min(amt,cash);cash-=amt;hold[i]=(amt,float(s.O[i,t]),int(y[0]),float(r[0]))
        plan=[]
        for i in [i for i,v in hold.items() if v[2]==t]:amt,_,_,r=hold.pop(i);cash+=amt*(1+r)
        val=cash+sum(v[0]*float(s.C[i,t])/v[1]*.994 for i,v in hold.items());nav[t-a]=val;inn[t-a]=1-cash/val
        if t in chk and t+1<=b and t>=250 and cond(s,t) and len(hold)<slots:
            i,q=s.rank(t)
            if len(i)<20:continue
            o=[int(i[k]) for k in top(q[who],20 if len(i)>=40 else 10) if int(i[k]) not in hold][:slots-len(hold)];plan=[(k,val/slots) for k in o]
    return nav,inn
def fact(nav,y):
    peak=np.maximum.accumulate(nav);return (nav[-1]**(1/y)-1)*100,(nav/peak-1).min()*100
SPAN4={'台股90':[('驗證一','1993-01','2001')],'台股old':[('挑選 2001–10','2001','2011')],'台股new':[('挑選 2011–15','2011','2016'),('驗證二','2016','2099')],'上櫃':[('上櫃','2002','2011')]}
def accounts(names,only=None):
    R=[]
    for nm in names:
        s=Tech(nm)
        for lab,lo,hi in SPAN4[nm]:
            if only and not lab.startswith(only):continue
            lo=max(lo,s.dates[250]);n=(s.dates>=lo)&(s.dates<hi);y=(pd.Timestamp(s.dates[n][-1])-pd.Timestamp(s.dates[n][0])).days/365.25
            for c,f in (('允許、指數20日跌',lambda s,t:s.allow[t] and s.ix20[t]<=0),('允許',lambda s,t:s.allow[t])):
                for w in ('拉回強勢','近高拉回','S1'):
                    for ex in (MAIN,'8%/40日'):nav,inn=account(s,w,ex,f,20,lo,hi);a,b=fact(nav,y);R.append(dict(期間=lab,大盤=c,選法=w,出場=ex,年化=a,最大回撤=b,平均在場=inn.mean()*100))
            ix=s.ix[n];a,b=fact(ix/ix[0],y);R.append(dict(期間=lab,大盤='一直抱',選法='加權指數（不含息）',出場='',年化=a,最大回撤=b,平均在場=100.))
    return pd.DataFrame(R)
if __name__=='__main__':
    if not NKP:sys.exit(__doc__)
    table();t0=time.time()
    if NKP[0]=='build':
        for nm in NKP[1:]:x=build(nm);print(nm,'列數',len(x),'週數',x.t.nunique(),round(time.time()-t0),'秒',flush=True)
    if NKP[0]=='show':show(NKP[1:] or G4)
    if NKP[0]=='account':
        only='挑選' if '挑選' in NKP else None;r=accounts([k for k in NKP[1:] if k in SAMPLE],only);print(r.round(1).to_string(index=False))
        if not only:f=cache/f"nk_account_{'_'.join(str(SAMPLE.index(k)) for k in NKP[1:])}.pkl";r.to_pickle(f)
