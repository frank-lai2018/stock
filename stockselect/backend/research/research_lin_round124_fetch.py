"""Price-earnings ratios of round 124, read from our own database (read only) and kept as a table of days by stocks.
Run with DATABASE_URL set:  python -X utf8 research_lin_round124_fetch.py"""
from pathlib import Path
import os

import numpy as np
import pandas as pd

CACHE = Path(__file__).resolve().parents[1] / ".local" / "lin_round124"
FIRST, LAST = "2011-06-01", "2026-12-18"


def database():
    import psycopg2
    CACHE.mkdir(parents=True, exist_ok=True)
    c = psycopg2.connect(os.environ["DATABASE_URL"])
    c.set_session(readonly=True)
    with c, c.cursor() as q, (CACHE / "per.csv").open("wb") as f:
        q.copy_expert(f"COPY (SELECT stock_id, trade_date, per FROM valuation_daily WHERE trade_date BETWEEN '{FIRST}' AND '{LAST}' AND length(stock_id) = 4 ORDER BY 1, 2) TO STDOUT WITH CSV HEADER", f)
    c.close()
    d = pd.read_csv(CACHE / "per.csv", dtype=dict(stock_id=str, per=np.float32), parse_dates=["trade_date"])
    assert not d.duplicated(["stock_id", "trade_date"]).any() and (d.per < 0).sum() <= 1
    d["per"] = d.per.where(d.per >= 0, 0)                                        # 1449 on 2020-11-27 is stored as -1: no ratio
    d.pivot(index="trade_date", columns="stock_id", values="per").to_pickle(CACHE / "per.pkl")
    (CACHE / "per.csv").unlink()
    print(len(d), "rows", d.stock_id.nunique(), "stocks", d.trade_date.min().date(), d.trade_date.max().date(), "without a ratio:", int((~(d.per > 0)).sum()), flush=True)


if __name__ == "__main__":
    database()
