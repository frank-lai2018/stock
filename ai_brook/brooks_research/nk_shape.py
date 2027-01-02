"""第一百階段：型態完成、突破頸線才買的短線做法。規則見 goal80/protocol.md 的亥之一百。

型態定義沿用選股系統的 stockselect/backend/app/strategies/swings.py（只算當天收盤剛突破），改成一次掃完整段歷史。
用法：python nk_shape.py prep 樣本… | find 樣本 [第幾份/共幾份] | join 樣本… | rest 樣本… | show [組…] | when | now　樣本為 台股90、台股old、台股new、上櫃
prep 把成交日排緊的開高低收與成交額存成檔案，find 找出突破，join 合併並算出進出結果，
rest 找同樣位置但沒有型態的股票當對照，show 列出結果；只寫「挑選」時不會顯示驗證樣本，寫全部四組才會存檔，
when 比較大盤各時段、每一次空頭與過熱、換定義的穩健度，now 用資料庫查目前的大盤時段與築底頸線。
"""
import json,sys,time
SHP=sys.argv[1:];sys.argv=['x.py','_']
from nk_book import *
OUT=Path(__file__).resolve().parent/'goal80'
NAMES={1:'W底',2:'三重底',3:'頭肩底',4:'圓弧底',5:'V型反轉',6:'杯柄',7:'箱型',8:'上升三角',9:'對稱三角',10:'下降楔形',11:'旗形'}
VOLX={1:1.5,2:1.5,3:1.5,4:1.3,5:1.3,6:1.4,7:1.5,8:1.4,9:1.4,10:1.4,11:1.4};FLAT=.0015;FIELD=('O','H','L','C','V')
file=lambda k,f:cache/f'nk_shelf_{k}_{f}.npy'
def value(nm,p):
    """每日成交金額，和股價面板同樣排列。"""
    if hasattr(p,'value'):return p.value
    n=len(p.dates);V=np.zeros(p.c.shape,'float32');code=p.codes.astype(str);days=p.dates.astype(str);src={}
    if nm=='台股new':L=np.load(cache/'long.npy',mmap_mode='r');co=np.load(cache/'long_codes.npy').astype(str);src={c:i for i,c in enumerate(co)};d=np.load(cache/'long_dates.npy',allow_pickle=True).astype(str);assert (d==days).all()
    for i,c in enumerate(code):
        if c in src:V[i]=np.nan_to_num(L[src[c],4]);continue
        f=GONE/f'{c}.json' if (GONE/f'{c}.json').exists() and not (LISTED/f'{c}.json').exists() else LISTED/f'{c}.json'
        if not f.exists():f=GONE/f'{c}.json'
        x=json.loads(f.read_text(encoding='utf-8'));m={q['date']:q['Trading_money'] for q in x};V[i]=[m.get(q,0) for q in days]
    return V
def prep(nm):
    global LISTED,GONE
    from book_history import LISTED,GONE
    k=SAMPLE.index(nm);p=Panel('otc') if nm=='上櫃' else panel(nm);V=value(nm,p);del p;s=Shelf(nm);w=np.where(s.day<s.n,np.take_along_axis(V,np.minimum(s.day,s.n-1).astype(int),1),np.nan).astype('float32');[np.save(file(k,f),x) for f,x in zip(FIELD,(s.O,s.H,s.L,s.C,w))]
    for f in ('day','at','ok','elig','can','up','dn','cnt'):np.save(file(k,f),getattr(s,f))
    np.savez(cache/f'nk_shelf_{k}.npz',dates=s.dates,codes=s.codes,group=s.group);return s.S,s.n
class Rack:
    """從檔案讀取 prep 存好的資料，介面和 Shelf 相同，不佔記憶體。"""
    path=Shelf.path;era=Shelf.era
    def __init__(s,nm):
        k=SAMPLE.index(nm);z=np.load(cache/f'nk_shelf_{k}.npz');s.nm=nm;s.dates,s.codes,s.group=(z[f].astype(str) for f in ('dates','codes','group'))
        for f in (*FIELD,'day','at','ok','elig','can','up','dn','cnt'):setattr(s,f,np.load(file(k,f),mmap_mode='r'))
        s.S,s.n=s.C.shape
# ---------- 型態 ----------
def raw(v,k,low):
    """前後各 k 根的極值（可持平）。"""
    if len(v)<2*k+1:return np.zeros(0,int)
    w=np.lib.stride_tricks.sliding_window_view(v,2*k+1);return np.flatnonzero((w.min(1) if low else w.max(1))==v[k:len(v)-k])+k
def swings_of(L,k=3,sep=5):
    """依時間給出每次確認新低點後的最近三個低點。相隔不到 sep 根的併成一個，取最低。回傳 [(從哪一天起, (低1, 低2, 低3))]。"""
    g=[];o=[]
    for p in raw(L,k,True):
        if g and p-g[-1][1]<sep:g[-1]=(p if L[p]<L[g[-1][0]] else g[-1][0],p)
        else:g.append((p,p))
        o.append((p+k,tuple(q[0] for q in g[-3:])))
    return o
def fit(idx,val,t,W,k):
    """每一天往前 W 根內的轉折點，最小平方直線。回傳 點數、斜率、當天的線值、前一天的線值、起點與終點位置。"""
    a=np.searchsorted(idx,t-W+1);b=np.searchsorted(idx,t-k,side='right');m=(b-a).astype(float);x=idx.astype(float);P=lambda y:np.r_[0,np.cumsum(y)];sx,sy,sxx,sxy=(P(y)[b]-P(y)[a] for y in (x,val,x*x,x*val));sxt=sx-m*t;sxxt=sxx-2*t*sx+m*t*t;sxyt=sxy-t*sy;den=m*sxxt-sxt*sxt
    with np.errstate(all='ignore'):s=(m*sxyt-sxt*sy)/den;c=(sy-s*sxt)/m
    ok=(m>=2)&(np.abs(den)>1e-9);return ok,np.where(ok,s,np.nan),np.where(ok,c,np.nan),np.where(ok,c-s,np.nan),a,b
def find_one(O,H,L,C,V,ok):
    """單一股票所有突破日。回傳 [(日, 型態, 頸線, 底部, 起點)]。"""
    n=len(C);E=[];pc=np.r_[np.nan,C[:-1]];rise=C>pc
    # 一、低點型態：W 底、三重底、頭肩底
    st=swings_of(L)
    for q,(a,g) in enumerate(st):
        b=st[q+1][0] if q+1<len(st) else n
        if b<=a or a>=n or not ok[a:b].any():continue
        hit=[]
        if len(g)>=2:
            i1,i2=g[-2],g[-1];l1,l2=L[i1],L[i2]
            if 8<=i2-i1<=90 and abs(l2-l1)/l1<=.05:
                nk=H[i1:i2+1].max();bs=min(l1,l2)
                if nk/bs-1>=.08:hit.append((1,nk,bs,i1))
        if len(g)>=3:
            i0,i1,i2=g;l0,l1,l2=L[i0],L[i1],L[i2];d1,d2=i1-i0,i2-i1
            if 6<=d1<=60 and 6<=d2<=60 and max(l0,l1,l2)/min(l0,l1,l2)-1<=.05:
                nk=H[i0:i2+1].max();bs=min(l0,l1,l2)
                if nk/bs-1>=.08:hit.append((2,nk,bs,i0))
            if 5<=d1<=60 and 5<=d2<=60 and l1<l0*.98 and l1<l2*.98 and abs(l2-l0)/l0<=.06:
                nk=H[i0:i2+1].max()
                if nk/l1-1>=.08:hit.append((3,nk,l1,i0))
        for k,nk,bs,i in hit:
            for t in np.flatnonzero((C[a:b]>nk)&(pc[a:b]<=nk))+a:E.append((t,k,nk,bs,i))
    if n<100:return E
    # 二、固定視窗：圓弧底、V 型反轉、杯柄、旗形
    w=np.lib.stride_tricks.sliding_window_view;mx=lambda x,m:np.r_[np.full(m-1,np.nan),w(x,m).max(1)];mn=lambda x,m:np.r_[np.full(m-1,np.nan),w(x,m).min(1)];sh=lambda x,m:np.r_[np.full(m,np.nan),x[:-m]]
    rim=sh(mx(H,7),63)
    for t in np.flatnonzero((C>rim)&(pc<=rim)&ok):
        s=L[t-69:t+1];li=int(s.argmin());bs=s[li]
        if 21<=li<=49 and rim[t]/bs-1>=.10 and (s<=bs*1.06).sum()>=17.5 and s[46:].mean()>s[23:46].mean():E.append((t,4,rim[t],bs,t-69))
    lo45=mn(L,45)
    for t in np.flatnonzero(rise&ok&(C>=lo45*1.05)):
        a=t-44;li=a+int(L[a:t+1].argmin())
        if li>=t or li<1:continue
        ph=H[max(0,li-15):li].max();bs=L[li]
        if C[t]>ph and pc[t]<=ph and (ph-bs)/ph>=.12 and (H[li:min(t+1,li+16)].max()-bs)/bs>=.10:E.append((t,5,ph,bs,max(0,li-15)))
    lr,rr,bs_,hl,hh=sh(mx(H,16),79),sh(mx(H,16),15),sh(mn(L,80),15),sh(mn(L,14),1),sh(mx(H,14),1);lv=np.fmax(hh,rr)
    with np.errstate(all='ignore'):cup=(lr/bs_-1>=.10)&(rr>=lr*.93)&((rr-hl)<=.4*(lr-bs_))&(C>lv)&(pc<=lv)&ok
    E+=[(t,6,lv[t],bs_[t],t-94) for t in np.flatnonzero(cup)]
    fh,fl=sh(mx(H,17),1),sh(mn(L,17),1);pole=sh(C,17)/sh(C,29)-1;E+=[(t,11,fh[t],fl[t],t-29) for t in np.flatnonzero((pole>=.15)&(C>fh)&(pc<=fh)&ok)]
    # 三、上下緣直線：箱型、三角、楔形
    d=np.arange(n)
    ph,pl=raw(H,3,False),raw(L,3,True);u,su,_,_,a1,b1=fit(ph,H[ph],d,45,3);v,sl,_,_,a2,b2=fit(pl,L[pl],d,45,3)
    for t in np.flatnonzero(u&v&ok&rise&(np.abs(su/C)<=FLAT)&(np.abs(sl/C)<=FLAT)):
        tp,bt=H[ph[a1[t]:b1[t]]].max(),L[pl[a2[t]:b2[t]]].min()
        if .03<=(tp-bt)/bt<=.20 and C[t]>tp and pc[t]<=tp:E.append((t,7,tp,bt,t-44))
    ph,pl=raw(H,2,False),raw(L,2,True);u,su,u0,u1,a1,_=fit(ph,H[ph],d,50,2);v,sl,l0,_,a2,_=fit(pl,L[pl],d,50,2);ru,rl=su/C,sl/C;cross=u&v&ok&(C>u0)&(pc<=u1);h0=(u0-49*su)-(l0-49*sl)
    for k,m in ((8,(np.abs(ru)<FLAT)&(rl>FLAT)),(9,(ru<-FLAT)&(rl>FLAT)),(10,(ru<-FLAT)&(rl<-FLAT)&(su<sl))):E+=[(t,k,u0[t],u0[t]-abs(h0[t]),t-49) for t in np.flatnonzero(cross&m)]
    return E
def find(nm,part='1/1'):
    s=Rack(nm);a,b=map(int,part.split('/'));R=[]
    for i in range(a-1,s.S,b):
        n=int(s.cnt[i]);g=np.asarray(s.ok[i,:n])
        if n<150 or not g.any():continue
        O,H,L,C,V=(np.asarray(getattr(s,f)[i,:n]).astype(float) for f in FIELD)
        for t,k,nk,bs,st in find_one(O,H,L,C,V,g):
            if g[t] and t>=130:R.append((i,t,k,nk,bs,st))
    x=pd.DataFrame(R,columns=['i','t','k','neck','base','start']);x.to_pickle(cache/f'nk_shape_{SAMPLE.index(nm)}_{a}of{b}.pkl');return len(x)
# ---------- 特徵與進出結果 ----------
WAYS={'抱5日':(None,5),'抱10日':(None,10),'抱20日':(None,20),'5%/20日':(.05,20),'8%/20日':(.08,20),'10%/20日':(.10,20),'8%/40日':(.08,40)};up_to=lambda T:(1+T+.006)*1.001/.999
def play(P,T,N,stop=None):
    """隔天開盤買。盤中先碰到停損算停損，碰到淨賺 T 就賣，否則第 N 日開盤賣。stop 為相對買價的倍數。回傳淨報酬與持有根數。"""
    e=P[0][:,0].astype(float);n=len(e);z=np.zeros(n) if stop is None else e*stop;g=np.full(n,np.inf) if T is None else e*(up_to(T) if np.isscalar(T) else T);a,p,o,q=trade(P,'開盤',e,z,g,np.zeros(n),maxd=N);return np.where(a>=0,COST(q/p),np.nan),o-a
def taiex():
    """加權指數收盤，1990 年起。"""
    a=pd.read_csv(cache/'index_1990.csv').set_index('trade_date').close;b=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;return pd.concat([a[a.index<b.index[0]],b]).astype(float)
def market(dates,nm):
    """每個交易日的大盤狀態：允許與否、近 20 日漲跌、距 60 日高點。"""
    ix=taiex();z=pd.read_pickle(cache/f"bar_state_{0 if nm=='上櫃' else S20.index(nm)}.pkl");good=set(z['good']);mo=np.array([d[:7] for d in dates]);end=np.r_[mo[1:]!=mo[:-1],False];cur=None;know=[]
    for t in range(len(dates)):cur=mo[t] if end[t] else cur;know.append(cur in good)
    f=lambda x:x.reindex(dates).ffill().to_numpy();return dict(allow=np.array(know),ix20=f(ix/ix.shift(20)-1),ixdd=f(ix/ix.rolling(60).max()-1),ix200=f(ix/ix.rolling(200).mean()-1))
def features(s,x):
    """突破當天的 K 棒、量比、型態大小與個股位置，只用當天以前的資料。"""
    R=[]
    for i,q in x.groupby('i',sort=True):
        n=int(s.cnt[i]);O,H,L,C,V=(np.asarray(getattr(s,f)[i,:n]).astype(float) for f in FIELD);t=q.t.to_numpy();rg=np.maximum(H-L,1e-9);pc=np.r_[np.nan,C[:-1]];tr=np.fmax(H-L,np.fmax(np.abs(H-pc),np.abs(L-pc)));cs=lambda v:np.r_[0,np.cumsum(np.nan_to_num(v))];T,W,K=cs(tr),cs(V),cs(C);mean=lambda S,t,m:(S[t]-S[np.maximum(t-m,0)])/m
        hi=np.array([H[max(0,u-249):u+1].max() for u in t]);lo=np.array([L[max(0,u-249):u+1].min() for u in t]);R.append(pd.DataFrame(dict(vr=V[t]/np.maximum(mean(W,t,50),1),body=((C-O)/rg)[t],pos=((C-L)/rg)[t],size=rg[t]/mean(T,t,20),gap=O[t]/pc[t]-1,day=C[t]/pc[t]-1,near=C[t]/hi,low=C[t]/lo-1,ma60=C[t]/((K[t+1]-K[np.maximum(t-59,0)])/60)-1,ma200=C[t]/((K[t+1]-K[np.maximum(t-199,0)])/np.minimum(t+1,200))-1,m20=C[t]/C[np.maximum(t-20,0)]-1,m250=C[t]/C[np.maximum(t-250,0)]-1,vol=np.array([np.std(C[max(1,u-59):u+1]/C[max(0,u-60):u]-1) for u in t])),index=q.index))
    return x.join(pd.concat(R).sort_index())
def outcome(s,x,D,seed):
    """每個訊號隔天開盤買的各種出場結果，以及同一天同族群隨機一檔的結果。"""
    P=s.path(x.i.to_numpy(),x.t.to_numpy()+1,46);ok=np.isfinite(P[0][:,0])&~P[4][:,0];dr=Draw(s,seed);buy=s.day[x.i,np.minimum(x.t+1,s.n-1)].astype(int);j=dr.pick(x.group.to_numpy(),np.where(ok,buy,1));j=np.where(ok,j,-1);x['j']=j;Q=s.path(np.maximum(j,0),s.at[np.maximum(j,0),np.minimum(buy,len(s.dates)-1)].astype(int),46)
    for w,(T,N) in WAYS.items():
        r,h=play(P,T,N);u,_=play(Q,T,N);full=(x.t.to_numpy()+1+N<s.cnt[x.i])|(D<len(s.dates)-60);x[w]=np.where(ok&full,r,np.nan).astype('float32');x['h'+w]=np.where(ok&full,h,-1).astype('int16');x['r'+w]=np.where(ok&full&(j>=0),u,np.nan).astype('float32')
    return x
def join(nm):
    s=Rack(nm);k_=SAMPLE.index(nm);x=pd.concat([pd.read_pickle(f) for f in sorted(cache.glob(f'nk_shape_{k_}_*of*.pkl'))],ignore_index=True).sort_values(['i','t','k'],kind='stable').reset_index(drop=True);keep=np.ones(len(x),bool);last={}
    for q,(i,t,k) in enumerate(zip(x.i,x.t,x.k)):   # 同一檔同一型態 10 根內只算一次
        if t-last.get((i,k),-99)<10:keep[q]=False
        else:last[(i,k)]=t
    x=x[keep].reset_index(drop=True);x=features(s,x);D=s.day[x.i,x.t].astype(int);x['d']=D;x['date']=s.dates[D];x['group']=s.group[x.i];x['era']=s.era(D);x['over']=s.C[x.i,x.t]/x.neck-1;x['height']=x.neck/x.base-1;x['dur']=x.t-x.start
    for f,v in market(s.dates,nm).items():x[f]=v[D]
    x=outcome(s,x,D,100)
    x['nm']=nm;x.to_pickle(cache/f'nk_shape_{k_}.pkl');return x
def rest(nm):
    """大盤允許但從 60 日高點拉回 2% 以上、股價在一年高 5% 以內，而且近 5 根沒有完成任何型態的股票。同一檔 10 根內只取一次。"""
    s=Rack(nm);k_=SAMPLE.index(nm);z=pd.read_pickle(cache/f'nk_shape_{k_}.pkl');done=set(zip(z.i,z.t));M=market(s.dates,nm);fit_=M['allow']&(M['ixdd']<-.02);R=[]
    for i in range(s.S):
        n=int(s.cnt[i]);g=np.asarray(s.ok[i,:n])
        if n<251 or not g.any():continue
        C,H=(np.asarray(getattr(s,f)[i,:n]).astype(float) for f in 'CH');near=C/pd.Series(H).rolling(250).max().to_numpy();last=-99
        for t in np.flatnonzero(g&(near>=.95)&fit_[np.minimum(s.day[i,:n].astype(int),s.n-1)]):
            if t>=250 and t-last>=10 and not any((i,u) in done for u in range(t-5,t+1)):R.append((i,t,near[t]));last=t
    x=pd.DataFrame(R,columns=['i','t','near']);D=s.day[x.i,x.t].astype(int);x['k']=0;x['d']=D;x['date']=s.dates[D];x['group']=s.group[x.i];x['era']=s.era(D);x=outcome(s,x,D,104);x['nm']=nm;x.to_pickle(cache/f'nk_shape_rest_{k_}.pkl');return x
# ---------- 大盤位置 ----------
PHASE=['站上均線不到 20 個月','長多結束滿 10 個月、還在均線下','過熱，連 20 個月以上在均線上','長多結束後 10 個月內'];READY=['日線築底型態','週線築底型態','站上 60 日線','站上 200 日線','突破近 60 日高','月底站上 20 月線']
def phase(ix):
    """S1 的大盤條件拆成四個時段。月底收盤才更新，隔月都用同一個。前兩個就是 S1 允許買的時候。"""
    d=ix.index.to_numpy(str);mo=np.array([q[:7] for q in d]);end=np.r_[mo[1:]!=mo[:-1],False];c=ix[end];up=(c>c.ewm(span=20,adjust=False).mean()).to_numpy();run=0;after=99;now=-1;o=np.full(len(d),-1);j=0
    for t in range(len(d)):
        if end[t]:
            if up[j]:run+=1;after+=1
            else:after=0 if run>=15 else after+1;run=0
            now=(2 if run>=20 else 3 if after<10 else 0) if run else (3 if after<10 else 1);j+=1
        o[t]=now
    return o
def ready(ix):
    """六種「築底完成」的訊號，只用收盤價。"""
    C=ix.to_numpy();n=len(C);d=ix.index.to_numpy(str);T=np.arange(n);one=np.ones(n);m=lambda k:pd.Series(C).rolling(k).mean().to_numpy();base=lambda v,ok:[t for t,k,*_ in find_one(v,v,v,v,np.ones(len(v)),ok) if k<=4]
    w=pd.to_datetime(pd.Series(d));w=(w-pd.to_timedelta(w.dt.weekday,unit='D')).to_numpy();b=np.flatnonzero(np.r_[w[1:]!=w[:-1],True]);mo=np.array([q[:7] for q in d]);end=np.r_[mo[1:]!=mo[:-1],False];c=ix[end];up=np.zeros(n,bool);up[np.flatnonzero(end)]=(c>c.ewm(span=20,adjust=False).mean()).to_numpy()
    return dict(zip(READY,(np.isin(T,base(C,np.ones(n,bool))),np.isin(T,b[base(C[b],np.r_[np.ones(len(b)-1,bool),False])]),C>m(60),C>m(200),C>pd.Series(C).rolling(60).max().shift(1).to_numpy(),up)))
def bear(C,sig,drop=.20):
    """收盤比近一年最高收盤低 drop 以上就是空頭，等到 sig 出現（或創一年新高）才算築底完成；之後又跌破低點就回到空頭。
    回傳每天是不是還沒完成、距上次完成幾天、第幾次空頭，以及每次的（開始, 完成, 最低收盤）。"""
    n=len(C);st=np.zeros(n,bool);since=np.full(n,9999);ep=np.zeros(n,int);on=False;ref=0;low=np.inf;last=None;E=[];no=0
    for t in range(n):
        lose=last is not None and C[t]<low
        if not on and (C[t]<=C[max(ref,t-249):t+1].max()*(1-drop) or lose):on=True;no+=1;a=t;low=C[t]
        if on:
            low=min(low,C[t])
            if t>a and C[t]>low and (sig[t] or C[t]>=C[max(0,t-249):t+1].max()):on=False;last=ref=t;E.append((a,t,low))
        st[t]=on;ep[t]=no;since[t]=9999 if last is None else t-last
    return st,since,ep,E+([(a,n,low)] if on else [])
# ---------- 結果 ----------
G4=['挑選','驗證一','驗證二','上櫃'];SHOWN=['抱10日','抱20日','5%/20日','8%/20日','8%/40日']
def held(x,w):
    """真正能做的筆數：同一檔同一天只算一筆，還抱著就不重複買。"""
    x=x[np.isfinite(x[w])].sort_values(['nm','i','t','k'],kind='stable');keep=np.zeros(len(x),bool);busy={}
    for q,(n,i,t,h) in enumerate(zip(x.nm,x.i,x.t,x['h'+w])):
        if busy.get((n,i),-1)<=t:keep[q]=True;busy[(n,i)]=t+1+h
    return x[keep]
def score(x,w):
    x=held(x,w);r,u=x[w],x['r'+w].dropna();return dict(筆數=len(x),天數=x.groupby(['nm','d']).ngroups,勝率=(r>0).mean()*100,平均=r.mean()*100,賺均=r[r>0].mean()*100,賠均=r[r<=0].mean()*100,日中位=x['h'+w].median(),隨機勝率=(u>0).mean()*100,隨機平均=u.mean()*100) if len(x) else dict(筆數=0)
def everything(only):
    x=pd.concat([pd.read_pickle(cache/f'nk_shape_{k}.pkl') for k in range(4)],ignore_index=True);y=pd.concat([pd.read_pickle(cache/f'nk_shape_rest_{k}.pkl') for k in range(4)],ignore_index=True);x,y=(v[v.era.isin(only)].reset_index(drop=True) for v in (x,y));ix=taiex();d=ix.index.to_numpy(str);C=ix.to_numpy();p=np.searchsorted(d,x.date.to_numpy(str),side='right')-1;x['大盤']=phase(ix)[p];B={}
    for k,q in ready(ix).items():st,since,ep,E=bear(C,q);x['空'+k]=st[p];x['後'+k]=since[p];x['次'+k]=ep[p];B[k]=[(d[a],d[b] if b<len(d) else '',lo) for a,b,lo in E]
    return x,y,B
def show(only):
    x,y,B=everything(only);T=[];cell=lambda v:f"{v['勝率']:.0f}/{v['平均']:+.1f}（{v['隨機勝率']:.0f}/{v['隨機平均']:+.1f}）{v['筆數']}" if v['筆數']>=30 else '—'
    def add(tab,lab,q,ways=SHOWN,groups_=('電子',)):
        for g in groups_:
            for e in only:
                v=q[(q.group==g)&(q.era==e)] if g!='全部' else q[q.era==e]
                for w in ways:T.append(dict(表=tab,做法=lab,族群=g,出場=w,組=e,**score(v,w)))
    good=x[x.allow&(x.ixdd<-.02)&(x.near>=.95)];add('一',"型態完成就買",x,groups_=SECTOR);add('一','大盤允許時型態完成',x[x.allow]);add('一','好位置的型態',good,groups_=SECTOR);add('一','好位置、沒有型態',y,groups_=SECTOR)
    for k,n in NAMES.items():add('二',n,x[x.k==k],['抱20日','8%/20日','8%/40日'])
    for j,n in enumerate(PHASE):add('三',n,x[x.大盤==j],['抱20日','8%/20日','8%/40日'],('電子','傳產'))
    for k in READY:
        b,s=x['空'+k],x['後'+k]
        for n,m in (('空頭，還沒築底完成',b),('完成後 60 日內',~b&(s<=60)),('完成後 61–250 日',~b&(s>60)&(s<=250)),('其他時間',~b&(s>250)),('只避開空頭',~b)):add('四',f'{k}｜{n}',x[m],['抱20日','8%/20日','8%/40日'])
    t=pd.DataFrame(T);t['格']=[cell(v) if v['筆數'] else '—' for v in T]
    for tab,q in t.groupby('表',sort=False):
        print(f'\n表{tab}　單筆勝率/每筆淨賺（同一天同族群隨機一檔）筆數');print(q.pivot(index=['族群','做法','出場'],columns='組',values='格').reindex(index=q[['族群','做法','出場']].drop_duplicates().apply(tuple,axis=1),columns=only).to_string())
    if len(only)==4:t.drop(columns='格').to_csv(OUT/'nk_shape.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
    return t
ERA=['挑選','驗證一','驗證二']
def when():
    """型態完成就買（電子股），依大盤時段比較。三段合計為 1993–2026 年，不含上櫃。"""
    x,y,_=everything(G4);x=x[x.group=='電子'].reset_index(drop=True);ix=taiex();C=ix.to_numpy();d=ix.index.to_numpy(str);n=len(C);p=np.searchsorted(d,x.date.to_numpy(str),side='right')-1;S=ready(ix);K='日線築底型態';b,s=x['空'+K].to_numpy(),x['後'+K].to_numpy();main=x.era.isin(ERA).to_numpy();R=[]
    M={'不管大盤':x.k>0,'空頭，還沒築底完成':b,'築底完成後 60 日內':~b&(s<=60),'築底完成後 61 至 250 日':~b&(s>60)&(s<=250),'築底完成後 250 日內':~b&(s<=250),'其他時間':~b&(s>250),'只避開空頭':~b,'S1 允許':x.allow,'S1 不允許':~x.allow,'避開過熱':x.大盤!=2,**{q:x.大盤==j for j,q in enumerate(PHASE)}}
    for lab,m in M.items():
        for w in ('抱20日','8%/20日','8%/40日'):R+=[dict(大盤=lab,出場=w,組=e,**score(x[np.asarray(m)&(main if e=='三段合計' else (x.era==e).to_numpy())],w)) for e in ('三段合計',*G4)]
    t=pd.DataFrame(R);t.to_csv(OUT/'nk_shape_when.csv',index=False,encoding='utf-8-sig',float_format='%.2f');t['格']=[f'{a:.1f}/{b_:+.1f}　{int(c)}' if c>=30 else '—' for a,b_,c in zip(t.勝率,t.平均,t.筆數)];print(t[t.出場!='抱20日'].pivot(index=['大盤','出場'],columns='組',values='格').reindex(index=[(q,w) for w in ('8%/20日','8%/40日') for q in M],columns=['三段合計',*G4]).to_string())
    w='8%/20日';go=lambda t,N:(C[t+1+N]/C[t+1]-1)*100 if t+1+N<n else np.nan;R=[];cell=lambda q,lab:(lambda v:{f'{lab}筆數':v['筆數'],f'{lab}勝率':v.get('勝率'),f'{lab}平均':v.get('平均')})(score(q,w));_,_,_,E=bear(C,S[K]);z=x[main]
    for j,(a,c,lo) in enumerate(E):v=z[z['次'+K]==j+1];u=v['空'+K];R.append(dict(空頭開始=d[a],築底完成=d[c] if c<n else '',最低收盤=lo,完成時離低點=(C[c]/lo-1)*100 if c<n else np.nan,**{f'指數之後{N}日':go(c,N) if c<n else np.nan for N in (20,60,120,250)},**cell(v[u],'空頭中'),**cell(v[~u&(v['後'+K]<=250)],'完成後')))
    r=pd.DataFrame(R);r.to_csv(OUT/'nk_shape_bear.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print('\n每一次空頭（日線築底型態，8%/20日）');print(r.round(1).to_string(index=False));q=r[(r.空頭中筆數>0)&(r.完成後筆數>0)];print('完成後勝率較高',int((q.完成後勝率>q.空頭中勝率).sum()),'/',len(q),'｜築底完成後指數上漲',{N:f"{int((r[f'指數之後{N}日']>0).sum())}/{int(r[f'指數之後{N}日'].notna().sum())}" for N in (20,60,120,250)},'所有日上漲 %',{N:round(np.mean([C[t+1+N]>C[t+1] for t in range(250,n-N-1)])*100,1) for N in (20,60,120,250)})
    ph=phase(ix);R=[]
    for j in (2,3):
        g=ph==j;no=np.cumsum(g&~np.r_[False,g[:-1]])
        for q in range(1,no[-1]+1):
            t=np.flatnonzero(g&(no==q));v=x[main&np.isin(p,t)]
            if len(v)>=30:R.append(dict(時段=PHASE[j],開始=d[t[0]],結束=d[t[-1]],指數漲跌=(C[t[-1]]/C[t[0]]-1)*100,**score(v,w)))
    r=pd.DataFrame(R);r.to_csv(OUT/'nk_shape_spell.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print('\n過熱與剛轉空，逐次');print(r.round(1).to_string(index=False));R=[]
    for drop in (.15,.20,.25):
        for k in READY:
            st,since,_,L=bear(C,S[k],drop);b,s=st[p],since[p]
            for e in ERA:m=(x.era==e).to_numpy();u,v=score(x[m&b],w),score(x[m&~b&(s<=250)],w);R.append(dict(空頭=f'跌 {drop*100:.0f}%',完成=k,組=e,空頭中筆數=u['筆數'],空頭中勝率=u['勝率'],空頭中平均=u['平均'],完成後筆數=v['筆數'],完成後勝率=v['勝率'],完成後平均=v['平均']))
    r=pd.DataFrame(R);r['差']=r.完成後勝率-r.空頭中勝率;r.to_csv(OUT/'nk_shape_vary.csv',index=False,encoding='utf-8-sig',float_format='%.2f');q=r.pivot(index=['空頭','完成'],columns='組',values='差')[ERA];print('\n完成後 250 日內減空頭中的勝率');print(q.round(1).to_string());print('高 3 個百分點以上的期數',(q>=3).sum(axis=1).value_counts().to_dict())
def now():
    """目前的大盤時段，以及築底完成需要站上的位置。"""
    from goal_snapshot import pull
    s=pull("select trade_date::text d,close::float8 c from market_index where index_id='TWSE' and close>0 order by 1").set_index('d').c;ix=taiex();ix=pd.concat([ix,s[s.index>ix.index[-1]]]);C=ix.to_numpy();d=ix.index.to_numpy(str);n=len(C);top=C[-250:].max();print(f'{d[-1]} 加權指數 {C[-1]:,.0f}，比近一年最高收盤 {top:,.0f} 低 {(1-C[-1]/top)*100:.1f}%')
    mo=np.array([q[:7] for q in d]);end=np.r_[mo[1:]!=mo[:-1],False];c=ix[end];e=c.ewm(span=20,adjust=False).mean();up=(c>e).to_numpy()[::-1];run=int(np.argmin(up)) if not up.all() else len(up);print(f'月線時段：{PHASE[phase(ix)[-1]]}（到 {c.index[-1]} 為止連續 {run} 個月收在 20 月線上，本月底的 20 月線約 {e.iloc[-1]:,.0f}）')
    st,since,_,E=bear(C,ready(ix)[READY[0]])
    if not st[-1]:print(f'不在空頭。上一次築底完成在 {d[E[-1][1]]}，過了 {since[-1]} 個交易日');return
    a,_,lo=E[-1];print(f'空頭：{d[a]} 起，最低收盤 {lo:,.0f}，還沒築底完成');g=swings_of(C)[-1][1];N={}
    if len(g)>=2:
        i,j=g[-2:];nk=C[i:j+1].max()
        if 8<=j-i<=90 and abs(C[j]/C[i]-1)<=.05 and nk/min(C[i],C[j])>=1.08:N['W 底']=(nk,[i,j])
    if len(g)==3:
        i,j,k=g;nk=C[i:k+1].max();q=C[[i,j,k]]
        if 6<=j-i<=60 and 6<=k-j<=60 and q.max()/q.min()<=1.05 and nk/q.min()>=1.08:N['三重底']=(nk,g)
        if 5<=j-i<=60 and 5<=k-j<=60 and q[1]<q[0]*.98 and q[1]<q[2]*.98 and abs(q[2]/q[0]-1)<=.06 and nk/q[1]>=1.08:N['頭肩底']=(nk,g)
    for k,(nk,w) in N.items():print(f'  可能的{k}：低點 '+'、'.join(f'{d[t]} {C[t]:,.0f}' for t in w)+f'，收盤站上頸線 {nk:,.0f} 才算完成，還差 {(nk/C[-1]-1)*100:.1f}%')
    if not N:print('  目前沒有成形的底部')
if __name__=='__main__':
    if not SHP:sys.exit(__doc__)
    table();t0=time.time()
    if SHP[0]=='prep':
        for nm in SHP[1:]:print(nm,prep(nm),round(time.time()-t0),'秒',flush=True)
    if SHP[0]=='join':
        for nm in SHP[1:]:x=join(nm);print(nm,len(x),x.k.map(NAMES).value_counts().to_dict(),round(time.time()-t0),'秒',flush=True)
    if SHP[0]=='rest':
        for nm in SHP[1:]:print(nm,len(rest(nm)),round(time.time()-t0),'秒',flush=True)
    if SHP[0]=='show':show(SHP[1:] or ['挑選'])
    if SHP[0]=='when':when()
    if SHP[0]=='now':now()
    if SHP[0]=='find':print(SHP[1],SHP[2] if len(SHP)>2 else '',find(*SHP[1:]),round(time.time()-t0),'秒',flush=True)
