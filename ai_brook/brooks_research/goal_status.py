"""What E1 and H2 say today: market state, how hot the index is, and the price levels for a position.

Reads the database only. No snapshot is needed.

    python goal_status.py                       # latest session
    python goal_status.py 2020-03-20            # as of an earlier date
    python goal_status.py --bought 2026-05-04                # levels for 0050 bought at that day's open
    python goal_status.py --bought 2026-11-02 --stock 2412   # the same for an H2 stock
    python goal_status.py --bought 2026-11-02 --stock 2412 --plan s1    # S1 的停損價與停利價
    python goal_status.py --bought 2026-11-02 --stock 2412 --plan b80   # B80 的加碼價、停損價與停利價，建議版
    python goal_status.py --bought 2026-11-02 --stock 2412 --plan b80 --goal 50   # 高報酬版，20 為固定 +20%
    python goal_status.py --bought 2026-11-02 --stock 2412 --plan b80 --full      # 一次買足，不加碼
"""
import sys
from pathlib import Path
from goal_steps import *
from goal_snapshot import pull
cache=Path(__file__).resolve().parent/'cache'   # optional, only for dates before 2010
def series(last):
    """The long index file up to 2009 and the database afterwards."""
    s=pull("select trade_date::text d,close::float8 c from market_index where index_id='TWSE' and close>0 order by 1").set_index('d').c;old=cache/'index_1997.csv'
    if old.exists():a=pd.read_csv(old).set_index('trade_date').close;s=pd.concat([a[a.index<s.index[0]],s])
    return s[s.index<=last] if last else s
def market(s):
    """Every close with its trigger date and the first close above the 60-day average, by the published crash rule."""
    dd=(1-s/s.rolling(250,min_periods=120).max()).to_numpy();m=s.rolling(60).mean().to_numpy();v=s.to_numpy();on=ok=None;out=[(None,None)]*min(120,len(s))
    for k in range(120,len(s)):
        if on is None and dd[k]>=.25:on,ok=s.index[k],None
        elif on is not None and dd[k]<=.05:on=ok=None
        if on is not None and ok is None and v[k]>m[k]:ok=s.index[k]
        out.append((on,ok))
    return pd.DataFrame(dict(on=[a for a,_ in out],ok=[b for _,b in out],dd=dd,ma=m),index=s.index,dtype=object)
def months_above(s):
    """B80 的大盤條件。回傳 每月的連續月數、距離上次長走勢結束的月數、月收盤、20 個月 EMA。最後一筆是本月至今。

    長走勢指月收盤連續 20 個月以上在 20 個月 EMA 之上。結束後要再等 10 個月才買新股票。"""
    k=pd.Series(s.index).str[:7].to_numpy();c=s[np.r_[k[1:]!=k[:-1],True]];e=c.ewm(span=20,adjust=False,min_periods=20).mean();run=[];gap=[];n=0;g=999
    for a,b in zip(c,e):
        if a>b:n+=1;g=min(g+1,999)
        else:g=0 if n>=20 else min(g+1,999);n=0
        run.append(n);gap.append(g)
    return pd.DataFrame(dict(run=run,gap=gap,close=c.to_numpy(),ema=e.to_numpy()),index=c.index)
STAIR=lambda *v:np.repeat(v,240)
GOAL={'fade':(STAIR(.30,.27,.23,.20),STAIR(.20,.17,.13,.10)),'50':(STAIR(*[.50]*4),STAIR(*[.30]*4)),'20':(STAIR(.20,.20),STAIR(.20,.20)),'s1':(np.repeat([.30,.25,.20,.20,.15,.15,.15,.15],120),)*2}   # s1 為半年 30%、一年 25%、兩年 20%、之後 15%。其餘為 B80 停利版本：沒有加碼、加碼後的逐日目標，長度就是最長日數
def position_b80(q,day,m,goal='fade',full=False,cut=.7):
    """B80：先買一份，跌 15% 再買兩份，週收盤低於首筆買價七成就在下一個交易日開盤賣。goal 為停利版本，fade 是目標遞減的建議版。full 為一次買足，不加碼。cut 為停損價占首筆買價的比例。"""
    a,b2=GOAL[goal];L=len(a);q=q[q.d>=day].reset_index(drop=True);assert len(q) and q.d[0]==day,'買進日沒有成交資料';f=q.f.iloc[-1];e=q.o[0]*q.f[0];avg=e;added=None;sell=False;cal=m.index.to_numpy(str);stop=(m.on.notna()&m.ok.isna()).to_numpy();w=pd.to_datetime(q.d).dt.isocalendar();w=(w.year*100+w.week).to_numpy();last=np.r_[w[1:]!=w[:-1],pd.Timestamp(q.d.iloc[-1]).weekday()==4]
    for k,r in q.iterrows():
        o,h,l,c=(r[x]*r.f for x in 'ohlc');j=int(np.searchsorted(cal,r.d,'right')-np.searchsorted(cal,day));t=(b2 if added else a)[min(j,L)-1]   # 停牌的日子也計入期限
        if sell:return f'{r.d} 開盤應已停損賣出，約 {o/f:.2f} 元'
        if not full and added is None and not stop[np.searchsorted(cal,r.d)-1] and l<=.85*e*(1+EPS):b=min(o,.85*e);avg=3/(1/e+2/b);added=r.d
        elif h>=avg*(1+t)*(1-EPS):return f'{r.d} 已達停利，約 {avg*(1+t)/f:.2f} 元，應已賣出'
        sell=bool(last[k] and c<=cut*e*(1+EPS))
        if j>=L and not sell:return f'{r.d} 已滿 {L} 個交易日，應在收盤賣出'
    g=b2 if added else a;t=g[min(j,L)-1];n=next((x+1 for x in range(j,L) if g[x]<t),None);text=f'買進 {day}，第 {j} 個交易日，平均成本 {avg/f:.2f} 元，現價 {c/f:.2f} 元，淨報酬 {COST(c/avg)*100:+.1f}%\n停利價 {avg*(1+t)/f:.2f} 元（{"加碼後平均成本" if added else "首筆買價"} +{t*100:.0f}%）'+(f'，第 {n} 個交易日起降為 +{g[n-1]*100:.0f}%，{avg*(1+g[n-1])/f:.2f} 元' if n else '')+f'，最長 {L} 個交易日\n停損價 {cut*e/f:.2f} 元（只看每週最後一個交易日收盤）'
    if sell:return text+'\n本週收盤已低於停損價，下一個交易日開盤全部賣出'
    if full:return text+'\n一次買足，不加碼'
    return text+(f'\n已在 {added} 加碼，不再加碼' if added else f'\n加碼價 {.85*e/f:.2f} 元，買兩份'+('，目前大跌未確認，暫停加碼' if stop[-1] else ''))
def position(q,day,m):
    """Levels for one position in today's prices. The average cost follows the averaging-down rule."""
    q=q[q.d>=day].reset_index(drop=True);assert len(q) and q.d[0]==day,'買進日沒有成交資料';f=q.f.iloc[-1];e=q.o[0]*q.f[0];avg=e;added=None;g=CURVES['乙'];cal=m.index.to_numpy(str);stop=(m.on.notna()&m.ok.isna()).to_numpy()   # judged at the previous index close
    for k,r in q.iterrows():
        o,h,l,c=(r[x]*r.f for x in 'ohlc');j=k+1;goal=avg*(1+g[min(j,LIMIT)-1]);blocked=stop[np.searchsorted(cal,r.d)-1]
        if added is None and not blocked and l<=.85*e*(1+EPS):b=min(o,.85*e);avg=2*e*b/(e+b);added=r.d;continue
        if h>=goal*(1-EPS):return f'{r.d} 已達停利，約 {goal/f:.2f} 元，應已賣出'
        if j>=LIMIT:return f'{r.d} 已滿 960 個交易日，應在收盤賣出'
    goal=avg*(1+g[min(j,LIMIT)-1]);nxt=[(d,v) for d,v in STEPS['乙'] if d>j];text=f'買進 {day}，第 {j} 個交易日，平均成本 {avg/f:.2f} 元，現價 {c/f:.2f} 元，淨報酬 {COST(c/avg)*100:+.1f}%\n停利價 {goal/f:.2f} 元（目標 {g[j-1]*100:.0f}%）'+(f'，再過 {nxt[0][0]-j} 個交易日降為 {nxt[0][1]*100:.0f}%，{avg*(1+nxt[0][1])/f:.2f} 元' if nxt else '')
    if added:return text+f'\n已在 {added} 加碼，不再加碼'
    return text+f'\n加碼價 {.85*e/f:.2f} 元'+('，目前大跌未確認，暫停加碼' if stop[-1] else '')
if __name__=='__main__':
    a=sys.argv[1:];plan=a[a.index('--plan')+1] if '--plan' in a else 'h2';bought=a[a.index('--bought')+1] if '--bought' in a else None;code=a[a.index('--stock')+1] if '--stock' in a else '0050';assert code.isdigit();last=next((x for x in a if x[:2]=='20' and len(x)==10 and x!=bought),None);goal=a[a.index('--goal')+1] if '--goal' in a else 'fade';assert goal in GOAL;s=series(last);m=market(s);on,ok,dd,ma=m.iloc[-1];on,ok=(x if isinstance(x,str) else None for x in (on,ok));hot=(s.iloc[-1]/s.iloc[-1200:].mean()-1)*100
    print(f'資料日 {s.index[-1]}　加權指數 {s.iloc[-1]:,.0f}　較 250 日最高收盤回落 {dd*100:.1f}%　60 日線 {ma:,.0f}')
    print('大盤狀態：'+('沒有大跌' if on is None else f'{on} 觸發大跌，'+(f'{ok} 已站上 60 日線' if ok else '尚未站上 60 日線')))
    print(f'過熱程度：比五年均價{"高" if hot>=0 else "低"} {abs(hot):.0f}%'+('，歷史上勝率明顯較低的區間，資金宜減半' if hot>=45 else ''))
    print('E1 新部位：'+('先等指數收盤站上 60 日線' if on and not ok else '月底收盤後可用一半資金在隔日開盤買 0050'))
    w=months_above(s);x=w.iloc[-1];why='連續滿 20 個月，不買新股票' if x.run>=20 else f'距離上次長走勢結束只有 {x.gap} 個月，未滿 10 個月，不買新股票' if x.gap<10 else '可以依名單買進'
    print(f'S1、B80 新部位：大盤月收盤到上月底已連續 {w.run.iloc[-2]} 個月在 20 個月均線之上。本月至今 {x.close:,.0f}，均線 {x.ema:,.0f}。若本月底就是這個位置，{why}'+('。大盤大跌尚未回穩，建議先等指數站上 60 日線' if on and not ok else ''))
    if bought:q=pull(f"select trade_date::text d,open::float8 o,high::float8 h,low::float8 l,close::float8 c,adj_factor::float8 f from price_daily where stock_id='{code}' and close>0 and trade_date<='{s.index[-1]}' order by 1");print(f'\n{code} 現有部位\n'+(position_b80(q,bought,m,'s1',True,.6) if plan=='s1' else position_b80(q,bought,m,goal,'--full' in a) if plan=='b80' else position(q,bought,m)))
    print('\nS1、B80、H2 名單：先執行 goal_snapshot.py 與 goal_factors.py，再執行 goal_screen.py calm')
