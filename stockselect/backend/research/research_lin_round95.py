"""First confirmed 60-day breakout after a quiet stretch."""
from research_lin_next import load, compare, np


def first_breakout(close,high):
    result = np.zeros_like(close,dtype=bool)
    valid = np.zeros_like(result)
    breakout = np.zeros_like(result)
    for t in range(60,len(close)):
        ceiling = high[t-60:t].max(axis=0)
        valid[t] = np.isfinite(ceiling)&np.isfinite(close[t])
        breakout[t] = valid[t]&(close[t]>ceiling)
        if t>=80:
            result[t] = breakout[t]&valid[t-20:t].all(axis=0)&~breakout[t-20:t].any(axis=0)
    return result


if __name__=="__main__":
    m = load("adj_high","adj_close")
    f = first_breakout(m.adj_close,m.adj_high)
    compare(95,m,"隔了二十天才再突破，能提早發現新面孔嗎？",
            "當晚還原收盤嚴格高於前 60 個交易日的最高還原價，前 20 個交易日每天都未達同一標準。要求這 21 次判斷的價格都完整。只在突破當晚觸發。",
            "原榜已考慮價格與近期高點的距離。這裡測首次突破額外調整排名的效果，沒有測突破之後的交易報酬。缺價、停牌及歷史不足的股票不加分。",flag=f)
