"""H1: calm stocks bought every month end. Losses, yearly stability and a version with limited slots."""
from goal_highwin import *
from goal_data import members,codes
CAND={'接近高點＋低波動':('離高點跌幅小','波動低'),'成交額大＋低波動':('成交額大','波動低')}
def describe(r,d,w):
    g=np.isfinite(r);r,d,w=r[g],d[g],w[g];l=r[r<=0]
    return dict(n=len(r),勝率=(r>0).mean()*100,均值=r.mean()*100,虧損平均=l.mean()*100 if len(l) else 0,最差=r.min()*100,未達標=(w<1).mean()*100,天數=d.mean(),天數中位=np.median(d))
def slots(p,s,tp,D,N,start='2011',per=99):
    """Refill empty slots at each month end with the best stocks not already held. Exits free slots for the next month end."""
    r,d,w=score(p,tp,0,D);a=p.assign(r=r,d=d,s=s)[(p.date>=start)];held={};out=[]
    for t,g in a.groupby('t',sort=True):
        held={i:e for i,e in held.items() if e>t};room=min(N-len(held),per)
        if room<=0:continue
        for q in g[~g.i.isin(held)].nlargest(room,'s').itertuples():
            held[q.i]=t+(q.d if np.isfinite(q.r) else 10**6);out.append((q.t,q.i,q.r,q.d,q.date))
    return pd.DataFrame(out,columns=['t','i','r','d','date'])
if __name__=='__main__':
    p=panel();R=ranks(p);pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',220);pd.set_option('display.max_columns',40);date=p.date
    for nm,s in CAND.items():
        S=sum(R[x] for x in s);print('\n==',nm);rows=[]
        for k in (5,10,20):
            m=picks(p,S,k)
            for tp in (20,25,30,40,50):
                r,d,w=score(p,tp,0,720);rows.append(dict(檔數=k,停利=tp,**describe(r[m],d[m],w[m]),**{f'{tag}勝':(r[m&(date>=a)&(date<b)&np.isfinite(r)]>0).mean()*100 for tag,a,b in SPLIT}))
        print(pd.DataFrame(rows).round(1).to_string(index=False))
        m=picks(p,S,10);r,d,w=score(p,25,0,720);y=pd.DataFrame(dict(y=date[m].str[:4],r=r[m],d=d[m])).dropna().groupby('y').agg(n=('r','size'),勝率=('r',lambda v:(v>0).mean()*100),均值=('r',lambda v:v.mean()*100),天數=('d','mean'));print('每年進場（10檔，漲25%賣）');print(y.round(0).T.to_string())
        for D in (240,360,480,720):r,d,w=score(p,25,0,D);print(f'最長{D}日',{k:round(v,1) for k,v in describe(r[m],d[m],w[m]).items()})
        for N in (10,20):
            for tp in (20,30):
                x=slots(p,S,tp,720,N);v=x.dropna();print(f'{N}個名額 漲{tp}%賣：完成 {len(v)} 筆，勝率 {(v.r>0).mean()*100:.1f}%，均值 {v.r.mean()*100:+.1f}%，平均 {v.d.mean():.0f} 日，每年約 {len(v)/((v.t.max()-v.t.min())/245):.0f} 筆')
        last=p.t.max();q=p[(p.t==last)].assign(s=S[p.t==last]).nlargest(10,'s');print('最近一次名單',dates[last],[members.set_index('stock_id').name.get(codes[i],codes[i]) for i in q.i])
