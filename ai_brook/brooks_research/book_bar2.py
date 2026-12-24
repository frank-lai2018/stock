"""第七十七階段：K 棒多頭訊號進場、空頭訊號出場，不限持有時間。規則見 goal80/protocol.md 的亥之七十七。

用法：python book_bar2.py state 樣本… | run 樣本 週期… | show　週期為 DD、DW、DM、WW、WM、MM，樣本太大時可以寫 DD@甲乙 分段跑
"""
import sys
ARG=sys.argv[1:];sys.argv=['x.py','_']
from book_bar import *
OUT=Path(__file__).resolve().parent/'goal80'
PAIR=['DD','DW','DM','WW','WM','MM'];INS={'甲':'任何多頭訊號','乙':'順勢','丙':'順勢拉回到均線','丁':'新低後反轉','戊':'連兩根強紅 K','己':'S1 名單內'};EXS={'X1':'任何空頭訊號','X2':'連兩根強黑 K','X3':'空頭訊號且有賺','X4':'空頭訊號且賺 10%','X5':'連兩根強黑 K 且賺 10%','X6':'X1＋停損','X7':'X2＋停損','X0':'對照：漲 15% 就賣'}
gross=lambda net:(1+net+.006)*1.001/.999   # 淨賺 net 需要的價格倍數
def state(nm):
    """每個月底大盤條件是否允許（S1 規則），以及 S1 前 20 檔名單。"""
    from book_pick import setup_any
    from book_robust import calm_at,month_ends
    p,good,ends,_=setup_any(nm);T=[t for t in month_ends(p) if t>=250];L=calm_at(p,T,20);pd.to_pickle(dict(good=[p.dates[t][:7] for t in good],ends=[p.dates[t][:7] for t in ends],S1={p.dates[t][:7]:np.asarray(v) for t,v in L.items()}),cache/f'bar_state_{S20.index(nm)}.pkl');return len(good),len(ends),len(L)
class Book:
    """一個樣本的價格、可以賣出的日子，以及交易模擬。"""
    def __init__(s,nm):
        p=s.p=panel(nm);n=p.n;s.nm=nm;live=np.isfinite(p.c)&np.isfinite(p.o);lim=np.where((p.dates<'2015-06')&(nm[:2]=='台股'),.065,.095);pre=np.full_like(p.last,np.nan);pre[:,1:]=p.last[:,:-1];lock=(p.h==p.l)&(p.o/pre-1<=-lim[None]);s.sell=s.ahead(live&~lock)
        s.base=p.ok.copy();s.base[:,:-1]&=p.can[:,1:];s.base[:,-1]=False;s.base&=s.base.sum(0)>=20;s.base[:,max(n-961,0):]=False;s.use=s.base&p.use[None]
        s.L=np.where(live,p.l,np.inf).astype('float32').ravel();s.P=p.last.ravel();s.O=p.o.ravel();z=pd.read_pickle(cache/f'bar_state_{S20.index(nm)}.pkl');mo=np.array([d[:7] for d in p.dates]);end=np.r_[mo[1:]!=mo[:-1],True];know=np.empty(n,object);cur=None   # know：當天收盤時已知的最近一個月底
        for t in range(n):cur=mo[t] if end[t] else cur;know[t]=cur
        good=set(z['good']);s.allow=np.array([k in good for k in know]);s.list=np.zeros(p.c.shape,bool)
        for t in range(n):
            if know[t] in z['S1']:s.list[z['S1'][know[t]],t]=True
    @staticmethod
    def ahead(m):
        """每一天往後（含當天）第一個 True 的位置，沒有就是 n。"""
        n=m.shape[1];return np.minimum.accumulate(np.where(m,np.arange(n,dtype='int32'),n).astype('int32')[:,::-1],axis=1)[:,::-1]
    def seek(s,i,a,test,K=64):
        """從 a 起逐段找第一個符合條件的日子，沒有就是 n。test(列, 攤平位置) 回傳布林。"""
        n=s.p.n;out=np.full(len(i),n);w=np.arange(len(i));q=a.copy();col=np.arange(K)
        while len(w):
            d=q[w][:,None]+col;inside=d<n;hit=test(w,(i[w]*n)[:,None]+np.minimum(d,n-1))&inside;y=hit.any(1);out[w[y]]=d[y,hit[y].argmax(1)];q[w]+=K;w=w[~y];w=w[q[w]<n]
        return out
    def exits(s,i,t,rule,bear,flip,cut):
        """i 檔股票在 t 日收盤後決定買進，隔日開盤成交。回傳 出場日（n 為沒有出場）、出場價倍數、最多抱 960 日的倍數。"""
        n=s.p.n;e=t+1;p0=s.O[i*n+e];k=rule
        if k=='X0':tgt=p0*gross(.15);d=s.seek(i,e,lambda w,q:s.P[q]>=tgt[w][:,None])
        elif k in ('X1','X6'):d=bear[1][i,e]
        elif k in ('X2','X7'):d=flip[1][i,e]
        else:m=(flip if k=='X5' else bear)[0].ravel();tgt=p0*gross(0. if k=='X3' else .1);d=s.seek(i,e,lambda w,q:m[q]&(s.P[q]>=tgt[w][:,None]))
        x=np.where(d+1<n,s.sell[i,np.minimum(d+1,n-1)],n);px=np.where(x<n,s.O[i*n+np.minimum(x,n-1)],s.P[i*n+n-1])/p0
        if k in ('X6','X7'):
            lv=p0*cut;h=s.seek(i,e,lambda w,q:s.L[q]<lv[w][:,None],16);g=h<x;y=np.where(g,s.sell[i,np.minimum(h,n-1)],x);late=g&(y>h);ok=g&(y<n);z=np.minimum(y,n-1);o=s.O[i*n+z];px=np.where(ok,np.where(late,o,np.minimum(o,lv))/p0,np.where(g,s.P[i*n+n-1]/p0,px));x=y
        cap=np.where(x-e>=960,s.P[i*n+np.minimum(e+959,n-1)]/p0,px);return x,px,cap
    def play(s,ent,rule,bear,flip,low):
        """每檔股票一次一筆，賣出後才能再買。回傳每一筆的 股票、訊號日、出場日、倍數、960 日倍數、停損比例。"""
        n=s.p.n;nxt=s.ahead(ent&s.use);i=np.arange(s.p.S);pos=np.zeros(s.p.S,int);R=[]
        while len(i):
            t=nxt[i,pos];g=t<n;i,t=i[g],t[g].astype(int)
            if not len(i):break
            cut=low[i,t]/s.O[i*n+t+1];x,px,cap=s.exits(i,t,rule,bear,flip,cut);R.append((i,t,x,px,cap,cut));g=x<n;i,pos=i[g],x[g]
        return [np.concatenate(v) for v in zip(*R)] if R else [np.zeros(0,int)]*3+[np.zeros(0)]*3
    def rand(s,t,rng):
        """同一天隨機抽一檔合格股票。"""
        j=rng.integers(0,s.p.S,len(t));b=~s.base[j,t]
        while b.any():j[b]=rng.integers(0,s.p.S,int(b.sum()));b=~s.base[j,t]
        return j
def stat(t,x,px,cap,n):
    r,q=COST(px),COST(cap);d=np.minimum(x,n-1)-t;w=r>0;f=lambda v:float(np.mean(v))*100 if len(v) else np.nan;return dict(勝率=f(w),平均=f(r),中位=float(np.median(r))*100,賺均=f(r[w]),賠均=f(r[~w]),達10=f(r>=.1),最差=float(r.min())*100,日均=d.mean(),日中位=float(np.median(d)),未出場=f(x>=n),逾960=f(d>960),勝率960=f(q>0),平均960=f(q))
def run(nm,pairs):
    s=Book(nm);p=s.p;n=p.n;F={};rng=np.random.default_rng(11)
    def get(k):
        if k in F:return F[k]
        r,end=both(p,k);(b,x),(a,_)=r;put=lambda m:(lambda z:(z.__setitem__((slice(None),end),m),z)[1])(np.zeros((p.S,n),bool));L=frame(p,k)[2];low=np.full((p.S,n),np.nan,'float32');low[:,end]=L;any_=np.logical_or.reduce(list(b.values()));rev=b['反轉']|b['兩K']|b['外包']|b['雙底'];ent={'甲':put(any_),'乙':put(any_&x['順勢']),'丙':put(any_&x['拉回']),'丁':put(rev&x['新低']),'戊':put(b['連二'])};ent['己']=ent['甲']&s.list;bear,flip=put(np.logical_or.reduce(list(a.values()))),put(a['連二']);F[k]=ent,low,(bear,s.ahead(bear)),(flip,s.ahead(flip));return F[k]
    for c in pairs:   # 例如 DD，或 DD@甲乙 只跑其中兩種進場
        c,_,part=c.partition('@');ent,low,_,_=get(c[0]);_,_,bear,flip=get(c[1]);rows=[];t0=time.time()
        for a in part or INS:
            for k in EXS:
                i,t,x,px,cap,cut=s.play(ent[a],k,bear,flip,low);o=dict(樣本=nm,週期=c,進場=a,出場=k,筆數=len(i))
                if len(i):
                    o.update(stat(t,x,px,cap,n));j=s.rand(t,rng);y=s.exits(j,t,k,bear,flip,cut);u=stat(t,*y,n);o.update({f'隨機{v}':u[v] for v in ('勝率','平均','日均','勝率960','平均960')});g=s.allow[t];r=COST(px)
                    for lab,q in (('允許',g),('不允許',~g)):o[lab+'筆']=int(q.sum());o[lab+'勝率']=(r[q]>0).mean()*100 if q.any() else np.nan;o[lab+'平均']=r[q].mean()*100 if q.any() else np.nan
                rows.append(o)
        pd.DataFrame(rows).to_pickle(cache/f'bar_trade_{S20.index(nm)}_{c}{part}.pkl');print(nm,c,'筆數',sum(r['筆數'] for r in rows),round(time.time()-t0),'秒',flush=True)
if __name__=='__main__':
    if not ARG:sys.exit(__doc__)
    table();T0=time.time()
    if ARG[0]=='state':
        for nm in ARG[1:]:print(nm,state(nm),round(time.time()-T0),'秒',flush=True)
    if ARG[0]=='run':run(ARG[1],ARG[2:] or PAIR);print('合計',round(time.time()-T0),'秒')
    if ARG[0]=='show':
        z=pd.concat([pd.read_pickle(f) for f in sorted(cache.glob('bar_trade_*.pkl'))],ignore_index=True);n=z.groupby('樣本').size();assert len(n)==20 and (n==len(PAIR)*len(INS)*len(EXS)).all(),n.to_dict()
        z.to_csv(OUT/'bar_trades_each.csv',index=False,encoding='utf-8-sig',float_format='%.2f');TW=['台股90','台股old','台股new'];K=['週期','進場','出場'];C=['勝率','平均','中位','賺均','賠均','達10','日均','日中位','未出場','逾960','勝率960','平均960','隨機勝率','隨機平均','隨機日均','允許勝率','允許平均','不允許勝率','不允許平均'];R=[]
        for lab,S in (('挑選',OLD),('台股',TW),('驗證一',VAL[:7]),('驗證二',VAL[7:]),('全部',S20)):
            d=z[z.樣本.isin(S)&(z.筆數>=30)];g=d.groupby(K,sort=False);t=g[C].mean();t.insert(0,'筆數',z[z.樣本.isin(S)].groupby(K,sort=False).筆數.sum());t.insert(1,'樣本數',g.size());t['最差樣本勝率']=g.勝率.min();t['組']=lab;R.append(t.reset_index())
        a=pd.concat(R,ignore_index=True);a.to_csv(OUT/'bar_trades.csv',index=False,encoding='utf-8-sig',float_format='%.2f');P=a.pivot(index=K,columns='組');ok=lambda lab,w,r:(P['勝率'][lab]>=w)&(P['平均'][lab]>=r)
        main=ok('挑選',80,10)&ok('台股',80,10)&(P['勝率960']['挑選']>=75);short=ok('挑選',80,5)&ok('台股',80,5)&(P['日中位']['挑選']<=60);val=lambda r:ok('驗證一',80,r)&ok('驗證二',80,r)
        show_=lambda m:pd.DataFrame({f'{l}{c}':P[c][l][m] for l in ('挑選','台股','驗證一','驗證二') for c in ('勝率','平均','隨機勝率','隨機平均')}|{'日均':P['日均']['全部'][m],'日中位':P['日中位']['全部'][m],'賠均':P['賠均']['全部'][m],'未出場':P['未出場']['全部'][m],'960勝率':P['勝率960']['全部'][m],'960平均':P['平均960']['全部'][m]}).round(1)
        print('組合數',len(P),'｜主要標準，挑選通過',int(main.sum()),'兩組驗證也通過',int((main&val(10)).sum()),'｜短期標準，挑選通過',int(short.sum()),'兩組驗證也通過',int((short&val(5)).sum()))
        d=P['勝率']['挑選']-P['隨機勝率']['挑選'];print('進場比隨機高 3 點以上，挑選',int((d>=3).sum()),'其中驗證也高 1.5 點以上',int(((d>=3)&(P['勝率']['驗證一']-P['隨機勝率']['驗證一']>=1.5)&(P['勝率']['驗證二']-P['隨機勝率']['驗證二']>=1.5)).sum()))
        print('\n每種出場，全部 36 種週期與進場的平均（20 個樣本）');b=a[a.組=='全部'];print(b.groupby('出場',sort=False)[['勝率','平均','隨機勝率','隨機平均','賺均','賠均','日均','日中位','未出場','勝率960','平均960']].mean().round(1).to_string())
        print('\n短期通過');print(show_(short).to_string());print('\n主要通過，依挑選勝率前 15');print(show_(main).sort_values('挑選勝率',ascending=False).head(15).to_string())
