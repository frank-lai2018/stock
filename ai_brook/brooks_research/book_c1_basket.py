"""第四十七階段：C1 第二批整籃一起賣。規則見 goal80/protocol.md 的亥之四十七。

用法：python book_c1_basket.py run 組 | show | grid | long　組為 台股、舊1、舊2、美股、新1、新2、新3
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
CB=sys.argv[1:];sys.argv=['book_c1_exit.py','_']
from book_c1_exit import *
sys.argv=['book_basket.py','_']
from book_basket import leave
WAYS4=[('整籃漲 20%',flat(.2,720),NO),('整籃漲 30%',flat(.3,720),NO),('整籃漲 50%，960 日',flat(.5,960),NO),('整籃 S1 整套',SPEED['中'],.40)]
if __name__=='__main__':
    table();t0=time.time()
    if CB[0]=='run':
        z=pd.read_csv(OUT/'c1_second_all.csv',encoding='utf-8-sig');z=z[z.市場.isin(GROUP[CB[1]])];rows=[];KEEP=[];P={};n9=pd.read_csv(cache/'index_1990.csv').set_index('trade_date').close;w=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;tw=pd.concat([n9,w[w.index>n9.index[-1]]])
        for e in z.itertuples():
            nm=e.市場;key=nm if nm!='台股' else 'n90' if e.日<'2001' else 'old' if e.日<'2010-06' else 'new'
            if key not in P:
                if nm=='台股':P[key]=(Panel('n90') if key=='n90' else pool(key),None,None,None)
                elif nm in NEW7:p,_,full,amt,least=load(nm);P[key]=(p,full,amt,least)
                else:P[key]=(sample(nm)[0],None,None,None)
            p,full,amt,least=P[key];t=int(np.searchsorted(p.dates,e.日,side='right'))-1;live=np.isfinite(p.c)
            if nm in NEW7:Q=lists(p,t,full,amt,least);i,every=Q['S1 名單'],Q['全部合格']
            elif key=='n90':i=calm_at(p,[t],20)[t];every=np.flatnonzero(p.ok[:,t]&p.can[:,t+1])
            else:
                lo=2e7 if nm=='台股' else 5e6 if nm=='美股' else MARKET[nm][1];a=max(0,t-249);enough=(live[:,a:t+1].sum(1)>=245) if t>=250 else live[:,a:t+1].mean(1)>=.95;every=np.flatnonzero(enough&(p.amount[:,t]>=lo)&p.can[:,t+1]&live[:,t]);i=ranked(p,t,every)
            L=min(962,p.n-1-t);we=week_end(p.dates)[t+1:t+1+L];M=p.paths(i,np.full(len(i),t),L);r,d,h=sold(tuple(m[:,:min(960,L)] for m in M),np.ones((len(i),min(960,L)),bool),np.repeat(we[None,:min(960,L)],len(i),0),flat(.3,720),NO);o,c=(np.asarray(x) for x in M[2:]);B,O=c.mean(0),o.mean(0);u=p.last[every,t+1:t+1+L]/p.o[every,t+1][:,None];v=np.where(np.isfinite(p.o[every,t+1:t+1+L]),p.o[every,t+1:t+1+L],p.last[every,t+1:t+1+L])/p.o[every,t+1][:,None];A,AO=u.mean(0),v.mean(0)
            s=tw if nm=='台股' else pd.Series(p.index.astype(float),index=p.dates).ffill();k=int(np.searchsorted(s.index,e.日,side='right'))-1;q=s.to_numpy(float)[k+1:k+963]/s.iloc[k];wi=week_end(s.index.to_numpy(str))[k+1:k+1+len(q)];x=dict(市場=nm,日=e.日,檔數=len(i),個別勝率=(r>0).mean()*100,個別平均=r.mean()*100,個別天數=d.mean(),公布勝率=e.勝率,公布每筆=e.每筆)
            for lab,g,S in WAYS4:a,n,h=leave(B,O,we,g,S);x.update({lab:COST(a)*100,lab+'日':n,lab+'因':h,lab+'深':(B[:n].min()-1)*100,lab+'個股賺錢':((o[:,n-1] if h<3 else c[:,n-1])*.999/1.001-1.006>0).mean()*100});b,_,_=leave(A,AO,we,g,S);x[lab+'｜全部合格']=COST(b)*100;y,m,_=leave(q,q,wi,g,S);x[lab+'｜指數']=COST(y)*100
            rows.append(x);KEEP.append(dict(市場=nm,日=e.日,B=B,O=O,we=we,A=A,AO=AO,q=q,wi=wi))
        pd.to_pickle(KEEP,cache/f'book_c1_paths_{list(GROUP).index(CB[1])}.pkl');pd.DataFrame(rows).to_pickle(cache/f'book_c1_basket_{list(GROUP).index(CB[1])}.pkl');x=pd.DataFrame(rows);print(CB[1],len(x),'次　個別版和公布不同',int((((x.個別平均-x.公布每筆).abs()>.06)|((x.個別勝率-x.公布勝率).abs()>.06)).sum()),round(time.time()-t0),'秒')
    if CB[0]=='show':
        x=pd.concat([pd.read_pickle(cache/f'book_c1_basket_{k}.pkl') for k in range(7)],ignore_index=True);x['組']=np.where(x.市場.isin(NEW7),'驗證','挑選');x.drop(columns=['公布勝率','公布每筆']).to_csv(OUT/'c1_basket.csv',index=False,encoding='utf-8-sig',float_format='%.2f');N=[a for a,_,_ in WAYS4];R=[]
        for g,v in [*x.groupby('組'),('全部',x)]:
            R.append(dict(組=g,賣法='個別漲 30%，現行',次數=len(v),獲利=(v.個別平均>0).mean()*100,平均=v.個別平均.mean(),最差=v.個別平均.min(),天數=v.個別天數.mean(),個股賺錢=v.個別勝率.mean()))
            for n in N:R.append(dict(組=g,賣法=n,次數=len(v),獲利=(v[n]>0).mean()*100,平均=v[n].mean(),最差=v[n].min(),天數=v[n+'日'].mean(),最深中位=v[n+'深'].median(),最深=v[n+'深'].min(),個股賺錢=v[n+'個股賺錢'].mean(),全部合格獲利=(v[n+'｜全部合格']>0).mean()*100,全部合格平均=v[n+'｜全部合格'].mean(),指數獲利=(v[n+'｜指數']>0).mean()*100,指數平均=v[n+'｜指數'].mean(),指數最差=v[n+'｜指數'].min()))
        t=pd.DataFrame(R);t.to_csv(OUT/'c1_basket_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(1).to_string(index=False));d=t[(t.組=='挑選')&(t.獲利>=90)&t.賣法.isin(N)]
        if len(d):b=d.sort_values('平均').賣法.iloc[-1];v=t[(t.組=='驗證')].set_index('賣法');print('選中',b,'驗證',round(v.獲利[b],1),round(v.平均[b],1),'個別',round(v.平均['個別漲 30%，現行'],1),'通過',bool(v.獲利[b]>=90 and v.平均[b]>=v.平均['個別漲 30%，現行']))
        else:print('挑選樣本沒有一種達到 90%')
        print(x[['市場','日','個別勝率','個別平均',*N,'整籃漲 30%日','整籃漲 30%深','整籃漲 30%｜指數']].round(1).to_string(index=False))
    if CB[0]=='grid':
        # 鄰近的目標與期限。主要結果出來後補做，只看會不會剛好挑到尖點
        E=[e for k in range(7) for e in pd.read_pickle(cache/f'book_c1_paths_{k}.pkl')];R=[]
        for N in (480,720,960):
            for u in (.15,.2,.3,.4,.5,.6,.8):
                r=[];w=[];y=[];d=[]
                for e in E:g=flat(u,N);a,n,h=leave(e['B'],e['O'],e['we'],g,NO);b,_,_=leave(e['A'],e['AO'],e['we'],g,NO);c,_,_=leave(e['q'],e['q'],e['wi'],g,NO);r.append(COST(a));w.append(COST(b));y.append(COST(c));d.append(n)
                r,w,y=map(np.array,(r,w,y));new=np.array([e['市場'] in NEW7 for e in E]);tw_=np.array([e['市場']=='台股' for e in E]);f=lambda v:f'{(v>0).mean()*100:.1f}/{v.mean()*100:+.1f}';R.append(dict(最長=N,目標=f'{u*100:.0f}%',全部=f(r),挑選=f(r[~new]),驗證=f(r[new]),台股=f'{int((r[tw_]>0).sum())}/{tw_.sum()} {r[tw_].mean()*100:+.1f}',最差=round(r.min()*100,1),天數=round(np.mean(d)),全部合格=f(w),指數=f(y)))
        t=pd.DataFrame(R);t.to_csv(OUT/'c1_basket_grid.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False))
    if CB[0]=='long':
        # 15 個大盤指數的長期資料，買指數。訊號當天收盤為成本，收盤達標、隔日收盤賣
        sys.argv=['book_touch.py','_']
        from book_touch import indexes
        R=[]
        for nm,s in indexes().items():
            v=s.to_numpy(float);d=s.index.to_numpy(str);we=week_end(d);seen=set()
            for T,S in events(s):
                t=S[4]
                if t is None or t+2>=len(v) or t in seen:continue
                seen.add(t);q=v[t+1:t+963]/v[t];r=dict(指數=nm,觸發=d[T],訊號=d[t],天數資料=len(q))
                for lab,g,S_ in WAYS4:a,n,h=leave(q,q,we[t+1:t+1+len(q)],g,S_);r.update({lab:COST(a)*100 if h!=4 else np.nan,lab+'日':n,lab+'深':(q[:n].min()-1)*100})
                R.append(r)
        z=pd.DataFrame(R).sort_values('訊號');z.to_csv(OUT/'c1_basket_long.csv',index=False,encoding='utf-8-sig',float_format='%.2f');N=[a for a,_,_ in WAYS4];y=z.訊號.str[:4].astype(int);f=lambda x:{n:f'{(x[n].dropna()>0).sum()}/{x[n].notna().sum()} {x[n].mean():+.1f} 最差 {x[n].min():.0f}' for n in N}
        for t,x in (('全部',z),('1985 年以前',z[y<1985]),('1985 年起',z[y>=1985])):print(t,len(x),f(x))
        print(z[y<1985][['指數','觸發','訊號',*N,'整籃漲 30%深']].round(1).to_string(index=False));b=z[(y>=1985)&((z[N[1]]<=0)|(z[N[2]]<=0)|(z[N[3]]<=0))];print('1985 年起有虧損的');print(b[['指數','觸發','訊號',*N]].round(1).to_string(index=False))
