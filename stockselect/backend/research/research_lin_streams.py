"""直播資料補登、同步與全市場橫向驗證，僅寫入本機研究資料。"""
import sys as _sys; from pathlib import Path as _Path; [_sys.path.insert(0, _p) for _p in (str(_Path(__file__).resolve().parents[1]), str(_Path(__file__).resolve().parent)) if _p not in _sys.path]
import argparse
import csv
from datetime import date, timedelta
import json
from pathlib import Path

from app import db
from app.services.lin import lin_streams as streams
from app.services.lin.lin_stream_replay import descending_break, weekly_retest


def scan(day):
    # 逐日查詢，資料庫端先過濾當日存在的股票及當時已知的財報。
    rows = db.query("""
        WITH latest AS (
          SELECT DISTINCT ON (stock_id) stock_id,eps
          FROM fundamentals_quarterly WHERE available_date<=%(d)s
          ORDER BY stock_id,period_date DESC
        )
        SELECT p.stock_id,s.name,p.trade_date,p.adj_open::float8 AS open,
               p.adj_high::float8 AS high,p.adj_low::float8 AS low,p.adj_close::float8 AS close,
               p.close::float8 AS raw_close,p.amount::float8 AS amount
        FROM latest l JOIN stock s USING(stock_id)
        JOIN LATERAL (
          SELECT * FROM price_daily p WHERE p.stock_id=l.stock_id
          AND trade_date BETWEEN %(lo)s AND %(d)s ORDER BY trade_date DESC LIMIT 320
        ) p ON true
        WHERE l.eps>0 AND s.security_type='stock' ORDER BY p.stock_id,p.trade_date
    """, {"d": day, "lo": day-timedelta(days=620)})
    from itertools import groupby
    count, w_count, trend_count = 0, 0, 0
    for stock, parts in groupby(rows, key=lambda r: r["stock_id"]):
        bars = list(parts)
        if len(bars) < 60 or bars[-1]["trade_date"] != day:
            continue
        if sum(r["amount"] or 0 for r in bars[-20:])/20 < 20_000_000:
            continue
        if any(not r[k] or r[k] <= 0 for r in bars for k in ("open","high","low","close","raw_close")):
            continue
        count += 1
        weekly, trend = weekly_retest(bars), descending_break(bars)
        w_count += weekly is not None
        trend_count += trend is not None
        if weekly or trend:
            yield [day, stock, bars[-1]["name"], weekly, trend]
    print(f"{day}　母體 {count}　週 W 回測 {w_count}　下降線突破 {trend_count}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("sync", help="同步頻道近期 RSS")
    commands.add_parser("import", help="補登歷史場次").add_argument("file", type=Path)
    cross = commands.add_parser("scan", help="按指定交易日輸出符合實驗型態的股票")
    cross.add_argument("days", nargs="+", type=date.fromisoformat)
    cross.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.action == "sync":
        print(streams.sync())
    elif args.action == "import":
        rows = json.loads(args.file.read_text(encoding="utf-8-sig"))
        print(streams.save([streams.Episode.model_validate(item) for item in rows]))
    else:
        rows = [r for d in sorted(set(args.days)) for r in scan(d)]
        with args.output.open("x", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["重播日", "股票代碼", "名稱", "週W回測頸線", "下降線突破位置"])
            writer.writerows(rows)


if __name__ == "__main__":
    main()
