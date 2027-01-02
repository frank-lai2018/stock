"""A pair of five-day industry leaders before the target's move."""
import numpy as np
import research_lin_next as nxt
import research_lin_round74 as r
from research_lin_returns import panel, rates, rate_table, subgroup


def peer_counts(pool, returns, industries):
    peers = np.zeros(pool.shape, dtype=int)
    leaders = np.zeros_like(peers)
    for industry in np.unique(industries):
        if not industry:
            continue
        ix = np.flatnonzero(industries == industry)
        valid = pool[:,ix] & np.isfinite(returns[:,ix])
        hot = valid & (returns[:,ix] >= .10)
        peers[:,ix] = valid.sum(axis=1,keepdims=True) - valid
        leaders[:,ix] = hot.sum(axis=1,keepdims=True) - hot
    return peers, leaders


def main():
    m = panel("r5")
    info = r.copied("stocks").set_index("stock_id").industry.reindex(m.ids).fillna("").to_numpy(str)
    peers, leaders = peer_counts(m.pool,m.r5,info)
    valid = (peers>=3) & (m.r5<.10)
    flag = valid & (leaders>=2)
    data = rates(m,[("同業先動",flag),("未達兩檔",valid & ~flag),("自己已漲一成",m.r5>=.10),
                    ("其他或缺資料",~valid & ~(m.r5>=.10))])
    nxt.save(102,"opportunities",data)
    nxt.save(102,"signals",[dict(day=x["day"],stock=x["stock"],industry=info[x["j"]],
                                 peers=peers[x["t"],x["j"]],leaders=leaders[x["t"],x["j"]],
                                 r5=m.r5[x["t"],x["j"]]) for x in m.orders])
    nxt.compare(102,m,"同業先漲，能提早抓到下一檔嗎？",f"""對照相同產業、排除自己，至少 3 檔候選同業有 5 日漲跌資料。其中至少 2 檔漲一成，自己尚未漲一成，當晚加 0.5。

{rate_table(data)}

每萬檔次只計在候選池的股票。前兩列都限定自己近 5 日漲幅低於一成。

{subgroup(m,flag)}""",
                "分類沿用第 74 輪固定產業資料。大產業較容易同時出現兩檔強股，產業相同也不保證屬於同一題材。",flag=flag)


if __name__ == "__main__":
    main()
