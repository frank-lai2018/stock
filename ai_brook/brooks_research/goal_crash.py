"""Buy after a 25% index drawdown and hold: filters, leave-one-event-out and timing checks."""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
from goal_lib import *
from itertools import combinations

def pct(v,ascending=True):return v.rank(pct=True,ascending=ascending)
def pick(x,rules,share=.2):
    """Average percentile rank of the chosen conditions, best share first. Missing data scores zero."""
    s=sum(pct(x[RULES[r][0]]*RULES[r][1]).fillna(0) for r in rules)
    return s>=s.quantile(1-share)
def outcome(x,t,H,mask=None):
    f=forward(x.i.to_numpy() if mask is None else x.i.to_numpy()[mask.to_numpy()],t,H);f=f[np.isfinite(f)]
    return (f>0).mean()*100,f.mean()*100,len(f)

if __name__=='__main__':
    E=[t for t in triggers(.25) if t+360<n];X={t:factors(t) for t in E}
    # 2011 has no balance sheet data, so quality filters needing it are left out of the leave-one-out search.
    names=[r for r in RULES if all(X[t][RULES[r][0]].notna().mean()>.6 for t in E)]
    sets=[(r,) for r in names]+list(combinations(names,2))
    rows=[]
    for H in (360,480):
        table={s:[outcome(X[t],t,H,pick(X[t],s))[:2] for t in E] for s in sets}
        base=[outcome(X[t],t,H) for t in E]
        for k,t in enumerate(E):
            rest=[j for j in range(len(E)) if j!=k]
            score={s:(np.mean([v[j][0] for j in rest]),np.mean([v[j][1] for j in rest])) for s,v in table.items()}
            best=max((s for s in score if score[s][1]>=50),key=lambda s:score[s])
            rows.append(dict(持有=H,拿掉=dates[t],滿期=t+H<n,其他事件選出='＋'.join(best),其他勝率=score[best][0],該次勝率=table[best][k][0],該次均值=table[best][k][1],全體勝率=base[k][0],全體均值=base[k][1]))
        full=sorted(table,key=lambda s:-np.mean([a for a,_ in table[s]]))
        print(f'\n持有 {H} 日，平均勝率最高的條件（共 {len(sets)} 種）')
        for s in full[:12]:print('  ','＋'.join(s),'勝率',[round(a) for a,_ in table[s]],'平均',round(np.mean([a for a,_ in table[s]]),1),'均值',[round(b) for _,b in table[s]],'平均',round(np.mean([b for _,b in table[s]]),1))
        print('   全體','勝率',[round(b[0]) for b in base],round(np.mean([b[0] for b in base]),1),'均值',[round(b[1]) for b in base],round(np.mean([b[1] for b in base]),1))
    z=pd.DataFrame(rows);pd.set_option('display.width',240);pd.set_option('display.unicode.east_asian_width',True)
    print('\n留一事件法');print(z.round(1).to_string(index=False))
    print(z.groupby('持有')[['該次勝率','該次均值','全體勝率','全體均值']].mean().round(1).to_string())
