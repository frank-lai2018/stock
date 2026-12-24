"""第六十七階段：整籃改為不停損之後，大盤條件重新檢驗。規則見 goal80/protocol.md 的亥之六十七。

用法：python book_gate2.py run
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
G2=sys.argv[1:];sys.argv=['book_wait.py','_']
from book_wait import *
FULL=list(LOTS)[0]
def rules2(run,gap,hot):
    a=(run<20)&(gap>=10);b=(run<30)&(gap>=5);c=~hot;return {'甲 現行':a,'乙 放寬':b,'丙 放寬、不過熱':b&c,'丁 現行、不過熱':a&c,'戊 只看不過熱':c,'己 不看條件':run>=0}
if __name__=='__main__':
    table();r=pd.read_csv(OUT/'scale.csv',encoding='utf-8-sig');f=pd.read_csv(OUT/'wait_index.csv',encoding='utf-8-sig');new=f[f.資料.str[0]=='一'];old=f[f.資料.str[0]=='二'];H=pd.read_csv(OUT/'heat.csv',encoding='utf-8-sig').set_index(['樣本','月份']).heat;P=rules2(r.連續,r.結束後,r.過熱>=.45);I=rules2(new.連續,new.結束後,new.過熱>=.45);J=rules2(old.連續,old.結束後,old.過熱>=.45);acc=[]
    for nm in SIX:
        z=load_(nm);m=z['m'];h=np.array([H.get((nm,d[:7]),np.nan) for d in m.date]);W=rules2(m.run,m.gap,pd.Series(h,index=m.index)>=.45);starts=[t for t in sorted(z['K']) if t<z['last']][:12:3]
        for k,v in W.items():
            for s in starts:nav,_=account3(z,set(m.t[v]),s,'甲');y=(pd.Timestamp(z['dates'][z['last']])-pd.Timestamp(z['dates'][s])).days/365.25;acc.append(dict(樣本=nm,條件=k,起始=z['dates'][s][:7],**dict(zip(('年化','回撤'),quality(nav,y)))))
    a=pd.DataFrame(acc);a.to_csv(OUT/'gate2_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=a.groupby(['樣本','條件'],sort=False)[['年化','回撤']].mean();rows=[]
    for k in P:
        x=r[P[k]];p,q=x[x.樣本.isin(ALL)][FULL],x[x.樣本.isin(NEW7)][FULL];y=new[I[k]][FULL];o=old[J[k]][FULL];w=g.xs(k,level='條件').mean();t=g.xs(k,level='條件');rows.append(dict(條件=k,籃=len(x),挑選=T_(p),驗證=T_(q),台股=T_(x[x.樣本.str[:2]=='台股'][FULL]),最差=round(x[FULL].min()*100,1),新指數=T_(y),新指數筆=len(y),舊指數=T_(o),年化=w.年化,回撤=w.回撤,比=w.年化/abs(w.回撤),台股帳戶='、'.join(f'{t.年化[n]:.1f}/{t.回撤[n]:.1f}' for n in ('台股90','台股old','台股new')),_a=min(W_(p),W_(q))>=90 and min(p.mean(),q.mean())>=.12,_w=W_(y),_m=y.mean()))
    t=pd.DataFrame(rows);b=t.iloc[0];t['a']=t._a;t['b']=(t._w>=b._w-1e-9)&(t._m>=b._m-.005);t['c']=(t.年化>=b.年化-1e-9)&(t.回撤>=b.回撤-1);t['通過']=t.a&t.b&t.c&(t.條件!=b.條件);t=t.drop(columns=['_a','_w','_m']);t.to_csv(OUT/'gate2.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(2).T.to_string())
