"""Highest win rate with at least +10% per trade: ten stocks bought every month end."""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
from itertools import combinations,product
from goal_paths import *
from goal_data import cache,OUT,dates
from goal_lib import RULES
PICK=10;SPLIT=[('dev','2000','2017'),('mid','2017','2020'),('late','2020','2030')]
def panel():
    """Factors for every month end, joined to the exit table."""
    f=cache/'goal_factors_monthly.pkl'
    if not f.exists():
        from goal_panel import part as fp
        ts=sorted(pd.read_pickle(cache/'goal_paths.pkl').t.unique());
        with ProcessPoolExecutor(3) as pool:x=pd.concat(pool.map(fp,[ts[k::3] for k in range(3)]),ignore_index=True)
        x.drop(columns=['r240','r360','r480']).to_pickle(f)
    p=pd.read_pickle(cache/'goal_paths.pkl').merge(pd.read_pickle(f),on=['i','t'],validate='one_to_one').sort_values(['t','i']).reset_index(drop=True)
    return p
def ranks(p):
    g=p.groupby('t');return {r:(p[k]*s).groupby(p.t).rank(pct=True).fillna(0).to_numpy('float32') for r,(k,s) in RULES.items()}
def picks(p,score_,k=PICK):
    o=np.lexsort((-score_,p.t));t=p.t.to_numpy()[o];pos=np.arange(len(o))-np.searchsorted(t,t);m=np.zeros(len(p),bool);m[o[pos<k]]=True;return m
def label(tp,sl,D):return f'漲{tp}%賣，'+(f'停損{sl}%' if sl else '不停損')+f'，最長{D}日'
if __name__=='__main__':
    p=panel();R=ranks(p);sets=[()]+[(r,) for r in RULES]+list(combinations(RULES,2));exits=list(product(TP,[0]+SL,DAYS))
    # Cross-check against the earlier day-by-day implementation on one month.
    from goal_hold import outcome2
    t=int(p.t.unique()[60]);q=p[p.t==t];a=score(q,50,0,720)[0];b=outcome2(q.i.to_numpy(),t,'+50',720)[0];assert np.allclose(a,b,atol=1e-6,equal_nan=True)
    M=np.stack([np.ones(len(p),bool) if not s else picks(p,sum(R[r] for r in s)) for s in sets]).astype('float32')
    O=np.stack([score(p,*e)[0] for e in exits]).astype('float32');G=np.isfinite(O);rows=[]
    date=p.date.to_numpy()
    for tag,a,b in SPLIT:
        w=(date>=a)&(date<b);m=M[:,w];g=G[:,w].astype('float32').T;o=np.nan_to_num(O[:,w]).T;cnt=m@g;win=m@((o>0)*g);tot=m@o;rows.append((cnt,100*win/np.maximum(cnt,1),100*tot/np.maximum(cnt,1)))
    z=pd.DataFrame([dict(rule='＋'.join(s) or '全部',tp=e[0],sl=e[1],days=e[2],**{f'{tag}_{k}':rows[j][n_][a,b] for j,(tag,_,_) in enumerate(SPLIT) for n_,k in enumerate(('n','win','mean'))}) for a,s in enumerate(sets) for b,e in enumerate(exits)])
    z.to_pickle(cache/'goal_highwin.pkl');z=z[z.rule!='全部']
    ok3=(z.dev_mean>=10)&(z.mid_mean>=10)&(z.late_mean>=10);z['low']=z[['dev_win','mid_win','late_win']].min(axis=1)
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',240);pd.set_option('display.max_columns',30)
    print('組合',len(z),'三段均值都≥10%:',int(ok3.sum()),'其中三段勝率都≥80%:',int((ok3&(z.low>=80)).sum()),'≥85%:',int((ok3&(z.low>=85)).sum()),'≥90%:',int((ok3&(z.low>=90)).sum()))
    d=z[(z.dev_mean>=10)&(z.dev_n>=300)].sort_values('dev_win',ascending=False);print('\n只看 2011–2016 挑出的前 12 組');print(d.head(12).drop(columns=['low']).round(1).to_string(index=False))
    h=d.head(200);print('前200組在後兩段：勝率平均',round(h.mid_win.mean(),1),round(h.late_win.mean(),1),'均值平均',round(h.mid_mean.mean(),1),round(h.late_mean.mean(),1),'均值仍≥10%的比例',round((h.mid_mean>=10).mean()*100),round((h.late_mean>=10).mean()*100))
    print('\n三段最低勝率最高的 12 組（事後看）');print(z[ok3].sort_values('low',ascending=False).head(12).round(1).to_string(index=False))
    print('\n停損的影響（三段均值都≥10%的組合中，最低勝率的最大值）');print(z[ok3].groupby('sl').low.max().round(1).to_string());print(z[ok3].groupby('tp').low.max().round(1).to_string())
