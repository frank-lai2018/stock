"""第九十八階段：20 個交易日內的第 3 個恐慌日才開始買，每檔 2.5% 分批。規則見 goal80/protocol.md 的亥之九十八。

用法：python nk_third.py run 樣本… | show | now　樣本為 台股90、台股old、台股new、上櫃。now 列出最近的恐慌日與大盤狀態
"""
import sys,time
THI=sys.argv[1:];sys.argv=['x.py','_']
from nk_more import *
OUT=Path(__file__).resolve().parent/'goal80';EX3=('8%/20日','抱20日','10%/40日');NEED2=2;BACK=20
def order_of(D):
    """每個恐慌日之前 20 個交易日內已經有幾個恐慌日。"""
    D=np.sort(np.asarray(D));return {int(t):int(((D<t)&(D>=t-BACK)).sum()) for t in D}
def purse(s,D,way,lo,hi,skip=NEED2,per=20,unit=.025,slots=40):
    """帳戶：每次最多買 per 檔，每檔淨值的 unit，最多 slots 檔。回傳年化、最大回撤、平均在場、筆數、勝率與平均。"""
    T,N=way;k=order_of(D);S={t for t,v in k.items() if v>=skip};days=np.flatnonzero((s.dates>=lo)&(s.dates<hi));a,b=max(days[0],250),days[-1];cash=1.;hold={};nav=[];inn=[];plan=[];R=[]
    for t in range(a,b+1):
        for i,amt in plan:
            if s.can[i,t] and cash>1e-9:r,y=s.leave(np.array([i]),t-1,T,N);amt=min(amt,cash);cash-=amt;hold[i]=(amt,float(s.O[i,t]),int(y[0]),float(r[0]));R.append(float(r[0]))
        plan=[]
        for i in [i for i,v in hold.items() if v[2]==t]:v=hold.pop(i);cash+=v[0]*(1+v[3])
        val=cash+sum(v[0]*float(s.C[i,t])/v[1]*.994 for i,v in hold.items());nav.append(val);inn.append(1-cash/val)
        if t in S and t+1<=b and len(hold)<slots:plan=[(int(i),val*unit) for i in s.choose(t,k=3*slots) if int(i) not in hold][:min(per,slots-len(hold))]
    y=(pd.Timestamp(s.dates[b])-pd.Timestamp(s.dates[a])).days/365.25;z,m=fact(np.array(nav),y);R=np.array(R);return dict(年化=z,最大回撤=m,在場=np.mean(inn)*100,筆數=len(R),勝率=(R>0).mean()*100 if len(R) else np.nan,平均=R.mean()*100 if len(R) else np.nan)
def run3(nm):
    A=[]
    for g,who in (('電子',('半導體','其他電子')),*([] if nm=='上櫃' else [(k,SIDE[k]) for k in ('傳產','全部股票')])):
        s=Panic(nm,who);D=s.days(tail=2)
        for lab,lo,hi in SPAN5[nm]:
            lo=max(lo,s.dates[250])
            for ex in EX3:
                for w,z in (('每個恐慌日，5%',dict(skip=0,unit=.05,slots=20)),('每個恐慌日，2.5%',dict(skip=0)),('第 3 個起，2.5%',{}),('第 3 個起，5%',dict(unit=.05,slots=20))):A.append(dict(族群=g,期間=lab,出場=ex,買法=w,**purse(s,D,WAY[ex],lo,hi,**z)))
        del s
    A=pd.DataFrame(A);A.to_pickle(cache/f'nk_third_{SAMPLE.index(nm)}.pkl');return A
def late(x):
    """單筆資料只留下第 3 個以後的恐慌日。"""
    o={}
    for n,q in x[['樣本','t']].drop_duplicates().groupby('樣本'):o.update({(n,t):v for t,v in order_of(q.t).items()})
    return x[np.array([o[(a,b)]>=NEED2 for a,b in zip(x.樣本,x.t)],bool)] if len(x) else x
def show4():
    E=load2()[0]['主'];Z=[pd.read_pickle(cache/f'nk_more_{k}.pkl') for k in range(3)];B={'電子':E,**{g:pd.concat([z[g] for z in Z if len(z[g])],ignore_index=True) for g in ('傳產','全部股票')}};R=[]
    for g,x in B.items():
        for ex in EX3:
            for e in ('驗證一','挑選','驗證二','上櫃'):
                for lab,y in (('每個恐慌日',x),('第 3 個起',late(x))):
                    v=brief(y[y.組==e],ex)
                    if v:R.append(dict(族群=g,出場=ex,期間=NAME3[e],買法=lab,**v))
    r=pd.DataFrame(R);r.to_csv(OUT/'nk_third.csv',index=False,encoding='utf-8-sig',float_format='%.2f');r['格']=[f'{a:.1f}/{b:+.1f}（{c:.0f}筆 {d:.0f}波）' for a,b,c,d in zip(r.勝率,r.平均,r.筆數,r.波數)];C=[NAME3[e] for e in ('驗證一','挑選','驗證二','上櫃')];print('單筆勝率/每筆淨賺');print(r.pivot(index=['族群','出場','買法'],columns='期間',values='格').reindex([(g,x,b) for g in B for x in EX3 for b in ('每個恐慌日','第 3 個起')])[C].to_string())
    q=r[(r.族群=='電子')&(r.出場=='8%/20日')].set_index(['買法','期間']);V=[NAME3[e] for e in ('驗證一','驗證二','上櫃')];n,o=q.loc['第 3 個起'],q.loc['每個恐慌日'];print('\n標準一',bool(((n.勝率[V]>=60)&(n.平均[V]>=1)).all()),'標準二 差距',(n.平均-o.平均)[V].round(2).to_dict(),bool(((n.平均-o.平均)[V]>=.5).all()))
    x=late(E)
    for ex in EX3:
        for e in ('驗證一','挑選','驗證二','上櫃'):a,b=spread(x[x.組==e],ex);print(ex,NAME3[e],'90% 範圍　勝率',a.round(0),'平均',b.round(1))
    A=pd.concat([pd.read_pickle(cache/f'nk_third_{k}.pkl') for k in range(4)],ignore_index=True);A.to_csv(OUT/'nk_third_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');A['格']=[f'{a:.1f}/{b:.0f}（{c:.0f}%）' for a,b,c in zip(A.年化,A.最大回撤,A.在場)];P=['1993–2000','2001–2010','2011–2015','2016 以後','上櫃 2002–2010'];print('\n帳戶：年化/最大回撤（平均在場）');print(A.pivot(index=['族群','出場','買法'],columns='期間',values='格').reindex([(g,x,b) for g in ('電子','傳產','全部股票') for x in EX3 for b in A.買法.unique()])[P].to_string())
    a=A[(A.族群=='電子')&(A.出場=='8%/20日')].set_index(['買法','期間']);V=['1993–2000','2016 以後','上櫃 2002–2010'];n,o=a.loc['第 3 個起，2.5%'],a.loc['每個恐慌日，5%'];print('\n標準三　回撤淺',(n.最大回撤-o.最大回撤)[V].round(1).to_dict(),'年化差',(n.年化-o.年化)[V].round(1).to_dict())
    y=x[x.樣本!='上櫃'].copy();y['年']=y.日期.str[:4];Y=pd.DataFrame([dict(年=k,**{f'{ex}{c}':brief(q,ex)[c] for ex in ('8%/20日','抱20日') for c in ('筆數','勝率','平均')}) for k,q in y.groupby('年')]);Y.to_csv(OUT/'nk_third_year.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print('\n逐年（電子，第 3 個起）');print(Y.round(1).to_string(index=False))
def now():
    s=Panic('台股new');n=s.n;w=s.wide();D=s.days(tail=0);k=order_of(D);print('資料到',s.dates[-1],'大盤條件（最近月底）','允許' if s.allow[-1] else '不允許','｜加權指數',round(s.ix[-1],1),'近 20 日',f'{s.ix20[-1]*100:+.1f}%');q=pd.DataFrame(dict(日期=s.dates,急跌比例=w*100,允許=s.allow,指數20日=s.ix20*100)).iloc[-12:];print(q.round(1).to_string(index=False));print('最近 8 個恐慌日',[(s.dates[t],round(w[t]*100),f'第{k[t]+1}個') for t in sorted(k)[-8:]])
if __name__=='__main__':
    if not THI:sys.exit(__doc__)
    table();t0=time.time()
    if THI[0]=='run':
        for nm in THI[1:]:run3(nm);print(nm,round(time.time()-t0),'秒',flush=True)
    if THI[0]=='show':show4()
    if THI[0]=='now':now()
