"""Day-by-day account for H1 and H2: slots, cash limit, step-down targets and one averaging-down order.

Usage: python goal_h2_sim.py new|old
"""
import sys
from goal_steps import *
from goal_data import cache,dates,OUT
def simulate(A,rank,first,g,x,N,U,start,end,weak=None,cap=None,after=None,noadd=None,nobuy=None,per=None,ind=None,most=None,hold=H):
    """rank: {signal session: rows, best first}. first(i,t) -> (price, session). A unit is 1/U of equity, x=0 never adds.
    Buys use only cash that was free before the session opened.

    weak, cap   on sessions flagged weak the target is at most cap
    after       highest target once the second unit is held
    noadd       sessions without averaging down; the order stays valid for later sessions
    nobuy       month ends without new positions
    per         most new positions per month
    ind, most   industry of each row and the most positions per industry
    hold        longest holding in sessions"""
    op,hi,lo,cl=A;cash=1.;pos={};due={};nav=np.ones(end-start+1);T=[];short=0;worth=lambda p,px:p['a']*(px/p['avg']*.999/1.001-.006)
    def rate(p,d):
        v=g[d-p['t']-1]
        if weak is not None and weak[d]:v=min(v,cap)
        return min(v,after) if after is not None and p['k'] is not None and 0<=p['k']<d else v
    for d in range(start,end+1):
        free=cash;eq=nav[d-start-1] if d>start else 1.
        for i,t,price in due.pop(d,[]):
            amt=min(eq/U,free)
            if amt<eq/U*.5:pos.pop(i,None);short+=1;continue
            free-=amt;cash-=amt;pos[i]=dict(i=i,t=t,u=d,e=price,avg=price,a=amt,one=amt,k=None,open=True)
        for i,p in list(pos.items()):
            if not p.get('open'):continue
            j=d-p['t'];h,l,o=hi[i,d],lo[i,d],op[i,d];now=rate(p,d);goal=p['avg']*(1+now)   # a suspended session is NaN and never trades
            if x and p['k'] is None and not (noadd is not None and noadd[d]) and l<=p['e']*(1-x)*(1+EPS):
                if free>=p['one']*.999:b=min(o if np.isfinite(o) else np.inf,p['e']*(1-x));free-=p['one'];cash-=p['one'];p['avg']=2*p['e']*b/(p['e']+b);p['a']+=p['one'];p['k']=d;continue
                short+=1;p['k']=-1
            if h>=goal*(1-EPS):px=max(goal,o) if (j>1 and now<rate(p,d-1)) or p['k']==d-1 else goal;why='達標'
            elif j>=hold:px=cl[i,d];why='期滿'
            else:continue
            cash+=worth(p,px);T.append({**p,'px':px,'x':d,'why':why});del pos[i]
        nav[d-start]=cash+sum(worth(p,cl[i,d]) for i,p in pos.items() if p.get('open'))
        if d in rank and d<end and not (nobuy is not None and nobuy[d]):
            room=min(N-len(pos),per or N)
            for i in rank[d]:
                if room<=0:break
                if i in pos or (most and sum(ind[q]==ind[i] for q in pos)>=most):continue
                price,u=first(i,d)
                if u<0 or u>end:continue
                pos[i]=dict(t=d);due.setdefault(u,[]).append((i,d,price));room-=1
    T+=[{**p,'px':cl[i,end],'x':end,'why':'未平倉'} for i,p in pos.items() if p.get('open')];q=pd.DataFrame(T);q['k']=q.k.where(q.k!=-1);q['r']=COST(q.px/q.avg);q['days']=q.x-q.t;q['units']=np.where(q.k.notna(),2,1);return nav,q,short
def modern():
    """Exchange data 2010-2026: arrays, ranking per month end, fill function and the factor panel."""
    from goal_h2_build import load
    from goal_lib import P,close,fill
    z,_=load();cl=pd.DataFrame(close.T).ffill().to_numpy().T;look={};memo={}
    for r in z[['i','t','s']].sort_values(['t','s'],ascending=[True,False],kind='stable').itertuples():look.setdefault(int(r.t),[]).append(int(r.i))
    def first(i,t):
        if (i,t) not in memo:e,u=fill(np.array([i]),t);memo[i,t]=(float(e[0]),int(u[0]))
        return memo[i,t]
    return (P['open'],P['high'],P['low'],cl),look,first,z
def past():
    """Yahoo 2000-2013, surviving companies. Buys stop at the end of 2010."""
    y,ends,pick,_,A,C=old_setup();m=pd.Series(y.cal).str[:7];all_=[k for k in m.index[m.ne(m.shift(-1))] if 250<=k and y.cal[k]<'2011'];return (A['open'],A['high'],A['low'],pd.DataFrame(C.T).ffill().to_numpy().T),{k:[int(v) for v in pick(k,10**4)] for k in all_},(lambda i,t:(float(A['open'][i,t+1]),t+1)),y
def yearly(nav,years):return (nav[-1]**(1/years)-1)*100
def deepest(nav):return (nav/np.maximum.accumulate(nav)-1).min()*100
span=lambda a,b:(pd.Timestamp(b)-pd.Timestamp(a)).days/365.25
def final(cal,name='H2'):
    """Settings of the published rule for simulate(). cal: session dates of the arrays."""
    return dict(g=CURVES[FINAL[name]],x=.15,noadd=unconfirmed(cal,True),hold=LIMIT)
def run(A,sig,first,cal,name,N,U,start,end,**k):
    q={**final(cal,name),**k};return simulate(A,sig,first,q.pop('g'),q.pop('x'),N,U,start,end,**q)
if __name__=='__main__':
    wide();what=sys.argv[1];rows=[]
    if what=='new':A,look,first,z=modern();cal=[str(d) for d in dates];s=int(np.searchsorted(dates,'2011-01-01'));e=len(cal)-1;sig={t:v for t,v in look.items() if cal[t]>='2011'}
    else:A,sig,first,y=past();cal=y.cal;s=min(sig);e=y.n-1
    yrs=span(cal[s],cal[e]);one=dict(noadd=None,hold=H)
    #  label, rule, slots, units of equity, changes to the published settings
    SETUPS=[('原版 H1，每檔 5%','H2',20,20,dict(g=CURVES['固定30'],x=0,**one)),('H2 前一版（720 日、一律加碼）','H2',20,40,one),('H2，每檔 2.5%＋2.5%','H2',20,40,{}),('H2，每檔 4%＋4%','H2',20,25,{}),('H2，大跌未確認時也不買新的','H2',20,40,dict(nobuy=unconfirmed(cal))),('高報酬版，每檔 2.5%＋2.5%','高報酬版',20,40,{}),('高報酬版，每檔 4%＋4%','高報酬版',20,25,{})]
    for nm,rule,N,U,kw in SETUPS:
        nav,q,k=run(A,sig,first,cal,rule,N,U,s,e,**kw);d=q[q.why!='未平倉'];rows.append(dict(設定=nm,已結束=len(d),勝率=(d.r>0).mean()*100,均值=d.r.mean()*100,含未平倉=len(q),勝率2=(q.r>0).mean()*100,均值2=q.r.mean()*100,虧損平均=q.r[q.r<=0].mean()*100,最差=q.r.min()*100,天數=q.days.mean(),加碼比例=(q.units==2).mean()*100,資金加權=(q.r*q.units).sum()/q.units.sum()*100,年化=yearly(nav,yrs),最大回撤=deepest(nav),現金不足=k))
        if what=='new' and nm.startswith('原版'):
            from goal_h1_final import ledger
            b=ledger(z,z.s.to_numpy(),30,20);a=q.merge(b[['i','t','net_pct','sessions']],on=['i','t']);print('與既有 H1 帳本：本程式',len(q),'既有',len(b),'相同',len(a),'最大報酬差',round((a.r*100-a.net_pct).abs().max(),4),'天數差',int((a.days-a.sessions).abs().max()))
    if what=='old':i=y.idx[s:e+1]/y.idx[s];print('僅存活公司，2010 年底後不再買進。同期指數（不含息）年化',round(yearly(i,yrs),1),'回撤',round(deepest(i),1))
    q=pd.DataFrame(rows);print(q.round(1).to_string(index=False));q.to_csv(OUT/f'h2_account_{"2011" if what=="new" else "2001"}.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
