"""逐日帳戶模擬：每月底補滿名額，支援分批買進、停損與各種停利。

用法：python book_account.py new | old | check
"""
import sys,time
from book_b80 import *
def simulate(p,rank,start,end,R,K,S,g,L,slots=20,budget=None,keep=True,allow=None,weekly=False,g0=None):
    """rank 為 {月底位置: 依序排列的股票}。budget 為每檔總預算占淨值比例，預設為 1/slots。

    keep=True 只有預算總額不超過淨值時才買新股，加碼的錢一定留著。keep=False 有現金就買，加碼時現金不足就放棄。
    g0 為還沒加碼時的停利曲線，預設與 g 相同。weekly 為 'week' 時停損改看週收盤，隔一交易日開盤賣出。'weekcalm' 另外在大盤大跌未確認時暫停。當天賣出的錢隔天才能用。回傳逐日淨值與已結束、未結束的交易。"""
    budget=budget or 1/slots;first=budget/(1+K);allow=crash_levels(p)>0 if allow is None else allow;cash=1.;pos={};due=[];nav=np.ones(end-start+1);T=[];used=np.zeros(end-start+1);last_day=None;worth=lambda q,x:q['a']*(x/q['avg']*.999/1.001-.006)
    if weekly:
        from book_stop import week_end
        last_day=week_end(p.dates)
    for d in range(start,end+1):
        free=cash;eq=nav[d-start-1] if d>start else 1.
        for i,t in due:
            if not p.can[i,d]:continue
            amt=eq*first
            if keep and sum(q['b'] for q in pos.values())+eq*budget>eq*1.0001:continue
            if amt>free*1.0001:continue
            free-=amt;cash-=amt;pos[i]=dict(i=i,t=t,u=d,e=float(p.o[i,d]),avg=float(p.o[i,d]),a=amt,one=amt,k=None,b=eq*budget,full=1)
        due=[]
        for i,q in list(pos.items()):
            j=d-q['u'];live=np.isfinite(p.c[i,d]);o,h,l=(float(x[i,d]) for x in (p.o,p.h,p.l)) if live else (np.nan,)*3;stop=q['e']*(1-S) if S else 0;px=None
            if live and q.get('sell'):px,why=o,'停損'
            elif live and S and not weekly and o<=stop*(1+EPS):px,why=o,'停損'
            else:
                if live and R and q['k'] is None and allow[d] and l<=q['e']*(1-R)*(1+EPS):
                    more=q['one']*K
                    if more<=free*1.0001:b=min(o,q['e']*(1-R));free-=more;cash-=more;q['avg']=(1+K)/(1/q['e']+K/b);q['a']+=more;q['k']=d;q['full']=1+K
                    else:q['k']=-1
                if live and S and not weekly and l<=stop*(1+EPS):px,why=stop,'停損'
                elif live and q['k']!=d and h>=q['avg']*(1+(w:=g if g0 is None or q['full']>1 else g0)[j])*(1-EPS):a=q['avg']*(1+w[j]);px=max(a,o) if j and (w[j]<w[j-1] or q['k']==d-1) else a;why='停利'
                elif j>=L-1:px,why=float(p.last[i,d]),'期滿'
            if px is None and weekly and S and live and last_day[d] and (allow[d] or weekly=='week') and float(p.c[i,d])<=stop*(1+EPS):q['sell']=True
            if px is not None:cash+=worth(q,px);T.append(dict(i=i,t=q['t'],u=q['u'],x=d,r=COST(px/q['avg']),units=q['full'],why=why,days=j+1,skip=q['k']==-1));del pos[i]
        nav[d-start]=cash+sum(worth(q,float(p.last[i,d])) for i,q in pos.items());used[d-start]=1-cash/nav[d-start]
        if d in rank and d<end:
            room=slots-len(pos);due=[(int(i),d) for i in rank[d] if int(i) not in pos][:room]
    return nav,pd.DataFrame(T),pd.DataFrame([dict(i=i,t=q['t'],u=q['u'],r=COST(float(p.last[i,end])/q['avg']),units=q['full']) for i,q in pos.items()]),used
def slow_week(h,l,o,c,al,we,R=.15,K=2,S=.30,T=.20):
    """B80 的逐日版本：週收盤低於停損價，下一個有交易的日子開盤賣出。"""
    e=1e-7;avg=1.;add=None;money=1.;due=False
    for j in range(len(c)):
        live=np.isfinite(l[j])
        if live and due:return COST(o[j]/avg),j+1,money
        if live and add is None and al[j] and l[j]<=(1-R)*(1+e):q=min(o[j],1-R);avg=(1+K)/(1+K/q);money=1+K;add=j
        if live and add!=j and h[j]>=avg*(1+T)*(1-e):x=avg*(1+T);return COST((max(x,o[j]) if add is not None and add==j-1 else x)/avg),j+1,money
        due|=bool(live and we[j] and c[j]<=(1-S)*(1+e))
    return COST(c[-1]/avg),len(c),money
def ranking(p,lo,hi,k=80):
    return {t:x for t,x in monthly_calm(p,k).items() if lo<=p.dates[t]<hi and len(x)}
def monthly_calm(p,k=80):
    """每月最後交易日依 H2 的兩項百分位相加排序，取前 k 檔。不需要未來資料，因此包含最近的月份。"""
    r=np.full_like(p.last,np.nan);r[:,1:]=p.last[:,1:]/p.last[:,:-1]-1;m=pd.Series(p.dates).str[:7];out={}
    for t in np.flatnonzero(m.ne(m.shift(-1))):
        if t<249 or t+1>=p.n:continue
        i=np.flatnonzero(p.ok[:,t]&p.can[:,t+1])
        if len(i)<20:continue
        s=pd.Series(-np.nanstd(r[i][:,t-59:t+1],axis=1)).rank(pct=True).to_numpy()+pd.Series(p.last[i,t]/np.nanmax(p.last[i][:,t-249:t+1],axis=1)).rank(pct=True).to_numpy();out[int(t)]=i[np.argsort(-s,kind='stable')[:k]]
    return out
def line(nav,T,O,used,dates):
    y=len(nav)/245;w=T.r>0 if len(T) else np.array([]);return dict(年化=(nav[-1]**(1/y)-1)*100,最大回撤=(nav/np.maximum.accumulate(nav)-1).min()*100,已結束=len(T),勝率=w.mean()*100,每筆=T.r.mean()*100,虧損平均=T.r[~w].mean()*100,最差=T.r.min()*100,天數=T.days.mean(),未平倉=len(O),含未平倉勝率=np.r_[T.r,O.r if len(O) else []].__gt__(0).mean()*100,平均投入=used.mean()*100)
SETS={'H2 原版，加1倍不停損':(.15,1,0,'遞減30→10',960),'H2 加2倍不停損':(.15,2,0,'遞減30→10',960),'B80 停損30%，加1倍':(.15,1,.30,'20%',480),'B80 停損30%，加2倍':(.15,2,.30,'20%',480),'寬停損60%，加2倍':(.20,2,.60,'20%',960),'寬停損60%，加1倍':(.20,1,.60,'20%',960)}
if __name__=='__main__':
    table();t0=time.time();tag=sys.argv[1]
    if tag in ('new','old'):
        p=Panel(tag);lo,hi=('2010-12','2099') if tag=='new' else ('2000-12','2011');rank=ranking(p,lo,hi);start=min(rank);end=p.n-1;rows=[]
        for nm,(R,K,S,g,L) in SETS.items():
            for mode,kw in (('加碼的錢留著',dict(keep=True)),('有現金就買，每檔10%',dict(keep=False,budget=.10))):
                v=simulate(p,rank,start,end,R,K,S,GOALS[g],L,20,**kw);rows.append(dict(做法=nm,資金=mode,**line(*v,p.dates)))
        t=pd.DataFrame(rows);print(p.dates[start],'至',p.dates[end],round(time.time()-t0),'秒');print(t.round(1).to_string(index=False));t.to_csv(OUT/f'b80_account_{tag}.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
    if tag=='check':
        # 帳戶裡每一筆交易，都和逐筆函式重算比對
        for tg,lo,hi in (('new','2010-12','2099'),('old','2000-12','2011')):
            p=Panel(tg);rank=ranking(p,lo,hi)
            for nm,(R,K,S,g,L) in SETS.items():
                _,T,_,_=simulate(p,rank,min(rank),p.n-1,R,K,S,GOALS[g],L);T=T[(T.t+L+1<p.n)&~T.skip];x=apply(p,T.i,T.t,R,K,S,g,L);bad=(np.abs(x.r.to_numpy()-T.r.to_numpy())>1e-4)|(x.days.to_numpy()!=T.days.to_numpy())|(x.units.to_numpy()!=T.units.to_numpy());print(tg,nm,'比對',len(T),'筆，不同',int(bad.sum()))
    if tag=='start':
        # 換 12 個起始月份，比較 H2 與寬停損
        for tg,lo in (('new','2010-12'),('old','2000-12')):
            p=Panel(tg);rank=ranking(p,lo,'2099' if tg=='new' else '2011');ends=sorted(rank)[:12];o=[]
            for nm in ('H2 原版，加1倍不停損','寬停損60%，加1倍'):
                R,K,S,g,L=SETS[nm]
                for t in ends:v=line(*simulate(p,rank,t,p.n-1,R,K,S,GOALS[g],L),p.dates);o.append(dict(做法=nm,起始=p.dates[t][:7],**{k:v[k] for k in ('年化','最大回撤','勝率','每筆')}))
            o=pd.DataFrame(o);a,b=(o[o.做法==k].reset_index(drop=True) for k in o.做法.unique());print(tg,'12 個起始月：寬停損年化較高',int((b.年化>a.年化).sum()),'次，回撤較小',int((b.最大回撤>a.最大回撤).sum()),'次');print(o.groupby('做法',sort=False)[['年化','最大回撤','勝率','每筆']].agg(['min','median','max']).round(1).to_string());o.to_csv(OUT/f'b80_start_{tg}.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
    if tag=='near':
        part=int(sys.argv[2]);combo=[(R,K,S,T) for R in (.15,.20,.25) for K in (1,) for S in (.45,.60,.75) for T in (.15,.20,.25,.30)][part::3];o=[]
        for tg,lo in (('new','2010-12'),('old','2000-12')):
            p=Panel(tg);rank=ranking(p,lo,'2099' if tg=='new' else '2011')
            for R,K,S,T in combo:v=line(*simulate(p,rank,min(rank),p.n-1,R,K,S,np.full(960,T),960),p.dates);o.append(dict(期間=tg,R=R,S=S,T=T,**v))
        pd.DataFrame(o).to_pickle(cache/f'b80_near_{part}.pkl');print(part,round(time.time()-t0),'秒')
    if tag=='ledger':
        # 2011 年起的逐筆交易，並用資料庫原始價格逐日重算
        from goal_snapshot import pull
        from book_plan_tests import slow
        from goal_steps import dips
        p=Panel('new');rank=ranking(p,'2010-12','2099');names=pd.read_csv(cache/'long_members.csv');names=dict(zip(names.stock_id.astype(str),names['name']));al=crash_levels(p)>0
        from book_stop import week_end
        from book_far import can_buy
        w=pd.read_csv(cache/'index_1997.csv');buy=pd.Series(can_buy(w.trade_date.to_numpy(str),w.close),index=w.trade_date.to_numpy(str))   # B80 的大盤條件
        for f,nm,wk in (('b80_trades.csv','B80 停損30%，加2倍','week'),('b80_wide_trades.csv','寬停損60%，加1倍',False)):
            R,K,S,g,L=SETS[nm];use={t:([] if wk and not buy.get(p.dates[t],True) else v) for t,v in rank.items()};_,T,O,_=simulate(p,use,min(rank),p.n-1,R,K,S,GOALS[g],L,weekly=wk);T=T.sort_values(['u','i']).reset_index(drop=True);code=p.codes.astype(str)
            d=pd.DataFrame(dict(stock_id=code[T.i],name=[names.get(c,'') for c in code[T.i]],signal=p.dates[T.t],buy=p.dates[T.u],sell=p.dates[T.x],sessions=T.days,units=T.units,net_pct=(T.r*100).round(2),reason=T.why));w=pd.DataFrame(dict(stock_id=code[O.i],name=[names.get(c,'') for c in code[O.i]],signal=p.dates[O.t],buy=p.dates[O.u],sell='',sessions=p.n-O.u,units=O.units,net_pct=(O.r*100).round(2),reason='未平倉'));pd.concat([d,w]).to_csv(OUT/f,index=False,encoding='utf-8-sig')
            pick=T[~T.skip].sample(min(120,len(T)),random_state=4);ids=sorted(set(code[pick.i]));q=pull("select stock_id,trade_date::text d,open::float8 o,high::float8 h,low::float8 l,close::float8 c,adj_factor::float8 f from price_daily where stock_id in ("+','.join(f"'{c}'" for c in ids)+") and close>0 and open>0 and trade_date>='2011-01-01' order by 1,2");q['stock_id']=q.stock_id.astype(str);bad=0;worst=0
            for r in pick.itertuples():
                x=q[q.stock_id==code[r.i]].set_index('d');days=p.dates[r.t+1:r.t+L+1];a=(x[['o','h','l','c']].mul(x.f,axis=0)).reindex(days);e=a.o.iloc[0];c=(a.c/e).ffill();live=a.c.notna();q3=(np.where(live,a.h/e,-np.inf),np.where(live,a.l/e,np.inf),np.where(live,a.o/e,c),c.to_numpy(),dips(days)>0);v=slow_week(*q3,week_end(np.concatenate([days,['2099-01-01']]))[:-1]) if wk else slow(*q3,R,K,S,GOALS[g][:L],None);gap=abs(v[0]-r.r);worst=max(worst,gap);bad+=(gap>.002)|(v[1]!=r.days)
            print(nm,'已結束',len(T),'未平倉',len(O),'｜用資料庫重算',len(pick),'筆，不同',int(bad),'最大差距',round(worst*100,3),'個百分點')
