"""第一階段：書中 12 種型態在日、週、月線上，是否比同一天隨機買的股票更容易先漲。

用法：python book_scan.py run old | run new | show
"""
import sys,time
from concurrent.futures import ProcessPoolExecutor
from book_lib import *
CAP=6000;PICKS=3;STEP=4000
def sample(p,kinds='DWM'):
    """取出訊號，並替每筆抽三檔同一天的合格股票當對照。"""
    lo,hi=('2001','2011') if p.tag=='old' else ('2011','2099');d=pd.concat([signals(p,k) for k in kinds],ignore_index=True);d=d[(d.date>=lo)&(d.date<hi)&(d.t+481<p.n)].copy();d['era']=era(d.date.to_numpy(str))
    big=(d.frame=='D')&(d.groupby(['frame','setup','era']).i.transform('size')>CAP);keep=d[big].groupby(['setup','era'],group_keys=False).sample(CAP,random_state=11);d=pd.concat([d[~big],keep]).sort_values(['t','i']).reset_index(drop=True)
    rng=np.random.default_rng(23);c=np.empty((len(d),PICKS),int);t=d.t.to_numpy();cut=np.r_[0,np.flatnonzero(np.diff(t))+1,len(t)]
    for a,b in zip(cut[:-1],cut[1:]):c[a:b]=rng.choice(np.flatnonzero(p.ok[:,t[a]]&p.can[:,t[a]+1]),(b-a,PICKS))
    return d,c
def measure(a):
    tag,part,parts=a;p=Panel(tag);d,c=sample(p)
    from goal_steps import CURVES
    level=np.r_[crash_levels(p),np.zeros(960,'float32')];view=np.lib.stride_tricks.sliding_window_view(level,960);d=d.iloc[part::parts].reset_index(drop=True);c=c[part::parts];i=np.c_[d.i,c].ravel();t=np.repeat(d.t.to_numpy(),PICKS+1)
    g=np.repeat((d.top/p.o[d.i,d.t+1]-1).to_numpy('float32'),PICKS+1);out=np.full((len(i),8),np.nan,'float32');long=t+961<p.n
    for flag,L in ((long,960),(~long,480)):
        w=np.flatnonzero(flag)
        for k in range(0,len(w),STEP):
            q=w[k:k+STEP];M=p.paths(i[q],t[q],L);S=tuple(v[:,:480] for v in M);far=g[q]>=.05
            if far.any():net,win,day=barrier(tuple(v[far] for v in S),g[q][far],np.minimum(g[q][far],.95));out[q[far],0]=win;out[q[far],1]=net
            net,win,day=barrier(S,.2,.2);out[q,2]=win;out[q,3]=net;out[q,4]=day
            if L==960:r,day,_,_=h2_exit(M,view[t[q]+1],CURVES['乙']);out[q,5]=r>0;out[q,6]=r;out[q,7]=day
    out=out.reshape(len(d),PICKS+1,8);names=['eqw','eqr','w20','r20','d20','h2w','h2r','h2d']
    for j,k in enumerate(names):d[k]=out[:,0,j];d['c_'+k]=out[:,1:,j].mean(axis=1)
    d['gap']=g[::PICKS+1];return d
def summary(d):
    """每個型態、週期、時期的勝率差，另以月份為單位算 t 值。"""
    o=[];d=d.assign(month=d.date.str[:7])
    for (f,s),x in d.groupby(['frame','setup']):
        r=dict(週期=FRAMES[f],型態=NAMES[s],代號=s)
        for m,nm in (('eq','等距'),('w','20%'),('h2','H2出場')):
            a,b=('w20','c_w20') if m=='w' else (m+'w','c_'+m+'w');ra,rb=('r20','c_r20') if m=='w' else (m+'r','c_'+m+'r')
            if m=='eq' and s in ('TREND20','SPIKE'):continue
            y=x[x[a].notna()&x[b].notna()];e=(y[a]-y[b]).groupby(y.month).mean();r[nm+'t']=e.mean()/(e.std()/np.sqrt(len(e))) if len(e)>5 else np.nan
            for q in ERAS:
                z=y[y.era==q];r[f'{nm}筆數 {q}']=len(z)
                if len(z):r[f'{nm}勝率 {q}']=z[a].mean()*100;r[f'{nm}差 {q}']=(z[a]-z[b]).mean()*100;r[f'{nm}均值 {q}']=z[ra].mean()*100;r[f'{nm}均值差 {q}']=(z[ra]-z[rb]).mean()*100
        o.append(r)
    y=pd.DataFrame(o)
    for nm in ('等距','20%'):
        need=np.where(y.週期=='月線',50,100);y[nm+'通過']=np.all([(y[f'{nm}筆數 {q}'].fillna(0)>=need)&(y[f'{nm}差 {q}']>=3) for q in ERAS],axis=0)&(y[nm+'t']>2)
    return y
if __name__=='__main__':
    table();t0=time.time()
    if sys.argv[1]=='run':
        tag=sys.argv[2];n=2
        with ProcessPoolExecutor(n) as pool:d=pd.concat(pool.map(measure,[(tag,k,n) for k in range(n)]),ignore_index=True)
        d.to_pickle(cache/f'book_stage1_{tag}.pkl');print(tag,len(d),'筆',round(time.time()-t0),'秒')
    if sys.argv[1]=='show':
        d=pd.concat([pd.read_pickle(cache/f'book_stage1_{k}.pkl') for k in ('old','new')],ignore_index=True);y=summary(d);y.to_csv(OUT/'book_stage1.csv',index=False,encoding='utf-8-sig',float_format='%.3f');k=['週期','型態']
        for nm in ('等距','20%','H2出場'):
            c=[f'{nm}{v} {q}' for v in ('筆數','勝率','差') for q in ERAS];print(f'\n【{nm}】');print(y.sort_values(nm+'t',ascending=False)[k+c+[nm+'t']+([nm+'通過'] if nm!='H2出場' else [])].round(1).to_string(index=False))
