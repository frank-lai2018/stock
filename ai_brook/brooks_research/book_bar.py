"""第七十六階段：單根 K 棒的多頭與空頭訊號有沒有預測力。規則見 goal80/protocol.md 的亥之七十六。

用法：python book_bar.py run 樣本 | show　樣本為 book_pick 的二十個
空頭訊號是把價格上下顛倒後，用同一組多頭規則判斷。
"""
import sys,time
BAR=sys.argv[1:]
from pathlib import Path
from book_lib import *
OUT=Path(__file__).resolve().parent/'goal80'
OLD=['台股old','台股new','台股90','美股','日本','英國','歐陸','香港','澳洲','加拿大'];VAL=['韓國','印度','東南亞','拉丁美洲','北歐','美國中型','美國小型','中國','日本隨機','香港隨機'];S20=OLD+VAL
SIG=['反轉','兩K','外包','內包','強勢','光頭','雙底','連二','連三'];CTX=['全部','順勢','拉回','新低','逆勢'];NEWLOW={'D':60,'W':26,'M':12};MAIN={'D':20,'W':60,'M':120};HOR=(5,20,60,120,240)
SPAN={'台股old':('2000-12','2011'),'台股new':('2010-12','2099'),'台股90':('1993','2001'),'美股':('1984-12','2099')}
def panel(nm):
    """股價面板。p.use 為可以進場的日期範圍，避免三段台股重複計算。"""
    tag={'台股old':'old','台股new':'new','台股90':'n90','美股':'us'}.get(nm) or (f'x{OLD.index(nm)-4}' if nm in OLD else f'y{VAL.index(nm)}' if VAL.index(nm)<7 else f'z{VAL.index(nm)-7}b')
    if tag in ('old','new'):   # 台股加入已下市股票
        w=cache/f'book_{tag}d.npz'
        if not w.exists():
            v=sys.argv;sys.argv=['x.py','_']
            from book_unify import pool
            sys.argv=v;p=pool(tag);np.savez(w,**{k:getattr(p,k) for k in ('o','h','l','c','last','ok','can','amount','dates','codes')})
        tag+='d'
    p=Panel(tag)
    bad=np.nanmax(p.last,1)/np.nanmin(p.last,1)>1e5;p.ok[bad]=False   # 還原價錯誤，例如 Yahoo 的 TAH.AX 早年變成 0
    p.dates=p.dates.astype(str);p.S,p.n=p.c.shape;lo,hi=SPAN.get(nm,('1990','2099'));p.use=(p.dates>=lo)&(p.dates<hi);return p
# ---------- 訊號 ----------
def own(O,H,L,C):
    """每檔股票只留自己有交易的 K 棒，往前靠攏，當地假日或停牌就不會打斷前後關係。"""
    ok=np.isfinite(C)&np.isfinite(O)&np.isfinite(H)&np.isfinite(L);k=np.argsort(~ok,axis=1,kind='stable');tail=np.arange(C.shape[1])[None]>=ok.sum(1)[:,None]
    return [np.where(tail,np.nan,np.take_along_axis(x,k,1)).astype('float32') for x in (O,H,L,C)],k,tail
def back(m,k,tail):r=np.zeros(m.shape,bool);np.put_along_axis(r,k,m&~tail,1);return r
def lagb(m,n=1):r=np.zeros(m.shape,bool);r[:,n:]=m[:,:-n];return r
def bull(O,H,L,C,N):
    """九種多頭訊號與五種位置。輸入上下顛倒的價格就是空頭訊號。"""
    g=np.abs(C)*1e-6;R=H-L;B=C-O;red=B>g;Op,Hp,Lp,Cp,Rp,Bp=(lag(x) for x in (O,H,L,C,R,B));A=lag(roll(np.maximum(R,np.maximum(np.abs(H-Cp),np.abs(L-Cp))),20,'mean',15));Ap=lag(A);h5=lag(roll(H,5,'max'));up,dn=H-C,O-L
    big=red&(B>=.5*R);third=(C-L)>=R*2/3-g;full_=big&(R>=.7*A);s={}
    s['反轉']=(L<Lp-g)&red&(C>Cp+g)&(dn>=R/3-g)&(up<=R/5+g)&(R>=.5*A)
    s['兩K']=(Bp<-g)&(-Bp>=.5*Rp)&(Rp>=.7*Ap)&big&(B>=-.7*Bp)&(C>=Cp+.8*(Op-Cp)-g)
    s['外包']=(H>Hp+g)&(L<Lp-g)&red&third&(C>Cp+g)
    s['內包']=(Hp<=lag(Hp)+g)&(Lp>=lag(Lp)-g)&red&(C>Hp+g)
    s['強勢']=red&(B>=.6*R)&(R>=1.3*A)&(up<=R/5+g)&(C>h5+g)
    s['光頭']=full_&(up<=.02*R+g)
    s['雙底']=(np.abs(L-Lp)<=.1*A)&(Bp<-g)&red&third
    s['連二']=full_&lagb(full_)&(C>Cp+g)&(C>lag(h5)+g)
    s['連三']=big&lagb(big)&lagb(big,2)&(C>Cp+g)&(Cp>lag(Cp)+g)
    E=ema(C);e=np.abs(E);low3=np.fmin(L,np.fmin(Lp,lag(Lp)));x={'全部':np.isfinite(A),'順勢':(C>E)&(E>lag(E,5)),'拉回':(E>lag(E,10))&(low3<=E+.01*e)&(C>=E-.02*e),'新低':low3<=lag(roll(L,N-3,'min'),3)+g,'逆勢':(C<E)&(E<lag(E,5))}
    return {k:v&x['全部'] for k,v in s.items()},x
def both(p,kind):
    """某一週期的多頭與空頭訊號，排成原本的 K 棒位置。最後一根週月 K 可能還沒走完，不用。"""
    O,H,L,C,end=frame(p,kind);(O,H,L,C),k,tail=own(O,H,L,C);r=[]
    for a in ((O,H,L,C),(-O,-L,-H,-C)):
        s,x=bull(*a,NEWLOW[kind]);s,x=({n:back(m,k,tail) for n,m in d.items()} for d in (s,x))
        if kind!='D':
            for m in s.values():m[:,-1]=False
        r.append((s,x))
    return r,end
# ---------- 衡量 ----------
def race(p,use,U=.1,L=240):
    """隔日開盤買進後，先漲 U 為 1，先跌 U 為 0，同一天都碰到算 0，都沒碰到看期末漲跌。"""
    i,t=np.nonzero(use);e=p.o[i,t+1];up=e*(1+U)*(1-EPS);dn=e*(1-U)*(1+EPS);live=np.isfinite(p.c);h=np.where(live,p.h,-np.inf).astype('float32').ravel();l=np.where(live,p.l,np.inf).astype('float32').ravel();at=i*p.n+t;w=np.empty(len(i),'float32');a=np.arange(len(i))
    for k in range(1,L+1):
        q=at[a]+k;d=l[q]<=dn[a];u=~d&(h[q]>=up[a]);w[a[d]]=0;w[a[u]]=1;a=a[~(d|u)]
        if not len(a):break
    w[a]=p.last[i[a],t[a]+L]>e[a];W=np.full(p.c.shape,np.nan,'float32');W[i,t]=w;return W
def study(nm):
    p=panel(nm);use=p.ok&p.use[None];use[:,:-1]&=p.can[:,1:];use[:,max(p.n-241,0):]=False;use&=use.sum(0)>=20;mean=lambda x:np.nansum(np.where(use,x,0),axis=0,dtype=float)/np.maximum(use.sum(0),1)
    W=race(p,use);D={'先漲':(W-mean(W)[None]).astype('float32')};buy=np.full(p.c.shape,np.nan,'float32');buy[:,:-1]=p.o[:,1:]
    for h in HOR:x=np.full(p.c.shape,np.nan,'float32');x[:,:-h]=np.minimum(p.last[:,h:]/buy[:,:-h]-1,2);D[h]=(x-mean(x)[None]).astype('float32');D[f'勝{h}']=((COST(1+x)>0)-mean((COST(1+x)>0).astype('float32'))[None]).astype('float32')
    mo=np.unique(np.array([d[:7] for d in p.dates]),return_inverse=True)[1];rows=[]
    for kind in 'DWM':
        r,end=both(p,kind)
        for side,(s,x) in zip(('多頭','空頭'),r):
            for a,m in s.items():
                i,b=np.nonzero(m);t=end[b];g=use[i,t];i,b,t=i[g],b[g],t[g]
                for c in CTX:
                    q=x[c][i,b];j,u=i[q],t[q];o=dict(樣本=nm,週期=kind,方向=side,訊號=a,位置=c,次數=len(j))
                    if len(j):
                        v=D['先漲'][j,u];n=np.bincount(mo[u]);y=np.bincount(mo[u],v)[n>0]/n[n>0];o.update(月數=len(y),先漲=W[j,u].mean()*100,先漲差=v.mean()*100,t值=y.mean()/(y.std(ddof=1)/len(y)**.5) if len(y)>5 else np.nan,**{f'超額{h}':D[h][j,u].mean()*100 for h in HOR},**{f'勝差{h}':D[f'勝{h}'][j,u].mean()*100 for h in HOR})
                    rows.append(o)
    z=pd.DataFrame(rows);z['基準先漲']=float(np.nanmean(W))*100;return z
def show():
    z=pd.concat([pd.read_pickle(cache/f'bar_sig_{k}.pkl') for k in range(20)],ignore_index=True);z.to_csv(OUT/'bar_signals_each.csv',index=False,encoding='utf-8-sig',float_format='%.3f');z['組']=np.where(z.樣本.isin(OLD),'挑選','驗證');R=[]
    for (k,side,a,c),d in z.groupby(['週期','方向','訊號','位置'],sort=False):
        o=dict(週期=k,方向=side,訊號=a,位置=c);h=MAIN[k];f=1 if side=='多頭' else -1;ok=[]
        for lab,need,share in (('挑選',3,.8),('驗證',1.5,.7)):
            v=d[(d.組==lab)&(d.次數>=100)];o.update({f'{lab}樣本':len(v),f'{lab}次數':int(d[d.組==lab].次數.sum()),f'{lab}先漲':v.先漲.mean(),f'{lab}差':v.先漲差.mean(),f'{lab}同向':int((v.先漲差*f>0).sum()),f'{lab}超額':v[f'超額{h}'].mean(),f'{lab}勝差':v[f'勝差{h}'].mean(),f'{lab}超額20':v.超額20.mean()})
            ok.append(len(v)>=8 and o[f'{lab}差']*f>=need and o[f'{lab}同向']>=share*len(v) and o[f'{lab}超額']*f>0)
        o['次數不足']=o['挑選樣本']<8 or o['驗證樣本']<8;o['挑選通過'],o['有用']=ok[0],all(ok);R.append(o)
    t=pd.DataFrame(R);t.to_csv(OUT/'bar_signals.csv',index=False,encoding='utf-8-sig',float_format='%.2f');return z,t
if __name__=='__main__':
    if not BAR:sys.exit(__doc__)
    table();t0=time.time()
    if BAR[0]=='run':
        for nm in BAR[1:]:z=study(nm);z.to_pickle(cache/f'bar_sig_{S20.index(nm)}.pkl');print(nm,len(z),'日線訊號',int(z[(z.週期=='D')&(z.位置=='全部')].次數.sum()),'基準',round(z.基準先漲.iloc[0],1),round(time.time()-t0),'秒',flush=True)
    if BAR[0]=='show':
        z,t=show();print('格數',len(t),'次數不足',int(t.次數不足.sum()),'挑選通過',int(t.挑選通過.sum()),'有用',int(t.有用.sum()));C=['週期','方向','訊號','位置','挑選次數','挑選先漲','挑選差','挑選同向','挑選超額','驗證先漲','驗證差','驗證同向','驗證超額','有用'];print(t[t.挑選通過][C].round(1).to_string(index=False))
        for k in 'DWM':
            for side in ('多頭','空頭'):x=t[(t.週期==k)&(t.方向==side)];print('\n',FRAMES[k],side,'先漲 10% 比同日平均多幾點，挑選／驗證');x=x.assign(格=[f'{a:+.1f}/{b:+.1f}' for a,b in zip(x.挑選差,x.驗證差)]);print(x.pivot(index='訊號',columns='位置',values='格').reindex(SIG)[CTX].to_string())
