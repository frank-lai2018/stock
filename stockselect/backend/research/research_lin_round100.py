"""Compare older title mentions with other eligible names on the same evenings."""
import numpy as np
import research_lin_next as nxt
from research_lin_returns import panel, subgroup


def main():
    m = panel("bias", "r5", "r20", "volume", "foreign5")
    older = m.kind == 1
    tests = [("站上月線", m.bias, 0), ("近 5 日上漲", m.r5, 0), ("近 20 日上漲", m.r20, 0),
             ("當日放量", m.volume, 1), ("5 日外資淨買", m.foreign5, 0)]
    flag = older & (m.bias > 0) & (m.r5 > 0) & (m.r20 > 0)
    known = np.isfinite(m.bias + m.r5 + m.r20)
    tests.append(("前三項同時成立", np.where(known, flag, np.nan), 0))
    details, data = [], []
    for label, field, threshold in tests:
        obs, ctrl = [], []
        for x in m.orders:
            t, j = x["t"], x["j"]
            if not older[t, j] or not np.isfinite(field[t,j]):
                continue
            other = m.pool[t] & older[t] & ~m.bought[t] & np.isfinite(field[t])
            if not other.any():
                continue
            obs.append(int(field[t,j] > threshold))
            ctrl.append(float((field[t,other] > threshold).mean()))
            details.append(dict(day=x["day"], stock=x["stock"], feature=label, fired=obs[-1],
                                peers=other.sum(), rate=ctrl[-1], eligible=m.pool[t,j]))
        data.append(dict(feature=label, n=len(obs), met=sum(obs), pct=round(100*np.mean(obs),1),
                         control=round(100*np.mean(ctrl),1), gap=round(100*(np.mean(obs)-np.mean(ctrl)),1)))
    nxt.save(100,"signals",details)
    nxt.save(100,"features",data)
    table = nxt.table(["特徵","可比筆數","符合","占比 %","對照 %","差距（百分點）"],
                      [list(x.values()) for x in data])
    nxt.compare(100, m, "較早標過的股票，回頭買之前有哪些特徵？",
                f"""較早標過的股票若站上月線，且近 5 日、20 日都上漲，當晚原分加 0.5。放量指成交量高於此前 20 日均量。

{table}

每筆對照是同晚其餘較早標過、符合候選資格且當天未對應次日公開買進的股票，先算當晚比例，再按買進筆數等權平均。特徵缺值排除。買進端保留候選池外可觀測者，無法加分入榜。

{subgroup(m,flag)}""",
                "對照未配對成交額與產業。描述上的高比例不代表能提高原榜涵蓋，原分數已計入部分動能。",flag=flag)


if __name__ == "__main__":
    main()
