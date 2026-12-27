"""Reserve 8/3/3 floor seats and let the remaining 6 seats compete across groups by original score."""
import numpy as np
import research_lin_next as nxt
from research_lin_quota import inputs, compare, GROUPS
from research_lin_round103 import allocate

FLOOR_QUOTA = (8, 3, 3)


def realized_seats(m, floor_quota=FLOOR_QUOTA):
    counts = []
    for t in m.times:
        ids = allocate(m.rank[t], m.kind[t], floor_quota)
        counts.append(np.bincount(m.kind[t, ids], minlength=3))
    arr = np.asarray(counts, dtype=int)
    rows = []
    for g, name in enumerate(GROUPS):
        col = arr[:, g]
        extra = np.maximum(0, col - floor_quota[g])
        rows.append(dict(
            group=name,
            floor=floor_quota[g],
            mean_seats=round(float(col.mean()), 2),
            median_seats=int(np.median(col)),
            min_seats=int(col.min()),
            max_seats=int(col.max()),
            mean_extra=round(float(extra.mean()), 2),
        ))
    return rows


def main():
    m = inputs()
    stats = realized_seats(m, FLOOR_QUOTA)
    nxt.save(118, "signals", stats)
    quotas = {t: FLOOR_QUOTA for t in m.times}
    tab = nxt.table(
        ["分組", "保底席數", "平均實際席數", "中位數", "最少", "最多", "平均爭得彈性席"],
        [list(x.values()) for x in stats],
    )
    compare(
        118, m,
        "先保底 8＋3＋3 席、留 6 席跨組競爭，比硬性 12＋4＋4 好嗎？",
        "每晚先按原分數保留近期標過 8 席、較早標過 3 席、從沒標過 3 席，剩餘 6 席由尚未入選的所有候選股按當晚原分數直接跨組競爭。",
        quotas=quotas,
        notes=tab + "\n\n上表統計 298 晚實際落到各組的席數，只看固定保底 8／3／3，不另外挑選最佳比例。",
    )


if __name__ == "__main__":
    main()
