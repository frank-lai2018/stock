"""第二十八階段：C1 分兩批。第一次站上 60 日線買一半，站回月均線再買一半。

用法：python book_c1_half.py run 市場 | show
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
HALF=sys.argv[1:];sys.argv=['book_slots.py','_']
from book_slots import *
from book_second import events
from book_abroad import MARKET
if __name__=='__main__':
    table();t0=time.time()
    if HALF[0]=='run':
        nm=HALF[1];tw_=nm[:2]=='台股';p,use=sample(nm);ix=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close if tw_ else pd.Series(p.index.astype(float),index=p.dates);least=2e7 if tw_ else 5e6 if nm=='美股' else MARKET[nm][1];live=np.isfinite(p.c);full_year=roll(live.astype('float32'),250,'sum')>=245;ret=np.full_like(p.last,np.nan);ret[:,1:]=p.last[:,1:]/p.last[:,:-1]-1;first={};second={}
        pub=c1_orders(p) if tw_ else {}
        for T,S in events(ix):
            for sig,box in ((S[1],first),(S[4],second)):
                if sig is None:continue
                day=ix.index[sig];t=int(np.searchsorted(p.dates,day))
                if t>=p.n-1 or p.dates[t]!=day or t<130:continue
                enough=full_year[:,t] if t>=250 else live[:,max(0,t-249):t+1].mean(axis=1)>=.95;ok=np.flatnonzero(enough&(p.amount[:,t]>=least)&p.can[:,t+1]&live[:,t])
                if len(ok)<40:continue
                if box is first:box[t]=pub[t] if t in pub else ok[np.argsort(-p.amount[ok,t],kind='stable')[:20]].tolist()
                else:e=pd.Series(-np.nanstd(ret[ok][:,t-59:t+1],axis=1)).rank(pct=True).to_numpy()+pd.Series(p.last[ok,t]/np.nanmax(p.last[ok][:,max(0,t-249):t+1],axis=1)).rank(pct=True).to_numpy();box[t]=ok[np.argsort(-e,kind='stable')[:20]].tolist()
        both={**first}
        for t,v in second.items():both[t]=v if t not in both else both[t]
        rows=[]
        for t in sorted(use)[:12:3]:
            for lab,X,cap in (('S1 單獨',None,.6),('S1＋第一批六成',first,.6),('S1＋第二批六成',second,.6),('S1＋各三成',both,.3)):nav,T_,O,u,ic=together(p,use,t,p.n-1,X,cap=cap);y=(pd.Timestamp(p.dates[-1])-pd.Timestamp(p.dates[t])).days/365.25;r,q=quality(nav,y);w=T_[T_.策略=='C'];rows.append(dict(樣本=nm,做法=lab,起始=p.dates[t][:7],年化=r,最大回撤=q,最差一年=worst12(nav),C1筆數=len(w),C1勝率=(w.r>0).mean()*100 if len(w) else np.nan,C1每筆=w.r.mean()*100 if len(w) else np.nan,平均投入=u.mean()*100))
        pd.DataFrame(rows).to_pickle(cache/f'book_c1_half_{NAMES9.index(nm)}.pkl');print(nm,'第一批',[p.dates[k] for k in sorted(first)],'第二批',[p.dates[k] for k in sorted(second)],round(time.time()-t0),'秒')
    if HALF[0]=='show':
        t=pd.concat([pd.read_pickle(cache/f'book_c1_half_{k}.pkl') for k in range(9)],ignore_index=True);t.to_csv(OUT/'c1_half.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=t.groupby(['樣本','做法'],sort=False)[['年化','最大回撤','最差一年','C1筆數','C1勝率','C1每筆']].mean();W=['S1 單獨','S1＋第一批六成','S1＋第二批六成','S1＋各三成']
        for c in ('年化','最大回撤','最差一年','C1勝率','C1每筆'):x=g[c].unstack(0)[NAMES9].reindex(W);x['平均']=x.mean(axis=1);x['其他七個']=x[NAMES9[2:]].mean(axis=1);print('\n'+c);print(x.round(1).to_string())
        a=g.年化.unstack(0)[NAMES9];d=g.最大回撤.unstack(0)[NAMES9]
        for w in W[1:]:print(w,'年化不低於 S1 單獨：台股',int((a.loc[w,NAMES9[:2]]>=a.loc[W[0],NAMES9[:2]]).sum()),'/ 2，其他',int((a.loc[w,NAMES9[2:]]>=a.loc[W[0],NAMES9[2:]]).sum()),'/ 7，台股回撤變化',(d.loc[w,NAMES9[:2]]-d.loc[W[0],NAMES9[:2]]).round(1).tolist(),'其他平均',round((d.loc[w,NAMES9[2:]]-d.loc[W[0],NAMES9[2:]]).mean(),1))
        z=pd.read_csv(OUT/'c1_picks.csv',encoding='utf-8-sig');z=z[z.賣出=='漲30%'];k=['市場','觸發'];q=lambda way,p_:z[(z.進場.str[0]==way)&(z.選股==p_)].drop_duplicates(k).set_index(k)[['勝率','每筆']];A=q('乙','成交額＋低淨值比').combine_first(q('乙','成交額'));B=q('戊','S1 排名');J=A.join(B,lsuffix='一',rsuffix='二',how='outer');J['勝率']=J[['勝率一','勝率二']].mean(axis=1);J['每筆']=J[['每筆一','每筆二']].mean(axis=1);J=J.reset_index();print()
        for lab,x in (('台股',J[J.市場=='台股']),('其他',J[J.市場!='台股']),('全部',J)):print(lab,'事件',len(x),'｜'.join(f" {n} {x['勝率'+s].mean():.1f}%/{x['每筆'+s].mean():+.1f}% 平均虧損 {int((x['每筆'+s]<0).sum())} 次 最差 {x['每筆'+s].min():+.1f}%" for n,s in (('第一批','一'),('第二批','二'),('各半',''))))
