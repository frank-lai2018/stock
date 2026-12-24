"""第七十三階段第 8 項：美股產業 ETF，每檔看自己的大盤條件，取 S1 前 5 檔一籃。規則見 goal80/protocol.md 的亥之七十三。

用法：python book_sector.py fetch | run | account
fetch 從 Yahoo 抓 30 檔 ETF 與 SPY，存在 cache/etfs2/。資料只當數字讀取
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
SE=sys.argv[1:];sys.argv=['book_century.py','_']
from book_century import *
BOXS=cache/'etfs2';SECT=dict(XLB='原物料',XLE='能源',XLF='金融',XLI='工業',XLK='科技',XLP='必需消費',XLU='公用事業',XLV='醫療',XLY='非必需消費',XLRE='不動產',XLC='通訊服務',IYR='不動產 iShares',IBB='生技',IYT='運輸',ITB='住宅建商',IHI='醫療器材',ITA='航太國防',IGV='軟體',SMH='半導體',XBI='生技等權重',XOP='油氣開採',KRE='區域銀行',XRT='零售',XHB='住宅相關',XME='金屬礦業',GDX='金礦',IYZ='電信',OIH='油田服務',IHF='醫療服務',KBE='銀行')
def panel_s():
    """以 SPY 交易日為準。回傳 代號、日期、還原開盤、補齊的還原收盤、SPY 未還原收盤、單日大變動。"""
    b=np.load(BOXS/'SPY.npz');g=b['c']>0;days=np.unique(b['d'][g].astype(int));n=len(days);codes=[s for s in SECT if (BOXS/f'{s}.npz').exists()];O=np.full((len(codes),n),np.nan);C=O.copy();bad=[]
    for q,s in enumerate(codes):
        z=np.load(BOXS/f'{s}.npz');g=(z['c']>0)&(z['v']>0)&(z['a']>0)&(z['o']>0);d,u=np.unique(z['d'][g].astype(int),return_index=True);j=np.searchsorted(days,d);w=(j<n);w&=days[np.minimum(j,n-1)]==d;j=j[w];x={k:z[k][g][u][w] for k in 'oca'};k=x['a']/x['c'];O[q,j]=x['o']*k;C[q,j]=x['a'];r=x['a'][1:]/x['a'][:-1]-1;bad+=[(s,int(days[j[i+1]]),round(r[i]*100)) for i in np.flatnonzero(np.abs(r)>.25)]
    L=pd.DataFrame(C.T).ffill().to_numpy().T;sp=pd.Series(b['c'][b['c']>0],index=b['d'][b['c']>0].astype(int));sp=sp[~sp.index.duplicated()].reindex(days).to_numpy(float);return codes,pd.to_datetime(days.astype(str)).strftime('%Y-%m-%d').to_numpy(str),O,L,sp,bad
def etf_baskets(top=5,need=3,own=True):
    """own 為假時不看每檔自己的條件。"""
    codes,d,O,L,spx,_=panel_s();n=len(d);we=week_end(d);mo=pd.Series(d).str[:7].to_numpy();S=[state_(d,v) for v in L];s=indexes()['標普 500'];s=s[~s.index.duplicated()].sort_index();sp=state_(s.index.to_numpy(str),s.to_numpy(float));R=[];K={}
    for t in np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]):
        m=mo[t]
        if t<250 or t+3>=n:continue
        E=[q for q in range(len(codes)) if np.isfinite(L[q,t-250]) and np.isfinite(O[q,t+1]) and m in S[q].index and S[q].seen.loc[m]];C=[q for q in E if S[q].ok.loc[m]] if own else E
        if not len(E):continue
        r=dict(月份=m,大盤允許=bool(sp.ok.loc[m]) if m in sp.index else False,可選=len(E),允許=len(C),名單='')
        if len(C)>=need:
            c=s1_rank(L,C,t)[:top];e=O[c,t+1][:,None];o=np.where(np.isfinite(O[c,t+1:t+963]),O[c,t+1:t+963],L[c,t+1:t+963])/e;b=L[c,t+1:t+963]/e;B,Q=b.mean(0),o.mean(0);K[int(t)]=(B,Q);r['名單']=' '.join(codes[q] for q in c);x,q,h=leave(B,Q,we[t+1:t+1+len(B)],G44,9.)
            if t+961<n:r.update(籃=COST(x),日=q,深=B[:q].min()-1)
            elif h!=4:r.update(已賣=COST(x),已賣日=q)
            else:r.update(持有中=COST(x),持有日=q)
            f=np.isfinite(spx[t+1:t+963]);v=spx[t+1:t+963]/spx[t]
            if t+961<n:r['SPY']=COST(leave(v,v,we[t+1:t+1+len(v)],G44,9.)[0])
        R.append(r)
    return pd.DataFrame(R),K,codes,d,we,sp,L,S
if __name__=='__main__':
    table()
    if SE[0]=='fetch':
        BOXS.mkdir(parents=True,exist_ok=True)
        for s in ('SPY',*SECT):
            f=BOXS/f'{s}.npz'
            if f.exists():continue
            try:j=json.loads(read(f'https://query1.finance.yahoo.com/v8/finance/chart/{s}?period1=631152000&period2=1798000000&interval=1d',2))['chart']['result'][0];q=j['indicators']['quote'][0];v=lambda x:np.array([np.nan if y is None else y for y in x],float);x=pd.to_datetime(np.array(j['timestamp'])+j['meta'].get('gmtoffset',0),unit='s').strftime('%Y%m%d').astype(int).to_numpy();np.savez_compressed(f,d=x,o=v(q['open']),c=v(q['close']),v=v(q['volume']),a=v(j['indicators']['adjclose'][0]['adjclose']));print(s,len(x),x[0],x[-1],flush=True)
            except Exception as e:print(s,'抓不到',type(e).__name__,str(e)[:60],flush=True)
            time.sleep(.4)
        print('單日變動超過 25%',panel_s()[-1])
    if SE[0]=='run':
        z,K,codes,d,we,sp,L,S=etf_baskets();z.to_csv(OUT/'sector.csv',index=False,encoding='utf-8-sig',float_format='%.4f');x=z[z.籃.notna()] if '籃' in z else z[:0];y=x.月份.str[:4].astype(int);a,b=x[x.大盤允許],x[~x.大盤允許];g=lambda v:f'{T_(v)} ({len(v)})' if len(v) else '—';print('月份',len(z),'可買',int((z.名單!='').sum()),z.月份.min(),z.月份.max());print('全部',g(x.籃),'最差',round(x.籃.min()*100,1),'日',round(x.日.mean()),'深中位',round(x.深.median()*100,1),'｜SPY 同月',T_(x.SPY));print('大盤允許',g(a.籃),'SPY',T_(a.SPY),'｜大盤不允許',g(b.籃),'SPY',T_(b.SPY));print(' '.join(f'{k}:{W_(v.籃):.0f}/{v.籃.mean()*100:+.0f}({len(v)})' for k,v in x.groupby(x.月份.str[:4])));print('虧損',' '.join(f'{r.月份}:{r.籃*100:.0f}' for r in x[x.籃<=0].itertuples()))
        ok=W_(x.籃)>=85 and x.籃.mean()>=.12,W_(b.籃)>=80 and b.籃.mean()>=.10;print('標準',ok);u=z[z.get('已賣').notna()] if '已賣' in z else z[:0];w=z[z.get('持有中').notna()] if '持有中' in z else z[:0];print('2023 年以後 已賣',g(u.已賣) if len(u) else '—','持有中',g(w.持有中) if len(w) else '—');q,_,*_=etf_baskets(own=False);q=q[q.籃.notna()];print('不看各自條件',g(q.籃),'大盤不允許的月份',g(q[~q.大盤允許].籃));print('最近名單');print(z.tail(5)[['月份','大盤允許','可選','允許','名單']].to_string(index=False))
