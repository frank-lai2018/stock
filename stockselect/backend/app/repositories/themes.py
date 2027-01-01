"""族群的每日熱度、成分股和股票的族群標籤，主動 ETF 在族群的買賣，以及美台題材對照。"""
from .. import db

# L2 顯示名稱帶上所屬鏈：「半導體 > IC設計 > 光通訊IC」（theme.name 本身只存節點名）
_NAME = "CASE WHEN t.layer = 2 AND c.name IS NOT NULL THEN c.name || ' > ' || t.name ELSE t.name END"
_CHAIN = ("LEFT JOIN theme c ON t.layer = 2 AND c.parent_code IS NULL "
          "AND c.code = split_part(t.code, ':', 1) || ':' || split_part(t.code, ':', 2) AND c.code <> t.code")
# 有效成分：L2 取櫃買確認的；L3 取已確認＋起手名單（尚未複核）
_ACTIVE = ("st.valid_to IS NULL AND ((t.layer = 2 AND st.status = 'confirmed') "
           "OR (t.layer = 3 AND st.status IN ('confirmed', 'seed')))")


def dates(n):
    """theme_daily 最新的 n 個交易日（新到舊）。"""
    return [r["trade_date"] for r in db.query(
        "SELECT DISTINCT trade_date FROM theme_daily ORDER BY trade_date DESC LIMIT %(n)s", {"n": n})]


def ranking(day, previous, layer, limit):
    """當天的熱度排行，附和 previous 那天相比的名次變化。"""
    return db.query(
        f"SELECT t.code, {_NAME} AS name, t.layer, d.n_members, d.ret_1d, d.ret_5d, d.ret_20d, "
        "       d.breadth_ma20, d.high20_pct, d.vol_ratio, d.inst_ratio, d.heat_score, d.heat_rank, "
        "       p.heat_rank - d.heat_rank AS rank_chg, "
        "       (SELECT count(*) FROM stock_theme st WHERE st.theme_id = t.theme_id "
        "          AND st.valid_to IS NULL AND st.status = 'seed') AS n_seed "
        f"FROM theme_daily d JOIN theme t USING (theme_id) {_CHAIN} "
        "LEFT JOIN theme_daily p ON p.theme_id = d.theme_id AND p.trade_date = %(prev)s "
        "WHERE d.trade_date = %(as_of)s AND t.layer = %(layer)s "
        "ORDER BY d.heat_rank LIMIT %(limit)s",
        {"as_of": day, "prev": previous, "layer": layer, "limit": limit})


def hottest(day, layer, top):
    return db.query(
        f"SELECT t.theme_id, t.code, {_NAME} AS name FROM theme_daily d JOIN theme t USING (theme_id) {_CHAIN} "
        "WHERE d.trade_date = %(d)s AND t.layer = %(layer)s ORDER BY d.heat_rank LIMIT %(top)s",
        {"d": day, "layer": layer, "top": top})


def metric_values(metric, theme_ids, since):
    """metric 直接放進 SQL，呼叫前必須確認是允許的欄位。"""
    return db.query(
        f"SELECT theme_id, trade_date, {metric} AS v FROM theme_daily "
        "WHERE theme_id = ANY(%(ids)s) AND trade_date >= %(since)s",
        {"ids": theme_ids, "since": since})


def theme(code):
    return db.query(
        f"SELECT t.theme_id, t.code, {_NAME} AS name, t.layer, t.keywords, t.note "
        f"FROM theme t {_CHAIN} WHERE t.code = %(code)s AND t.is_active", {"code": code})


def daily(theme_id, day):
    return db.query(
        "SELECT n_members, ret_1d, ret_5d, ret_20d, breadth_ma20, high20_pct, vol_ratio, inst_ratio, "
        "       heat_score, heat_rank FROM theme_daily WHERE theme_id = %(id)s AND trade_date = %(d)s",
        {"id": theme_id, "d": day})


def members(code):
    """成分股（L2 節點含子節點成分）和行情，依 20 日報酬由高到低。"""
    return db.query(
        "WITH mem AS ( "
        "  SELECT DISTINCT ON (st.stock_id) st.stock_id, st.role, st.status, st.source, st.evidence "
        "  FROM stock_theme st JOIN theme t USING (theme_id) "
        f"  WHERE (t.code = %(code)s OR t.parent_code = %(code)s) AND t.is_active AND {_ACTIVE} "
        "  ORDER BY st.stock_id, (st.status = 'confirmed') DESC), "
        "px AS ( "
        "  SELECT stock_id, array_agg(adj_close ORDER BY trade_date DESC) AS c FROM price_daily "
        "  WHERE stock_id IN (SELECT stock_id FROM mem) "
        "    AND trade_date > (SELECT max(trade_date) - 45 FROM price_daily) GROUP BY stock_id) "
        "SELECT mem.*, s.name, s.industry, v.close, v.rs_rating, v.in_universe, v.inst_net_20d, v.amt20, "
        "       v.trend_template, (v.adj_close > v.ma20) AS above_ma20, (v.adj_close > v.ma60) AS above_ma60, "
        "       px.c[1] / NULLIF(px.c[2], 0) - 1 AS ret_1d, "
        "       px.c[1] / NULLIF(px.c[6], 0) - 1 AS ret_5d, "
        "       px.c[1] / NULLIF(px.c[21], 0) - 1 AS ret_20d "
        "FROM mem JOIN stock s USING (stock_id) "
        "LEFT JOIN mv_stock_snapshot v USING (stock_id) LEFT JOIN px USING (stock_id) "
        "ORDER BY ret_20d DESC NULLS LAST",
        {"code": code})


def of_stock(stock_id, day):
    """個股所屬族群（L3 在前），附 day 那天的熱度名次。"""
    return db.query(
        f"SELECT t.code, {_NAME} AS name, t.layer, st.role, st.status, d.heat_rank, d.heat_score "
        f"FROM stock_theme st JOIN theme t USING (theme_id) {_CHAIN} "
        "LEFT JOIN theme_daily d ON d.theme_id = t.theme_id AND d.trade_date = %(d)s "
        f"WHERE st.stock_id = %(sid)s AND t.is_active AND {_ACTIVE} "
        "ORDER BY t.layer DESC, d.heat_rank NULLS LAST",
        {"sid": stock_id, "d": day})


def options():
    """全部有效族群與成分數（L3 在前；L2 只列成分 ≥3 檔的節點）。"""
    return db.query(
        f"SELECT t.code, {_NAME} AS name, t.layer, count(DISTINCT st.stock_id) AS n "
        f"FROM theme t {_CHAIN} "
        "JOIN theme k ON (k.code = t.code OR k.parent_code = t.code) AND k.is_active "
        "JOIN stock_theme st ON st.theme_id = k.theme_id "
        "  AND st.valid_to IS NULL AND ((k.layer = 2 AND st.status = 'confirmed') "
        "   OR (k.layer = 3 AND st.status IN ('confirmed', 'seed'))) "
        "WHERE t.is_active AND NOT (t.layer = 2 AND t.parent_code IS NULL) "
        f"GROUP BY t.code, t.name, t.layer, c.name "
        "HAVING t.layer = 3 OR count(DISTINCT st.stock_id) >= 3 "
        "ORDER BY t.layer DESC, name")


# ---- 決策和選股結果的族群標籤 ----
def storage_ready():
    tables = db.query("SELECT to_regclass('public.theme') AS t, to_regclass('public.stock_theme') AS st")[0]
    return bool(tables["t"] and tables["st"])


def memberships_ready():
    return db.query("SELECT to_regclass('public.stock_theme') AS t")[0]["t"] is not None


def chosen(codes):
    """指定族群的代碼、層級和完整名稱；不存在或停用的不會列出。"""
    return db.query(
        "SELECT t.code, t.layer, CASE WHEN t.layer=2 AND c.name IS NOT NULL "
        "THEN c.name || ' > ' || t.name ELSE t.name END AS name "
        "FROM theme t LEFT JOIN theme c ON t.layer=2 AND c.parent_code IS NULL "
        "AND c.code=split_part(t.code, ':', 1) || ':' || split_part(t.code, ':', 2) AND c.code<>t.code "
        "WHERE t.is_active AND t.code=ANY(%(codes)s)", {"codes": codes})


def chosen_members(codes):
    """指定族群（含直接子節點）的有效成分股。"""
    return db.query(
        "SELECT DISTINCT chosen.code, st.stock_id FROM theme chosen "
        "JOIN theme member ON (member.code=chosen.code OR member.parent_code=chosen.code) AND member.is_active "
        "JOIN stock_theme st ON st.theme_id=member.theme_id "
        "WHERE chosen.is_active AND chosen.code=ANY(%(codes)s) AND st.valid_to IS NULL "
        "AND ((member.layer=2 AND st.status='confirmed') "
        "OR (member.layer=3 AND st.status IN ('confirmed', 'seed')))", {"codes": codes})


def names_of_stocks(stock_ids):
    """每檔股票所屬的有效族群名稱。"""
    return db.query(
        "SELECT DISTINCT st.stock_id,t.name FROM stock_theme st JOIN theme t USING(theme_id) "
        "WHERE st.stock_id=ANY(%(ids)s) AND st.valid_to IS NULL AND t.is_active "
        "AND ((t.layer=2 AND st.status='confirmed') OR (t.layer=3 AND st.status IN ('confirmed','seed'))) "
        "ORDER BY st.stock_id,t.name", {"ids": stock_ids})


def labels(stock_ids):
    """每檔股票的族群標籤，不含整條產業鏈的 L2 根節點；L3 在前。"""
    return db.query(
        "SELECT DISTINCT st.stock_id, t.code, t.name, t.layer FROM stock_theme st "
        "JOIN theme t USING (theme_id) "
        "WHERE st.stock_id=ANY(%(ids)s) AND st.valid_to IS NULL AND t.is_active "
        "AND ((t.layer=2 AND t.parent_code IS NOT NULL AND st.status='confirmed') "
        "OR (t.layer=3 AND st.status IN ('confirmed', 'seed'))) "
        "ORDER BY st.stock_id, t.layer DESC, t.code", {"ids": stock_ids})


def labels_with_parent(stock_ids):
    """同 labels，另外附上上一層的代碼 parent_code。"""
    return db.query(
        "SELECT DISTINCT st.stock_id, t.code, t.parent_code, t.name, t.layer "
        "FROM stock_theme st JOIN theme t USING (theme_id) "
        "WHERE st.stock_id = ANY(%(ids)s) AND st.valid_to IS NULL AND t.is_active "
        "AND ((t.layer = 2 AND t.parent_code IS NOT NULL AND st.status = 'confirmed') "
        "OR (t.layer = 3 AND st.status IN ('confirmed', 'seed'))) "
        "ORDER BY st.stock_id, t.layer DESC, t.code",
        {"ids": stock_ids},
    )


# ---- 主動 ETF 的買賣 ----
def etf_flow_dates(n):
    """etf_flow 最新的 n 個持股日；主動 ETF 的資料表還沒建立時是空的，族群頁照常顯示。"""
    if not db.query("SELECT to_regclass('public.etf_flow') AS t")[0]["t"]:
        return []
    return [r["trade_date"] for r in db.query(
        "SELECT DISTINCT trade_date FROM etf_flow ORDER BY trade_date DESC LIMIT %(n)s", {"n": n})]


def etf_net_by_theme(codes, days):
    """成分股（同 members：含子節點）的實際買賣金額 amount 和主動調整金額 active_amount 加總。"""
    return db.query(
        "WITH ff AS (SELECT stock_id, sum(amount) AS amt, sum(active_amount) AS act FROM etf_flow "
        "            WHERE trade_date = ANY(%(ds)s) AND action <> 'corp' GROUP BY stock_id), "
        "mem AS (SELECT DISTINCT t.code, st.stock_id FROM theme t "
        "        JOIN theme k ON (k.code = t.code OR k.parent_code = t.code) AND k.is_active "
        "        JOIN stock_theme st ON st.theme_id = k.theme_id AND st.valid_to IS NULL "
        "             AND ((k.layer = 2 AND st.status = 'confirmed') OR (k.layer = 3 AND st.status IN ('confirmed', 'seed'))) "
        "        WHERE t.code = ANY(%(codes)s)), "
        "tv AS (SELECT stock_id, sum(amount) AS turnover FROM price_daily "
        "       WHERE trade_date = ANY(%(ds)s) AND stock_id IN (SELECT stock_id FROM mem) GROUP BY stock_id) "
        "SELECT mem.code, sum(ff.amt) AS aetf_net, sum(ff.act) AS aetf_active, "
        "       count(*) FILTER (WHERE ff.amt > 0) AS aetf_n_buy, count(*) FILTER (WHERE ff.amt < 0) AS aetf_n_sell, "
        "       sum(ff.amt) / NULLIF(sum(tv.turnover), 0) AS aetf_ratio "
        "FROM mem LEFT JOIN ff USING (stock_id) LEFT JOIN tv USING (stock_id) GROUP BY mem.code",
        {"ds": days, "codes": codes})


def etf_net_by_stock(stock_ids, days):
    return db.query(
        "SELECT stock_id, sum(amount) AS aetf_net, sum(active_amount) AS aetf_active FROM etf_flow "
        "WHERE trade_date = ANY(%(ds)s) AND action <> 'corp' AND stock_id = ANY(%(ids)s) GROUP BY stock_id",
        {"ds": days, "ids": stock_ids})


# ---- 美台題材對照 ----
def us_date():
    """美股題材的最新交易日；資料表還沒建立時是 None。"""
    if not db.query("SELECT to_regclass('public.us_theme_daily') AS t")[0]["t"]:
        return None
    return db.query("SELECT max(trade_date) AS d FROM us_theme_daily")[0]["d"]


def first_date_after(day):
    """day 之後的第一個台股交易日；還沒有資料時是 None。"""
    return db.query("SELECT min(trade_date) AS d FROM theme_daily WHERE trade_date > %(u)s",
                    {"u": day})[0]["d"]


def us_compare(tw_date, react_date, us_day):
    """每個市場題材在台股最新一天、台股反應日和美股最新一天的表現，以及跟隨度。"""
    return db.query(
        "SELECT t.theme_id, t.code, t.name, "
        "       tw.heat_rank AS tw_rank, tw.ret_1d AS tw_ret_1d, tw.ret_5d AS tw_ret_5d, tw.ret_20d AS tw_ret_20d, "
        "       r.ret_1d AS react_ret, u.heat_rank AS us_rank, u.n_members AS us_members, u.ret_1d AS us_ret_1d, "
        "       u.ret_5d AS us_ret_5d, u.ret_20d AS us_ret_20d, u.ex_5d AS us_ex_5d, u.ex_20d AS us_ex_20d, "
        "       f.label, f.corr_ex, f.t_partial_sox, f.up_next, f.down_next, f.up_win "
        "FROM theme t "
        "LEFT JOIN theme_daily tw ON tw.theme_id = t.theme_id AND tw.trade_date = %(tw)s "
        "LEFT JOIN theme_daily r ON r.theme_id = t.theme_id AND r.trade_date = %(react)s "
        "LEFT JOIN us_theme_daily u ON u.theme_id = t.theme_id AND u.trade_date = %(us)s "
        "LEFT JOIN us_theme_follow f ON f.theme_id = t.theme_id "
        "WHERE t.layer = 3 AND t.is_active ORDER BY t.code",
        {"tw": tw_date, "react": react_date, "us": us_day})


def us_members():
    return db.query("SELECT theme_id, symbol, name FROM us_theme_member ORDER BY theme_id, symbol")


def us_closes(symbols, day):
    """每個代號截至 day 的還原價（新到舊），last 是最新一筆的日期。"""
    return db.query(
        "SELECT symbol, max(trade_date) AS last, array_agg(adj_close ORDER BY trade_date DESC) AS c "
        "FROM us_price_daily WHERE symbol = ANY(%(s)s) AND trade_date <= %(d)s AND trade_date > %(d)s::date - 45 "
        "GROUP BY symbol", {"s": symbols, "d": day})


def twse_closes(day):
    """加權指數截至 day 的最近兩天收盤（新到舊）。"""
    return db.query("SELECT trade_date, close FROM market_index WHERE index_id = 'TWSE' AND trade_date <= %(d)s "
                    "ORDER BY trade_date DESC LIMIT 2", {"d": day})


def follow_period():
    return db.query("SELECT min(period_from) AS period_from, max(period_to) AS period_to, max(n_days) AS n_days, "
                    "max(computed_at) AS computed_at FROM us_theme_follow")[0]
