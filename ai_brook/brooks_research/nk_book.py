"""第九十五階段：把《裸K線交易法》（許佳聰，2019）的規則寫成程式，照書測台股日 K。規則見 goal80/protocol.md 的亥之九十五。

用法：python nk_book.py scan 樣本… | run 樣本… | index | show　樣本為 台股90、台股old、台股new、上櫃
scan 找出訊號與判斷項目並存進快取，run 模擬進出，index 測加權指數，show 列出結果。
"""
import sys,time
NKB=sys.argv[1:];sys.argv=['x.py','_']
from book_bar import *
from tw_group import groups
OUT=Path(__file__).resolve().parent/'goal80';TICK=.002;K=70;MAXD=60;WAIT=3
SAMPLE=['台股90','台股old','台股new','上櫃'];G4=['挑選','驗證一','驗證二','上櫃'];SECTOR=['電子','傳產','金融','生技'];KIND=['吞沒','啟明星','兩小一大','Pinbar']
PLAN={'甲':'突破，停損低點，目標關鍵位','乙':'突破，停損一半，目標關鍵位','丙':'回檔一半，停損低點，目標關鍵位','丁':'隔日開盤，停損低點，目標關鍵位','戊':'突破，三線戰法','己':'突破，目標 1 倍','庚':'突破，目標 2 倍'}
class Shelf:
    """一個樣本的日 K。每檔股票只留有成交的日子並靠左排好，day 為每根 K 棒的日期位置，at 為每個日期（含）之後的第一根。"""
    def __init__(s,nm):
        p=Panel('otc') if nm=='上櫃' else panel(nm);s.nm=nm;s.dates=p.dates.astype(str);s.S,n=p.c.shape;s.n=n
        if nm=='上櫃':p.ok[np.nanmax(p.last,1)/np.nanmin(p.last,1)>1e5]=False;p.use=(s.dates>='2001-12')&(s.dates<'2011')
        g=groups(p.codes);s.group=np.where(np.isin(g,['半導體','其他電子']),'電子',g);s.codes=p.codes.astype(str);live=np.isfinite(p.o)&np.isfinite(p.h)&np.isfinite(p.l)&np.isfinite(p.c);s.cnt=live.sum(1);seq=np.argsort(~live,axis=1,kind='stable').astype('int16')
        s.at=(np.cumsum(live,1)-live).astype('int16');take=lambda x,v:np.where(np.arange(n)[None]<s.cnt[:,None],np.take_along_axis(x,seq.astype(int),1),v)
        s.O,s.H,s.L,s.C=(take(getattr(p,k),np.nan).astype('float32') for k in 'ohlc');s.day=take(np.broadcast_to(np.arange(n,dtype='int16'),(s.S,n)),n).astype('int16');s.ok=take(p.ok&p.use[None],False);s.elig=p.ok;s.can=p.can
        pre=lag(s.C);lim=np.where(s.dates<'2015-06-01',.065,.095)[np.minimum(s.day,n-1)];gap=s.O/pre-1;flat=s.H==s.L;s.up=flat&(gap>=lim);s.dn=flat&(gap<=-lim)
    def era(s,t):
        d=s.dates[t];return np.full(len(d),'上櫃',object) if s.nm=='上櫃' else np.where(d<'2001','驗證一',np.where(d<'2016','挑選','驗證二'))
    def path(s,i,k,m=K):
        """第 i 檔從第 k 根起 m 根的 開高低收、鎖漲停、鎖跌停。資料結束後為 NaN。"""
        j=np.asarray(k)[:,None]+np.arange(m);z=np.minimum(j,s.n-1);a=np.asarray(i)[:,None];bad=j>=s.n;return [np.where(bad,np.nan,x[a,z]) for x in (s.O,s.H,s.L,s.C)]+[np.where(bad,False,x[a,z]) for x in (s.up,s.dn)]
def shapes(O,H,L,C):
    """四種看漲型態。回傳每根的種類（0 為沒有）與根數。輸入為（股票, K棒）。"""
    R=H-L;b=np.abs(C-O);red=C>O;blk=C<O;o1,c1,b1,r1,k1=(lag(x) for x in (O,C,b,R,blk.astype('float32')));o2,c2,b2,r2,k2=(lag(x,2) for x in (O,C,b,R,blk.astype('float32')))
    eat=red&(k1==1)&(O<=c1)&(C>=o1)&(b>b1);star=red&(k2==1)&(b2>0)&(b1<=b2/3)&(np.fmax(o1,c1)<=(o2+c2)/2)&(b>=b2/2);big=red&(k1==1)&(k2==1)&(R>r1+r2);pin=(R>0)&(np.fmin(O,C)-L>=R*2/3-1e-6*C)
    kind=np.select([eat,star,big,pin],[1,2,3,4],0);return kind,np.select([kind==1,kind==2,kind==3,kind==4],[2,3,3,1],0)
def turns(H,L,k):
    """前後各 k 根的最高點與最低點位置。輸入為單一股票。"""
    if len(H)<2*k+1:return np.zeros(0,int),np.zeros(0,int)
    w=np.lib.stride_tricks.sliding_window_view;return np.flatnonzero(w(H,2*k+1).max(1)==H[k:-k])+k,np.flatnonzero(w(L,2*k+1).min(1)==L[k:-k])+k
def judge(O,H,L,C,t,m,k=10,back=250):
    """單一股票在 t 收盤的訊號，合併 m 根後的價位、兩個必要條件、五個細節項與其他特徵。"""
    s0=t-m+1;E=len(t);n=len(C);pc=np.r_[np.nan,C[:-1]];TR=np.fmax(H-L,np.fmax(np.abs(H-pc),np.abs(L-pc)));cs=lambda x:np.r_[0,np.cumsum(np.nan_to_num(x).astype(float))];A,R=cs(TR),cs(H-L);atr=(A[s0]-A[s0-20])/20;avg=(R[s0]-R[s0-20])/20
    h=np.array([H[a:b+1].max() for a,b in zip(s0,t)]);l=np.array([L[a:b+1].min() for a,b in zip(s0,t)]);o,c=O[s0],C[t]
    a,b=turns(H,L,k);J=np.r_[a,b];V=np.r_[H[a],L[b]];low=np.r_[np.zeros(len(a),bool),np.ones(len(b),bool)]
    seen=(J[None]+k<=s0[:,None]-1)&(J[None]>=t[:,None]-back) if len(J) else np.zeros((E,1),bool)
    if not len(J):J,V,low=np.zeros(1,int),np.full(1,np.nan),np.zeros(1,bool)
    touch=seen&(l[:,None]<=V[None]+.25*atr[:,None])&(c[:,None]>=V[None]);key=touch.any(1);fake=(seen&low[None]&(l[:,None]<V[None])&(c[:,None]>V[None])).any(1)
    entry=h*(1+TICK);stop=l*(1-TICK);above=np.where(seen&(V[None]>entry[:,None]),V[None],np.inf).min(1);rr=np.where(np.isfinite(above),(above*(1-TICK)-entry)/(entry-stop),np.inf)
    past=np.array([L[max(x-10,0):x].min() for x in s0]);fall=(C[s0-1]<C[s0-4])&(((C[s0-1]<C[s0-2]).astype(int)+(C[s0-2]<C[s0-3])+(C[s0-3]<C[s0-4]))>=2);bottom=(l<=past)&fall
    he,le=H[s0-1],L[s0-1];eye=(np.fmin(o,c)>=le)&(np.fmax(o,c)<=he)&(h-l>he-le);big=h-l>=1.5*avg
    trend=np.zeros(E,bool);back_=np.full(E,np.nan)
    for q,x in enumerate(s0):
        w0=max(x-120,0);hi=w0+int(np.argmax(H[w0:x]));lo=L[w0:hi+1].min();up=H[hi]-lo
        if up>=5*atr[q]:back_[q]=(H[hi]-l[q])/up;trend[q]=back_[q]<=.618
    return pd.DataFrame(dict(h=h,l=l,o=o,c=c,atr=atr,key=key,bottom=bottom,a=big,b=fake,d3=eye,d4=trend,rr=rr,above=above,ret=back_,near=c/np.array([H[max(x-249,0):x+1].max() for x in t])))
def scan(nm):
    s=Shelf(nm);T=[]
    for lo in range(0,s.S,200):   # 分批，避免記憶體不足
        q=slice(lo,lo+200);kind,m=shapes(s.O[q],s.H[q],s.L[q],s.C[q]);kind=np.where(s.ok[q],kind,0);kind[:,:130]=0
        for r in np.flatnonzero((kind>0).any(1)):
            i=lo+r;n=s.cnt[i];t=np.flatnonzero(kind[r,:n]);t=t[s.day[i,t]<s.n-MAXD-WAIT-2]   # 留足夠的後續日子
            if len(t):x=judge(*(y[i,:n].astype(float) for y in (s.O,s.H,s.L,s.C)),t,m[r,t]);x.insert(0,'i',i);x.insert(1,'t',t);x.insert(2,'day',s.day[i,t]);x.insert(3,'kind',kind[r,t]);x.insert(4,'m',m[r,t]);T.append(x)
    x=pd.concat(T,ignore_index=True);x['e']=x.rr>=1.5;x['score']=x[['a','b','d3','d4','e']].sum(1);x['must']=x.key&x.bottom;x['book']=x.must&(x.score>=2);x['group']=s.group[x.i];x['era']=s.era(x.day.to_numpy());f=x.select_dtypes('float64').columns;x[f]=x[f].astype('float32');x.to_pickle(cache/f'nk_{SAMPLE.index(nm)}.pkl');return x
# ---------- 進出模擬 ----------
def trade(P,mode,level,stop,goal,kill=None,trail=False,first=None,maxd=MAXD):
    """逐根往後模擬。P 為訊號隔天起的走勢，level 為掛單價，stop 停損價，goal 目標價，kill 為進場前先碰到就取消的價位。
    回傳進場位置（−1 為沒有成交）、進場價、出場位置、出場價。同一天碰到停損與目標算停損。"""
    O,H,L,C,up,dn=P;N,M=O.shape;ent=np.full(N,-1);px=np.full(N,np.nan);wait=np.ones(N,bool);kill=stop if kill is None else kill
    for d in range(1 if mode=='開盤' else WAIT):
        w=wait&np.isfinite(O[:,d]);o,h,l=O[:,d],H[:,d],L[:,d];free=~up[:,d]
        if mode=='開盤':hit=w&free&(o>kill);p=o;gone=w&~hit
        elif mode=='突破':hit=w&free&(h>=level);p=np.fmax(o,level);gone=w&~hit&(l<=kill)
        else:hit=w&free&(l<=level)&(o>kill);p=np.fmin(o,level);gone=w&~hit&(o<=kill)
        ent[hit]=d;px[hit]=p[hit];wait&=~(hit|gone)
    out=np.full(N,-1);sell=np.full(N,np.nan);live=ent>=0;late=np.zeros(N,bool);cut=stop.copy().astype(float)
    for d in range(M):
        o,h,l=O[:,d],H[:,d],L[:,d];ok=np.isfinite(o);on=live&(ent<=d)
        if not on.any() and d>=WAIT:break
        g=on&~ok;out[g]=d;sell[g]=C[g,d-1] if d else np.nan;live&=~g;on&=ok   # 資料結束，用最後收盤價
        if trail and d>=3:cut=np.fmax(cut,np.fmin(np.fmin(L[:,d-1],L[:,d-2]),L[:,d-3])*(1-TICK))
        g=on&late&~dn[:,d];out[g]=d;sell[g]=o[g];live&=~g;on&=~g&~late
        new=ent==d;a=on&(l<=cut);p=np.where(new,cut,np.fmin(o,cut));b=on&~a&(h>=goal)&~(new&(mode=='回檔'));p=np.where(b,np.where(new,goal,np.fmax(o,goal)),p);c=on&~a&~b&(d-ent>=maxd);p=np.where(c,o,p);x=(a|b|c)
        stuck=x&dn[:,d];late|=stuck;x&=~stuck;out[x]=d;sell[x]=p[x];live&=~x
    g=live;out[g]=M-1;sell[g]=C[g,M-1];return ent,px,out,sell
def orders(x,plan):
    """一種進出的掛單方式、價位與哪些訊號可以做。x 為訊號表。"""
    h,l=x.h.to_numpy(float),x.l.to_numpy(float);R=h-l;E=h*(1+TICK);S=l*(1-TICK);mid=(l+.5*R);top=np.where(np.isfinite(x.above),x.above*(1-TICK),h+3*R);c=x.c.to_numpy(float)
    if plan=='甲':return '突破',E,S,top,S,(top-E)/(E-S)>=1.5
    if plan=='乙':z=mid*(1-TICK);return '突破',E,z,top,S,(top-E)/(E-z)>=1.5
    if plan=='丙':return '回檔',mid,S,top,S,(top-mid)/(mid-S)>=1.5
    if plan=='丁':return '開盤',c,S,top,S,(top-c)/(c-S)>=1.5
    if plan=='戊':return '突破',E,S,np.full(len(x),np.inf),S,np.ones(len(x),bool)
    return '突破',E,S,h+(1 if plan=='己' else 2)*R,S,np.ones(len(x),bool)
def single(i,a,b):
    """每檔股票一次一筆。i 股票、a 進場、b 出場的 K 棒位置，已照股票與時間排好。"""
    keep=np.zeros(len(i),bool);last,free=-1,-1
    for q in range(len(i)):
        if i[q]!=last:last,free=i[q],-1
        if a[q]>free:keep[q]=True;free=b[q]
    return keep
class Draw:
    """同一天、同族群可以買的股票，隨機抽一檔。"""
    def __init__(s,sh,seed):
        s.sh=sh;s.rng=np.random.default_rng(seed);s.g={g:np.flatnonzero(sh.group==g) for g in SECTOR}
        s.box={g:(sh.elig[k][:,:-1]&sh.can[k][:,1:]) for g,k in s.g.items()};s.num={g:b.sum(0) for g,b in s.box.items()}
    def pick(s,g,day):
        """day 為買進當天的日期位置，前一天收盤要合格。"""
        o=np.full(len(day),-1)
        for v in np.unique(g):
            q=np.flatnonzero(g==v);b,k=s.box[v],s.g[v];d=day[q]-1;q=q[s.num[v][d]>=5];d=day[q]-1
            j=s.rng.integers(0,len(k),len(q));bad=~b[j,d]
            while bad.any():j[bad]=s.rng.integers(0,len(k),int(bad.sum()));bad=~b[j,d]
            o[q]=k[j]
        return o
def run(nm):
    sh=Shelf(nm);x=pd.read_pickle(cache/f'nk_{SAMPLE.index(nm)}.pkl');dr=Draw(sh,95);T=[]
    b=x[x.book].sort_values(['i','t']).reset_index(drop=True)
    for plan in PLAN:
        mode,lev,stop,goal,kill,can=orders(b,plan);q=np.flatnonzero(can);y=b.iloc[q]
        if not len(q):continue
        P=sh.path(y.i.to_numpy(),y.t.to_numpy()+1);e,p,z,w=trade(P,mode,lev[q],stop[q],goal[q],kill[q],plan=='戊');k=np.flatnonzero(e>=0);y=y.iloc[k];e,p,z,w=e[k],p[k],z[k],w[k];st,gl=stop[q][k]/p,goal[q][k]/p;i=y.i.to_numpy();a=y.t.to_numpy()+1+e;k=np.flatnonzero(single(i,a,y.t.to_numpy()+1+z));y=y.iloc[k];e,p,z,w,st,gl,i,a=(v[k] for v in (e,p,z,w,st,gl,i,a))
        day=sh.day[i,a].astype(int);j=dr.pick(y.group.to_numpy(),day);r=np.full(len(i),np.nan);g=np.flatnonzero(j>=0);Q=sh.path(j[g],sh.at[j[g],day[g]]);u=Q[0][:,0].astype(float);_,_,_,v=trade(Q,'開盤',u,u*st[g],u*gl[g],np.zeros(len(g)),plan=='戊');r[g]=COST(v/u)
        T.append(pd.DataFrame(dict(sample=nm,plan=plan,group=y.group.to_numpy(),era=y.era.to_numpy(),i=i,t=y.t.to_numpy(),day=day,r=COST(w/p),hold=z-e,risk=1-st,gain=gl-1,ran=r,kind=y.kind.to_numpy())))
    pd.concat(T,ignore_index=True).to_pickle(cache/f'nk_run_{SAMPLE.index(nm)}.pkl')
    # 辛：隔天開盤買，抱 N 日，和同一天同族群全部合格股票的平均比
    Y=[]
    for g in SECTOR:
        y=x[x.group==g].copy()
        if len(y):y['many']=dr.num[g][y.day.to_numpy().astype(int)]>=5;Y.append(y)
    Y=pd.concat(Y,ignore_index=True);n=sh.n;t=Y.day.to_numpy().astype(int);a=np.minimum(sh.at[:,1:].astype(int),n-1);buy=np.take_along_axis(sh.O,a,1);end=np.take_along_axis(sh.C,np.maximum(sh.cnt[:,None]-1,0),1)
    for N in (5,10,20):   # 每個日期、每檔股票：隔天開盤買、第 N+1 根開盤賣的淨報酬
        r=np.take_along_axis(sh.O,np.minimum(a+N,n-1),1);r=np.where((a+N)<sh.cnt[:,None],r,end)/buy;r=np.where(sh.elig[:,:-1]&sh.can[:,1:],COST(r),np.nan).astype('float32');Y[f'r{N}']=r[Y.i,t]
        for g in SECTOR:
            q=np.flatnonzero(Y.group==g)
            if len(q):v=r[sh.group==g];Y.loc[q,f'm{N}']=np.nanmean(v,0)[t[q]];Y.loc[q,f'w{N}']=(np.nansum(v>0,0)/np.maximum(np.isfinite(v).sum(0),1))[t[q]]
    Y[Y.many&np.isfinite(Y.r20)].drop(columns='many').to_pickle(cache/f'nk_hold_{SAMPLE.index(nm)}.pkl')
def index_test():
    """同樣的訊號用在加權指數日 K。"""
    from book_bar6 import load
    z=load('^TWII');z=z[(z.h>=z.l)&(z.c>0)];O,H,L,C=(z[k].to_numpy(float) for k in 'ohlc');d=z.d.to_numpy(str);kind,m=shapes(*(v[None].astype('float32') for v in (O,H,L,C)));t=np.flatnonzero(kind[0]);t=t[(t>=130)&(t<len(C)-22)];x=judge(O,H,L,C,t,m[0,t]);x['t']=t;x['kind']=kind[0,t];x['e']=x.rr>=1.5;x['score']=x[['a','b','d3','d4','e']].sum(1);x['book']=x.key&x.bottom&(x.score>=2);R=[]
    for lab,a,b in (('2011 以前','1997','2012'),('2012 以後','2012','2099'),('全部','1997','2099')):
        for N in (5,10,20):
            allr=O[131+N:]/O[131:-N]-1;alld=d[130:-N-1];w=(alld>=a)&(alld<b);allr=allr[w]
            for who,q in (('符合書中條件',x.book),('只有型態',~x.book)):
                u=x.t[q].to_numpy();u=u[(d[u]>=a)&(d[u]<b)];r=O[u+1+N]/O[u+1]-1;R.append(dict(期間=lab,訊號=who,日數=N,次數=len(r),上漲=(r>0).mean()*100 if len(r) else np.nan,平均=r.mean()*100 if len(r) else np.nan,所有日上漲=(allr>0).mean()*100,所有日平均=allr.mean()*100))
    R=pd.DataFrame(R);R.to_csv(OUT/'nk_index.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(R.round(1).to_string(index=False));print('指數符合條件的日期',[d[k] for k in x.t[x.book]])
def show():
    z=pd.concat([pd.read_pickle(cache/f'nk_run_{k}.pkl') for k in range(4)],ignore_index=True);z['g2']=z.group
    f=lambda q:pd.Series({'筆數':len(q),'勝率':(q.r>0).mean()*100,'平均':q.r.mean()*100,'賺均':q.r[q.r>0].mean()*100,'賠均':q.r[q.r<=0].mean()*100,'日中位':q.hold.median(),'風險':q.risk.mean()*100,'隨機勝率':(q.ran.dropna()>0).mean()*100,'隨機平均':q.ran.mean()*100});t=z.groupby(['g2','plan','era'],sort=False).apply(f,include_groups=False).reset_index();t.columns=['族群','進出','組',*t.columns[3:]];t.to_csv(OUT/'nk_book.csv',index=False,encoding='utf-8-sig',float_format='%.2f');t['格']=[f'{a:.0f}/{b:+.1f}（{c:.0f}/{d:+.1f}）{n:.0f}筆 {h:.0f}日' for a,b,c,d,n,h in zip(t.勝率,t.平均,t.隨機勝率,t.隨機平均,t.筆數,t.日中位)]
    for g in SECTOR:q=t[t.族群==g];print('\n'+g,'勝率/每筆（隨機）筆數、持有中位');print(q.pivot(index='進出',columns='組',values='格').reindex(index=list(PLAN),columns=[c for c in G4 if c in set(q.組)]).to_string())
    e=t[t.族群=='電子'];w,m,r=(e.pivot(index='進出',columns='組',values=c)[G4] for c in ('勝率','平均','隨機勝率'));ok=(w>=60).all(axis=1)&(m>=1).all(axis=1)&(w-r>=3).all(axis=1);print('\n標準一 通過的進出',ok.index[ok].tolist(),'最高的最低勝率',round(w.min(axis=1).max(),1))
    h=pd.concat([pd.read_pickle(cache/f'nk_hold_{k}.pkl') for k in range(4)],ignore_index=True);h['類']=np.where(h.book,'符合書中條件',np.where(h.must,'必要條件，細節不足','只有型態'));R=[]
    for (g,e_,c),q in h.groupby(['group','era','類'],sort=False):
        for N in (5,10,20):R.append(dict(族群=g,組=e_,類別=c,日數=N,次數=len(q),勝率=(q[f'r{N}']>0).mean()*100,平均=q[f'r{N}'].mean()*100,同日勝率=q[f'w{N}'].mean()*100,同日平均=q[f'm{N}'].mean()*100))
    R=pd.DataFrame(R);R['超額']=R.平均-R.同日平均;R.to_csv(OUT/'nk_hold.csv',index=False,encoding='utf-8-sig',float_format='%.2f');R['格']=[f'{a:.0f}/{b:+.1f}（{c:.0f}/{d:+.1f}）{n}' for a,b,c,d,n in zip(R.勝率,R.平均,R.同日勝率,R.同日平均,R.次數)]
    for g in SECTOR:q=R[R.族群==g];print('\n'+g,'抱固定天數：勝率/每筆（同日同族群平均）次數');print(q.pivot(index=['類別','日數'],columns='組',values='格')[[c for c in G4 if c in set(q.組)]].to_string())
    v=R[(R.族群=='電子')&(R.類別=='符合書中條件')&(R.日數==20)].set_index('組').超額;print('\n標準二 20 日超額',v.round(2).to_dict(),'成立',bool((v[G4]>=1).all()))
if __name__=='__main__':
    if not NKB:sys.exit(__doc__)
    table();t0=time.time()
    if NKB[0]=='scan':
        for nm in NKB[1:]:x=scan(nm);print(nm,'訊號',len(x),'符合必要條件',int(x.must.sum()),'符合書中條件',int(x.book.sum()),round(time.time()-t0),'秒',flush=True)
    if NKB[0]=='run':
        for nm in NKB[1:]:run(nm);print(nm,round(time.time()-t0),'秒',flush=True)
    if NKB[0]=='index':index_test()
    if NKB[0]=='show':show()
