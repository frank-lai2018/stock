"""G1 國家籃的操作工具：把 S1 的規則用在美國掛牌的各國 ETF。規則見 goal80/etf.md。

用法：
    python g1.py                       抓最新股價，列出各國狀態與目前的名單
    python g1.py 2026-12-31            指定日期，只用當天以前的資料
    python g1.py 2026-12-31 --save     把月底名單存進 goal80/forward/g1_signals.csv，存過的月份不會再改
    python g1.py --hold                檢查 positions.csv 中策略為 G1籃 的部位，買價可空白，空白用當天開盤價
加上 --cache 不重新下載。只需要 numpy 與 pandas，不用資料庫。股價來自 Yahoo，美股收盤後約一小時更新。
正式名單以每月最後一個美股交易日收盤後為準。
"""
import sys,time,json,urllib.request,urllib.parse
from pathlib import Path
import numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parent;NOW=ROOT/'cache'/'etfs_now';FWD=ROOT/'goal80'/'forward';EPS=1e-7
NET=lambda g:g*.999/1.001-1-.006;GOAL=np.repeat([.30,.25,.20,.20,.15,.15,.15,.15],120);STOP=0   # 整籃不停損，見 goal80/nostop.md
ETF=dict(EWA='澳洲',EWC='加拿大',EWD='瑞典',EWG='德國',EWH='香港',EWI='義大利',EWJ='日本',EWK='比利時',EWL='瑞士',EWM='馬來西亞',EWN='荷蘭',EWO='奧地利',EWP='西班牙',EWQ='法國',EWS='新加坡',EWU='英國',EWW='墨西哥',EWY='韓國',EWT='台灣',EWZ='巴西',EZA='南非',FXI='中國',ECH='智利',EIS='以色列',THD='泰國',TUR='土耳其',EPI='印度',VNM='越南',EPU='秘魯',EIDO='印尼',EPOL='波蘭',EPHE='菲律賓',ENZL='紐西蘭',EIRL='愛爾蘭',EDEN='丹麥',EFNL='芬蘭',NORW='挪威',GREK='希臘',ARGT='阿根廷',KSA='沙烏地',SPY='美國 S&P 500',IWM='美國小型股')
DEV=set('EWA EWC EWD EWG EWH EWI EWJ EWK EWL EWN EWO EWP EWQ EWS EWU ENZL EIRL EDEN EFNL NORW EIS SPY IWM EWT EWY'.split())   # 成熟市場
def update():
    """重新下載全部 ETF，約一分鐘。單檔失敗就沿用上次的檔案。"""
    NOW.mkdir(parents=True,exist_ok=True);bad=[]
    for s in ETF:
        try:
            u=f'https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?period1=631152000&period2={int(time.time())+86400}&interval=1d';j=json.loads(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=40).read())['chart']['result'][0];q=j['indicators']['quote'][0];v=lambda x:np.array([np.nan if y is None else y for y in x],float);d=pd.to_datetime(np.array(j['timestamp'])+j['meta'].get('gmtoffset',0),unit='s').strftime('%Y%m%d').astype(int).to_numpy();np.savez_compressed(NOW/f'{s}.npz',d=d,o=v(q['open']),c=v(q['close']),v=v(q['volume']),a=v(j['indicators']['adjclose'][0]['adjclose']))
        except Exception:bad.append(s)
        time.sleep(.3)
    if bad:print('這次沒有更新：',' '.join(bad))
def load():
    """以 SPY 的交易日為準。回傳 代號、日期、還原開盤、還原收盤（補齊）、是否有交易、原始收盤（補齊）、成交額。"""
    raw={s:np.load(NOW/f'{s}.npz') for s in ETF if (NOW/f'{s}.npz').exists()};b=raw['SPY'];days=np.unique(b['d'][b['c']>0].astype(int));n=len(days);S=len(raw);O,C,P=(np.full((S,n),np.nan) for _ in range(3));V=np.zeros((S,n))
    for q,z in enumerate(raw.values()):
        g=(z['c']>0)&(z['v']>0)&(z['a']>0)&(z['o']>0);d,u=np.unique(z['d'][g].astype(int),return_index=True);j=np.searchsorted(days,d);w=j<n;w&=days[np.minimum(j,n-1)]==d;j=j[w];o,c,v,a=(z[k][g][u][w] for k in 'ocva');O[q,j]=o*a/c;C[q,j]=a;P[q,j]=c;V[q,j]=c*v
    full=lambda x:pd.DataFrame(x.T).ffill().to_numpy().T;return list(raw),pd.to_datetime(days.astype(str)).strftime('%Y-%m-%d').to_numpy(str),O,full(C),np.isfinite(C),full(P),V
def state(dates,close):
    """(連續幾個月收在 20 個月 EMA 之上, 15 個月以上的走勢結束後幾個月, 共幾個月)。沒有長走勢時為 999。"""
    m=pd.Series(close).groupby(pd.Series(dates).str[:7].to_numpy()).last();e=m.ewm(span=20,adjust=False,min_periods=20).mean();run,gap=0,999
    for a,b in zip(m,e):
        if b==b and a>b:run+=1;gap=min(gap+1,999)
        else:gap=0 if run>=15 else min(gap+1,999);run=0
    return run,gap,len(m)
def look(R,day):
    """day 收盤後的狀態表、名單、只選成熟市場的名單。允許的不到 3 檔時名單為空。"""
    codes,D,O,L,live,P,V=R;t=int(np.searchsorted(D,day,side='right'))-1;Q=[]
    for q,s in enumerate(codes):
        f=int(np.argmax(live[q]))
        if t-f<250:continue
        run,gap,n=state(D[f:t+1],P[q,f:t+1])
        if n<20:continue
        r=L[q,t-59:t+1]/L[q,t-60:t]-1;v=V[q,t-19:t+1];ok=live[q,t] and live[q,t-249:t+1].sum()>=245 and (v>0).sum()>=0 and v.mean()>=1e6 and (np.abs(r)<=.105).all();w=P[q,max(f,t-1199):t+1];Q.append(dict(代號=s,國家=ETF[s],連續月數=run,長走勢結束後=gap if gap<900 else '',允許=run<20 and gap>=10,合格=bool(ok),新興='' if s in DEV else '是',高出五年均價=round((P[q,t]/w.mean()-1)*100) if len(w)>=700 else '',收盤=round(P[q,t],2),_sd=np.std(r),_top=L[q,t]/np.nanmax(L[q,t-249:t+1])))
    Q=pd.DataFrame(Q);c=Q[Q.允許&Q.合格];k=(-c._sd).rank(pct=True)+c._top.rank(pct=True);rk=c.代號.iloc[np.argsort(-k.to_numpy(),kind='stable')].tolist();return D[t],Q.drop(columns=['_sd','_top']),rk[:5] if len(rk)>=3 else [],[s for s in rk if s in DEV][:5]
def held(R,names,first,price=None):
    """整籃從 first 開盤買進走到最後一天。每日收盤判斷，下一個交易日開盤賣。"""
    codes,D,O,L,live,P,V=R;t=int(np.searchsorted(D,first))
    if t>=len(D):return dict(狀態='等待買進')
    b=np.zeros(len(D)-t);o=b.copy()
    for s in names:
        q=codes.index(s);e=price[s]*L[q,t]/P[q,t] if price and s in price else O[q,t];b+=L[q,t:]/e/len(names);o+=np.where(live[q,t:],O[q,t:],L[q,t:])/e/len(names)
    k=pd.to_datetime(pd.Series(D[t:])).dt.isocalendar();k=(k.year*100+k.week).to_numpy();end=np.r_[k[1:]!=k[:-1],pd.Timestamp(D[-1]).weekday()==4];n=min(len(b),960);hit=b[:n]>=(1+GOAL[:n])*(1-EPS);bad=end[:n]&(b[:n]<=STOP*(1+EPS));w=np.flatnonzero(hit|bad)
    if len(w):
        i=int(w[0]);why='停利' if hit[i] else '停損';return dict(狀態=why,日期=D[t+i+1],淨報酬=NET(o[i+1]),天數=i+2,平均=b[i]) if i+1<len(b) else dict(狀態='下個交易日開盤'+why,日期=D[-1],淨報酬=NET(b[i]),天數=i+1,平均=b[i])
    if n==960:return dict(狀態='期滿',日期=D[t+959],淨報酬=NET(b[959]),天數=960,平均=b[959])
    return dict(狀態='持有中',日期=D[-1],淨報酬=NET(b[-1]),天數=len(b),平均=b[-1],明天目標=float(GOAL[len(b)]),剩幾日=960-len(b))
def main(a):
    sys.stdout.reconfigure(encoding='utf-8');pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',200)
    if '--cache' not in a or not (NOW/'SPY.npz').exists():print('下載中，約一分鐘',flush=True);update()
    R=load();D=R[1];day=next((x for x in a if len(x)==10 and x[4]=='-'),D[-1])
    if '--hold' in a:
        f=ROOT/'positions.csv'
        if not f.exists():sys.exit(f'請先建立 {f}，第一列為 代號,買進日,策略,買價，例如 EWJ,2027-01-04,G1籃,48.2。這個檔案不會進 git')
        z=pd.read_csv(f,dtype=str,encoding='utf-8-sig').rename(columns=lambda c:c.strip());z=z[z.代號.notna()&(z.策略.fillna('').str.strip().str.upper()=='G1籃')]
        if z.empty:sys.exit('positions.csv 沒有策略為 G1籃 的部位')
        for d,g in z.groupby('買進日',sort=False):
            c=[x.strip().upper() for x in g.代號];bad=[x for x in c if x not in R[0]]
            if bad:print(f'{d}　不在名單內的代號：',bad);continue
            r=held(R,c,str(pd.Timestamp(d).date()),{x:float(v) for x,v in zip(c,g.get('買價',pd.Series(index=g.index,dtype=str))) if str(v) not in ('nan','None','')});act={'持有中':'續抱，整籃都不動','停利':f"整籃已於 {r.get('日期')} 開盤停利，應已全部賣出",'停損':f"整籃已於 {r.get('日期')} 開盤停損，應已全部賣出",'期滿':'已到期，應已全部賣出'}.get(r['狀態'],'**'+r['狀態']+'，全部賣出**');print(f"{d}　{' '.join(c)}　第 {r['天數']} 日　平均 {(r['平均']-1)*100:+.1f}%　"+(f"明天目標 +{r['明天目標']*100:.0f}%　" if '明天目標' in r else '')+act if '平均' in r else f"{d}　{r['狀態']}")
        return
    d,Q,pick,own=look(R,day);end=(pd.Timestamp(d)+pd.offsets.BDay(1)).month!=pd.Timestamp(d).month or (d<D[-1] and D[int(np.searchsorted(D,d))+1][:7]!=d[:7]);nm=lambda v:'、'.join(f'{s} {ETF[s]}' for s in v) if v else '沒有';print(f"資料日 {d}　允許且合格 {int((Q.允許&Q.合格).sum())} 檔"+('' if end else '（今天不是月底，只是預覽）'))
    if pick:
        em=sum(s not in DEV for s in pick);print('G1 名單：'+nm(pick));print('只選成熟市場（保守版，建議）：'+nm(own)+('' if len(own)>=3 else f'。只有 {len(own)} 檔，不到 3 檔，先不要買'));print('買法：下一個美股交易日開盤等額買進，平均漲 30%（半年內）→25→20→15% 就全部賣出，不停損，最長 960 個交易日。')
        if em>=3:print(f'名單中 {em} 檔是新興市場。過去 3 檔以上時只有 83.3%、+12.8%，新興市場單獨看只有 63.3%、+0.9%。')
    else:print('允許的不到 3 檔，不要買。')
    print(Q.sort_values(['允許','合格','連續月數'],ascending=[False,False,True]).to_string(index=False))
    if '--save' in a:
        if not end:sys.exit('不是月底，沒有存檔')
        FWD.mkdir(parents=True,exist_ok=True);f=FWD/'g1_signals.csv';old=pd.read_csv(f,encoding='utf-8-sig',dtype=str) if f.exists() else None;now=pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')
        if old is not None and (old.signal==d).any():print(f'{d} 已經存過，不再更改');return
        z=pd.DataFrame([dict(signal=d,version=v,rank=k+1,code=s,name=ETF[s],recorded=now) for v,x in (('全部',pick),('成熟市場',own if len(own)>=3 else [])) for k,s in enumerate(x)] or [dict(signal=d,version='全部',rank='',code='不買',name='允許的不到 3 檔',recorded=now)]).astype(str);(z if old is None else pd.concat([old,z])).to_csv(f,index=False,encoding='utf-8-sig');print(f'已存 {len(z)} 列到 {f.name}')
if __name__=='__main__':
    if any(x in ('-h','--help') for x in sys.argv):sys.stdout.reconfigure(encoding='utf-8');sys.exit(__doc__)
    main(sys.argv[1:])
