"""How many broadcasts have passed since the last title?"""
import re
import numpy as np
import research_lin_round74 as r
import research_lin_next as nxt
from research_lin_returns import panel, rates, rate_table

LABELS = ["0–4 場", "5–19 場", "20–39 場", "40–79 場", "80 場以上", "從沒標過"]


def waits(m):
    info = r.copied("stocks").set_index("stock_id").name.reindex(m.ids)
    shows = r.streams({re.sub(r"[-*].*$", "", n).strip(): sid for sid, n in info.dropna().items()})
    assert [s.video for s in shows] == m.videos.tolist()
    last = np.full(len(m.ids), -1)
    gap = np.full(m.score.shape, -1, dtype=int)
    calendar = np.full_like(gap, -1)
    start = np.searchsorted(m.days, m.aired, side="right") - 1
    k = 0
    for t, day in enumerate(m.days):
        while k < len(shows) and m.aired[k] <= day:
            for sid in shows[k].stocks:
                if sid in m.idx:
                    last[m.idx[sid]] = k
            k += 1
        known = last >= 0
        gap[t, known] = k - 1 - last[known]
        calendar[t, known] = t - start[last[known]]
    assert np.array_equal(gap >= 0, m.ever > 0)
    assert np.array_equal((gap >= 0) & (gap < 20), m.named20 > 0)
    return gap, calendar


def main():
    m = panel("videos", "aired")
    gap, sessions = waits(m)
    group = np.where(gap < 0, 5, np.digitize(gap, [5, 20, 40, 80]))
    rows = rates(m, [(s, group == i) for i, s in enumerate(LABELS)])
    nxt.save(99, "summary", rows)
    nxt.save(99, "events", [dict(**x, broadcasts=gap[x["t"], x["j"]], sessions=sessions[x["t"], x["j"]])
                            for x in m.orders])
    past = m.bought & (m.kind == 1)
    nxt.publish(99, "隔幾場沒再提，他還會買？", f"""**102 筆中，45 筆近 20 場提過，24 筆更早提過，33 筆在收錄的標題從沒出現。** 那 24 筆從上次點名到比對日晚間，中位數隔了 {np.median(gap[past]):g} 場、{np.median(sessions[past]):g} 個交易日。

{rate_table(rows)}

「0 場」代表截至買進前一交易日晚，最新一場還在標。按播出場次計，不以日曆天數替代。每檔每晚符合候選條件算 1 檔次，分子只算其中隔日有公開買進的筆數。共 {len(m.times)} 個晚上，有一筆買進未進當晚候選池，仍保留在買進總數。

過去提過的股票包括第一次有公開買進紀錄的股票，不能都當作回購。直播收錄從 2025 年 3 月底開始，之前有沒有標過無從判斷。逐筆檔的 −1 表示沒有已知標題。""")


if __name__ == "__main__":
    main()
