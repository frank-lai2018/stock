"""成長過濾：月營收、季營收與毛利率的連續成長次數。

裸 K 決策、突破決策與自選股的決策檢視共用；只用來篩選和顯示，不算進任何分數。
"""
from ..repositories import growth as repository
from ..strategies.price_action import growth_streak


def fundamental_trends(stock_ids):
    """回傳月營收、季營收與毛利率的連續成長次數（最新一期往回算）。"""
    if not stock_ids:
        return {}
    monthly = repository.monthly_revenue(stock_ids)
    quarterly = repository.quarters(stock_ids)
    months, quarters = {}, {}
    for row in monthly:
        months.setdefault(row["stock_id"], []).append(row)
    for row in quarterly:
        quarters.setdefault(row["stock_id"], []).append(row)
    out = {}
    for sid in stock_ids:
        mr, qr = months.get(sid, []), quarters.get(sid, [])
        out[sid] = {
            "revenue_month_streak": growth_streak([r["revenue"] for r in mr]),
            "revenue_quarter_streak": growth_streak([r["revenue"] for r in qr]),
            "gross_margin_quarter_streak": growth_streak([r["gross_margin"] for r in qr]),
            "revenue_month": mr[0]["revenue_month"].isoformat() if mr else None,
            "financial_quarter": qr[0]["period_date"].isoformat() if qr else None,
        }
    return out


def passes(trend, month_n=0, quarter_n=0, margin_n=0):
    """連增次數都達門檻（0＝不限）。"""
    trend = trend or {}
    return (trend.get("revenue_month_streak", 0) >= month_n
            and trend.get("revenue_quarter_streak", 0) >= quarter_n
            and trend.get("gross_margin_quarter_streak", 0) >= margin_n)
