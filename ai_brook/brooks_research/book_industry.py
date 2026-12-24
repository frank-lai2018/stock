"""第五十八階段：每個產業各看自己的大盤條件。規則見 goal80/protocol.md 的亥之五十八。

用法：python book_industry.py run 台股90|台股old|台股new|美股 | show
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
IND=sys.argv[1:];sys.argv=['book_samesector.py','_']
from book_samesector import groups_of
sys.argv=['book_lots.py','_']
from book_lots import *
T_=lambda v:f'{(np.asarray(v,float)>0).mean()*100:.1f}/{np.mean(v)*100:+.1f}' if len(v) else '—';W_=lambda v:(np.asarray(v,float)>0).mean()*100 if len(v) else np.nan
FOUR=['台股90','台股old','台股new','美股']
def runs(v):
    """每月數值的 (連續幾個月在 20 個月 EMA 之上, 15 個月以上的走勢結束後幾個月, 共幾個月)。"""
    e=None;n=run=0;gap=999;o=[]
    for x in v:
        if not np.isfinite(x):o.append((0,0,0));continue
        n+=1;e=x if e is None else e+(x-e)*2/21
        if n>=20 and x>e:run+=1;gap=min(gap+1,999)
        else:gap=0 if run>=15 else min(gap+1,999);run=0
        o.append((run,gap,n))
    return np.array(o)
def industry(p,me,g):
    """產業指數：成分股每月等額。回傳 {產業: (每個月底的狀態, 成分股數)}。"""
    P=p.last[:,me].astype(float);live=np.isfinite(p.c);seen=np.array([live[:,max(0,t-20):t+1].any(1) for t in me]).T;P=np.where(seen,P,np.nan);R=P[:,1:]/P[:,:-1]-1;R[np.abs(R)>1.5]=np.nan;o={}
    for k in sorted(set(g)):
        if k.startswith('獨立'):continue
        x=R[g==k];n=np.isfinite(x).sum(0);r=np.where(n>=5,np.nanmean(np.where(np.isfinite(x),x,np.nan),axis=0) if len(x) else np.nan,np.nan);f=int(np.argmax(n>=5)) if (n>=5).any() else len(n);v=np.full(len(me),np.nan)
        if f<len(n):v[f]=1.;v[f+1:]=np.cumprod(1+np.nan_to_num(r[f:]))
        o[k]=(runs(v),np.r_[0,n])
    return o
if __name__=='__main__':
    table();t0=time.time()
    if IND[0]=='run':
        nm=IND[1];p,we,A,good,last=setup(nm);g=groups_of(nm,p.codes);me=month_ends(p);S=industry(p,me,g);pos={t:k for k,t in enumerate(me)};known=np.array([not x.startswith('獨立') for x in g]);r=np.full_like(p.last,np.nan);r[:,1:]=p.last[:,1:]/p.last[:,:-1]-1;R=[]
        def top(i,t):s=pd.Series(-np.nanstd(r[i][:,t-59:t+1],axis=1)).rank(pct=True).to_numpy()+pd.Series(p.last[i,t]/np.nanmax(p.last[i][:,t-249:t+1],axis=1)).rank(pct=True).to_numpy();return i[np.argsort(-s,kind='stable')[:20]]
        for t in sorted(A):
            if t+961>=p.n:continue
            k=pos[t];fine={q for q,(s,n) in S.items() if s[k][2]>=20 and n[k]>=5 and s[k][0]<20 and s[k][1]>=10};i=np.flatnonzero(p.ok[:,t]&p.can[:,t+1]&known);a=i[[g[x] in fine for x in i]];w=we[t+1:t+963];L=min(962,p.n-1-t);d=dict(樣本=nm,月份=p.dates[t][:7],大盤允許=t in good,產業數=sum(1 for s,n in S.values() if s[k][2]>=20 and n[k]>=5),允許產業=len(fine),合格=len(i),產業合格=len(a))
            for lab,c in (('產業版',a),('不看產業',i)):
                if len(c)>=20:c=top(c,t);o,v=(np.asarray(x) for x in p.paths(c,np.full(20,t),L)[2:]);x,y,h=leave(v.mean(0),o.mean(0),w);d[lab]=COST(x);d[lab+'日']=y
            R.append(d)
        z=pd.DataFrame(R);z.to_pickle(cache/f'book_industry_{FOUR.index(nm)}.pkl');k=len(me)-1;q=pd.DataFrame([dict(產業=a,連續=int(s[k][0]),結束後=int(s[k][1]),月數=int(s[k][2]),檔數=int(n[k]),允許=bool(s[k][2]>=20 and n[k]>=5 and s[k][0]<20 and s[k][1]>=10)) for a,(s,n) in S.items()]).sort_values(['允許','連續'],ascending=[False,True]);q.to_csv(OUT/f'industry_now_{FOUR.index(nm)}.csv',index=False,encoding='utf-8-sig');print(nm,len(z),'月','已知產業的股票',int(known.sum()),'/',len(known),round(time.time()-t0),'秒');print(p.dates[me[k]],q.to_string(index=False)) if nm=='台股new' else None
    if IND[0]=='show':
        z=pd.concat([pd.read_pickle(cache/f'book_industry_{k}.pkl') for k in range(4)],ignore_index=True);z.to_csv(OUT/'industry.csv',index=False,encoding='utf-8-sig',float_format='%.4f');R=[]
        for ttl,m in (('大盤不允許',~z.大盤允許),('大盤允許',z.大盤允許)):
            for nm,x in [*((n,z[m&(z.樣本==n)]) for n in FOUR),('台股合計',z[m&(z.樣本!='美股')])]:
                b=x[x.產業版.notna()&x.不看產業.notna()];R.append(dict(範圍=ttl,樣本=nm,月份=len(x),產業版月份=len(b),產業版=T_(b.產業版) if len(b) else '—',同月不看產業=T_(b.不看產業) if len(b) else '—',全部月份不看產業=T_(x.不看產業.dropna()) if len(x) else '—',產業版最差=round(b.產業版.min()*100,1) if len(b) else None,虧損月=int((x.不看產業<=0).sum()),避開=int(((x.不看產業<=0)&(x.產業版.isna()|(x.產業版>0))).sum()),允許產業中位=x.允許產業.median()))
        t=pd.DataFrame(R);t.to_csv(OUT/'industry_summary.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False));x=z[~z.大盤允許];q=x[x.產業版.notna()&x.不看產業.notna()];a=q[q.樣本!='美股'];u=q[q.樣本=='美股'];w=x[(x.樣本!='美股')&(x.不看產業<=0)];c1=W_(a.產業版)>=85 and a.產業版.mean()>=.10 and W_(a.產業版)-W_(a.不看產業)>=3;c2=W_(u.產業版)>=85 and u.產業版.mean()>=.10 and W_(u.產業版)>=W_(u.不看產業);c3=(w.產業版.isna()|(w.產業版>0)).mean()>=.5;print('(a)',bool(c1),'(b)',bool(c2),'(c)',bool(c3),'通過',bool(c1 and c2 and c3));print('台股虧損月',' '.join(f"{r.月份}:{r.不看產業*100:.0f}→{'不買' if pd.isna(r.產業版) else f'{r.產業版*100:.0f}'}" for r in w.itertuples()))
