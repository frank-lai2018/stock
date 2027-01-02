"""Separate explicit profit-taking disclosures from fixed-horizon price changes."""
import numpy as np
import research_lin_next as nxt
from research_lin_returns import panel, rates, rate_table, subgroup


def main():
    m = panel("adj_close")
    shows = {x["video"]: x["day"] for x in nxt.read(nxt.OUT/"lin_round49/streams.csv")}
    profit = np.zeros_like(m.bought)
    evidence, last = [], {}
    for x in nxt.read(nxt.OUT/"lin_round49/slips.csv"):
        if x["act"] not in ("half","out"):
            continue
        video = x["video"]
        note = last[video] if x["note"] == "同上" else x["note"]
        last[video] = note
        day = max(x["day"], shows[video])
        explicit = "獲利" in note
        if explicit:
            profit[m.dates.index(day):,m.idx[x["stock"]]] = True
        evidence.append(dict(day=x["day"], stock=x["stock"], name=x["name"], known=day,
                             video=video, second=x["second"], explicit=int(explicit), text=note))
    nxt.save(101,"disclosures",evidence)
    # Use the frozen 120 de-duplicated purchases to include purchases before the evaluation period.
    orders = sorted((x for x in nxt.read(nxt.OUT/"lin_round74/events.csv") if x["kind"]=="slip"),
                    key=lambda x: (x["day"],x["stock"]))
    assert len(orders) == 120
    all_buys = np.zeros_like(profit)
    status = np.zeros_like(m.score, dtype=int)
    entries = []
    for x in orders:
        t, j = m.dates.index(x["day"]), m.idx[x["stock"]]
        all_buys[t,j] = True
        if t+20 >= len(m.days):
            continue
        change = m.adj_close[t+20,j]/m.adj_close[t,j]-1
        if not np.isfinite(change):
            continue
        k = max(t+20, int(np.searchsorted(m.dates,x["known"])))
        if k >= len(m.days):
            continue
        # Later purchase dates take precedence even when earlier orders are disclosed late.
        status[k:,j] = 1 if change > 0 else -1
        entries.append(dict(stock=x["stock"],day=x["day"],shown=x["known"],end=m.dates[t+20],
                            usable=m.dates[k], return20=round(float(change),7)))
    nxt.save(101,"signals",entries)
    assert np.array_equal(all_buys[1:][m.times], m.bought[m.times])
    cases = [("有明說獲利",profit),("未見明說獲利",~profit),("20 日上漲",status>0),
             ("20 日未漲",status<0),("尚無可用結果",status==0)]
    data = rates(m,cases)
    nxt.save(101,"opportunities",data)
    cohort = []
    for j in np.flatnonzero((status != 0).any(axis=0)):
        k = np.flatnonzero(status[:,j])[0]
        if k+60 >= len(m.days):
            continue
        cohort.append(dict(stock=m.ids[j], first=m.dates[k], end=m.dates[k+60],
                           up=int(status[k,j]>0), repeat=int(all_buys[k+1:k+61,j].any())))
    nxt.save(101,"cohort",cohort)
    def ratio(up):
        group = [x for x in cohort if x["up"]==up]
        return f"{sum(x['repeat'] for x in group)}／{len(group)}"
    wins = [x for x in evidence if x["explicit"]]
    nxt.compare(101,m,"先前公開買進後上漲，還會再買嗎？",f"""**每檔只看第一次能判斷的結果，之後 60 個交易日有再買的，上漲組 {ratio(1)} 檔，未漲組 {ratio(0)} 檔。** 這段追蹤使用第 74 輪去重後的 120 筆，含評分期以前，剔除未滿 60 日者。以下評分只用固定的 102 筆。

{rate_table(data)}

前兩列按公開說法分，後三列按價格表現分，兩組不可相加。14 筆出清或減碼中，{len(wins)} 筆、{len(set(x['stock'] for x in wins))} 檔明說獲利，含同場註明「同上」的紀錄。以交易日與影片日期較晚者起算。其餘沒有足夠資料確定損益，不能歸成虧損。

加分只用價格替代指標。從過去買進當日還原收盤到第 20 個交易日收盤，兩者都已知且已公開後才可用。每晚取最近一筆已可判斷的買進，上漲者加 0.5。

{subgroup(m,status>0)}""",
                "沒有完整的進出場價格、費用與虧損單。股票本身受關注的程度也可能影響再買次數，不能斷言賺錢造成回購。",flag=status>0)


if __name__ == "__main__":
    main()
