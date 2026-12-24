"""第五階段：至少兩個理由才買。在 H2 選股上加入書中的穩定趨勢特徵。

用法：python book_reasons.py picks | account new | account old
"""
import sys,time
from book_account import *
from book_strength import monthly
WHY=['最大回檔小','六成收紅','穩定上升'];WAYS=['原本','甲 至少兩個理由','乙 理由多者優先','丙 三個理由都有']
def order(p,k=80):
    """每月底四種選股法的排序名單。{選法: {月底位置: 股票}}，只用當天已知的資料。"""
    f=cache/f'book_reasons_{p.tag}.pkl'
    if not f.exists():monthly(p)[['i','t','calm','dd',*WHY]].to_pickle(f)
    B=pd.read_pickle(f);B['n']=B[WHY].sum(axis=1);out={w:{} for w in WAYS}
    for t,x in B.groupby('t'):
        x=x.sort_values('calm',ascending=False,kind='stable');top=x[x.calm.rank(pct=True)>.9];rows=(x,x[x.n>=2],top.sort_values(['n','calm'],ascending=False,kind='stable'),x[x.n==3])
        for w,v in zip(WAYS,rows):out[w][int(t)]=v.i.to_numpy()[:k]
    return out
PLAN={'緊停損':RULE,'寬停損':WIDE,'H2出場':dict(R=.15,K=1,S=0,goal='遞減30→10',L=960)}
if __name__=='__main__':
    table();t0=time.time()
    if sys.argv[1]=='picks':
        rows=[]
        for tag,lo,hi in (('old','2001','2011'),('new','2011','2099')):
            p=Panel(tag)
            for w,d in order(p).items():
                i=np.concatenate([v[:10] for v in d.values()]);t=np.repeat(list(d),[len(v[:10]) for v in d.values()]);date=p.dates[t];g=(date>=lo)&(date<hi)
                for nm,k in PLAN.items():q=g&p.entry(i,t,k['L']);rows.append(apply(p,i[q],t[q],**k).assign(選法=w,出場=nm,date=date[q],i=i[q]))
        z=pd.concat(rows,ignore_index=True);z['era']=np.where(z.date>='2023','2023–24',era(z.date.to_numpy(str)));z.to_pickle(cache/'book_reasons_result.pkl');E=[*ERAS,'2023–24']
        for nm in PLAN:
            x=z[z.出場==nm];g=x.groupby(['選法','era']).r;a=g.agg(lambda v:(v>0).mean()*100).unstack()[[e for e in E if e in set(x.era)]];b=(g.mean()*100).unstack()[a.columns];q=pd.DataFrame({w:brief(x[x.選法==w]) for w in WAYS}).T[['筆數','勝率','每筆平均','虧損平均','最差','天數','資金加權']]
            print(f'\n【{nm}】勝率／每筆平均');print(pd.DataFrame({e:[f'{u:.1f}/{v:+.1f}' for u,v in zip(a[e],b[e])] for e in a.columns},index=a.index).reindex(WAYS).join(q.round(1)).to_string())
        x=z[z.出場=='緊停損'];y=x.assign(y=x.date.str[:4]).groupby(['y','選法']).r.agg(lambda v:(v>0).mean()*100).unstack()[WAYS];print('\n緊停損逐年勝率');print(y.round(0).T.to_string());print(round(time.time()-t0),'秒')
    if sys.argv[1]=='account':
        tag=sys.argv[2];p=Panel(tag);lo,hi=('2010-12','2099') if tag=='new' else ('2000-12','2011');rows=[];O=order(p)
        for w in WAYS[:3]:
            rank={t:v for t,v in O[w].items() if lo<=p.dates[t]<hi and len(v)}
            for nm,k in PLAN.items():rows.append(dict(選法=w,出場=nm,**line(*simulate(p,rank,min(rank),p.n-1,k['R'],k['K'],k['S'],GOALS[k['goal']],k['L']),p.dates)))
        t=pd.DataFrame(rows);print(tag,round(time.time()-t0),'秒');print(t.round(1).to_string(index=False));t.to_csv(OUT/f'reasons_account_{tag}.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
