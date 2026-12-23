"""Month-end factor panel with forward returns, used for the normal-market scan."""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
from concurrent.futures import ProcessPoolExecutor

def part(ts):
    from goal_lib import factors,forward,drawdown,dates,n,np
    out=[]
    for t in ts:
        x=factors(t);i=x.i.to_numpy();x['t']=t;x['date']=dates[t];x['drawdown']=drawdown[t]
        for H in (240,360,480):x[f'r{H}']=forward(i,t,H) if t+H<n else np.nan
        out.append(x)
    import pandas as pd
    return pd.concat(out,ignore_index=True)
if __name__=='__main__':
    import pandas as pd
    from goal_data import dates,cache
    m=pd.Series(dates).str[:7];ends=[int(i) for i in m.index[m.ne(m.shift(-1))] if 250<=i<len(dates)-241]
    with ProcessPoolExecutor(3) as pool:p=pd.concat(pool.map(part,[ends[k::3] for k in range(3)]),ignore_index=True)
    p.sort_values(['t','i']).to_pickle(cache/'goal_panel.pkl')
    print('months',len(ends),'rows',len(p),dates[ends[0]],dates[ends[-1]])
