"""第八十九階段：電子籃的兩層 K 棒出場，不限持有時間。規則見 goal80/protocol.md 的亥之八十九。

用法：python tw_layer.py run 台股90|台股old|台股new | show | more
run 把每籃的走勢與 K 棒訊號存進快取，show 組合 240 種出場並列出結果，more 補充真假訊號的差距，以及和「抱滿幾天就賣」比較。
"""
import sys
LAY=sys.argv[1:];sys.argv=['x.py','_']
from types import SimpleNamespace
from tw_main import *
OUT=Path(__file__).resolve().parent/'goal80';N=MAX+2
ENTRY=['直接買','等日K多頭','等週K多頭'];FLAG=['日','週','週強','月','月強']
TAKE=[*[('固定',x) for x in (.05,.10,.15,.20,.30)],*[('日K',x) for x in (0.,.05,.10,.15,.20)],*[('週K',x) for x in (0.,.05,.10,.15,.20)],('無',9.)]
CUT=['不認賠','週強','月','月強','120日'];BAR=['週強','月','月強'];SHORT_=('固定',.10,'120日',0)   # SHORT_ 就是現行的 S1電短
PERIOD={'挑選':('2001','2016'),'驗證一':('1993','2001'),'驗證二':('2016','2099')}
name=lambda t:t[0] if t[0]=='無' else f'{t[0]}{t[1]*100:.0f}%'
# ---------- 整籃 K 棒 ----------
def series(p,f,rows):
    """每籃一列的開高低收。rows 為 [(股票, 決定日)]，買進前用同樣股票的每日平均漲跌往前接 650 日。"""
    n=p.n;Q=[np.full((len(rows),n),np.nan,'float32') for _ in range(4)]
    for b,(i,t) in enumerate(rows):
        w=path(p,f,i,t)
        for q,x in zip(Q,w):q[b,t+1:t+1+x.shape[1]]=x.mean(0)
        a=max(t-649,1);pre=p.last[i,a-1:t].astype(float);r=[np.nanmean(x[i,a:t+1]/pre,axis=0) for x in f];c=np.nancumprod(r[3]);c=c/c[-1]*float((p.last[i,t]/p.o[i,t+1].astype(float)).mean());base=c/r[3]
        for q,x in zip(Q,r):q[b,a:t+1]=base*x
    return SimpleNamespace(o=Q[0],h=Q[1],l=Q[2],c=Q[3],dates=p.dates,S=len(rows),n=n)
def baskets(p,f,rows):
    """整籃 K 棒，以及日、週、月的多頭與空頭訊號。"""
    n=p.n;q=series(p,f,rows);up,dn,last_={},{},{}
    for k in 'DWM':
        ((u,_),(v,_)),end=both(q,k);put=lambda m:(lambda y:(y.__setitem__((slice(None),end),m),y)[1])(np.zeros((len(rows),n),bool));up[k]=put(np.logical_or.reduce(list(u.values())));dn[k]=put(np.logical_or.reduce(list(v.values())));dn[k+'強']=put(v['強勢']|v['連二']);last_[k]=np.isin(np.arange(n),end)
    return q,up,dn,last_
def run13(nm):
    p=panel(nm);n=p.n;g=groups(p.codes);z=pd.read_pickle(cache/f'bar_state_{S20.index(nm)}.pkl');mo=np.array([d[:7] for d in p.dates]);me={mo[t]:t for t in range(n)};good=set(z['good']);live=np.isfinite(p.c)&np.isfinite(p.o)&np.isfinite(p.h)&np.isfinite(p.l);f=[np.where(live,x,p.last) for x in (p.o,p.h,p.l)]+[p.last]
    head=[];rows=[]
    for m,t in me.items():
        if not p.use[t] or t<250 or t+241>=n or m==mo[-1]:continue
        i=names(p,g,t)[0]['乙']
        if i is not None:head.append((0,m,t));rows.append((i,t))
    q,up,_,_=baskets(p,f,rows)
    for b in range(len(rows)):   # 等整籃出現多頭訊號才買，月底當天算第 1 日，最多等 20 日
        i,t=rows[b]
        for e,k in ((1,'D'),(2,'W')):
            w=np.flatnonzero(up[k][b,t:t+20])
            if len(w):
                s=t+int(w[0]);j=i[p.can[i,s+1]]
                if len(j)>=5:head.append((e,head[b][1],t));rows.append((j,s))
    q,_,dn,end=baskets(p,f,rows);R=len(rows);A={k:np.full((R,N),np.nan,'float32') for k in 'OB'};F={k:np.zeros((R,N),bool) for k in FLAG+['日末','週末','月末']};size=np.zeros(R,int)
    for b,(i,s) in enumerate(rows):
        a=s+1;L=min(N,n-a);size[b]=L;A['O'][b,:L]=q.o[b,a:a+L];A['B'][b,:L]=q.c[b,a:a+L]
        for k,x in zip(FLAG,(dn['D'],dn['W'],dn['W強'],dn['M'],dn['M強'])):F[k][b,:L]=x[b,a:a+L]
        for k,x in zip(('日末','週末','月末'),'DWM'):F[k][b,:L]=end[x][a:a+L]
    last=int(np.flatnonzero(p.dates<'2001')[-1]) if nm=='台股90' else n-1;starts=[t for m,t in me.items() if t>=250 and p.use[t] or m in z['ends'] and t>=250][:12:3]
    h=pd.DataFrame(head,columns=['進場','月份','月底']);h['決定日']=[s for _,s in rows];h['檔數']=[len(i) for i,_ in rows];h['允許']=h.月份.isin(good);h['樣本']=nm;h['資料']=size
    pd.to_pickle(dict(h=h,A=A,F=F,dates=p.dates,last=last,starts=starts,names=[p.codes[i].astype(str) for i,_ in rows]),cache/f'tw_layer_{TW.index(nm)}.pkl');return len(rows)
# ---------- 出場與帳戶 ----------
class Pool:
    """三段樣本疊在一起的籃子。"""
    def __init__(s):
        Z=[pd.read_pickle(cache/f'tw_layer_{k}.pkl') for k in range(3)];s.h=pd.concat([z['h'] for z in Z],ignore_index=True);s.B,s.O=(np.concatenate([z['A'][k] for z in Z]).astype(float) for k in 'BO');s.F={k:np.concatenate([z['F'][k] for z in Z]) for k in Z[0]['F']};s.net=COST(s.B);s.size=s.h.資料.to_numpy();s.R=len(s.h);s.day=np.arange(N)[None];s.m=np.minimum(s.size,MAX);s.meta={nm:(z['dates'],z['last'],z['starts']) for nm,z in zip(TW,Z)}
        s.cap=np.zeros((s.R,N),bool);s.cap[:,119]=True;s.none=np.zeros((s.R,N),bool);k=s.h[['樣本','進場','允許','月底','決定日']].to_numpy();s.order={(nm,e):[b for b in np.flatnonzero((s.h.樣本==nm)&(s.h.進場==e)&s.h.允許)] for nm in TW for e in range(3)};s.t,s.s=s.h.月底.to_numpy(),s.h.決定日.to_numpy()
        for v in s.order.values():v.sort(key=lambda b:(s.s[b],s.t[b]))   # 等訊號的版本，先出現訊號的先買，不一定是比較早的月底
    def fake(s,rng):
        """同樣頻率的隨機空頭訊號，強訊號包含在任何訊號裡面。頻率分樣本計算。"""
        F={};r=np.arange(s.R)
        for end,keys in (('日末',['日']),('週末',['週','週強']),('月末',['月','月強'])):
            u=rng.random((s.R,N))
            for k in keys:
                f=np.zeros(s.R)
                for nm in TW:x=(s.h.樣本==nm).to_numpy();f[x]=s.F[k][x].sum()/s.F[end][x].sum()
                F[k]=(u<f[:,None])&s.F[end]
        return F
    def leave(s,take,cut,F):
        """回傳每籃的 淨報酬、第幾日賣（0 為資料結束還沒賣）。收盤判斷，隔天開盤賣，最多 960 日。"""
        kind,x=take;c=s.net>=x
        if kind=='日K':c&=F['日']
        if kind=='週K':c&=F['週']
        if cut!='不認賠':c=c|(s.cap if cut=='120日' else F[cut])
        c&=s.day<s.m[:,None];has=c.any(1);k=c.argmax(1);ok=has&(k+1<s.size);r=np.arange(s.R);px=np.where(ok,s.O[r,np.minimum(k+1,N-1)],s.B[r,s.m-1]);return COST(px),np.where(ok,k+2,np.where(s.size>=MAX,MAX,0))
    def account(s,r,d,nm,e):
        """一次一籃、全部資金，四個起始月的年化與最大回撤，以及實際做的籃數與勝率。"""
        dates,last,starts=s.meta[nm];o=[]
        for a0 in starts:
            nav=np.ones(last-a0+1);cash=1.;free=a0;done=[]
            for b in s.order[nm,e]:
                t,q=s.t[b],s.s[b]
                if t<free or q+1>last:continue
                a=q+1-a0;D=d[b]
                if D and q+D<=last:nav[a:a+D-1]=cash*(1+s.net[b,:D-1]);cash*=1+r[b];free=q+D;nav[free-a0:]=cash;done.append(r[b])
                else:w=min(s.size[b],last-q);nav[a:a+w]=cash*(1+s.net[b,:w]);nav[a+w:]=nav[a+w-1];done.append(nav[-1]/cash-1);break
            y=(pd.Timestamp(dates[last])-pd.Timestamp(dates[a0])).days/365.25;o.append((*quality(nav,y),len(done),np.mean(np.array(done)>0)*100 if done else np.nan))
        return np.mean(o,0)
def grid():return [(t,c,e) for e in range(3) for t in TAKE for c in CUT]
def table_(s,repeat=20):
    """240 種組合的每籃統計、帳戶，以及假訊號對照。"""
    h=s.h;ok=h.允許.to_numpy();mo=h.月份.to_numpy();P={k:(mo>=a)&(mo<b)&ok for k,(a,b) in PERIOD.items()};P['合計']=ok;P['不允許']=~ok&~h.duplicated(['進場','月份'],keep='last').to_numpy();E=h.進場.to_numpy();rng=np.random.default_rng(89);fakes=[s.fake(rng) for _ in range(repeat)];R=[];cell=lambda r,d,q:dict(籃=int(q.sum()),勝率=(r[q]>0).mean()*100,平均=r[q].mean()*100,最差=r[q].min()*100,賠均=r[q][r[q]<=0].mean()*100 if (r[q]<=0).any() else np.nan,日中位=float(np.median(d[q][d[q]>0])) if (d[q]>0).any() else np.nan,日最長=int(d[q].max()))
    for t in TAKE:
        for c in CUT:
            r,d=s.leave(t,c,s.F);bar=t[0] in ('日K','週K') or c in BAR;X=[s.leave(t,c,F) for F in fakes] if bar else []
            for e in range(3):
                o=dict(進場=ENTRY[e],有賺=name(t),認賠=c,方案='K 棒' if c in BAR else '對照')
                for k,q in P.items():
                    q=q&(E==e);o.update({f'{k}{a}':v for a,v in cell(r,d,q).items()})
                    if X:o[f'{k}假勝率'],o[f'{k}假平均']=np.mean([(x[q]>0).mean()*100 for x,_ in X]),np.mean([x[q].mean()*100 for x,_ in X])
                for nm in TW:o.update({f'{nm}{a}':v for a,v in zip(('年化','回撤','籃數','帳戶勝率'),s.account(r,d,nm,e))})
                o['年化'],o['回撤']=(np.mean([o[nm+a] for nm in TW]) for a in ('年化','回撤'))
                if X and e==0:y=np.array([[s.account(a,b,nm,e)[:2] for nm in TW] for a,b in X[:5]]).mean((0,1));o['假年化'],o['假回撤']=y
                R.append(o)
    return pd.DataFrame(R)
def judge(z):
    b=z[(z.進場=='直接買')&(z.有賺=='固定10%')&(z.認賠=='120日')].iloc[0];one=(z.挑選勝率>=70)&(z.挑選平均>=10);two=(z.驗證一勝率>=70)&(z.驗證一平均>=5)&(z.驗證二勝率>=70)&(z.驗證二平均>=5);three=(z.年化>=b.年化)&(z.回撤>=b.回撤-3);four=np.logical_and.reduce([(z[f'{k}平均']>=z[f'{k}假平均']+.5)&(z[f'{k}勝率']>=z[f'{k}假勝率']) for k in PERIOD]);return z.assign(一=one,二=two,三=three,四=four),b
def hold(s,D):
    """不看 K 棒，抱滿 D 個交易日，隔天開盤賣。"""
    k=np.minimum(D,s.size-1);return COST(s.O[np.arange(s.R),k]),np.where(s.size>D,D+1,0)
MAINS=[(('固定',.10),'120日'),(('週K',0.),'月強'),(('週K',.05),'月強'),(('週K',.10),'月強'),(('週K',.10),'月'),(('週K',.10),'120日'),(('無',9.),'月')]
def more(s,repeat=100):
    """補充：每種出場的真假訊號差距，以及和抱滿固定天數比較。只看直接買。"""
    h=s.h;e0=(h.進場==0).to_numpy();ok=e0&h.允許.to_numpy();no=e0&~h.允許.to_numpy();seg=h.月份.map(ERAS4).to_numpy();rng=np.random.default_rng(891);K=[s.fake(rng) for _ in range(repeat)];R=[]
    day=lambda d:np.where(d>0,d,s.size);eff=lambda r,d:r[ok].sum()/day(d)[ok].sum()*24000;C=[(f'抱滿{D}日',hold(s,D),None) for D in (20,40,60,90,120,150,180,240)]+[(f'{name(t)}＋{c}',s.leave(t,c,s.F),(t,c) if t[0] in ('日K','週K') or c in BAR else None) for t in TAKE for c in CUT]
    for lab,(r,d),bar in C:
        A=[s.account(r,d,nm,0) for nm in TW];o=dict(做法=lab,籃=int(ok.sum()),勝率=(r[ok]>0).mean()*100,平均=r[ok].mean()*100,賠均=r[ok&(r<=0)].mean()*100,最差=r[ok].min()*100,平均日=day(d)[ok].mean(),每240日=eff(r,d),**{k+a:v for k in E4_ for a,v in (('勝率',(r[ok&(seg==k)]>0).mean()*100),('平均',r[ok&(seg==k)].mean()*100))},**{nm+a:v for nm,q in zip(TW,A) for a,v in zip(('年化','回撤'),q)},年化=np.mean([q[0] for q in A]),回撤=np.mean([q[1] for q in A]),不允許勝率=(r[no]>0).mean()*100,不允許平均=r[no].mean()*100)
        if bar:X=[s.leave(*bar,F) for F in K];o.update({k+'差':r[ok&(seg==k)].mean()*100-np.mean([x[ok&(seg==k)].mean() for x,_ in X])*100 for k in E4_});m=np.array([x[ok].mean()*100 for x,_ in X]);o['平均差'],o['贏過假訊號'],o['每240日差']=o['平均']-m.mean(),(m<o['平均']).mean()*100,o['每240日']-np.mean([eff(*x) for x in X])
        R.append(o)
    z=pd.DataFrame(R);z.to_csv(OUT/'tw_layer_more.csv',index=False,encoding='utf-8-sig',float_format='%.2f');w=h[e0][['月份','允許','檔數']].copy()
    for t,c in MAINS:r,d=s.leave(t,c,s.F);w[f'{name(t)}＋{c}'],w[f'{name(t)}＋{c}日']=r[e0],d[e0]
    r,d=hold(s,120);w['抱滿120日'],w['抱滿120日日']=r[e0],d[e0];w.sort_values('月份').to_csv(OUT/'tw_layer_each.csv',index=False,encoding='utf-8-sig',float_format='%.4f');return z
if __name__=='__main__':
    if not LAY:sys.exit(__doc__)
    table();t0=time.time()
    if LAY[0]=='run':
        for nm in LAY[1:]:print(nm,run13(nm),round(time.time()-t0),'秒',flush=True)
    if LAY[0]=='show':
        s=Pool();z,b=judge(table_(s));z.to_csv(OUT/'tw_layer.csv',index=False,encoding='utf-8-sig',float_format='%.2f');k=z[z.方案=='K 棒'];print('籃數',s.h.groupby(['樣本','進場','允許']).size().unstack().to_dict(),'秒',round(time.time()-t0));print('S1電短',b[['合計籃','合計勝率','合計平均','合計日中位','挑選勝率','挑選平均','驗證一勝率','驗證一平均','驗證二勝率','驗證二平均','年化','回撤']].round(1).to_dict())
        for lab,x in (('K 棒方案',k),('對照',z[z.方案=='對照'])):print(lab,len(x),'一',int(x.一.sum()),'一二',int((x.一&x.二).sum()),'一二三',int((x.一&x.二&x.三).sum()),'一二三四',int((x.一&x.二&x.三&x.四).sum()),'｜單看二',int(x.二.sum()),'三',int(x.三.sum()),'四',int(x.四.sum()))
        C=['進場','有賺','認賠','合計勝率','合計平均','合計日中位','合計最差','挑選勝率','挑選平均','驗證一勝率','驗證一平均','驗證二勝率','驗證二平均','合計假勝率','合計假平均','年化','回撤','假年化','假回撤','一','二','三','四'];print('\nK 棒方案，合計勝率至少 70%，依每籃平均');print(k[k.合計勝率>=70].sort_values('合計平均',ascending=False).head(25)[C].round(1).to_string(index=False));print('\nK 棒方案，依帳戶年化');print(k.sort_values('年化',ascending=False).head(15)[C].round(1).to_string(index=False));print('\n對照，合計勝率至少 70%，依每籃平均');print(z[(z.方案=='對照')&(z.合計勝率>=70)].sort_values('合計平均',ascending=False).head(15)[C].round(1).to_string(index=False))
        print('\n直接買：每種出場 合計勝率/平均 中位日 帳戶年化/回撤');x=z[z.進場=='直接買'].copy();x['格']=[f'{w:.0f}/{m:+.1f} {d:.0f}日 {y:.1f}/{a:.0f}' for w,m,d,y,a in zip(x.合計勝率,x.合計平均,x.合計日中位,x.年化,x.回撤)];print(x.pivot(index='有賺',columns='認賠',values='格').reindex([name(t) for t in TAKE])[CUT].to_string());print('秒',round(time.time()-t0))
    if LAY[0]=='more':
        z=more(Pool());g=lambda q:q[['做法','勝率','平均','賠均','最差','平均日','每240日','年化','回撤','不允許勝率','不允許平均']].round(1).to_string(index=False);print(g(z[z.做法.str.startswith('抱滿')]));print(g(z[z.做法.isin([f'{name(t)}＋{c}' for t,c in MAINS])]));q=z[z.平均差.notna()];print('\n真訊號減假訊號，每籃平均的差距');print(q[q.做法.str.contains('不認賠|月強')][['做法','平均',*[k+'差' for k in E4_],'平均差','贏過假訊號','每240日差']].round(1).to_string(index=False));print('秒',round(time.time()-t0))
