"""第五十六階段：全球多數市場都走過頭時不買。規則見 goal80/protocol.md 的亥之五十六。

用法：python book_global.py share | show | near | account
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
GL=sys.argv[1:];sys.argv=['book_etf.py','_']
from book_etf import *
def share(least=20):
    """每個月底，月收盤連續 least 個月以上在 20 個月 EMA 之上的市場比例。不到 8 個市場為 NaN。"""
    _,nm,_,S=world();R={}
    for m in pd.period_range('1970-01','2026-12',freq='M').astype(str):
        x=[int(S[k].run.loc[m]) for k in nm if m in S[k].index and S[k].index.get_loc(m)>=19];R[m]=(np.mean([v>=least for v in x]) if len(x)>=8 else np.nan,len(x))
    d=pd.DataFrame(R,index=['比例','市場數']).T;d['前月']=d.比例.shift(1);return d
def trades():
    """四個策略的每一筆：策略、組別、月份、報酬（小數）。"""
    o=[];b=pd.read_csv(OUT/'basket.csv',encoding='utf-8-sig');o.append(pd.DataFrame(dict(策略='甲 S1 籃',組=np.where(b.樣本.isin(ALL),'挑選','驗證'),名=b.樣本,月=b.月份,r=b.整籃)));e=pd.read_csv(OUT/'etf_basket.csv',encoding='utf-8-sig');e=e[e.國家籃.notna()];o.append(pd.DataFrame(dict(策略='乙 G1',組='ETF',名='ETF',月=e.月份,r=e.國家籃)));l=pd.read_csv(OUT/'etf_long.csv',encoding='utf-8-sig');l=l[l.籃.notna()];o.append(pd.DataFrame(dict(策略='乙 G1',組='指數',名='指數',月=l.月份,r=l.籃)));w=pd.read_csv(OUT/'e1_when.csv',encoding='utf-8-sig');o.append(pd.DataFrame(dict(策略='丙 E1',組='舊 9 個',名=w.市場,月=w.date.str[:7],r=w.r)));f=pd.read_csv(OUT/'fresh.csv',encoding='utf-8-sig');o.append(pd.DataFrame(dict(策略='丙 E1',組='新 21 個',名=f.指數,月=f.月.str[:7],r=f.E1/100)))
    for g,p in (('新 21 個','early_new.csv'),('舊 15 個','early_old.csv')):c=pd.read_csv(OUT/p,encoding='utf-8-sig');c=c[(c.進場=='甲')&c['整籃 S1 整套'].notna()];o.append(pd.DataFrame(dict(策略='丁 C1',組=g,名=c.指數,月=c.訊號.str[:7],r=c['整籃 S1 整套']/100)))
    return pd.concat(o,ignore_index=True)
def judge(z,col,cut):
    z=z[z[col].notna()].copy();z['擋']=z[col]>=cut;R=[]
    for (s,g),x in [*z.groupby(['策略','組'],sort=False),*(((k,'合計'),v) for k,v in z.groupby('策略',sort=False))]:
        a=x[~x.擋];b=x[x.擋];L=lambda v:(v.r<=0).mean()*100;r=dict(策略=s,組=g,原本=len(x),原結果=T_(x.r),留下=T_(a.r),擋下=T_(b.r),擋下數=len(b),保留=len(a)/len(x)*100,虧損減少=(1-L(a)/L(x))*100 if L(x) else 0)
        for t,lo,hi in (('1997–2000','1997','2001'),('2006–2008','2006','2009')):q=x[(x.月>=lo)&(x.月<hi)];u,v=q[~q.擋],q[q.擋];n=(q.r<=0).sum();r.update({t+'留':T_(u.r),t+'擋':T_(v.r),t+'虧損擋掉':(v.r<=0).sum()/n*100 if n else np.nan})
        r['a']=r['虧損減少']>=100/3 and a.r.mean()>=x.r.mean() and r['保留']>=70;r['b']=all(np.isnan(r[t+'虧損擋掉']) or r[t+'虧損擋掉']>=50 for t in ('1997–2000','2006–2008'));R.append(r)
    return pd.DataFrame(R)
if __name__=='__main__':
    table()
    if GL[0]=='share':
        d=pd.DataFrame({f'{k} 個月':share(k).比例 for k in (20,30,40)});d['市場數']=share().市場數;d=d[d.市場數>=8];d.to_csv(OUT/'global_share.csv',encoding='utf-8-sig',float_format='%.3f',index_label='月份');q=d[d.index.str[5:].isin(['03','06','09','12'])];print('每季底，連續 20／40 個月以上的比例');print(' '.join(f'{m}:{a*100:.0f}/{b*100:.0f}' for m,a,b in zip(q.index,q['20 個月'],q['40 個月'])));print('比例達 50% 的月份',' '.join(d.index[d['20 個月']>=.5]))
    if GL[0] in ('show','near'):
        z=trades();s={k:share(k).前月 for k in (20,30)}
        for k,v in s.items():z[f's{k}']=z.月.map(v)
        if GL[0]=='show':
            z.to_csv(OUT/'global.csv',index=False,encoding='utf-8-sig',float_format='%.4f');t=judge(z,'s20',.5);t.to_csv(OUT/'global_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(1).T.to_string());y=z[z.s20.notna()];g=pd.cut(y.s20,[-.01,.1,.2,.3,.4,.5,.6,1.01],right=False,labels=['<10%','10–20%','20–30%','30–40%','40–50%','50–60%','60%+']);print(y.groupby(['策略',g],observed=False).r.agg(n='size',結果=T_).unstack(0).to_string())
        else:
            o=[]
            for col,cut in (('s20',.4),('s20',.5),('s20',.6),('s30',.3),('s30',.4),('s30',.5)):t=judge(z,col,cut);t=t[t.組=='合計'];o.append(t.assign(條件=f'連續 {col[1:]} 個月以上達 {cut*100:.0f}%')[['條件','策略','原結果','留下','擋下','擋下數','保留','虧損減少','1997–2000虧損擋掉','2006–2008虧損擋掉']])
            t=pd.concat(o);t.to_csv(OUT/'global_near.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(1).to_string(index=False))
