"""第四十九階段：E1 與 S1 大盤條件，在 21 個沒用過的指數。規則見 goal80/protocol.md 的亥之四十九。

用法：python book_fresh.py run | show
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
FRE=sys.argv[1:];sys.argv=['book_early.py','_']
from book_early import *
from book_us import crash
from goal_steps import play as one_step,CURVES,LIMIT
if __name__=='__main__':
    table()
    if FRE[0]=='run':
        R=[]
        for nm,(s,_,_) in series8().items():
            if s is None or len(s)<2500:continue
            v=s.to_numpy(float);d=s.index.to_numpy(str);no=crash(v);st=months(d,v);st.index=st.index.str[:7];mo=pd.Series(d).str[:7].to_numpy();me=np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False])
            for k,t in enumerate(me):
                if k<19 or t<250 or t+LIMIT>=len(v):continue
                x=st.loc[d[t][:7]];q=v[t+1:t+LIMIT+1][None]/v[t];r,n,u,_=one_step(q,q,np.c_[1.,q[:,:-1]],q,CURVES['乙'],np.where(no[t+1:t+LIMIT+1],0.,.15));a=value(s,int(t));R.append(dict(指數=nm,月=d[t],連續=int(x.run),可買=bool(x.run<20 and x.gap15>=10),E1=r[0]*100,E1日=int(n[0]),加碼=int(u[0]==2),E1深=(q[0,:n[0]].min()-1)*100,**{'S1':a[N4[3]],'漲30':a[N4[1]]}))
        z=pd.DataFrame(R);z.to_csv(OUT/'fresh.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(len(z),z.指數.nunique())
    z=pd.read_csv(OUT/'fresh.csv',encoding='utf-8-sig');f=lambda v:f'{(v>0).mean()*100:.1f}/{v.mean():+.1f}' if len(v) else '—';rows=[]
    for nm,x in [*z.groupby('指數',sort=False),('合計',z)]:a,b=x[x.可買],x[~x.可買];rows.append(dict(指數=nm,起=x.月.iloc[0][:7] if nm!='合計' else '',月份=len(x),E1=f(x.E1),E1最差=round(x.E1.min(),1),S1允許=f(a.S1),允許月份=len(a),S1不允許=f(b.S1),不允許月份=len(b)))
    t=pd.DataFrame(rows);t.to_csv(OUT/'fresh_summary.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False));w=lambda v:(v>0).mean()*100;g=z.groupby('指數').E1.agg(w);a,b=z[z.可買].S1,z[~z.可買].S1
    print('E1 標準',w(z.E1)>=85,z.E1.mean()>=10,'達八成的指數',int((g>=80).sum()),'/',len(g),'通過',bool(w(z.E1)>=85 and z.E1.mean()>=10 and (g>=80).mean()>=.75));print('S1 大盤條件標準',w(a)>=80,a.mean()>=10,round(w(a)-w(b),1),'通過',bool(w(a)>=80 and a.mean()>=10 and w(a)-w(b)>=5))
    y=z.assign(年=z.月.str[:4]).groupby('年');print('各年 E1',' '.join(f'{k}:{w(v.E1):.0f}' for k,v in y));print('各年 S1 允許',' '.join(f'{k}:{w(v.S1[v.可買]):.0f}({int(v.可買.sum())})' for k,v in y if v.可買.any()));print('E1 平均天數',round(z.E1日.mean()),'加碼',round(z.加碼.mean()*100,1),'虧損平均',round(z.E1[z.E1<=0].mean(),1),'最差',z.nsmallest(3,'E1')[['指數','月','E1']].to_dict('records'))
