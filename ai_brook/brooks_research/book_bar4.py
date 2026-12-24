"""第七十九階段：短期方案，限定最多抱幾天。規則見 goal80/protocol.md 的亥之七十九。

用法：python book_bar4.py run 樣本 甲｜己｜籃 … | show　甲為全部合格股票，己為 S1 名單，籃為 S1 整籃
"""
import sys
CAP=sys.argv[1:];sys.argv=['x.py','_']
from book_bar2 import *
OUT=Path(__file__).resolve().parent/'goal80'
DAYS=(20,40,60,120,240);GOAL=(.03,.05,.08,.10);KIND={'直接':'漲到就賣','等訊號':'漲到後，等日線空頭訊號才賣'}
def capped(s,i,t,wait,x,N,bear):
    """最多抱 N 日。收盤淨賺達到 x（wait 時還要當天有空頭訊號）就隔天開盤賣，到期也賣。回傳出場日與倍數。"""
    n=s.p.n;e=t+1;p0=s.O[i*n+e];q=(i*n+e)[:,None]+np.arange(N);hit=s.P[q]>=(p0*gross(x))[:,None]
    if wait:hit&=bear[q]
    d=np.where(hit.any(1),hit.argmax(1)+1,N);y=s.sell[i,np.minimum(e+d,n-1)];z=np.minimum(y,n-1);return y,np.where(y<n,s.O[i*n+z],s.P[i*n+n-1])/p0
def trades(s,ent,wait,x,N,bear):
    n=s.p.n;nxt=s.ahead(ent);i=np.arange(s.p.S);pos=np.zeros(s.p.S,int);R=[]
    while len(i):
        t=nxt[i,pos];g=t<n;i,t=i[g],t[g].astype(int)
        if not len(i):break
        y,px=capped(s,i,t,wait,x,N,bear);R.append((i,t,y,px));g=y<n;i,pos=i[g],y[g]
    return [np.concatenate(v) for v in zip(*R)]
def run4(nm,pools):
    s=Book(nm);p=s.p;n=p.n;((b,_),(a,_)),_=both(p,'D');bull,bear=np.logical_or.reduce(list(b.values())),np.logical_or.reduce(list(a.values())).ravel();rng=np.random.default_rng(11)
    for k in pools:
        t0=time.time();R=[]
        if k!='籃':
            ent=bull&s.use if k=='甲' else bull&s.use&s.list
            for wait in (0,1):
                for x in GOAL:
                    for N in DAYS:
                        i,t,y,px=trades(s,ent,wait,x,N,bear);r=COST(px);d=np.minimum(y,n-1)-t;j=s.rand(t,rng);u=COST(capped(s,j,t,wait,x,N,bear)[1]);g=s.allow[t]
                        for gate,q in ((0,np.ones(len(t),bool)),(1,g)):
                            if q.any():w=r[q];R.append(dict(樣本=nm,對象=k,出場=list(KIND)[wait],目標=x,最多=N,大盤=gate,筆數=len(w),勝率=(w>0).mean()*100,平均=w.mean()*100,賠均=w[w<=0].mean()*100 if (w<=0).any() else np.nan,最差=w.min()*100,日均=d[q].mean(),隨機勝率=(u[q]>0).mean()*100,隨機平均=u[q].mean()*100))
        else:
            z=pd.read_pickle(cache/f'bar_state_{S20.index(nm)}.pkl');mo=np.array([d[:7] for d in p.dates]);me={mo[t]:t for t in range(n)};Q={}
            for m,v in z['S1'].items():
                t=me[m]
                if t+961>=n or not p.use[t]:continue
                i=v[p.can[v,t+1]&p.ok[v,t]];o,c=(np.asarray(a,float).mean(0) for a in p.paths(i,np.full(len(i),t),242)[2:]);Q[t]=(COST(c),o)
            for x in (*GOAL,.15):
                for N in DAYS:
                    r,d,g=[],[],[]
                    for t,(c,o) in Q.items():h=np.flatnonzero(c[:N]>=x);k_=h[0]+1 if len(h) else N;r.append(COST(o[k_]));d.append(k_);g.append(s.allow[t])
                    r,d,g=np.array(r),np.array(d),np.array(g,bool)
                    for gate,q in ((0,np.ones(len(r),bool)),(1,g)):
                        if q.any():w=r[q];R.append(dict(樣本=nm,對象=k,出場='直接',目標=x,最多=N,大盤=gate,筆數=len(w),勝率=(w>0).mean()*100,平均=w.mean()*100,賠均=w[w<=0].mean()*100 if (w<=0).any() else np.nan,最差=w.min()*100,日均=d[q].mean()))
        pd.DataFrame(R).to_pickle(cache/f"bar_short_{S20.index(nm)}_{'ABC'['甲己籃'.index(k)]}.pkl");print(nm,k,len(R),round(time.time()-t0),'秒',flush=True)
if __name__=='__main__':
    if not CAP:sys.exit(__doc__)
    table()
    if CAP[0]=='run':run4(CAP[1],CAP[2:] or ['甲','己','籃'])
    if CAP[0]=='show':
        z=pd.concat([pd.read_pickle(f) for f in sorted(cache.glob('bar_short_*.pkl'))],ignore_index=True);n=z.groupby(['對象','樣本']).size().unstack(0);assert len(n)==20 and (n.max()==n.min()).all(),n
        z.to_csv(OUT/'bar_short_each.csv',index=False,encoding='utf-8-sig',float_format='%.2f');K=['對象','出場','目標','最多','大盤'];C=['勝率','平均','賠均','日均','隨機勝率','隨機平均'];R=[]
        for lab,S in (('挑選',OLD),('台股',['台股90','台股old','台股new']),('驗證一',VAL[:7]),('驗證二',VAL[7:])):q=z[z.樣本.isin(S)&(z.筆數>=20)].groupby(K,sort=False);t=q[C].mean();t['筆數']=q.筆數.sum();t['組']=lab;R.append(t.reset_index())
        a=pd.concat(R,ignore_index=True);a.to_csv(OUT/'bar_short.csv',index=False,encoding='utf-8-sig',float_format='%.2f');P=a.pivot(index=K,columns='組');w,m=P['勝率'],P['平均'];ok=(w['挑選']>=80)&(m['挑選']>=5)&(w['台股']>=80)&(m['台股']>=5)&(P.index.get_level_values('最多')<=120);print('組合',len(P),'挑選通過',int(ok.sum()),'驗證也通過',int((ok&(w['驗證一']>=80)&(m['驗證一']>=5)&(w['驗證二']>=80)&(m['驗證二']>=5)).sum()))
        G=['挑選','台股','驗證一','驗證二'];f=pd.DataFrame({g:[f'{x:.1f}/{y:+.1f}' for x,y in zip(w[g],m[g])] for g in G},index=P.index);f['挑選隨機']=[f'{x:.1f}/{y:+.1f}' for x,y in zip(P['隨機勝率']['挑選'],P['隨機平均']['挑選'])];f['日均']=P['日均']['挑選'].round(0);f['賠均']=P['賠均']['挑選'].round(1);f['挑選筆數']=P['筆數']['挑選']
        q=P.index.get_level_values('最多')<=120;print('\n120 日以內，勝率至少 80% 時每筆最多賺多少');print(f[q&(w['挑選']>=80)].loc[m['挑選'][q&(w['挑選']>=80)].sort_values(ascending=False).index[:8]].to_string());print('\n120 日以內，每筆至少 +5% 時勝率最高多少');v=q&(m['挑選']>=5);print(f[v].loc[w['挑選'][v].sort_values(ascending=False).index[:8]].to_string() if v.any() else '沒有任何組合達到 +5%，平均最高的是');print(f[q].loc[m['挑選'][q].sort_values(ascending=False).index[:8]].to_string())
        for k in ('甲','己','籃'):
            for gate in (0,1):x=f.reset_index();x=x[(x.對象==k)&(x.大盤==gate)&(x.出場=='直接')];print('\n',k,'大盤條件' if gate else '不看大盤','漲到就賣，挑選樣本 勝率／每筆');print(x.pivot(index='目標',columns='最多',values='挑選').to_string())
