"""第九十四階段：加權指數週 K 轉空時買電子籃，是不是真的比較好。規則見 goal80/protocol.md 的亥之九十四。

用法：python tw_dip.py run 台股90|台股old|台股new|上櫃 | show　show 另外需要 tw_filter.py run 的結果
"""
import sys
DIP=sys.argv[1:];sys.argv=['x.py','_']
from tw_filter import *
OUT=Path(__file__).resolve().parent/'goal80';SIMPLE={'低於四週前':'a','低於 20 週均線':'b','比半年高點低 5% 以上':'c'}
def weekly():
    """加權指數每根收完的週 K：最後一個交易日、收盤、方向、有沒有翻轉，以及三種不看 K 棒的狀態。"""
    from book_bar6 import load
    x=load('^TWII');d=x.d.to_numpy(str);q=SimpleNamespace(**{k:x[k].to_numpy('float32')[None] for k in 'ohlc'},dates=d,S=1,n=len(x));C=frame(q,'W')[3][0];end=frame(q,'W')[4];st=index_state();w=pd.DataFrame(dict(日=d[end],收=C.astype(float)))
    for k in ('週任何','週強'):v=st[k].to_numpy()[end];w[k]=v;p=np.r_[0,v[:-1]];w[k+'翻']=np.where((v!=p)&(p!=0),v,0)
    s=w.收;w['a']=s<s.shift(4);w['b']=s<s.ewm(span=20,adjust=False,min_periods=20).mean();w['c']=s<=s.rolling(26).max()*.95;w['夠長']=s.rolling(26).max().notna()&s.shift(4).notna();i=np.searchsorted(d,w.日);w['後120日']=[x.c.iloc[k+121]/x.o.iloc[k+1]-1 if k+121<len(x) else np.nan for k in i];return w.iloc[:-1]   # 最後一週可能還沒走完
def run17(nm):
    q=slim(nm);n=q.n;z=pd.read_pickle(cache/('bar_state_0.pkl' if nm=='上櫃' else f'bar_state_{S20.index(nm)}.pkl'));good=set(z['good']);mo=np.array([d[:7] for d in q.dates]);end=np.flatnonzero(np.r_[mo[1:]!=mo[:-1],True])[:-1];f=[np.where(np.isfinite(q.o)&np.isfinite(q.c),q.o,q.last),q.last];w=weekly();H=[];A=[];L={}
    for _,r in w.iterrows():
        s=int(np.searchsorted(q.dates,r.日,side='right'))-1
        if s<250 or q.dates[s]!=r.日 or not q.use[s] or s+241>=n:continue
        t=int(end[np.searchsorted(end,s,side='right')-1]) if s>=end[0] else -1
        if t<250 or not q.use[t]:continue
        if t not in L:i=np.flatnonzero(q.ok[:,t]&q.can[:,t+1]);L[t]=order(q,i,t)[:20 if len(i)>=40 else 10] if len(i)>=20 else None
        if L[t] is None:continue
        i=L[t][q.can[L[t],s+1]]
        if len(i)<5:continue
        p=path(q,f,i,s);o=np.full((2,N),np.nan,'float32')
        for a,x in enumerate(p):o[a,:x.shape[1]]=x.mean(0)
        A.append(o);H.append(dict(樣本=nm,週=r.日,月份=mo[t],允許=mo[t] in good,資料=p[0].shape[1],**{k:r[k] for k in ('週任何','週強','週任何翻','週強翻','a','b','c','夠長','後120日')}))
    pd.to_pickle(dict(h=pd.DataFrame(H),A=np.array(A)),cache/f'tw_dip_{SAM.index(nm)}.pkl');return len(H)
def boot(v,g,B=2000,L=26):
    """方向空減方向多的平均差距，連續 26 週為一塊重抽。v 依時間排好。"""
    rng=np.random.default_rng(94);n=len(v);o=[]
    for _ in range(B):
        i=((rng.integers(0,n,int(np.ceil(n/L)))[:,None]+np.arange(L))%n).ravel()[:n];a,b=v[i][g[i]==-1],v[i][g[i]==1]
        if len(a) and len(b):o.append(a.mean()-b.mean())
    return np.percentile(o,[5,95])*100
if __name__=='__main__':
    if not DIP:sys.exit(__doc__)
    table();t0=time.time()
    if DIP[0]=='run':
        for nm in DIP[1:]:print(nm,run17(nm),round(time.time()-t0),'秒',flush=True)
    if DIP[0]=='show':
        Z=[pd.read_pickle(cache/f'tw_dip_{k}.pkl') for k in range(4)];h=pd.concat([z['h'] for z in Z],ignore_index=True);A=np.concatenate([z['A'] for z in Z]);s=Deck3();D=Deck3.__new__(Deck3);D.h=h;D.O,D.B=A[:,0],A[:,1];D.size=h.資料.to_numpy();D.F={};i=np.arange(len(h))
        for k,f in OFFS.items():h[k],h[k+'日']=D.go(i,f)
        h['組']=np.where(h.樣本=='上櫃','上櫃','原本');h['段']=h.月份.map(ERAS4);h=h[h.允許&(h.週強!=0)].sort_values(['組','週']).reset_index(drop=True);f=lambda v:f'{(v>0).mean()*100:.1f}/{v.mean()*100:+.1f}（{len(v)}）';E=list(OFFS);R=[]
        print('大盤允許的星期',h.groupby('組').size().to_dict(),h.週.min(),h.週.max());print('\n一、翻轉的隔天買')
        for k in ('週強','週任何'):
            for g in ('原本','上櫃'):
                x=h[h.組==g];o=dict(訊號=k,樣本=g)
                for e in E:
                    a,b,c=x[x[k+'翻']==-1][e],x[x[k+'翻']==1][e],x[e];o.update({e+' 翻空買':f(a),e+' 翻多買':f(b),e+' 每週都買':f(c),e+'勝差':((a>0).mean()-(b>0).mean())*100,e+'差':(a.mean()-b.mean())*100})
                R.append(o)
        r=pd.DataFrame(R);r.to_csv(OUT/'tw_dip_flip.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(r.round(1).T.to_string(header=False));one=all(x['S1電短勝差']>=5 and x['S1電短差']>=1.5 and x['抱滿120日差']>=3 for x in R[:2])
        print('\n二、每週都買，依方向分組');R=[]
        for k in ('週強','週任何'):
            for g in ('原本','上櫃'):
                x=h[h.組==g];x=x[x[k]!=0]
                for e in E:
                    o=dict(方向看=k,樣本=g,出場=e,方向空=f(x[x[k]==-1][e]),方向多=f(x[x[k]==1][e]),差=(x[x[k]==-1][e].mean()-x[x[k]==1][e].mean())*100);o['下界'],o['上界']=boot(x[e].to_numpy(),x[k].to_numpy())
                    if g=='原本':
                        for t in E4_:y=x[x.段==t];o[t]=(y[y[k]==-1][e].mean()-y[y[k]==1][e].mean())*100
                    R.append(o)
        q=pd.DataFrame(R);q.to_csv(OUT/'tw_dip_week.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(q.round(1).to_string(index=False));b=q[(q.方向看=='週強')&(q.出場=='S1電短')].set_index('樣本');two=bool((b.loc['原本',E4_].dropna().astype(float)>0).all() and b.差['上櫃']>0 and b.下界['原本']>0)
        print('\n三、不看 K 棒的簡單狀態，以及同樣狀態下 K 棒方向還差多少');R=[]
        for lab,c in SIMPLE.items():
            for g in ('原本','上櫃'):
                x=h[(h.組==g)&h.夠長]
                for e in E:
                    a,b_=x[x[c]][e],x[~x[c].astype(bool)][e];w=[]
                    for v in (True,False):y=x[x[c]==v];w.append((y[y.週強==-1][e].mean()-y[y.週強==1][e].mean())*100)
                    o=dict(狀態=lab,樣本=g,出場=e,符合=f(a),不符合=f(b_),差=(a.mean()-b_.mean())*100,符合時K棒差=w[0],不符合時K棒差=w[1],K棒差平均=np.mean(w));y=np.where(x[c].astype(bool),-1,1);o['下界'],o['上界']=boot(x[e].to_numpy(),y);R.append(o)
        v=pd.DataFrame(R);v.to_csv(OUT/'tw_dip_simple.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(v.round(1).to_string(index=False));three=bool((v[v.出場=='S1電短'].K棒差平均>=1).all())
        print('\n四、帳戶，月底買、S1電短 的賣法');h2=s.h;R=[]
        for lab,k in (('S1電短',None),('加上週 K 強訊號方向不為多','週強'),('加上週 K 任何訊號方向不為多','週任何')):
            o=dict(做法=lab);B=[]
            for nm in SAM:
                j=s.pick('S1前20',nm);j=j if k is None else j[(h2[k].iloc[j]!=1).to_numpy()];r_,d=s.go(j,OFFS['S1電短']);a=s.account(j,r_,d);B.append(a);o[nm]=f'{a[0]:.1f}/{a[1]:.1f}';o[nm+'籃']=f(r_)
            o['三段年化'],o['三段回撤']=np.mean(B[:3],0);o['上櫃年化'],o['上櫃回撤']=B[3];R.append(o)
        a=pd.DataFrame(R);a.to_csv(OUT/'tw_dip_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(a.round(1).T.to_string(header=False));x,y=a.iloc[0],a.iloc[1];four=bool(y.三段年化>=x.三段年化 and y.上櫃年化>=x.上櫃年化 and y.三段回撤>=x.三段回撤+3 and y.上櫃回撤>=x.上櫃回撤+3)
        u=h[h.組=='原本'].drop_duplicates('週');print('\n加權指數本身，大盤允許的星期，之後 120 日');[print(k,'方向空',f(u[u[k]==-1].後120日.dropna()),'方向多',f(u[u[k]==1].後120日.dropna())) for k in ('週強','週任何')];print('\n標準一',one,'標準二',two,'標準三（K 棒有用）',three,'標準四',four,'｜列為進場條件',one and two and four,round(time.time()-t0),'秒')
