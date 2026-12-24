"""第八十五階段：台股分族群的 K 棒訊號與進出。規則見 goal80/protocol.md 的亥之八十五。

用法：python tw_bar.py run 台股90|台股old|台股new@半導體|台股new@電子|台股new@傳產 | show
"""
import sys
TBR=sys.argv[1:];sys.argv=['x.py','_']
from book_bar2 import *
from tw_group import *
OUT=Path(__file__).resolve().parent/'goal80';TW=['台股90','台股old','台股new'];SETS={'半導體':['半導體'],'電子':['半導體','其他電子'],'傳產':['傳產']};CLASS={'任何多頭':SIG,'趨勢類':['強勢','光頭','連二','連三'],'反轉類':['反轉','兩K','外包','內包','雙底']};PER=lambda d:np.where(d<'2001','驗證一',np.where(d<'2016','挑選','驗證二'));IN4=['甲','乙','丙','戊'];OUT4=['X1','X3','X4','X0']
def run11(nm):
    nm,_,part=nm.partition('@');s=Book(nm);p=s.p;n=p.n;g=groups(p.codes);era_=PER(p.dates);S=[];T=[];rng=np.random.default_rng(11);F={}
    use=p.ok&p.use[None];use[:,:-1]&=p.can[:,1:];use[:,max(n-241,0):]=False;W=race(p,use)
    for k in 'DWM':F[k]=both(p,k)
    for lab,G in SETS.items():
        if part and lab!=part:continue
        m=np.isin(g,G);u=use&m[:,None];u&=u.sum(0)>=5;base=np.nansum(np.where(u,W,0),0)/np.maximum(u.sum(0),1)
        for k in 'DWM':
            ((b,x),_),end=F[k]
            for c,names in CLASS.items():
                a=np.logical_or.reduce([b[q] for q in names])
                for w in ('全部','順勢','拉回','新低'):
                    i,j=np.nonzero(a&x[w]&m[:,None]);t=end[j];q=u[i,t];i,t=i[q],t[q];d=W[i,t]-base[t]
                    for e in ('挑選','驗證一','驗證二'):
                        z=era_[t]==e
                        if z.sum()>=50:S.append(dict(族群=lab,週期=k,類別=c,位置=w,期=e,次數=int(z.sum()),先漲=W[i,t][z].mean()*100,差=d[z].mean()*100))
        # 完整進出，只買同一族群
        keep_u,keep_b=s.use,s.base;s.use=keep_u&m[:,None];s.base=keep_b&m[:,None];put=lambda q,end:(lambda y:(y.__setitem__((slice(None),end),q),y)[1])(np.zeros((p.S,n),bool))
        for c in PAIR:
            ((b,x),_),e1=F[c[0]];(_,(a,_)),e2=F[c[1]];any_=np.logical_or.reduce(list(b.values()));low=np.full((p.S,n),np.nan,'float32');ent={'甲':put(any_,e1),'乙':put(any_&x['順勢'],e1),'丙':put(any_&x['拉回'],e1),'戊':put(b['連二'],e1)};bear,flip=put(np.logical_or.reduce(list(a.values())),e2),put(a['連二'],e2);bear,flip=(bear,s.ahead(bear)),(flip,s.ahead(flip))
            for q in IN4:
                for r in OUT4:
                    i,t,y,px,cap,cut=s.play(ent[q],r,bear,flip,low)
                    if not len(i):continue
                    ok=s.base[:,t].any(0);i,t,y,px,cap=(v[ok] for v in (i,t,y,px,cap));j=s.rand(t,rng);w=s.exits(j,t,r,bear,flip,np.zeros(len(t)));R=COST(px);H=np.minimum(y,n-1)-t
                    for e in ('挑選','驗證一','驗證二'):
                        z=era_[t]==e
                        if z.sum()>=30:T.append(dict(族群=lab,週期=c,進場=q,出場=r,期=e,筆數=int(z.sum()),勝率=(R[z]>0).mean()*100,平均=R[z].mean()*100,勝率960=(COST(cap[z])>0).mean()*100,日均=H[z].mean(),日中位=np.median(H[z]),隨機勝率=(COST(w[1][z])>0).mean()*100,隨機平均=COST(w[1][z]).mean()*100))
        s.use,s.base=keep_u,keep_b
    pd.to_pickle((pd.DataFrame(S),pd.DataFrame(T)),cache/f"tw_bar_{TW.index(nm)}{['',*SETS].index(part)}.pkl")
if __name__=='__main__':
    if not TBR:sys.exit(__doc__)
    table();t0=time.time()
    if TBR[0]=='run':
        for nm in TBR[1:]:run11(nm);print(nm,round(time.time()-t0),'秒',flush=True)
    if TBR[0]=='show':
        Z=[pd.read_pickle(f) for k in range(3) for f in sorted(cache.glob(f'tw_bar_{k}*.pkl'))];a=pd.concat([x for x,_ in Z],ignore_index=True);b=pd.concat([x for _,x in Z],ignore_index=True)
        def pool(d,K,n,C):return d.groupby(K,sort=False).apply(lambda q:pd.Series({n:q[n].sum(),**{c:np.average(q[c],weights=q[n]) for c in C}}),include_groups=False).reset_index()   # 挑選期橫跨兩個樣本，依次數加權合併
        a=pool(a,['族群','週期','類別','位置','期'],'次數',['先漲','差']);b=pool(b,['族群','週期','進場','出場','期'],'筆數',['勝率','平均','勝率960','日均','日中位','隨機勝率','隨機平均']);a.to_csv(OUT/'tw_bar_signals.csv',index=False,encoding='utf-8-sig',float_format='%.2f');b.to_csv(OUT/'tw_bar_trades.csv',index=False,encoding='utf-8-sig',float_format='%.2f');E=['挑選','驗證一','驗證二']
        P=a.pivot(index=['族群','週期','類別','位置'],columns='期');d=P['差'];ok=(d['挑選']>=3)&(d['驗證二']>=1.5)&((d['驗證一']>=1.5)|(P.index.get_level_values(0)=='半導體'));print('訊號格數',len(P),'有用',P.index[ok].tolist());x=a.copy();x['格']=[f'{u:.0f}/{v:+.1f}' for u,v in zip(x.先漲,x.差)];print(x[x.類別=='任何多頭'].pivot(index=['族群','週期'],columns=['位置','期'],values='格').to_string())
        Q=b.pivot(index=['族群','週期','進場','出場'],columns='期');w,m=Q['勝率'],Q['平均'];semi=Q.index.get_level_values(0)=='半導體';c=(w['挑選']>=80)&(m['挑選']>=10)&(Q['勝率960']['挑選']>=75);r=w['挑選']-Q['隨機勝率']['挑選']>=3;v=(w['驗證二']>=80)&(m['驗證二']>=10)&(semi|((w['驗證一']>=80)&(m['驗證一']>=10)));print('\n進出組合',len(Q),'挑選達標',int(c.sum()),'而且比隨機高 3 點',int((c&r).sum()),'兩段驗證也達標（不看隨機）',int((c&v).sum()),'全部成立',Q.index[c&r&v].tolist())
        for k in OUT4:
            x=b[b.出場==k].copy();x['格']=[f'{u:.0f}/{v:+.1f}（{ru:.0f}/{rv:+.1f}）{dd:.0f}日' for u,v,ru,rv,dd in zip(x.勝率,x.平均,x.隨機勝率,x.隨機平均,x.日中位)];print('\n',EXS[k],'勝率/平均（同族群隨機）中位日數，進場甲：任何多頭訊號');print(x[x.進場=='甲'].pivot(index=['族群','週期'],columns='期',values='格')[E].reindex([(g_,c_) for g_ in SETS for c_ in PAIR]).to_string())
