"""Show whether the crash rule is armed or confirmed and list the current twenty stocks.

Reads the local snapshot only. Refresh it first, using the wanted date:
    python goal_snapshot.py 2026-12-31
    python goal_factors.py
Usage: python goal_screen.py [calm] [YYYY-MM-DD]
The calm option lists the low-volatility stocks that H2 buys at each month end. H1 used the same list.
"""
import sys,warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
from goal_basket import *

def state(t):
    """Follow the published rule: arm at a 25% drawdown, confirm above the 60-day average, reset within 5% of the high."""
    armed=confirmed=None
    for u in range(250,t+1):
        if armed is None:
            if drawdown[u]>=.25:armed=u
        elif drawdown[u]<=.05:armed=confirmed=None
        if armed is not None and confirmed is None and index[u]>ma60[u]:confirmed=u
    return armed,confirmed
def h1(t,k=20):
    x=factors(t);s=(-x.depth).rank(pct=True).fillna(0)+(-x.vol).rank(pct=True).fillna(0);y=x.assign(score=s).nlargest(k,'score');m=members.set_index('stock_id').reindex(y.stock_id)
    return pd.DataFrame(dict(stock_id=y.stock_id.to_numpy(),name=m.name.to_numpy(),industry=m.industry.to_numpy(),close=np.asarray(raw[y.i.to_numpy(),3,t]).astype(float).round(2),below_high_pct=(y.depth.to_numpy().astype(float)*100).round(1),daily_vol_pct=(y.vol.to_numpy().astype(float)*100).round(2),amount_yi=(y.amount.to_numpy().astype(float)/1e8).round(1)))
if __name__=='__main__':
    args=[a for a in sys.argv[1:] if a!='calm'];t=int(np.searchsorted(dates,args[0],side='right'))-1 if args else n-1
    if 'calm' in sys.argv:
        z=h1(t);z.to_csv(OUT/f'h2_candidates_{dates[t]}.csv',index=False,encoding='utf-8-sig');last=t==n-1 or dates[t][:7]!=dates[t+1][:7]
        pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',200);print(f'H2 低波動　資料日 {dates[t]}　'+('月底名單，隔日開盤買進' if last and t!=n-1 else '預覽，正式名單以每月最後交易日收盤為準'));print(z.to_string(index=False));armed,confirmed=state(t);print('買進：每檔先買預算的一半，盤中跌到首筆買價的 85% 再買另一半，只加碼一次。大跌未確認時不加碼。\n停利：第 1 至 120 個交易日 30%，121 日起 20%，241 日起 15%，361 日起 10%，以平均成本計算。第 960 日收盤賣出。\n大盤：'+('沒有大跌觸發。' if armed is None else f'{dates[armed]} 觸發大跌，'+(f'{dates[confirmed]} 已站上 60 日線。' if confirmed is not None else f'尚未站上 60 日線（指數 {index[t]:,.0f}，60 日線 {ma60[t]:,.0f}）。這段期間不加碼。剛要開始的人建議等站上後的月底再買，見 h2.md。')));sys.exit()
    armed,confirmed=state(t);five=index[max(0,t-1199):t+1].mean()
    print(f'資料日 {dates[t]}　指數 {index[t]:,.0f}　較 250 日最高收盤回落 {drawdown[t]*100:.1f}%')
    print(f'60 日線 {ma60[t]:,.0f}　五年均線 {five:,.0f}（指數{'高' if index[t]>=five else '低'} {abs(index[t]/five-1)*100:.0f}%）')
    if armed is None:print(f'狀態：未觸發。收盤跌到 {np.nanmax(index[t-249:t+1])*.75:,.0f} 以下才觸發。')
    else:print(f'狀態：{dates[armed]} 觸發，已過 {t-armed} 個交易日。'+(f'{dates[confirmed]} 站上 60 日線。' if confirmed is not None else '尚未站上 60 日線。'))
    x=factors(t);i=chosen(x,CASES['大型低淨值比']);m=members.set_index('stock_id').reindex(codes[i]);y=x.set_index('i').loc[i]
    z=pd.DataFrame(dict(stock_id=codes[i],name=m.name.to_numpy(),industry=m.industry.to_numpy(),close=np.asarray(raw[i,3,t]).astype(float).round(2),amount_yi=(y.amount.to_numpy().astype(float)/1e8).round(1),pbr=y.pbr.to_numpy().round(2),dividend_yield=y['yield'].to_numpy().round(2),below_high_pct=(y.depth.to_numpy().astype(float)*100).round(1)))
    z.to_csv(OUT/f'candidates_{dates[t]}.csv',index=False,encoding='utf-8-sig')
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',200);print(z.to_string(index=False))
