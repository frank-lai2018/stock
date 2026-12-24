"""第七十四、七十五階段：G2 美股產業籃現在能不能買、設定換一下、換成新台幣與帳戶。規則見 goal80/protocol.md 的亥之七十四、七十五。

用法：python book_sector2.py state | near | account
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
S2=sys.argv[1:];sys.argv=['book_sector.py','_']
from book_sector import *
def spx():s=indexes()['標普 500'];return s[~s.index.duplicated()].sort_index()
def sp_state():
    s=spx();st=state_(s.index.to_numpy(str),s.to_numpy(float));h=heat(s);h.index=h.index.str[:7];return st.assign(heat=h.groupby(level=0).last().reindex(st.index))
RUN=('允許','連續 20–29','連續 30–39','連續 40 以上','結束後 10 個月內')
def mark(z):
    st=sp_state().reindex(z.月份);r,g,h=st.run.to_numpy(),st.gap15.to_numpy(),st.heat.to_numpy();return z.assign(走勢=np.select([(r<20)&(g>=10),r>=40,r>=30,r>=20],['允許','連續 40 以上','連續 30–39','連續 20–29'],'結束後 10 個月內'),過熱=np.select([h>=.45,h>=.30,h<.30],['45% 以上','30–45%','30% 以下'],'不明'))
CACHE={}
def ready_(L,O,d,cand,S,first,tag):
    """每個月底先算好可選的欄位、走勢長度、波動與離高點，之後換設定時重複使用。"""
    if tag in CACHE:return CACHE[tag]
    mo=pd.Series(d).str[:7].to_numpy();n=len(d);T=[]
    for t in np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]):
        if t<max(250,first) or t+961>=n:continue
        m=mo[t];C=np.array([q for q in cand(t,m) if S[q].seen.loc[m]],int)
        if not len(C):continue
        y=L[C][:,t-59:t+1]/L[C][:,t-60:t]-1;T.append((int(t),m,C,np.array([S[q].run.loc[m] for q in C]),np.array([S[q].gap15.loc[m] for q in C]),-np.nanstd(y,axis=1),L[C,t]/np.nanmax(L[C][:,t-249:t+1],axis=1)))
    CACHE[tag]=(week_end(d),T);return CACHE[tag]
def results(L,O,d,cand,S,tag,first=0,top=5,need=3,run=20,gap=10,keep=None):
    """L 為補齊的含息價格，O 為開盤（None 表示用收盤買賣）。keep 限定可用的欄位。"""
    we,T=ready_(L,O,d,cand,S,first,tag);R=[];pc=lambda v:pd.Series(v).rank(pct=True).to_numpy()
    for t,m,C,r,g,v,h in T:
        k=(r<run)&(g>=gap)
        if keep is not None:k&=np.isin(C,list(keep))
        if k.sum()<need:continue
        c=C[k][np.argsort(-(pc(v[k])+pc(h[k])),kind='stable')][:top]
        if O is None:B=(L[c,t+1:t+963]/L[c,t][:,None]).mean(0);Q=B
        else:e=O[c,t+1][:,None];B=(L[c,t+1:t+963]/e).mean(0);Q=(np.where(np.isfinite(O[c,t+1:t+963]),O[c,t+1:t+963],L[c,t+1:t+963])/e).mean(0)
        x,q,_=leave(B,Q,we[t+1:t+1+len(B)],G44,9.);R.append((m,COST(x),q,B[:q].min()-1))
    return pd.DataFrame(R,columns=['月份','籃','日','深'])
def data(which):
    if which=='百年':d,nm,M,ix=load49();S=[state_(d,m) for m in M];f=int(np.flatnonzero(d>='1929-07')[0]);return dict(tag='百年',L=M,O=None,d=d,S=S,first=f,cand=lambda t,m:[q for q in range(len(M)) if np.isfinite(M[q,t-250]) and m in S[q].index]),nm
    codes,d,O,L,_,_=panel_s();S=[state_(d,v) for v in L];return dict(tag='ETF',L=L,O=O,d=d,S=S,cand=lambda t,m:[q for q in range(len(codes)) if np.isfinite(L[q,t-250]) and np.isfinite(O[q,t+1]) and m in S[q].index]),codes
g_=lambda v:f'{T_(v)} ({len(v)})' if len(v) else '—'
net=lambda q:q*.999/1.001-.006
TAX=.30   # 美國對股息的預扣稅
class Twd:
    """G2 一籃：sig 為美元、稅前的整籃倍數，用來判斷停利；close 與 open 為扣稅並換成新台幣的倍數。"""
    kind='G2'
    def __init__(s,d,sig,c,o,names):s.d,s.s,s.c,s.o,s.names=d,sig,c,o,names
    def _(s,v,day):k=int(np.searchsorted(s.d,day,side='right'))-1;return float(v[k]) if k>=0 else 1.
    def sig(s,day):return s._(s.s,day)
    def close(s,day):return s._(s.c,day)
    def open(s,day):k=int(np.searchsorted(s.d,day));return float(s.o[k]) if k<len(s.d) and s.d[k]==day else s.close(day)
def twd():
    """每個月底的 G2 籃與一直持有 SPY，都換成新台幣並扣股息稅。"""
    from book_g1tw import rate
    codes,d,O,L,_,_=panel_s();fx=rate('ta');fx=fx.reindex(sorted(set(fx.index)|set(d))).ffill().bfill().reindex(d).to_numpy(float);days=pd.to_datetime(pd.Series(d)).dt.strftime('%Y%m%d').astype(int).to_numpy()
    def after(s):
        """扣稅後的收盤指數，以及開盤相對當天收盤的比例。"""
        z=np.load(BOXS/f'{s}.npz');g=(z['c']>0)&(z['a']>0);j=np.searchsorted(days,z['d'][g].astype(int));w=j<len(days);w&=days[np.minimum(j,len(days)-1)]==z['d'][g].astype(int);p,a,o=(np.full(len(days),np.nan) for _ in range(3));p[j[w]],a[j[w]],o[j[w]]=z['c'][g][w],z['a'][g][w],z['o'][g][w];q=pd.Series(p).ffill().to_numpy();b=pd.Series(a).ffill().to_numpy();rp=np.r_[0,q[1:]/q[:-1]-1];ra=np.r_[0,b[1:]/b[:-1]-1];r=np.nan_to_num(rp+(1-TAX)*(ra-rp));return np.where(np.isfinite(q),np.cumprod(1+r),np.nan),np.where(np.isfinite(o),o/q,1.)
    T={s:after(s) for s in codes};z,K,*_=etf_baskets();N=dict(zip(z.月份,z.名單));G={}
    for t,(B,Q) in K.items():
        m=d[t][:7];c=N[m].split();u=slice(t+1,t+1+len(B));C=np.mean([T[s][0][u]/(T[s][0][t+1]*T[s][1][t+1]) for s in c],axis=0)*fx[u]/fx[t+1];P=np.mean([T[s][0][u]*T[s][1][u]/(T[s][0][t+1]*T[s][1][t+1]) for s in c],axis=0)*fx[u]/fx[t+1];G[m]=(Twd(d[u],B,C,P,N[m]),B,Q)
    v=after('SPY')[0]*fx;return G,pd.Series(v,index=d),z
def run4(cal,S1,good,G,start,end,plan):
    """每月底檢查一次。甲 只做 S1，乙 一次一籃 S1 優先，丙 S1 七成加 G2 三成，丁 只做 G2。"""
    from book_plan3 import GOAL3
    days=[x for x in cal if start<=x[:7]<=end];ends={a for a,b in zip(days,days[1:]+['9999']) if a[:7]!=b[:7]};cash=1.;H={};nav=[];log=[];todo=None;share={'甲':{'主':1.},'乙':{'主':1.},'丙':{'主':.7,'輔':.3},'丁':{'主':1.}}[plan];sig=lambda b,x:b.sig(x) if hasattr(b,'sig') else b.close(x)
    for x in days:
        if todo:
            for k in todo[0]:b,a,s0=H.pop(k);y=b.open(x);cash+=a*net(y);log.append(dict(策略=b.kind,買進=s0,賣出=x,報酬=COST(y)*100,名單=b.names))
            for k,b in todo[1]:
                a=min(share[k]*(cash+sum(q*net(e.close(x)) for e,q,_ in H.values())),cash)
                if a>1e-6 and abs((pd.Timestamp(b.d[0])-pd.Timestamp(x)).days)<=10:cash-=a;H[k]=(b,a,x)
            todo=None
        nav.append(cash+sum(a*net(b.close(x)) for b,a,_ in H.values()))
        if x in ends:
            m=x[:7];out=[k for k,(b,a,_) in H.items() if (j:=int(np.searchsorted(b.d,x,side='right'))-1)>=0 and (sig(b,x)>=(1+GOAL3[min(j,959)])*(1-1e-7) or j>=959)];busy=set(H)-set(out);one=S1[m] if m in S1 and good.get(m,False) else None;two=G[m][0] if m in G else None;buy=[]
            if '主' not in busy:
                b={'甲':one,'乙':one or two,'丙':one,'丁':two}[plan]
                if b is not None:buy.append(('主',b))
            if plan=='丙' and '輔' not in busy and two is not None:buy.append(('輔',two))
            todo=(out,buy)
    for b,a,s0 in H.values():log.append(dict(策略=b.kind,買進=s0,賣出='持有中',報酬=COST(b.close(days[-1]))*100,名單=b.names))
    return days,np.array(nav),pd.DataFrame(log)
if __name__=='__main__':
    table()
    if S2[0]=='state':
        st=sp_state();x=st.iloc[-1];print('標普 500 最近月底',st.index[-2:].tolist(),'連續',st.run.iloc[-2:].tolist(),'高出五年均價',st.heat.iloc[-2:].round(3).tolist());a=pd.read_csv(OUT/'century.csv',encoding='utf-8-sig');a=mark(a[a.B.notna()].assign(籃=lambda q:q.B));b=pd.read_csv(OUT/'sector.csv',encoding='utf-8-sig');b=mark(b[b.籃.notna()]);rows=[]
        for col,V in (('走勢',RUN),('過熱',('30% 以下','30–45%','45% 以上'))):
            for v in V:p,q=a[a[col]==v],b[b[col]==v];rows.append(dict(分組=f'{col}：{v}',百年產業=g_(p.籃),百年最差=p.籃.min()*100,產業1976起=g_(p[p.月份>='1976'].籃),實際ETF=g_(q.籃),ETF最差=q.籃.min()*100 if len(q) else np.nan,標普=g_(p.指數)))
        for lab,f in (('連續 40 以上而且 45% 以上',lambda q:(q.走勢=='連續 40 以上')&(q.過熱=='45% 以上')),('連續 40 以上而且 30% 以上',lambda q:(q.走勢=='連續 40 以上')&(q.過熱!='30% 以下'))):p,q=a[f(a)],b[f(b)];rows.append(dict(分組=lab,百年產業=g_(p.籃),百年最差=p.籃.min()*100 if len(p) else np.nan,產業1976起=g_(p[p.月份>='1976'].籃),實際ETF=g_(q.籃),ETF最差=q.籃.min()*100 if len(q) else np.nan,標普=g_(p.指數)))
        t=pd.DataFrame(rows);t.to_csv(OUT/'sector_state.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(1).to_string(index=False));p=a[a.走勢=='連續 40 以上'];print('百年 40 個月以上 依年',' '.join(f'{k}:{W_(v.籃):.0f}/{v.籃.mean()*100:+.0f}({len(v)})' for k,v in p.groupby(p.月份.str[:4])));p=b[b.走勢=='連續 40 以上'];print('ETF 40 個月以上 依年',' '.join(f'{k}:{W_(v.籃):.0f}/{v.籃.mean()*100:+.0f}({len(v)})' for k,v in p.groupby(p.月份.str[:4])))
    if S2[0]=='near':
        V=[('現行',{}),*((f'最多 {k} 檔',dict(top=k)) for k in (3,8,10)),*((f'至少 {k} 檔允許',dict(need=k)) for k in (2,5)),*((f'走勢上限 {k} 個月',dict(run=k)) for k in (15,25,30)),*((f'結束後等 {k} 個月',dict(gap=k)) for k in (5,15))];rows=[];ok=st=None;P=sp_state()
        for which in ('百年','ETF'):
            D,nm=data(which)
            for lab,k in V+([('只用 SPDR 11 檔',{})] if which=='ETF' else []):
                Q=dict(D)
                if 'SPDR' in lab:Q['keep']={q for q,s in enumerate(nm) if s.startswith('XL')}
                z=results(**Q,**k);no=z[~P.ok.reindex(z.月份).fillna(False).to_numpy(bool)];rows.append(dict(資料=which,設定=lab,籃=len(z),全部=T_(z.籃),大盤不允許=T_(no.籃),不允許籃=len(no),最差=z.籃.min()*100,日=z.日.mean(),達標=W_(z.籃)>=85 and z.籃.mean()>=.12))
        t=pd.DataFrame(rows);t.to_csv(OUT/'sector_near.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(1).to_string(index=False));print({k:f'{int(v.達標[v.設定!="現行"].sum())}/{int((v.設定!="現行").sum())}' for k,v in t.groupby('資料')})
    if S2[0]=='account':
        from book_plan3 import sources,calendar
        G,spy,z=twd();R=[];we=None
        for m,(b,B,Q) in G.items():
            w=np.ones(len(B),bool);x,k,h=leave(B,Q,w,G44,9.)
            if h!=4 and len(B)>=961:i=k-1;e=b.o[i] if h<3 else b.c[i];R.append(dict(月份=m,美元=COST(x)*100,新台幣稅後=COST(e)*100,日=k))
        t=mark(pd.DataFrame(R));t.to_csv(OUT/'sector_twd.csv',index=False,encoding='utf-8-sig',float_format='%.2f');f=lambda v:f'{(v>0).mean()*100:.1f}/{v.mean():+.1f}/最差 {v.min():.1f} ({len(v)})';print('美元稅前',f(t.美元),'新台幣稅後',f(t.新台幣稅後));print('大盤不允許',f(t[t.走勢!='允許'].美元),f(t[t.走勢!='允許'].新台幣稅後),'｜40 個月以上',f(t[t.走勢=='連續 40 以上'].美元),f(t[t.走勢=='連續 40 以上'].新台幣稅後))
        ix=calendar();cal=ix.index.tolist();S1,good,_,_=sources();N={'甲':'甲 只做 S1 籃','乙':'乙 S1 優先，不能買時做 G2','丙':'丙 S1 七成、G2 三成','丁':'丁 只做 G2'};PER=[('2001–2013','2000-12','2013-12'),('2011–2026','2010-12','2026-12'),('2001–2026','2000-12','2026-12')];R=[];LG=[]
        for lab,a,b in PER:
            for k in (0,3,6,9):
                st=(pd.Period(a,'M')+k).strftime('%Y-%m')
                for p in N:
                    d,nav,log=run4(cal,S1,good,G,st,b,p);y=(pd.Timestamp(d[-1])-pd.Timestamp(d[0])).days/365.25;done=log[log.賣出!='持有中'];R.append(dict(期間=lab,做法=N[p],起始=st,**dict(zip(('年化','回撤'),quality(nav,y))),筆數=len(done),獲利=(done.報酬>0).mean()*100,每筆=done.報酬.mean()))
                    if lab=='2001–2026' and k==0:LG.append(log.assign(做法=N[p]))
                for nm_,v in (('一直持有加權指數，不含息',ix),('一直持有 SPY，新台幣稅後',spy)):v=v[(v.index.str[:7]>=st)&(v.index.str[:7]<=b)];y=(pd.Timestamp(v.index[-1])-pd.Timestamp(v.index[0])).days/365.25;R.append(dict(期間=lab,做法=nm_,起始=st,**dict(zip(('年化','回撤'),quality((v/v.iloc[0]).to_numpy(float),y)))))
        t=pd.DataFrame(R);t.to_csv(OUT/'sector_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');pd.concat(LG).to_csv(OUT/'sector_log.csv',index=False,encoding='utf-8-sig',float_format='%.1f');g=t.groupby(['期間','做法'],sort=False)[['年化','回撤','筆數','獲利','每筆']].mean();print(g.round(1).to_string());A=g.xs(N['甲'],level='做法')
        for p in '乙丙':x=(g.xs(N[p],level='做法')-A).loc[['2001–2013','2011–2026']];print(N[p],'年化差',x.年化.round(2).tolist(),'回撤差',x.回撤.round(2).tolist(),'通過',bool((x.年化>=0).all() and x.年化.sum()>=1 and (x.回撤>=-2).all()))
