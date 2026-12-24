"""第三十五階段：大盤在交易區間頂部時不買 S1。規則見 goal80/protocol.md 的亥之三十五。

用法：python book_range.py pick | hold | map
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
SIDE=sys.argv[1:];sys.argv=['book_now.py','_']
from book_now import *
NEW7=['韓國','印度','東南亞','拉丁美洲','北歐','美國中型','美國小型'];WAYS4=['甲 均線走平','乙 反覆穿越','丙 沒有進展','丁 至少兩項']
def closes_of(nm):
    """各市場指數的日期與收盤。台股接上 1990 年起的官方指數。"""
    if nm=='台股':
        a=pd.read_csv(cache/'index_1990.csv').set_index('trade_date').close;b=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;return pd.concat([a,b[b.index>a.index[-1]]])
    q=np.load(cache/('book_us.npz' if nm=='美股' else f'book_y{NEW7.index(nm)}.npz' if nm in NEW7 else f'book_x{ALL.index(nm)-4}.npz'));return pd.Series(q['index'].astype(float),index=q['dates'].astype(str)).dropna()
def signs(s):
    """每個月底的三個特徵與位置。月收盤只用當月最後一個交易日。"""
    c=s.groupby(s.index.str[:7]).last();e=c.ewm(span=20,adjust=False,min_periods=20).mean();step=c.diff().abs().rolling(20).mean();side=np.sign(c-e);cross=(side!=side.shift()).where(side.notna()&side.shift().notna(),0).astype(float);hi,lo=c.rolling(20).max(),c.rolling(20).min();d=pd.DataFrame(dict(flat=(e-e.shift(10)).abs()<step,cross=cross.rolling(20).sum()>=3,stuck=(c-c.shift(20)).abs()<.5*(hi-lo),top=(c-lo)>=2/3*(hi-lo)));d['known']=e.shift(10).notna()&c.shift(20).notna();return d
def block(d):
    n=d.flat.astype(int)+d.cross.astype(int)+d.stuck.astype(int);k=d.known&d.top;return {WAYS4[0]:k&d.flat,WAYS4[1]:k&d.cross,WAYS4[2]:k&d.stuck,WAYS4[3]:k&(n>=2)}
def trades_of(group):
    """已算好的 S1 交易，加上大盤特徵。只留現行大盤條件允許的月份。"""
    out=[]
    if group=='挑選':
        for k,nm in enumerate(ALL):z=pd.read_pickle(cache/f'book_now_{k}.pkl');z['樣本']=nm;z['ok']=(z.run<20)&(z.gap15>=10);out.append(z[['樣本','市場','date','m','r','ok','run']])
    else:
        for k,nm in enumerate(NEW7):z=pd.read_pickle(cache/f'book_abroad2_{k}.pkl');z=z[z.池=='S1，不看大盤'].assign(樣本=nm,ok=lambda v:v.新.astype(bool));out.append(z[['樣本','市場','date','m','r','ok','run']])
    z=pd.concat(out,ignore_index=True);z=pd.concat([x.join(signs(closes_of(nm)),on='m') for nm,x in z.groupby('市場',sort=False)]);z['w']=z.r>0
    for c in ('flat','cross','stuck','top','known'):z[c]=z[c].fillna(False).astype(bool)
    return z
if __name__=='__main__':
    table();f=lambda q:f'{q.w.mean()*100:.1f}/{q.r.mean()*100:+.1f}' if len(q) else '—';mon=lambda q:len(q.drop_duplicates(['樣本','date']))
    if SIDE[0] in ('pick','hold'):
        z=trades_of('挑選' if SIDE[0]=='pick' else '驗證');names=ALL if SIDE[0]=='pick' else NEW7;b=z[z.ok];B=b.groupby('樣本').w.mean()*100;rows=[dict(條件='現行',合計=f(b),筆數=len(b),保留月份=100,**{s:f(b[b.樣本==s]) for s in names},不低於現行=len(names),_w=b.w.mean()*100,_t=B.get('台股90',0))]
        for nm,g in block(b).items():x=b[~g];q=x.groupby('樣本').w.mean()*100;rows.append(dict(條件=nm,合計=f(x),筆數=len(x),保留月份=round(mon(x)/mon(b)*100),**{s:f(x[x.樣本==s]) for s in names},不低於現行=int(((q-B)>=(-1 if SIDE[0]=='pick' else -1e-9)).sum()),擋下=f(b[g]),擋下月份=mon(b[g]),_w=x.w.mean()*100,_t=q.get('台股90',0)))
        t=pd.DataFrame(rows);t['通過']=((t._w>=t._w[0]+1)&(t._t>=t._t[0]+5)&(t.不低於現行>=7)&(t.保留月份>=60)) if SIDE[0]=='pick' else ((t._w>=t._w[0]+1)&(t.不低於現行>=4));t.drop(columns=['_w','_t']).to_csv(OUT/f'range_{SIDE[0]}.csv',index=False,encoding='utf-8-sig');print(t.drop(columns=['_w','_t']).T.to_string())
    if SIDE[0]=='map':
        rows=[]
        for g in ('挑選','驗證'):
            b=trades_of(g);b=b[b.ok&b.known];n=b.flat.astype(int)+b.cross.astype(int)+b.stuck.astype(int);b['狀態']=np.where(n>=2,'區間','趨勢');b['位置']=np.where(b.top,'上方三分之一','其他位置')
            for (s,p),x in b.groupby(['狀態','位置']):rows.append(dict(樣本=g,狀態=s,位置=p,月份=mon(x),S1=f(x)))
        t=pd.DataFrame(rows);t.to_csv(OUT/'range_map.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False))
    if SIDE[0]=='near':
        # 大盤條件的鄰近數字：連續 k 個月以上不買，least 個月以上的走勢結束後等 wait 個月。只用第二批七個市場
        z=pd.concat([pd.read_pickle(cache/f'book_abroad2_{k}.pkl').query("池=='S1，不看大盤'").assign(樣本=nm) for k,nm in enumerate(NEW7)],ignore_index=True);z['w']=z.r>0;R={}
        for nm in NEW7:s=closes_of(nm);R[nm]=months(s.index,s.to_numpy()).set_axis(pd.Index(s.groupby(s.index.str[:7]).last().index))
        def gaps(d,least):
            g=999;o=[];r0=0
            for r in d.run:
                g=0 if r==0 and r0>=least else min(g+1,999);o.append(g);r0=r
            return pd.Series(o,index=d.index)
        rows=[]
        for k in (12,16,20,24,30):
            for least in (15,k):
                for wait in (0,5,10,15):
                    if least>k:continue
                    ok=np.zeros(len(z),bool)
                    for nm in NEW7:d=R[nm];a=(d.run<k)&(gaps(d,least)>=wait);q=(z.樣本==nm).to_numpy();ok[q]=a.reindex(z.m[q]).fillna(False).to_numpy(bool)
                    x=z[ok];rows.append(dict(長走勢=k,結束後要等的長度=least,等待=wait,勝率=x.w.mean()*100,每筆=x.r.mean()*100,保留月份=mon(x)/mon(z)*100))
        t=pd.DataFrame(rows).drop_duplicates(['長走勢','結束後要等的長度','等待']);t.to_csv(OUT/'range_near.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print('不看大盤',f(z),'月份',mon(z));t['格']=[f'{a:.1f}/{b:+.1f}/{c:.0f}%' for a,b,c in zip(t.勝率,t.每筆,t.保留月份)];print(t.pivot(index=['長走勢','結束後要等的長度'],columns='等待',values='格').to_string())
