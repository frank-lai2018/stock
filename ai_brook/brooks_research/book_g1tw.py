"""第五十七階段：G1 的台股掛牌版，換算新台幣。規則見 goal80/protocol.md 的亥之五十七。

用法：python book_g1tw.py run | near | etf | account
匯率為聯準會 H.10 每日資料，存在 cache/fx/h10_*.csv
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
GT=sys.argv[1:];sys.argv=['book_etf.py','_']
from book_etf import *
NINE={'標普 500':'美國','日經 225':'日本','上海':'上海','深圳':'深圳','恆生':'香港','印度':'印度','法國':'歐洲','越南':'越南','台股':'台灣'};LISTED={'台灣':['0050'],'美國':['00646'],'日本':['00661','00657'],'上海':['006207'],'深圳':['00639'],'香港':['00700'],'印度':['00652'],'歐洲':['00709'],'越南':['00885']}
def rate(c):s=pd.read_csv(cache/f'fx/h10_{c}.csv').drop_duplicates('date').set_index('date').fx;return s
def panel9():
    """9 個市場換算新台幣的收盤，補齊到平日日曆。回傳 日曆、名稱、價格。"""
    cal,nm,M,_=world();on=lambda s:s.reindex(sorted(set(s.index)|set(cal))).ffill().reindex(cal).to_numpy(float);ta=on(rate('ta'));eu=on(rate('eu'));fr=on(rate('fr'));late=cal>='1999';F={'標普 500':ta,'日經 225':ta/on(rate('ja')),'上海':ta/on(rate('ch')),'深圳':ta/on(rate('ch')),'恆生':ta/on(rate('hk')),'印度':ta/on(rate('in')),'法國':np.where(late&np.isfinite(eu),ta*eu,ta/fr*6.55957),'台股':np.ones(len(cal))};z=np.load(BOXE/'VNM.npz');g=z['c']>0;v=pd.Series(z['c'][g],index=pd.to_datetime(z['d'][g].astype(int).astype(str)).strftime('%Y-%m-%d'));v=v[~v.index.duplicated()];X=[]
    for k in NINE:
        x=on(v)*ta if k=='越南' else M[nm.index(k)]*F[k]
        if k!='越南':x[~np.isfinite(F[k])]=np.nan
        X.append(x)
    return cal,list(NINE.values()),np.array(X)
def states(cal,X):
    S=[]
    for x in X:f=int(np.argmax(np.isfinite(x)));st=months(cal[f:],x[f:]);st.index=st.index.str[:7];S.append(st)
    return S
def pick9(X,S,t,m,top=3,need=2,free=False):
    """t 月底收盤後的名單。free 為真時不看大盤條件。"""
    C=[q for q in range(len(X)) if t>=250 and np.isfinite(X[q,t-250]) and m in S[q].index and S[q].index.get_loc(m)>=19 and (free or S[q].run.loc[m]<20 and S[q].gap15.loc[m]>=10)];return s1_rank(X,C,t)[:top].tolist() if len(C)>=need else [],len(C)
def baskets9(cal,X,S,first='1991',top=3,need=2,free=False):
    n=len(cal);we=week_end(cal);mo=pd.Series(cal).str[:7].to_numpy();me=np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]);R=[];K={}
    for t in me:
        if cal[t]<first or t+3>=n:continue
        c,k=pick9(X,S,t,mo[t],top,need,free);r=dict(月份=mo[t],允許=k)
        if c:
            B=(X[c,t+1:t+963]/X[c,t][:,None]).mean(0);x,d,h=leave(B,B,we[t+1:t+1+len(B)]);K[t]=(B,B)
            if t+961<n:r.update(籃=COST(x),日=d,深=B[:d].min()-1,名單=c)
        R.append(r)
    return pd.DataFrame(R),K,we
era=lambda z:[('全部 1991–2023',z),('1991–2002',z[z.月份<'2003']),('2003–2023',z[z.月份>='2003'])]
if __name__=='__main__':
    table()
    if GT[0] in ('run','near','account'):cal,nm,X=panel9();S=states(cal,X)
    if GT[0]=='run':
        z,_,_=baskets9(cal,X,S);z['名單']=z.名單.map(lambda c:' '.join(nm[q] for q in c) if isinstance(c,list) else '');z.to_csv(OUT/'g1tw.csv',index=False,encoding='utf-8-sig',float_format='%.4f');x=z[z.籃.notna()];y,_,_=baskets9(cal,X,S,free=True);y=y[y.籃.notna()];ok=True
        for k,v in era(x):print(k,'籃',len(v),T_(v.籃),'最差',round(v.籃.min()*100,1),'日',round(v.日.mean()),'深中位',round(v.深.median()*100,1),'｜不看條件',T_(dict(era(y))[k].籃));ok&=W_(v.籃)>=(85 if k[:2]=='全部' else 80)
        print('通過',bool(ok and x.籃.mean()>=.10),'可買月份',len(x),'/',int((z.月份<=x.月份.max()).sum()));print(' '.join(f'{k}:{W_(v.籃):.0f}/{v.籃.mean()*100:+.0f}({len(v)})' for k,v in x.groupby(x.月份.str[:4])));print('虧損',' '.join(f'{a.月份}:{a.籃*100:.0f}' for a in x[x.籃<=0].itertuples()));t=len(cal)-1
        print('目前',cal[-1],'｜'.join(f'{nm[q]} 連續{int(S[q].run.iloc[-1])} 結束後{int(S[q].gap15.iloc[-1])}' for q in range(9)));print('近三個月底名單',z.tail(3)[['月份','允許','名單']].to_string(index=False))
    if GT[0]=='near':
        o=[]
        for top,need in ((1,1),(2,2),(3,1),(3,2),(3,3),(5,2),(5,3)):
            z,_,_=baskets9(cal,X,S,top=top,need=need);x=z[z.籃.notna()];o.append(dict(最多=top,至少=need,籃=len(x),**{k:T_(v.籃) for k,v in era(x)},最差=round(x.籃.min()*100,1)))
        t=pd.DataFrame(o);t.to_csv(OUT/'g1tw_near.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False))
    if GT[0]=='etf':
        # 實際 ETF：資料庫還原價，以大盤交易日為準（0050 在 2025 年 6 月分割停牌 5 天）。市場條件與排名都用 ETF 自己的價格
        from goal_h2_etf import etf
        D=pd.read_csv(cache/'index_1997.csv').trade_date.to_numpy(str);D=D[D>='2010'];nm=list(LISTED);C=np.full((9,len(D)),np.nan);O=C.copy()
        for q,k in enumerate(nm):
            for code in LISTED[k]:
                e=etf(code).drop_duplicates('d').set_index('d');c=e.c.reindex(D).to_numpy(float);o=e.o.reindex(D).to_numpy(float)
                if code!=LISTED[k][0]:j=np.isfinite(C[q])&np.isfinite(c);f=C[q][j][0]/c[j][0];c,o=c*f,o*f
                w=~np.isfinite(C[q]);C[q][w]=c[w];O[q][w]=o[w]
        live=np.isfinite(C);L=pd.DataFrame(C.T).ffill().to_numpy().T;S=states(D,L);we=week_end(D);mo=pd.Series(D).str[:7].to_numpy();me=np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]);R=[]
        for t in me:
            if D[t]<'2012' or t+3>=len(D):continue
            c,k=pick9(L,S,t,mo[t]);r=dict(月份=mo[t],允許=k,名單=' '.join(nm[q] for q in c))
            if c:
                o=np.where(np.isfinite(O[c,t+1:]),O[c,t+1:],L[c,t+1:]);e=O[c,t+1][:,None];e=np.where(np.isfinite(e),e,L[c,t][:,None]);B,P=(L[c,t+1:]/e).mean(0)[:962],(o/e).mean(0)[:962];x,d,h=leave(B,P,we[t+1:t+1+len(B)]);r.update(籃=COST(x),日=d,結束=h!=4)
            R.append(r)
        z=pd.DataFrame(R);z.to_csv(OUT/'g1tw_etf.csv',index=False,encoding='utf-8-sig',float_format='%.4f');x=z[z.籃.notna()];y=x[x.結束.astype(bool)];print('有名單的月份',len(x),'已結束',len(y),T_(y.籃),'未結束',len(x)-len(y),T_(x[~x.結束.astype(bool)].籃));print(x[['月份','名單','籃','日','結束']].assign(籃=(x.籃*100).round(1)).to_string(index=False));t=len(D)-1;c,k=pick9(L,S,t,mo[t]);print('目前',D[-1],'允許',k,'名單',[nm[q] for q in c]);print(pd.DataFrame(dict(市場=nm,代號=[' '.join(LISTED[k]) for k in nm],連續=[int(s.run.iloc[-1]) for s in S],結束後=[int(s.gap15.iloc[-1]) for s in S],資料月數=[len(s) for s in S],起=[D[np.argmax(v)] for v in live])).to_string(index=False))
    if GT[0]=='account':
        z,K,we=baskets9(cal,X,S);E=sorted(K);last=len(cal)-1;R=[];tw=nm.index('台灣');us=nm.index('美國')
        for a,b in (('1991','2026-12-22'),('2003','2026-12-22')):
            e=[t for t in E if cal[t]>=a]
            for s in e[:12:3]:
                y=(pd.Timestamp(cal[last])-pd.Timestamp(cal[s])).days/365.25;nav,k=solo(K,we,last,s,E);R.append(dict(期間=a+' 年起',做法='G1 台股掛牌版',起始=cal[s][:7],**dict(zip(('年化','回撤'),quality(nav,y))),籃數=k))
                for q,lab in ((tw,'一直持有加權指數'),(us,'一直持有標普 500，新台幣')):R.append(dict(期間=a+' 年起',做法=lab,起始=cal[s][:7],**dict(zip(('年化','回撤'),quality(X[q,s:]/X[q,s],y)))))
        t=pd.DataFrame(R);t.to_csv(OUT/'g1tw_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.groupby(['期間','做法'],sort=False)[['年化','回撤','籃數']].mean().round(1).to_string())
        x=pd.read_csv(OUT/'g1tw.csv',encoding='utf-8-sig');x=x[x.籃.notna()];x['檔']=x.名單.str.split().str.len();x['中國']=x.名單.str.contains('上海|深圳');print(x.groupby('檔').籃.agg(['size',T_]).to_string());print(x.groupby('中國').籃.agg(['size',T_]).to_string());print(x[x.月份<'2003'].groupby('檔').籃.agg(['size',T_]).to_string())
