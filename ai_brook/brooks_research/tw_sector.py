"""第八十四階段：台股各族群的漲跌特性。規則見 goal80/protocol.md 的亥之八十四。

用法：python tw_sector.py run
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
sys.argv=['x.py','_']
from book_bar import *
from tw_group import *
OUT=Path(__file__).resolve().parent/'goal80';TW=['台股90','台股old','台股new'];ERA=[('1993–2000','1993','2001'),('2001–2007','2001','2008'),('2008–2015','2008','2016'),('2016–2019','2016','2020'),('2020–2025','2020','2026')];UP=(.2,.3,.5,1.);DN=(.2,.3)
def month_last(p):m=pd.Series(p.dates).str[:7];return np.flatnonzero(m.ne(m.shift(-1)))
if __name__=='__main__':
    table();t0=time.time();R=[]
    for nm in TW:
        p=panel(nm);g=groups(p.codes);u=industries(p.codes)
        for t in month_last(p):
            if not p.use[t] or t+241>=p.n:continue
            i=np.flatnonzero(p.ok[:,t]&p.can[:,t+1])
            if len(i)<20:continue
            x=p.last[i][:,t+1:t+241].astype(float)/p.o[i,t+1][:,None].astype(float);d=pd.DataFrame(dict(月份=p.dates[t][:7],族群=g[i],產業=u[i],r=x[:,-1]-1))
            for w in (120,240):
                a,b=np.nanmax(x[:,:w],1),np.nanmin(x[:,:w],1)
                for k in UP:d[f'漲{k*100:.0f}_{w}']=a>=1+k
                for k in DN:d[f'跌{k*100:.0f}_{w}']=b<=1-k
            d['前一成']=d.r>=d.r.quantile(.9);R.append(d)
    z=pd.concat(R,ignore_index=True);z['時期']=[next(e for e,a,b in ERA if a<=m<b) for m in z.月份];V=[c for c in z if '_' in c];z['電子合計']=z.族群.isin(['半導體','其他電子']);out=[]
    for lab,m in [(k,z.族群==k) for k in GROUP]+[('電子（含半導體）',z.電子合計),('全部',np.ones(len(z),bool))]:
        q=z[m].groupby(['時期','月份']);n=q.size();s=q[V].mean()*100;s['中位']=q.r.median()*100;s['平均']=q.r.mean()*100;s['檔數']=n;all_=z.groupby(['時期','月份']);share=(n/all_.size());top=z[m&z.前一成].groupby(['時期','月份']).size().reindex(n.index).fillna(0)/z[z.前一成].groupby(['時期','月份']).size();s=s[n>=5];a=s.groupby('時期').mean();a['主流倍數']=(top.groupby('時期').sum()/share.groupby('時期').sum());a.loc['合計']=[*s.mean(),top.sum()/share.sum()];a['月份數']=[*s.groupby('時期').size(),len(s)];a.insert(0,'族群',lab);out.append(a.reset_index())
    t=pd.concat(out,ignore_index=True);t.to_csv(OUT/'tw_sector.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
    for c in ('漲50_240','漲30_120','漲100_240','跌30_240','中位','平均','主流倍數','檔數'):print('\n',c);print(t.pivot(index='族群',columns='時期',values=c).reindex(['電子（含半導體）',*GROUP,'全部'])[[e for e,_,_ in ERA]+['合計']].round(2 if c=='主流倍數' else 1).to_string())
    q=z.groupby(['時期','產業']).agg(檔月=('r','size'),漲50=('漲50_240',lambda v:v.mean()*100),中位=('r',lambda v:v.median()*100)).reset_index();q=q[q.檔月>=150];q.to_csv(OUT/'tw_sector_industry.csv',index=False,encoding='utf-8-sig',float_format='%.1f')
    for e,_,_ in ERA:x=q[q.時期==e].sort_values('漲50',ascending=False);print('\n',e,'240 日內曾漲五成的比例，最高：','、'.join(f'{a} {b:.0f}%' for a,b in zip(x.產業[:7],x.漲50[:7])),'｜最低：','、'.join(f'{a} {b:.0f}%' for a,b in zip(x.產業[-5:],x.漲50[-5:])))
    print(round(time.time()-t0),'秒')
