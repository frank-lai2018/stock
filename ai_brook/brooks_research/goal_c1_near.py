"""C1 with other basket sizes and time limits, plus a stress test for missing failed companies."""
import sys
from goal_c1 import *
if __name__=='__main__':
    g8.ex=pull("select stock_id::int stock_id,action_date::text action_date,prev_close/ref_price f from corp_action where kind='div' and action_date between '2008-07-01' and '2010-01-04' and stock_id ~ '^[1-9][0-9]{3}$' and prev_close>0 and ref_price>0")
    rows=[]
    for k in map(int,sys.argv[1:]):
        for day,M,top,days in sources('confirm',k):
            for D in (360,480,600,720):
                m=days<=D;R=apply(tuple(x[:,m] for x in M),*K)[0][top];rows.append(dict(stocks=k,limit_days=D,entry=day,win=(R>0).mean()*100,mean=R.mean()*100))
    pd.DataFrame(rows).to_csv(OUT/f"c1_near_{'_'.join(sys.argv[1:])}.csv",index=False,encoding='utf-8-sig',float_format='%.4f')
