"""Who holds the companies: foreign holdings, issued shares and net buying of investment trusts, day by day.
Everything goes to .local/lin_round68; the database is only read.

    python -X utf8 research_lin_round68_fetch.py database      # companies that still trade, needs DATABASE_URL
    python -X utf8 research_lin_round68_fetch.py zeros         # rows of the first stage whose ratio says 0 although shares are held, needs DATABASE_URL
    python -X utf8 research_lin_round68_fetch.py delisted      # the others, from the free FinMind API: one request per company, no login"""
import argparse
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

import pandas as pd

import research_lin_round57 as r57

CACHE = r57.CACHE.parent / "lin_round68"
URL, START, END, PAUSE = "https://api.finmindtrade.com/api/v4/data", "2011-01-01", "2026-12-18", 1.5


def missing(have):
    """Companies of the accounts that the database does not know."""
    return sorted({str(s) for who in ("electronics", "others") for key in r57.LABEL for s in r57.load(who, key).ids} - set(have))


def fetch(stock):
    path = CACHE / "holdings" / f"{stock}.json"
    if path.exists():
        return "had"
    q = urllib.parse.urlencode(dict(dataset="TaiwanStockShareholding", data_id=stock, start_date=START, end_date=END))
    with urllib.request.urlopen(f"{URL}?{q}", timeout=60) as r:
        d = json.load(r)
    assert d["status"] == 200, d
    path.write_text(json.dumps([[x["date"], x["ForeignInvestmentShares"], x["ForeignInvestmentSharesRatio"], x["NumberOfSharesIssued"]] for x in d["data"]]), encoding="utf-8")
    time.sleep(PAUSE)
    return len(d["data"])


def companies():
    return sorted({str(s) for who in ("electronics", "others") for key in r57.LABEL for s in r57.load(who, key).ids})


def database(step=300):
    """Long tables as arrays, some companies at a time, so that the server is not kept busy for long."""
    import psycopg2
    c = psycopg2.connect(os.environ["DATABASE_URL"])
    c.set_session(readonly=True)
    ids, held, trust = companies(), [], []
    for a in range(0, len(ids), step):
        some = (ids[a:a + step],)
        held.append(pd.read_sql("SELECT stock_id, trade_date, foreign_ratio::float8 AS ratio, shares_issued::float8 AS issued FROM shareholding WHERE stock_id = ANY(%s) AND trade_date >= '2011-01-01'", c, params=some))
        trust.append(pd.read_sql("SELECT stock_id, trade_date, trust_net::float8 AS net FROM inst_trades WHERE stock_id = ANY(%s) AND trade_date >= '2012-05-02'", c, params=some))
        print(a, len(held[-1]), len(trust[-1]), flush=True)
    for name, parts in (("held", held), ("trust", trust)):
        d = pd.concat(parts, ignore_index=True)
        d["trade_date"] = pd.to_datetime(d.trade_date)
        d.to_pickle(CACHE / f"{name}.pkl")
    have = set(pd.concat(held).stock_id)
    (CACHE / "known.txt").write_text(" ".join(sorted(have)), encoding="utf-8")


def zeros():
    """129 companies have rows before April 2020 that say 0% although foreign investors held shares: there the ratio is shares over issued shares, as everywhere else."""
    import psycopg2
    c = psycopg2.connect(os.environ["DATABASE_URL"])
    c.set_session(readonly=True)
    bad = pd.read_sql("SELECT stock_id, trade_date, round(100.0 * foreign_shares / shares_issued, 2)::float8 AS real FROM shareholding WHERE stock_id = ANY(%s) AND trade_date >= '2011-01-01' "
                      "AND shares_issued > 0 AND foreign_ratio = 0 AND 100.0 * foreign_shares / shares_issued > 0.02", c, params=(companies(),))
    bad["trade_date"] = pd.to_datetime(bad.trade_date)
    held = pd.read_pickle(CACHE / "held.pkl").merge(bad, on=["stock_id", "trade_date"], how="left")
    wrong = held.real.notna()
    held.loc[wrong, "ratio"] = held.real[wrong]
    held.drop(columns="real").to_pickle(CACHE / "held.pkl")
    bad.groupby("stock_id").agg(rows=("real", "size"), first=("trade_date", "min"), last=("trade_date", "max"), highest=("real", "max")).reset_index().sort_values("rows", ascending=False).to_csv(
        CACHE.parent.parent / "research" / "lin_round68" / "zeros.csv", index=False, encoding="utf-8-sig")
    print(int(wrong.sum()), "of", len(bad), "rows of", bad.stock_id.nunique(), "companies")


def delisted():
    todo = missing((CACHE / "known.txt").read_text(encoding="utf-8").split())
    print(len(todo), "companies", flush=True)
    for k, s in enumerate(todo):
        try:
            print(k, s, fetch(s), flush=True)
        except urllib.error.HTTPError as e:                                # 402: the free quota of the hour is used up
            print(k, s, "stopped", e.code, flush=True)
            break


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["database", "zeros", "delisted"])
    (CACHE / "holdings").mkdir(parents=True, exist_ok=True)
    dict(database=database, zeros=zeros, delisted=delisted)[p.parse_args().stage]()
