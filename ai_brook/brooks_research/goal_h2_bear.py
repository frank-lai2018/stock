"""Protocol section 9: can H2 lose less in a long bear market without giving up its win rate?

Usage: python goal_h2_bear.py build | scan | cap | mix | account new | account old | event | near | all
"""
import sys,pickle
from goal_steps import *
from goal_data import cache,OUT,dates,members
FILE=cache/'h2_bear_paths.pkl';ERAS=['00下','01–10','11–16','17–19','20–23'];G=CURVES['乙'][:H]
def states():
    """Index conditions known at each close, on the long index."""
    s=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;m60,m240=s.rolling(60).mean(),s.rolling(240).mean();d=pd.DataFrame({'低於240日線':s<m240,'60日線低於240日線':m60<m240,'回落15%以上':s<=.85*s.rolling(250,min_periods=120).max()})
    st=crash_state();d['大跌未確認']=[bool(st.get(k,(None,False))[0]) and not st[k][1] for k in d.index];return d
def before(d,days):
    """Condition at the last index close before each session."""
    k=np.searchsorted(d.index.to_numpy(str),np.asarray(days,dtype=str),side='left')-1;return {c:d[c].to_numpy()[k] for c in d}
def build():
    from goal_h2_build import load
    from goal_lib import P,close,fill,codes
    from goal_highwin import picks
    ind=members.set_index('stock_id').industry;S=states();out=[];z,_=load();x=z[picks(z,z.s.to_numpy(),10)&(z.L>=H).to_numpy()].sort_values(['t','s'],ascending=[True,False],kind='stable');avg=pd.DataFrame(close.T).ffill().rolling(20).mean().to_numpy().T
    for t,g in x.groupby('t'):
        i=g.i.to_numpy();t=int(t);M=new_paths(i,t);e=fill(i,t)[0];out.append(dict(era=era(np.array([g.date.iloc[0]]))[0],date=g.date.iloc[0],M=[v.astype('float32') for v in M],ma20=(avg[i][:,t+1:t+H+1]/e[:,None]).astype('float32'),flag=before(S,dates[t+1:t+H+1]),days=np.asarray(dates[t+1:t+H+1],dtype=str),ind=[ind.get(int(k),'') for k in codes[i]]))
    y,ends,pick,path,A,C=old_setup();names=y.build()[0];avg=pd.DataFrame(C.T).ffill().rolling(20).mean().to_numpy().T
    def add(tag,t,i):
        e=A['open'][i,t+1][:,None];out.append(dict(era=tag,date=y.cal[t],M=[v.astype('float32') for v in path(t,i)],ma20=(avg[i][:,t+1:t+H+1]/e).astype('float32'),flag=before(S,y.cal[t+1:t+H+1]),days=np.asarray(y.cal[t+1:t+H+1],dtype=str),ind=[ind.get(int(names[k]),'') for k in i]))
    for t in ends:add('01–10',t,pick(t))
    v=np.isfinite(A['close']);r=np.full_like(C,np.nan);r[:,1:]=C[:,1:]/C[:,:-1]-1;m=pd.Series(y.cal).str[:7]
    for t in [k for k in m.index[m.ne(m.shift(-1))] if 100<=k<250]:   # same selection as the 2000 stress test
        amt=np.nanmean(np.nan_to_num(A['value'][:,t-19:t+1]),axis=1);good=(v[:,:t+1].mean(axis=1)>=.98)&(amt>=2e7)&((np.abs(r[:,t-59:t+1])>.105).sum(axis=1)<1)&np.isfinite(A['open'][:,t+1]);i=np.flatnonzero(good);s=pd.Series(-(1-C[i,t]/np.nanmax(C[i][:,:t+1],axis=1))).rank(pct=True)+pd.Series(-np.nanstd(r[i,t-59:t+1],axis=1)).rank(pct=True);add('00下',t,i[np.argsort(-s.to_numpy(),kind='stable')[:10]])
    pickle.dump(out,open(FILE,'wb'));print('月數',len(out),{e:sum(o['era']==e for o in out) for e in ERAS})
def table(S,rules,k=10):
    """rules: name -> function(month) giving (return, day, units). Months keep their rank order."""
    rows=[]
    for name,fn in rules.items():
        q=[]
        for m in S:r,d,u=fn(m);q.append(pd.DataFrame(dict(era=m['era'],date=m['date'],r=r[:k],d=d[:k],u=u[:k])))
        q=pd.concat(q);o=dict(做法=name)
        for e in ERAS:v=q[q.era==e];o[e+'勝率']=(v.r>0).mean()*100;o[e+'均值']=v.r.mean()*100
        v=q[(q.era!='00下')];w=q[q.date.str[:4].isin(['2007','2008'])];o.update(總勝率=(v.r>0).mean()*100,總均值=v.r.mean()*100,總天數=v.d.mean(),虧損平均=v.r[v.r<=0].mean()*100,資金加權=(v.r*v.u).sum()/v.u.sum()*100,加碼=(v.u==2).mean()*100,**{'07–08勝率':(w.r>0).mean()*100,'07–08均值':w.r.mean()*100,'07–08虧損平均':w.r[w.r<=0].mean()*100});rows.append(o)
    return pd.DataFrame(rows)
def calm(m):
    """First session after a 15% dip whose previous close is above the stock's own 20-day average and still below the first cost."""
    h,l,o,c=m['M'];down=np.maximum.accumulate(l<=.85*(1+EPS),axis=1);ok=down&(c>m['ma20'])&np.isfinite(h);f=np.zeros(c.shape,bool);f[:,1:]=ok[:,:-1];return f&(o<1)&np.isfinite(h)
def rules():
    p=lambda g=None,x=.15,**k:(lambda m:play(*m['M'],G if g is None else g(m),x(m) if callable(x) else x,**{a:(b(m) if callable(b) else b) for a,b in k.items()})[:3])
    weak=lambda s,cap:(lambda m:np.where(m['flag'][s],np.minimum(G,cap),G));R={'H1':lambda m:play(*m['M'],CURVES['固定30'])[:3],'H2':p()}
    for a in (.15,.10,.05):R[f'加碼後目標≤{a*100:.0f}%']=p(after=a)
    for s in ('低於240日線','60日線低於240日線','回落15%以上'):
        for a in (.10,.05):R[f'{s}，目標≤{a*100:.0f}%']=p(weak(s,a))
    R['大跌未確認不加碼']=p(x=lambda m:np.where(m['flag']['大跌未確認'],0.,.15));R['站上20日線才加碼']=p(fire=calm);R['低於240日線改跌25%加碼']=p(x=lambda m:np.where(m['flag']['低於240日線'],.25,.15));return R
KEEP=['勝率','均值']
if __name__=='__main__':
    wide();what=sys.argv[1]
    if what=='build':build();sys.exit()
    S=pickle.load(open(FILE,'rb'));order=['做法']+[e+'勝率' for e in ERAS]+['07–08勝率']+[e+'均值' for e in ERAS]+['07–08均值','總勝率','總均值','總天數','虧損平均','資金加權','加碼']
    if what=='scan':
        q=table(S,rules());b=q[q.做法=='H2'].iloc[0];q['合格']=[(r['11–16勝率']>=b['11–16勝率']-1e-9)&all(r[e+'勝率']>=b[e+'勝率']-.5 for e in ('01–10','17–19','20–23'))&all(r[e+'均值']>=10 for e in ERAS[1:])&(r['00下勝率']>b['00下勝率'])&(r['07–08勝率']>b['07–08勝率']) for _,r in q.iterrows()];print(q[order+['合格']].round(1).to_string(index=False));q.to_csv(OUT/'h2_bear_rules.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    if what=='cap':
        o=[]
        for k in (1,2,3,5,10):q=table(S,{'H2':rules()['H2']},k);q['做法']=f'每月前 {k} 檔';o.append(q)
        def limit(n):   # at most n per industry among the ten, without refilling from lower ranks
            def f(m):
                r,d,u=play(*m['M'],G,.15)[:3];seen={};keep=[]
                for a in m['ind']:seen[a]=seen.get(a,0)+1;keep.append(seen[a]<=n)
                keep=np.array(keep);return r[keep],d[keep],u[keep]
            return f
        o.append(table(S,{f'同產業最多 {n} 檔':limit(n) for n in (1,2,3)}));q=pd.concat(o);print(q[order].round(1).to_string(index=False));q.to_csv(OUT/'h2_bear_picks.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    if what=='mix':
        no=lambda m:np.where(m['flag']['大跌未確認'],0.,.15);wk=lambda s,c:(lambda m:np.where(m['flag'][s],np.minimum(G,c),G));R={'H2':lambda m:play(*m['M'],G,.15)[:3],'不加碼規則':lambda m:play(*m['M'],G,no(m))[:3]}
        for a in (.15,.10,.05):R[f'不加碼規則＋加碼後≤{a*100:.0f}%']=lambda m,a=a:play(*m['M'],G,no(m),after=a)[:3]
        for s_ in ('低於240日線','回落15%以上'):R[f'不加碼規則＋{s_}≤10%']=lambda m,s_=s_:play(*m['M'],wk(s_,.10)(m),no(m))[:3]
        R['高報酬版']=lambda m:play(*m['M'],CURVES['戊'],.15)[:3];R['高報酬版＋不加碼規則']=lambda m:play(*m['M'],CURVES['戊'],no(m))[:3]
        for v in (.10,.20,.25):R[f'跌{v*100:.0f}%加碼']=lambda m,v=v:play(*m['M'],G,v)[:3];R[f'跌{v*100:.0f}%加碼＋不加碼規則']=lambda m,v=v:play(*m['M'],G,np.where(m['flag']['大跌未確認'],0.,v))[:3]
        q=table(S,R);print(q[order].round(1).to_string(index=False));q.to_csv(OUT/'h2_bear_mix.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    if what=='account':
        from goal_h2_sim import simulate,modern,past,yearly,deepest,span
        from goal_lib import codes
        ind=members.set_index('stock_id').industry
        if sys.argv[2]=='new':A,look,first,z=modern();cal=[str(d) for d in dates];s=int(np.searchsorted(dates,'2011-01-01'));e=len(cal)-1;sig={t:v for t,v in look.items() if cal[t]>='2011'};I=[ind.get(int(c),'') for c in codes]
        else:A,sig,first,y=past();cal=y.cal;s=min(sig);e=y.n-1;I=[ind.get(int(c),'') for c in y.build()[0]]
        F=before(states(),cal);D=states();k=np.searchsorted(D.index.to_numpy(str),np.array(cal,dtype=str),side='right')-1;same={c:D[c].to_numpy()[k] for c in D};un='大跌未確認';o=[];yr=span(cal[s],cal[e])
        V={'H2':{},'大跌未確認不加碼':dict(noadd=F[un]),'大跌未確認不加碼、不買新的':dict(noadd=F[un],nobuy=same[un]),'再加：低於240日線不買新的':dict(noadd=F[un],nobuy=same[un]|same['低於240日線']),'再加：60日線低於240日線不買新的':dict(noadd=F[un],nobuy=same[un]|same['60日線低於240日線']),
         '不加碼規則＋低於240日線目標≤10%':dict(noadd=F[un],weak=F['低於240日線'],cap=.10),'同上，低於240日線也不買新的':dict(noadd=F[un],weak=F['低於240日線'],cap=.10,nobuy=same['低於240日線']),'不加碼規則＋加碼後≤5%':dict(noadd=F[un],after=.05),
         '不加碼規則＋每月最多2檔':dict(noadd=F[un],per=2),'不加碼規則＋每月最多3檔':dict(noadd=F[un],per=3),'不加碼規則＋同產業最多3檔':dict(noadd=F[un],ind=I,most=3),'不加碼規則＋同產業最多4檔':dict(noadd=F[un],ind=I,most=4)}
        for nm,kw in V.items():
            nav,q,sh=simulate(A,sig,first,G,.15,20,40,s,e,**kw);d=q[q.why!='未平倉'];o.append(dict(做法=nm,已結束=len(d),勝率=(d.r>0).mean()*100,均值=d.r.mean()*100,含未平倉勝率=(q.r>0).mean()*100,含未平倉均值=q.r.mean()*100,虧損平均=q.r[q.r<=0].mean()*100,天數=q.days.mean(),加碼=(q.units==2).mean()*100,年化=yearly(nav,yr),最大回撤=deepest(nav)))
        q=pd.DataFrame(o);print(sys.argv[2],cal[s],cal[e]);print(q.round(1).to_string(index=False));q.to_csv(OUT/f'h2_bear_account_{sys.argv[2]}.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    if what=='event':
        # Which trades change, and in which crash.
        rows=[]
        for m in S:
            no=dips(m['days']);assert np.array_equal(no,np.where(m['flag']['大跌未確認'],0.,.15));a,da,ua,_=play(*m['M'],G,.15);b,db,ub,_=play(*m['M'],G,no);k=np.flatnonzero((np.abs(a-b)>1e-9)|(ua!=ub))
            if not len(k):continue
            st=crash_state();l=m['M'][1]
            for q in k:
                touch=int((l[q]<=.85*(1+EPS)).argmax());d=[x for x in sorted(st) if x<m['days'][touch]][-1];rows.append(dict(crash=st[d][0],era=m['era'],前=a[q],後=b[q],前單位=ua[q],後單位=ub[q]))
        q=pd.DataFrame(rows);f=lambda v:pd.Series(dict(筆數=len(v),前勝率=(v.前>0).mean()*100,後勝率=(v.後>0).mean()*100,前均值=v.前.mean()*100,後均值=v.後.mean()*100,變好=(v.後>v.前+1e-9).sum(),變差=(v.後<v.前-1e-9).sum(),改為不加碼=(v.後單位<v.前單位).sum()));t=q.groupby('crash').apply(f,include_groups=False);t.loc['合計']=f(q);print('大跌未確認時不加碼：受影響的交易，依大跌事件');print(t.round(1).to_string());t.to_csv(OUT/'h2_no_add_events.csv',encoding='utf-8-sig',float_format='%.4f')
    if what=='near':
        R={'H2':lambda m:play(*m['M'],G,.15)[:3]}
        for lv in (.15,.20,.25,.30):
            for ma in (20,60,120):R[f'跌{lv*100:.0f}%，{ma}日線']=lambda m,lv=lv,ma=ma:play(*m['M'],G,dips(m['days'],level=lv,ma=ma))[:3]
        q=table(S,R);print(q[order].round(1).to_string(index=False));q.to_csv(OUT/'h2_no_add_neighbours.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    if what=='all':
        # Every eligible stock at every third month end.
        from goal_h2_build import load
        z,_=load();z=z[z.L>=H];rows=[]
        for t,g in list(z.groupby('t'))[::3]:
            t=int(t);M=new_paths(g.i.to_numpy(),t);no=dips(dates[t+1:t+H+1]);tag=era(np.array([g.date.iloc[0]]))[0]
            for nm,x in (('每次都加碼',.15),('大跌未確認不加碼',no)):r,d,u,_=play(*M,G,x);rows.append(dict(做法=nm,時期=tag,n=len(r),勝=(r>0).sum(),和=r.sum(),加權=(r*u).sum(),份=u.sum()))
        g=pd.DataFrame(rows).groupby(['時期','做法'],sort=False).sum();print('全部合格股票');print(pd.DataFrame(dict(n=g.n,勝率=g.勝/g.n*100,均值=g.和/g.n*100,資金加權=g.加權/g.份*100)).round(2).to_string())
