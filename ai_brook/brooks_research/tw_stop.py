"""第九十一階段：個股照原書的觸價單進出。規則見 goal80/protocol.md 的亥之九十一。

用法：python tw_stop.py run 樣本 週期… | r1 樣本 | show　樣本為 台股90、台股old、台股new、上櫃，週期為 日日 日週 週週 週月 月月
"""
import sys,time
STP=sys.argv[1:];sys.argv=['x.py','_']
from types import SimpleNamespace
from tw_layer2 import *
OUT=Path(__file__).resolve().parent/'goal80';TICK=.002;NEED=241
PAIRS={'日日':'DD','日週':'DW','週週':'WW','週月':'WM','月月':'MM'};MODE=['開盤','觸價'];INTO={'甲':'任何多頭訊號','乙':'順勢','丙':'拉回到均線','戊':'連兩根強紅 K','己':'S1 電子名單內','庚':'第二次訊號','辛':'第一次訊號'}
OFF={'T1':'任何空頭訊號，賺賠都賣','T2':'T1＋跌破訊號 K 低點停損','T3':'只理會強空頭','T4':'有賺看任何空頭，沒賺等強空頭'};G4=['挑選','驗證一','驗證二','上櫃']
def slim(nm):
    """只留電子股。上櫃為 tw_otc.py 組出的 2001–2010 年面板。"""
    if nm=='上櫃':p=Panel('otc');p.dates=p.dates.astype(str);p.ok[np.nanmax(p.last,1)/np.nanmin(p.last,1)>1e5]=False;p.use=(p.dates>='2001-12')&(p.dates<'2011')
    else:p=panel(nm)
    k=np.flatnonzero(np.isin(groups(p.codes),['半導體','其他電子'])&p.ok.any(1));q=SimpleNamespace(**{a:getattr(p,a)[k] for a in ('o','h','l','c','last','ok','can')},dates=p.dates,codes=p.codes[k],use=p.use,S=len(k),n=len(p.dates));del p;return q
def ahead(m):
    """每一天往後（含當天）第一個 True 的位置，沒有就是 n。"""
    n=m.shape[1];return np.minimum.accumulate(np.where(m,np.arange(n,dtype='int32'),np.int32(n))[:,::-1],axis=1)[:,::-1]
class Shop:
    """一個樣本的價格、訊號，以及兩種成交方式的買賣事件。"""
    def __init__(s,nm):
        q=s.q=slim(nm);n=s.n=q.n;s.nm=nm;live=np.isfinite(q.c)&np.isfinite(q.o)&np.isfinite(q.h)&np.isfinite(q.l);pre=np.full_like(q.last,np.nan);pre[:,1:]=q.last[:,:-1];lim=np.where(q.dates<'2015-06',.065,.095);lock=(q.h==q.l)&(q.o/pre-1<=-lim[None]);s.sell=ahead(live&~lock);s.O,s.H,s.L_,s.C,s.P=(x.ravel() for x in (q.o,q.h,q.l,q.c,q.last))
        s.pool=np.zeros((q.S,n),bool);s.pool[:,1:]=q.ok[:,:-1]&q.can[:,1:];s.pool[:,s.pool.sum(0)<20]=False   # 當天可以隨機買的股票
        mo=np.array([d[:7] for d in q.dates]);end=np.flatnonzero(np.r_[mo[1:]!=mo[:-1],True]);s.list=np.zeros((q.S,n),bool)
        for a,b in zip(end[:-1],end[1:]):
            if a<250:continue
            i=np.flatnonzero(q.ok[:,a]&q.can[:,a+1])
            if len(i)>=20:s.list[order(q,i,a)[:20 if len(i)>=40 else 10],a:b]=True
        s.F={}
    def frame_(s,k):
        """某一週期的多空訊號，以及每一天對應的前一根 K 棒。"""
        if k in s.F:return s.F[k]
        q=s.q;O,H,L,C,end=frame(q,k);((b,x),(a,_)),_=both(q,k);any_=np.logical_or.reduce(list(b.values()));bar=np.searchsorted(end,np.arange(s.n));m,first=s.repeat(any_,L);bull={'甲':any_,'乙':any_&x['順勢'],'丙':any_&x['拉回'],'戊':b['連二'],'庚':any_&m,'辛':any_&~first};s.F[k]=dict(H=H,L=L,end=end,bar=bar,first=np.r_[True,bar[1:]!=bar[:-1]],bull=bull,bear=np.logical_or.reduce(list(a.values())),strong=a['強勢']|a['連二']);return s.F[k]
    @staticmethod
    def repeat(m,L):
        """(庚) 前十根以內有過多頭訊號，而且之後跌破它的低點；以及前十根以內有沒有訊號。"""
        sh=lambda a,k,v:np.concatenate([np.full((a.shape[0],k),v,a.dtype),a[:,:-k]],1);second=np.zeros(m.shape,bool);prior=second.copy();low=L.copy()
        for k in range(1,11):y=sh(m,k,False);z=sh(L,k,np.nan);second|=y&(low<z);prior|=y;low=np.fmin(low,z)
        return second,prior
    def buys(s,k,a,mode):
        """進場事件、成交價與停損價。"""
        q,f=s.q,s.frame_(k);p=f['bar']-1;ok=p>=0;p=np.maximum(p,0);sd=f['end'][p];sig=f['bull']['甲' if a=='己' else a][:,p]&ok&(q.ok&q.use[None])[:,sd]
        if a=='己':sig&=s.list[:,sd]
        lev=f['H'][:,p]*(1+TICK);sl=f['L'][:,p]*(1-TICK)
        if mode=='開盤':ev=sig&f['first']&q.can;px=q.o
        else:
            ev=sig&q.can&(q.h>=lev);c=np.cumsum(ev,1,dtype='int32');start=np.r_[0,f['end'][:-1]+1][f['bar']];before=np.where(start>0,c[:,np.maximum(start-1,0)],0);ev&=(c-before)==1;px=np.fmax(q.o,lev)   # 每根訊號只成交一次
        ev=ev.copy();ev[:,max(s.n-NEED,0):]=False;return ev,px,sl
    def sells(s,k,mode):
        """空頭訊號的賣出事件與成交價。"""
        q,f=s.q,s.frame_(k);p=f['bar']-1;ok=p>=0;p=np.maximum(p,0);lev=f['L'][:,p]*(1-TICK);hit=f['first'][None] if mode=='開盤' else q.l<=lev;a=f['bear'][:,p]&ok&hit;b=f['strong'][:,p]&ok&hit;px=q.o if mode=='開盤' else np.fmin(q.o,lev);return dict(any=a.ravel(),strong=b.ravel(),na=ahead(a),ns=ahead(b),px=np.asarray(px).ravel(),bar=f['bar'],end=f['end'])
    def out(s,i,e,p0,sl,rule,X):
        """i 檔股票在 e 日用 p0 買進。回傳出場日（n 為沒有出場）與出場價倍數。"""
        n=s.n;d0=np.minimum(X['end'][X['bar'][e]]+1,n);nx=X['ns'] if rule=='T3' else X['na'];go=lambda t,a:np.where(a<n,nx[t,np.minimum(a,n-1)],n);x=go(i,d0)
        if rule=='T4':
            w=np.arange(len(i))
            while len(w):
                w=w[x[w]<n];at=i[w]*n+x[w];keep=X['strong'][at]|(COST(X['px'][at]/p0[w])>0);w=w[~keep];x[w]=go(i[w],x[w]+1)
        z=np.minimum(x,n-1);px=np.where(x<n,X['px'][i*n+z],np.nan)
        if rule=='T2':
            y=np.full(len(i),n);w=np.arange(len(i));bad=s.C[i*n+e]<=sl;y[bad]=np.minimum(e[bad]+1,n);w=w[~bad];q=e[w]+1;col=np.arange(32)
            while len(w):
                g=(q<n)&(q<=x[w]);w,q=w[g],q[g]
                if not len(w):break
                d=q[:,None]+col;h=(s.L_[i[w][:,None]*n+np.minimum(d,n-1)]<=sl[w][:,None])&(d<n);a=h.any(1);y[w[a]]=d[a,h[a].argmax(1)];w,q=w[~a],q[~a]+32
            z=np.minimum(y,n-1);ps=np.fmin(s.O[i*n+z],np.where(bad,np.inf,sl));t=(y==x)&(y<n);px=np.where(t,np.fmax(px,ps),np.where(y<x,ps,px));x=np.minimum(x,y)
        z=np.minimum(x,n-1);r=np.where(x<n,s.sell[i,z],n);late=r>x;zz=np.minimum(r,n-1);px=np.where(r<n,np.where(late|~np.isfinite(px),s.O[i*n+zz],px),s.P[i*n+n-1]);return r,px/p0
    def play(s,B,rule,X):
        """每檔股票一次一筆，賣出後隔天起才能再買。"""
        ev,px,sl=B;n=s.n;nxt=ahead(ev);i=np.arange(s.q.S);pos=np.zeros(s.q.S,int);R=[]
        while len(i):
            e=nxt[i,pos];g=e<n;i,e=i[g],e[g].astype(int)
            if not len(i):break
            p0=px[i,e];x,m=s.out(i,e,p0,sl[i,e],rule,X);R.append((i,e,x,m,1-sl[i,e]/p0));g=x+1<n;i,pos=i[g],x[g]+1
        return [np.concatenate(v) for v in zip(*R)] if R else None
    def rand(s,e,rng):
        """同一天開盤可以買的合格電子股，隨機一檔。沒有足夠股票的日子為 −1。"""
        ok=s.pool[:,e].any(0);j=rng.integers(0,s.q.S,len(e));b=ok&~s.pool[j,e]
        while b.any():j[b]=rng.integers(0,s.q.S,int(b.sum()));b=ok&~s.pool[j,e]
        return np.where(ok,j,-1)
    def era(s,e):
        d=s.q.dates[e];return np.full(len(e),'上櫃',object) if s.nm=='上櫃' else np.where(d<'2001','驗證一',np.where(d<'2016','挑選','驗證二'))
def run15(nm,pairs):
    s=Shop(nm);rng=np.random.default_rng(91);t0=time.time()
    for pr in pairs:
        a_,b_=PAIRS[pr];R=[]
        for mode in MODE:
            X=s.sells(b_,mode)
            for a in INTO:
                B=s.buys(a_,a,mode)
                for rule in OFF:
                    v=s.play(B,rule,X)
                    if v is None:continue
                    i,e,x,m,risk=v;r=COST(m);d=np.minimum(x,s.n-1)-e+1;j=s.rand(e,rng);g=j>=0;u=np.full(len(e),np.nan);pj=s.O[j[g]*s.n+e[g]].astype(float);u[g]=COST(s.out(j[g],e[g],pj,pj*(1-risk[g]),rule,X)[1]);c=s.era(e)
                    for k in np.unique(c.astype(str)):
                        q=c==k
                        if q.sum()>=30:R.append(dict(樣本=nm,週期=pr,成交=mode,進場=a,出場=rule,組=k,筆數=int(q.sum()),勝率=(r[q]>0).mean()*100,平均=r[q].mean()*100,賺均=r[q&(r>0)].mean()*100 if (q&(r>0)).any() else np.nan,賠均=r[q&(r<=0)].mean()*100 if (q&(r<=0)).any() else np.nan,日均=d[q].mean(),日中位=float(np.median(d[q])),未出場=(x[q]>=s.n).mean()*100,隨機勝率=np.nanmean(np.where(np.isfinite(u[q]),u[q]>0,np.nan))*100,隨機平均=np.nanmean(u[q])*100))
        pd.DataFrame(R).to_pickle(cache/f'tw_stop_{SAM.index(nm)}_{PAIRS[pr]}.pkl');print(nm,pr,'筆數',sum(x['筆數'] for x in R),round(time.time()-t0),'秒',flush=True)
# ---------- 原書「目標等於風險，至少六成」 ----------
def ratio(s,i,e,p0,sl,mult,L=240):
    """從隔天起，先碰到目標（風險的 mult 倍）為 1，先碰到停損或同一天都碰到為 0。回傳是否達標與淨報酬。"""
    n=s.n;up=p0+(p0-sl)*mult;a=np.arange(len(i));win=np.zeros(len(i),bool);px=np.full(len(i),np.nan);bad=s.C[i*n+e]<=sl;px[bad]=s.P[i[bad]*n+np.minimum(e[bad]+1,n-1)];a=a[~bad]
    for k in range(1,L+1):
        at=i[a]*n+np.minimum(e[a]+k,n-1);o,h,l=s.O[at],s.H[at],s.L_[at];dn=l<=sl[a];hit=~dn&(h>=up[a]);px[a[dn]]=np.fmin(o[dn],sl[a[dn]]);px[a[hit]]=up[a[hit]];win[a[hit]]=True;a=a[~(dn|hit)]
        if not len(a):break
    px[a]=s.P[i[a]*n+np.minimum(e[a]+L,n-1)];return win,COST(px/p0)
def first_r(nm):
    s=Shop(nm);rng=np.random.default_rng(92);R=[];t0=time.time()
    for k,lab in (('D','日'),('W','週'),('M','月')):
        for a in INTO:
            ev,px,sl=s.buys(k,a,'觸價');sig=s.buys(k,a,'開盤')[0].sum();i,e=np.nonzero(ev);p0=px[i,e].astype(float);st=sl[i,e].astype(float);j=s.rand(e,rng);g=(j>=0)&(st<p0);i,e,p0,st,j=(v[g] for v in (i,e,p0,st,j));pj=s.O[j*s.n+e].astype(float);c=s.era(e)
            for mult in (.5,1.,2.):
                w,r=ratio(s,i,e,p0,st,mult);u,v=ratio(s,j,e,pj,pj*st/p0,mult)
                for z in np.unique(c.astype(str)):
                    q=c==z
                    if q.sum()>=30:R.append(dict(樣本=nm,週期=lab,進場=a,倍數=mult,組=z,次數=int(q.sum()),成交比例=len(e)/max(sig,1)*100,風險=(1-st[q]/p0[q]).mean()*100,達標=w[q].mean()*100,平均=r[q].mean()*100,勝率=(r[q]>0).mean()*100,隨機達標=u[q].mean()*100,隨機平均=v[q].mean()*100))
    pd.DataFrame(R).to_pickle(cache/f'tw_stop_r_{SAM.index(nm)}.pkl');print(nm,len(R),round(time.time()-t0),'秒',flush=True)
def merge(z,K,n,C):
    """挑選期橫跨兩個樣本，依次數加權合併。"""
    x=z.copy()
    for c in C:x[c]=x[c].fillna(0)*x[n]
    g=x.groupby(K,sort=False)[[n,*C]].sum();return g[C].div(g[n],axis=0).join(g[n]).reset_index()
if __name__=='__main__':
    if not STP:sys.exit(__doc__)
    table()
    if STP[0]=='run':run15(STP[1],STP[2:] or list(PAIRS))
    if STP[0]=='r1':[first_r(nm) for nm in STP[1:]]
    if STP[0]=='show':
        z=pd.concat([pd.read_pickle(cache/f'tw_stop_{k}_{v}.pkl') for k in range(4) for v in PAIRS.values()],ignore_index=True);K=['週期','成交','進場','出場','組'];C=['勝率','平均','賺均','賠均','日均','日中位','未出場','隨機勝率','隨機平均'];t=merge(z,K,'筆數',C);t.to_csv(OUT/'tw_stop.csv',index=False,encoding='utf-8-sig',float_format='%.2f');P=t.pivot(index=K[:-1],columns='組');w,m=P['勝率'],P['平均'];print('組合',len(P),'筆數',int(t.筆數.sum()))
        a,b=(P.xs(k,level='成交') for k in ('觸價','開盤'));dw,dm=(a[c]-b[c] for c in ('勝率','平均'));print('\n一、觸價減開盤，全部組合平均');print(pd.DataFrame({'勝率差':dw[G4].mean(),'每筆差':dm[G4].mean(),'開盤勝率':b['勝率'][G4].mean(),'觸價勝率':a['勝率'][G4].mean(),'開盤每筆':b['平均'][G4].mean(),'觸價每筆':a['平均'][G4].mean()}).round(2).T.to_string());print('標準一',bool((dw[G4].mean()>=3).all() and (dm[G4].mean()>=.3).all()))
        r=w-P['隨機勝率'];two=(w[G4]>=70).all(axis=1)&(m['挑選']>=5)&(m[G4[1:]]>=3).all(axis=1)&(r[G4]>=3).all(axis=1);print('\n二、可用的做法',int(two.sum()),'｜勝率四組都 70% 以上',int((w[G4]>=70).all(axis=1).sum()),'｜比隨機高 3 點以上而且四組都成立',int((r[G4]>=3).all(axis=1).sum()),'｜最高的最低勝率',round(w[G4].min(axis=1).max(),1))
        x=t.copy();x['格']=[f'{u:.0f}/{v:+.1f}（{p:.0f}/{q:+.1f}）{d:.0f}日' for u,v,p,q,d in zip(x.勝率,x.平均,x.隨機勝率,x.隨機平均,x.日中位)]
        for k in OFF:print('\n',k,OFF[k],'｜勝率/每筆（隨機）持有中位');print(x[(x.出場==k)&x.進場.isin(['甲','己'])].pivot(index=['進場','週期','成交'],columns='組',values='格')[G4].reindex([(i,p,c) for i in ('甲','己') for p in PAIRS for c in MODE]).to_string())
        o=w[G4].min(axis=1).sort_values(ascending=False).index[:12];print('\n四組最低勝率最高的 12 種');print(pd.DataFrame({g:[f'{w[g][q]:.0f}/{m[g][q]:+.1f}（{P["隨機勝率"][g][q]:.0f}/{P["隨機平均"][g][q]:+.1f}）' for q in o] for g in G4},index=o).to_string())
        y=pd.concat([pd.read_pickle(cache/f'tw_stop_r_{k}.pkl') for k in range(4)],ignore_index=True);y=merge(y,['週期','進場','倍數','組'],'次數',['成交比例','風險','達標','平均','勝率','隨機達標','隨機平均']);y.to_csv(OUT/'tw_stop_r.csv',index=False,encoding='utf-8-sig',float_format='%.2f');y['格']=[f'{a:.0f}（{b:.0f}）{c:+.1f}' for a,b,c in zip(y.達標,y.隨機達標,y.平均)]
        for k in (1.,.5,2.):print(f'\n目標為風險的 {k} 倍：先達標的比例（隨機）每筆淨賺');print(y[y.倍數==k].pivot(index=['週期','進場'],columns='組',values='格')[G4].reindex([(a,b) for a in '日週月' for b in INTO]).to_string())
        h=y[y.倍數==1].pivot(index=['週期','進場'],columns='組',values='達標')[G4];print('\n三、四組都至少六成',h.index[(h>=60).all(axis=1)].tolist(),'最高的最低值',round(h.min(axis=1).max(),1),h.min(axis=1).idxmax());v=merge(y[y.倍數==1],['進場','組'],'次數',['達標','隨機達標']).pivot(index='進場',columns='組',values='達標')[G4];d=v.loc['庚']-v.loc['辛'];print('四、第二次減第一次',d.round(1).to_dict(),'成立',int((d>=3).sum())>=3);print('觸價成交比例與平均風險');print(y[(y.倍數==1)&(y.進場=='甲')].pivot(index='週期',columns='組',values='成交比例').round(0).to_string(),'\n',y[(y.倍數==1)&(y.進場=='甲')].pivot(index='週期',columns='組',values='風險').round(1).to_string())
