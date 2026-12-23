"""第三十六階段：不買自己已經走過頭的個股。規則見 goal80/protocol.md 的亥之三十六。

用法：python book_own.py run 樣本 | pick | hold | groups　樣本為 book_now 的十個與 book_abroad2 的七個
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
OWN=sys.argv[1:];sys.argv=['book_now.py','_']
from book_now import *
NEW7=['韓國','印度','東南亞','拉丁美洲','北歐','美國中型','美國小型'];KIND={'現行':None,'甲 個股過頭':'a','乙 過頭或剛結束':'b','丙 週線過頭':'c'}
def counts(C,least=15):
    """每檔股票逐根計算：連續幾根收在 20 根 EMA 之上、距離上次 least 根以上走勢結束幾根。"""
    S,n=C.shape;E=pd.DataFrame(C.T.astype(float)).ewm(span=20,adjust=False,min_periods=20).mean().to_numpy(copy=True).T;have=np.isfinite(C);first=np.where(have.any(1),have.argmax(1),10**6);E[np.arange(n)[None]-first[:,None]<19]=np.nan;up=C>E;run=np.zeros((S,n),int);gap=np.full((S,n),999);r=np.zeros(S,int);g=np.full(S,999)
    for j in range(n):end=~up[:,j]&(r>=least);g=np.where(end,0,np.minimum(g+1,999));r=np.where(up[:,j],r+1,0);run[:,j]=r;gap[:,j]=g
    return run,gap
def panel_of(nm):
    if nm in NEW7:p=Panel(f'y{NEW7.index(nm)}');p.allow=np.ones(p.n,bool);z=pd.read_pickle(cache/f'book_abroad2_{NEW7.index(nm)}.pkl');z=z[z.池=='S1，不看大盤'];ok=set(z.m[z.新.astype(bool)])
    else:p,_,_=sample_(nm);z=pd.read_pickle(cache/f'book_now_{ALL.index(nm)}.pkl');ok=set(z.m[(z.run<20)&(z.gap>=10)&~((z.ago<10)&(z.prev>=15))])
    return p,ok
if __name__=='__main__':
    table();t0=time.time();what=OWN[0]
    if what=='run':
        nm=OWN[1];p,ok=panel_of(nm);me=month_ends(p);rm,gm=counts(p.last[:,me]);wk=np.flatnonzero(week_end(p.dates));rw,_=counts(p.last[:,wk]);T=[t for t in me if p.dates[t][:7] in ok and t+961<p.n];C=calm_at(p,T,150);col={t:k for k,t in enumerate(me)};R=[]
        for t,i in C.items():
            i=i[p.can[i,t+1]];k=col[t];w=int(np.searchsorted(wk,t,side='right'))-1;a=rm[i,k];b=gm[i,k];c=rw[i,w] if w>=0 else np.zeros(len(i),int);bad={'a':a>=20,'b':(a>=20)|(b<10),'c':c>=20};use=np.zeros(len(i),int)
            for q,(name,key) in enumerate(KIND.items()):g=np.flatnonzero(~bad[key] if key else np.ones(len(i),bool))[:10];use[g]|=1<<q
            g=np.flatnonzero(use);R.append(pd.DataFrame(dict(t=t,i=i[g],use=use[g],rank=g,mrun=a[g],mgap=b[g],wrun=c[g])))
        z=pd.concat(R,ignore_index=True);r,d,_,_,h=full(p,z.i.to_numpy(),z.t.to_numpy(),SPEED['中'],.40);z['r']=r;z['days']=d;z['date']=p.dates[z.t];z['樣本']=nm;z.drop(columns=['t','i']).to_pickle(cache/f'book_own_{(ALL+NEW7).index(nm)}.pkl');print(nm,'月份',len(C),{k:int((z.use&(1<<q)>0).sum()) for q,k in enumerate(KIND)},round(time.time()-t0),'秒');sys.exit()
    f=lambda q:f'{(q.r>0).mean()*100:.1f}/{q.r.mean()*100:+.1f}' if len(q) else '—'
    if what in ('pick','hold'):
        names=ALL if what=='pick' else NEW7;z=pd.concat([pd.read_pickle(cache/f'book_own_{(ALL+NEW7).index(n)}.pkl') for n in names],ignore_index=True);rows=[];B=None
        for q,k in enumerate(KIND):
            x=z[(z.use&(1<<q))>0];w=x.groupby('樣本').r.agg(lambda v:(v>0).mean()*100);B=w if B is None else B;rows.append(dict(條件=k,合計=f(x),筆數=len(x),每月檔數=round(len(x)/len(x.drop_duplicates(['樣本','date'])),1),**{n:f(x[x.樣本==n]) for n in names},不低於現行=int(((w-B)>=(-1 if what=='pick' else -1e-9)).sum()),_w=(x.r>0).mean()*100,_r=x.r.mean()*100))
        t=pd.DataFrame(rows);t['通過']=(t._w>=t._w[0]+1)&(t.不低於現行>=(7 if what=='pick' else 4))&((t._r>=t._r[0])&(t.每月檔數>=8) if what=='pick' else True);t.drop(columns=['_w','_r']).to_csv(OUT/f'own_{what}.csv',index=False,encoding='utf-8-sig');print(t.drop(columns=['_w','_r']).T.to_string())
    if what=='groups':
        z=pd.concat([pd.read_pickle(cache/f'book_own_{k}.pkl') for k in range(17)],ignore_index=True);z=z[(z.use&1)>0];z['組']=np.where(z.樣本.isin(ALL),'挑選樣本','第二批市場');L=[-1,0,5,10,19,39,59,999];N=['0','1–5','6–10','11–19','20–39','40–59','60 以上'];z['月線']=pd.cut(z.mrun,L,labels=N);z['週線']=pd.cut(z.wrun,[-1,0,9,19,39,59,999],labels=['0','1–9','10–19','20–39','40–59','60 以上']);o=[]
        for c in ('月線','週線'):
            t=z.groupby([c,'組'],observed=False).apply(lambda q:pd.Series(dict(筆數=len(q),結果=f(q))),include_groups=False).unstack();print('\n個股'+c+'連續根數');print(t.to_string());y=z.groupby(c,observed=False).r.agg(筆數='size',勝率=lambda v:(v>0).mean()*100,每筆=lambda v:v.mean()*100).reset_index().rename(columns={c:'連續根數'});y.insert(0,'週期',c);o.append(y)
        pd.concat(o).to_csv(OUT/'own_groups.csv',index=False,encoding='utf-8-sig',float_format='%.1f')
