"""第三階段：作者的八成做法。分批買進、寬停損、目標價與前提失效出場。

用法：python book_plan.py run old | run new 0 3、run new 1 3、run new 2 3（可同時執行）| show
"""
import sys,time
from book_lib import *
from goal_steps import CURVES
from book_strength import weekly
ENTRY=['週線連續長紅','月線突破後回測','日線急漲小拉回','安靜突破','H2選股','趨勢分數']
GOALS={'15%':np.full(960,.15),'20%':np.full(960,.20),'30%':np.full(960,.30),'50%':np.full(960,.50),'遞減30→10':CURVES['乙'][:960],'遞減50→10':CURVES['戊'][:960]}
PLANS=[(0,0,s) for s in (0,.20,.30,.40,.45,.60)]+[(r,k,s) for r in (.10,.15,.20) for k in (1,2) for s in (0,round(2*r,2),round(3*r,2))]   # (加碼跌幅, 第二份倍數, 停損)，0 表示沒有
def plan(M,allow,R,K,S,g,fail=None):
    """一種組合的結果：實際投入金額的淨報酬、天數、投入份數。同一天先算加碼，再算停損，最後才算停利，加碼當天不停利。

    allow  (筆, 日) 當天可否加碼　fail  (筆, 日) 前一日收盤前提已失效，當天開盤賣出"""
    h,l,o,c=M;N,L=c.shape;g=g[:L].astype('float32');r=np.arange(N);far=L+9;day=np.arange(L)[None];first=lambda m:np.where(m.any(1),m.argmax(1),far)
    ks=first(l<=(1-S)*(1+EPS)) if S else np.full(N,far);ka=first((l<=(1-R)*(1+EPS))&allow) if R else np.full(N,far)
    if S:same=(ka==ks)&(ka<far);ka=np.where((ka>ks)|(same&(o[r,np.minimum(ka,L-1)]<=1-S)),far,ka)   # 開盤就跌破停損價時不加碼
    m=np.minimum(ka,L-1);p2=np.where(ka<far,np.minimum(o[r,m],1-R),1.);avg=np.where(ka<far,(1+K)/(1+K/p2),1.) if R else np.ones(N)
    held=day>ka[:,None];goal=np.where(held,avg[:,None],1.)*(1+g[None]);kt=first((h>=goal*(1-EPS))&(day!=ka[:,None]));kf=first(fail) if fail is not None else np.full(N,far)
    kill=np.minimum(ks,kf);won=(kt<kill)&(kt<far);lost=~won&(kill<far);j=np.where(won,kt,np.where(lost,kill,L-1));jump=np.r_[False,g[1:]<g[:-1]][j]|(j==ka+1);px=c[r,j].copy();a=goal[r,j]
    px=np.where(won,np.where(jump,np.maximum(a,o[r,j]),a),px);early=lost&(kf<=ks);px=np.where(lost,np.where(early,o[r,j],np.minimum(o[r,j],1-S)),px);got=(ka<j)|((ka==j)&~early);units=np.where(got,1+K,1);base=np.where(got,avg,1.);return COST(px/base),j+1,units
def broken(p):
    """連續兩週收在 20 週 EMA 之下，而且 EMA 低於 5 週前。回傳 (股票, 交易日)，在該週最後一天為真。"""
    O,H,L,C,V,E,A,live,end=weekly(p);bad=(C<E)&(lag(C)<lag(E))&(E<lag(E,5));f=np.zeros((p.S,p.n),bool);f[:,end]=bad;return f
def entries(p):
    """六種進場的訊號，另加每筆同一天一檔隨機股票。"""
    lo,hi=('2001','2011') if p.tag=='old' else ('2011','2099');out=[]
    for kind,s,nm in (('W','SPIKE',ENTRY[0]),('M','BOP',ENTRY[1]),('D','H1',ENTRY[2])):d=signals(p,kind);out.append(d[d.setup==s][['i','t']].assign(entry=nm))
    A=pd.read_pickle(cache/f'book_strength_A_{p.tag}.pkl');out.append(A[~A.開高&~A.爆量三倍&~A['遠離突破價5%']][['i','t']].assign(entry=ENTRY[3]))
    B=pd.read_pickle(cache/f'book_strength_B_{p.tag}.pkl');out.append(B.sort_values(['t','calm'],ascending=[True,False],kind='stable').groupby('t').head(10)[['i','t']].assign(entry=ENTRY[4]));out.append(B.sort_values(['t','score','dd'],ascending=[True,False,True],kind='stable').groupby('t').head(10)[['i','t']].assign(entry=ENTRY[5]))
    d=pd.concat(out,ignore_index=True);d['date']=p.dates[d.t];d=d[(d.date>=lo)&(d.date<hi)&(d.t+961<p.n)].sort_values(['t','i']).reset_index(drop=True);d['era']=era(d.date.to_numpy(str));d['c']=controls(p,d.t,1)[:,0];return d
def run(tag,part=0,parts=1):
    """part 與 parts 把停利設定分批，可平行執行。"""
    p=Panel(tag);d=entries(p);t=d.t.to_numpy();lev=crash_levels(p)>0;allow=np.lib.stride_tricks.sliding_window_view(lev,960);bad=np.lib.stride_tricks.sliding_window_view(broken(p),960,axis=1);rows=[]
    codes=pd.Categorical(d.entry+'|'+d.era);n=len(codes.categories)
    for who in ('i','c'):
        i=d[who].to_numpy();acc={}
        for k in range(0,len(d),3000):
            w=slice(k,k+3000);M=p.paths(i[w],t[w],960);al=allow[t[w]+1];fl=np.c_[np.zeros((len(M[3]),1),bool),bad[i[w],t[w]+1][:,:-1]]
            for R,K,S in PLANS:
                for gn,g in list(GOALS.items())[part::parts]:
                    for L in (480,960):
                        for f in ((0,1) if not S else (0,)):acc.setdefault((R,K,S,gn,L,f),[]).append(plan(tuple(v[:,:L] for v in M),al[:,:L],R,K,S,g,fl[:,:L] if f else None))
        for key,v in acc.items():
            r,q,u=(np.concatenate([x[j] for x in v]) for j in range(3));z=pd.DataFrame(dict(c=codes.codes,r=r,q=q,u=u,loss=np.where(r<=0,r,np.nan),w=r>0,m=r*u,band=(r>=.095)&(r<=.50)))
            s=z.groupby('c').agg(n=('r','size'),win=('w','mean'),mean=('r','mean'),loss=('loss','mean'),worst=('r','min'),days=('q','mean'),units=('u','mean'),money=('m','sum'),used=('u','sum'),band=('band','mean'));s['weighted']=s.money/s.used
            for c,x in s.iterrows():e,a=codes.categories[int(c)].split('|');rows.append(dict(who='訊號' if who=='i' else '隨機',entry=e,era=a,R=key[0],K=key[1],S=key[2],goal=key[3],L=key[4],fail=key[5],**x.drop(['money','used']).to_dict()))
    pd.DataFrame(rows).to_pickle(cache/f'book_plan_{tag}_{part}.pkl');print(tag,len(d),'筆訊號',len(rows),'列',round(time.time()-t0),'秒')
if __name__=='__main__':
    table();t0=time.time()
    if sys.argv[1]=='run':run(sys.argv[2],*(int(v) for v in sys.argv[3:]))
    if sys.argv[1]=='show':
        z=pd.concat([pd.read_pickle(f) for f in sorted(cache.glob('book_plan_*_*.pkl'))],ignore_index=True);key=['entry','R','K','S','goal','L','fail'];z.to_csv(OUT/'book_plan.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
        a=z[z.who=='訊號'].pivot(index=key,columns='era',values=['n','win','mean','loss','worst','days','units','weighted','band']);b=z[z.who=='隨機'].pivot(index=key,columns='era',values=['win','mean'])
        two=['2011–15','2016–19'];ver=['2001–10','2020 起'];ok=lambda e:(a['win'][e]>=.8)&(a['mean'][e]>=.10);pick=ok(two[0])&ok(two[1]);good=ok(ver[0])&ok(ver[1])
        def line(k):
            r=a.loc[k];s=b.loc[k];name=f"{k[0]}｜{'不加碼' if not k[1] else f'跌{k[1]*100:.0f}%加{k[2]}倍'}｜{'不停損' if not k[3] else f'停損{k[3]*100:.0f}%'}{'＋失效出場' if k[6] else ''}｜{k[4]}｜{k[5]}日"
            return name+' ‖ '+' ｜ '.join(f"{e} {r[('win',e)]*100:.1f}%/{r[('mean',e)]*100:+.1f}%(隨機{s[('win',e)]*100:.0f}/{s[('mean',e)]*100:+.0f}) 虧{r[('loss',e)]*100:.0f} 最差{r[('worst',e)]*100:.0f} {r[('days',e)]:.0f}日" for e in ERAS)
        print('組合數',len(a),'｜兩段挑選期都達 80%/10%：',int(pick.sum()),'｜其中驗證期也都達標：',int((pick&good).sum()));print('各進場達標數（挑選期／四段都達標）');print(pd.DataFrame({'挑選期':pick.groupby('entry').sum(),'四段':(pick&good).groupby('entry').sum()}).to_string())
        q=a[pick].copy();q['m']=q['loss'][two].mean(axis=1)
        print('\n每種進場：依規則挑出虧損最小的一組');
        for e in ENTRY:
            w=q[q.index.get_level_values('entry')==e].sort_values('m',ascending=False)
            for nm,x in (('有停損',w[w.index.get_level_values('S')>0]),('不限',w)):
                if len(x):print(nm,'✓' if good[x.index[0]] else '✗',line(x.index[0]))
        print('\n有停損而且四段都達標者（依虧損大小排序，前 25）')
        w=a[pick&good&(a.index.get_level_values('S')>0)].copy();w['m']=w['loss'].mean(axis=1)
        for k in w.sort_values('m',ascending=False).index[:25]:print(line(k))
