"""第五十至五十二階段：整籃版在不允許的月份、整籃的目標、三種策略放同一個帳戶。規則見 goal80/protocol.md 的亥之五十至五十二。

用法：python book_crate.py save 樣本 | state | goal | mix　樣本為 book_now 的十個與 book_abroad2 的七個
save 把每個月底 S1 前 20 檔的整籃走勢存進 cache，其餘指令只讀這些檔案
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
CR=sys.argv[1:];sys.argv=['book_lots.py','_']
from book_lots import *
SIX=ALL+NEW7;box=lambda nm:cache/f'book_crate_{SIX.index(nm)}.pkl'
def load_(nm):return pd.read_pickle(box(nm))
W_=lambda v:(np.asarray(v,float)>0).mean()*100 if len(v) else np.nan
T_=lambda v:f'{W_(v):.1f}/{np.mean(v)*100:+.1f}' if len(v) else '—'
if __name__=='__main__':
    table();t0=time.time()
    if CR[0]=='save':
        nm=CR[1];p,we,A,good,last=setup(nm);ix=index_of(nm,p)
        if nm[:2]=='台股' or nm=='美股':d,v=sample_(nm)[1:]
        else:f=int(np.argmax(np.isfinite(p.index)));d,v=(p.dates[f:],pd.Series(p.index).ffill().to_numpy(float)[f:]) if nm in NEW7 else sample_(nm)[1:]
        st=months(np.asarray(d).astype(str),v);st.index=st.index.str[:7];K={};R=[]
        for t in sorted(A):
            if t+3>=p.n:continue
            i=A[t];i=i[p.can[i,t+1]];L=min(962,p.n-1-t);o,c=(np.asarray(x) for x in p.paths(i,np.full(len(i),t),L)[2:]);K[t]=(c.mean(0).astype('float64'),o.mean(0).astype('float64'));x=st.loc[p.dates[t][:7]];R.append((t,p.dates[t],int(x.run),int(x.gap15),t in good))
        pd.to_pickle(dict(樣本=nm,dates=p.dates,we=we,last=last,ix=np.asarray(ix,float),K=K,m=pd.DataFrame(R,columns=['t','date','run','gap','good'])),box(nm));print(nm,'月底',len(K),'允許',len(good),round(time.time()-t0),'秒')
    if CR[0]=='state':
        # 亥之五十
        R=[]
        for nm in SIX:
            z=load_(nm);we=z['we'];n=len(z['dates'])
            for r in z['m'].itertuples():
                if r.t+961>=n:continue
                B,O=z['K'][r.t];x,d,h=leave(B,O,we[r.t+1:r.t+1+len(B)]);q=z['ix'][r.t+1:r.t+1+len(B)]/z['ix'][r.t];y,_,_=leave(q,q,we[r.t+1:r.t+1+len(B)]);R.append(dict(樣本=nm,月份=r.date[:7],連續=r.run,結束後=r.gap,允許=r.good,整籃=COST(x),日=d,因=h,深=B[:d].min()-1,指數=COST(y) if np.isfinite(y) else np.nan))
        z=pd.DataFrame(R);g=np.select([z.允許,z.連續>=40,z.連續>=30,z.連續>=20,z.結束後<=4,z.結束後<=9],['允許','走過頭 40 以上','走過頭 30–39','走過頭 20–29','結束後 0–4 個月','結束後 5–9 個月'],'其他');z['組']=g;z['批']=np.where(z.樣本.isin(ALL),'挑選','驗證');z.to_csv(OUT/'crate_state.csv',index=False,encoding='utf-8-sig',float_format='%.4f');rows=[]
        for k in ['允許','走過頭 20–29','走過頭 30–39','走過頭 40 以上','結束後 0–4 個月','結束後 5–9 個月','其他']:
            x=z[z.組==k];a,b=x[x.批=='挑選'].整籃,x[x.批=='驗證'].整籃;ok=len(a)>=50 and len(b)>=50 and min(W_(a),W_(b))>=85 and min(a.mean(),b.mean())>=.10;rows.append(dict(組=k,籃數=len(x),全部=T_(x.整籃),挑選=f'{T_(a)} ({len(a)})',驗證=f'{T_(b)} ({len(b)})',台股=T_(x[x.樣本.str[:2]=='台股'].整籃)+f" ({int((x.樣本.str[:2]=='台股').sum())})",指數=T_(x.指數.dropna()),最差=round(x.整籃.min()*100,1) if len(x) else None,深中位=round(x.深.median()*100,1) if len(x) else None,通過=ok))
        t=pd.DataFrame(rows);t.to_csv(OUT/'crate_state_summary.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False));x=z[~z.允許];print('不允許合計',len(x),T_(x.整籃),'挑選',T_(x[x.批=='挑選'].整籃),'驗證',T_(x[x.批=='驗證'].整籃));print('台股 不允許的每個月',' '.join(f"{a.月份}:{a.整籃*100:+.0f}" for a in z[(z.樣本.str[:2]=='台股')&~z.允許].itertuples()));y=x.groupby(['組',x.月份.str[:4]]).整籃.agg([len,W_]).round(0).astype(int);print('不允許的進場年份',{k:' '.join(f'{b}:{int(v.iloc[1])}%({int(v.iloc[0])})' for (_,b),v in g_.iterrows()) for k,g_ in y.groupby(level=0)})
