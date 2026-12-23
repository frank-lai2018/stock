"""第五十三階段：整籃版的大盤條件，放寬走勢長度、加上過熱。規則見 goal80/protocol.md 的亥之五十三。

用法：python book_heat.py show | near
需要先有 book_crate.py save 的 17 個檔案與 book_fresh.py run 的結果
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
HT=sys.argv[1:];sys.argv=['book_crate.py','_']
from book_crate import *
sys.argv=['book_early.py','_']
from book_early import series8
sys.argv=['book_touch.py','_']
from book_touch import indexes
OWN_IX={'日本':'日經 225','英國':'英國富時 100','歐陸':'德國 DAX','香港':'恆生','澳洲':'澳洲','加拿大':'加拿大','韓國':'韓國綜合','印度':'印度','東南亞':'新加坡','拉丁美洲':'巴西','北歐':'瑞典','美股':'標普 500','美國中型':'標普 500','美國小型':'標普 500'}
def heat(s,days=1200,least=700):
    """收盤高出近 days 個交易日平均的程度。資料不到 least 日為 NaN。"""
    return s/s.rolling(days,min_periods=least).mean()-1
def rules(run,gap,hot,top=30,wait=5):
    a=(run<20)&(gap>=10);b=(run<top)&(gap>=wait);c=~hot;return {'甲 現行':a,'乙 放寬':b,'丙 放寬、不過熱':b&c,'丁 現行、不過熱':a&c,'戊 只看不過熱':c}
def baskets():
    """17 個樣本每個月底的整籃結果，加上走勢長度與過熱程度。"""
    I=indexes();R=[]
    for nm in SIX:
        z=load_(nm);we=z['we'];n=len(z['dates']);s=I[OWN_IX.get(nm,'台股')];h=heat(s);h=h.reindex(sorted(set(h.index)|set(z['dates']))).ffill().reindex(z['dates']).to_numpy()
        for r in z['m'].itertuples():
            x=dict(樣本=nm,t=r.t,月份=r.date[:7],run=r.run,gap=r.gap,heat=h[r.t],整籃=np.nan)
            if r.t+961<n:B,O=z['K'][r.t];v,d,_=leave(B,O,we[r.t+1:r.t+1+len(B)]);x['整籃']=COST(v)
            R.append(x)
    return pd.DataFrame(R)
def fresh_():
    """21 個新指數每個月底：走勢長度、過熱程度、買指數用 S1 出場。"""
    f=pd.read_csv(OUT/'fresh.csv',encoding='utf-8-sig');R=[]
    for nm,(s,_,_) in series8().items():
        if s is None or len(s)<2500:continue
        st=months(s.index.to_numpy(str),s.to_numpy(float));h=heat(s);x=f[f.指數==nm];q=st[~st.index.duplicated()].reindex(x.月);R.append(x.assign(run=q.run.to_numpy(),gap=q.gap15.to_numpy(),heat=h.reindex(x.月).to_numpy()))
    return pd.concat(R,ignore_index=True)
def accounts(z,pick):
    """一次一籃、全部資金的帳戶。pick 為 {樣本: 允許的 t}。"""
    o=[]
    for nm in SIX:
        q=load_(nm);K={t:{20:v} for t,v in q['K'].items()};E=sorted(K);mon={t:int(q['dates'][t][:4])*12+int(q['dates'][t][5:7]) for t in E};last=q['last'];r=[]
        for s in [t for t in E if t<last][:12:3]:nav,use,done=account(K,q['we'],E,pick[nm],mon,last,s,1,20,1);y=(pd.Timestamp(q['dates'][last])-pd.Timestamp(q['dates'][s])).days/365.25;r.append((*quality(nav,y),use.mean()*100))
        o.append((nm,*np.mean(r,axis=0)))
    return pd.DataFrame(o,columns=['樣本','年化','回撤','投入']).set_index('樣本')
def judge(z,f,HOT=.45,top=30,wait=5):
    R=[];hot=z.heat>=HOT;A=rules(z.run,z.gap,hot,top,wait);F=rules(f.run,f.gap,f.heat>=HOT,top,wait)
    for k in A:
        x=z[A[k]&z.整籃.notna()];a,b=x[x.樣本.isin(ALL)].整籃,x[x.樣本.isin(NEW7)].整籃;y=f.S1[F[k]]/100;g=accounts(z,{nm:set(z.t[A[k]&(z.樣本==nm)]) for nm in SIX});R.append(dict(條件=k,籃=len(x),挑選=T_(a),驗證=T_(b),台股=T_(x[x.樣本.str[:2]=='台股'].整籃),新指數月份=len(y),新指數=T_(y),年化=g.年化.mean(),回撤=g.回撤.mean(),投入=g.投入.mean(),_a=min(W_(a),W_(b)),_m=min(a.mean(),b.mean()),_w=W_(y),_r=y.mean(),台股帳戶='、'.join(f'{g.年化[n]:.1f}/{g.回撤[n]:.1f}' for n in ('台股90','台股old','台股new'))))
    t=pd.DataFrame(R);b=t.iloc[0];t['比']=t.年化/t.回撤.abs();t['a']=(t._a>=90)&(t._m>=.12);t['b']=(t._w>=b._w-1e-9)&(t._r>=b._r-.005);t['c']=(t.年化>=b.年化-1e-9)&(t.回撤>=b.回撤-1);t['通過']=t.a&t.b&t.c;return t
if __name__=='__main__':
    table();z=baskets();f=fresh_();S_=lambda t:t.drop(columns=[c for c in t if c[0]=='_']).round(2).to_string(index=False)
    if HT[0]=='show':
        z.to_csv(OUT/'heat.csv',index=False,encoding='utf-8-sig',float_format='%.4f');t=judge(z,f);t.drop(columns=[c for c in t if c[0]=='_']).to_csv(OUT/'heat_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(S_(t));B=[-9,0,.15,.30,.45,.60,9];L=['低於均價','0–15%','15–30%','30–45%','45–60%','60% 以上'];q=z[z.整籃.notna()];print('\n17 個樣本，整籃');g=pd.DataFrame(dict(籃=q.groupby(pd.cut(q.heat,B,labels=L,right=False),observed=False).size(),全部=q.groupby(pd.cut(q.heat,B,labels=L,right=False),observed=False).整籃.apply(T_)));c=pd.cut(f.heat,B,labels=L,right=False);g['新指數月份']=f.groupby(c,observed=False).size();g['新指數 S1']=(f.S1/100).groupby(c,observed=False).apply(T_);g['新指數 E1']=(f.E1/100).groupby(c,observed=False).apply(T_);print(g.to_string());g.reset_index(names='高出五年均價').to_csv(OUT/'heat_groups.csv',index=False,encoding='utf-8-sig')
        k=(f.run>=20)&(f.run<30);print('\n新指數 20–29 個月：過熱',T_(f.S1[k&(f.heat>=.45)]/100),int((k&(f.heat>=.45)).sum()),'不過熱',T_(f.S1[k&~(f.heat>=.45)]/100),int((k&~(f.heat>=.45)).sum()));k=(f.run<20)&(f.gap>=5)&(f.gap<10);print('新指數 結束後 5–9 個月',T_(f.S1[k]/100),int(k.sum()));k=(f.run<20)&(f.gap<5);print('新指數 結束後 0–4 個月',T_(f.S1[k]/100),int(k.sum()))
    if HT[0]=='near':
        o=[]
        for H in (.30,.45,.60):
            for w in (3,5,8):t=judge(z,f,H,30,w);o.append(t[t.條件.isin(['丙 放寬、不過熱']+(['丁 現行、不過熱'] if w==5 else []))].assign(過熱=H,等待=w))
        t=pd.concat(o);t.drop(columns=[c for c in t if c[0]=='_']).to_csv(OUT/'heat_near.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(S_(t))
