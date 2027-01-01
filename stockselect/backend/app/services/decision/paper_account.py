"""重播已保存的前向訊號，更新整張模擬帳戶。"""
from datetime import datetime, timedelta
import hashlib


VERSION = "board-lot-v1"
LOT_SIZE = 1000
CAPITAL = 1_000_000


class PaperWaiting(ValueError):
    pass


def update(mode=None, gate=None):
    from ... import db
    from ...strategies import decision_center, portfolio_sim, strategy_policy
    from .. import pipeline_health
    from . import decision_snapshots, research_results, strategy_lab

    mode = mode or decision_center.DEFAULT_MODE
    gate = gate or decision_center.DEFAULT_GATE
    if not decision_snapshots.exists():
        raise PaperWaiting("尚無每日決策快照")
    if not strategy_policy.policy(mode, gate)["can_allocate"]:
        raise ValueError("此策略已停止新倉配置")
    fingerprint = research_results.fingerprint()
    capture_version = f"{fingerprint}/{strategy_policy.VERSION}/20000000"
    generation = db.query("SELECT (SELECT max(as_of_date) FROM mv_stock_snapshot) AS snapshot,"
                          "(SELECT max(trade_date) FROM price_daily) AS price")[0]
    latest = generation["price"]
    checked = pipeline_health.decision_health(
        {"as_of": latest, "data_health": {"healthy": bool(latest and generation["snapshot"] == latest)}})
    if not checked["data_health"]["healthy"]:
        raise ValueError(checked["data_health"]["reason"])
    captures = db.query(
        "SELECT observed_date,response FROM decision_capture WHERE account_kind='model' "
        "AND mode=%(mode)s AND gate=%(gate)s AND capture_version=%(version)s "
        "AND observed_date BETWEEN %(start)s AND %(latest)s "
        "AND response #>> '{account_context,forward_eligible}'='true' "
        "AND response #>> '{data_health,healthy}'='true' "
        "AND created_at>=(observed_date+time '13:30') AT TIME ZONE 'Asia/Taipei' "
        "AND created_at<(observed_date+1)::timestamp AT TIME ZONE 'Asia/Taipei' "
        "ORDER BY observed_date",
        {"mode": mode, "gate": gate, "version": capture_version,
         "start": strategy_policy.FORWARD_FROM, "latest": latest})
    if not captures:
        raise PaperWaiting("等待本版首個當日盤後訊號快照")

    by_date = {row["observed_date"]: row["response"]["items"] for row in captures}
    markets = {row["observed_date"]: row["response"].get("market") for row in captures}
    start = min(by_date)
    dates = [row["trade_date"] for row in db.query(
        "SELECT trade_date FROM market_index WHERE index_id='TWSE' "
        "AND trade_date BETWEEN %(start)s AND %(latest)s ORDER BY trade_date",
        {"start": start, "latest": latest})]
    if not dates or dates[0] != start or dates[-1] != latest or not by_date.keys() <= set(dates):
        raise ValueError("加權指數交易日尚未對齊行情，等待下次更新")
    ids = sorted({item["stock_id"] for items in by_date.values() for item in items} | {"0050"})
    bars = {sid: [] for sid in ids}
    for row in db.query(
        "SELECT stock_id,trade_date,adj_open AS open,adj_high AS high,adj_low AS low,adj_close AS close,"
        "open AS raw_open,high AS raw_high,low AS raw_low,close AS raw_close,volume,amount FROM price_daily "
        "WHERE stock_id=ANY(%(ids)s) AND trade_date BETWEEN %(since)s AND %(latest)s ORDER BY stock_id,trade_date",
        {"ids": ids, "since": start - timedelta(days=180), "latest": latest}):
        bars[row["stock_id"]].append(dict(row))
    result = portfolio_sim.run(dates, by_date, bars, markets, mode, gate, capital=CAPITAL, lot_size=LOT_SIZE)
    benchmark = [bar for bar in bars["0050"] if bar["trade_date"] > start]
    baseline = float(benchmark[0]["open"]) * 1.001 if len(dates) > 1 and benchmark and benchmark[0]["trade_date"] == dates[1] else None
    result.update(
        mode=mode, gate=gate, start=start, as_of=latest, initial_capital=CAPITAL,
        fingerprint=fingerprint, capture_version=capture_version, paper_version=VERSION,
        signal_days=len(by_date), missing_signal_days=len(dates) - len(by_date),
        benchmark=[{"date": bar["trade_date"], "equity": CAPITAL / 1.001425 * float(bar["close"]) / baseline}
                   for bar in benchmark] if baseline else [],
        limitations=["缺少盤後快照的交易日延續現金與持股，當日無新訊號。",
                     "持股市值按股利再投資的還原價格估算。",
                     "0050 使用次一交易日開盤，計入滑價與買進手續費。",
                     "規則版本更新後，從第一筆符合條件的盤後快照建立新帳戶。"])
    if research_results.fingerprint() != fingerprint:
        raise PaperWaiting("規則版本已更新，等待以新版重算")
    raw = strategy_lab.encode(result)
    with strategy_lab.connect(True) as conn:
        conn.execute("INSERT OR IGNORE INTO paper(created_at,digest,payload) VALUES(?,?,?)",
                     (datetime.now(strategy_lab.TAIPEI).isoformat(), hashlib.sha256(raw.encode()).hexdigest(), raw))
    return result


def main():
    import argparse
    import os

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dsn", default="")
    args = parser.parse_args()
    if args.dsn:
        os.environ["DATABASE_URL"] = args.dsn
    try:
        result = update()
    except PaperWaiting as exc:
        print(f"模擬帳戶待更新：{exc}")
    else:
        print(f"模擬帳戶已更新至 {result['as_of']}，前向訊號 {result['signal_days']} 日")


if __name__ == "__main__":
    main()
