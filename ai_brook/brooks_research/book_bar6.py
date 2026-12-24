"""第八十一階段：大盤指數的 K 棒進出。規則見 goal80/protocol.md 的亥之八十一。

用法：python book_bar6.py fetch | run 週期… | show
fetch 從 Yahoo Finance 抓 36 個大盤指數的開高低收，存在 cache/index_ohlc/，資料只當數字讀取
"""
import sys
IXB=sys.argv[1:];sys.argv=['x.py','_']
import json,urllib.request
from types import SimpleNamespace
from book_bar2 import *
OUT=Path(__file__).resolve().parent/'goal80';BOX=cache/'index_ohlc'
FIRST={'^TWII':'台灣加權','^GSPC':'標普 500','^DJI':'道瓊','^IXIC':'那斯達克','^N225':'日經 225','^FTSE':'英國','^GDAXI':'德國','^FCHI':'法國','^HSI':'恆生','^AXJO':'澳洲','^GSPTSE':'加拿大','^RUT':'羅素 2000'}
REST={'^KS11':'韓國','^KQ11':'韓國 KOSDAQ','^BSESN':'印度','^STI':'新加坡','^BVSP':'巴西','^OMX':'瑞典','^AEX':'荷蘭','^BFX':'比利時','^ATX':'奧地利','^SSMI':'瑞士','^IBEX':'西班牙','FTSEMIB.MI':'義大利','^ISEQ':'愛爾蘭','^OMXH25':'芬蘭','GD.AT':'希臘','PSI20.LS':'葡萄牙','^MXX':'墨西哥','^JKSE':'印尼','^KLSE':'馬來西亞','^SET.BK':'泰國','PSEI.PS':'菲律賓','^TA125.TA':'以色列','^NZ50':'紐西蘭','000001.SS':'上海'}
IDX={**FIRST,**REST}
def fetch():
    from book_abroad import read
    BOX.mkdir(exist_ok=True)
    for s in IDX:
        f=BOX/f"{s.replace('^','_')}.npz"
        if f.exists():continue
        try:
            j=json.loads(read(f'https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(s)}?period1=315532800&period2=1798000000&interval=1d',2))['chart']['result'][0];q=j['indicators']['quote'][0];v=lambda x:np.array([np.nan if y is None else y for y in x],float);d=pd.to_datetime(np.array(j['timestamp'])+j['meta'].get('gmtoffset',0),unit='s').strftime('%Y-%m-%d').to_numpy(str);np.savez_compressed(f,d=d,o=v(q['open']),h=v(q['high']),l=v(q['low']),c=v(q['close']))
        except Exception as e:print(s,type(e).__name__,str(e)[:60],flush=True)
        time.sleep(.35)
def load(s):
    """整理單一指數：去掉缺漏、重複與沒有盤中高低價的年份，並改正高低價沒有包住開收盤的日子。"""
    z=np.load(BOX/f"{s.replace('^','_')}.npz");x=pd.DataFrame({k:z[k] for k in 'dohlc'}).dropna().drop_duplicates('d',keep='last').sort_values('d');x=x[(x[list('ohlc')]>0).all(axis=1)&(x.d>='1985')];flat=(x.h==x.l);y=x.d.str[:4];bad=flat.groupby(y).mean();bad=bad.index[bad>.05];x=x[y>(max(bad) if len(bad) else '0')];x=x[~((x.h==x.l)&(x.c==x.c.shift()))];x['h']=x[list('ohlc')].max(axis=1);x['l']=x[list('ohlc')].min(axis=1);r=x.c/x.c.shift();return x[~((r>1.5)|(r<.6))].reset_index(drop=True)
class Many(Book):
    """所有指數排在同一個矩陣，每列用自己的交易日，往左靠齊，不足的右邊補上最後價格而且不能買賣。"""
    def __init__(s,X):
        S=len(X);s.size=np.array([len(x) for x in X]);n=int(s.size.max())+1
        def a(k,pad):
            m=np.full((S,n),pad,'float32')
            for r,x in enumerate(X):m[r,:len(x)]=x[k].to_numpy('float32')
            return m
        p=s.p=SimpleNamespace(o=a('o',np.nan),h=a('h',np.nan),l=a('l',np.nan),c=a('c',np.nan),S=S,n=n);live=np.isfinite(p.c);p.last=np.where(live,p.c,np.array([x.c.iloc[-1] for x in X],'float32')[:,None]).astype('float32');s.sell=s.ahead(live);pos=np.arange(n)[None];s.base=(pos>=250)&(pos+961<s.size[:,None]);s.use=s.base;s.L=np.where(live,p.l,np.inf).astype('float32').ravel();s.P=p.last.ravel();s.O=p.o.ravel()
def run6(pairs):
    X=[];N=[]
    for s in IDX:
        if not (BOX/f"{s.replace('^','_')}.npz").exists():continue
        x=load(s)
        if len(x)<1500:print(s,IDX[s],'資料不足',len(x));continue
        X.append(x);N.append(IDX[s])
    b=Many(X);n=b.p.n;S=len(X);F={};rng=np.random.default_rng(11);D=[x.d.to_numpy(str) for x in X];new=lambda:np.zeros((S,n),bool)
    for f in sorted(set(''.join(pairs))):
        E={k:new() for k in '甲乙丙丁戊'};low=np.full((S,n),np.nan,'float32');bear,flip=new(),new()
        for r,x in enumerate(X):
            q=SimpleNamespace(**{k:x[k].to_numpy('float32')[None] for k in 'ohlc'},dates=D[r],S=1,n=len(x));((u,z),(a,_)),end=both(q,f);any_=np.logical_or.reduce(list(u.values()))
            for k,m in (('甲',any_),('乙',any_&z['順勢']),('丙',any_&z['拉回']),('丁',(u['反轉']|u['兩K']|u['外包']|u['雙底'])&z['新低']),('戊',u['連二'])):E[k][r,end]=m[0]
            low[r,end]=frame(q,f)[2][0];bear[r,end]=np.logical_or.reduce(list(a.values()))[0];flip[r,end]=a['連二'][0]
        F[f]=E,low,(bear,b.ahead(bear)),(flip,b.ahead(flip))
    for c in pairs:
        ent,low,_,_=F[c[0]];_,_,bear,flip=F[c[1]];R=[];t0=time.time()
        for a in ent:
            for e in EXS:
                i,t,y,px,cap,cut=b.play(ent[a],e,bear,flip,low);j=rng.integers(250,b.size[i]-961);w=b.exits(i,j,e,bear,flip,cut);R.append(pd.DataFrame(dict(指數=[N[k] for k in i],組=['挑選' if N[k] in FIRST.values() else '驗證' for k in i],週期=c,進場=a,出場=e,進場日=[D[k][u+1] for k,u in zip(i,t)],出場日=[D[k][u] if u<n else '' for k,u in zip(i,y)],報酬=COST(px),報酬960=COST(cap),日=np.minimum(y,b.size[i]-1)-t,隨機=COST(w[1]))))
        pd.concat(R,ignore_index=True).to_pickle(cache/f'bar_index_{c}.pkl');print(c,S,'個指數',sum(map(len,R)),round(time.time()-t0),'秒',flush=True)
if __name__=='__main__':
    if not IXB:sys.exit(__doc__)
    table();t0=time.time()
    if IXB[0]=='fetch':fetch();print('檔案',len(list(BOX.glob('*.npz'))),'/',len(IDX),round(time.time()-t0),'秒')
    if IXB[0]=='run':run6(IXB[1:] or PAIR)
    if IXB[0]=='show':
        z=pd.concat([pd.read_pickle(f) for f in sorted(cache.glob('bar_index_*.pkl'))],ignore_index=True);K=['週期','進場','出場'];g=lambda q:pd.Series(dict(指數=q.指數.nunique(),筆數=len(q),勝率=(q.報酬>0).mean()*100,平均=q.報酬.mean()*100,中位=q.報酬.median()*100,賠均=q.報酬[q.報酬<=0].mean()*100,日均=q.日.mean(),日中位=q.日.median(),未出場=(q.出場日=='').mean()*100,勝率960=(q.報酬960>0).mean()*100,平均960=q.報酬960.mean()*100,隨機勝率=(q.隨機>0).mean()*100,隨機平均=q.隨機.mean()*100));a=z.groupby(['組',*K],sort=False).apply(g,include_groups=False).reset_index();a.to_csv(OUT/'bar_index.csv',index=False,encoding='utf-8-sig',float_format='%.2f');z[z.指數=='台灣加權'].to_csv(OUT/'bar_index_tw.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
        P=a.pivot(index=K,columns='組');w,m=P['勝率'],P['平均'];ok=(w['挑選']>=80)&(m['挑選']>=10)&(P['勝率960']['挑選']>=75);v=(w['驗證']>=80)&(m['驗證']>=10)&(P['勝率960']['驗證']>=75);r=(w-P['隨機勝率']>=3).all(axis=1);print('組合',len(P),'指數',z.groupby('組').指數.nunique().to_dict(),'挑選達標',int(ok.sum()),'兩組達標',int((ok&v).sum()),'而且都比隨機高 3 點',int((ok&v&r).sum()))
        f=lambda m_:pd.DataFrame({f'{l}{c}':P[c][l][m_] for l in ('挑選','驗證') for c in ('筆數','勝率','平均','隨機勝率','隨機平均','日均','日中位','未出場','勝率960')}).round(1)
        print('\n每種出場的平均');print(a.groupby(['組','出場'],sort=False)[['勝率','平均','隨機勝率','隨機平均','日均','日中位','未出場','勝率960']].mean().round(1).to_string());print('\nX1：任何空頭訊號就賣');print(f(P.index.get_level_values('出場')=='X1').to_string());print('\n兩組都達標，依兩組勝率較低者排序');x=f(ok&v);x['低']=x[['挑選勝率','驗證勝率']].min(axis=1);print(x.sort_values('低',ascending=False).head(14).drop(columns='低').to_string())
