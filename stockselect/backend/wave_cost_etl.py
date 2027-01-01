r"""wave_cost_etl.py — 全市場算投信 FIFO、外資 FIFO、突破日錨定 VWAP，寫進 wave_cost_state。

完全使用 PostgreSQL 既有的 price_daily + inst_trades + corp_action（零外部請求、免費全市場）。
全市場採「依 trade_date 單次循序掃描」載入最近 520 日曆天（≈340 交易日），比逐檔隨機掃描快 10 倍，
全市場 ~2,300 檔約 15~30 秒完成，立即供選股器與決策中心使用。

用法（在 stockselect/backend 下，需可讀 .env 的 DATABASE_URL 或傳 --dsn）：
  python wave_cost_etl.py                      # 全市場
  python wave_cost_etl.py --codes 2330,2317    # 只跑指定幾檔
  python wave_cost_etl.py --limit 100          # 先試前 100 檔
  python wave_cost_etl.py --dry-run            # 只算不寫，印摘要
"""
import argparse
from datetime import date, datetime, timedelta
import os
import time

from app import db
from app.repositories import wave_cost as repository
from app.services import wave_cost as wc

MIN_BARS = 20
LOOKBACK_CALENDAR_DAYS = 520
COLS = [
    "stock_id", "as_of", "close", "adj_close",
    "trust_cost", "trust_adj_cost", "trust_lots", "trust_gap_pct", "trust_rising",
    "foreign_cost", "foreign_adj_cost", "foreign_lots", "foreign_gap_pct", "foreign_rising",
    "avwap", "avwap_adj", "avwap_anchor_date", "avwap_days", "avwap_gap_pct",
    "updated_at",
]


def load_all_market(start_d, end_d):
    """單次依日期區間載入全市場價量＋三大法人＋股數異動（使用原生 tuple cursor 減少開銷）。"""
    t0 = time.time()
    inst_map = {}
    grouped = {}
    ratios = {}
    with db._connection() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(
                    "SELECT stock_id, trade_date, trust_net, foreign_net, foreign_dealer_net "
                    "FROM inst_trades WHERE trade_date BETWEEN %s AND %s",
                    (start_d, end_d),
                )
                for sid, td, tn, fn, fdn in cur:
                    inst_map[(sid, td)] = (tn, fn, fdn)
                print(f"    載入三大法人 {len(inst_map):,} 列（{time.time()-t0:.1f}s）", flush=True)

                t1 = time.time()
                cur.execute(
                    "SELECT stock_id, trade_date, open, high, low, close, "
                    "       adj_open, adj_high, adj_low, adj_close, volume, amount "
                    "FROM price_daily "
                    "WHERE trade_date BETWEEN %s AND %s AND adj_close IS NOT NULL "
                    "ORDER BY stock_id, trade_date",
                    (start_d, end_d),
                )
                total_px = 0
                for row in cur:
                    sid, td = row[0], row[1]
                    tn, fn, fdn = inst_map.get((sid, td), (None, None, None))
                    grouped.setdefault(sid, []).append({
                        "trade_date": td,
                        "open": row[2], "high": row[3], "low": row[4], "close": row[5],
                        "adj_open": row[6], "adj_high": row[7], "adj_low": row[8], "adj_close": row[9],
                        "volume": row[10], "amount": row[11],
                        "trust_net": tn, "foreign_net": fn, "foreign_dealer_net": fdn,
                    })
                    total_px += 1
                print(f"    載入價量 {total_px:,} 列／{len(grouped):,} 檔（{time.time()-t1:.1f}s）", flush=True)

                cur.execute(
                    "SELECT stock_id, action_date, share_ratio FROM corp_action "
                    "WHERE action_date BETWEEN %s AND %s AND share_ratio IS NOT NULL "
                    "  AND share_ratio > 0 AND share_ratio <> 1",
                    (start_d, end_d),
                )
                for sid, ad, sr in cur:
                    d = ad.isoformat()
                    bucket = ratios.setdefault(sid, {})
                    bucket[d] = bucket.get(d, 1.0) * float(sr)
        finally:
            conn.rollback()
    return grouped, ratios


def upsert(rows):
    if not rows:
        return 0
    return db.execute_many(
        f"INSERT INTO wave_cost_state ({','.join(COLS)}) VALUES %s "
        "ON CONFLICT (stock_id) DO UPDATE SET "
        + ",".join(f"{c}=EXCLUDED.{c}" for c in COLS if c != "stock_id"),
        rows,
    )


def main():
    ap = argparse.ArgumentParser(description="全市場波段成本線（投信/外資 FIFO + 突破 VWAP）→ wave_cost_state")
    ap.add_argument("--dsn", default="", help="PostgreSQL 連線字串（省略則讀 .env / DATABASE_URL）")
    ap.add_argument("--codes", default="", help="只跑指定代碼（逗號分隔）")
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 檔")
    ap.add_argument("--max-stale", type=int, default=10,
                    help="最後一根日線落後市場最新交易日超過幾個日曆天就跳過（停牌/下市；預設 10）")
    ap.add_argument("--dry-run", action="store_true", help="只算不寫，印摘要")
    args = ap.parse_args()

    if args.dsn:
        from app import config
        config.DATABASE_URL = db.DATABASE_URL = os.environ["DATABASE_URL"] = args.dsn

    t_all = time.time()
    last_td = db.query("SELECT max(trade_date) AS d FROM price_daily")[0]["d"]
    start_d = last_td - timedelta(days=LOOKBACK_CALENDAR_DAYS)
    print(f"=== wave_cost_etl｜基準日 {last_td}（暖身起日 {start_d}）{'｜DRY-RUN' if args.dry_run else ''} ===", flush=True)

    if not args.dry_run:
        repository.ensure_table()

    if args.codes:
        target_codes = [c.strip() for c in args.codes.split(",") if c.strip()]
        grouped = wc.load_batch_bars(target_codes, start_date=start_d, end_date=last_td)
        ratios = wc._load_share_ratios(target_codes, start_date=start_d, end_date=last_td)
        codes = target_codes
    else:
        grouped, ratios = load_all_market(start_d, last_td)
        codes = sorted(grouped.keys())
        if args.limit:
            codes = codes[:args.limit]

    now = datetime.now()
    done = skipped = 0
    has_trust = has_foreign = has_avwap = 0
    rows = []

    for sid in codes:
        bars = grouped.get(sid, [])
        if len(bars) < MIN_BARS or (last_td - bars[-1]["trade_date"]).days > args.max_stale:
            skipped += 1
            continue
        summary = wc.summarize(wc.compute_series(bars, ratios.get(sid)))
        if not summary:
            skipped += 1
            continue
        done += 1
        has_trust += summary["trust_cost"] is not None
        has_foreign += summary["foreign_cost"] is not None
        has_avwap += summary["avwap"] is not None
        rows.append((
            sid, summary["as_of"], summary["close"], summary["adj_close"],
            summary["trust_cost"], summary["trust_adj_cost"], summary["trust_lots"],
            summary["trust_gap_pct"], summary["trust_rising"],
            summary["foreign_cost"], summary["foreign_adj_cost"], summary["foreign_lots"],
            summary["foreign_gap_pct"], summary["foreign_rising"],
            summary["avwap"], summary["avwap_adj"], summary["avwap_anchor_date"],
            summary["avwap_days"], summary["avwap_gap_pct"],
            now,
        ))

    written = 0 if args.dry_run else upsert(rows)
    if not args.dry_run and not args.codes and not args.limit:
        purged = db.execute(
            "DELETE FROM wave_cost_state WHERE as_of < %(d)s::date - %(s)s",
            {"d": last_td, "s": args.max_stale},
        )
        print(f"    清除過期列：{purged}", flush=True)

    print(
        f"=== 完成（{time.time()-t_all:.1f}s）｜算出 {done} 檔、跳過 {skipped} 檔"
        f"（投信成本 {has_trust}、外資成本 {has_foreign}、突破 VWAP {has_avwap}）｜寫入 {written} 列 ===",
        flush=True,
    )


if __name__ == "__main__":
    main()
