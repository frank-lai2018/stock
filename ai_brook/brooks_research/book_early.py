"""第四十八階段：C1 第二批的訊號太早出現，要不要等滿 10 個月。規則見 goal80/protocol.md 的亥之四十八。

用法：python book_early.py fetch | check | run | base
fetch 從 Yahoo 抓 30 個沒用過的大盤指數，存在 cache/indexes/。資料只當數字讀取
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
EARLY=sys.argv[1:];sys.argv=['book_c1_basket.py','_']
from book_c1_basket import *
from book_abroad import read
import json,time,urllib.request
BOX8=cache/'indexes'
NEW30={'^FCHI':'法國','^AEX':'荷蘭','^BFX':'比利時','^ATX':'奧地利','^SSMI':'瑞士','^IBEX':'西班牙','FTSEMIB.MI':'義大利','^ISEQ':'愛爾蘭','^OSEAX':'挪威','^OMXC20':'丹麥','^OMXH25':'芬蘭','GD.AT':'希臘','PSI20.LS':'葡萄牙','^MXX':'墨西哥','^IPSA':'智利','^SPBLPGPT':'秘魯','^JKSE':'印尼','^KLSE':'馬來西亞','^SET.BK':'泰國','PSEI.PS':'菲律賓','^TA125.TA':'以色列','^NZ50':'紐西蘭','000001.SS':'上海','399001.SZ':'深圳','^J203.JO':'南非','^TASI.SR':'沙烏地','^CASE30':'埃及','^KQ11':'韓國 KOSDAQ','^TWOII':'台灣櫃買','^RUT':'羅素 2000'}
def clean(s):
    """去掉重複日、單日變動超過 30% 又在隔日反轉的錯誤資料。回傳 收盤序列、刪掉幾天、缺漏超過三成的年份。"""
    s=s[~s.index.duplicated()].sort_index();v=s.to_numpy(float);r=v[1:]/v[:-1]-1;bad=[k+1 for k in range(len(r)-1) if abs(r[k])>.3 and abs((1+r[k])*(1+r[k+1])-1)<.15];s=s.drop(s.index[bad]);y=pd.Series(s.index).str[:4];n=y.value_counts().sort_index();full=n.iloc[1:-1];gap=full[full<.7*250].index.tolist()
    if gap:s=s[s.index.str[:4]>max(gap)] if len(full)-full.index.get_loc(max(gap))>10 else s.iloc[:0]   # 只用最後一個缺漏年份之後的連續資料
    return s,len(bad),gap
def series8():
    o={}
    for k,nm in NEW30.items():
        f=BOX8/f"{k.replace('^','_')}.npz"
        if not f.exists():o[nm]=(None,0,[]);continue
        z=np.load(f);g=np.isfinite(z['c'])&(z['c']>0);d=z['d'][g].astype(int);o[nm]=clean(pd.Series(z['c'][g].astype(float),index=[f'{x//10000}-{x//100%100:02d}-{x%100:02d}' for x in d]))
    return o
def later(s,T,low,wait=10):
    """(乙) 觸發的下一個月起算滿 wait 個月以後，月收盤第一次在 20 個月 EMA 之上的月底。low 為觸發後第一個收在均線下的月底。"""
    v=s.to_numpy(float);mo=pd.Series(s.index).str[:7].to_numpy();me=np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]);e=pd.Series(v[me]).ewm(span=20,adjust=False,min_periods=20).mean().to_numpy();first=int(np.searchsorted(me,T));k0=first+wait   # 觸發當月的月底為 first，之後第 wait 個月底起
    return next((int(me[k]) for k in range(k0,len(me)) if low is not None and me[k]>low and v[me[k]]>e[k]),None)
def signals(s):
    """每次大跌的 (觸發, 甲, 乙, 甲等了幾個月)。"""
    v=s.to_numpy(float);mo=pd.Series(s.index).str[:7].to_numpy();me=np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]);e=pd.Series(v[me]).ewm(span=20,adjust=False,min_periods=20).mean().to_numpy();out=[]
    for T,S in events(s):
        low=next((int(x) for x,b in zip(me,e) if x>=T and np.isfinite(b) and v[x]<=b),None);a=S[4];m=None if a is None else (int(mo[a][:4])-int(mo[T][:4]))*12+int(mo[a][5:7])-int(mo[T][5:7]);out.append((T,a,later(s,T,low),m))
    return out
MEMO={}
def value(s,t):
    """在第 t 日收盤買進，四種賣法的淨報酬（%）。沒走完為 NaN。"""
    if id(s) not in MEMO:MEMO[id(s)]=(s.to_numpy(float),week_end(s.index.to_numpy(str)),s)
    v,w,_=MEMO[id(s)];q=v[t+1:t+963]/v[t];r={}
    for lab,g,S_ in WAYS4:a,n,h=leave(q,q,w[t+1:t+1+len(q)],g,S_);r[lab]=COST(a)*100 if h!=4 else np.nan
    return r
N4=[a for a,_,_ in WAYS4]
def table8(S):
    R=[]
    for nm,s in S.items():
        if s is None or len(s)<2500:continue
        seen=set()
        for T,a,b,m in signals(s):
            for way,t in (('甲',a),('乙',b)):
                if t is None or (way,t) in seen or t+2>=len(s):continue
                seen.add((way,t));R.append(dict(指數=nm,進場=way,觸發=s.index[T],訊號=s.index[t],等幾月=m if way=='甲' else np.nan,**value(s,t)))
    return pd.DataFrame(R)
def show(z,ttl):
    f=lambda x:{'次數':len(x),**{n:f'{(x[n].dropna()>0).mean()*100:.1f}/{x[n].mean():+.1f}/{x[n].min():.0f}' for n in N4}};a=z[z.進場=='甲'];rows=[('甲 全部',a),('甲 9 個月內',a[a.等幾月<=9]),('甲 滿 10 個月',a[a.等幾月>=10]),('乙 等滿 10 個月',z[z.進場=='乙'])];t=pd.DataFrame([dict(組=k,**f(x)) for k,x in rows]);print('\n'+ttl);print(t.to_string(index=False));return t.assign(資料=ttl)
if __name__=='__main__':
    table()
    if EARLY[0]=='fetch':
        BOX8.mkdir(parents=True,exist_ok=True)
        for k,nm in NEW30.items():
            f=BOX8/f"{k.replace('^','_')}.npz"
            if f.exists():continue
            try:j=json.loads(read(f'https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(k)}?period1=0&period2=1798000000&interval=1d',2))['chart']['result'][0];q=j['indicators']['quote'][0];c=np.array([np.nan if y is None else y for y in q['close']],float);d=pd.to_datetime(np.array(j['timestamp'])+j['meta'].get('gmtoffset',0),unit='s').strftime('%Y%m%d').astype(int).to_numpy();np.savez_compressed(f,d=d,c=c);print(nm,k,len(d),d[0],d[-1],flush=True)
            except Exception as e:print(nm,k,'抓不到',type(e).__name__,str(e)[:60],flush=True)
            time.sleep(.5)
    if EARLY[0]=='check':
        for nm,(s,b,g) in series8().items():print(nm,'沒有資料' if s is None else f'{len(s)} 日 {s.index[0] if len(s) else ""} {s.index[-1] if len(s) else ""}　刪除 {b} 日　缺漏年份 {g}','' if s is not None and len(s)>=2500 else '不使用')
    if EARLY[0]=='run':
        sys.argv=['book_touch.py','_']
        from book_touch import indexes
        S={k:v[0] for k,v in series8().items()};z=table8(S);z.to_csv(OUT/'early_new.csv',index=False,encoding='utf-8-sig',float_format='%.2f');a=show(z,'沒用過的指數');y=table8(indexes());y.to_csv(OUT/'early_old.csv',index=False,encoding='utf-8-sig',float_format='%.2f');b=show(y,'15 個舊指數，只作參考');pd.concat([a,b]).to_csv(OUT/'early_summary.csv',index=False,encoding='utf-8-sig')
        w=lambda x,n:(x[n].dropna()>0).mean()*100;A=z[z.進場=='甲'];B=z[z.進場=='乙'];P,Q=N4[1],N4[3];ca=all(w(A[A.等幾月>=10],n)-w(A[A.等幾月<=9],n)>=8 for n in (P,Q));cb=all(w(B,n)>=90 and B[n].mean()>=A[n].mean()-2 for n in (P,Q));print('\n使用的指數',z.指數.nunique(),'標準 a',ca,'標準 b',cb,'｜差',[round(w(A[A.等幾月>=10],n)-w(A[A.等幾月<=9],n),1) for n in N4])
        print(A[(A[P]<=0)|(A[Q]<=0)].sort_values('訊號')[['指數','觸發','訊號','等幾月',*N4]].round(0).to_string(index=False))
    if EARLY[0]=='base':
        # 對照：同一個指數每個月底都買，依各指數的訊號次數加權，看進場時機有沒有用
        sys.argv=['book_touch.py','_']
        from book_touch import indexes
        out=[]
        for ttl,S,f in (('沒用過的指數',{k:v[0] for k,v in series8().items()},'early_new.csv'),('15 個舊指數',indexes(),'early_old.csv')):
            z=pd.read_csv(OUT/f,encoding='utf-8-sig');z=z[z.進場=='甲'];R=[]
            for nm,s in S.items():
                if nm not in set(z.指數):continue
                mo=pd.Series(s.index).str[:7].to_numpy();me=np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]);R+=[dict(指數=nm,月=s.index[t],**value(s,int(t))) for t in me if 250<=t and t+2<len(s)]
            b=pd.DataFrame(R);w=z.指數.value_counts();r=dict(資料=ttl,訊號=len(z),月底=len(b))
            for n in N4:
                x=b.dropna(subset=[n]).groupby('指數')[n].agg([lambda v:(v>0).mean()*100,'mean']);k=z.dropna(subset=[n]).指數.value_counts();r[n+'訊號']=f"{(z[n].dropna()>0).mean()*100:.1f}/{z[n].mean():+.1f}";r[n+'每月都買']=f"{(x.iloc[:,0].reindex(k.index)*k).sum()/k.sum():.1f}/{(x['mean'].reindex(k.index)*k).sum()/k.sum():+.1f}"
            out.append(r)
        t=pd.DataFrame(out);t.to_csv(OUT/'early_base.csv',index=False,encoding='utf-8-sig');print(t.T.to_string())
