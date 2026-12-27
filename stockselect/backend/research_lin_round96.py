"""A recent surge that comes back to a rising monthly line on low volume. Thresholds come from rounds 16 and 41."""
from research_lin_next import load, compare, save, np


def mean(x,n):
    """Mean of the previous n rows, today excluded. A gap anywhere in the window gives nan."""
    result = np.full_like(x,np.nan)
    for t in range(n,len(x)):
        result[t] = x[t-n:t].mean(axis=0)
    return result


def lag(x,n):
    result = np.full_like(x,np.nan)
    result[n:] = x[:-n]
    return result


def conditions(close,low,volume):
    """All known after today's close. Returns the three conditions and the distance to the monthly line."""
    eps = 1e-10
    gain = close/lag(close,1)-1
    surge = np.zeros_like(close,dtype=bool)
    for k in range(1,6):
        surge |= lag(gain,k)>=.09-1e-9
    quiet = volume<=.8*mean(volume,20)
    ma = mean(close,20)
    hold = ((ma>lag(ma,5)) & (lag(close,1)>ma) & (low>=ma*.98-eps) & (low<=ma*1.02+eps) & (close>=ma))
    return surge,quiet,hold,close/ma-1


def main():
    m = load("adj_close","close","low","volume")
    surge,quiet,hold,gap = conditions(m.adj_close,m.low*m.adj_close/m.close,m.volume)
    flag = surge&quiet&hold
    pool = np.isfinite(m.score)
    size = pool[m.times].sum(axis=1).mean()
    away = np.nanmedian([gap[x["t"],x["j"]] for x in m.orders])
    usual = np.nanmedian(gap[m.times][pool[m.times]])
    rows = []
    for label,f in [("近五日大漲",surge),("縮量",quiet),("月線附近站穩",hold),("大漲且縮量",surge&quiet),
                    ("大漲且站穩",surge&hold),("縮量且站穩",quiet&hold),("三項都成立",flag)]:
        daily = float((f&pool)[m.times].sum(axis=1).mean())
        rows.append(dict(condition=label,daily=round(daily,2),share=round(daily/size,4),
                         orders=sum(bool(f[x["t"],x["j"]]) for x in m.orders),
                         missed=sum(bool(f[x["t"],x["j"]]) for x in m.orders if x["old"]>20)))
    save(96,"signals",rows)
    by = {x["condition"]:x for x in rows}
    compare(96,m,"大漲後縮量回到月線，他會在這裡買嗎？",
            "三項同時成立才加分，只在當晚有效。前 5 個交易日至少一天還原收盤漲 9% 以上。當天成交量不超過此前 20 日均量的 0.8 倍。月線往上，前一天收盤在月線上，當天最低價落在月線上下 2% 內，收盤不低於月線。門檻沿用第 16 與第 41 輪，計算前寫定。"
            f"\n\n**他買進的前一晚，沒有一筆在月線附近站穩。** 收盤中位數比月線高 {away:.0%}，候選股平常是 {usual:.1%}。"
            f"近五日大漲過的有 {by['近五日大漲']['orders']}／102 筆，候選股平常只有 {by['近五日大漲']['share']:.0%}。"
            f"縮量的有 {by['縮量']['orders']}／102 筆，候選股平常有 {by['縮量']['share']:.0%}。三項都成立的是 {by['三項都成立']['orders']} 筆。",
            "這只說明公開的買進不是在大漲後等回月線才買，不能說明回到月線的股票之後漲不漲。沒公開的買進可能不同。均線與均量不含當天，窗內缺價就不加分。",flag=flag)


if __name__=="__main__":
    main()
