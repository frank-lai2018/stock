"""Twenty-stock baskets bought after a crash: outcome, pain on the way, luck of the draw and entry timing."""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
from goal_crash import *

ma60=pd.Series(index).rolling(60).mean().to_numpy()
def score(x,rules):return sum(pct(x[RULES[r][0]]*RULES[r][1]).fillna(0) for r in rules)
def chosen(x,rules,k=20):return x.i.to_numpy()[np.argsort(-score(x,rules).to_numpy(),kind='stable')[:k]]
def path(i,t,H):
    """Equal-weight basket value from the entry open, marked at each close, after costs."""
    return np.nanmean(legs(i,t,H),axis=0)
def legs(i,t,H):
    """One row per filled stock. Money waiting for a fill earns nothing."""
    e,u=fill(i,t);k=np.flatnonzero(u>0);days=np.arange(t+1,min(t+H,n-1)+1)
    m=COST(close[np.asarray(i)[k]][:,days]/e[k][:,None])
    return np.where(days[None]>=u[k][:,None],m,0.)
CASES={'大型低淨值比':('成交額大','股價淨值比低'),'低波動低淨值比':('波動低','股價淨值比低'),'低淨值比':('股價淨值比低',)}
if __name__=='__main__':
    E=[t for t in triggers(.25) if t+360<n];C=[next(u for u in range(t,n) if index[u]>ma60[u]) for t in E]
    pd.set_option('display.width',250);pd.set_option('display.max_columns',40);pd.set_option('display.unicode.east_asian_width',True)
    rng=np.random.default_rng(12);rows=[]
    for mode,S in [('觸發就買',E),('站上60日線',C),('觸發後22日',[t+22 for t in E])]:
        X={t:factors(t) for t in S}
        for H in (360,480):
            for nm,r in CASES.items():
                win=[];avg=[];low=[];bad=[]
                for t in S:
                    i=chosen(X[t],r);f=forward(i,t,H);f=f[np.isfinite(f)];q=path(i,t,H)
                    win.append((f>0).mean()*100);avg.append(f.mean()*100);low.append(q.min()*100);bad.append(f.min()*100)
                rows.append(dict(進場=mode,H=H,選股=nm,勝率=' / '.join(f'{v:.0f}' for v in win),均值=' / '.join(f'{v:+.0f}' for v in avg),平均勝率=np.mean(win),平均均值=np.mean(avg),籃子最深帳面=min(low),單檔最差=min(bad)))
            w=[];a=[]
            for _ in range(1000):
                p=[forward(rng.choice(X[t].i.to_numpy(),20,replace=False),t,H) for t in S]
                w.append(np.mean([np.nanmean(v>0) for v in p])*100);a.append(np.mean([np.nanmean(v) for v in p])*100)
            w,a=np.array(w),np.array(a)
            rows.append(dict(進場=mode,H=H,選股='隨機20檔中位數',勝率=f'95%範圍 {np.percentile(w,2.5):.0f}~{np.percentile(w,97.5):.0f}',均值=f'{np.percentile(a,2.5):+.0f}~{np.percentile(a,97.5):+.0f}',平均勝率=np.median(w),平均均值=np.median(a)))
    print('觸發',[dates[t] for t in E]);print('確認',[dates[t] for t in C]);print(pd.DataFrame(rows).round(1).to_string(index=False))
