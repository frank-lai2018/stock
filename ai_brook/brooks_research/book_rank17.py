"""第三十七階段：105 種「平穩上升」的排名，用 17 個樣本與 S1 的出場重做。規則見 goal80/protocol.md 的亥之三十七。

用法：python book_rank17.py run 樣本 | show
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
R17=sys.argv[1:];sys.argv=['book_own.py','_']
from book_own import *
from book_rank import factors,PAIR,NAME,BASE
if __name__=='__main__':
    table();t0=time.time()
    if R17[0]=='run':
        nm=R17[1];p,ok=panel_of(nm);T=[t for t in month_ends(p) if p.dates[t][:7] in ok and t>=250 and t+961<p.n];E20,E60=ema(p.last,20),ema(p.last,60);prev=lag(p.last);tr=np.fmax(p.h-p.l,np.fmax(np.abs(p.h-prev),np.abs(p.l-prev)));A=roll(np.where(np.isfinite(tr),tr,0),20,'mean');S={}
        for t in T:
            i=np.flatnonzero(p.ok[:,t]&p.can[:,t+1])
            if len(i)<20:continue
            R=pd.DataFrame(factors(p,t,i,E20,E60,A)).rank(pct=True).fillna(0).to_numpy()
            for k,q in enumerate(PAIR):S[(k,t)]=i[np.argsort(-R[:,list(q)].sum(axis=1),kind='stable')[:10]]
        keys=sorted({(int(a),t) for (k,t),v in S.items() for a in v});I,Q=np.array(keys).T;at={q:j for j,q in enumerate(keys)};r=full(p,I,Q,SPEED['中'],.40)[0];rows=[]
        for k in range(len(PAIR)):x=r[np.array([at[(int(a),t)] for (b,t),v in S.items() if b==k for a in v])];rows.append((nm,k,len(x),(x>0).mean()*100,x.mean()*100))
        pd.DataFrame(rows,columns=['樣本','k','筆數','勝率','每筆']).to_pickle(cache/f'book_rank17_{(ALL+NEW7).index(nm)}.pkl');b=rows[BASE];print(nm,'不同交易',len(keys),'S1',b[2],round(b[3],1),round(b[4],1),round(time.time()-t0),'秒')
    if R17[0]=='show':
        z=pd.concat([pd.read_pickle(cache/f'book_rank17_{k}.pkl') for k in range(17)]);W,M=(z.pivot(index='k',columns='樣本',values=v) for v in ('勝率','每筆'));t=pd.DataFrame(dict(排名方式=NAME,挑選勝率=W[ALL].mean(axis=1),挑選每筆=M[ALL].mean(axis=1),挑選不低於S1=(W[ALL].sub(W.loc[BASE,ALL])>=-1e-9).sum(axis=1),驗證勝率=W[NEW7].mean(axis=1),驗證每筆=M[NEW7].mean(axis=1),驗證不低於S1=(W[NEW7].sub(W.loc[BASE,NEW7])>=-1e-9).sum(axis=1)));t.insert(1,'是否為S1',['S1' if k==BASE else '' for k in t.index]);s=t.sort_values('挑選勝率',ascending=False);s.to_csv(OUT/'rank17.csv',index=False,encoding='utf-8-sig',float_format='%.2f');b=t.loc[BASE];print('S1 挑選期名次',int((t.挑選勝率>b.挑選勝率).sum())+1,'驗證期名次',int((t.驗證勝率>b.驗證勝率).sum())+1,'/ 105');print(s.head(12).round(1).to_string(index=False));print('S1',b[['挑選勝率','挑選每筆','驗證勝率','驗證每筆']].astype(float).round(1).to_dict());ok=s[s.挑選每筆>=b.挑選每筆];a=ok.iloc[0];print('第一名',a.排名方式,'｜挑選高 1 點',a.挑選勝率>=b.挑選勝率+1,'至少七個',a.挑選不低於S1>=7,'驗證高 1 點',a.驗證勝率>=b.驗證勝率+1,'至少四個',a.驗證不低於S1>=4);print('前 10 名在驗證期平均',round(ok.head(10).驗證勝率.mean(),1),round(ok.head(10).驗證每筆.mean(),1),'｜全部 105 種平均',round(t.驗證勝率.mean(),1),'｜等級相關　勝率',round(t.挑選勝率.corr(t.驗證勝率,method='spearman'),2),'每筆',round(t.挑選每筆.corr(t.驗證每筆,method='spearman'),2));u=t[t.排名方式.isin(F_)] if (F_:=[n for n in NAME if '＋' not in n]) else t;print('單一因子');print(u.sort_values('驗證勝率',ascending=False).round(1).to_string(index=False))
