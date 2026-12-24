"""第六十四階段：移動停利（獲利回吐一半才賣）用另外三組資料再檢驗。規則見 goal80/protocol.md 的亥之六十四。

用法：python book_trail2.py run
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
T2=sys.argv[1:];sys.argv=['book_trail.py','_']
from book_trail import *
TWO=['甲 現行','丁 移動停利，回吐二分之一']
def index_sets():
    """21 個沒用過的指數，每個一組：符合 S1 大盤條件的月底買該指數。"""
    from book_early import series8
    for nm,(s,_,_) in series8().items():
        if s is None or len(s)<2500:continue
        v=s.to_numpy(float);d=s.index.to_numpy(str);st=months(d,v);st.index=st.index.str[:7];st=st[~st.index.duplicated(keep='last')];mo=pd.Series(d).str[:7].to_numpy();K={}
        for t in np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]):
            if t+3<len(v) and mo[t] in st.index and st.index.get_loc(mo[t])>=19 and st.run.loc[mo[t]]<20 and st.gap15.loc[mo[t]]>=10:q=v[t+1:t+963]/v[t];K[int(t)]=(q,q)
        yield nm,dict(K=K,dates=d,last=len(v)-1)
def sets():
    yield '一 21 個指數',list(index_sets())
    U=pd.read_pickle(cache/'book_etf_long.pkl');yield '二 34 個指數的國家籃',[('國家籃',dict(K=U['K'],dates=U['dates'],last=len(U['dates'])-1))]
    from book_g1tw import panel9,states,baskets9
    cal,nm,X=panel9();z,K,_=baskets9(cal,X,states(cal,X));yield '三 G1 台股掛牌版',[('台幣',dict(K=K,dates=cal,last=len(cal)-1))]
if __name__=='__main__':
    table();R=[];A_=[]
    for lab,S in sets():
        for nm,z in S:
            n=len(z['dates']);E=sorted(z['K']);good=set(E);starts=E[:12:3]
            for t in E:
                if t+961<n:R.append(dict(資料=lab,名稱=nm,月份=z['dates'][t][:7],**{k:sum(w*COST(x) for w,_,x in parts(*z['K'][t],k)) for k in TWO},**{k[0]+'日':sum(w*d for w,d,_ in parts(*z['K'][t],k)) for k in TWO}))
            for k in TWO:
                for s in starts:nav,c=account_(z,good,s,k);y=(pd.Timestamp(z['dates'][z['last']])-pd.Timestamp(z['dates'][s])).days/365.25;A_.append(dict(資料=lab,名稱=nm,做法=k,起始=z['dates'][s][:7],**dict(zip(('年化','回撤'),quality(nav,y))),籃數=c))
    r=pd.DataFrame(R);a=pd.DataFrame(A_);r.to_csv(OUT/'trail2.csv',index=False,encoding='utf-8-sig',float_format='%.4f');a.to_csv(OUT/'trail2_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=a.groupby(['資料','名稱','做法'],sort=False)[['年化','回撤']].mean();rows=[];ok=True
    for lab in r.資料.unique():
        x=r[r.資料==lab];q={k:g.loc[lab].xs(k,level='做法').mean() for k in TWO}
        for k in TWO:rows.append(dict(資料=lab,做法=k,筆=len(x),獲利=W_(x[k]),平均=x[k].mean()*100,中位=x[k].median()*100,最差=x[k].min()*100,賺一成=(x[k]>=.1).mean()*100,日=x[k[0]+'日'].mean(),年化=q[k].年化,回撤=q[k].回撤))
        b,d=rows[-2:];p=d['獲利']>=b['獲利']-.5 and d['平均']>=b['平均']+1 and d['年化']>=b['年化']-1e-9 and d['回撤']>=b['回撤']-1;ok&=p;d['通過']=p
    t=pd.DataFrame(rows);t.to_csv(OUT/'trail2_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(2).to_string(index=False));print('三組全部通過',ok);d=(g.xs(TWO[1],level='做法')-g.xs(TWO[0],level='做法')).年化;print('年化較高的指數',int((d.iloc[:-2]>0).sum()),'/',len(d)-2,d.round(1).to_dict())
