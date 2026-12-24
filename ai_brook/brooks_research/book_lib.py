"""三本書型態研究的共用工具：還原股價面板、日週月 K 線、12 種型態偵測、持有路徑。

型態定義見 goal80/protocol.md 的「酉」。所有訊號在該根 K 棒收盤後確定，隔一交易日開盤買進。
"""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
from pathlib import Path
import numpy as np,pandas as pd
root=Path(__file__).resolve().parent;cache=root/'cache';OUT=root/'goal80'
EPS=1e-7;COST=lambda g:g*.999/1.001-1-.006
HIGH={'D':60,'W':52,'M':24}   # 各週期的「新高」回看根數
NAMES={'TREND20':'連續20根不碰均線','GB20':'強勢後第一次碰均線','MAGB':'第一次整根落到均線下','H1':'急漲後第一次小拉回','H2MA':'兩段式拉回到均線','WEDGE':'三推回檔',
 'DBBF':'回檔雙底','BOP':'突破後回測','TRB':'多頭後的箱底','SPIKE':'連續長紅突破','DEEP':'深回檔','TRAP':'失敗的空頭反轉'}
FRAMES={'D':'日線','W':'週線','M':'月線'}

# ---------- 股價面板 ----------
def build(tag):
    """把兩個資料來源整理成相同格式並存檔。new 為資料庫 2010 年起，old 為 Yahoo 2000 至 2013 年。"""
    if tag=='new':
        from goal_data import raw,dates,codes,prices,eligible
        P=prices();ok=eligible(P);amt=np.asarray(raw[:,4]);days=dates
        limit=np.where(days>='2015-06-01',.095,.065)
    else:
        import goal_h1_bear as y
        codes,A,_,ok,_=y.build();P={k:A[k] for k in ('open','high','low','close')};amt=A['value'];days=np.array(y.cal);limit=np.full(len(days),.065)
    o,h,l,c=(np.asarray(P[k],'float32') for k in ('open','high','low','close'));live=np.isfinite(c)&np.isfinite(o)&np.isfinite(h)&np.isfinite(l)
    last=pd.DataFrame(np.where(live,c,np.nan).T).ffill().to_numpy('float32').T;prev=np.full_like(last,np.nan);prev[:,1:]=last[:,:-1]
    gap=o/prev-1;can=live&~((h==l)&(gap>=limit[None]))&(np.abs(gap)<.5)   # 開盤買得到：有交易、沒有鎖漲停
    amount=pd.DataFrame(np.nan_to_num(amt).T).rolling(20,min_periods=15).mean().to_numpy('float32').T
    np.savez(cache/f'book_{tag}.npz',o=np.where(live,o,np.nan).astype('float32'),h=np.where(live,h,np.nan).astype('float32'),l=np.where(live,l,np.nan).astype('float32'),c=np.where(live,c,np.nan).astype('float32'),last=last,ok=ok,can=can,amount=amount,value=np.where(live,np.nan_to_num(amt),0).astype('float32'),dates=np.asarray(days).astype(str),codes=np.asarray(codes))
class Panel:
    def __init__(s,tag):
        f=cache/f'book_{tag}.npz'
        if not f.exists():build(tag)
        z=np.load(f);s.tag=tag
        for k in z.files:setattr(s,k,z[k])
        s.S,s.n=s.c.shape
    def window(s,L):
        """持有路徑用的陣列。停牌日高點為 −inf、低點為 inf，不會成交。"""
        if getattr(s,'L',None)!=L:
            live=np.isfinite(s.c);view=lambda x:np.lib.stride_tricks.sliding_window_view(x,L,axis=1)
            s.view=view(np.where(live,s.h,-np.inf).astype('float32')),view(np.where(live,s.l,np.inf).astype('float32')),view(np.where(live,s.o,s.last).astype('float32')),view(s.last);s.L=L
        return s.view
    def paths(s,i,t,L):
        """相對於隔日開盤買價的 高、低、開、收，欄 0 為買進當天。i 與 t 等長。"""
        e=s.o[i,t+1][:,None];return tuple(v[i,t+1]/e for v in s.window(L))
    def entry(s,i,t,L):
        """隔日買得到，而且有完整 L 日資料。"""
        t=np.asarray(t);good=t+L<s.n;return good&s.can[i,np.minimum(t+1,s.n-1)]

# ---------- 日週月 K 線 ----------
def frame(p,kind):
    """回傳 開高低收 與每根 K 棒最後一個交易日的位置。沒有交易的 K 棒為 NaN。"""
    if kind=='D':return p.o,p.h,p.l,p.c,np.arange(p.n)
    d=pd.to_datetime(p.dates);key=d.year*100+d.month if kind=='M' else d.isocalendar().year*100+d.isocalendar().week
    key=np.asarray(key);start=np.flatnonzero(np.r_[True,key[1:]!=key[:-1]]);end=np.r_[start[1:]-1,p.n-1]
    h=np.fmax.reduceat(p.h,start,axis=1);l=np.fmin.reduceat(p.l,start,axis=1);live=np.isfinite(p.c);pos=np.arange(p.n)
    first=np.minimum.reduceat(np.where(live,pos,p.n),start,axis=1);final=np.maximum.reduceat(np.where(live,pos,-1),start,axis=1);r=np.arange(p.S)[:,None];any_=final>=0
    return np.where(any_,p.o[r,np.minimum(first,p.n-1)],np.nan),h,l,np.where(any_,p.c[r,final],np.nan),end
def roll(x,w,k,least=None):return getattr(pd.DataFrame(x.T).rolling(w,min_periods=least or w),k)().to_numpy('float32').T
def lag(x,n=1):
    a=np.full_like(x,np.nan,dtype='float32');a[:,n:]=x[:,:-n];return a
def ema(c,n=20):return pd.DataFrame(c.T).ewm(span=n,adjust=False,min_periods=n).mean().to_numpy('float32').T

# ---------- 型態偵測 ----------
def detect(O,H,L,C,N):
    """逐根掃描。回傳 {型態: (股票, K棒) 布林}、前高、回檔低點與前一段起漲點。"""
    S,B=H.shape;live=np.isfinite(C);C=pd.DataFrame(C.T).ffill().to_numpy('float32').T
    O,H,L=(np.where(live,x,C) for x in (O,H,L));Cp,Hp,Lp=lag(C),lag(H),lag(L)
    E=ema(C);A=roll(np.maximum(H-L,np.maximum(np.abs(H-Cp),np.abs(L-Cp))),20,'mean',15);Ap=lag(A)
    hh,ll,h20,l20=lag(roll(H,N,'max')),lag(roll(L,N,'min')),lag(roll(H,20,'max')),lag(roll(L,20,'min'));base20=lag(roll(L,N,'min'),21)
    rng=np.maximum(H-L,1e-9);tol=C*1e-6;half=(C-L)>=.5*rng-tol;third=(C-L)>=rng*2/3-tol;red=C>O;up=H>Hp;turn=up&half&live
    rise=lambda k:E>lag(E,k)
    r5,r10,r20=rise(5),rise(10),rise(20);above=L>E;under=H<E
    step=(L>Lp)&(C>Cp);four=roll(step.astype('float32'),4,'sum')==4;reds=roll(red.astype('float32'),4,'sum')>=3
    s={k:np.zeros((S,B),bool) for k in NAMES};top_=np.full((S,B),np.nan,'float32');low_=top_.copy();base_=top_.copy()
    run=np.zeros(S,int);since=np.zeros(S,int);wait_g=np.zeros(S,int);wait_m=np.zeros(S,int);wait_b=np.zeros(S,int);wait_t=np.zeros(S,int);level=np.full(S,np.nan);touched=np.zeros(S,bool);bear=np.full(S,np.nan)
    top=np.full(S,np.nan);base=top.copy();tb=np.full(S,-999);low=np.full(S,np.inf);seg=low.copy();segbar=np.zeros(S,int);cnt=np.zeros(S,int);armed=np.zeros(S,bool);near=np.zeros(S,bool);fast=np.zeros(S,bool);deep=np.zeros(S,bool)
    p=np.full((3,S),np.nan);pb=np.zeros((3,S),int);who=np.arange(S);last_r=np.full(S,-99);last_s=np.full(S,-99)
    for b in range(21,B):
        on=live[:,b]&np.isfinite(E[:,b]);h,l,c,e=H[:,b],L[:,b],C[:,b],E[:,b];go=turn[:,b]&on
        # 均線類
        was=run.copy();run=np.where(above[:,b]&on,run+1,np.where(on,0,run));s['TREND20'][:,b]=on&(run==20)
        wait_g=np.where(on&(was>=20)&(l<=e),5,wait_g);hit=go&(wait_g>0);s['GB20'][:,b]=hit;wait_g=np.where(hit,0,np.maximum(wait_g-1,0))
        hit=go&(wait_m>0);s['MAGB'][:,b]=hit;wait_m=np.where(hit,0,np.maximum(wait_m-1,0));u=under[:,b]&on;wait_m=np.where(u&(since>=20)&r10[:,b],5,wait_m);since=np.where(u,0,since+1)
        # 新高後的回檔，逐次計算轉強
        new=on&(h>=hh[:,b]);top=np.where(new,h,top);base=np.where(new,ll[:,b],base);tb=np.where(new,b,tb);fast=np.where(new,four[:,b]&reds[:,b],fast)
        for x,v in ((low,np.inf),(seg,np.inf)):x[new]=v
        cnt[new]=0;armed[new]=False;near[new]=False;deep[new]=False;p[:,new]=np.nan
        q=on&~new&np.isfinite(top);dn=q&(l<seg);seg=np.where(dn,l,seg);segbar=np.where(dn,b,segbar);low=np.where(q,np.minimum(low,l),low);near|=q&(l<=e*1.02)
        fire=q&armed&up[:,b];k=np.minimum(cnt,2);w=who[fire];p[k[w],w]=seg[w];pb[k[w],w]=segbar[w];cnt=np.where(fire,cnt+1,cnt);seg=np.where(fire,np.inf,seg);armed=np.where(fire,False,np.where(q&~up[:,b],True,armed))
        age=b-tb;back=(top-low)/np.maximum(top-base,1e-9);g=fire&half[:,b];ok75=back<.75
        s['H1'][:,b]=g&(cnt==1)&(age<=3)&fast
        s['H2MA'][:,b]=g&(cnt==2)&(age<=20)&near&r5[:,b]&ok75
        s['WEDGE'][:,b]=g&(cnt==3)&(age<=30)&(p[0]>p[1])&(p[1]>p[2])&r20[:,b]&ok75
        s['DBBF'][:,b]=g&(cnt==2)&(age<=30)&(np.abs(p[1]-p[0])<=.5*A[:,b])&(pb[1]-pb[0]>=3)&r20[:,b]&ok75
        hit=g&(cnt>=2)&(back>=.55)&(back<=.75)&~deep&(age<=N);s['DEEP'][:,b]=hit;deep|=hit
        # 突破後回測
        hit=go&(wait_b>0)&((l<=level*1.02)|touched)&(c>=level);s['BOP'][:,b]=hit;touched=np.where(wait_b>0,touched|(l<=level*1.02),False);wait_b=np.where(hit,0,np.maximum(wait_b-1,0))
        br=on&(c>h20[:,b])&(c-O[:,b]>=.5*Ap[:,b])&third[:,b]&(wait_b==0)&~hit;level=np.where(br,h20[:,b],level);wait_b=np.where(br,8,wait_b);touched=np.where(br,False,touched)
        # 箱底
        rh,rl=h20[:,b],l20[:,b];size=rh-rl;hit=on&half[:,b]&(size<=.5*(rh-base20[:,b]))&(l<=rl+.15*size)&(c>rl)&(b-last_r>10);s['TRB'][:,b]=hit;last_r=np.where(hit,b,last_r)
        # 連續長紅
        three=red[:,b]&red[:,b-1]&red[:,b-2]&third[:,b]&third[:,b-1]&third[:,b-2]&(c>C[:,b-1])&(C[:,b-1]>C[:,b-2]);hit=on&three&(c-O[:,b-2]>=2.5*A[:,b-3])&(c>hh[:,b-2])&(b-last_s>10);s['SPIKE'][:,b]=hit;last_s=np.where(hit,b,last_s)
        # 失敗的空頭反轉
        hit=on&(wait_t>0)&(c>bear);s['TRAP'][:,b]=hit;wait_t=np.where(hit,0,np.maximum(wait_t-1,0));bad=on&(age<=10)&(O[:,b]-c>=Ap[:,b])&(c<e);bear=np.where(bad,h,bear);wait_t=np.where(bad,5,wait_t)
        top_[:,b]=np.fmax(top,h20[:,b]);low_[:,b]=np.where(np.isfinite(low),low,l);base_[:,b]=base
    return s,top_,low_,base_
def signals(p,kind):
    """所有型態的訊號清單，只留下當天合格、隔天買得到的股票。"""
    O,H,L,C,end=frame(p,kind);s,top,low,base=detect(O,H,L,C,HIGH[kind]);out=[]
    for k,m in s.items():
        i,b=np.nonzero(m);t=end[b];g=(t+1<p.n);i,b,t=i[g],b[g],t[g];g=p.ok[i,t]&p.can[i,t+1];i,b,t=i[g],b[g],t[g]
        out.append(pd.DataFrame(dict(setup=k,frame=kind,i=i,t=t,top=top[i,b],low=low[i,b],base=base[i,b])))
    d=pd.concat(out,ignore_index=True);d['date']=p.dates[d.t];return d
def era(d):return np.select([d<'2011',d<'2016',d<'2020'],['2001–10','2011–15','2016–19'],'2020 起')
ERAS=('2001–10','2011–15','2016–19','2020 起')

# ---------- 出場 ----------
def barrier(M,up,dn):
    """先碰到 +up 還是 −dn。同一天都碰到先算停損。回傳淨報酬、是否先到上方、天數。沒碰到以期末收盤計算。"""
    h,l,o,c=M;L=c.shape[1];up,dn=(np.broadcast_to(np.asarray(v,'float32'),(len(c),))[:,None] for v in (up,dn));a=h>=(1+up)*(1-EPS);b=l<=(1-dn)*(1+EPS);ka=np.where(a.any(1),a.argmax(1),L+9);kb=np.where(b.any(1),b.argmax(1),L+9);r=np.arange(len(c))
    stop=(kb<=ka)&(kb<L);win=~stop&(ka<L);j=np.where(stop,kb,np.where(win,ka,L-1));px=np.where(stop,np.minimum(o[r,j],1-dn[:,0]),np.where(win,1+up[:,0],c[:,-1]));net=COST(px);return net,win|(~stop&~win&(net>0)),j+1
def crash_levels(p):
    """每個交易日的加碼跌幅：大跌未確認時為 0，其餘 15%。"""
    from goal_steps import dips
    return dips(p.dates).astype('float32')
def h2_exit(M,x,g):
    """H2 出場，允許每筆的買進日不同。x 為 (筆, 日) 的加碼跌幅，g 為停利時程。邏輯與 goal_steps.play 相同。"""
    h,l,o,c=M;L=c.shape[1];g=g[:L];r=np.arange(len(c));level=np.where(x>0,1-x,-np.inf);dip=l<=level*(1+EPS);a=dip.any(1);k=np.where(a,dip.argmax(1),L+9);m=np.minimum(k,L-1);p2=np.where(a,np.minimum(o[r,m],level[r,m]),1.);avg=2/(1+1/p2);day=np.arange(L)[None]
    goal=np.where(day>k[:,None],avg[:,None],1.)*(1+g[None]);hit=(h>=goal*(1-EPS))&(day!=k[:,None]);won=hit.any(1);j=np.where(won,hit.argmax(1),L-1);moved=np.r_[False,g[1:]<g[:-1]][j]|(j==k+1);px=np.where(won,np.where(moved,np.maximum(goal[r,j],o[r,j]),goal[r,j]),c[r,j]);units=np.where(a&(k<=j),2,1);return COST(px/np.where(units==2,avg,1.)),j+1,units,won
def outcomes(p,i,t,step=4000):
    """每筆訊號的兩種結果：先漲 20% 還是先跌 20%（480 日），以及 H2 出場（960 日）。資料不足為 NaN。"""
    from goal_steps import CURVES
    i=np.asarray(i);t=np.asarray(t);out=np.full((len(i),5),np.nan,'float32');view=np.lib.stride_tricks.sliding_window_view(np.r_[crash_levels(p),np.zeros(960,'float32')],960);live=p.can[i,np.minimum(t+1,p.n-1)]
    for flag,L in ((live&(t+961<p.n),960),(live&(t+961>=p.n)&(t+481<p.n),480)):
        w=np.flatnonzero(flag)
        for k in range(0,len(w),step):
            q=w[k:k+step];M=p.paths(i[q],t[q],L);net,win,day=barrier(tuple(v[:,:480] for v in M),.2,.2);out[q,0]=win;out[q,1]=net;out[q,2]=day
            if L==960:r,day,_,_=h2_exit(M,view[t[q]+1],CURVES['乙']);out[q,3]=r;out[q,4]=day
    return pd.DataFrame(out,columns=['w20','r20','d20','h2r','h2d'])
def controls(p,t,n=3,seed=23):
    """每筆訊號在同一天隨機抽 n 檔合格而且買得到的股票。t 必須由小到大。"""
    rng=np.random.default_rng(seed);t=np.asarray(t);assert (np.diff(t)>=0).all();c=np.empty((len(t),n),int);cut=np.r_[0,np.flatnonzero(np.diff(t))+1,len(t)]
    for a,b in zip(cut[:-1],cut[1:]):c[a:b]=rng.choice(np.flatnonzero(p.ok[:,t[a]]&p.can[:,t[a]+1]),(b-a,n))
    return c
def table():
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',260);pd.set_option('display.max_columns',60);pd.set_option('display.max_rows',400)
if __name__=='__main__':
    import sys,time
    t0=time.time();build(sys.argv[1]);p=Panel(sys.argv[1]);print(sys.argv[1],p.c.shape,p.dates[0],p.dates[-1],'合格比例',round(float(p.ok.mean()),3),'秒',round(time.time()-t0))
