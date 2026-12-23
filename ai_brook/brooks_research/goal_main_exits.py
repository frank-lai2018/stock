"""The published main-strategy entries with exits aimed at a high win rate, under the same slot limits."""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
from goal_paths import *
from goal_data import OUT
import gi_grid as gg
from gi_protect_paths import quick
from goal_lib import dates,codes as lc,n
if __name__=='__main__':
    s=gg.signals();s=s[s.expanded].copy();shift=int(np.searchsorted(dates,gg.dates[0]));s['lt']=s.t+shift;s['li']=np.searchsorted(lc,s.stock_id.astype(int))
    p=pd.concat([table(g.li.to_numpy(),t) for t,g in s.groupby('lt')],ignore_index=True);x=s.merge(p.rename(columns={'i':'li','t':'lt'}),on=['li','lt'],how='inner').sort_values(['t','amount','i'],ascending=[True,False,True]).reset_index(drop=True)
    rank=list(range(len(x)));L=(x.i.tolist(),x.t.tolist());rows=[];date=dates[x['lt'].to_numpy()]
    for tp in (10,15,20,25,30,50):
        for sl in (0,20,30,40):
            for D in (120,240,480,720):
                r,d,w=score(x,tp,sl,D);live=np.isfinite(r);out=(x.t+np.where(live,d,10**5)).tolist()
                for N in (10,20):
                    k=[q for q in quick(rank,*L,out,[True]*len(x),slots=N) if live[q]];v=r[k];l=v[v<=0]
                    rows.append(dict(名額=N,停利=tp,停損=sl,最長=D,n=len(v),勝率=(v>0).mean()*100,均值=v.mean()*100,虧損平均=l.mean()*100 if len(l) else 0,最差=v.min()*100,天數=d[k].mean(),全部訊號勝率=(r[live]>0).mean()*100,全部訊號均值=r[live].mean()*100,**{f'{a}起勝率':(v[(date[k]>=a)&(date[k]<b)]>0).mean()*100 for a,b in (('2016','2019'),('2019','2022'),('2022','2027'))}))
    z=pd.DataFrame(rows);z.to_csv(OUT/'main_exits.csv',index=False,encoding='utf-8-sig',float_format='%.4f');pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',240);pd.set_option('display.max_columns',30)
    g=z[z['均值']>=10];print('均值≥10% 的組合',len(g),'／',len(z));print(g.sort_values('勝率',ascending=False).head(14).round(1).to_string(index=False))
    print(z[(z['停損']==0)&(z['最長']==720)].round(1).to_string(index=False))
