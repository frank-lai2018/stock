"""What E1 and H2 say today: market state, how hot the index is, and the price levels for a position.

Reads the database only. No snapshot is needed.

    python goal_status.py                       # latest session
    python goal_status.py 2020-03-20            # as of an earlier date
    python goal_status.py --bought 2026-05-04                # levels for 0050 bought at that day's open
    python goal_status.py --bought 2026-11-02 --stock 2412   # the same for an H2 stock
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
    a=sys.argv[1:];bought=a[a.index('--bought')+1] if '--bought' in a else None;code=a[a.index('--stock')+1] if '--stock' in a else '0050';assert code.isdigit();last=next((x for x in a if x[:2]=='20' and x!=bought),None);s=series(last);m=market(s);on,ok,dd,ma=m.iloc[-1];on,ok=(x if isinstance(x,str) else None for x in (on,ok));hot=(s.iloc[-1]/s.iloc[-1200:].mean()-1)*100
    print(f'資料日 {s.index[-1]}　加權指數 {s.iloc[-1]:,.0f}　較 250 日最高收盤回落 {dd*100:.1f}%　60 日線 {ma:,.0f}')
    print('大盤狀態：'+('沒有大跌' if on is None else f'{on} 觸發大跌，'+(f'{ok} 已站上 60 日線' if ok else '尚未站上 60 日線')))
    print(f'過熱程度：比五年均價{"高" if hot>=0 else "低"} {abs(hot):.0f}%'+('，歷史上勝率明顯較低的區間，資金宜減半' if hot>=45 else ''))
    print('E1 新部位：'+('先等指數收盤站上 60 日線' if on and not ok else '月底收盤後可用一半資金在隔日開盤買 0050'))
    if bought:q=pull(f"select trade_date::text d,open::float8 o,high::float8 h,low::float8 l,close::float8 c,adj_factor::float8 f from price_daily where stock_id='{code}' and close>0 and trade_date<='{s.index[-1]}' order by 1");print(f'\n{code} 現有部位\n'+position(q,bought,m))
    print('\nH2 名單：先執行 goal_snapshot.py 與 goal_factors.py，再執行 goal_screen.py calm')
