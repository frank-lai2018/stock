"""One million NTD from 2016: main strategy alone, crash baskets alone, and both together."""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
from goal_basket import *
import gi_grid as gg

def legs_main():
    """Published main strategy trades as (entry, exit, daily P&L steps per unit), on this calendar."""
    from gi_protect_paths import steps
    g=gg.replay(gg.signals(),80,12);shift=int(np.searchsorted(dates,gg.dates[0]))
    x=next(gg.select(a,2,10) for ph,po,a,_,_ in gg.split(g) if (ph,po)==('continuous','expanded'))
    return [(b+shift,s,.04) for b,s in zip(x.entry,steps(x))]
def legs_basket(S,rules,H,weight,k=20):
    out=[]
    for t in S:
        for m in legs(chosen(factors(t),rules,k),t,H):out.append((t+1,np.diff(np.nan_to_num(m,nan=0),prepend=0.),weight/k))
    return out
def legs_pool(S,H,weight):
    # Every eligible stock in equal amounts, so no filter can flatter the result.
    out=[]
    for t in S:
        m=path(np.flatnonzero(ok[:,t]),t,H);out.append((t+1,np.diff(m,prepend=0.),weight))
    return out
def legs_index(S,H,weight):return [(t+1,np.diff(COST(index[t+1:min(t+H,n-1)+1]/index[t+1])+.002,prepend=0.),weight) for t in S]   # bought at the next close, ETF tax is 0.2 points lower
def account(legs,start):
    flow=np.zeros(n);gain=0.;seen=start;hold=np.zeros(n)
    for b,s,w in sorted(legs,key=lambda q:q[0]):
        gain+=flow[seen:b].sum();seen=b;flow[b:b+len(s)]+=w*(1+gain)*s;hold[b:b+len(s)]+=w
    nav=1+np.cumsum(flow[start:]);return nav,hold[start:]
if __name__=='__main__':
    start=int(np.searchsorted(dates,'2016-01-04'));yrs=(pd.Timestamp(dates[-1])-pd.Timestamp(dates[start])).days/365.25
    S=[t for t in triggers(.25) if t>=start];C=[u for u in (next((u for u in range(t,n-1) if index[u]>ma60[u]),None) for t in S) if u]
    main=legs_main();r=CASES['大型低淨值比'];rows=[]
    def add(name,legs):
        nav,h=account(legs,start);rows.append(dict(方案=name,期末=round(nav[-1]*1e6),年化=(nav[-1]**(1/yrs)-1)*100,最大回撤=(nav/np.maximum.accumulate(nav)-1).min()*100,最高投入=h.max()*100))
    add('只用主策略',main)
    for w in (.3,.5,.6):add(f'主策略＋觸發就買20檔（{w:.0%}資金）',main+legs_basket(S,r,360,w))
    add('主策略＋站上60日線買20檔（60%）',main+legs_basket(C,r,360,.6))
    add('主策略＋觸發就買指數（60%）',main+legs_index(S,360,.6))
    add('主策略＋站上60日線買指數（60%）',main+legs_index(C,360,.6))
    add('主策略＋觸發就買全部合格股（60%）',main+legs_pool(S,360,.6));add('主策略＋站上60日線買全部合格股（60%）',main+legs_pool(C,360,.6))
    add('只有大跌才買20檔（100%）',legs_basket(S,r,360,1.));add('只有大跌才買指數（100%）',legs_index(S,360,1.))
    add('一直持有指數',[(start,np.diff(index[start:]/index[start]-1,prepend=0.),1.)])
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',200)
    print([dates[t] for t in S],[dates[u] for u in C]);z=pd.DataFrame(rows);print(z.round(2).to_string(index=False));z.to_csv(OUT/'account.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    t=S[-1];i=chosen(factors(t),r);f=forward(i,t,999);print('2026-11-20 觸發，隔日買進至',dates[-1],'帳面：勝率',round(np.nanmean(f>0)*100),'均值',round(np.nanmean(f)*100,1),'指數',round((index[-1]/index[t]-1)*100,1))
