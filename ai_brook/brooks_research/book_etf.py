"""第五十四階段：S1 的規則用在美國掛牌的各國 ETF。規則見 goal80/protocol.md 的亥之五十四。

用法：python book_etf.py fetch | check | run | show | account | more | long | alone
fetch 從 Yahoo 抓 43 檔 ETF，存在 cache/etfs/。資料只當數字讀取
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
EF=sys.argv[1:];sys.argv=['book_heat.py','_']
from book_heat import *
from book_abroad import read
import json,time,urllib.request
BOXE=cache/'etfs'
ETF=dict(EWA='澳洲',EWC='加拿大',EWD='瑞典',EWG='德國',EWH='香港',EWI='義大利',EWJ='日本',EWK='比利時',EWL='瑞士',EWM='馬來西亞',EWN='荷蘭',EWO='奧地利',EWP='西班牙',EWQ='法國',EWS='新加坡',EWU='英國',EWW='墨西哥',EWY='韓國',EWT='台灣',EWZ='巴西',EZA='南非',FXI='中國',ECH='智利',EIS='以色列',THD='泰國',TUR='土耳其',EPI='印度',VNM='越南',EPU='秘魯',GXG='哥倫比亞',EIDO='印尼',EPOL='波蘭',EPHE='菲律賓',ENZL='紐西蘭',EIRL='愛爾蘭',EDEN='丹麥',EFNL='芬蘭',NORW='挪威',GREK='希臘',ARGT='阿根廷',KSA='沙烏地',SPY='美國 S&P 500',IWM='美國小型股')
def panel_():
    """以 SPY 的交易日為準的面板：還原開盤與收盤、未還原收盤、成交額。"""
    raw={};b=np.load(BOXE/'SPY.npz');days=b['d'][b['c']>0].astype(int);days=np.unique(days);n=len(days)
    for s in ETF:
        f=BOXE/f'{s}.npz'
        if f.exists():raw[s]=np.load(f)
    S=len(raw);A={k:np.full((S,n),np.nan) for k in ('o','c','raw')};V=np.zeros((S,n));bad=[]
    for q,(s,z) in enumerate(raw.items()):
        g=(z['c']>0)&(z['v']>0)&(z['a']>0)&(z['o']>0);d=z['d'][g].astype(int);_,u=np.unique(d,return_index=True);j=np.searchsorted(days,d[u]);w=j<n;w&=days[np.minimum(j,n-1)]==d[u];j=j[w];x={k:z[k][g][u][w] for k in 'ocva'};k=x['a']/x['c'];A['o'][q,j]=x['o']*k;A['c'][q,j]=x['a'];A['raw'][q,j]=x['c'];V[q,j]=x['c']*x['v'];r=x['a'][1:]/x['a'][:-1]-1;bad+=[(s,int(days[j[i+1]]),round(r[i]*100)) for i in np.flatnonzero(np.abs(r)>.25)]
    return list(raw),pd.to_datetime(days.astype(str)).strftime('%Y-%m-%d').to_numpy(str),A,V,bad
def ready():
    codes,dates,A,V,bad=panel_();live=np.isfinite(A['c']);last=pd.DataFrame(A['c'].T).ffill().to_numpy().T;px=pd.DataFrame(A['raw'].T).ffill().to_numpy().T;prev=np.full_like(last,np.nan);prev[:,1:]=last[:,:-1];jump=(np.nan_to_num(np.abs(A['c']/prev-1))>.105).astype('float32');amt=pd.DataFrame(V.T).rolling(20,min_periods=15).mean().to_numpy().T;ok=(roll(live.astype('float32'),250,'sum')>=245)&(amt>=1e6)&(roll(jump,60,'max')<1)&live;we=week_end(dates);mo=pd.Series(dates).str[:7].to_numpy();me=np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]);S={}
    for q,s in enumerate(codes):
        f=int(np.argmax(live[q]));st=months(dates[f:],px[q,f:]);st.index=st.index.str[:7];h=pd.Series(px[q,f:]);h=(h/h.rolling(1200,min_periods=700).mean()-1).to_numpy();S[s]=(st,np.r_[np.full(f,np.nan),h])
    return codes,dates,A,last,px,ok,we,me,S
def path_(A,last,i,t,L):
    e=A['o'][i,t+1];o=np.where(np.isfinite(A['o'][i,t+1:t+1+L]),A['o'][i,t+1:t+1+L],last[i,t+1:t+1+L]);return last[i,t+1:t+1+L]/e,o/e
DEV=set('EWA EWC EWD EWG EWH EWI EWJ EWK EWL EWN EWO EWP EWQ EWS EWU ENZL EIRL EDEN EFNL NORW EIS SPY IWM EWT EWY'.split())   # 成熟市場，其餘為新興市場
def s1_rank(M,c,t):
    """S1 排名：離 250 日高點近、60 日波動低。M 為補齊的收盤。"""
    c=np.array(c);y=M[c][:,t-59:t+1]/M[c][:,t-60:t]-1;e=pd.Series(-np.nanstd(y,axis=1)).rank(pct=True).to_numpy()+pd.Series(M[c,t]/np.nanmax(M[c][:,t-249:t+1],axis=1)).rank(pct=True).to_numpy();return c[np.argsort(-e,kind='stable')]
def world():
    """34 個大盤指數補到共同的平日日曆，道瓊與那斯達克不用。回傳 日曆、名稱、收盤、每月狀態。"""
    I={**indexes(),**{k:v[0] for k,v in series8().items() if v[0] is not None and len(v[0])>2500}};I.pop('道瓊',None);I.pop('那斯達克',None);cal=pd.bdate_range('1965-01-01','2026-12-22').strftime('%Y-%m-%d').to_numpy(str);nm=list(I);M=np.full((len(nm),len(cal)),np.nan);S={}
    for q,k in enumerate(nm):s=I[k];s=s[~s.index.duplicated()].sort_index();M[q]=s.reindex(sorted(set(s.index)|set(cal))).ffill().reindex(cal).to_numpy(float);st=months(s.index.to_numpy(str),s.to_numpy(float));st.index=st.index.str[:7];S[k]=st[~st.index.duplicated(keep='last')]
    return cal,nm,M,S
def solo(K,we,last,s,E,share=1.):
    """一次一籃的帳戶。K 為 {訊號日: (收盤走勢, 開盤走勢)}。"""
    net=lambda q:q*.999/1.001-.006;nav=np.ones(last-s+1);cash=1.;free=s;n=0
    for e in E:
        if e<free or e<s or e+1>last or e not in K:continue
        B,O=K[e];k=min(len(B),last-e);x,d,h=leave(B[:k],O[:k],we[e+1:e+1+k]);q=d-1 if h<3 else d;nav[e+1-s:e+1-s+q]=cash*(share*net(B[:q])+1-share)
        if h==4:nav[e+1-s+q:]=nav[e-s+q];return nav,n
        cash*=share*net(x)+1-share;free=e+d;nav[free-s:]=cash;n+=1
    return nav,n
if __name__=='__main__':
    table();t0=time.time()
    if EF[0]=='fetch':
        BOXE.mkdir(parents=True,exist_ok=True)
        for s,nm in ETF.items():
            f=BOXE/f'{s}.npz'
            if f.exists():continue
            try:j=json.loads(read(f'https://query1.finance.yahoo.com/v8/finance/chart/{s}?period1=631152000&period2=1798000000&interval=1d',2))['chart']['result'][0];q=j['indicators']['quote'][0];v=lambda x:np.array([np.nan if y is None else y for y in x],float);d=pd.to_datetime(np.array(j['timestamp'])+j['meta'].get('gmtoffset',0),unit='s').strftime('%Y%m%d').astype(int).to_numpy();np.savez_compressed(f,d=d,o=v(q['open']),c=v(q['close']),v=v(q['volume']),a=v(j['indicators']['adjclose'][0]['adjclose']));print(s,nm,len(d),d[0],d[-1],flush=True)
            except Exception as e:print(s,nm,'抓不到',type(e).__name__,str(e)[:60],flush=True)
            time.sleep(.4)
    if EF[0]=='check':
        codes,dates,A,V,bad=panel_();print('檔數',len(codes),dates[0],dates[-1],'單日變動逾 25%',bad);codes,dates,A,last,px,ok,we,me,S=ready();y=pd.Series(dates).str[:4];print('年底合格檔數',{k:int(ok[:,v].sum()) for k,v in y.groupby(y).apply(lambda q:q.index[-1]).items()})
    if EF[0]=='run':
        codes,dates,A,last,px,ok,we,me,S=ready();n=len(dates);rng=np.random.default_rng(5);R=[];K={};Q=[]
        for t in me:
            if t<260 or t+3>=n:continue
            m=dates[t][:7];L=min(962,n-1-t);g=[]
            for q,s in enumerate(codes):
                if not ok[q,t] or not np.isfinite(A['o'][q,t+1]):continue
                st,h=S[s]
                if m not in st.index or len(st.loc[:m])<20:continue
                x=st.loc[m];g.append((q,int(x.run),int(x.gap15),bool(x.run<20 and x.gap15>=10),h[t]))
            if not g:continue
            P={q:path_(A,last,q,t,L) for q,*_ in g};w=we[t+1:t+1+L];full_=t+961<n
            for q,run,gap,can,h in g:
                x,d,k=leave(*P[q],w)
                if full_ or k<3:R.append(dict(代號=codes[q],月份=m,連續=run,結束後=gap,允許=can,高出五年=h*100,r=COST(x) if full_ else np.nan,日=d,因=k,深=P[q][0][:d].min()-1))
            def rank(c):
                c=np.array(c);y=last[c][:,t-59:t+1]/last[c][:,t-60:t]-1;e=pd.Series(-np.nanstd(y,axis=1)).rank(pct=True).to_numpy()+pd.Series(last[c,t]/np.nanmax(last[c][:,t-249:t+1],axis=1)).rank(pct=True).to_numpy();return c[np.argsort(-e,kind='stable')]
            def bas(c):B,O=(np.mean([P[q][k] for q in c],axis=0) for k in (0,1));return B,O
            C=[q for q,_,_,can,_ in g if can];every=[q for q,*_ in g];row=dict(月份=m,合格=len(every),允許=len(C))
            if len(C)>=3:
                c=rank(C)[:5];B,O=bas(c);K[t]=(B,O,[codes[q] for q in c]);x,d,k=leave(B,O,w);row.update(國家籃=COST(x) if full_ else np.nan,籃日=d,籃因=k,籃深=B[:d].min()-1,檔=len(c),名單=' '.join(codes[q] for q in c));r=[]
                for _ in range(3):x,_,_=leave(*bas(rng.choice(C,min(5,len(C)),replace=False)),w);r.append(COST(x))
                row['隨機']=np.mean(r) if full_ else np.nan;row['隨機勝']=np.mean([v>0 for v in r]) if full_ else np.nan
            if len(every)>=3:x,_,_=leave(*bas(rank(every)[:5]),w);row['不看條件']=COST(x) if full_ else np.nan
            j=codes.index('SPY');x,_,_=leave(*path_(A,last,j,t,L),w);row['SPY']=COST(x) if full_ else np.nan;Q.append(row)
        pd.DataFrame(R).to_csv(OUT/'etf_each.csv',index=False,encoding='utf-8-sig',float_format='%.4f');pd.DataFrame(Q).to_csv(OUT/'etf_basket.csv',index=False,encoding='utf-8-sig',float_format='%.4f');pd.to_pickle(dict(dates=dates,we=we,K=K),cache/'book_etf.pkl');print(len(R),len(Q),round(time.time()-t0),'秒')
    if EF[0]=='show':
        z=pd.read_csv(OUT/'etf_each.csv',encoding='utf-8-sig');z=z[z.r.notna()];b=pd.read_csv(OUT/'etf_basket.csv',encoding='utf-8-sig');a,c=z[z.允許].r,z[~z.允許].r;print('(A) 允許',len(a),T_(a),'不允許',len(c),T_(c),'通過',bool(W_(a)>=80 and a.mean()>=.10 and W_(a)-W_(c)>=5));g=z.groupby('代號',sort=False);t=pd.DataFrame(dict(國家=[ETF[k] for k,_ in g],起=[v.月份.iloc[0] for _,v in g],月=[len(v) for _,v in g],允許=[T_(v.r[v.允許]) for _,v in g],允許月=[int(v.允許.sum()) for _,v in g],不允許=[T_(v.r[~v.允許]) for _,v in g]),index=[k for k,_ in g]);print(t.to_string());t.reset_index(names='代號').to_csv(OUT/'etf_summary.csv',index=False,encoding='utf-8-sig')
        E=pd.cut(z.月份.str[:4].astype(int),[1990,2002,2006,2008,2012,2016,2019,2030],labels=['2002 以前','2003–06','2007–08','2009–12','2013–16','2017–19','2020 起']);print(z.groupby(E,observed=True).apply(lambda v:pd.Series(dict(允許=T_(v.r[v.允許]),n=int(v.允許.sum()),不允許=T_(v.r[~v.允許]),m=int((~v.允許).sum()))),include_groups=False).to_string());H=pd.cut(z.高出五年,[-99,0,15,30,45,999],right=False);print(z[z.允許].groupby(H,observed=True).r.agg(n='size',結果=T_).to_string())
        x=b[b.國家籃.notna()];print('\n(B) 國家籃',len(x),T_(x.國家籃),'日',round(x.籃日.mean()),'深',round(x.籃深.median()*100,1),round(x.籃深.min()*100,1),'最差',round(x.國家籃.min()*100,1),'通過',bool(W_(x.國家籃)>=85 and x.國家籃.mean()>=.12));print('隨機 5 檔',f'{x.隨機勝.mean()*100:.1f}/{x.隨機.mean()*100:+.1f}','不看條件前 5',T_(b.不看條件.dropna()),'同月份',T_(x.不看條件.dropna()),'SPY 同月份',T_(x.SPY),'SPY 每月',T_(b.SPY.dropna()),'可買月份',len(x),'/',int(b.不看條件.notna().sum()));y=x.月份.str[:4];print(' '.join(f'{k}:{W_(v.國家籃):.0f}/{v.國家籃.mean()*100:+.0f}({len(v)})' for k,v in x.groupby(y)));print(b.tail(3)[['月份','合格','允許','名單']].to_string(index=False))
    if EF[0]=='account':
        # (C) 台股 S1 籃優先，台股不允許而且空手時改買國家籃，換算新台幣
        U=pd.read_pickle(cache/'book_etf.pkl');ud,uw,UK=U['dates'],U['we'],U['K'];um={ud[t][:7]:t for t in UK};fx=pd.read_csv(cache/'fx/ntd.csv').set_index('date').fx;codes,dates,A,last_,px,ok,we_,me,S=ready();j0=codes.index('SPY');spy={}
        for t in me:
            m=dates[t][:7];st=S['SPY'][0]
            if t+3<len(dates) and m in st.index and len(st.loc[:m])>=20 and st.loc[m].run<20 and st.loc[m].gap15>=10:spy[m]=(t,*path_(A,last_,j0,t,min(962,len(dates)-1-t)))
        net=lambda q:q*.999/1.001-.006
        def run(z,s,last,good,alt):
            """alt 為 {月份: (美股訊號日, 收盤走勢, 開盤走勢)}。回傳台股日曆上的淨值、兩種各買幾次、兩種的報酬。"""
            D=z['dates'];N=last-s+1;nav=np.ones(N);cash=1.;f=fx.reindex(sorted(set(fx.index)|set(D)|set(ud))).ffill();fd=f.reindex(D).to_numpy();fu=f.reindex(ud).to_numpy();E=[e for e in sorted(z['K']) if e>=s and e+1<=last];free=s;tw=[];us=[]
            for e in E:
                if e<free:continue
                m=D[e][:7]
                if e in good:
                    B,O=z['K'][e];k=min(len(B),last-e);x,d,h=leave(B[:k],O[:k],z['we'][e+1:e+1+k]);q=d-1 if h<3 else d;nav[e+1-s:e+1-s+q]=cash*net(B[:q])
                    if h==4:nav[e+1-s+q:]=nav[e-s+q];free=last+1;continue
                    cash*=net(x);free=e+d;nav[free-s:]=cash;tw.append(COST(x))
                elif m in alt:
                    t,B,O=alt[m];x,d,h=leave(B,O,uw[t+1:t+1+len(B)]);pos=np.searchsorted(ud,D[e+1:last+1],side='left')-1-t   # 台股當天收盤時，最近一個已收盤的美股交易日
                    if fd[e]!=fd[e] or fu[t+1]!=fu[t+1]:continue
                    held=(pos>=1)&(pos<(d if h<3 else d+1));v=np.ones(len(pos));v[held]=net(B[pos[held]-1])*fd[e+1:last+1][held]/fu[t+1];over=np.flatnonzero(pos>=d) if h<4 else np.array([],int)
                    if len(over):g=net(x)*fu[t+d]/fu[t+1];v[over[0]:]=g;nav[e+1-s:]=cash*v;cash*=g;free=e+1+int(over[0]);nav[free-s:]=cash;us.append(g-1)
                    else:nav[e+1-s:]=cash*v;free=last+1
            return nav,tw,us
        R=[];T=[]
        basket={ud[t][:7]:(t,B,O) for t,(B,O,_) in UK.items()}
        for nm in ('台股90','台股old','台股new'):
            z=load_(nm);last=z['last'];good=set(z['m'].t[z['m'].good]);E=sorted(z['K'])
            for s in [t for t in E if t<last][:12:3]:
                y=(pd.Timestamp(z['dates'][last])-pd.Timestamp(z['dates'][s])).days/365.25
                for lab,alt in (('只做台股 S1 籃',{}),('台股不允許時買國家籃',basket),('台股不允許時買 SPY',spy)):nav,tw,us=run(z,s,last,good,alt);a,b=quality(nav,y);R.append(dict(期間=nm,做法=lab,起始=z['dates'][s][:7],年化=a,回撤=b,台股籃=len(tw),海外籃=len(us),海外獲利=W_(us) if us else np.nan,海外平均=np.mean(us)*100 if us else np.nan))
        a=pd.DataFrame(R);a.to_csv(OUT/'etf_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=a.groupby(['期間','做法'],sort=False).mean(numeric_only=True);print(g.round(2).to_string());b,c=(g.xs(k,level='做法') for k in ('只做台股 S1 籃','台股不允許時買國家籃'));w=['台股old','台股new'];d=c-b;print('年化差',d.年化.round(2).to_dict(),'回撤差',d.回撤.round(2).to_dict(),'通過',bool((d.年化[w]>=0).all() and d.年化[w].sum()>=1 and (d.回撤[w]>=-1).all()))
    if EF[0]=='more':
        # 補做：台幣計價、檔數、成熟與新興市場
        U=pd.read_pickle(cache/'book_etf.pkl');D,w,K=U['dates'],U['we'],U['K'];n=len(D);fx=pd.read_csv(cache/'fx/ntd.csv').set_index('date').fx;f=fx.reindex(sorted(set(fx.index)|set(D))).ffill().reindex(D).to_numpy();rt=[];em=[]
        for t,(B,O,c) in sorted(K.items()):
            if t+961>=n:continue
            x,d,h=leave(B,O,w[t+1:t+1+len(B)]);em.append((sum(s not in DEV for s in c),COST(x)))
            if f[t+1]==f[t+1]:rt.append((x*.999/1.001-.006)*f[t+d]/f[t+1]-1)
        rows=[dict(做法='前 5 檔，換算台幣',籃=len(rt),結果=T_(rt),最差=round(min(rt)*100,1))]
        for lo,hi in ((0,0),(1,1),(2,2),(3,5)):v=[r for k,r in em if lo<=k<=hi];rows.append(dict(做法=f'新興市場 {lo}'+(f' 至 {hi}' if hi>lo else '')+' 檔',籃=len(v),結果=T_(v),最差=round(min(v)*100,1)))
        codes,dates,A,last,px,ok,we,me,S=ready();R={}
        for t in me:
            if t<260 or t+961>=n:continue
            m=dates[t][:7];C=[q for q,s in enumerate(codes) if ok[q,t] and np.isfinite(A['o'][q,t+1]) and m in S[s][0].index and len(S[s][0].loc[:m])>=20 and S[s][0].loc[m].run<20 and S[s][0].loc[m].gap15>=10]
            if len(C)<3:continue
            P={q:path_(A,last,q,t,962) for q in C};z=s1_rank(last,C,t)
            for k,c in (('前 3 檔',z[:3]),('前 5 檔',z[:5]),('前 8 檔',z[:8]),('全部允許的',z),('排名最後 5 檔',z[-5:]),('只選成熟市場，前 5 檔',[q for q in z if codes[q] in DEV][:5]),('只選新興市場，前 5 檔',[q for q in z if codes[q] not in DEV][:5])):
                if len(c)>=3:R.setdefault(k,[]).append(COST(leave(*(np.mean([P[q][j] for q in c],axis=0) for j in (0,1)),we[t+1:t+963])[0]))
        rows+=[dict(做法=k,籃=len(v),結果=T_(v),最差=round(min(v)*100,1)) for k,v in R.items()];t=pd.DataFrame(rows);t.to_csv(OUT/'etf_more.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False))
    if EF[0]=='long':
        # 補做：34 個指數，1988 年起，當地貨幣、不含息、以收盤價買賣
        cal,nm,M,S=world();N=len(cal);we=week_end(cal);mo=pd.Series(cal).str[:7].to_numpy();me=np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]);R=[];rng=np.random.default_rng(2);K={}
        for t in me:
            if t<260 or t+3>=N or cal[t]<'1988':continue
            m=cal[t][:7];E=[q for q,k in enumerate(nm) if np.isfinite(M[q,t-250]) and m in S[k].index and len(S[k].loc[:m])>=20];C=[q for q in E if S[nm[q]].loc[m].run<20 and S[nm[q]].loc[m].gap15>=10];r=dict(月份=m,市場=len(E),允許=len(C))
            if len(C)>=3:
                go=lambda c:(lambda B:(*leave(B,B,we[t+1:t+1+len(B)]),B))((M[c,t+1:t+963]/M[c,t][:,None]).mean(0));c=s1_rank(M,C,t)[:5];x,d,h,B=go(c);K[t]=(B,B)
                if t+961<N:r.update(籃=COST(x),日=d,深=B[:d].min()-1,名單=' '.join(nm[q] for q in c),隨機勝=np.mean([COST(go(rng.choice(C,min(5,len(C)),replace=False))[0])>0 for _ in range(3)]),不看條件=COST(go(s1_rank(M,E,t)[:5])[0]))
            R.append(r)
        z=pd.DataFrame(R);z.to_csv(OUT/'etf_long.csv',index=False,encoding='utf-8-sig',float_format='%.4f');pd.to_pickle(dict(dates=cal,we=we,K=K,M=M),cache/'book_etf_long.pkl');x=z[z.籃.notna()];print('月份',len(z),'可買',len(x),T_(x.籃),'最差',round(x.籃.min()*100,1),'日',round(x.日.mean()),'深中位',round(x.深.median()*100,1),'隨機 5 個',round(x.隨機勝.mean()*100,1),'不看條件',T_(x.不看條件));print(' '.join(f'{k}:{W_(v.籃):.0f}/{v.籃.mean()*100:+.0f}({len(v)})' for k,v in x.groupby(x.月份.str[:4])));print('虧損的月份',' '.join(f'{a.月份}:{a.籃*100:.0f}' for a in x[x.籃<=0].itertuples()))
    if EF[0]=='alone':
        # 亥之五十五
        def stat(nav,a,b):return quality(np.asarray(nav,float),(pd.Timestamp(b)-pd.Timestamp(a)).days/365.25)
        U=pd.read_pickle(cache/'book_etf.pkl');W=pd.read_pickle(cache/'book_etf_long.pkl');codes,D,A,last,px,ok,we_,me,S=ready();n=len(D);R=[];ret=np.zeros_like(last);ret[:,1:]=last[:,1:]/last[:,:-1]-1;own=np.zeros(ok.shape,bool);cur=np.zeros(len(codes),bool);ms=set(int(t) for t in me)
        for t in range(n):
            own[:,t]=cur
            if t in ms:cur=ok[:,t]
        ew=np.where(own.sum(0)>0,np.nansum(np.where(own,np.nan_to_num(ret),0),0)/np.maximum(own.sum(0),1),0);K={t:(B,O) for t,(B,O,_) in U['K'].items()};E=sorted(K);j=codes.index('SPY')
        for s in [t for t in E if D[t]>='2002-12'][:12:3]:
            nav,k=solo(K,U['we'],n-1,s,E);R+=[dict(資料='ETF，美元',做法='國家籃',起始=D[s][:7],**dict(zip(('年化','回撤'),stat(nav,D[s],D[-1]))),籃數=k),dict(資料='ETF，美元',做法='一直持有 SPY',起始=D[s][:7],**dict(zip(('年化','回撤'),stat(last[j,s:]/last[j,s],D[s],D[-1])))),dict(資料='ETF，美元',做法='等額持有全部 ETF',起始=D[s][:7],**dict(zip(('年化','回撤'),stat(np.cumprod(1+np.r_[0,ew[s+1:]]),D[s],D[-1]))))]
        cal,M,L=W['dates'],W['M'],W['K'];F=sorted(L);q=np.zeros_like(M);q[:,1:]=np.nan_to_num(M[:,1:]/M[:,:-1]-1);has=np.isfinite(M);has=np.c_[has[:,:1],has[:,1:]&has[:,:-1]];ex=np.where(has,q,0).sum(0)/np.maximum(has.sum(0),1);sp=world()[1].index('標普 500')
        for s in F[:12:3]:
            nav,k=solo(L,W['we'],len(cal)-1,s,F);R+=[dict(資料='34 個指數',做法='國家籃',起始=cal[s][:7],**dict(zip(('年化','回撤'),stat(nav,cal[s],cal[-1]))),籃數=k),dict(資料='34 個指數',做法='一直持有標普 500',起始=cal[s][:7],**dict(zip(('年化','回撤'),stat(M[sp,s:]/M[sp,s],cal[s],cal[-1])))),dict(資料='34 個指數',做法='等額持有全部指數',起始=cal[s][:7],**dict(zip(('年化','回撤'),stat(np.cumprod(1+np.r_[0,ex[s+1:]]),cal[s],cal[-1]))))]
        # 各放一半，新台幣。2002-12 以前的國家籃用指數版
        fx=pd.read_csv(cache/'fx/ntd.csv').set_index('date').fx;f=fx.reindex(sorted(set(fx.index)|set(D))).ffill().reindex(D).to_numpy();net=lambda x:x*.999/1.001-.006;P={}
        for t,(B,O) in L.items():
            if cal[t][:7]<'2002-12':x,d,h=leave(B,O,W['we'][t+1:t+1+len(B)]);P[cal[t][:7]]=(cal[t+1:t+1+d],np.r_[net(B[:d-1]),net(x)])
        for t,(B,O) in K.items():
            if D[t][:7]>='2002-12':x,d,h=leave(B,O,U['we'][t+1:t+1+len(B)]);v=net(B[:d])*f[t+1:t+1+d]/f[t+1];v[-1]=(net(x) if h<4 else net(B[d-1]))*f[t+d]/f[t+1];P[D[t][:7]]=(D[t+1:t+1+d],v)
        def sleeve(first,days):
            """國家籃在台股日曆上的淨值，用前一天以前的海外收盤。"""
            out=np.ones(len(days));cash=1.;free='';k=0
            for m in sorted(P):
                dd,v=P[m]
                if m<first or dd[0]<=free:continue
                i=np.searchsorted(dd,days,side='left')-1;g=i>=0;out[g]=cash*v[np.minimum(i[g],len(v)-1)];cash*=v[-1];free=dd[-1];k+=1
            return out,k
        for nm in ('台股old','台股new'):
            z=load_(nm);last_=z['last'];good=set(z['m'].t[z['m'].good]);KT={t:v for t,v in z['K'].items() if t in good};E=sorted(KT);X=sorted(z['K']);T=np.asarray(z['dates']).astype(str)
            for s in [t for t in X if t<last_][:12:3]:
                a,ka=solo(KT,z['we'],last_,s,E);b,kb=sleeve(T[s][:7],T[s:last_+1])
                for lab,nav,k in (('只做台股 S1 籃',a,ka),('只做國家籃，台幣',b,kb),('各放一半',(a+b)/2,ka+kb)):R.append(dict(資料=nm,做法=lab,起始=T[s][:7],**dict(zip(('年化','回撤'),stat(nav,T[s],T[last_]))),籃數=k))
        a=pd.DataFrame(R);a['比']=a.年化/a.回撤.abs();a.to_csv(OUT/'etf_alone.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=a.groupby(['資料','做法'],sort=False)[['年化','回撤','籃數']].mean();g['比']=g.年化/g.回撤.abs();print(g.round(2).to_string());c1=all(g.loc[(k,'國家籃'),'回撤']>max(g.loc[(k,x),'回撤'] for x in o) and g.loc[(k,'國家籃'),'比']>max(g.loc[(k,x),'比'] for x in o) for k,o in (('ETF，美元',('一直持有 SPY','等額持有全部 ETF')),('34 個指數',('一直持有標普 500','等額持有全部指數'))));c2=all(g.loc[(k,'各放一半'),'回撤']>=g.loc[(k,'只做台股 S1 籃'),'回撤']+3 and g.loc[(k,'各放一半'),'比']>=g.loc[(k,'只做台股 S1 籃'),'比'] for k in ('台股old','台股new'));print('(a)',c1,'(b)',c2)
