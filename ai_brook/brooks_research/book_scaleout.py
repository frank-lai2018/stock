"""第七階段：B80 加上分批停利。先在第一目標賣一部分，其餘移動停損後等第二目標。

用法：python book_scaleout.py run tw | run us | show | test
"""
import sys,time
from book_account import *
T1S=(.10,.12,.15);PART=(1/3,1/2,2/3);T2S=(.20,.25,.30,.40);GUARD=(None,.008)
def split(M,allow,R,K,S,T1,f,T2,guard):
    """分批停利的整筆淨報酬、天數、投入份數與是否碰到第一目標。"""
    h,l,o,c=M;N,L=c.shape;r=np.arange(N);far=L+9;day=np.arange(L)[None];first=lambda m:np.where(m.any(1),m.argmax(1),far)
    ks=first(l<=(1-S)*(1+EPS));ka=first((l<=(1-R)*(1+EPS))&allow);same=(ka==ks)&(ka<far);ka=np.where((ka>ks)|(same&(o[r,np.minimum(ka,L-1)]<=1-S)),far,ka);p2=np.where(ka<far,np.minimum(o[r,np.minimum(ka,L-1)],1-R),1.);avg=np.where(ka<far,(1+K)/(1+K/p2),1.)
    k1=first((h>=np.where(day>ka[:,None],avg[:,None],1.)*(1+T1)*(1-EPS))&(day!=ka[:,None]));k1=np.where(k1<ks,k1,far);hit=k1<far;late=hit&(ka>k1);avg=np.where(late,1.,avg);ka=np.where(late,far,ka)   # 碰到第一目標後不再加碼
    gap1=np.where(hit&(k1==ka+1),np.maximum(avg*(1+T1),o[r,np.minimum(k1,L-1)]),avg*(1+T1));after=day>k1[:,None]
    floor=np.full(N,1-S) if guard is None else avg*(1+guard);kb=first(after&(l<=floor[:,None]*(1+EPS)));kt=first(after&(h>=(avg*(1+T2))[:,None]*(1-EPS)));stop=hit&(kb<=kt)&(kb<far);goal=hit&~stop&(kt<far);j=np.where(hit,np.where(stop,kb,np.where(goal,kt,L-1)),np.where(ks<far,ks,L-1))
    px=np.where(stop,np.minimum(o[r,j],floor),np.where(goal,avg*(1+T2),c[r,j]));one=np.where(~hit&(ks<far),np.minimum(o[r,j],1-S),px);units=np.where(ka<=j,1+K,1);base=np.where(ka<=j,avg,1.);net=np.where(hit,f*COST(gap1/avg)+(1-f)*COST(px/avg),COST(one/base));return net,j+1,units,hit
def groups(what):
    """要計算的訊號：[(面板, 股票, 月底, 時期)]。"""
    out=[]
    for tag,lo,hi in ((('old','2001','2011'),('new','2011','2099')) if what=='tw' else (('us','1985','2099'),)):
        p=Panel(tag);rank=monthly_calm(p)
        if tag=='us':
            from book_us import crash
            p.allow=~crash(p.index)
        else:p.allow=crash_levels(p)>0
        t=np.repeat(list(rank),[min(10,len(v)) for v in rank.values()]);i=np.concatenate([v[:10] for v in rank.values()]);d=p.dates[t];w=(d>=lo)&(d<hi);i,t,d=i[w],t[w],d[w];e=np.select([d<'1995',d<'2003',d<'2010',d<'2017'],['美 85–94','美 95–02','美 03–09','美 10–16'],'美 17–24') if tag=='us' else np.where(d>='2023','2023–24',era(d));out.append((p,i,t,e))
    return out
BASE={'緊停損':(.15,2,.30,480),'寬停損':(.20,1,.60,960)}
def run(what):
    rows=[]
    for p,i,t,e in groups(what):
        view=np.lib.stride_tricks.sliding_window_view(np.r_[p.allow,np.ones(960,bool)],960)
        for nm,(R,K,S,L) in BASE.items():
            g=p.entry(i,t,L);I,T,E=i[g],t[g],e[g];acc={}
            for k in range(0,len(I),2500):
                w=slice(k,k+2500);M=p.paths(I[w],T[w],L);al=view[T[w]+1][:,:L];acc.setdefault(('原本',0,0,.2,0),[]).append((*plan(M,al,R,K,S,GOALS['20%']),np.zeros(len(M[3]),bool)))
                for a in T1S:
                    for f in PART:
                        for b in T2S:
                            for q in GUARD:acc.setdefault(('分批',a,round(f,2),b,q or 0),[]).append(split(M,al,R,K,S,a,f,b,q))
            for key,v in acc.items():
                z=pd.DataFrame(dict(r=np.concatenate([x[0] for x in v]),days=np.concatenate([x[1] for x in v]),units=np.concatenate([x[2] for x in v]),e=E))
                for s,x in z.groupby('e'):q=brief(x);rows.append(dict(停損=nm,做法=key[0],T1=key[1],賣出=key[2],T2=key[3],移動停損=key[4]>0,時期=s,**q,大賺比例=(x.r>=.09).mean()*100))
    pd.DataFrame(rows).to_pickle(cache/f'book_scaleout_{what}.pkl');print(what,len(rows),'列',round(time.time()-t0),'秒')
if __name__=='__main__':
    table();t0=time.time()
    if sys.argv[1]=='run':run(sys.argv[2])
    if sys.argv[1]=='test':
        # 和逐日迴圈比對
        def slow(h,l,o,c,al,R,K,S,T1,f,T2,g):
            e=1e-7;avg=1.;add=None;won=None;part=0.
            for j in range(len(c)):
                floor=1-S if won is None or g is None else avg*(1+g)
                if won is None or j>won:
                    if o[j]<=floor*(1+e) and np.isfinite(l[j]):x=COST(o[j]/avg);return (x if won is None else part+(1-f)*x),j+1
                    if won is None and add is None and al[j] and l[j]<=(1-R)*(1+e):p=min(o[j],1-R);avg=(1+K)/(1+K/p);add=j
                    if l[j]<=floor*(1+e):x=COST(floor/avg);return (x if won is None else part+(1-f)*x),j+1
                    if won is None:
                        if add!=j and h[j]>=avg*(1+T1)*(1-e):x=avg*(1+T1);x=max(x,o[j]) if add==j-1 and add is not None else x;part=f*COST(x/avg);won=j
                    elif h[j]>=avg*(1+T2)*(1-e):return part+(1-f)*COST(1+T2),j+1
            x=COST(c[-1]/avg);return (x if won is None else part+(1-f)*x),len(c)
        p,i,t,e=groups('tw')[1];rng=np.random.default_rng(8);g=np.flatnonzero(p.entry(i,t,960));g=rng.choice(g,260,replace=False);M=p.paths(i[g],t[g],960);al=np.lib.stride_tricks.sliding_window_view(np.r_[p.allow,np.ones(960,bool)],960)[t[g]+1];n=bad=0
        for R,K,S,a,f,b,q in ((.15,2,.3,.10,.5,.2,.008),(.15,2,.3,.12,1/3,.3,None),(.2,1,.6,.15,2/3,.4,.008),(.15,2,.3,.15,.5,.25,.008)):
            r,d,_,_=split(M,al,R,K,S,a,f,b,q)
            for j in range(len(g)):x=slow(*(v[j].astype(float) for v in M),al[j],R,K,S,a,f,b,q);n+=1;bad+=abs(x[0]-r[j])>2e-4 or x[1]!=d[j]
        print('逐日比對',n,'筆，不同',bad)
    if sys.argv[1]=='show':
        z=pd.concat([pd.read_pickle(cache/f'book_scaleout_{k}.pkl') for k in ('tw','us')],ignore_index=True);z.to_csv(OUT/'book_scaleout.csv',index=False,encoding='utf-8-sig',float_format='%.3f');key=['停損','做法','T1','賣出','T2','移動停損'];W=z.pivot(index=key,columns='時期',values='勝率');A=z.pivot(index=key,columns='時期',values='每筆平均');G=z.pivot(index=key,columns='時期',values='大賺比例');two=['2011–15','2016–19'];tw=['2001–10','2020 起','2023–24'];us=[c for c in W if c.startswith('美')]
        for nm in BASE:
            b=(nm,'原本',0,0,.2,False);q=W.loc[nm].index;w,a,g=W.loc[nm],A.loc[nm],G.loc[nm];bw,ba=w.loc[b[1:]],a.loc[b[1:]];have=[e for e in tw if w[e].notna().any()];ok=(w[two]>=bw[two]+3).all(axis=1)&(a[two]>=10).all(axis=1);v1=(w[have]>=bw[have]).all(axis=1)&(a[have]>=10).all(axis=1);v2=(w[us]>=bw[us]).all(axis=1)&(a[us]>=ba[us]-1).all(axis=1);print(f'\n【{nm}】挑選期合格',int(ok.sum()),'組；台股驗證也合格',int((ok&v1).sum()),'；美股也合格',int((ok&v1&v2).sum()))
            order=w[two].mean(axis=1).where(ok).sort_values(ascending=False).dropna().index[:6];show=[b[1:],*order]
            for k in show:print(('原本' if k[0]=='原本' else f'T1 +{k[1]*100:.0f}% 賣 {k[2]:.2f}，T2 +{k[3]*100:.0f}%，{"移到成本價" if k[4] else "停損不動"}'),'｜','  '.join(f'{e} {w.loc[k,e]:.0f}/{a.loc[k,e]:+.1f}' for e in [*two,*have,*us]),'｜賺9%以上',round(g.loc[k,[*two,*have]].mean(),0),'｜',('✓' if k in ok.index and ok[k] and v1[k] else '✗')+('✓' if k in v2.index and v2[k] else '✗'))
            print('勝率最高但平均不足 10% 的例子：');m=w[[*two,*have]].mean(axis=1).sort_values(ascending=False).index[:3]
            for k in m:print('  ',k,w.loc[k,[*two,*have]].round(0).tolist(),a.loc[k,[*two,*have]].round(1).tolist())
