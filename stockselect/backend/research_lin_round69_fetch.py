"""Contract liabilities of every company in the accounts, quarter by quarter: money that customers have paid for goods not yet delivered.
Everything goes to .local/lin_round69; one request per company to the free FinMind API, no login, slower than its hourly limit. Can be stopped and started again.

    python -X utf8 research_lin_round69_fetch.py               # about seven hours
    python -X utf8 research_lin_round69_fetch.py database      # the quarters the database has as well, to compare; needs DATABASE_URL, only read"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import research_lin_round57 as r57

CACHE = r57.CACHE.parent / "lin_round69" / "balance"
URL, START, END, PAUSE, WAIT = "https://api.finmindtrade.com/api/v4/data", "2015-01-01", "2026-12-18", 12.2, 900      # 300 requests an hour are free
ITEMS = ("CurrentContractLiabilities", "NoncurrentContractLiabilities", "AdvanceReceipts", "TotalAssets")


def companies():
    """Companies of the accounts of 2017-26, electronics first: the item exists since the accounting rules of 2018."""
    seen = [str(s) for who in ("electronics", "others") for s in sorted(r57.load(who, "2017-26").ids)]
    return list(dict.fromkeys(seen))


def fetch(stock):
    q = urllib.parse.urlencode(dict(dataset="TaiwanStockBalanceSheet", data_id=stock, start_date=START, end_date=END))
    with urllib.request.urlopen(f"{URL}?{q}", timeout=60) as r:
        d = json.load(r)
    assert d["status"] == 200, d
    rows = [[x["date"], x["type"], x["value"], x["origin_name"]] for x in d["data"] if x["type"] in ITEMS or "合約負債" in x["origin_name"] or "預收" in x["origin_name"]]
    (CACHE / f"{stock}.json").write_text(json.dumps(dict(quarters=sorted({x["date"] for x in d["data"]}), rows=rows), ensure_ascii=False), encoding="utf-8")
    return len(rows)


def database():
    import pandas as pd
    import psycopg2
    c = psycopg2.connect(os.environ["DATABASE_URL"])
    c.set_session(readonly=True)
    d = pd.read_sql("SELECT stock_id, period_date, value::float8 AS value FROM financial_statement WHERE statement = 'balance' AND item = 'CurrentContractLiabilities'", c)
    d.to_pickle(CACHE.parent / "database.pkl")
    print(len(d), "rows of", d.stock_id.nunique(), "companies")


if __name__ == "__main__" and sys.argv[1:] == ["database"]:
    database()
elif __name__ == "__main__":
    CACHE.mkdir(parents=True, exist_ok=True)
    todo = [s for s in companies() if not (CACHE / f"{s}.json").exists()]
    print(len(todo), "companies", flush=True)
    for k, s in enumerate(todo):
        while True:
            try:
                n = fetch(s)
                break
            except urllib.error.HTTPError as e:
                if e.code not in (402, 429):                               # anything but the hourly limit is a real problem
                    raise
                print("limit reached, waiting", flush=True)
                time.sleep(WAIT)
            except (urllib.error.URLError, TimeoutError) as e:
                print(s, e, flush=True)
                time.sleep(60)
        if k % 25 == 0:
            print(k, s, n, flush=True)
        time.sleep(PAUSE)
    print("done", flush=True)
