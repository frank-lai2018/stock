"""第九十九階段：六成以上的股票同時急跌才買，不看大盤條件。規則見 goal80/protocol.md 的亥之九十九。

用法：python nk_full.py run 樣本… | show | vary 樣本… | check | now | today　樣本為 台股90、台股old、台股new、上櫃
today 從資料庫讀最近一年的股價（唯讀），列出最近幾天的急跌比例；達到 60% 時列出隔天開盤要買的 20 檔。每天收盤資料更新後執行。
"""
import sys,time
FUL=sys.argv[1:];sys.argv=['x.py','_']
from nk_third import *
OUT=Path(__file__).resolve().parent/'goal80';LEVEL=.60;TAIL2=22;EX4={'8%/20日':(.08,20),'5%/20日':(.05,20),'10%/20日':(.10,20),'抱5日':(None,5),'抱10日':(None,10),'抱20日':(None,20)};NEAR=(.5,.6,.7);WHO3={'電子':('半導體','其他電子'),'傳產':SIDE['傳產'],'全部股票':SIDE['全部股票']}
def run4(nm):
    L=[];A=[]
    for g,who in WHO3.items():
        if nm=='上櫃' and g!='電子':continue
        s=Panic(nm,who);w=s.wide();D=s.days(breadth=.40,allow=None,tail=TAIL2)
        if len(D):
            x=ledger(s,[(s.choose(t),t) for t in D],EX4);x['族群']=g;x['比例']=w[x.t];x['允許']=s.allow[x.t];a=ledger(s,[(s.choose(t,how='全部'),t) for t in D],{'8%/20日':(.08,20),'抱20日':(None,20)}).groupby('t')[['8%/20日','抱20日']].mean();x['全部8']=a['8%/20日'].reindex(x.t).to_numpy();x['全部20']=a['抱20日'].reindex(x.t).to_numpy();x['指數20']=s.ix[np.minimum(x.t+21,s.n-1)]/s.ix[x.t+1]-1;x['型態']=s.kind[x.i,x.t];L.append(x)
        F=s.days(breadth=LEVEL,allow=None,tail=2)
        for lab,lo,hi in SPAN5[nm]:
            lo=max(lo,s.dates[250]);n=(s.dates>=lo)&(s.dates<hi);y=(pd.Timestamp(s.dates[n][-1])-pd.Timestamp(s.dates[n][0])).days/365.25;z,m=fact(s.ix[n]/s.ix[n][0],y);A.append(dict(族群=g,期間=lab,做法='一直抱加權指數',年化=z,最大回撤=m))
            for ex in ('8%/20日','抱20日'):
                A.append(dict(族群=g,期間=lab,做法=f'只做恐慌 {ex}',**purse(s,F,EX4[ex],lo,hi,skip=0,unit=.05,slots=20)));A.append(dict(族群=g,期間=lab,做法=f'抱指數，恐慌換股 {ex}',**swap(s,F,EX4[ex],lo,hi)))
        del s
    x=pd.concat(L,ignore_index=True) if L else pd.DataFrame();pd.to_pickle((x,pd.DataFrame(A)),cache/f'nk_full_{SAMPLE.index(nm)}.pkl');return len(x)
def sweep(x,ex):
    """單筆與每波的成績。"""
    v=brief(x,ex)
    if v:g=x.sort_values(['樣本','t','i'],kind='stable');v['賺錢的波']=v.pop('每波勝率')
    return v
def show5():
    Z=[pd.read_pickle(cache/f'nk_full_{k}.pkl') for k in range(4)];X=pd.concat([a for a,_ in Z if len(a)],ignore_index=True);A=pd.concat([b for _,b in Z],ignore_index=True);R=[]
    for g in WHO3:
        for lo in (.4,*NEAR):
            for e in ('驗證一','挑選','驗證二','上櫃','沒看過兩段'):
                q=X[(X.族群==g)&(X.比例>=lo)&(X.組.isin(['驗證一','驗證二']) if e=='沒看過兩段' else X.組==e)]
                for ex in EX4:
                    v=sweep(q,ex)
                    if v:R.append(dict(族群=g,比例=f'{lo*100:.0f}%',組=NAME3.get(e,'1993–2000 與 2016 以後'),出場=ex,**v))
    r=pd.DataFrame(R);r.to_csv(OUT/'nk_full.csv',index=False,encoding='utf-8-sig',float_format='%.2f');r['格']=[f'{a:.0f}/{b:+.1f}（{c:.0f}筆 {d:.0f}波 {e:.0f}%波賺）' for a,b,c,d,e in zip(r.勝率,r.平均,r.筆數,r.波數,r.賺錢的波)];C=[*NAME3.values(),'1993–2000 與 2016 以後']
    print('8%／20 日：單筆勝率/每筆淨賺');print(r[r.出場=='8%/20日'].pivot(index=['族群','比例'],columns='組',values='格').reindex([(g,f'{l*100:.0f}%') for g in WHO3 for l in (.4,*NEAR)])[C].to_string());print('\n電子 60%，其他賣法');print(r[(r.族群=='電子')&(r.比例=='60%')].pivot(index='出場',columns='組',values='格').reindex(EX4)[C].to_string())
    q=X[(X.族群=='電子')&(X.比例>=LEVEL)];u=q[q.組.isin(['驗證一','驗證二'])];a,b=spread(u,'8%/20日');print('\n兩段合併 90% 範圍　勝率',a.round(0),'平均',b.round(1));v=r[(r.出場=='8%/20日')].set_index(['族群','比例','組']);V=[NAME3[e] for e in ('驗證一','驗證二','上櫃')];s1=v.loc['電子'].loc['60%'].loc[V];print('標準一',bool(((s1.勝率>=65)&(s1.平均>=1.5)).all()));p=v.loc[('電子','60%','1993–2000 與 2016 以後')];print('標準二',bool(b[0]>0 and p.賺錢的波>=70));n=[v.loc[('電子',k,'1993–2000 與 2016 以後')] for k in ('50%','70%')];print('標準三',all(k.勝率>=60 and k.平均>=1 for k in n));o=[]
    for g in ('傳產','全部股票'):k=sweep(X[(X.族群==g)&(X.比例>=LEVEL)],'8%/20日');o.append((g,k));print(g,'三段合併',{c:round(k[c],1) for c in ('筆數','波數','勝率','平均','賺錢的波','每波平均')} if k else '沒有')
    print('標準四',all(k and k['勝率']>=65 and k['平均']>=1.5 for _,k in o));A.to_csv(OUT/'nk_full_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');A['格']=[f'{x:.1f}/{y:.0f}' for x,y in zip(A.年化,A.最大回撤)];P=['1993–2000','2001–2010','2011–2015','2016 以後','上櫃 2002–2010'];print('\n帳戶 年化/最大回撤');print(A.pivot(index=['族群','做法'],columns='期間',values='格').reindex([(g,m) for g in WHO3 for m in A.做法.unique()])[P].to_string())
    q=q.sort_values(['樣本','t','i'],kind='stable').reset_index(drop=True);w=waves(q);q['波']=w.reindex(pd.MultiIndex.from_frame(q[['樣本','t']])).to_numpy();print('\n電子，每一波');W=q.groupby('波').agg(組=('組','first'),開始=('日期','min'),結束=('日期','max'),天=('t','nunique'),最高比例=('比例',lambda c:round(c.max()*100)),允許=('允許','max'),筆=('t','size'),勝率=('8%/20日',lambda c:(c>0).mean()*100),平均=('8%/20日',lambda c:c.mean()*100),抱20=('抱20日',lambda c:c.mean()*100),全部電子=('全部8',lambda c:c.mean()*100),指數20=('指數20',lambda c:c.mean()*100));W.to_csv(OUT/'nk_full_waves.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(W.round(1).to_string(index=False))
# ---------- 穩健度：規則不變，只換執行方式或鄰近的定義 ----------
VARY2={'原規則':{},'買貴 0.5%':dict(extra=.005),'隔天收盤才買':dict(late=True),'成本加倍':dict(fee=.008),'前 10 檔':dict(k=10),'急跌的全買':dict(k=9999),'急跌股隨機 20 檔':dict(how='隨機'),'跌 8%':dict(thr=.08),'跌 10%':dict(thr=.10),'看 2 日、跌 7.5%':dict(D=2,thr=.075),'看 5 日、跌 12%':dict(D=5,thr=.12),'目標 6%':dict(way=(.06,20)),'目標 10%':dict(way=(.10,20)),'最多 10 日':dict(way=(.08,10)),'最多 30 日':dict(way=(.08,30))}
def vary(nm):
    s=Panic(nm);R=[]
    for lab,c in VARY2.items():
        d={k:v for k,v in c.items() if k in ('D','thr')};D=s.days(**d,breadth=LEVEL,allow=None,tail=33 if lab=='最多 30 日' else TAIL2+1);way=c.get('way',(.08,20));O=s.O
        if c.get('late'):s.O=np.c_[s.C[:,:1],s.C[:,1:]]   # 用當天收盤價當買價，之後的開盤仍用原本的
        for t in D:
            i=s.choose(t,**d,k=c.get('k',20),how=c.get('how','跌最多'))
            if not len(i):continue
            if c.get('late'):
                e=s.C[i,t+1].astype(float);a=np.arange(t+2,min(t+2+M,s.n));o,h,b=O[i][:,a]/e[:,None],s.H[i][:,a]/e[:,None],s.stuck[i][:,a];T,N=way;r=np.empty(len(i));y=np.empty(len(i),int)
                for q in range(len(i)):
                    for u in range(len(a)):
                        if b[q,u]:continue
                        if u>=N:r[q],y[q]=COST(o[q,u]),a[u];break
                        if h[q,u]>=up_to(T):r[q],y[q]=COST(max(o[q,u],up_to(T))),a[u];break
                    else:r[q],y[q]=COST(s.C[i[q],a[-1]]/e[q]),a[-1]
            else:r,y=s.leave(i,t,*way)
            if c.get('extra'):   # 買價高 extra，達標價也跟著提高，重新逐日判斷
                e=s.O[i,t+1].astype(float)*(1+c['extra']);a=np.arange(t+1,min(t+1+M,s.n));o,h,b=O[i][:,a]/e[:,None],s.H[i][:,a]/e[:,None],s.stuck[i][:,a];T,N=way
                for q in range(len(i)):
                    for u in range(len(a)):
                        if b[q,u]:continue
                        if u>=N:r[q],y[q]=COST(o[q,u]),a[u];break
                        if h[q,u]>=up_to(T):r[q],y[q]=COST(max(o[q,u],up_to(T))) if u else COST(up_to(T)),a[u];break
            R.append(pd.DataFrame(dict(做法=lab,樣本=nm,組=s.era[t],t=t,日期=s.dates[t],i=i,r=r-c.get('fee',0.),出r=y,型態=s.kind[i,t])))
        s.O=O
    x=pd.concat(R,ignore_index=True);x.to_pickle(cache/f'nk_vary_{SAMPLE.index(nm)}.pkl');return len(x)
def check2():
    X=pd.concat([pd.read_pickle(cache/f'nk_vary_{k}.pkl') for k in range(4)],ignore_index=True);R=[]
    for lab in VARY2:
        for e in ('驗證一','挑選','驗證二','上櫃','沒看過兩段'):
            q=X[(X.做法==lab)&(X.組.isin(['驗證一','驗證二']) if e=='沒看過兩段' else X.組==e)];v=brief(q,'r')
            if v:R.append(dict(做法=lab,組=NAME3.get(e,'1993–2000 與 2016 以後'),**v))
    r=pd.DataFrame(R);r.to_csv(OUT/'nk_full_vary.csv',index=False,encoding='utf-8-sig',float_format='%.2f');r['格']=[f'{a:.0f}/{b:+.1f}（{c:.0f}波，{d:.0f}%賺）' for a,b,c,d in zip(r.勝率,r.平均,r.波數,r.每波勝率)];print(r.pivot(index='做法',columns='組',values='格').reindex(VARY2)[[*NAME3.values(),'1993–2000 與 2016 以後']].to_string());x=X[X.做法=='原規則'];o=[]
    for e in ('驗證一','挑選','驗證二','上櫃'):
        q=x[x.組==e];b=q[q.型態==0].groupby(['樣本','t']).r.mean();a=q[q.型態>0].groupby(['樣本','t']).r.mean();d=(a-b).dropna()*100;o.append(dict(組=NAME3[e],有書中看漲型態=int((q.型態>0).sum()),勝率=(q[q.型態>0].r>0).mean()*100,平均=q[q.型態>0].r.mean()*100,沒有型態勝率=(q[q.型態==0].r>0).mean()*100,沒有型態平均=q[q.型態==0].r.mean()*100,同日差=d.mean(),天數=len(d)))
    print('\n恐慌日當天有沒有書中的看漲型態');print(pd.DataFrame(o).round(1).to_string(index=False));z=x[x.樣本!='上櫃'];z=z.sort_values(['樣本','t','i'],kind='stable').reset_index(drop=True);z=z[lone(z,'出r')];h=(z.出r-z.t);print('\n電子四段合計（不含上櫃）',len(z),'筆，持有日數 中位',h.median(),'平均',round(h.mean(),1),'｜5 日內賣掉',round((h<=5).mean()*100),'%｜賺均',round(z.r[z.r>0].mean()*100,1),'賠均',round(z.r[z.r<=0].mean()*100,1),'賠超過 20% 的',round((z.r<-.2).mean()*100,1),'% 最差',round(z.r.min()*100,1));y=z.groupby(z.日期.str[:4]).agg(天=('t','nunique'),筆=('r','size'),勝率=('r',lambda c:(c>0).mean()*100),平均=('r',lambda c:c.mean()*100));print(y.round(1).T.to_string())
def today(days=8):
    """用資料庫最新的還原股價計算急跌比例。流動性條件與研究相同。"""
    from goal_snapshot import pull
    q=pull("select p.stock_id,s.name,trade_date::text d,close::float8*adj_factor::float8 c,close::float8 raw,amount::float8 a from price_daily p join stock s using(stock_id) where security_type='stock' and market in ('上市','上櫃') and p.stock_id ~ '^[0-9]{4}$' and close>0 and trade_date>=(select max(trade_date) from price_daily where stock_id='2330')-380",dtype={'stock_id':str});f=lambda k:q.pivot(index='stock_id',columns='d',values=k);c=f('c');keep=c.notna().sum()>=1000;c=c.loc[:,keep];raw=f('raw').reindex(columns=c.columns);a=f('a').reindex(columns=c.columns).fillna(0);name=q.drop_duplicates('stock_id').set_index('stock_id').name;last=c.ffill(axis=1);live=c.notna();ok=(live.T.rolling(250,min_periods=200).sum().T>=np.minimum(245,live.shape[1]-5))&(a.T.rolling(20,min_periods=15).mean().T>=2e7)&(raw>=10)&~((last.T.pct_change().abs()>.105).rolling(60,min_periods=1).max().T>0);r=last.T.pct_change(3).T;g=pd.Series(groups(c.index.to_numpy(str)),index=c.index);g=g.where(~g.isin(['半導體','其他電子']),'電子');R=[]
    for d in c.columns[-days:]:R.append(dict(日期=d,**{k:round(((r[d]<=-.09)&ok[d]&m).sum()/max((ok[d]&m).sum(),1)*100,1) for k,m in (('電子',g=='電子'),('傳產',g=='傳產'),('全部股票',g!=''))},合格電子=int((ok[d]&(g=='電子')).sum())))
    print('急跌比例（%）：合格股票中，3 個交易日跌 9% 以上的占比');print(pd.DataFrame(R).to_string(index=False));d=c.columns[-1];w=R[-1]['電子']
    if w>=LEVEL*100:i=r[d][(r[d]<=-.09)&ok[d]&(g=='電子')].sort_values().index[:20];print(f'\n{d} 達到全面恐慌。下一個交易日開盤，每檔 5%，盤中淨賺 8%（買價的 {up_to(.08):.3f} 倍）就賣，否則第 20 個交易日開盤後賣：');print(pd.DataFrame(dict(代號=i,名稱=name.reindex(i).to_numpy(),收盤=raw.loc[i,d].to_numpy(),三日跌幅=(r[d][i]*100).round(1).to_numpy())).to_string(index=False))
    else:print(f'\n{d} 電子股急跌比例 {w}%，沒有達到 60%，不買。')
if __name__=='__main__':
    if not FUL:sys.exit(__doc__)
    table();t0=time.time()
    if FUL[0]=='run':
        for nm in FUL[1:]:print(nm,run4(nm),round(time.time()-t0),'秒',flush=True)
    if FUL[0]=='show':show5()
    if FUL[0]=='vary':
        for nm in FUL[1:]:print(nm,vary(nm),round(time.time()-t0),'秒',flush=True)
    if FUL[0]=='check':check2()
    if FUL[0]=='today':today()
    if FUL[0]=='now':now()
