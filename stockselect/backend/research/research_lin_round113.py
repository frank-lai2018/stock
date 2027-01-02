"""Does order in a hashtag list carry information beyond frequency?"""
import re
import numpy as np
import research_lin_round74 as r
import research_lin_next as nxt
from research_lin_returns import rates,rate_table
from research_lin_quota import inputs,compare


def broadcasts(m):
    names = r.copied("stocks").set_index("stock_id").name.reindex(m.ids)
    shows = r.streams({re.sub(r"[-*].*$","",v).strip():k for k,v in names.dropna().items()})
    assert [s.video for s in shows]==list(m.videos)
    assert np.array_equal(m.aired,np.array([s.day for s in shows],dtype="datetime64[ns]"))
    return [[m.idx[s] for s in show.stocks if s in m.idx] for show in shows]


def positions(shows, size):
    # Row zero is the period before the first show. Short titles reset all flags.
    result = np.zeros((len(shows)+1,size),dtype=np.int8)
    for k,stocks in enumerate(shows,1):
        if len(stocks)>=4:
            result[k,stocks[:2]] = 1
            result[k,stocks[2:-2]] = 2
            result[k,stocks[-2:]] = 3
    return result


def main():
    m = inputs("videos","aired")
    shows = broadcasts(m)
    index = np.searchsorted(m.aired,m.days,side="right")
    pos = positions(shows,len(m.ids))[index]
    assert not ((pos>0)&(m.kind!=0)).any()
    stats = rates(m,[(name,pos==i) for i,name in enumerate(["前兩檔","中間","末兩檔"],1)])
    nxt.save(113,"opportunities",stats)
    nxt.save(113,"signals",[dict(evening=m.dates[t],video=m.videos[index[t]-1],
                                 title_codes=" ".join(m.ids[shows[index[t]-1]])) for t in m.times])
    compare(113,m,"標題最後兩檔，比前兩檔更值得留意嗎？",
            "取訊號日晚已播出的最後一場，至少辨識出四檔時，最後兩檔加 0.5 分，到下一場就重新判斷。依標題中的順序，重複代號只留第一次。",flag=pos==3,
            notes=rate_table(stats)+"\n\n每萬檔次的分母是各位置在候選池中累計出現的檔次。沒有下一場時同一標題可能跨日重複。歷史標題可能經過編輯，次序也可能受固定招牌股影響。")


if __name__=="__main__":
    main()
