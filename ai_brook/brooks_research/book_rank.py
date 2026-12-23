"""第八階段：為 B80 比較 105 種「平穩上升」的排名方式。

用法：python book_rank.py run old | run new | run us | show
"""
import itertools,sys,time
from book_account import *
F=['低波動60','近高點','回檔小120','回檔小250','效率120','效率250','穩定120','穩定250','報酬波動120','報酬波動250','均線上比例','低振幅','離均線近','下跌波動小'];PAIR=[(a,) for a in range(14)]+list(itertools.combinations(range(14),2));NAME=['＋'.join(F[k] for k in q) for q in PAIR];BASE=NAME.index('低波動60＋近高點')
def factors(p,t,i,E20,E60,A):
    """月底 t 的 14 個因子，(股票, 因子)，愈大愈好。只用當天以前的收盤。"""
    c=p.last[i,max(0,t-250):t+1].astype(float);g=np.diff(np.log(c),axis=1);r=g[:,-60:];x=np.full((len(i),14),np.nan)
    def dd(n):w=c[:,-n:];return -(1-w/np.fmax.accumulate(w,axis=1)).max(axis=1)
    def eff(n):w=g[:,-n:];return w.sum(axis=1)/np.maximum(np.abs(w).sum(axis=1),1e-9)
    def fit(n):
        y=np.log(c[:,-n:]);k=np.arange(n)-(n-1)/2;y=y-y.mean(axis=1,keepdims=True);s=(y*k).sum(axis=1);return np.sign(s)*s**2/((k**2).sum()*np.maximum((y**2).sum(axis=1),1e-12))
    x[:,0]=-(c[:,-60:]/c[:,-61:-1]-1).std(axis=1);x[:,1]=c[:,-1]/np.nanmax(c[:,-250:],axis=1);x[:,2],x[:,3]=dd(120),dd(250);x[:,4],x[:,5]=eff(120),eff(250);x[:,6],x[:,7]=fit(120),fit(250)
    for j,n in ((8,120),(9,250)):w=g[:,-n:];x[:,j]=w.mean(axis=1)/np.maximum(w.std(axis=1),1e-9)
    x[:,10]=(p.last[i,t-119:t+1]>E20[i,t-119:t+1]).mean(axis=1);x[:,11]=-A[i,t]/c[:,-1];x[:,12]=-np.abs(c[:,-1]/E60[i,t]-1);w=np.where(g[:,-250:]<0,g[:,-250:],np.nan);x[:,13]=-np.nanstd(w,axis=1);return x
def run(tag):
    p=Panel(tag);lo,hi={'old':('2001','2011'),'new':('2011','2099'),'us':('1985','2099')}[tag]
    if tag=='us':
        from book_us import crash
        p.allow=~crash(p.index)
    else:p.allow=crash_levels(p)>0
    E20,E60=ema(p.last,20),ema(p.last,60);prev=lag(p.last);tr=np.fmax(p.h-p.l,np.fmax(np.abs(p.h-prev),np.abs(p.l-prev)));A=roll(np.where(np.isfinite(tr),tr,0),20,'mean');m=pd.Series(p.dates).str[:7];S={}
    for t in np.flatnonzero(m.ne(m.shift(-1))):
        if t<251 or t+482>p.n or not lo<=p.dates[t]<hi:continue
        i=np.flatnonzero(p.ok[:,t]&p.can[:,t+1])
        if len(i)<20:continue
        R=pd.DataFrame(factors(p,t,i,E20,E60,A)).rank(pct=True).fillna(0).to_numpy()
        for k,q in enumerate(PAIR):S[(k,t)]=i[np.argsort(-R[:,list(q)].sum(axis=1),kind='stable')[:10]]
    keys=sorted({(int(i),t) for (k,t),v in S.items() for i in v});I,T=np.array(keys).T;at={q:j for j,q in enumerate(keys)};x=apply(p,I,T,**RULE);g=p.entry(I,T,WIDE['L']);y=np.full(len(I),np.nan);y[g]=apply(p,I[g],T[g],**WIDE).r;d=p.dates[T]
    e=np.select([d<'1995',d<'2003',d<'2010',d<'2017'],['美 85–94','美 95–02','美 03–09','美 10–16'],'美 17–24') if tag=='us' else np.where(d>='2023','2023–24',era(d));rows=[]
    for k in range(len(PAIR)):
        j=np.array([at[(int(i),t)] for (a,t),v in S.items() if a==k for i in v]);rows.append(pd.DataFrame(dict(k=k,e=e[j],r=x.r.to_numpy()[j],days=x.days.to_numpy()[j],w=y[j])))
    pd.concat(rows).groupby(['k','e']).agg(n=('r','size'),win=('r',lambda v:(v>0).mean()*100),mean=('r',lambda v:v.mean()*100),days=('days','mean'),wide=('w',lambda v:(v.dropna()>0).mean()*100),wmean=('w',lambda v:v.mean()*100)).reset_index().to_pickle(cache/f'book_rank_{tag}.pkl');print(tag,'不同交易',len(keys),round(time.time()-t0),'秒')
if __name__=='__main__':
    table();t0=time.time()
    if sys.argv[1]=='run':run(sys.argv[2])
    if sys.argv[1]=='show':
        z=pd.concat([pd.read_pickle(cache/f'book_rank_{t}.pkl') for t in ('old','new','us')]);z['name']=z.k.map(dict(enumerate(NAME)));z.to_csv(OUT/'book_rank.csv',index=False,encoding='utf-8-sig',float_format='%.2f');W,M,N=(z.pivot(index='k',columns='e',values=v) for v in ('win','mean','n'));two=['2011–15','2016–19'];tw=['2001–10','2020 起','2023–24'];us=[c for c in W if c.startswith('美')];every=[*two,*tw,*us];tot=(W*N)[every].sum(axis=1)/N[every].sum(axis=1);mt=(M*N)[every].sum(axis=1)/N[every].sum(axis=1)
        ok=(M[two].mean(axis=1)>=M.loc[BASE,two].mean());rank=W[two].mean(axis=1).where(ok).sort_values(ascending=False,kind='stable');top=rank.dropna().index[:10];f=lambda k:'  '.join(f'{e} {W.loc[k,e]:.0f}/{M.loc[k,e]:+.1f}' for e in every)
        print('H2 選股在挑選期的名次',int((W[two].mean(axis=1)>W.loc[BASE,two].mean()).sum())+1,'/ 105');print('H2 選股｜',f(BASE),'｜合計',round(tot[BASE],1),round(mt[BASE],1))
        for k in top:print(NAME[k],'｜',f(k),'｜合計',round(tot[k],1),round(mt[k],1))
        print('\n前 10 名平均減 H2：',{e:round(float(W.loc[top,e].mean()-W.loc[BASE,e]),1) for e in every});a=top[0];print('第一名',NAME[a],'台股驗證較高',int((W.loc[a,tw]>W.loc[BASE,tw]).sum()),'/3，美股較高',int((W.loc[a,us]>W.loc[BASE,us]).sum()),'/5，合計多',round(tot[a]-tot[BASE],1))
        print('\n單一因子，合計勝率／平均：');print('  '.join(f'{NAME[k]} {tot[k]:.1f}/{mt[k]:+.1f}' for k in tot[:14].sort_values(ascending=False).index))
        b=tot.sort_values(ascending=False).index[:8];print('\n全部資料合計最高（事後看，僅供參考）：','；'.join(f'{NAME[k]} {tot[k]:.1f}/{mt[k]:+.1f}' for k in b))
