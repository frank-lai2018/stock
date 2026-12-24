"""第九十七階段：恐慌日做法換族群再驗證，和直接買大盤比較，以及平常抱大盤、恐慌才換股。規則見 goal80/protocol.md 的亥之九十七。

用法：python nk_more.py other 樣本… | index | swap 樣本… | show　樣本為 台股90、台股old、台股new（swap 另有 上櫃）
"""
import sys,time
MOR=sys.argv[1:];sys.argv=['x.py','_']
from nk_panic import *
OUT=Path(__file__).resolve().parent/'goal80';SIDE={'傳產':('傳產',),'金融':('金融',),'生技':('生技',),'全部股票':('半導體','其他電子','傳產','金融','生技')};E3=['驗證一','挑選','驗證二'];NAME3={'驗證一':'1993–2000','挑選':'2001–2015','驗證二':'2016 以後','上櫃':'上櫃 2002–2010'};SWITCH=.00385
def other(nm):
    T={}
    for g,who in SIDE.items():
        s=Panic(nm,who);D=s.days();T[g]=ledger(s,[(s.choose(t),t) for t in D]);T[g+'｜全部']=ledger(s,[(s.choose(t,how='全部'),t) for t in D[::1 if g!='全部股票' else 3]]);del s
    pd.to_pickle(T,cache/f'nk_more_{SAMPLE.index(nm)}.pkl');return {k:len(v) for k,v in T.items()}
def ohlc():
    """加權指數開高低收，1997 年 7 月起。"""
    from book_bar6 import load
    z=load('^TWII');z=z[(z.h>=z.l)&(z.c>0)].copy();z['d']=z.d.astype(str);return z.set_index('d')
def index_test():
    """電子恐慌日隔天開盤買加權指數，抱 N 日，和急跌股同一波相比。成本用 ETF 的 0.385% 加滑價。"""
    T,_=load2();x=T['主'];z=ohlc();o,h,c=z.o.to_numpy(float),z.h.to_numpy(float),z.c.to_numpy(float);pos={d:k for k,d in enumerate(z.index)};net=lambda g:g*.999/1.001-1-.00385;R=[]
    for (nm,t,d,g),q in x.groupby(['樣本','t','日期','組']):
        k=pos.get(d)
        if k is None or k+22>=len(o):continue
        r=dict(樣本=nm,t=t,日期=d,組=g,指數20=net(o[k+21]/o[k+1]),指數10=net(o[k+11]/o[k+1]))
        for ex in ('8%/20日','抱10日','抱20日','10%/40日'):r[ex]=q[ex].mean()
        R.append(r)
    r=pd.DataFrame(R).sort_values(['樣本','t']);w=waves(r).to_numpy();r['波']=w;B=r.groupby(['組','波'])[['抱20日','指數20','抱10日','指數10']].mean().reset_index();o_=[]
    for g in G4:
        v=B[B.組==g]
        if len(v):e=v.抱20日-v.指數20;o_.append(dict(組=NAME3[g] if g!='挑選' else '2001–2015',波數=len(v),急跌股20日=v.抱20日.mean()*100,指數20日=v.指數20.mean()*100,差=e.mean()*100,急跌股較高的波=(e>0).mean()*100,急跌股上漲的波=(v.抱20日>0).mean()*100,指數上漲的波=(v.指數20>0).mean()*100,急跌股10日=v.抱10日.mean()*100,指數10日=v.指數10.mean()*100))
    o_=pd.DataFrame(o_);o_.to_csv(OUT/'nk_more_index.csv',index=False,encoding='utf-8-sig',float_format='%.2f');return o_
def swap(s,D,way,lo,hi,slots=20,unit=.05):
    """平常 100% 抱加權指數。恐慌日隔天把每檔 unit 的資金由指數換成急跌股，賣掉後放回指數。day 之間的指數用收盤計算。"""
    T,N=way;days=np.flatnonzero((s.dates>=lo)&(s.dates<hi));a,b=max(days[0],250),days[-1];base=1.;hold={};nav=[];plan=[];S=set(int(t) for t in D);inn=[]
    for t in range(a,b+1):
        if t>a:base*=s.ix[t]/s.ix[t-1]
        for i,amt in plan:
            if s.can[i,t] and base>1e-9:r,y=s.leave(np.array([i]),t-1,T,N);amt=min(amt,base);base-=amt;hold[i]=(amt*(1-SWITCH*.63),float(s.O[i,t]),int(y[0]),float(r[0]))   # 賣指數基金 0.2425%
        plan=[]
        for i in [i for i,v in hold.items() if v[2]==t]:v=hold.pop(i);base+=v[0]*(1+v[3])*(1-SWITCH*.37)   # 買回 0.1425%
        val=base+sum(v[0]*float(s.C[i,t])/v[1]*.994 for i,v in hold.items());nav.append(val);inn.append(1-base/val)
        if t in S and t+1<=b and len(hold)<slots:plan=[(int(i),val*unit) for i in s.choose(t,k=2*slots) if int(i) not in hold][:slots-len(hold)]
    y=(pd.Timestamp(s.dates[b])-pd.Timestamp(s.dates[a])).days/365.25;z,m=fact(np.array(nav),y);return dict(年化=z,最大回撤=m,換股比重=np.mean(inn)*100)
SPAN5={'台股90':[('1993–2000','1993-01','2001')],'台股old':[('2001–2010','2001','2011')],'台股new':[('2011–2015','2011','2016'),('2016 以後','2016','2099')],'上櫃':[('上櫃 2002–2010','2002','2011')]}
def swaps(nm):
    s=Panic(nm);D=s.days(tail=2);R=[]
    for lab,lo,hi in SPAN5[nm]:
        lo=max(lo,s.dates[250]);n=(s.dates>=lo)&(s.dates<hi);ix=s.ix[n];z,m=fact(ix/ix[0],(pd.Timestamp(s.dates[n][-1])-pd.Timestamp(s.dates[n][0])).days/365.25);R.append(dict(期間=lab,做法='一直抱加權指數',年化=z,最大回撤=m,換股比重=0.))
        for x in ('8%/20日','10%/40日','抱20日'):
            for u in (.05,.025):R.append(dict(期間=lab,做法=f'恐慌換股 {x}，每檔 {u*100:.1f}%',**swap(s,D,WAY[x],lo,hi,unit=u)))
    r=pd.DataFrame(R);r.to_pickle(cache/f'nk_swap_{SAMPLE.index(nm)}.pkl');return r
def show3():
    Z=[pd.read_pickle(cache/f'nk_more_{k}.pkl') for k in range(3)];T={k:pd.concat([z[k] for z in Z if len(z[k])],ignore_index=True) for k in Z[0]};R=[]
    for g in SIDE:
        for w,lab in (('','急跌最多 20 檔'),('｜全部','同族群全部')):
            for ex in ('8%/20日','10%/40日','抱20日'):
                for e in E3:R.append(dict(族群=g,買=lab,出場=ex,期間=NAME3[e],**brief(T[g+w][T[g+w].組==e],ex)))
    r=pd.DataFrame(R).dropna(subset=['筆數']);r.to_csv(OUT/'nk_more.csv',index=False,encoding='utf-8-sig',float_format='%.2f');r['格']=[f'{a:.1f}/{b:+.1f}（{c:.0f}筆 {d:.0f}波）' for a,b,c,d in zip(r.勝率,r.平均,r.筆數,r.波數)];print(r.pivot(index=['族群','買','出場'],columns='期間',values='格').reindex([(g,w,x) for g in SIDE for w in ('急跌最多 20 檔','同族群全部') for x in ('8%/20日','10%/40日','抱20日')])[[NAME3[e] for e in E3]].to_string())
    q=r[(r.族群=='傳產')&(r.買=='急跌最多 20 檔')];print('\n標準一',{x:bool(((v.勝率>=60)&(v.平均>=1)).all()) and len(v)==3 for x,v in q[q.出場!='抱20日'].groupby('出場')})
    if (OUT/'nk_more_index.csv').exists():print('\n乙、和加權指數比');print(pd.read_csv(OUT/'nk_more_index.csv',encoding='utf-8-sig').round(1).to_string(index=False))
    F=[cache/f'nk_swap_{k}.pkl' for k in range(4) if (cache/f'nk_swap_{k}.pkl').exists()]
    if F:a=pd.concat([pd.read_pickle(f) for f in F],ignore_index=True);a.to_csv(OUT/'nk_more_swap.csv',index=False,encoding='utf-8-sig',float_format='%.2f');a['格']=[f'{x:.1f}/{y:.1f}' for x,y in zip(a.年化,a.最大回撤)];print('\n丙、平常抱大盤，恐慌換股（年化/最大回撤）');print(a.pivot(index='做法',columns='期間',values='格').reindex(a.做法.unique())[a.期間.unique()].to_string())
if __name__=='__main__':
    if not MOR:sys.exit(__doc__)
    table();t0=time.time()
    if MOR[0]=='other':
        for nm in MOR[1:]:print(nm,other(nm),round(time.time()-t0),'秒',flush=True)
    if MOR[0]=='index':print(index_test().round(1).to_string(index=False))
    if MOR[0]=='swap':
        for nm in MOR[1:]:print(swaps(nm).round(1).to_string(index=False),round(time.time()-t0),'秒',flush=True)
    if MOR[0]=='show':show3()
