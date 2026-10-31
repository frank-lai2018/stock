SET client_encoding = 'UTF8';   -- 本檔為 UTF-8；Windows psql 預設 BIG5 會讀壞中文，故先宣告

-- mv_stock_snapshot — 選股特徵快照（每檔一列、最新交易日）
-- 動能/基本面/估值/籌碼 + Minervini 趨勢範本 + VCP 收縮 + 主力承接/出貨(VPA)
-- point-in-time：報酬/均線一律用 adj_close（還原價）、交易日位移（row_number）。
--
-- 建立/重建：psql -U frank -d twstock -f stockselect/sql/mv_stock_snapshot.sql
-- 每晚刷新：REFRESH MATERIALIZED VIEW CONCURRENTLY mv_stock_snapshot;

DROP MATERIALIZED VIEW IF EXISTS mv_stock_snapshot;

CREATE MATERIALIZED VIEW mv_stock_snapshot AS
SELECT v.*,
    -- VCP 波動收縮買點（《超級績效》）：趨勢範本 + 波動收縮 + 量縮 + 貼近平台高點
    (v.trend_template
     AND v.tight_recent <= 0.10
     AND v.tight_recent < v.tight_prior * 0.85
     AND v.vol_dry < 0.80
     AND v.near_pivot >= 0.90
    ) AS vcp,
    -- 主力承接（VPA 偏多）：近20日承接訊號淨多 + 大戶或法人進場
    (v.in_universe
     AND v.vpa_accum_20d > v.vpa_distrib_20d
     AND v.vpa_accum_20d >= 2
     AND (coalesce(v.big1000_chg, 0) > 0 OR coalesce(v.inst_net_20d, 0) > 0)
    ) AS mf_accumulate,
    -- Renko 剛翻多（《Beyond Candlesticks》磚形圖）：方向為多且翻轉在近 10 個交易日內
    -- 特徵而非訊號——單獨用勝率約 50%，請搭既有因子並用 backtest_patterns 驗證後再採用
    (v.renko_dir = 1 AND v.renko_flip_days IS NOT NULL AND v.renko_flip_days <= 10) AS renko_fresh_bull,
    -- 主力出貨（VPA 偏空・警示）：近20日出貨訊號淨多 + 大戶或法人退場 + 高檔
    (v.in_universe
     AND v.vpa_distrib_20d > v.vpa_accum_20d
     AND v.vpa_distrib_20d >= 2
     AND (coalesce(v.big1000_chg, 0) < 0 OR coalesce(v.inst_net_20d, 0) < 0)
     AND v.near_pivot >= 0.85
    ) AS mf_distribute
FROM (
    SELECT u.*,
        -- Minervini 趨勢範本 8 條（RS 第8條用 rs_rating>=70）
        (u.adj_close > u.ma150 AND u.adj_close > u.ma200     -- 1 站上 150/200MA
         AND u.ma150 > u.ma200                               -- 2 150MA > 200MA
         AND u.ma200_up                                      -- 3 200MA 翻揚(近一月)
         AND u.ma50 > u.ma150 AND u.ma50 > u.ma200           -- 4 50MA > 150/200MA
         AND u.adj_close > u.ma50                            -- 5 站上 50MA
         AND u.adj_close >= u.low_52w * 1.30                 -- 6 高於 52 週低 ≥30%
         AND u.adj_close >= u.high_52w * 0.75                -- 7 距 52 週高 <25%
         AND u.rs_rating >= 70                               -- 8 RS 評等 ≥70
        ) AS trend_template,
        -- 盈餘「年增率」逐季擴大（Minervini 原味的盈餘加速；比季增版嚴格，不受淡旺季干擾）
        (u.eps_yoy IS NOT NULL AND u.eps_yoy_prev IS NOT NULL
         AND u.eps_yoy > u.eps_yoy_prev AND u.eps_yoy > 0)   AS eps_yoy_accel
    FROM (
        SELECT t.*,
               -- RS 評等依證券類別分池排名（股票 vs 股票、ETF vs ETF），避免 ETF 汙染個股 RS
               round(percent_rank() OVER (PARTITION BY t.security_type ORDER BY t.rs_raw NULLS FIRST) * 100)::int AS rs_rating
        FROM (
            WITH d AS (SELECT max(trade_date) AS td FROM price_daily),
            ranked AS (
                SELECT p.stock_id, p.trade_date, p.close, p.adj_close, p.adj_high, p.adj_low,
                       p.amount, p.volume,
                       row_number() OVER (PARTITION BY p.stock_id ORDER BY p.trade_date DESC) AS rn
                FROM price_daily p CROSS JOIN d
                WHERE p.trade_date > d.td - 400
            ),
            px AS (
                SELECT stock_id,
                    max(trade_date) AS last_price_date,
                    max(close)     FILTER (WHERE rn = 1)   AS close,
                    max(adj_close) FILTER (WHERE rn = 1)   AS c0,
                    max(adj_close) FILTER (WHERE rn = 21)  AS c1m,
                    max(adj_close) FILTER (WHERE rn = 63)  AS c3m,
                    max(adj_close) FILTER (WHERE rn = 126) AS c6m,
                    max(adj_close) FILTER (WHERE rn = 252) AS c12m,
                    avg(adj_close) FILTER (WHERE rn <= 20)  AS ma20,
                    avg(adj_close) FILTER (WHERE rn <= 50)  AS ma50,
                    avg(adj_close) FILTER (WHERE rn <= 60)  AS ma60,
                    avg(adj_close) FILTER (WHERE rn <= 120) AS ma120,
                    avg(adj_close) FILTER (WHERE rn <= 150) AS ma150,
                    avg(adj_close) FILTER (WHERE rn <= 200) AS ma200,
                    avg(adj_close) FILTER (WHERE rn BETWEEN 22 AND 221) AS ma200_1m,  -- 一個月前的200MA(近似)
                    max(adj_close) FILTER (WHERE rn <= 252) AS high_52w,
                    min(adj_close) FILTER (WHERE rn <= 252) AS low_52w,
                    avg(amount)    FILTER (WHERE rn <= 20)  AS amt20,
                    -- VCP 用：近期/前期振幅、量能、平台高點
                    max(adj_close) FILTER (WHERE rn <= 15)              AS hi15,
                    min(adj_close) FILTER (WHERE rn <= 15)              AS lo15,
                    max(adj_close) FILTER (WHERE rn BETWEEN 16 AND 40)  AS hi_prior,
                    min(adj_close) FILTER (WHERE rn BETWEEN 16 AND 40)  AS lo_prior,
                    max(adj_close) FILTER (WHERE rn <= 60)              AS hi60,
                    avg(volume)    FILTER (WHERE rn <= 10)              AS vol10,
                    avg(volume)    FILTER (WHERE rn BETWEEN 11 AND 50)  AS vol_prior,
                    count(*)                                AS trading_days
                FROM ranked GROUP BY stock_id
            ),
            -- VPA 每根訊號（門檻同 vpa.py）：以「前20根」均量/均振幅為基準
            vpabars AS (
                SELECT stock_id, rn,
                    adj_close AS c, adj_high AS hi, adj_low AS lo, volume AS vol,
                    avg(volume)            OVER w AS vavg,
                    avg(adj_high - adj_low) OVER w AS savg,
                    lag(adj_close) OVER (PARTITION BY stock_id ORDER BY trade_date) AS pc
                FROM ranked
                WINDOW w AS (PARTITION BY stock_id ORDER BY trade_date ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING)
            ),
            vpasig AS (
                SELECT stock_id, rn,
                    (down AND ((vr >= 2.0 AND sr >= 1.5 AND pos >= 0.45)   -- 停損量
                            OR (vr >= 1.5 AND pos >= 0.6)                  -- 承接量
                            OR (vr <= 0.6 AND sr <= 0.6))) AS accum        -- 測試無賣壓
                    ,
                    ((up AND vr <= 0.6 AND sr <= 0.6)                      -- 無買氣
                     OR (vr >= 1.5 AND sr <= 0.6)                          -- 量價背離
                     OR (up AND vr >= 2.0 AND sr >= 1.5 AND pos <= 0.5)) AS distrib  -- 買盤高潮
                FROM (
                    SELECT stock_id, rn,
                        vol / NULLIF(vavg, 0)      AS vr,
                        (hi - lo) / NULLIF(savg, 0) AS sr,
                        (c - lo) / NULLIF(hi - lo, 0) AS pos,
                        c > pc AS up, c < pc AS down
                    FROM vpabars
                    WHERE vavg > 0 AND savg > 0 AND (hi - lo) > 0 AND pc IS NOT NULL
                ) q
            ),
            vpa AS (
                SELECT stock_id,
                    count(*) FILTER (WHERE rn <= 20 AND accum)   AS vpa_accum_20d,
                    count(*) FILTER (WHERE rn <= 20 AND distrib) AS vpa_distrib_20d
                FROM vpasig GROUP BY stock_id
            ),
            idx AS (
                SELECT max(close) FILTER (WHERE rn = 1 AND trade_date = (SELECT td FROM d)) AS i0,
                       max(close) FILTER (WHERE rn = 126) AS i6m
                FROM (SELECT mi.close, mi.trade_date, row_number() OVER (ORDER BY mi.trade_date DESC) AS rn
                      FROM market_index mi CROSS JOIN d
                      WHERE mi.index_id = 'TWSE' AND mi.trade_date > d.td - 400 AND mi.trade_date <= d.td) z
            ),
            -- 近 8 季財報（新→舊）：算三率、EPS 季增/年增與「盈餘加速」
            fqs AS (
                SELECT stock_id, roe, eps, gross_margin, op_margin, net_margin, debt_ratio,
                       row_number() OVER (PARTITION BY stock_id ORDER BY period_date DESC) AS rn
                FROM fundamentals_quarterly CROSS JOIN d WHERE available_date <= d.td
            ),
            fq AS (
                SELECT stock_id,
                    max(roe)          FILTER (WHERE rn = 1) AS roe,
                    max(eps)          FILTER (WHERE rn = 1) AS eps,
                    max(gross_margin) FILTER (WHERE rn = 1) AS gross_margin,
                    max(op_margin)    FILTER (WHERE rn = 1) AS op_margin,
                    max(net_margin)   FILTER (WHERE rn = 1) AS net_margin,
                    max(debt_ratio)   FILTER (WHERE rn = 1) AS debt_ratio,
                    max(gross_margin) FILTER (WHERE rn = 2) AS gross_margin_p1,
                    max(op_margin)    FILTER (WHERE rn = 2) AS op_margin_p1,
                    max(eps)          FILTER (WHERE rn = 2) AS eps_p1,   -- 前一季
                    max(eps)          FILTER (WHERE rn = 3) AS eps_p2,   -- 前兩季
                    max(eps)          FILTER (WHERE rn = 5) AS eps_y1,   -- 去年同季
                    max(eps)          FILTER (WHERE rn = 6) AS eps_y1p1, -- 去年同季的前一季
                    sum(eps)          FILTER (WHERE rn <= 4) AS eps_ttm  -- 近四季 EPS 合計
                FROM fqs WHERE rn <= 8 GROUP BY stock_id
            ),
            rev AS (SELECT DISTINCT ON (stock_id) stock_id, yoy_pct AS rev_yoy, mom_pct AS rev_mom
                    FROM monthly_revenue CROSS JOIN d WHERE available_date <= d.td
                    ORDER BY stock_id, revenue_month DESC),
            val AS (SELECT s.stock_id, x.per, x.pbr, x.dividend_yield
                    FROM stock s CROSS JOIN d JOIN LATERAL (
                        SELECT per,pbr,dividend_yield FROM valuation_daily v
                        WHERE v.stock_id=s.stock_id AND v.trade_date<=d.td
                        ORDER BY trade_date DESC LIMIT 1
                    ) x ON TRUE),
            -- 本益比在近 3 年的位置（0=史上最便宜、100=史上最貴）＋分位帶（河流圖用）
            perp AS (
                SELECT h.stock_id,
                    round(100.0 * count(*) FILTER (WHERE h.per <= cur.per) / NULLIF(count(*), 0), 1) AS per_pctile,
                    round(percentile_cont(0.5) WITHIN GROUP (ORDER BY h.per)::numeric, 2)  AS per_med3y,
                    round(percentile_cont(0.1) WITHIN GROUP (ORDER BY h.per)::numeric, 2)  AS per_p10_3y,
                    round(percentile_cont(0.9) WITHIN GROUP (ORDER BY h.per)::numeric, 2)  AS per_p90_3y
                FROM valuation_daily h CROSS JOIN d
                JOIN val cur ON cur.stock_id = h.stock_id AND cur.per > 0
                WHERE h.trade_date > d.td - 1100 AND h.per > 0
                GROUP BY h.stock_id
            ),
            inst AS (
                SELECT stock_id, sum(net) FILTER (WHERE rn <= 20) AS inst_net_20d
                FROM (SELECT it.stock_id,
                             coalesce(it.foreign_net,0)+coalesce(it.foreign_dealer_net,0)
                             +coalesce(it.trust_net,0)+coalesce(it.dealer_self_net,0)
                             +coalesce(it.dealer_hedge_net,0) AS net,
                             row_number() OVER (PARTITION BY it.stock_id ORDER BY it.trade_date DESC) AS rn
                      FROM inst_trades it CROSS JOIN d
                      WHERE it.trade_date > d.td - 60) z
                GROUP BY stock_id
            ),
            mg AS (
                SELECT stock_id,
                       max(margin_balance) FILTER (WHERE rn = 1)  AS margin_balance,
                       max(margin_balance) FILTER (WHERE rn = 1)
                         - max(margin_balance) FILTER (WHERE rn = 20) AS margin_chg_20d,
                       max(short_balance)  FILTER (WHERE rn = 1)  AS short_balance
                FROM (SELECT mt.stock_id, mt.margin_balance, mt.short_balance,
                             row_number() OVER (PARTITION BY mt.stock_id ORDER BY mt.trade_date DESC) AS rn
                      FROM margin_trading mt CROSS JOIN d
                      WHERE mt.trade_date > d.td - 60) z
                GROUP BY stock_id
            ),
            sh AS (SELECT s.stock_id, x.foreign_ratio, x.shares_issued
                   FROM stock s CROSS JOIN d JOIN LATERAL (
                       SELECT foreign_ratio,shares_issued FROM shareholding h
                       WHERE h.stock_id=s.stock_id AND h.trade_date<=d.td
                       ORDER BY trade_date DESC LIMIT 1
                   ) x ON TRUE),
            -- 千張大戶%（level 15）：最新值、近5期(約一月)變化、連續增加/減少週數
            bigw AS (
                SELECT stock_id, pct,
                       row_number() OVER (PARTITION BY stock_id ORDER BY data_date DESC) AS rn,
                       pct - lag(pct) OVER (PARTITION BY stock_id ORDER BY data_date) AS chg
                FROM (SELECT s.stock_id,x.data_date,x.pct FROM stock s JOIN LATERAL (
                    SELECT data_date,pct FROM shareholding_dist h
                    WHERE h.stock_id=s.stock_id AND level=15 ORDER BY data_date DESC LIMIT 28
                ) x ON TRUE) h
            ),
            big AS (
                SELECT stock_id,
                       max(pct) FILTER (WHERE rn = 1) AS big1000_pct,
                       max(pct) FILTER (WHERE rn = 1) - max(pct) FILTER (WHERE rn = 5) AS big1000_chg,
                       -- 從最近一週往回數到第一個「沒增加」的那週；上限 26 週
                       coalesce(min(rn) FILTER (WHERE chg IS NULL OR chg <= 0), 27) - 1 AS big1000_up_weeks,
                       coalesce(min(rn) FILTER (WHERE chg IS NULL OR chg >= 0), 27) - 1 AS big1000_down_weeks
                FROM bigw WHERE rn <= 27 GROUP BY stock_id
            ),
            -- 散戶（level 1~3＝10 張以下）持股佔比：最新值 + 近5期變化（與大戶對照看籌碼集中）
            retw AS (
                SELECT stock_id, pct,
                       row_number() OVER (PARTITION BY stock_id ORDER BY data_date DESC) AS rn
                FROM (SELECT s.stock_id,x.data_date,x.pct FROM stock s JOIN LATERAL (
                    SELECT data_date,sum(pct) AS pct FROM shareholding_dist h
                    WHERE h.stock_id=s.stock_id AND level<=3
                    GROUP BY data_date ORDER BY data_date DESC LIMIT 5
                ) x ON TRUE) a
            ),
            ret AS (
                SELECT stock_id,
                       max(pct) FILTER (WHERE rn = 1) AS retail_pct,
                       max(pct) FILTER (WHERE rn = 1) - max(pct) FILTER (WHERE rn = 5) AS retail_chg
                FROM retw WHERE rn <= 5 GROUP BY stock_id
            )

            SELECT
                s.stock_id, s.name, s.market, s.industry, s.security_type,
                (SELECT td FROM d)                              AS as_of_date,
                px.last_price_date,
                px.close, round(px.c0, 4)                       AS adj_close,
                -- 動能
                px.c0 / NULLIF(px.c1m,0)  - 1                   AS ret_1m,
                px.c0 / NULLIF(px.c3m,0)  - 1                   AS ret_3m,
                px.c0 / NULLIF(px.c6m,0)  - 1                   AS ret_6m,
                px.c0 / NULLIF(px.c12m,0) - 1                   AS ret_12m,
                px.c1m / NULLIF(px.c12m,0) - 1                  AS ret_12_1,
                -- 均線
                round(px.ma20,4) AS ma20, round(px.ma50,4) AS ma50, round(px.ma60,4) AS ma60,
                round(px.ma120,4) AS ma120, round(px.ma150,4) AS ma150, round(px.ma200,4) AS ma200,
                (px.c0 > px.ma60)                               AS above_ma60,
                (px.ma20 > px.ma60 AND px.ma60 > px.ma120)      AS ma_bull,
                (px.ma200 IS NOT NULL AND px.ma200_1m IS NOT NULL AND px.ma200 > px.ma200_1m) AS ma200_up,
                round(px.high_52w,4) AS high_52w, round(px.low_52w,4) AS low_52w,
                px.c0 / NULLIF(px.high_52w,0) - 1               AS dist_52w_high,
                px.c0 / NULLIF(px.low_52w,0)  - 1               AS pct_from_low,
                (px.c0/NULLIF(px.c6m,0)) / NULLIF((SELECT i0/NULLIF(i6m,0) FROM idx),0) - 1 AS rs_6m,
                -- RS 原始分數（近季加權；外層轉百分位 rs_rating）
                (2 * px.c0/NULLIF(px.c3m,0) + px.c0/NULLIF(px.c6m,0) + px.c0/NULLIF(px.c12m,0)) AS rs_raw,
                -- VCP 特徵
                round((px.hi15 - px.lo15) / NULLIF(px.c0,0), 4)                    AS tight_recent,
                round((px.hi_prior - px.lo_prior) / NULLIF(px.c0,0), 4)            AS tight_prior,
                round(px.vol10 / NULLIF(px.vol_prior,0), 3)                        AS vol_dry,
                round(px.c0 / NULLIF(px.hi60,0), 4)                               AS near_pivot,
                -- VPA 主力訊號（近20日承接/出貨計數）
                coalesce(vpa.vpa_accum_20d, 0)                  AS vpa_accum_20d,
                coalesce(vpa.vpa_distrib_20d, 0)                AS vpa_distrib_20d,
                -- 量能/品質
                round(px.amt20)                                 AS amt20,
                px.trading_days,
                -- 基本面
                fq.roe, fq.eps, fq.gross_margin, fq.op_margin, fq.net_margin, fq.debt_ratio,
                fq.eps_ttm,
                round(fq.gross_margin - fq.gross_margin_p1, 2)                   AS gross_margin_chg,  -- 毛利率季增(百分點)
                round(fq.op_margin - fq.op_margin_p1, 2)                         AS op_margin_chg,
                -- EPS 成長率（分母取絕對值：由虧轉盈時成長率才有意義）
                round((fq.eps - fq.eps_p1) / NULLIF(abs(fq.eps_p1), 0) * 100, 2)       AS eps_qoq,
                round((fq.eps_p1 - fq.eps_p2) / NULLIF(abs(fq.eps_p2), 0) * 100, 2)    AS eps_qoq_prev,
                round((fq.eps - fq.eps_y1) / NULLIF(abs(fq.eps_y1), 0) * 100, 2)       AS eps_yoy,
                round((fq.eps_p1 - fq.eps_y1p1) / NULLIF(abs(fq.eps_y1p1), 0) * 100, 2) AS eps_yoy_prev,
                -- 盈餘加速（Minervini）：連兩季 EPS 一季比一季高，且最新季獲利為正
                (fq.eps > fq.eps_p1 AND fq.eps_p1 > fq.eps_p2 AND fq.eps > 0)    AS eps_accel,
                rev.rev_yoy, rev.rev_mom,
                -- 估值
                val.per, val.pbr, val.dividend_yield,
                perp.per_pctile, perp.per_med3y, perp.per_p10_3y, perp.per_p90_3y,
                -- 籌碼
                inst.inst_net_20d, mg.margin_balance, mg.margin_chg_20d, mg.short_balance,
                CASE WHEN mg.margin_balance > 0
                     THEN round(mg.short_balance::numeric / mg.margin_balance * 100, 2) END AS short_margin_ratio,
                -- 融資使用率%＝融資餘額 ÷ 融資限額（限額≈發行股數的 25%，單位：張）
                CASE WHEN sh.shares_issued > 0
                     THEN round(mg.margin_balance::numeric / (sh.shares_issued / 1000.0 * 0.25) * 100, 2) END AS margin_util,
                sh.foreign_ratio, big.big1000_pct, round(big.big1000_chg, 4) AS big1000_chg,
                big.big1000_up_weeks, big.big1000_down_weeks,
                round(ret.retail_pct, 4) AS retail_pct, round(ret.retail_chg, 4) AS retail_chg,
                rk.renko_dir, rk.renko_run, rk.renko_flip_days, rk.brick AS renko_brick,
                rk.tlb_dir, rk.tlb_run, rk.tlb_flip_days,
                (px.trading_days >= 60 AND px.amt20 >= 5000000 AND px.last_price_date = (SELECT td FROM d)) AS in_universe
            FROM stock s
            JOIN px            ON px.stock_id = s.stock_id
            LEFT JOIN vpa      ON vpa.stock_id = s.stock_id
            LEFT JOIN fq       ON fq.stock_id = s.stock_id
            LEFT JOIN rev      ON rev.stock_id = s.stock_id
            LEFT JOIN val      ON val.stock_id = s.stock_id
            LEFT JOIN perp     ON perp.stock_id = s.stock_id
            LEFT JOIN inst     ON inst.stock_id = s.stock_id
            LEFT JOIN mg       ON mg.stock_id = s.stock_id
            LEFT JOIN sh       ON sh.stock_id = s.stock_id
            LEFT JOIN big      ON big.stock_id = s.stock_id
            LEFT JOIN ret      ON ret.stock_id = s.stock_id
            LEFT JOIN renko_state rk ON rk.stock_id = s.stock_id   -- 由 renko_etl.py 產出
        ) t
    ) u
) v;

CREATE UNIQUE INDEX IF NOT EXISTS uq_snapshot_stock ON mv_stock_snapshot (stock_id);
CREATE INDEX IF NOT EXISTS idx_snapshot_universe ON mv_stock_snapshot (in_universe);
CREATE INDEX IF NOT EXISTS idx_snapshot_trend ON mv_stock_snapshot (trend_template);
CREATE INDEX IF NOT EXISTS idx_snapshot_vcp ON mv_stock_snapshot (vcp);
CREATE INDEX IF NOT EXISTS idx_snapshot_accum ON mv_stock_snapshot (mf_accumulate);
CREATE INDEX IF NOT EXISTS idx_snapshot_distrib ON mv_stock_snapshot (mf_distribute);
CREATE INDEX IF NOT EXISTS idx_snapshot_renko ON mv_stock_snapshot (renko_dir);
