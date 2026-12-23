"""C1 with smaller profit targets: the win-rate and return trade-off over the eight crashes."""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
import goal_2008_path as g8
from goal_final import *
if __name__=='__main__':
    g8.ex=pull("select stock_id::int stock_id,action_date::text action_date,prev_close/ref_price f from corp_action where kind='div' and action_date between '2008-07-01' and '2010-01-04' and stock_id ~ '^[1-9][0-9]{3}$' and prev_close>0 and ref_price>0")
    rows=[]
    for day,M,top,days in sources('confirm'):
        for a in (.1,.15,.2,.25,.3,.4,.5,1.):
            for D in (240,480,720):
                m=days<=D;R,j=apply(tuple(x[:,m] for x in M),'limit',a)
                for pool,g in (('20檔',top),('全部',np.arange(len(R)))):
                    r=R[g];rows.append(dict(entry=day,pool=pool,tp=round(a*100),days=D,n=len(r),win=(r>0).mean()*100,mean=r.mean()*100,loss=r[r<=0].mean()*100 if (r<=0).any() else np.nan,worst=r.min()*100,held=days[m][j[g]].mean()))
    z=pd.DataFrame(rows);z.to_csv(OUT/'c1_targets.csv',index=False,encoding='utf-8-sig',float_format='%.4f');pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',220)
    for pool in ('20檔','全部'):
        g=z[(z.pool==pool)].groupby(['tp','days']).agg(勝率=('win','mean'),均值=('mean','mean'),最低勝率=('win','min'),最低均值=('mean','min'),虧損平均=('loss','mean'),最差=('worst','min'),平均天數=('held','mean')).round(1);print(pool);print(g.loc[(slice(None),[480,720]),:].to_string())
    print(z[(z.pool=='20檔')&(z.days==720)&z.tp.isin([20,30,50])].pivot(index='entry',columns='tp',values=['win','mean']).round(0).to_string())
