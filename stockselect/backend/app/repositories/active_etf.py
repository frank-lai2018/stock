"""主動式 ETF 的持股、每日進出、投信規模占比，以及訊號和持股籃的回測結果。"""
from .. import db

_LATEST = "(SELECT etf_id, max(as_of) AS as_of FROM etf_snapshot GROUP BY etf_id)"
_MAJOR = "(SELECT issuer FROM etf_issuer_share WHERE major)"      # 計入家數的投信（規模占比 ≥ 1%）
# 真部位（非佔位股）：跟 build_etf_flow.is_dust 相反——權重 ≥ 0.05%，或權重 ≥ 0.01% 且不只 1 張
_REAL = "(h.weight >= 0.05 OR (h.weight >= 0.01 AND h.shares > 1000))"


def flow_dates(n, until=None):
    """etf_flow 最新的 n 個持股日（新到舊），可指定截止日。"""
    return [r["trade_date"] for r in db.query(
        "SELECT DISTINCT trade_date FROM etf_flow WHERE %(u)s::date IS NULL OR trade_date <= %(u)s "
        "ORDER BY trade_date DESC LIMIT %(n)s", {"u": until, "n": n})]


def issuer_shares():
    return db.query("SELECT issuer, share, major FROM etf_issuer_share")


def funds():
    """每檔 ETF 的最新持股日、規模和當天進出。"""
    return db.query(
        "SELECT e.etf_id, e.issuer, e.name, e.adapter, s.as_of, s.prev_as_of, s.units, s.nav_total, s.nav_unit, "
        "       s.stock_weight, s.futures_weight, s.n_stocks, s.flow_k, s.flow_k_units, a.aum, "
        "       f.n_new, f.n_exit, f.n_add, f.n_cut, f.buy_amt, f.sell_amt, f.net_amt "
        "FROM etf_fund e "
        "LEFT JOIN LATERAL (SELECT * FROM etf_snapshot x WHERE x.etf_id = e.etf_id ORDER BY as_of DESC LIMIT 1) s ON TRUE "
        "LEFT JOIN LATERAL (SELECT aum FROM etf_daily d WHERE d.stock_id = e.etf_id "
        "                   ORDER BY trade_date DESC LIMIT 1) a ON TRUE "
        "LEFT JOIN LATERAL (SELECT count(*) FILTER (WHERE action = 'new') AS n_new, "
        "                          count(*) FILTER (WHERE action = 'exit') AS n_exit, "
        "                          count(*) FILTER (WHERE action = 'add') AS n_add, "
        "                          count(*) FILTER (WHERE action = 'cut') AS n_cut, "
        "                          sum(amount) FILTER (WHERE amount > 0) AS buy_amt, "
        "                          sum(amount) FILTER (WHERE amount < 0) AS sell_amt, "
        "                          sum(amount) AS net_amt "
        "                   FROM etf_flow f WHERE f.etf_id = e.etf_id AND f.trade_date = s.as_of) f ON TRUE "
        "WHERE e.is_active ORDER BY a.aum DESC NULLS LAST")


def tracked_funds():
    return db.query("SELECT etf_id, issuer FROM etf_fund WHERE adapter IS NOT NULL")


def consensus(days, actions, buy, sell):
    """期間內出現過 actions 的股票：各投信買賣家數、金額、占成交額比例和逐筆明細。"""
    return db.query(
        f"WITH f AS (SELECT f.*, e.issuer, e.issuer IN {_MAJOR} AS major FROM etf_flow f JOIN etf_fund e USING (etf_id) "
        "           WHERE f.trade_date = ANY(%(ds)s) AND f.action <> 'corp'), "
        "pick AS (SELECT stock_id FROM f WHERE action = ANY(%(acts)s) GROUP BY stock_id), "
        f"held AS (SELECT h.code AS stock_id, sum(h.shares) FILTER (WHERE {_REAL}) AS held_shares, "
        f"                count(*) FILTER (WHERE {_REAL}) AS n_hold "
        f"         FROM etf_holding h JOIN {_LATEST} m USING (etf_id, as_of) "
        "         WHERE h.kind = 'stock' AND h.code IN (SELECT stock_id FROM pick) GROUP BY h.code), "
        "sh AS (SELECT p.stock_id, x.shares_issued FROM pick p "          # 每檔只取最新一筆（走 PK 索引，免掃歷史）
        "       LEFT JOIN LATERAL (SELECT shares_issued FROM shareholding s WHERE s.stock_id = p.stock_id "
        "                          ORDER BY trade_date DESC LIMIT 1) x ON TRUE), "
        "px AS (SELECT stock_id, sum(amount) AS turnover FROM price_daily "
        "       WHERE trade_date = ANY(%(ds)s) AND stock_id IN (SELECT stock_id FROM pick) GROUP BY stock_id) "
        "SELECT f.stock_id, s.name, s.industry, "
        "       count(DISTINCT f.issuer) FILTER (WHERE f.action = ANY(%(buy)s) AND f.major) AS n_buy, "
        "       count(DISTINCT f.issuer) FILTER (WHERE f.action = ANY(%(sell)s) AND f.major) AS n_sell, "
        "       count(DISTINCT f.issuer) FILTER (WHERE f.action = ANY(%(buy)s) AND NOT f.major) AS n_buy_minor, "
        "       count(DISTINCT f.issuer) FILTER (WHERE f.action = ANY(%(sell)s) AND NOT f.major) AS n_sell_minor, "
        "       count(DISTINCT f.etf_id) FILTER (WHERE f.action = ANY(%(acts)s)) AS n_etf, "
        "       sum(f.active_amount) AS active_amount, sum(f.amount) AS amount, "
        "       sum(f.amount) / NULLIF(max(px.turnover), 0) AS impact, "
        "       max(held.held_shares) AS held_shares, max(held.n_hold) AS n_hold, "
        "       max(held.held_shares) / NULLIF(max(sh.shares_issued), 0) AS held_pct, "
        "       max(v.close) AS close, "
        "       json_agg(json_build_object('etf_id', f.etf_id, 'issuer', f.issuer, 'major', f.major, "
        "                'date', f.trade_date, 'action', f.action, 'd_shares', f.d_shares, "
        "                'active_shares', f.active_shares, 'active_amount', f.active_amount) "
        "                ORDER BY f.trade_date DESC, abs(f.active_amount) DESC NULLS LAST) AS detail "
        "FROM f JOIN pick USING (stock_id) LEFT JOIN stock s USING (stock_id) "
        "LEFT JOIN held USING (stock_id) LEFT JOIN sh USING (stock_id) LEFT JOIN px USING (stock_id) "
        "LEFT JOIN mv_stock_snapshot v USING (stock_id) "
        "GROUP BY f.stock_id, s.name, s.industry",
        {"ds": days, "acts": list(actions), "buy": list(buy), "sell": list(sell)})


# ---- 每單位持股的變化 ----
_WINDOWS = "unnest(%(ids)s::text[], %(t0)s::date[], %(t1)s::date[]) AS w(etf_id, t0, t1)"     # 每檔 ETF 各自的期初和期末


def unit_history(etf_ids, until):
    return db.query("SELECT etf_id, as_of, units FROM etf_snapshot WHERE etf_id = ANY(%(ids)s) "
                    "AND (%(u)s::date IS NULL OR as_of <= %(u)s) ORDER BY etf_id, as_of",
                    {"ids": etf_ids, "u": until})


def window_holdings(etf_ids, starts, ends):
    """期初和期末的持股，is_end 表示期末。"""
    return db.query(f"SELECT h.etf_id, h.as_of = w.t1 AS is_end, h.code, h.shares, h.weight FROM etf_holding h "
                    f"JOIN {_WINDOWS} ON w.etf_id = h.etf_id AND h.as_of IN (w.t0, w.t1) WHERE h.kind = 'stock'",
                    {"ids": etf_ids, "t0": starts, "t1": ends})


def window_flows(etf_ids, starts, ends):
    return db.query(f"SELECT f.etf_id, f.stock_id, sum(f.d_shares) AS d FROM etf_flow f "
                    f"JOIN {_WINDOWS} ON w.etf_id = f.etf_id AND f.trade_date > w.t0 AND f.trade_date <= w.t1 "
                    "GROUP BY f.etf_id, f.stock_id", {"ids": etf_ids, "t0": starts, "t1": ends})


def closes(stock_ids, days):
    return db.query(
        "SELECT stock_id, trade_date, close FROM price_daily WHERE stock_id = ANY(%(c)s) AND trade_date = ANY(%(d)s) "
        "AND close > 0", {"c": stock_ids, "d": days})


# ---- 單檔 ETF ----
def fund(etf_id):
    return db.query("SELECT e.etf_id, e.issuer, e.name, e.adapter, s.list_date FROM etf_fund e "
                    "LEFT JOIN stock s ON s.stock_id = e.etf_id WHERE e.etf_id = %(id)s", {"id": etf_id})


def fund_snapshots(etf_id):
    return db.query("SELECT as_of, prev_as_of, units, nav_total, nav_unit, stock_weight, futures_weight, n_stocks, "
                    "       flow_k, flow_k_units FROM etf_snapshot WHERE etf_id = %(id)s ORDER BY as_of",
                    {"id": etf_id})


def fund_flows(etf_id, day):
    return db.query(
        "SELECT f.stock_id, COALESCE(s.name, h.name, h0.name, f.stock_id) AS name, s.industry, f.prev_date, "
        "       f.shares_prev, f.shares, f.d_shares, f.active_shares, f.close, f.amount, f.active_amount, "
        "       f.weight_prev, f.weight, f.action "
        "FROM etf_flow f LEFT JOIN stock s USING (stock_id) "
        "LEFT JOIN etf_holding h ON h.etf_id = f.etf_id AND h.as_of = f.trade_date AND h.kind = 'stock' "
        "     AND h.code = f.stock_id "
        "LEFT JOIN etf_holding h0 ON h0.etf_id = f.etf_id AND h0.as_of = f.prev_date AND h0.kind = 'stock' "
        "     AND h0.code = f.stock_id "
        "WHERE f.etf_id = %(id)s AND f.trade_date = %(d)s ORDER BY abs(f.active_amount) DESC NULLS LAST",
        {"id": etf_id, "d": day})


def fund_holdings(etf_id, day):
    """dust 表示佔位股。"""
    return db.query(
        "SELECT h.code AS stock_id, COALESCE(s.name, h.name) AS name, s.industry, h.shares, h.weight, "
        f"       (NOT {_REAL}) AS dust, f.action, f.d_shares, f.active_shares "
        "FROM etf_holding h LEFT JOIN stock s ON s.stock_id = h.code "
        "LEFT JOIN etf_flow f ON f.etf_id = h.etf_id AND f.trade_date = h.as_of AND f.stock_id = h.code "
        "WHERE h.etf_id = %(id)s AND h.as_of = %(d)s AND h.kind = 'stock' "
        "ORDER BY h.weight DESC NULLS LAST, h.shares DESC", {"id": etf_id, "d": day})


def fund_futures(etf_id, day):
    return db.query("SELECT code, name, shares AS contracts, weight FROM etf_holding "
                    "WHERE etf_id = %(id)s AND as_of = %(d)s AND kind = 'futures' ORDER BY code",
                    {"id": etf_id, "d": day})


# ---- 個股被哪些 ETF 持有 ----
def stock_holders(stock_id):
    """每檔 ETF 最新的持股和最近一次主動進出；沒有持有的也會列出。"""
    return db.query(
        "SELECT e.etf_id, e.issuer, e.name, m.as_of, h.shares, h.weight, "
        "       (SELECT json_build_object('date', f.trade_date, 'action', f.action, 'd_shares', f.d_shares, "
        "               'active_shares', f.active_shares, 'active_amount', f.active_amount) "
        "        FROM etf_flow f WHERE f.etf_id = e.etf_id AND f.stock_id = %(sid)s "
        "          AND f.action NOT IN ('flow', 'corp') ORDER BY f.trade_date DESC LIMIT 1) AS last_move "
        f"FROM etf_fund e JOIN {_LATEST} m USING (etf_id) "
        "LEFT JOIN etf_holding h ON h.etf_id = e.etf_id AND h.as_of = m.as_of AND h.kind = 'stock' AND h.code = %(sid)s "
        "WHERE e.adapter IS NOT NULL ORDER BY h.weight DESC NULLS LAST", {"sid": stock_id})


def shares_issued(stock_id):
    return db.query("SELECT shares_issued FROM shareholding WHERE stock_id = %(sid)s AND shares_issued > 0 "
                    "ORDER BY trade_date DESC LIMIT 1", {"sid": stock_id})


def snapshot_days(n):
    """最新的 n 個持股日（新到舊）。"""
    return [r["as_of"] for r in db.query("SELECT DISTINCT as_of FROM etf_snapshot ORDER BY as_of DESC LIMIT %(n)s",
                                         {"n": n})]


def holding_history(stock_id, since, etf_ids):
    """每個持股日的股數；佔位股算 0。"""
    return db.query(f"SELECT etf_id, as_of, CASE WHEN {_REAL} THEN shares ELSE 0 END AS shares "
                    "FROM etf_holding h WHERE code = %(sid)s AND kind = 'stock' AND as_of >= %(d0)s "
                    "AND etf_id = ANY(%(ids)s) ORDER BY as_of", {"sid": stock_id, "d0": since, "ids": etf_ids})


def stock_events(stock_id):
    return db.query(
        "SELECT f.etf_id, e.issuer, f.trade_date, f.action, f.d_shares, f.active_shares, f.active_amount, f.close "
        "FROM etf_flow f JOIN etf_fund e USING (etf_id) WHERE f.stock_id = %(sid)s AND f.action NOT IN ('flow', 'corp') "
        "ORDER BY f.trade_date DESC, f.etf_id LIMIT 60", {"sid": stock_id})


# ---- 對照投信買賣超 ----
def stock_vs_trust(stock_id, days):
    return db.query(
        "SELECT d.trade_date, COALESCE(f.etf_shares, 0) AS etf_shares, i.trust_net "
        "FROM unnest(%(ds)s::date[]) AS d(trade_date) "
        "LEFT JOIN (SELECT trade_date, sum(d_shares) AS etf_shares FROM etf_flow "
        "           WHERE stock_id = %(sid)s AND trade_date = ANY(%(ds)s) GROUP BY trade_date) f USING (trade_date) "
        "LEFT JOIN inst_trades i ON i.stock_id = %(sid)s AND i.trade_date = d.trade_date ORDER BY d.trade_date",
        {"sid": stock_id, "ds": days})


def top_trades(days, top):
    """每個持股日實際買賣金額最大的 top 檔，附當天投信買賣超。"""
    return db.query(
        "WITH e AS (SELECT trade_date, stock_id, sum(d_shares) AS etf_shares, sum(amount) AS etf_amount, "
        "                  count(DISTINCT etf_id) AS n_etf FROM etf_flow "
        "           WHERE trade_date = ANY(%(ds)s) AND amount IS NOT NULL GROUP BY 1, 2 HAVING sum(d_shares) <> 0), "
        "r AS (SELECT e.*, row_number() OVER (PARTITION BY trade_date ORDER BY abs(etf_amount) DESC) AS rk FROM e) "
        "SELECT r.trade_date, r.stock_id, s.name, r.etf_shares, r.etf_amount, r.n_etf, i.trust_net "
        "FROM r LEFT JOIN inst_trades i USING (stock_id, trade_date) LEFT JOIN stock s USING (stock_id) "
        "WHERE r.rk <= %(top)s ORDER BY r.trade_date, r.rk", {"ds": days, "top": top})


def trust_agreement(since):
    """各 ETF 自 since 起的主動買賣，和投信當天、前一天、後一天買賣超同方向的比例（依實際買賣金額加權）。"""
    return db.query(
        "WITH td AS (SELECT d AS trade_date, lag(d) OVER (ORDER BY d) AS prv, lead(d) OVER (ORDER BY d) AS nxt "
        "            FROM (SELECT DISTINCT trade_date AS d FROM inst_trades WHERE trade_date >= %(d0)s::date - 10) x), "
        "f AS (SELECT f.etf_id, f.stock_id, f.trade_date, sign(f.d_shares) AS sg, abs(f.amount) AS w FROM etf_flow f "
        "      WHERE f.trade_date >= %(d0)s AND f.action IN ('new', 'add', 'exit', 'cut') "
        "        AND f.amount IS NOT NULL AND f.d_shares <> 0) "
        "SELECT f.etf_id, e.issuer, count(*) AS n, "
        "  sum(f.w) FILTER (WHERE f.sg = sign(i0.trust_net)) / NULLIF(sum(f.w) FILTER (WHERE i0.trust_net <> 0), 0) AS same, "
        "  sum(f.w) FILTER (WHERE f.sg = sign(ip.trust_net)) / NULLIF(sum(f.w) FILTER (WHERE ip.trust_net <> 0), 0) AS prev, "
        "  sum(f.w) FILTER (WHERE f.sg = sign(i1.trust_net)) / NULLIF(sum(f.w) FILTER (WHERE i1.trust_net <> 0), 0) AS next "
        "FROM f JOIN td USING (trade_date) JOIN etf_fund e USING (etf_id) "
        "LEFT JOIN inst_trades i0 ON i0.stock_id = f.stock_id AND i0.trade_date = f.trade_date "
        "LEFT JOIN inst_trades ip ON ip.stock_id = f.stock_id AND ip.trade_date = td.prv "
        "LEFT JOIN inst_trades i1 ON i1.stock_id = f.stock_id AND i1.trade_date = td.nxt "
        "GROUP BY f.etf_id, e.issuer ORDER BY f.etf_id", {"d0": since})


# ---- 回測結果；還沒跑過回測時資料表不存在，先查再讀 ----
def signal_backtests():
    """沒有回測過時是 None。"""
    if not db.query("SELECT to_regclass('public.etf_signal_backtest') AS t")[0]["t"]:
        return None
    return db.query("SELECT * FROM etf_signal_backtest")


def signal_events(signal, horizon, limit):
    return db.query(
        "SELECT e.stock_id, s.name, s.industry, e.trade_date, e.n_issuers, e.inflow, e.impact, e.gap_ex, "
        "       (e.rets ->> %(k)s)::numeric AS ret, (e.excess_mkt ->> %(k)s)::numeric AS excess_mkt, "
        "       (e.excess_basket ->> %(k)s)::numeric AS excess_basket "
        "FROM etf_signal_event e LEFT JOIN stock s USING (stock_id) "
        "WHERE e.signal = %(sig)s ORDER BY e.trade_date DESC, e.stock_id LIMIT %(n)s",
        {"k": str(horizon), "sig": signal, "n": limit})


def basket_summary():
    """沒有回測過時是 None。"""
    if not db.query("SELECT to_regclass('public.etf_basket_summary') AS t")[0]["t"]:
        return None
    return db.query("SELECT * FROM etf_basket_summary")


def basket_curves():
    return db.query("SELECT strategy, trade_date, nav FROM etf_basket_curve ORDER BY strategy, trade_date")
