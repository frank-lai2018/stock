"""Final C1 rule: confirmed crash, twenty stocks, sell when the price doubles or after 720 sessions."""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
import goal_2008_path as g8,goal_2000 as g0
from goal_final import *
from goal_account import legs_main,account
K=('limit',1.,0);NAME=members.set_index('stock_id').name
def ledger():
    g8.ex=pull("select stock_id::int stock_id,action_date::text action_date,prev_close/ref_price f from corp_action where kind='div' and action_date between '2008-07-01' and '2010-01-04' and stock_id ~ '^[1-9][0-9]{3}$' and prev_close>0 and ref_price>0")
    src=sources('confirm');rows=[];full=CAL
    for day,M,top,days in src:
        R,j=apply(M,*K);t=full.index(day)
        if day<'2003':
            names,_=g0.load(full[full.index('2000-01-04'):full.index('2000-01-04')+5]);c0=full[full.index('2000-01-04'):full.index('2000-01-04')+1480];nm,A=g0.load(c0);u=c0.index(day);c=pd.DataFrame(A['close'].T).ffill(limit=10).to_numpy().T;amt=np.nanmean(A['value'][:,max(0,u-19):u+1],axis=1);gap=A['open'][:,u+1]/c[:,u]-1
            code=nm[np.flatnonzero((amt>=2e7)&np.isfinite(A['open'][:,u+1])&~((A['high'][:,u+1]==A['low'][:,u+1])&(gap>=.065))&(np.abs(gap)<.5))]
        elif day=='2009-01-05':code=g8.rebuild(day,CAP)[0].index.to_numpy()
        else:
            u=int(np.searchsorted(dates,day));i=factors(u).i.to_numpy();code=codes[i[fill(i,u)[1]>0]]
        for k in top:
            s=int(days[j[k]]);why='翻倍' if R[k]>.98 else ('期滿' if s>=CAP-5 else '未平倉' if day>'2025' else '下市或停牌')
            rows.append(dict(signal=day,stock_id=int(code[k]),name=NAME.get(int(code[k]),''),entry_date=full[t+1],exit_date=full[t+s],reason=why,sessions=s,net_pct=R[k]*100))
    return pd.DataFrame(rows),src
def verify(tr):
    """Doubling dates and expiry closes from SQL for every trade since 2012."""
    q=tr[tr.signal>'2010'];n_=0
    for r in q.itertuples():
        p=pull(f"select trade_date,open*adj_factor o,high*adj_factor h,close*adj_factor c from price_daily where stock_id='{r.stock_id}' and trade_date between '{r.entry_date}' and '{r.exit_date}' order by 1");e=p.o[0]
        if p.trade_date[0]!=r.entry_date:continue
        if r.reason=='翻倍':assert p.h.iloc[-1]>=2*e*(1-1e-6) and (p.h.iloc[:-1]<2*e*(1+1e-6)).all(),r;got=2*.999/1.001-1.006
        else:assert (p.h<2*e*(1+1e-6)).all(),r;got=p.c.iloc[-1]/e*.999/1.001-1.006
        assert abs(got*100-r.net_pct)<.05,(r,got*100);n_+=1
    return n_,len(q)
def legs_c1(S,cap=.6):
    """Open C1 money is never exceeded: a new crash only gets what earlier baskets have released."""
    out=[];busy=[]
    for t in S:
        i=chosen(factors(t),CASES['大型低淨值比']);H=min(CAP,n-1-t);M=matrix(i,t,H);R,j=apply(M,*K);w=max(0,cap-sum(v for e,v in busy if e>t))/len(R)
        for k in range(len(R)):
            m=COST(M[3][k,:j[k]+1]);m[-1]=R[k];out.append((t+1,np.diff(np.nan_to_num(m),prepend=0.),w));busy.append((t+1+j[k],w))
    return out
if __name__=='__main__':
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',220);pd.set_option('display.max_columns',30)
    tr,src=ledger();print('SQL 核對',verify(tr));tr.to_csv(OUT/'c1_trades.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    g=tr.groupby('signal').agg(筆數=('net_pct','size'),勝率=('net_pct',lambda v:(v>0).mean()*100),均值=('net_pct','mean'),翻倍=('reason',lambda v:(v=='翻倍').sum()),賺逾五成=('net_pct',lambda v:(v>=50).sum()),最差=('net_pct','min'),天數=('sessions','mean'));print(g.round(1).to_string())
    w=tr[tr.net_pct>0].net_pct;l=tr[tr.net_pct<=0].net_pct;print('合計',len(tr),'勝率',round(len(w)/len(tr)*100,1),'均值',round(tr.net_pct.mean(),1),'獲利均',round(w.mean(),1),'虧損均',round(l.mean(),1),'翻倍',(tr.reason=='翻倍').sum(),'賺≥50%',(tr.net_pct>=50).sum());print(tr.reason.value_counts().to_dict())
    print('未參與挑選的 2001、2002、2009:',tr[tr.signal<'2010'].net_pct.gt(0).mean()*100,tr[tr.signal<'2010'].net_pct.mean())
    lo=pd.read_csv(OUT/'leave_one_out_exits.csv');lo=lo[lo['mode']=='站上60日線'];a=list(lo.win)+list(g['勝率'][:3]);b=list(lo['mean'])+list(g['均值'][:3]);print('最嚴格（選股與出場都不看該次，7 次）',round(np.mean(a),1),round(np.mean(b),1),np.round(a),np.round(b))
    start=int(np.searchsorted(dates,'2016-01-04'));yrs=(pd.Timestamp(dates[-1])-pd.Timestamp(dates[start])).days/365.25;C=[u for u in (next((u for u in range(t,n-1) if index[u]>ma60[u]),None) for t in triggers(.25) if t>=start) if u];main=legs_main()
    for nm_,L in (('只用主策略',main),('主策略＋C1（60%）',main+legs_c1(C)),('主策略＋C1（30%）',main+legs_c1(C,.3))):
        nav,h=account(L,start);print(nm_,f'{nav[-1]*1e6:,.0f}',f'年化 {(nav[-1]**(1/yrs)-1)*100:.1f}%',f'最大回撤 {(nav/np.maximum.accumulate(nav)-1).min()*100:.1f}%',f'最高投入 {h.max()*100:.0f}%')
