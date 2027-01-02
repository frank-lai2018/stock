"""Exploratory follow-up, deliberately kept separate from all decision gates."""
from concurrent.futures import ProcessPoolExecutor
import pandas as pd

import research_lin_round21 as s

EXTRA = ("both_first", "both_only", "high_then_flow")


def run():
    tasks = [(k, "tech", mode, v) for k, *_ in s.r.pf.ACCOUNTS
             for mode in ("regular", "opening") if mode == "regular" or k == s.FULL
             for v in EXTRA]
    with ProcessPoolExecutor(5) as executor:
        list(executor.map(s.simulate, tasks))
    raw = pd.concat([pd.read_pickle(s.result_path(t)) for t in tasks])
    base = pd.read_csv(s.OUT / "seeds.csv")
    base = base[base.pool == "tech"]
    output = []
    for (mode, seg, v), frame in raw.groupby(["mode", "segment", "variant"]):
        x = frame.set_index("seed").sort_index()
        for ref in ("Q", "F3", "only_H24"):
            b = base[(base["mode"] == mode) & (base.segment == seg) & (base.variant == ref)]
            b = b.set_index("seed").sort_index()
            assert len(b) == len(x) == s.r.N and b.index.equals(x.index)
            diff = x.cagr - b.cagr
            output.append(dict(mode=mode, segment=seg, variant=v, ref=ref,
                               **x[["cagr", "mdd", "sharpe", "entries"]].median().to_dict(),
                               gain=diff.median(), risk=(x.mdd-b.mdd).median(), beat=100*(diff > 0).mean()))
    s.save(pd.DataFrame(output), "exploratory_accounts")


if __name__ == "__main__":
    run()
