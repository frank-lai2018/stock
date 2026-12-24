"""第三十八階段：台股與美股共用一個 S1 帳戶。規則見 goal80/protocol.md 的亥之三十八。

用法：python book_two.py run old|new | show
匯率為聯準會 H.10 每日新台幣匯率，存在 cache/fx/ntd.csv
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
DUO=sys.argv[1:];sys.argv=['book_slots.py','_']
from book_slots import *
MODE=['甲 只做台股','乙 台股優先','丙 各一半','丁 共用 20 檔'];G38,S38=SPEED['中'],.40
def joint(P,use,fx,days,at,mode,slots=20,hair=0.):
    """逐日模擬。P、use、at 為 {1: 台股, 2: 美股}。days 為兩地交易日的聯集。hair 為美股每筆扣掉的報酬。回傳淨值、投入比例、交易。"""
    we={m:week_end(P[m].dates) for m in P};cash=1.;pos={};due=[];nav=[];used=[];T=[];seen={1:None,2:None};ok1={P[1].dates[t][:7]:bool(len(v)) for t,v in use[1].items()};ok2={P[2].dates[t][:7]:bool(len(v)) for t,v in use[2].items()}
    worth=lambda q,x,r:q['a']*(x/q['e']*.999/1.001*(r/q['fx'] if q['m']==2 else 1.)-.006-(hair if q['m']==2 else 0.))
    for d,r in zip(days,fx):
        c={m:at[m].get(d) for m in P};eq=nav[-1] if nav else 1.;wait=[]
        for m,i in due:
            k=c[m]
            if k is None:wait.append((m,i));continue   # 該市場休市，等下一個開盤日
            if (m,i) in pos or not P[m].can[i,k] or sum(q['b'] for q in pos.values())+eq/slots>eq*1.0001 or eq/slots>cash*1.0001:continue
            cash-=eq/slots;pos[(m,i)]=dict(m=m,i=i,e=float(P[m].o[i,k]),a=eq/slots,b=eq/slots,fx=r,j=-1,sell=False,d=d)
        due=wait
        for key,q in list(pos.items()):
            m,i=key;k=c[m]
            if k is None:continue
            p=P[m];q['j']+=1;j=q['j'];px=None;live=np.isfinite(p.c[i,k])
            if live:
                o,h=float(p.o[i,k]),float(p.h[i,k]);goal=q['e']*(1+G38[j])
                if q['sell']:px=o
                elif h>=goal*(1-EPS):px=max(goal,o) if j and G38[j]<G38[j-1] else goal
            if px is None and j>=len(G38)-1:px=float(p.last[i,k])
            if px is None and live and we[m][k] and float(p.c[i,k])<=q['e']*(1-S38)*(1+EPS):q['sell']=True
            if px is not None:v=worth(q,px,r);cash+=v;T.append((m,q['d'],d,v/q['a']-1));del pos[key]
        for m in P:
            if c[m] is not None:seen[m]=c[m]
        v=sum(worth(q,float(P[q['m']].last[q['i'],seen[q['m']]]),r) for q in pos.values());nav.append(cash+v);used.append(v/(cash+v))
        for m in P:
            k=c[m]
            if k is None or k not in use[m]:continue
            mo=d[:7];free=slots-len(pos)-len(due);L=[int(i) for i in use[m][k] if (m,int(i)) not in pos and (m,int(i)) not in due]
            if mode[0]=='甲' and m==2:L=[]
            if mode[0]=='乙' and m==2 and ok1.get(mo,False):L=[]
            if mode[0]=='丙':free=min(free,slots//2-sum(a==m for a,_ in [*pos,*due]))
            if mode[0]=='丁' and m==1 and ok2.get(mo,False):free=(free+1)//2
            due+=[(m,i) for i in L[:max(free,0)]]
    return np.array(nav),np.array(used),pd.DataFrame(T,columns=['市場','買','賣','r'])
if __name__=='__main__':
    table();t0=time.time()
    if DUO[0]=='run':
        tag=DUO[1];p1,u1=sample('台股'+tag);p2,u2=sample('美股');F=pd.read_csv(cache/'fx/ntd.csv').set_index('date').fx;at={1:{d:k for k,d in enumerate(p1.dates)},2:{d:k for k,d in enumerate(p2.dates)}};last=p1.dates[-1];cut='2011' if tag=='old' else '2099';rows=[]
        for t in sorted(u1)[:12:3]:
            s=p1.dates[t];days=sorted({d for d in p1.dates if s<=d<=last}|{d for d in p2.dates if s<=d<=last});fx=F.reindex(sorted(set(F.index)|set(days))).ffill().reindex(days).to_numpy();use={1:{k:v for k,v in u1.items() if k>=t},2:{k:v for k,v in u2.items() if s[:7]<=p2.dates[k][:7] and p2.dates[k]<cut and p2.dates[k]<=last}};y=(pd.Timestamp(days[-1])-pd.Timestamp(s)).days/365.25
            for mode in MODE:
                for hair in ((0.,) if mode[0]=='甲' else (0.,.02)):
                    n,u,T=joint({1:p1,2:p2},use,fx,days,at,mode,hair=hair);a,b=quality(n,y);w=T[T.市場==2];rows.append(dict(期間='2001–2013' if tag=='old' else '2011–2026',做法=mode,美股扣減=hair*100,起始=s[:7],年化=a,最大回撤=b,最差一年=worst12(n,250),平均投入=u.mean()*100,交易數=len(T),勝率=(T.r>0).mean()*100,每筆=T.r.mean()*100,美股筆數=len(w),美股勝率=(w.r>0).mean()*100 if len(w) else np.nan,美股每筆=w.r.mean()*100 if len(w) else np.nan))
        pd.DataFrame(rows).to_pickle(cache/f'book_two_{tag}.pkl');print(tag,round(time.time()-t0),'秒')
    if DUO[0]=='show':
        t=pd.concat([pd.read_pickle(cache/f'book_two_{k}.pkl') for k in ('old','new')]);t.to_csv(OUT/'two_markets.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=t.groupby(['期間','美股扣減','做法'],sort=False)[['年化','最大回撤','最差一年','平均投入','交易數','勝率','每筆','美股筆數','美股勝率','美股每筆']].mean();g['比']=g.年化/g.最大回撤.abs();print(g.round(2).to_string());E=['2001–2013','2011–2026'];b={e:g.loc[(e,0.,MODE[0])] for e in E}
        for h in (0.,2.):
            for m in MODE[1:]:x={e:g.loc[(e,h,m)] for e in E};a=[x[e].年化-b[e].年化 for e in E];q=[x[e].最大回撤-b[e].最大回撤 for e in E];print(m,'扣減',h,'年化差',np.round(a,2),'回撤差',np.round(q,2),'比',np.round([x[e].比 for e in E],2),'通過',min(a)>=-.5 and min(q)>0 and np.mean(q)>=2)
        print('甲 的比',[round(b[e].比,2) for e in E])
