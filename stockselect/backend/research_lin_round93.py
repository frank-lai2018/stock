"""A returning hashtag is different from a first-ever hashtag."""
import re
from research_lin_next import load, compare, save, np, CACHE, read


def comeback(tags):
    last = {}
    signals = []
    for i,stocks in enumerate(tags):
        for stock in sorted(set(stocks)):
            if stock in last and i-last[stock]>20:
                signals.append((i,stock,last[stock]))
            last[stock] = i
    return signals


def main():
    import research_lin_round74 as r
    m = load("videos","aired","named20")
    info = read(CACHE/"lin_round74"/"stocks.csv")
    names = {re.sub(r"[-*].*$","",x["name"]).strip():x["stock_id"] for x in info if x["stock_id"] in m.idx}
    shows = r.streams(names)
    assert [s.video for s in shows]==list(m.videos)
    tags = [s.stocks for s in shows]
    flag = np.zeros_like(m.score,dtype=bool)
    aired = m.aired.searchsorted(m.days,side="right")
    rows = []
    for i,stock,prev in comeback(tags):
        if stock not in m.idx:
            continue
        on = (aired>i)&(aired<=i+3)
        flag[on,m.idx[stock]] = True
        rows.append(dict(stock=stock,previous=shows[prev].day.date(),day=shows[i].day.date(),
                         absent=i-prev-1,video=shows[i].video))
    assert not np.any(flag&(m.named20==0))
    save(93,"signals",rows)
    compare(93,m,"消失二十場後又被點名，值得往前排嗎？",
            f"沿用第 74 輪的標題辨識。{len(shows)} 場中找到 {len(rows)} 次同股相隔至少 20 場沒被標、後來再被標。只在回歸當場和之後兩場有效，依前一交易日已播場次判定。首次上標題不算。",
            "此訊號只能幫曾經被標過的股票。加分若讓新股名額減少，就算熟股增加也要一起列帳。標題可能是回顧或出場解說，並不代表買進。",flag=flag)


if __name__=="__main__":
    main()