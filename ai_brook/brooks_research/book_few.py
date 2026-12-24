"""第六十九階段：S1 籃買幾檔才夠。規則見 goal80/protocol.md 的亥之六十九。

用法：python book_few.py run 樣本 | rand 樣本 | show | randshow　rand 為同月份隨機 20 檔的對照（不停損）。樣本為 book_now 的十個與 book_abroad2 的七個
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
FE=sys.argv[1:];sys.argv=['book_lots.py','_']
from book_lots import *
SIX=ALL+NEW7;TOP=(20,15,10,5,3,1);PICK=(10,5);DRAW=20;T_=lambda v:f'{(np.asarray(v,float)>0).mean()*100:.1f}/{np.mean(v)*100:+.1f}' if len(v) else '—'
if __name__=='__main__':
    table();t0=time.time()
    if FE[0]=='run':
        nm=FE[1];p,we,A,good,last=setup(nm);R=[];rng=np.random.default_rng(11)
        for t in sorted(good):
            i=A[t][p.can[A[t],t+1]] if t+961<p.n else []
            if len(i)<15:continue
            o,c=(np.asarray(x,float) for x in p.paths(i,np.full(len(i),t),962)[2:]);w=we[t+1:t+963];r=dict(樣本=nm,月份=p.dates[t][:7],檔=len(i))
            def go(q):x,d,_=leave(c[q].mean(0),o[q].mean(0),w,G44,9.);return COST(x),d,c[q].mean(0)[:d].min()-1
            for m in TOP:r[f'前{m}'],r[f'前{m}日'],r[f'前{m}深']=go(np.arange(min(m,len(i))))
            for m in PICK:
                v=np.array([go(rng.choice(len(i),m,replace=False)) for _ in range(DRAW)]);r[f'任選{m}勝'],r[f'任選{m}']=(v[:,0]>0).mean(),v[:,0].mean();r[f'任選{m}差']=v[:,0].min();r[f'任選{m}深']=np.median(v[:,2])
            R.append(r)
        pd.DataFrame(R).to_pickle(cache/f'book_few_{SIX.index(nm)}.pkl');print(nm,len(R),round(time.time()-t0),'秒')
    if FE[0]=='rand':
        nm=FE[1];p,we,A,good,last=setup(nm);R=[];rng=np.random.default_rng(7)
        for t in sorted(good):
            i=A[t][p.can[A[t],t+1]] if t+961<p.n else []
            if len(i)<15:continue
            w=we[t+1:t+963];ok=np.flatnonzero(p.ok[:,t]&p.can[:,t+1]);v=[]
            for c in (i,*(rng.choice(ok,min(20,len(ok)),replace=False) for _ in range(3))):o,b=(np.asarray(x,float).mean(0) for x in p.paths(c,np.full(len(c),t),962)[2:]);x,d,_=leave(b,o,w,G44,9.);v.append((COST(x),b[:d].min()-1))
            R.append(dict(樣本=nm,月份=p.dates[t][:7],S1=v[0][0],S1深=v[0][1],隨機勝=np.mean([a>0 for a,_ in v[1:]]),隨機=np.mean([a for a,_ in v[1:]]),隨機深=np.mean([b for _,b in v[1:]])))
        pd.DataFrame(R).to_pickle(cache/f'book_rand_{SIX.index(nm)}.pkl');print(nm,len(R),round(time.time()-t0),'秒')
    if FE[0]=='randshow':
        z=pd.concat([pd.read_pickle(cache/f'book_rand_{k}.pkl') for k in range(17)],ignore_index=True);z.to_csv(OUT/'rand.csv',index=False,encoding='utf-8-sig',float_format='%.4f');tw=z.樣本.str[:2]=='台股';y=z.月份.str[:4].astype(int);G=[(n,z.樣本==n) for n in SIX]+[('17 個樣本',y>0),('台股合計',tw),('海外',~tw),('1997–2000',(y>=1997)&(y<=2000)),('2006–2007',(y>=2006)&(y<=2007))];t=pd.DataFrame([dict(組=k,籃=int(m.sum()),S1=T_(z.S1[m]),隨機=f'{z.隨機勝[m].mean()*100:.1f}/{z.隨機[m].mean()*100:+.1f}',S1深=z.S1深[m].median()*100,隨機深=z.隨機深[m].median()*100,S1深平均=z.S1深[m].mean()*100,隨機深平均=z.隨機深[m].mean()*100,較淺=(z.S1深[m]>z.隨機深[m]).mean()*100) for k,m in G]);t.to_csv(OUT/'rand_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(1).to_string(index=False))
    if FE[0]=='show':
        z=pd.concat([pd.read_pickle(cache/f'book_few_{k}.pkl') for k in range(17)],ignore_index=True);z.to_csv(OUT/'few.csv',index=False,encoding='utf-8-sig',float_format='%.4f');a,b,tw=z.樣本.isin(ALL),z.樣本.isin(NEW7),z.樣本.str[:2]=='台股';rows=[]
        def res(m,k):
            x=z[m]
            if k[0]=='前':return (x[k]>0).mean()*100,x[k].mean()*100
            return x[k+'勝'].mean()*100,x[k].mean()*100
        for k in [f'前{m}' for m in TOP]+[f'任選{m}' for m in PICK]:
            g=lambda m:'%.1f/%+.1f'%res(m,k);A_,B_=res(a,k),res(b,k);A0,B0=res(a,'前20'),res(b,'前20');v=z[k];rows.append(dict(買法=k,籃=len(z),全部=g(a|b),挑選=g(a),驗證=g(b),台股=g(tw),台股0122=g(tw&(z.樣本!='台股90')),台股9300=g(z.樣本=='台股90'),最差=(z[k] if k[0]=='前' else z[k+'差']).min()*100,賠錢平均=v[v<=0].mean()*100 if k[0]=='前' else np.nan,深中位=z[k+'深'].median()*100,深一成=z[k+'深'].quantile(.1)*100,可接受=min(A_[0],B_[0])>=90 and min(A_[1],B_[1])>=12 and A_[0]>=A0[0]-3 and B_[0]>=B0[0]-3))
        t=pd.DataFrame(rows);t.to_csv(OUT/'few_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(1).to_string(index=False))
