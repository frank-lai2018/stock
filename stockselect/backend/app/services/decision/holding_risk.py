"""依 FIFO 未平倉買批及最近保存的停損計算剩餘風險。"""
from ... import db
from ...strategies import execution
from . import strategy_lab


def attach(items, positions, estimate_pct, user_id=None, include_legacy_journals=False):
    metadata = {}
    records = (
        strategy_lab.journals(None)
        if user_id is None
        else strategy_lab.journals(None, user_id=user_id, include_legacy=include_legacy_journals)
    )
    for record in records:
        metadata.setdefault(record["trade_id"], record["payload"])

    lots = []
    factor_keys = set()
    for item in items:
        item["risk_lots"] = []
        for lot in positions[item["stock_id"]]["open_lots"]:
            journal = metadata.get(lot["buy_trade_id"], {})
            original = journal.get("trade", {})
            if (original.get("stock_id") != item["stock_id"] or original.get("trade_date") != lot["date"]
                    or execution.number(original.get("price")) != lot["price"]):
                journal = {}
            stop = execution.number(journal.get("planned_stop"))
            reference = journal.get("stop_date") or journal.get("signal_date")
            if stop and reference and item["price_date"] and reference < item["price_date"]:
                factor_keys.update((item["stock_id"], day) for day in (reference, item["price_date"]))
            lots.append((item, lot, journal, stop, reference))

    factors = {}
    if factor_keys:
        rows = db.query(
            "SELECT stock_id,trade_date,adj_close/NULLIF(close,0) AS factor FROM price_daily "
            "WHERE stock_id=ANY(%(ids)s) AND trade_date=ANY(%(dates)s::date[])",
            {"ids": sorted({sid for sid, _ in factor_keys}), "dates": sorted({day for _, day in factor_keys})})
        factors = {(row["stock_id"], str(row["trade_date"])): execution.number(row["factor"]) for row in rows}

    for item, lot, journal, stop, reference in lots:
        price = execution.number(item["close"])
        adjusted = None
        if price and stop and stop > 0 and reference and item["price_date"]:
            if reference == item["price_date"]:
                adjusted = stop
            elif reference < item["price_date"]:
                sid = item["stock_id"]
                before, current = factors.get((sid, reference)), factors.get((sid, item["price_date"]))
                if before and current and min(before, current) > 0:
                    adjusted = stop * before / current
        if adjusted is not None and price > adjusted:
            risk = (price - adjusted) * lot["shares"]
            status = "stop"
        else:
            risk = (price or lot["price"]) * lot["shares"] * estimate_pct
            status = "breached" if adjusted is not None else "estimated"
        item["risk_lots"].append({
            **lot, "strategy": journal.get("strategy"), "version": journal.get("version"),
            "stop_date": reference, "planned_stop": stop, "stop": adjusted,
            "risk_amount": round(risk, 2), "risk_status": status,
        })

    for item in items:
        item["risk_amount"] = round(sum(lot["risk_amount"] for lot in item["risk_lots"]), 2)
        item["risk_estimated"] = any(lot["risk_status"] != "stop" for lot in item["risk_lots"])
