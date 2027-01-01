"""大盤概況和信用交易。"""
from ..repositories import market as repository


def _quote(index_id):
    """某指數最新收盤 + 當日漲跌/漲跌幅。"""
    idx = repository.last_two_closes(index_id)
    if not idx:
        return None
    c0 = float(idx[0]["close"])
    c1 = float(idx[1]["close"]) if len(idx) > 1 else None
    return {"date": idx[0]["trade_date"].isoformat(), "close": c0,
            "change": (c0 - c1) if c1 else None,
            "pct": ((c0 / c1 - 1) * 100) if c1 else None}


def overview():
    # 「加權指數」= 發行量加權股價指數 = 本庫 index_id 'TWSE'（一般看的那個）。
    # 'TAIEX' 在本庫是「報酬指數(含息)」，數字約 2 倍且更新較不穩，不用於此卡。
    taiex = _quote("TWSE")
    tpex = _quote("TPEx")            # 櫃買指數
    br = repository.breadth()
    b = br[0] if br else {}

    # 大盤融資餘額（全市場加總，單位：張）＋較前一日增減。以 margin_trading 自己的最新兩日計算
    # （融資公布日可能與股價日不同步，故不綁 price 的 as_of）。
    mr = repository.last_two_margin_totals()
    margin = None
    if mr:
        cur = float(mr[0]["lots"] or 0)
        prev = float(mr[1]["lots"]) if len(mr) > 1 and mr[1]["lots"] is not None else None
        margin = {
            "date": mr[0]["trade_date"].isoformat(),
            "balance": cur,                                   # 融資餘額（張）
            "change": (cur - prev) if prev is not None else None,
            "pct": ((cur / prev - 1) * 100) if prev else None,
        }

    return {
        "taiex": taiex,
        "tpex": tpex,
        "breadth": {"up": b.get("up"), "down": b.get("down"), "flat": b.get("flat")},
        "total_amount": b.get("total_amount"),
        "margin": margin,
        "as_of": b["as_of"].isoformat() if b.get("as_of") else None,
    }


def margin(days, market):
    n = max(1, min(int(days), 120))
    rows = (repository.margin(market, n + 1) if market in ("TWSE", "TPEx")
            else repository.margin_total(n + 1))        # 合計：兩市場加總
    out = []
    for i in range(len(rows) - 1):          # 每列較前一日增減；最舊一列僅當基準、不輸出
        c, p = rows[i], rows[i + 1]
        amt = float(c["margin_amt_k"]) / 1e5 if c["margin_amt_k"] is not None else None
        pamt = float(p["margin_amt_k"]) / 1e5 if p["margin_amt_k"] is not None else None
        sl = int(c["short_lots"]) if c["short_lots"] is not None else None
        psl = int(p["short_lots"]) if p["short_lots"] is not None else None
        out.append({
            "date": c["trade_date"].isoformat(),
            "margin_yi": round(amt, 2) if amt is not None else None,
            "margin_chg_yi": round(amt - pamt, 2) if (amt is not None and pamt is not None) else None,
            "margin_lots": int(c["margin_lots"]) if c["margin_lots"] is not None else None,
            "short_lots": sl,
            "short_chg": (sl - psl) if (sl is not None and psl is not None) else None,
            "maint_ratio": float(c["maint_ratio"]) if c["maint_ratio"] is not None else None,
        })
    return out
