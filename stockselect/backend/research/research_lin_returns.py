"""Common dated candidate and outcome panels for rounds 99–103."""
import numpy as np
import research_lin_next as nxt

GROUPS = ("近期標過", "較早標過", "從沒標過")


def panel(*extra):
    m = nxt.load("named20", *extra)
    m.pool = np.isfinite(m.score)
    m.pool[-1] = False
    m.bought = np.zeros_like(m.pool)
    for x in m.orders:
        m.bought[x["t"], x["j"]] = True
    m.kind = np.where(m.named20 > 0, 0, np.where(m.ever, 1, 2))
    assert m.bought.sum() == 102 and m.pool.any(axis=1).sum() == len(m.times)
    assert np.bincount(m.kind[m.bought]).tolist() == [45, 24, 33]
    return m


def rates(m, cases):
    out = []
    for name, mask in cases:
        num = int((m.bought & mask).sum())
        eligible = mask & m.pool
        hits, n = int((m.bought & eligible).sum()), int(eligible.sum())
        out.append(dict(group=name, buys=num, eligible_buys=hits, opportunities=n,
                        per10000=round(hits * 10000 / n, 2) if n else "—"))
    return out


def rate_table(rows):
    return nxt.table(["分組","買進","在候選池的買進","候選檔次","每萬檔次買進"],
                     [list(row.values()) for row in rows])


def subgroup(m, flag):
    place = nxt.ranks(m.score + 0.5 * flag)
    rows = []
    for i, label in enumerate(GROUPS):
        on = m.bought & (m.kind == i)
        rows.append([label, on.sum(), (on & flag).sum(), (on & (m.rank <= 20)).sum(),
                     (on & (place <= 20)).sum()])
    return nxt.table(["分組","筆數","符合訊號","原榜","調整後"], rows)
