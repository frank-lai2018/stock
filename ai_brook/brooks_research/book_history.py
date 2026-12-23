"""用交易所每日股價重建 1992 年起的台股面板，含已下市公司，檢查沒看過的 1993–1999 年。

資料來自 book_delisted.py 的下載。每日漲跌對參考價計算，因此以 收盤 ÷（收盤 − 漲跌）連乘還原除權息與減資。
用法：python book_history.py build old|new | check | run
"""
import json,sys,time
from book_lib import *
LISTED,GONE=cache/'listed',cache/'delisted'
def read(f):
    """一檔股票的還原開高低收、原始收盤與成交金額，以日期為索引。"""
    x=json.loads(f.read_text(encoding='utf-8'))
    if not x:return None
    d=pd.DataFrame(x);d=d[(d.close>0)&(d.open>0)&(d['max']>0)&(d['min']>0)&(d.Trading_Volume>0)].drop_duplicates('date').set_index('date').sort_index()
    if len(d)<60:return None
    r=(d.close/(d.close-d.spread)-1).to_numpy(float);lim=np.where(d.index.to_numpy(str)>='2015-06-01',.11,.08);r=np.where(np.isfinite(r)&(np.abs(r)<=lim),r,0.);r[0]=0;k=np.cumprod(1+r)*d.close.iloc[0]/d.close.to_numpy(float)   # 除權息日的漲跌為 0，視為當天沒有變動
    return pd.DataFrame(dict(o=d.open*k,h=d['max']*k,l=d['min']*k,c=d.close*k,raw=d.close,v=d.Trading_money),index=d.index)
def panel(files,days,tag,gone=()):
    """整理成 Panel 格式。gone 為 {代號: 下市日}。"""
    n=len(days);P={k:[] for k in ('o','h','l','c','raw','v')};codes=[]
    for f in files:
        x=read(f)
        if x is None:continue
        j=np.searchsorted(days,x.index.to_numpy(str));w=(j<n);w&=days[np.minimum(j,n-1)]==x.index.to_numpy(str)
        if w.sum()<60:continue
        for k in P:a=np.full(n,np.nan if k!='v' else 0,'float32');a[j[w]]=x[k].to_numpy()[w];P[k].append(a)
        codes.append(f.stem)
    o,h,l,c,R,V=(np.array(P[k]) for k in ('o','h','l','c','raw','v'));live=np.isfinite(c);last=pd.DataFrame(c.T).ffill().to_numpy('float32').T;prev=np.full_like(last,np.nan);prev[:,1:]=last[:,:-1];jump=(np.nan_to_num(np.abs(c/prev-1))>.105).astype('float32');amt=pd.DataFrame(V.T).rolling(20,min_periods=15).mean().to_numpy('float32').T;gap=o/prev-1;limit=np.where(days>='2015-06-01',.095,.065)
    ok=(roll(live.astype('float32'),250,'sum')>=245)&(amt>=2e7)&(R>=10)&(roll(jump,60,'max')<1);can=live&~((h==l)&(gap>=limit[None]))&(np.abs(gap)<.5);end=np.full(len(codes),n,int)
    for i,s in enumerate(codes):
        if s in gone:end[i]=int(live[i].nonzero()[0][-1])   # 下市公司的最後成交日
    np.savez(cache/f'book_{tag}.npz',o=o,h=h,l=l,c=c,last=last,ok=ok,can=can,amount=amt,value=V,dates=days,codes=np.array(codes),end=end);print(tag,'股票',len(codes),'其中已下市',int((end<n).sum()),'交易日',n,days[0],days[-1]);y=pd.Series(days).str[:4];print('年底合格檔數',{k:int(ok[:,v].sum()) for k,v in y.groupby(y).apply(lambda q:q.index[-1]).items()})
def with_gone(tag):
    """既有面板加上已下市公司。old 只加原本為上市的公司（2005 年以後下市），new 加 2011 年以後下市的上市與上櫃公司。"""
    import csv
    from book_delisted import names
    a=Panel(tag);n=names();now={r['stock_id'] for r in csv.DictReader(open(cache/'long_members.csv',encoding='utf-8-sig'))};twse={r[2] for r in json.loads((GONE/'_twse.json').read_text(encoding='utf-8'))};want=[s for s,(d,_) in n.items() if s not in now and (s in twse and d>='2005' if tag=='old' else d>='2011')];X={k:[] for k in ('o','h','l','c','last','amount')};O,C,codes=[],[],[];days=a.dates;limit=np.where(days>='2015-06-01',.095,.065)
    for s in want:
        f=GONE/f'{s}.json'
        if not f.exists():continue
        x=read(f)
        if x is None:continue
        amt=x.v.rolling(20,min_periods=15).mean();calm=(x.c.pct_change().abs()>.105).rolling(60,min_periods=1).max()<1;good=(amt>=2e7)&(x.raw>=10)&calm;y=x.reindex(days);live=y.c.notna().to_numpy();last=y.c.ffill().to_numpy('float32');full=pd.Series(live.astype(float)).rolling(250,min_periods=250).sum().to_numpy()>=245;prev=np.r_[np.nan,last[:-1]];gap=y.o.to_numpy()/prev-1
        for k,v in dict(o=y.o,h=y.h,l=y.l,c=y.c,last=last,amount=amt.reindex(days)).items():X[k].append(np.asarray(v,'float32'))
        O.append(full&good.reindex(days).fillna(False).to_numpy(bool));C.append(live&~((y.h==y.l).to_numpy()&(gap>=limit))&(np.abs(gap)<.5));codes.append(s)
    b=Panel(tag);k0=b.S
    for k in X:setattr(b,k,np.vstack([getattr(a,k),np.array(X[k])]))
    b.ok=np.vstack([a.ok,np.array(O)]);b.can=np.vstack([a.can,np.array(C)]);b.codes=np.r_[a.codes.astype(str),codes];b.S=len(b.codes);b.L=None;print(tag,'原本',k0,'檔，加入下市',len(codes),'檔，其中曾合格',int(np.array(O).any(axis=1).sum()))
    b.k0=k0;return b
def calendar(lo,hi,box=LISTED,k=60):
    """交易日曆：最早掛牌的 k 檔中，當天至少三成有成交。"""
    a=[]
    for f in sorted(box.glob('[1-9]*.json'))[:k]:a.append(pd.Series(1,index=sorted({q['date'] for q in json.loads(f.read_text(encoding='utf-8')) if q['close']>0})))
    s=pd.concat(a,axis=1).sum(axis=1);s=s[s>=.3*s.rolling(250,min_periods=1).max()];return s[(s.index>=lo)&(s.index<=hi)].index.to_numpy(str)
if __name__=='__main__':
    table();t0=time.time()
    if sys.argv[1]=='check':
        # 還原後的報酬和資料庫比對
        from goal_snapshot import pull
        for f in sorted(GONE.glob('_check_*.json')):
            s=f.stem[7:];x=read(f);q=pull(f"select trade_date::text d,close::float8*adj_factor::float8 a from price_daily where stock_id='{s}' and close>0 and trade_date between '2011-01-01' and '2026-12-22' order by 1").set_index('d').a;j=pd.concat([x.c.pct_change(),q.pct_change()],axis=1,keys=['a','b']).dropna();print(s,'共同日',len(j),'報酬差 0.1 點內',round(((j.a-j.b).abs()<.001).mean()*100,2),'%')
    if sys.argv[1]=='gone':
        # 把已下市公司加進既有面板，重新選股並比較。old 只加原本為上市的公司，new 加 2011 年以後下市的上市與上櫃公司
        from book_delisted import names
        from book_account import monthly_calm
        from book_b80 import RULE,WIDE,apply,brief
        from book_far import can_buy
        tag=sys.argv[2];a=Panel(tag);b=with_gone(tag);k0=b.k0;n=names()
        lo,hi=('2005-02','2011') if tag=='old' else ('2011','2099');w=pd.read_csv(cache/'index_1997.csv');buy=pd.Series(can_buy(w.trade_date.to_numpy(str),w.close),index=w.trade_date.to_numpy(str));rows=[];lost=[]
        for nm,p in (('只含存活公司',a),('加入下市公司',b)):
            rank=monthly_calm(p);T=[t for t in sorted(rank) if lo<=p.dates[t]<hi];i=np.concatenate([rank[t][:10] for t in T]);t=np.repeat(T,[len(rank[k][:10]) for k in T])
            for s in ('B80 建議版','B80 高報酬版','B80 固定 +20%','寬停損','H2'):
                L=480 if s=='B80 固定 +20%' else 960;g=p.entry(i,t,L)
                if s[:3]=='B80':g&=buy.reindex(p.dates[t]).fillna(True).to_numpy(bool)
                I,K=i[g],t[g]
                if s[:3]=='B80':
                    from book_goal import legs,windows
                    from book_fade import settle_curve
                    flat=lambda v:np.full(L,v,'float32');cut=lambda *v:np.repeat(v,240).astype('float32');G={'B80 建議版':(cut(.30,.27,.23,.20),cut(.20,.17,.13,.10)),'B80 高報酬版':(flat(.5),flat(.3)),'B80 固定 +20%':(flat(.2),flat(.2))}[s];p.allow=crash_levels(p)>0;v=[]
                    for z in range(0,len(I),1500):M=p.paths(I[z:z+1500],K[z:z+1500],L);v.append(settle_curve(M,*legs(M,*windows(p,K[z:z+1500],L)),*G)[:3])
                    x=pd.DataFrame(dict(zip(('r','days','units'),(np.concatenate(z) for z in zip(*v)))))
                else:x=apply(p,I,K,**(WIDE if s=='寬停損' else dict(R=.15,K=1,S=0,goal='遞減30→10',L=960)))
                x['e']=era(p.dates[K]) if tag=='new' else np.where(p.dates[K]<'2007','2005–06',np.where(p.dates[K]<'2009','2007–08','2009–10'));q=I>=k0
                for e,v in [*x.groupby('e'),('合計',x)]:rows.append(dict(做法=s,資料=nm,時期=e,**{k:v_ for k,v_ in brief(v).items() if k in ('筆數','勝率','每筆平均','虧損平均','最差')}))
                if q.any():lost.append(dict(做法=s,選到下市公司筆數=int(q.sum()),勝率=(x.r[q]>0).mean()*100,每筆平均=x.r[q].mean()*100,最差=x.r[q].min()*100,公司=', '.join(sorted({n[c][1] for c in b.codes[I[q]]}))[:260]))
        t=pd.DataFrame(rows);t['格']=[f'{u:.1f}/{v:+.1f}' for u,v in zip(t.勝率,t.每筆平均)];print(t.pivot(index=['做法','資料'],columns='時期',values='格').to_string());print(t[t.時期=='合計'].drop(columns='格').round(1).to_string(index=False));print(pd.DataFrame(lost).round(1).to_string(index=False));t.drop(columns='格').to_csv(OUT/f'survivor_{tag}.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
