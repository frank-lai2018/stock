"""最終規則的主要數字：整籃看平均，停利 30→25→20→15%，最長 960 日，不停損（亥之五十九）。

用法：python book_final.py s1 | goal | c1 | g1 | g1tw | all
只讀先前階段存下的走勢：book_crate.py save、book_c1_basket.py run、book_etf.py run 與 long、book_g1tw.py
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
FN=sys.argv[1:];sys.argv=['book_nostop.py','_']
from book_nostop import *
OFF=9.;save=lambda t,f:t.to_csv(OUT/f,index=False,encoding='utf-8-sig',float_format='%.2f');line=lambda v,d=None,deep=None:dict(次數=len(v),獲利=W_(v),平均=np.mean(v)*100,最差=np.min(v)*100,**({} if d is None else dict(天數=np.mean(d))),**({} if deep is None else dict(最深中位=np.median(deep)*100)))
YEARS=[('1985–1992',1985,1992),('1993–1996',1993,1996),('1997–2000',1997,2000),('2001–2005',2001,2005),('2006–2007',2006,2007),('2008–2009',2008,2009),('2010–2013',2010,2013),('2014–2017',2014,2017),('2018–2019',2018,2019),('2020 起',2020,2099)]
def s1_():
    b=pd.read_csv(OUT/'basket.csv',encoding='utf-8-sig').set_index(['樣本','月份']);R=[]
    for nm in SIX:
        z=load_(nm);n=len(z['dates']);we=z['we']
        for t in z['m'].t[z['m'].good]:
            if t+961>=n:continue
            B,O=z['K'][t];w=we[t+1:t+1+len(B)];x,d,h=leave(B,O,w,G44,OFF);q=z['ix'][t+1:t+1+len(B)]/z['ix'][t];y,_,_=leave(q,q,w,G44,OFF);m=z['dates'][t][:7];k=b.loc[(nm,m)];R.append(dict(樣本=nm,月份=m,籃=COST(x),日=d,深=B[:d].min()-1,指數=COST(y),各自勝率=k.各自勝率,各自=k.各自))
    return pd.DataFrame(R)
if __name__=='__main__':
    table();what=['s1','goal','c1','g1','g1tw'] if FN[0]=='all' else FN
    if 's1' in what:
        z=s1_();z.to_csv(OUT/'final_s1.csv',index=False,encoding='utf-8-sig',float_format='%.4f');T=['台股90','台股old','台股new'];y=z.月份.str[:4].astype(int);G=[(n,z.樣本==n) for n in SIX]+[('挑選',z.樣本.isin(ALL)),('驗證',z.樣本.isin(NEW7)),('全部',y>0),('台股 1993–2022',z.樣本.isin(T)),('台股 2001–2022',z.樣本.isin(T[1:])),('13 個海外',~z.樣本.isin(T+['美股'])),('沒看過的 14 個',~z.樣本.isin(['台股old','台股new','美股']))]+[(k,(y>=a)&(y<=b)) for k,a,b in YEARS];t=pd.DataFrame([dict(組=k,**line(z.籃[m],z.日[m],z.深[m]),各自勝率=z.各自勝率[m].mean()*100,各自平均=z.各自[m].mean()*100,指數獲利=W_(z.指數[m]),指數平均=z.指數[m].mean()*100) for k,m in G if m.any()]);save(t,'final_s1_summary.csv');print(t.round(1).to_string(index=False));x=z[z.籃<=0];print('虧損',len(x),'平均',round(x.籃.mean()*100,1),'曾跌逾 20%',round((z.深<-.2).mean()*100,1),'逾 30%',round((z.深<-.3).mean()*100,1),'最差',x.nsmallest(3,'籃')[['樣本','月份','籃']].to_dict('records'))
    if 'goal' in what:
        F={'11%':np.full(960,.11),'15%':np.full(960,.15),'20%':np.full(960,.20),'30→25→20→15%':G44,'30%':np.full(960,.30),'50%':np.full(960,.50)};R=[]
        for nm in SIX:
            z=load_(nm);n=len(z['dates'])
            for t in z['m'].t[z['m'].good]:
                if t+961<n:
                    B,O=z['K'][t]
                    for k,g in F.items():x,d,h=leave(B,O,z['we'][t+1:t+1+len(B)],g,OFF);R.append((nm,k,COST(x),d))
        z=pd.DataFrame(R,columns=['樣本','目標','r','日']);t=pd.DataFrame([dict(目標=k,**line(z.r[z.目標==k],z.日[z.目標==k]),台股=T_(z.r[(z.目標==k)&(z.樣本.str[:2]=='台股')])) for k in F]);save(t,'final_goal.csv');print(t.round(1).to_string(index=False))
    if 'c1' in what:
        P=[e for k in range(7) for e in pd.read_pickle(cache/f'book_c1_paths_{k}.pkl')];r=[(e['市場'],*leave(e['B'],e['O'],e['we'],G44,OFF)[:2]) for e in P];sys.argv=['book_touch.py','_']
        from book_touch import indexes
        from book_early import series8,signals
        old=indexes();new={k:v[0] for k,v in series8().items() if v[0] is not None and len(v[0])>=2500};L=[]
        for g,S in (('舊 15 個',old),('新 21 個',new)):
            for nm,s in S.items():
                v=s.to_numpy(float);we=week_end(s.index.to_numpy(str));seen=set()
                for T,a,b,m in signals(s):
                    if a is None or a in seen or a+2>=len(v):continue
                    seen.add(a);q=v[a+1:a+963]/v[a];x,d,h=leave(q,q,we[a+1:a+1+len(q)],G44,OFF)
                    if h!=4:L.append((g,nm,s.index[a],COST(x),d))
        l=pd.DataFrame(L,columns=['組','指數','訊號','r','日']);l.to_csv(OUT/'final_c1_index.csv',index=False,encoding='utf-8-sig',float_format='%.4f');y=l.訊號.str[:4].astype(int);q=lambda m:np.array([COST(x) for a,x,_ in r if m(a)]);t=pd.DataFrame([dict(組='S1 名單，59 次',**line(q(lambda a:True),[d for *_,d in r])),dict(組='其中台股',**line(q(lambda a:a=='台股'))),dict(組='36 個指數',**line(l.r,l.日)),dict(組='新 21 個指數',**line(l.r[l.組=='新 21 個'])),dict(組='指數 2000–2002',**line(l.r[(y>=2000)&(y<=2002)])),dict(組='指數 2008–2010',**line(l.r[(y>=2008)&(y<=2010)]))]);save(t,'final_c1.csv');print(t.round(1).to_string(index=False))
    if 'g1' in what:
        R=[]
        for lab,f in (('美股 ETF','book_etf.pkl'),('34 個指數','book_etf_long.pkl')):
            U=pd.read_pickle(cache/f);n=len(U['dates'])
            for t,v in U['K'].items():
                if t+961<n:x,d,h=leave(v[0],v[1],U['we'][t+1:t+1+len(v[0])],G44,OFF);R.append((lab,U['dates'][t][:7],COST(x),d,v[0][:d].min()-1))
        z=pd.DataFrame(R,columns=['資料','月份','r','日','深']);z.to_csv(OUT/'final_g1.csv',index=False,encoding='utf-8-sig',float_format='%.4f');t=pd.DataFrame([dict(組=k,**line(x.r,x.日,x.深)) for k,x in [*z.groupby('資料',sort=False),('指數 2000 年',z[(z.資料=='34 個指數')&(z.月份.str[:4]=='2000')]),('ETF 1999–2000',z[(z.資料=='美股 ETF')&(z.月份<'2001')])]]);save(t,'final_g1_summary.csv');print(t.round(1).to_string(index=False))
    if 'g1tw' in what:
        import book_g1tw as G
        cal,nm,X=G.panel9();we=week_end(cal);R=[]
        for lab,drop in (('9 個市場',()),('不選中國',('上海','深圳'))):
            k=[q for q in range(9) if nm[q] not in drop];Y=X[k];S=G.states(cal,Y);mo=pd.Series(cal).str[:7].to_numpy()
            for t in np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]):
                if cal[t]<'1991' or t+961>=len(cal):continue
                c,_=G.pick9(Y,S,t,mo[t])
                if c:B=(Y[c,t+1:t+963]/Y[c,t][:,None]).mean(0);x,d,h=leave(B,B,we[t+1:t+963],G44,OFF);R.append((lab,mo[t],COST(x),d,'中' if any(nm[k[q]] in ('上海','深圳') for q in c) else ''))
        z=pd.DataFrame(R,columns=['版本','月份','r','日','中國']);t=pd.DataFrame([dict(組=f'{a} {b}',**line(x.r,x.日)) for a,y in z.groupby('版本',sort=False) for b,x in (('全部',y),('1991–2002',y[y.月份<'2003']),('2003–2023',y[y.月份>='2003']),*((('有中國',y[y.中國=='中']),('沒有中國',y[y.中國==''])) if a=='9 個市場' else ()))]);save(t,'final_g1tw.csv');print(t.round(1).to_string(index=False))
