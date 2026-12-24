"""第四十三階段：低波動投資組合與低波動 ETF。規則見 goal80/protocol.md 的亥之四十三。

用法：python book_lowvol.py us | tw
美國資料為 French 資料庫的 Portfolios_Formed_on_VAR 與 F-F_Research_Data_Factors，存在 cache/french/，含已下市公司
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
LV=sys.argv[1:];sys.argv=['book_now.py','_']
from book_now import *
from goal_h2_etf import etf
from goal_steps import play as one_step,CURVES,LIMIT,dips
FR=cache/'french';E1M=np.r_[np.full(6,.30),np.full(6,.20),np.full(6,.15),np.full(28,.10)];S1M=np.r_[np.full(6,.30),np.full(6,.25),np.full(12,.20),np.full(22,.15)]
def french():
    """每月報酬：全市場、低波動一組、高波動一組（市值加權），以及低波動等權。"""
    L=[x for x in (FR/'Portfolios_Formed_on_VAR.txt').read_text(encoding='utf-8').splitlines() if x.strip()]
    def block(head):
        k=next(n for n,x in enumerate(L) if x.strip().startswith(head));c=[x.strip() for x in L[k+1].split(',')][1:];o={}
        for x in L[k+2:]:
            q=[v.strip() for v in x.split(',')]
            if not (q[0].isdigit() and len(q[0])==6):break
            o[q[0]]=[float(v) for v in q[1:]]
        return pd.DataFrame(o,index=c).T
    v,e=block('Value Weighted Returns -- Monthly'),block('Equal Weighted Returns -- Monthly');F={}
    for x in (FR/'F-F_Research_Data_Factors.txt').read_text(encoding='utf-8').splitlines():
        q=[y.strip() for y in x.split(',')]
        if q[0].isdigit() and len(q[0])==6:F[q[0]]=float(q[1])+float(q[4])
    d=pd.DataFrame({'全市場':pd.Series(F),'低波動':v['Lo 20'],'高波動':v['Hi 20'],'低波動等權':e['Lo 20'],'低波動十分之一':v['Lo 10']}).dropna();assert (d>-99).all().all();return d/100
def e1_month(r,t):
    """月線版 E1：先買一半，月底市值跌到 85% 以下再買一半。回傳 淨報酬、幾個月、是否加碼、途中最低。"""
    v=np.cumprod(1+r[t+1:t+47]);avg=1.;add=False;low=1.
    for k,x in enumerate(v):
        low=min(low,x);G=avg*(1+E1M[k])
        if x>=G:return COST(1+E1M[k]),k+1,add,low-1
        if not add and x<=.85:add=True;avg=2/(1+1/x)
    return COST(v[-1]/avg),len(v),add,low-1
def s1_month(r,t):
    """月線版 S1：一次買足，月底市值低於 60% 就賣。"""
    v=np.cumprod(1+r[t+1:t+47]);low=1.
    for k,x in enumerate(v):
        low=min(low,x)
        if x>=1+S1M[k]:return COST(1+S1M[k]),k+1,False,low-1
        if x<=.6:return COST(x),k+1,True,low-1
    return COST(v[-1]),len(v),False,low-1
if __name__=='__main__':
    table()
    if LV[0]=='us':
        d=french();m=d.index.to_numpy(str);T=range(0,len(d)-46);out=[]
        for c in d.columns:
            r=d[c].to_numpy()
            for nm,f in (('E1',e1_month),('S1',s1_month)):
                for t in T:a,k,b,l=f(r,t);out.append((c,nm,m[t],a,k,b,l))
        z=pd.DataFrame(out,columns=['組合','出場','月份','r','k','flag','low']);z['w']=z.r>0;z.to_csv(OUT/'lowvol_us.csv',index=False,encoding='utf-8-sig',float_format='%.4f');f=lambda x:pd.Series(dict(次數=len(x),勝率=x.w.mean()*100,每筆=x.r.mean()*100,虧損平均=x.r[x.r<=0].mean()*100,最差=x.r.min()*100,最差月份=x.月份[x.r.idxmin()],平均月數=x.k.mean(),加碼或停損=x.flag.mean()*100,途中最深中位=x.low.median()*100,途中跌逾30=(x.low<=-.3).mean()*100));print(m[0],m[-1],len(d),'個月');print(z.groupby(['出場','組合'],sort=False).apply(f,include_groups=False).to_string(float_format=lambda v:f'{v:.1f}'))
        z['期']=pd.cut(z.月份.str[:4].astype(int),[1900,1979,1999,2009,2100],labels=['1963–79','1980–99','2000–09','2010–22']);print(z[z.出場=='E1'].groupby(['期','組合'],observed=True).apply(lambda x:f'{x.w.mean()*100:.1f}/{x.r.mean()*100:+.1f}',include_groups=False).unstack().to_string());y=(1+d).prod()**(12/len(d))-1;q=(1+d).cumprod();print('一直持有 年化',(y*100).round(1).to_dict(),'最大回撤',((q/q.cummax()-1).min()*100).round(1).to_dict())
        x=z[(z.出場=='E1')&(z.r<=0)];print('E1 虧損的進場年份',{c:g.月份.str[:4].value_counts().sort_index().to_dict() for c,g in x[x.組合.isin(['全市場','低波動'])].groupby('組合')})
    if LV[0]=='tw':
        C={'0050':'元大台灣50','00701':'國泰股利精選30','00713':'元大高息低波','00731':'復華高息低波','0051':'中型100','006201':'富櫃50','0056':'高股息','0052':'科技','0055':'金融'};g=CURVES['乙'];R=[];w=pd.read_csv(cache/'index_1997.csv');buy=pd.Series(can_buy(w.trade_date.to_numpy(str),w.close),index=w.trade_date.str[:7]).groupby(level=0).last()
        for code in C:
            q=etf(code);dd=q.d.to_numpy(str);A=tuple(q[k].to_numpy(float) for k in 'hloc');mo=pd.Series(dd).str[:7].to_numpy();we=week_end(dd);n=len(q);r=np.abs(q.c.pct_change());print(code,C[code],dd[0],dd[-1],'單日變動逾 11%',int((r>.11).sum()))
            for t in np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]):
                L=min(LIMIT,n-1-t);e=A[2][t+1];s=slice(t+1,t+1+L);M=tuple((v[s]/e)[None] for v in A);a,k,u,won=one_step(*M,g,dips(dd[s]));H=tuple(x.astype('float32') for x in M);b,k2,_,_,h=play(H,np.ones((1,L),bool),we[None,s],None,(SPEED['中'][:L],)*2,0,None,S=.40);R.append(dict(code=code,月份=mo[t],E1=float(a[0]) if won[0] or L==LIMIT else np.nan,E1日=int(k[0]),E1最深=float(M[1][0][:int(k[0])].min()-1),S1=float(b[0]) if h[0]!=3 or L==960 else np.nan,S1日=int(k2[0]),可買=bool(buy.get(mo[t],False))))
        z=pd.DataFrame(R);z.to_csv(OUT/'lowvol_tw.csv',index=False,encoding='utf-8-sig',float_format='%.4f');b=z[z.code=='0050'].set_index('月份');rows=[]
        for code in list(C)[1:]:
            x=z[z.code==code].set_index('月份');j=x.join(b,rsuffix='_0',how='inner');y=j[j.E1.notna()&j.E1_0.notna()];rows.append(dict(ETF=code+' '+C[code],起=x.index[0],月份=len(y),E1勝率=(y.E1>0).mean()*100,E1每筆=y.E1.mean()*100,E1日=y.E1日.mean(),最深平均=y.E1最深.mean()*100,最深=y.E1最深.min()*100,同月0050勝率=(y.E1_0>0).mean()*100,同月0050每筆=y.E1_0.mean()*100,同月0050日=y.E1日_0.mean(),同月0050最深平均=y.E1最深_0.mean()*100,未完成=int(j.E1.isna().sum())))
        print(pd.DataFrame(rows).round(1).to_string(index=False));pd.DataFrame(rows).to_csv(OUT/'lowvol_tw_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
        s=pd.read_csv(OUT/'s1_trades.csv',encoding='utf-8-sig');u=pd.read_csv(OUT/'unify_recent.csv',encoding='utf-8-sig');s=pd.concat([pd.DataFrame(dict(月份=s.signal.str[:7],r=s.net_pct/100)),pd.DataFrame(dict(月份=u.signal.str[:7],r=u.r)).loc[u.狀態!='未結束']]);print('\nS1 允許買進的月份，用 S1 的出場');rows=[]
        for code in ('00701','00713','00731','0050'):
            x=z[(z.code==code)&z.可買&(z.月份>='2017-08')&z.S1.notna()].set_index('月份');k=s[s.月份.isin(x.index)];o=b.loc[[i for i in x.index if i in b.index]];rows.append(dict(ETF=code,月份=len(x),勝率=(x.S1>0).mean()*100,每筆=x.S1.mean()*100,日=x.S1日.mean(),同月S1前10檔勝率=(k.r>0).mean()*100,同月S1每筆=k.r.mean()*100,同月0050勝率=(o.S1.dropna()>0).mean()*100,同月0050每筆=o.S1.mean()*100))
        print(pd.DataFrame(rows).round(1).to_string(index=False))
