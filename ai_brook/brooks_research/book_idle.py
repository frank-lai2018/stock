"""第十九階段：H2 與 E1 的閒置資金。一半加一半，和一次買足比較。

用法：python book_idle.py trades old | trades new | trades us | show | account old | account new | accshow | index
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
WHAT=sys.argv[1:];sys.argv=['book_press.py','_']
from book_press import *
from book_b80 import apply
FADE='遞減30→10';TWO_=[('一半＋跌15%加一半',.15,1),('一次買足',0,0)]
def pool(tag):return one('us') if tag=='us' else tw(tag)
if __name__=='__main__':
    table();t0=time.time();what=WHAT[0]
    if what=='trades':
        p=pool(WHAT[1]);i,t=trades(p,960,free=True);out=[]
        for nm,R,K in TWO_:x=apply(p,i,t,R,K,0,FADE,960);x['做法']=nm;x['used']=x.units/(1+K);x['e']=label(p,t);x['市場']=p.name;x['date']=p.dates[t];x['買']=p.buy[t];out.append(x)
        pd.concat(out,ignore_index=True).to_pickle(cache/f'book_idle_{WHAT[1]}.pkl');print(WHAT[1],len(i),round(time.time()-t0),'秒')
    if what=='show':
        E=['2001–10','2011–15','2016–19','2020 起','台股','美 85–94','美 95–02','美 03–09','美 10–16','美 17–24','美股'];z=pd.concat([pd.read_pickle(cache/f'book_idle_{k}.pkl') for k in ('old','new','us')],ignore_index=True);o=[]
        for cond in (0,1):
            for nm,_,_ in TWO_:
                x=z[(z.做法==nm)&(z.買|(cond==0))]
                for e in E:v=x[(x.e==e)|(x.市場==e)];l=v.r[v.r<=0];o.append(dict(大盤條件='加上' if cond else '不看',做法=nm,時期=e,筆數=len(v),勝率=(v.r>0).mean()*100,每筆=v.r.mean()*100,預算=(v.r*v.used).mean()*100,虧損平均=l.mean()*100,最差=v.r.min()*100,天數=v.days.mean()))
        t=pd.DataFrame(o);t.to_csv(OUT/'h2_full.csv',index=False,encoding='utf-8-sig',float_format='%.2f');t['格']=[f'{a:.1f}/{b:+.1f}' for a,b in zip(t.勝率,t.每筆)];print(t.pivot(index=['大盤條件','做法'],columns='時期',values='格')[E].to_string());print(t[t.時期.isin(['台股','美股'])].drop(columns='格').round(1).to_string(index=False))
    if what=='account':
        # H2 兩種買法、H2 一次買足加上 B80 大盤條件，以及 B80 一次買足，全部含下市公司
        tag=WHAT[1];p=tw(tag);rank=ranking(p,'2010-12' if tag=='new' else '2000-12','2099' if tag=='new' else '2011');free={t:v[:50] for t,v in rank.items()};gate={t:(v if p.buy[t] else []) for t,v in free.items()};g=GOALS[FADE];rows=[]
        for nm,use,R,K,S,a,b,wk in (('H2 一半＋加碼',free,.15,1,0,g,None,False),('H2 一次買足',free,0,0,0,g,None,False),('H2 一次買足＋大盤條件',gate,0,0,0,g,None,False),('B80 一次買足',gate,0,0,.30,GOAL2['建議版'][1],GOAL2['建議版'][0],'week')):
            for t in sorted(rank)[:12:3]:nav,T,O,u=simulate(p,use,t,p.n-1,R,K,S,a,960,slots=20,weekly=wk,g0=b);rows.append(dict(期間=tag,做法=nm,起始=p.dates[t][:7],**line(nav,T,O,u,p.dates)))
        pd.DataFrame(rows).to_pickle(cache/f'book_idle_acc_{tag}.pkl');print(tag,round(time.time()-t0),'秒')
    if what=='accshow':t=pd.concat([pd.read_pickle(cache/f'book_idle_acc_{k}.pkl') for k in ('old','new')]);t.to_csv(OUT/'h2_full_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.groupby(['期間','做法'],sort=False)[['年化','最大回撤','已結束','勝率','每筆','虧損平均','最差','天數','未平倉','平均投入']].mean().round(1).to_string())
