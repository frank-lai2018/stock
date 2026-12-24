"""第四十六階段：整籃買賣的資金怎麼分。規則見 goal80/protocol.md 的亥之四十六。

用法：python book_lots.py run 樣本 | show　樣本為 book_now 的十個與 book_abroad2 的七個
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
LOT=sys.argv[1:];sys.argv=['book_basket.py','_']
from book_basket import *
# 名稱：(份數, 每份檔數, 兩次買進至少隔幾個月)
WAYS={'甲 1 份 20 檔':(1,20,1),'乙 2 份 20 檔':(2,20,1),'丙 4 份 20 檔':(4,20,1),'丁 2 份 10 檔':(2,10,1),'戊 4 份 5 檔':(4,5,1),'己 4 份 20 檔隔 3 月':(4,20,3),'庚 4 份 5 檔隔 3 月':(4,5,3)}
def setup(nm):
    """面板、週末、合格月底的前 20 檔、大盤條件允許的月底、帳戶最後一天。"""
    p,_=panel_of(nm);lo,hi={'台股old':('2000-12','2011'),'台股new':('2010-12','2099'),'台股90':('1993','2001'),'美股':('1984-12','2099')}.get(nm,('1990','2099'));A={t:v for t,v in calm_at(p,month_ends(p),20).items() if lo<=p.dates[t]<hi};f=0
    if nm[:2]=='台股' or nm=='美股':d,v=sample_(nm)[1:]
    else:
        f=int(np.argmax(np.isfinite(p.index)));A={t:v for t,v in A.items() if t>=f+250};d,v=(p.dates[f:],pd.Series(p.index).ffill().to_numpy(float)[f:]) if nm in NEW7 else sample_(nm)[1:]
    st=months(np.asarray(d).astype(str),v);st.index=st.index.str[:7];good={t for t in A if st.loc[p.dates[t][:7]].run<20 and st.loc[p.dates[t][:7]].gap15>=10}
    return p,week_end(p.dates),A,good,int(np.flatnonzero(p.dates<'2001')[-1]) if nm=='台股90' else p.n-1
def account(K,we,E,good,mon,last,s,parts,m,gap):
    """依序處理每個可買的月底。每一份買進時，未來的價值就已決定，直接寫進現金與持股兩條序列。"""
    N=last-s+1;cash=np.ones(N);hold=np.zeros(N);busy=[];prev=-99;done=[]
    for e in E:
        if e<s or e not in good or e+1>last or e not in K or mon[e]-prev<gap or sum(z>e for z in busy)>=parts:continue
        B,O=K[e][m];n=min(len(B),last-e);x,d,h=leave(B[:n],O[:n],we[e+1:e+1+n]);amt=min((cash[e-s]+hold[e-s])/parts,cash[e-s])
        if amt<=1e-9:continue
        z=e+d if h<4 else last+1;cash[e+1-s:]-=amt;k=min(z,last+1)-e-1;hold[e+1-s:e+1-s+k]+=amt*(1+np.array([COST(b) for b in B[:k]]));busy.append(z);prev=mon[e]
        if h<4:cash[z-s:]+=amt*(1+COST(x));done.append(COST(x))
    return cash+hold,hold/(cash+hold),done
if __name__=='__main__':
    table();t0=time.time()
    if LOT[0]=='run':
        nm=LOT[1];p,we,A,good,last=setup(nm);E=sorted(A);mon={t:int(p.dates[t][:4])*12+int(p.dates[t][5:7]) for t in E};K={};rows=[];rng=np.random.default_rng(7)
        for t in sorted(good):
            if t+3>=p.n:continue
            i=A[t];i=i[p.can[i,t+1]];L=min(962,p.n-1-t);o,c=(np.asarray(x) for x in p.paths(i,np.full(len(i),t),L)[2:]);K[t]={m:(c[:m].mean(0),o[:m].mean(0)) for m in (20,10,5)}
            if t+961>=p.n:continue
            w=we[t+1:t+1+L];r=dict(樣本=nm,月份=p.dates[t][:7])
            for m in (20,10,5):x,d,_=leave(*K[t][m],w);r[f'每籃{m}']=COST(x);r[f'最深{m}']=K[t][m][0][:d].min()-1
            ok=np.flatnonzero(p.ok[:,t]&p.can[:,t+1]);q=[]
            for _ in range(3):j=rng.choice(ok,min(20,len(ok)),replace=False);o,c=(np.asarray(x) for x in p.paths(j,np.full(len(j),t),L)[2:]);x,d,_=leave(c.mean(0),o.mean(0),w);q.append((COST(x),c.mean(0)[:d].min()-1))
            r['隨機每籃']=np.mean([a for a,_ in q]);r['隨機勝率']=np.mean([a>0 for a,_ in q]);r['隨機最深']=np.mean([b for _,b in q]);rows.append(r)
        acc=[]
        for s in [t for t in E if t<last][:12:3]:
            for lab,(parts,m,gap) in WAYS.items():nav,use,done=account(K,we,E,good,mon,last,s,parts,m,gap);y=(pd.Timestamp(p.dates[last])-pd.Timestamp(p.dates[s])).days/365.25;a,b=quality(nav,y);acc.append(dict(樣本=nm,做法=lab,起始=p.dates[s][:7],年化=a,回撤=b,投入=use.mean()*100,籃數=len(done),勝率=np.mean(np.array(done)>0)*100 if done else np.nan))
        pd.DataFrame(rows).to_pickle(cache/f'book_lots_{(ALL+NEW7).index(nm)}.pkl');pd.DataFrame(acc).to_pickle(cache/f'book_lots_acc_{(ALL+NEW7).index(nm)}.pkl');print(nm,len(rows),round(time.time()-t0),'秒')
    if LOT[0]=='show':
        a=pd.concat([pd.read_pickle(cache/f'book_lots_acc_{k}.pkl') for k in range(17)],ignore_index=True);b=pd.read_csv(OUT/'gate.csv',encoding='utf-8-sig');b=b[b.條件=='乙 現行 20'];b=pd.DataFrame(dict(樣本=b.樣本,做法='S1 現行',起始=b.起始,年化=b.年化,回撤=b.最大回撤,投入=b.投入,籃數=np.nan,勝率=np.nan));a=pd.concat([b,a],ignore_index=True);a.to_csv(OUT/'lots_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=a.groupby(['樣本','做法'],sort=False)[['年化','回撤','投入']].mean();N=['S1 現行',*WAYS];S=ALL+NEW7
        for c in ('年化','回撤'):x=g[c].unstack()[N].reindex(S);print('\n'+c);print(x.round(1).to_string())
        z=pd.concat([pd.read_pickle(cache/f'book_lots_{k}.pkl') for k in range(17)],ignore_index=True);z.to_csv(OUT/'lots.csv',index=False,encoding='utf-8-sig',float_format='%.4f');out=[]
        for lab,names in (('挑選',ALL),('驗證',NEW7),('全部',S)):
            x=g.loc[names].groupby('做法',sort=False).mean().reindex(N);x['比']=x.年化/x.回撤.abs();q=z[z.樣本.isin(names)];x['每籃勝率']=[np.nan]+[(q[f'每籃{m}']>0).mean()*100 for _,m,_ in WAYS.values()];x['每籃平均']=[np.nan]+[q[f'每籃{m}'].mean()*100 for _,m,_ in WAYS.values()];b=x.loc['S1 現行'];x['通過']=(x.年化>=b.年化)&(x.回撤>=b.回撤-1)&(x.每籃勝率>=90)&(x.每籃平均>=12);print('\n'+lab,len(q),'籃');print(x.round(2).to_string());out.append(x.reset_index().assign(組=lab));print('最深平均 S1',round(q.最深20.mean()*100,1),'隨機',round(q.隨機最深.mean()*100,1),'｜S1 較淺的月份',round((q.最深20>q.隨機最深).mean()*100,1),'%｜最深低於 −30% 的比例 S1',round((q.最深20<-.3).mean()*100,1),'隨機',round((q.隨機最深<-.3).mean()*100,1),'｜隨機勝率',round(q.隨機勝率.mean()*100,1),round(q.隨機每籃.mean()*100,1))
        pd.concat(out).to_csv(OUT/'lots_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f');y=z.groupby('樣本',sort=False)[['最深20','隨機最深']].mean().mul(100).round(1);print(y.T.to_string())
