"""每晚刷新快照後，保存今日決策候選並結算到期觀察。

v3 的 classic、momentum、trend_hold 分開記錄；動能類各 7 個進場條件合計 15 組。
快照附上進場條件（entry_conditions：等待確認的訊號、隔日盤中突破的觸發價、可執行型態突破的隔日開盤），和頁面看到的一樣。
模型基準為每日獨立100萬元、無既有持股；個人配置另讀交易帳持股，兩套結果分開保存。

可獨立執行：
  python capture_daily_decisions.py
  python capture_daily_decisions.py --dsn postgresql://...
"""
import argparse
import json
import os
import sys
from time import perf_counter
from datetime import date
from pathlib import Path


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(description="保存今日決策中心訊號，累積分數校準資料")
    ap.add_argument("--dsn", default="", help="PostgreSQL 連線字串；省略時讀 DATABASE_URL")
    ap.add_argument("--min-amt", type=int, default=20_000_000)
    ap.add_argument("--line-snapshot", type=Path, help="保存同次掃描的型態突破／60日通知快照，不推播")
    ap.add_argument("--lin-line-snapshot", type=Path, help="保存同次掃描的強哥圖卡研究版／60日通知快照，不推播")
    ap.add_argument("--date", default=date.today().isoformat(), help="通知預期的排程日期")
    ap.add_argument("--force", action="store_true", help="行情修訂後重新掃描與結算；原決策快照仍保留")
    args = ap.parse_args(argv)
    if args.dsn:
        os.environ["DATABASE_URL"] = args.dsn

    # 設好 DATABASE_URL 後才載入 app.config。
    from app import db
    from app.repositories import decision_records, decision_rules
    from app.services import pipeline_health
    from app.services.decision import daily_decision, decision_snapshots, entry_conditions, research_results
    from app.strategies import decision_center, lin_bojin, strategy_policy

    decision_rules.ensure_tables()
    decision_records.prepare()
    fingerprint = research_results.fingerprint()
    capture_version = fingerprint + "/" + strategy_policy.VERSION + "/" + str(args.min_amt)
    latest = db.query("SELECT max(as_of_date) AS d FROM mv_stock_snapshot")[0]["d"]
    price_date = db.query("SELECT max(trade_date) AS d FROM price_daily")[0]["d"]
    if not latest or latest != price_date:
        raise RuntimeError("選股快照尚未更新到最新行情，不沿用過期掃描")
    cached = [] if args.force else db.query(
        "SELECT scan FROM decision_scan_snapshot WHERE observed_date=%(d)s AND fingerprint=%(f)s AND min_amt=%(a)s",
        {"d": latest, "f": fingerprint, "a": args.min_amt})
    started = perf_counter()
    scan = cached[0]["scan"] if cached else daily_decision.scan_market(min_amt=args.min_amt, include_lin_bojin=True)
    scan = pipeline_health.decision_health(scan)
    if not scan.get("as_of") or scan.get("data_health", {}).get("healthy") is not True:
        raise RuntimeError(scan.get("data_health", {}).get("reason") or "行情或快照尚未就緒，不保存每日決策")
    if not cached:
        db.execute("INSERT INTO decision_scan_snapshot(observed_date,fingerprint,min_amt,scan) "
                   "VALUES(%(d)s,%(f)s,%(a)s,%(s)s::jsonb) ON CONFLICT(observed_date,fingerprint,min_amt) "
                   "DO UPDATE SET scan=EXCLUDED.scan,created_at=now()",
                   {"d": scan["as_of"], "f": fingerprint, "a": args.min_amt,
                    "s": json.dumps(scan, ensure_ascii=False, default=str)})
    print(f"決策掃描：{perf_counter()-started:.2f}秒（{'沿用同交易日快照' if cached else '重新計算'}）")
    started = perf_counter()
    settled = daily_decision.settle_pending(scan.get("as_of"), force=args.force)
    print(f"訊號結算：{perf_counter()-started:.2f}秒，完成{settled}筆；同交易日已處理者略過")
    holdings = daily_decision.current_holdings()
    market = daily_decision.market_regime(scan.get("as_of"))
    saved = {(r["mode"], r["gate"], r["account_kind"]): r["response"] for r in db.query(
        "SELECT mode,gate,account_kind,response FROM decision_capture WHERE observed_date=%(d)s AND capture_version=%(c)s",
        {"d": scan["as_of"], "c": capture_version})}
    parts = []
    for mode in decision_center.MODES:
        rows = daily_decision.calibration_rows(mode, as_of=scan["as_of"])
        # 動能模式每個篩選條件都記一次入選結果；訊號列只有第一次會新增，其餘只補 gate_selection。
        for gate in (decision_center.GATES if mode != "classic" else [decision_center.DEFAULT_GATE]):
            response = saved.get((mode, gate, "model"))
            recorded = 0
            if response is None:
                response = decision_center.build_decision_response(
                    scan, rows, strategy_policy.empty_holdings(), limit=500, mode=mode, market=market, gate=gate,
                    enforce_policy=True, **strategy_policy.model_settings())
                entry_conditions.attach(response)
                lin_bojin.attach(response, scan)
                decision_snapshots.attach_account(response, "model")
                eligible = response["account_context"]["forward_eligible"] and args.min_amt == 20_000_000
                recorded = daily_decision.record_candidates(
                    scan, response, mode, gate, calibration_fingerprint=fingerprint if eligible else None)
                decision_records.save(response, "model", capture_version)
            if (mode, gate, "personal") not in saved:
                personal = decision_center.build_decision_response(
                    scan, rows, holdings, limit=500, mode=mode, market=market, gate=gate, enforce_policy=True)
                entry_conditions.attach(personal)
                lin_bojin.attach(personal, scan)
                decision_snapshots.attach_account(personal, "personal")
                decision_records.save(personal, "personal", capture_version)
            name = f"{mode}/{gate}" if mode != "classic" else mode
            parts.append(f"{name}：入選 {response['summary']['selected']}、新增觀察 {recorded}")
    if args.line_snapshot or args.lin_line_snapshot:
        from app.services.decision import decision_digest
        for gate, path in (("breakout", args.line_snapshot), (lin_bojin.KEY, args.lin_line_snapshot)):
            if path:
                response = decision_digest.build_response(scan, holdings, market, gate=gate)
                decision_records.save(response, "notification", capture_version)
                snapshot = decision_digest.make_snapshot(response, args.date)
                path.write_text(json.dumps(snapshot, ensure_ascii=False, default=str), encoding="utf-8")
    above = market.get("above")
    regime = "資料不足" if above is None else ("站上" if above else "跌破") + f" {market['ma_days']} 日線"
    print(f"今日決策中心：資料日 {scan.get('as_of') or '—'}｜掃描 {scan['scanned']} 檔｜"
          f"候選 {len(scan['items'])}｜大盤{regime}｜{'｜'.join(parts)}｜結算 {settled}")


if __name__ == "__main__":
    main()
