"""Round 63 data: margin balance of every stock on every trading day. See research/lin_round63/design.md.

Everything goes to .local/lin_round63 (research only). The database is only read, never written.
Downloaded files are untrusted, so this program stands alone and those steps are run in isolated mode:
    python -I -X utf8 research_lin_round63_fetch.py finmind    electronics companies that have left the exchange
    python -I -X utf8 research_lin_round63_fetch.py parse      the same as one table
The step `database` needs DATABASE_URL and saves the project's own table:
    python -X utf8 research_lin_round63_fetch.py database
"""
import argparse
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[1]
CACHE = HERE / ".local" / "lin_round63"
FM = CACHE / "finmind"
API = "https://api.finmindtrade.com/api/v4/data"
SET = "TaiwanStockMarginPurchaseShortSale"
AGENT = {"User-Agent": "Mozilla/5.0"}
FIRST, LAST = "2011-06-01", "2026-12-18"                              # the span of the completed prices


def missing():
    """Companies that are not in the database, from the plan of round 43."""
    p = pd.read_csv(HERE / ".local" / "lin_round43" / "plan.csv", dtype=str, encoding="utf-8-sig")
    return sorted(p[p.why == "absent"].stock.unique())


def fetch_finmind(pause=1.5):
    """One small request a company; the free quota is by the hour, so wait instead of hammering."""
    FM.mkdir(parents=True, exist_ok=True)
    for s in missing():
        path = FM / f"{SET}_{s}_{FIRST}_{LAST}.json"
        while not path.exists():
            try:
                with urllib.request.urlopen(urllib.request.Request(f"{API}?dataset={SET}&data_id={s}&start_date={FIRST}&end_date={LAST}", headers=AGENT), timeout=60) as reply:
                    body = json.loads(reply.read())
            except urllib.error.HTTPError as error:
                if error.code not in (402, 429):
                    raise
                print("quota reached, waiting ten minutes", flush=True)
                time.sleep(600)
                continue
            assert body.get("status") == 200, (s, body.get("msg"))
            path.write_text(json.dumps(body["data"], ensure_ascii=False), "utf-8")
            time.sleep(pause)


def row(r):
    """Stock, day and balance of one record; anything that does not look like it is refused."""
    s, day, value = str(r["stock_id"]), str(r["date"]), r["MarginPurchaseTodayBalance"]
    assert re.fullmatch(r"\d{4}", s) and re.fullmatch(r"\d{4}-\d\d-\d\d", day) and isinstance(value, int) and 0 <= value < 10 ** 8, r
    return s, day, value


def parse():
    out = []
    for s in missing():
        rows = [row(r) for r in json.loads((FM / f"{SET}_{s}_{FIRST}_{LAST}.json").read_text("utf-8"))]
        assert all(r[0] == s for r in rows), s
        out += rows
    d = pd.DataFrame(out, columns=["stock", "day", "balance"])
    d["day"] = pd.to_datetime(d.day)
    twice = d[d.duplicated(["stock", "day"], keep=False)]
    assert (twice.groupby(["stock", "day"]).balance.nunique() == 1).all()
    d = d.drop_duplicates(["stock", "day"])
    d.to_pickle(CACHE / "delisted.pkl")
    print("delisted:", d.stock.nunique(), "of", len(missing()), "companies,", len(d), "rows, without any:", [s for s in missing() if s not in set(d.stock)], flush=True)


def database():
    import os

    import psycopg2
    CACHE.mkdir(parents=True, exist_ok=True)
    c = psycopg2.connect(os.environ["DATABASE_URL"])
    c.set_session(readonly=True)
    with c, c.cursor() as q, (CACHE / "margin.csv").open("wb") as f:
        q.copy_expert(f"COPY (SELECT stock_id, trade_date, margin_balance FROM margin_trading WHERE trade_date BETWEEN '{FIRST}' AND '{LAST}' ORDER BY 1, 2) TO STDOUT WITH CSV HEADER", f)
    c.close()
    d = pd.read_csv(CACHE / "margin.csv", dtype=dict(stock_id=str), parse_dates=["trade_date"])
    d.columns = ["stock", "day", "balance"]
    assert not d.duplicated(["stock", "day"]).any() and d.balance.min() >= 0
    d.to_pickle(CACHE / "database.pkl")
    (CACHE / "margin.csv").unlink()
    print(len(d), "rows", d.stock.nunique(), "stocks", d.day.min().date(), d.day.max().date(), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["finmind", "parse", "database"])
    dict(finmind=fetch_finmind, parse=parse, database=database)[p.parse_args().stage]()
