"""第四十四階段：S1 的 20 檔當成一籃一起買賣。規則見 goal80/protocol.md 的亥之四十四。

用法：python book_basket.py run 樣本 | show | more 樣本 | moreshow　樣本為 book_now 的十個與 book_abroad2 的七個
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
BAS=sys.argv[1:];sys.argv=['book_own.py','_']
from book_own import *
from book_mix import quality
G44,S44=SPEED['中'],.40
def leave(B,O,we,g=G44,S=S44):
    """整籃收盤 B 與開盤 O 的倍數。收盤達標或週收盤跌破，下一個交易日開盤賣。回傳 倍數、第幾日、原因（1 停利 2 停損 3 期滿 4 資料結束）。"""
    n=min(len(B),len(g));hit=B[:n]>=(1+g[:n])*(1-EPS);bad=we[:n]&(B[:n]<=(1-S)*(1+EPS));k=np.flatnonzero(hit|bad)
    if len(k) and k[0]+1<len(O):return float(O[k[0]+1]),int(k[0])+2,1 if hit[k[0]] else 2
    return float(B[n-1]),n,3 if n==len(g) else 4
def index_of(nm,p):
    """和面板日期對齊的當地指數。"""
    if nm=='台股90':s=pd.read_csv(cache/'index_1990.csv').set_index('trade_date').close
    elif nm[:2]=='台股':s=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close
    else:return pd.Series(p.index.astype(float)).ffill().to_numpy()
    return s.reindex(sorted(set(s.index)|set(p.dates))).ffill().reindex(p.dates).to_numpy(float)
if __name__=='__main__':
    table();t0=time.time()
    if BAS[0]=='run':
        nm=BAS[1];p,ok=panel_of(nm);we=week_end(p.dates);ix=index_of(nm,p);lo,hi={'台股old':('2000-12','2011'),'台股new':('2010-12','2099'),'台股90':('1993','2001'),'美股':('1984-12','2099')}.get(nm,('1990','2099'));A=calm_at(p,month_ends(p),20);A={t:v for t,v in A.items() if lo<=p.dates[t]<hi};last=int(np.flatnonzero(p.dates<'2001')[-1]) if nm=='台股90' else p.n-1
        if nm in NEW7 or nm not in ('台股old','台股new','台股90','美股'):
            f=int(np.argmax(np.isfinite(p.index)));A={t:v for t,v in A.items() if t>=f+250}
        good={t for t in A if p.dates[t][:7] in ok} if nm!='台股new' else None
        if good is None:st=months(*sample_(nm)[1:]);st.index=st.index.str[:7];good={t for t in A if st.loc[p.dates[t][:7]].run<20 and st.loc[p.dates[t][:7]].gap15>=10}
        elif nm!='台股new':
            d,v=(p.dates[int(np.argmax(np.isfinite(p.index))):],pd.Series(p.index).ffill().to_numpy(float)[int(np.argmax(np.isfinite(p.index))):]) if nm in NEW7 else sample_(nm)[1:];st=months(np.asarray(d).astype(str),v);st.index=st.index.str[:7];good={t for t in A if st.loc[p.dates[t][:7]].run<20 and st.loc[p.dates[t][:7]].gap15>=10}
        rows=[];K={}
        for t,i in sorted(A.items()):
            if t+3>=p.n:continue
            i=i[p.can[i,t+1]];L=min(962,p.n-1-t);o,c=(np.asarray(x) for x in p.paths(i,np.full(len(i),t),L)[2:]);B,O=c.mean(0),o.mean(0);K[t]=(B,O);full_=t+961<p.n
            if t in good and full_:
                x,d,h=leave(B,O,we[t+1:t+1+L]);r=full(p,i,np.full(len(i),t),G44,S44);q=ix[t+1:t+1+L]/ix[t];y,dy,hy=leave(q,q,we[t+1:t+1+L]);rows.append(dict(樣本=nm,月份=p.dates[t][:7],檔數=len(i),整籃=COST(x),整籃日=d,整籃原因=h,最深=B[:d].min()-1,各自=r[0].mean(),各自勝率=(r[0]>0).mean(),各自日=r[1].mean(),指數=COST(y),指數日=dy))
        acc=[];E=sorted(A)
        for s in [t for t in E if t<last][:12:3]:
            nav=np.ones(last-s+1);cash=1.;t=next((e for e in E if e>=s and e in good),None);cnt=0
            while t is not None and t+1<=last:
                B,O=K.get(t,(None,None))
                if B is None:break
                n=min(len(B),last-t);x,d,h=leave(B[:n],O[:n],we[t+1:t+1+n]);k=d-1 if h<3 else n;nav[t+1-s:t+1-s+k]=cash*(1+np.array([COST(b) for b in B[:k]]))
                if h>=3 and n<960:break
                cash*=1+COST(x);cnt+=1;z=t+d if h<3 else t+n;nav[z-s:]=cash;t=next((e for e in E if e>=z and e in good),None)
            y=(pd.Timestamp(p.dates[last])-pd.Timestamp(p.dates[s])).days/365.25;a,b=quality(nav,y);acc.append(dict(樣本=nm,起始=p.dates[s][:7],整籃年化=a,整籃回撤=b,籃數=cnt))
        pd.DataFrame(rows).to_pickle(cache/f'book_basket_{(ALL+NEW7).index(nm)}.pkl');pd.DataFrame(acc).to_pickle(cache/f'book_basket_acc_{(ALL+NEW7).index(nm)}.pkl');z=pd.DataFrame(rows);print(nm,'籃',len(z),round(time.time()-t0),'秒')
    if BAS[0]=='show':
        z=pd.concat([pd.read_pickle(cache/f'book_basket_{k}.pkl') for k in range(17)],ignore_index=True);z.to_csv(OUT/'basket.csv',index=False,encoding='utf-8-sig',float_format='%.4f');z['組']=np.where(z.樣本.isin(ALL),'挑選','驗證');f=lambda v:pd.Series(dict(籃數=len(v),整籃獲利=(v.整籃>0).mean()*100,整籃平均=v.整籃.mean()*100,整籃最差=v.整籃.min()*100,途中最深中位=v.最深.median()*100,平均日=v.整籃日.mean(),停損=(v.整籃原因==2).mean()*100,期滿=(v.整籃原因==3).mean()*100,各自平均=v.各自.mean()*100,各自勝率=v.各自勝率.mean()*100,各自月份獲利=(v.各自>0).mean()*100,各自最差月=v.各自.min()*100,指數獲利=(v.指數>0).mean()*100,指數平均=v.指數.mean()*100));t=pd.concat([z.groupby('樣本',sort=False).apply(f,include_groups=False).reindex(ALL+NEW7),z.groupby('組').apply(f,include_groups=False),z.assign(a='全部').groupby('a').apply(f,include_groups=False)]);print(t.round(1).to_string());t.reset_index(names='樣本').to_csv(OUT/'basket_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
        for g in ('挑選','驗證'):x=t.loc[g];print(g,'獲利 90',x.整籃獲利>=90,'平均 12',x.整籃平均>=12,'不低於各自 2 點',x.整籃平均>=x.各自平均-2)
        a=pd.concat([pd.read_pickle(cache/f'book_basket_acc_{k}.pkl') for k in range(17)]);b=pd.read_csv(OUT/'gate.csv',encoding='utf-8-sig');b=b[b.條件=='乙 現行 20'].groupby('樣本')[['年化','最大回撤']].mean();q=a.groupby('樣本',sort=False)[['整籃年化','整籃回撤','籃數']].mean().join(b);q.reset_index().to_csv(OUT/'basket_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(q.round(1).to_string());print(q.mean().round(2).to_dict(),'整籃年化較高',int((q.整籃年化>q.年化).sum()),'回撤較小',int((q.整籃回撤>q.最大回撤).sum()))
        y=z.assign(y=z.月份.str[:4]).groupby('y').整籃.agg(籃數='size',獲利=lambda v:(v>0).mean()*100,平均=lambda v:v.mean()*100).round(0).astype(int);print(' '.join(f'{k}:{r.獲利}%({r.籃數})' for k,r in y.iterrows()))
    if BAS[0]=='more':
        # 補做的對照：隨機 20 檔、前 10 檔、個股層級、六種出場
        nm=BAS[1];p,_=panel_of(nm);we=week_end(p.dates);z=pd.read_pickle(cache/f'book_basket_{(ALL+NEW7).index(nm)}.pkl');M_={p.dates[t][:7]:t for t in month_ends(p)};rng=np.random.default_rng(7);rows=[]
        for m in z.月份:
            t=M_[m];L=min(962,p.n-1-t);w=we[t+1:t+1+L];ok=np.flatnonzero(p.ok[:,t]&p.can[:,t+1]);top=calm_at(p,[t],20)[t]
            def basket(i,g=G44,S=S44):
                o,c=(np.asarray(x) for x in p.paths(i,np.full(len(i),t),L)[2:]);x,d,h=leave(c.mean(0),o.mean(0),w,g,S);each=o[:,d-1] if h<3 else c[:,d-1];return COST(x),d,(each*.999/1.001-1.006>0).mean(),(each*.999/1.001-1.006).min()
            a=basket(top);r=dict(樣本=nm,月份=m,S1=a[0],個股賺錢=a[2],個股最差=a[3],前10=basket(top[:10])[0],隨機=np.mean([basket(rng.choice(ok,min(20,len(ok)),replace=False))[0]>0 for _ in range(3)]),隨機平均=np.mean([basket(rng.choice(ok,min(20,len(ok)),replace=False))[0] for _ in range(3)]))
            for k,g in SPEED.items():
                for s_,S in (('停損40%',.40),('不停損',9.)):r[f'{k}，{s_}']=basket(top,g,S)[0]
            rows.append(r)
        pd.DataFrame(rows).to_pickle(cache/f'book_basket_more_{(ALL+NEW7).index(nm)}.pkl');print(nm,len(rows),round(time.time()-t0),'秒')
    if BAS[0]=='moreshow':
        z=pd.concat([pd.read_pickle(cache/f'book_basket_more_{k}.pkl') for k in range(17)],ignore_index=True);z['組']=np.where(z.樣本.isin(ALL),'挑選','驗證');z.to_csv(OUT/'basket_more.csv',index=False,encoding='utf-8-sig',float_format='%.4f');f=lambda v:pd.Series(dict(籃數=len(v),S1=f'{(v.S1>0).mean()*100:.1f}/{v.S1.mean()*100:+.1f}',個股賺錢=round(v.個股賺錢.mean()*100,1),前10=f'{(v.前10>0).mean()*100:.1f}/{v.前10.mean()*100:+.1f}',隨機=f'{v.隨機.mean()*100:.1f}/{v.隨機平均.mean()*100:+.1f}'));print(pd.concat([z.groupby('樣本',sort=False).apply(f,include_groups=False).reindex(ALL+NEW7),z.groupby('組').apply(f,include_groups=False),z.assign(a='全部').groupby('a').apply(f,include_groups=False)]).to_string());C=[c for c in z if '，' in c];print(pd.DataFrame([dict(出場=c,**{g:f'{(x[c]>0).mean()*100:.1f}/{x[c].mean()*100:+.1f}/最差 {x[c].min()*100:.0f}' for g,x in [*z.groupby('組'),('全部',z)]}) for c in C]).to_string(index=False))
