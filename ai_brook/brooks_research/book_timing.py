"""第四階段：在最平穩的強勢股裡，書中的買點與特徵還有沒有加分。

用法：python book_timing.py run old | run new 0 3、run new 1 3、run new 2 3（可同時執行）| show
"""
import sys,time
from book_b80 import *
from book_strength import B_NAMES
TIGHT=dict(R=.15,K=2,S=.30,goal='20%',L=480);WIDE=dict(R=.20,K=1,S=.60,goal='20%',L=960)
def calm(p):
    """每個交易日的 H2 選股分數與母體（合格股票的前 10%）。"""
    r=np.full_like(p.last,np.nan);r[:,1:]=p.last[:,1:]/p.last[:,:-1]-1;v=roll(r,60,'std',55);d=p.last/roll(p.last,250,'max',245);ok=p.ok&np.isfinite(v)&np.isfinite(d);rank=lambda x:pd.DataFrame(np.where(ok,x,np.nan)).rank(pct=True).to_numpy('float32');s=rank(-v)+rank(d);top=pd.DataFrame(s).rank(pct=True).to_numpy('float32')>.9;return s,top&ok
def two(p,i,t):
    """兩種出場的結果，資料不足為 NaN。"""
    i,t=np.asarray(i),np.asarray(t);o=pd.DataFrame(index=range(len(i)))
    for nm,k in (('a',TIGHT),('b',WIDE)):
        g=p.entry(i,t,k['L']);o[nm]=np.nan
        if g.any():o.loc[np.flatnonzero(g),nm]=apply(p,i[g],t[g],**k).r.to_numpy()
    return o
def run(tag,part=0,parts=1):
    p=Panel(tag);s,top=calm(p);lo,hi=('2001','2011') if tag=='old' else ('2011','2099');d=pd.concat([signals(p,k) for k in 'DWM'],ignore_index=True);d=d[(d.date>=lo)&(d.date<hi)&(d.t+481<p.n)];d=d[top[d.i,d.t]].sort_values(['t','i']).reset_index(drop=True)
    rng=np.random.default_rng(31);c=np.empty((len(d),3),int);t=d.t.to_numpy();cut=np.r_[0,np.flatnonzero(np.diff(t))+1,len(t)]
    for a,b in zip(cut[:-1],cut[1:]):c[a:b]=rng.choice(np.flatnonzero(top[:,t[a]]&p.can[:,t[a]+1]),(b-a,3))
    d=d.iloc[part::parts].reset_index(drop=True);c=c[part::parts];t=d.t.to_numpy();x=two(p,d.i,d.t);y=two(p,c.ravel(),np.repeat(t,3));d['a'],d['b']=x.a,x.b
    for k in 'ab':v=y[k].to_numpy().reshape(-1,3);d['cw_'+k]=np.where(np.isfinite(v),v>0,np.nan).mean(axis=1);d['cm_'+k]=v.mean(axis=1)
    B=pd.read_pickle(cache/f'book_strength_B_{tag}.pkl');B=B[top[B.i,B.t]].iloc[part::parts].reset_index(drop=True);x=two(p,B.i,B.t);B['a'],B['b']=x.a,x.b
    for n,z in (('買點',d),('特徵',B)):z['era']=np.where(z.date>='2023','2023–24',era(z.date.to_numpy(str)));z.to_pickle(cache/f'book_timing_{n}_{tag}_{part}.pkl')
    print(tag,'買點',len(d),'特徵',len(B),'平均母體檔數',round(top.sum(axis=0)[260:].mean(),1),round(time.time()-t0),'秒')
if __name__=='__main__':
    table();t0=time.time()
    if sys.argv[1]=='run':run(sys.argv[2],*(int(v) for v in sys.argv[3:]))
    if sys.argv[1]=='show':
        E=[*ERAS,'2023–24'];S,B=(pd.concat([pd.read_pickle(f) for f in sorted(cache.glob(f'book_timing_{n}_*_*.pkl'))],ignore_index=True) for n in ('買點','特徵'));o=[]
        for (f,s),x in S.groupby(['frame','setup']):
            r=dict(項目=FRAMES[f]+' '+NAMES[s])
            for e in E:v=x[(x.era==e)&x.a.notna()];r['n '+e]=len(v);r['勝率 '+e]=(v.a>0).mean()*100;r['差 '+e]=((v.a>0)-v.cw_a).mean()*100;r['均值差 '+e]=(v.a-v.cm_a).mean()*100;w=x[(x.era==e)&x.b.notna()];r['寬差 '+e]=((w.b>0)-w.cw_b).mean()*100
            o.append(r)
        for k in B_NAMES:
            r=dict(項目='特徵 '+k)
            for e in E:x=B[(B.era==e)&B.a.notna()];y=x[x[k]];z=x[~x[k]];r['n '+e]=len(y);r['勝率 '+e]=(y.a>0).mean()*100;r['差 '+e]=((y.a>0).mean()-(z.a>0).mean())*100;r['均值差 '+e]=(y.a.mean()-z.a.mean())*100;w=B[(B.era==e)&B.b.notna()];r['寬差 '+e]=((w[w[k]].b>0).mean()-(w[~w[k]].b>0).mean())*100
            o.append(r)
        t=pd.DataFrame(o);t['平均差']=t[['差 '+e for e in ERAS]].mean(axis=1);t['合格']=np.all([(t['差 '+e]>0)&(t['n '+e]>=60) for e in ERAS],axis=0)&(t.平均差>=3);t.to_csv(OUT/'book_timing.csv',index=False,encoding='utf-8-sig',float_format='%.3f');t=t.sort_values('平均差',ascending=False)
        print('母體本身（每月底，前 10%）');print(B[B.a.notna()].groupby('era').agg(筆數=('a','size'),勝率=('a',lambda v:(v>0).mean()*100),均值=('a',lambda v:v.mean()*100),寬勝率=('b',lambda v:(v.dropna()>0).mean()*100),寬均值=('b',lambda v:v.mean()*100)).reindex(E).round(1).to_string())
        print(t[['項目']+['n '+e for e in E]+['勝率 '+e for e in E]+['差 '+e for e in E]+['平均差','合格']].round(1).to_string(index=False));print('均值差與寬停損版的差');print(t[['項目']+['均值差 '+e for e in E]+['寬差 '+e for e in ERAS]].head(16).round(1).to_string(index=False))
