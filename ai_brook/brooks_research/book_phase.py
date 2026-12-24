"""第二十四階段：大盤條件的鄰近數字，以及不同大盤階段的勝率。只用已算好的 S1 交易，不重新選股。

用法：python book_phase.py prep | near | phase
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
PHASE=sys.argv[1:];sys.argv=['book_unify.py','_']
from book_unify import *
from book_far import since
NEW6=['日本','英國','歐陸','香港','澳洲','加拿大'];G24,S24=SPEED['中'],.40
def index_of(nm):
    if nm=='台股':w=pd.read_csv(cache/'index_1997.csv');return w.trade_date.to_numpy(str),w.close.to_numpy(float)
    z=np.load(cache/('book_us.npz' if nm=='美股' else f'book_x{NEW6.index(nm)}.npz'));return z['dates'].astype(str),z['index'].astype(float)
if __name__=='__main__':
    table()
    if PHASE[0]=='prep':
        # 台股與美股不看大盤的 S1 交易，新市場已在 book_abroad 算過
        out=[]
        for tag in PHASE[1:]:
            p=pool(tag);i,t=trades(p,960,free=True);r=full(p,i,t,G24,S24)[0];out.append(pd.DataFrame(dict(市場=p.name,date=p.dates[t],r=r)))
        pd.concat(out).to_pickle(cache/f'book_phase_{"_".join(PHASE[1:])}.pkl');print(PHASE[1:],sum(len(x) for x in out))
    def load():
        a=pd.concat([pd.read_pickle(cache/f'book_abroad_{k}.pkl') for k in range(6)]);a=a[a.池=='S1，不看大盤'][['市場','date','r']];return pd.concat([a,*[pd.read_pickle(f) for f in sorted(cache.glob('book_phase_*.pkl'))]],ignore_index=True)
    if PHASE[0]=='near':
        z=load();z=z[z.市場.isin(NEW6)];z['w']=z.r>0;I={m:index_of(m) for m in NEW6};base=z.groupby('市場').w.mean();rows=[]
        for k in (12,16,20,24,30):
            for w in (0,5,10,15):
                ok=np.zeros(len(z),bool)
                for m,(d,v) in I.items():q=(z.市場==m).to_numpy();ok[q]=pd.Series(can_buy(d,v,k,w),index=d).reindex(z.date[q]).fillna(True).to_numpy(bool)
                y=z[ok];g=y.groupby('市場').w.mean();rows.append(dict(長走勢=k,等待=w,勝率=y.w.mean()*100,每筆=y.r.mean()*100,保留月份=y.groupby('市場').date.nunique().sum()/z.groupby('市場').date.nunique().sum()*100,優於不看大盤的市場=int((g>base).sum())))
        t=pd.DataFrame(rows);t.to_csv(OUT/'phase_near.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print('不看大盤',round(z.w.mean()*100,1),round(z.r.mean()*100,1));print(t.assign(格=[f'{a:.1f}/{b:+.1f}/{c:.0f}%/{d}' for a,b,c,d in zip(t.勝率,t.每筆,t.保留月份,t.優於不看大盤的市場)]).pivot(index='長走勢',columns='等待',values='格').to_string())
    if PHASE[0]=='phase':
        z=load();z['run']=np.nan;z['gap']=np.nan
        for m in z.市場.unique():d,v=index_of(m);q=(z.市場==m).to_numpy();z.loc[q,'run']=market(d,v)[MEASURE[2]].reindex(z.date[q]).to_numpy();z.loc[q,'gap']=since(d,v).reindex(z.date[q]).to_numpy()
        z['w']=z.r>0;z['階段']=np.where(z.run>=20,'過頭 20+',np.where(z.gap<10,'結束後 0–9',pd.cut(z.run,[-1,0,5,10,15,19],labels=['均線下','1–5','6–10','11–15','16–19']).astype(str)));z=z[z.run.notna()];C=['均線下','1–5','6–10','11–15','16–19','過頭 20+','結束後 0–9'];M=['台股','美股',*NEW6];a=z.pivot_table(index='市場',columns='階段',values='w',aggfunc='mean').reindex(M)[C]*100;n=z.groupby(['市場','階段']).date.nunique().unstack().reindex(M)[C];print('勝率');print(a.round(0).to_string());print('月份數');print(n.to_string());good=z[z.階段.isin(C[:5])];o=[]
        for c in C[:5]:d=[(good[(good.市場==m)&(good.階段==c)].w.mean()-good[(good.市場==m)&(good.階段!=c)].w.mean())*100 for m in M];x=good[good.階段==c];o.append(dict(階段=c,合計勝率=x.w.mean()*100,每筆=x.r.mean()*100,較差五點以上的市場=int(sum(v<=-5 for v in d)),各市場差距=' '.join(f'{v:+.0f}' for v in d)))
        t=pd.DataFrame(o);print(t.round(1).to_string(index=False));t.to_csv(OUT/'phase_groups.csv',index=False,encoding='utf-8-sig',float_format='%.2f');a.round(1).to_csv(OUT/'phase_markets.csv',encoding='utf-8-sig')
