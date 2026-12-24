"""第八十二階段：整籃賺 10% 後看到日 K 空頭才賣，和固定停利、單純多等幾天的公平比較。規則見 goal80/protocol.md 的亥之八十二。

用法：python book_bar7.py show　需要先跑 book_bar5.py run
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
sys.argv=['x.py','_']
from book_bar5 import *
OUT=Path(__file__).resolve().parent/'goal80';table()
D={}
for k in range(20):D.update(pd.read_pickle(cache/f'bar_path_{k}.pkl'))
KEY=list(D);who=np.array([k[0] for k in KEY]);G=[('挑選',np.isin(who,OLD)),('台股',np.char.startswith(who.astype(str),'台股')),('驗證一',np.isin(who,VAL[:7])),('驗證二',np.isin(who,VAL[7:])),('全部',np.ones(len(who),bool))]
def sell(B,O,k):
    """k 為決定賣出的那天（從 0 起），隔天開盤賣。沒有就抱滿 960 日。"""
    return (COST(float(O[k+1])),k+2) if k is not None and k<MAX and k+1<len(O) else (COST(float(B[MAX-1])),MAX)
first=lambda c:(lambda q:int(q[0]) if len(q) else None)(np.flatnonzero(c[:MAX]))
def every(f):return np.array([sell(B,O,f(COST(B.astype(float)),b)) for B,O,b in D.values()])
base=[first(COST(B.astype(float))>=.1) for B,_,_ in D.values()];e4=[first((COST(B.astype(float))>=.1)&b) for B,_,b in D.values()];wait=np.array([y-x if x is not None and y is not None else -1 for x,y in zip(base,e4)]);dev=G[0][1];mean=int(round(wait[dev&(wait>=0)].mean()));print('E4 從達到 10% 到看見空頭訊號，挑選樣本平均',round(wait[dev&(wait>=0)].mean(),1),'日，中位數',np.median(wait[dev&(wait>=0)]))
R={'現行 30→15%':every(lambda c,b:first(1+c>=0) if False else None)};R={}
g=np.array(G44[:MAX])
R['現行 30→15%']=np.array([sell(B,O,first(B[:MAX]>=(1+g[:len(B[:MAX])])*(1-EPS))) for B,O,_ in D.values()])
for x in (.08,.10,.12,.15):R[f'固定停利 {x*100:.0f}%']=every(lambda c,b,x=x:first(c>=x))
for x in (.05,.08,.10,.12,.15):R[f'賺 {x*100:.0f}% 後日 K 空頭']=every(lambda c,b,x=x:first((c>=x)&b))
R[f'賺 10% 後固定等 {mean} 日']=np.array([sell(B,O,None if k is None else k+mean) for (B,O,_),k in zip(D.values(),base)])
rng=np.random.default_rng(5);pool={l:wait[m&(wait>=0)] for l,m in G};draw=np.zeros((20,len(D),2))
for r in range(20):draw[r]=[sell(B,O,None if k is None else k+int(w)) for (B,O,_),k,w in zip(D.values(),base,rng.choice(pool['挑選'],len(D)))]
rows=[]
for l,m in G:
    for k,v in R.items():w=v[m];rows.append(dict(組=l,做法=k,籃=len(w),勝率=(w[:,0]>0).mean()*100,平均=w[:,0].mean()*100,日均=w[:,1].mean(),日中位=np.median(w[:,1]),最差=w[:,0].min()*100))
    w=draw[:,m];rows.append(dict(組=l,做法='賺 10% 後隨機等同樣天數',籃=int(m.sum()),勝率=(w[...,0]>0).mean()*100,平均=w[...,0].mean()*100,日均=w[...,1].mean(),日中位=np.median(w[...,1]),最差=w[...,0].min()*100))
t=pd.DataFrame(rows);t.to_csv(OUT/'bar_exit_fair.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
for c in ('勝率','平均','日中位','日均'):print('\n'+c);print(t.pivot(index='做法',columns='組',values=c)[[l for l,_ in G]].reindex(list(dict.fromkeys(t.做法))).round(1).to_string())
a=t.set_index(['組','做法']);print('\n判斷一：E4 減隨機等待，平均與勝率',{l:(round(a.平均[l]['賺 10% 後日 K 空頭']-a.平均[l]['賺 10% 後隨機等同樣天數'],2),round(a.勝率[l]['賺 10% 後日 K 空頭']-a.勝率[l]['賺 10% 後隨機等同樣天數'],2)) for l,_ in G})
