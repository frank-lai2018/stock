# 選股 TAG 判定標準

本文件定義選股系統所有 TAG（預設策略）與價量訊號的**量化判定條件**，對應程式碼：

- 特徵計算：[`sql/mv_stock_snapshot.sql`](sql/mv_stock_snapshot.sql)（每檔一列的特徵快照，每晚刷新）
- 條件白名單：[`backend/app/repositories/filters.py`](backend/app/repositories/filters.py)
- 預設策略：[`backend/app/services/screen.py`](backend/app/services/screen.py)
- VPA 逐根訊號：[`backend/app/strategies/vpa.py`](backend/app/strategies/vpa.py)（個股頁「價量診斷」）

> 所有價格計算一律用 **還原價（adj_close）**，交易日以 `row_number()` 位移（rn=1 為最新交易日）。
> 紅=偏多、綠=偏空（台股慣例）。

---

## 0. 共用定義

| 名詞 | 定義 |
|---|---|
| **母體 `in_universe`** | `交易天數 ≥ 60` 且 `近20日均成交額 ≥ 500 萬元`（濾掉冷門/新股） |
| **均線 maN** | 近 N 個交易日 adj_close 平均（ma20/50/60/120/150/200） |
| **200MA 翻揚 `ma200_up`** | 現在的 200MA > 一個月前的 200MA（rn 22–221 的均值） |
| **52週高/低** | 近 252 交易日 adj_close 的最高/最低 |
| **RS 原始分 `rs_raw`** | `2×(現價/3月前) + (現價/6月前) + (現價/12月前)`（近季加權報酬） |
| **RS 評等 `rs_rating`** | `rs_raw` 的百分位 × 100（0–99，越大越強勢；Minervini 門檻 70）。**依證券類別分池排名**（股票 vs 股票、ETF vs ETF），避免 ETF 混入扭曲個股 RS |
| **法人20日 `inst_net_20d`** | 近20日三大法人（外資+外資自營+投信+自營自行+自營避險）淨買超合計（股） |
| **千張大戶% `big1000_pct`** | 集保股權分散 level=15（≥1000張）最新持股比例 |
| **大戶變化 `big1000_chg`** | `big1000_pct` 減去約 5 期前（≈一個月）的值 |
| **融資20日增減 `margin_chg_20d`** | 最新融資餘額 − 20日前融資餘額 |

---

## 1. 動能股 `momentum`

強動能 + 站上季線 + 法人買超 + 有量。排序：`ret_12_1`。

| 條件 | 判定 |
|---|---|
| 12-1 動能 | `ret_12_1 ≥ 0.15`（1月前 vs 12月前報酬 ≥15%） |
| 站上季線 | `adj_close > ma60` |
| 法人買超 | `inst_net_20d ≥ 0` |
| 有量 | `amt20 ≥ 2000萬元` |
| 母體 | `in_universe = true` |

---

## 2. 價值成長 GARP `garp`

高 ROE + 低本益比 + 營收成長 + 低負債。排序：`roe`。

| 條件 | 判定 |
|---|---|
| ROE | `roe ≥ 15` |
| 本益比 | `0 < per ≤ 15` |
| 營收 YoY | `rev_yoy ≥ 10` |
| 負債比 | `debt_ratio ≤ 60` |
| 母體 | `in_universe = true` |

---

## 3. 高息存股 `dividend`

高殖利率 + ROE 穩健 + 低負債。排序：`dividend_yield`。

| 條件 | 判定 |
|---|---|
| 殖利率 | `dividend_yield ≥ 4` |
| ROE | `roe ≥ 8` |
| 負債比 | `debt_ratio ≤ 50` |
| 母體 | `in_universe = true` |

---

## 4. 籌碼強勢 `chip`

法人買超 + 站上季線 + 融資未過熱。排序：`inst_net_20d`。

| 條件 | 判定 |
|---|---|
| 法人買超 | `inst_net_20d ≥ 0` |
| 站上季線 | `adj_close > ma60` |
| 融資未過熱 | `margin_chg_20d ≤ 0` |
| 母體 | `in_universe = true` |

---

## 5. 趨勢範本 `minervini`（顯示為「VCP口袋名單」）

出處：Mark Minervini《超級績效》8 條趨勢範本（VCP 前提）。排序：`rs_rating`，預設顯示 100 名。
`trend_template` 為布林欄位，8 條**全部成立**才 true：

| # | 條件 | 判定 |
|---|---|---|
| 1 | 站上 150/200MA | `adj_close > ma150` 且 `adj_close > ma200` |
| 2 | 150MA > 200MA | `ma150 > ma200` |
| 3 | 200MA 翻揚 | `ma200_up = true` |
| 4 | 50MA 在 150/200MA 之上 | `ma50 > ma150` 且 `ma50 > ma200` |
| 5 | 站上 50MA | `adj_close > ma50` |
| 6 | 高於 52 週低 ≥30% | `adj_close ≥ low_52w × 1.30` |
| 7 | 距 52 週高 <25% | `adj_close ≥ high_52w × 0.75` |
| 8 | RS 評等 ≥70 | `rs_rating ≥ 70` |

---

## 6. VCP 收縮買點 `vcp`

出處：《超級績效》VCP（Volatility Contraction Pattern）。趨勢範本**之上**再加收縮/量縮/貼樞紐。排序：`rs_rating`。
`vcp` 為布林欄位，以下**全部成立**才 true：

| 條件 | 判定 | 意義 |
|---|---|---|
| 前提 | `trend_template = true` | 先過 8 條趨勢範本 |
| 收斂到位 | `tight_recent ≤ 0.10` | 近15日振幅 ≤10% |
| 波動收縮 | `tight_recent < tight_prior × 0.85` | 近期比前期(16–40日)明顯更緊 |
| 量縮 | `vol_dry < 0.80` | 近10日均量 < 前期(11–50日)八成 |
| 貼近樞紐 | `near_pivot ≥ 0.90` | 收盤在 60 日平台高點 10% 內 |

- `tight_recent = (近15日最高 − 近15日最低) / 現價`
- `tight_prior = (16–40日最高 − 16–40日最低) / 現價`
- `vol_dry = 近10日均量 / (11–50日均量)`
- `near_pivot = 現價 / 近60日最高`

---

## 7. 主力承接 `mf_accumulate`

出處：Anna Coulling《不說謊的價量》VPA。近20日承接訊號淨多 + 大戶或法人進場。排序：`vpa_accum_20d`。
`mf_accumulate` 為布林欄位：

| 條件 | 判定 |
|---|---|
| 承接淨多 | `vpa_accum_20d > vpa_distrib_20d` |
| 承接足量 | `vpa_accum_20d ≥ 2` |
| 有人進場 | `big1000_chg > 0`（大戶%上升）**或** `inst_net_20d > 0`（法人淨買超） |
| 母體 | `in_universe = true` |

---

## 8. 主力出貨 `mf_distribute`（警示）

出處：VPA。近20日出貨訊號淨多 + 大戶或法人退場 + 高檔。排序：`vpa_distrib_20d`。
`mf_distribute` 為布林欄位：

| 條件 | 判定 |
|---|---|
| 出貨淨多 | `vpa_distrib_20d > vpa_accum_20d` |
| 出貨足量 | `vpa_distrib_20d ≥ 2` |
| 有人退場 | `big1000_chg < 0`（大戶%下降）**或** `inst_net_20d < 0`（法人淨賣超） |
| 高檔 | `near_pivot ≥ 0.85`（距 60 日高 15% 內，才算出貨；避免低檔殺盤誤判） |
| 母體 | `in_universe = true` |

---

## 9. 型態突破（底部反轉）— 獨立頁 `/breakout`

出處：技術形態學（底部反轉型態突破）。**非 MV 布林欄位**——需波峰波谷偵測，由 Python 波段
模組 [`swings.py`](backend/app/strategies/swings.py) 全市場掃描，走專用端點
`GET /api/screen/pattern-breakout?pattern=<key>`（前端獨立頁「型態突破」；型態目錄
`GET /api/screen/breakout-patterns`）。排序：突破日新→舊、其次 RS。

候選母體（先過濾，控制掃描量）：`in_universe = true` 且 `amt20 ≥ 2,000 萬`。逐檔取近 150 根
還原 K 棒，依 `pattern` 逐一判定（`all`＝全部，依 `DETECTORS` 優先序每檔取第一個命中）。

共用機制：分形樞紐（左右各 `k=3`）找 swing low，同段樞紐併點（避免平底重複）；
突破＝最近 `recent=3` 根內收盤『由 ≤突破價 轉為 >突破價』且突破當根量 `≥ 前 50 日均量 × vol_mult`；
量測滿足價＝`突破價 + 型態高度（突破價 − 型態最低）`。

| key | 型態 | 判定重點（預設參數） |
|---|---|---|
| `double_bottom` | W底/雙重底 | 最近兩底相近（`tol 5%`）、間隔 8~90、中間頸線深度 ≥8%，突破頸線 ×1.5 量 |
| `triple_bottom` | 三重底 | 最近三底相近（`tol 5%`）、各間隔 6~60，上緣頸線深度 ≥8%，突破 ×1.5 |
| `hs_bottom` | 頭肩底 | 左肩–頭–右肩：頭明顯最低（<肩 ×0.98）、兩肩相近（`tol 6%`），突破頸線 ×1.5 |
| `cup_handle` | 杯柄 | 圓弧杯（深≥10%、右緣回左緣）+ 右側淺回檔柄（回檔 ≤杯深 40%），突破柄高 ×1.4 |
| `rounding_bottom` | 圓弧底 | 寬底 U 形：低點居中段、貼底根數 ≥25%（別於 V）、右側回升，突破左緣 ×1.3 |
| `v_reversal` | V型反轉 | 尖底：跌腳 ≥12% 且彈腳 ≥10%（各 ≤15 根），收復跌勢起點高 ×1.3 |

回傳每檔附 `breakout` 物件（`pattern` / `neckline`(突破價) / `breakout_date` / `breakout_close` /
`vol_ratio` / `target` / `points` 關鍵點）與 `pattern_name`。頁面表格顯示型態、突破日、頸線/杯口、
滿足價、量比等；型態標籤 tooltip 列出關鍵點。
**限制**：波段偵測皆為啟發式，頸線 / 底部位置隨參數敏感、必有假訊號，僅供初篩，務必點列看圖確認。

---

## 10. 整理突破（連續型態）— 獨立頁 `/continuation`

出處：技術形態學（連續 / 整理型態突破）。同走 `GET /api/screen/pattern-breakout?group=continuation`
（型態目錄 `?group=continuation`）。與底部反轉分屬兩組（`swings.GROUPS`）。有**多空方向**。

共用機制：窗口內用分形樞紐（原始，不併點）取 pivot high/low，**最小平方法擬合上下緣趨勢線**，
依上下緣「相對斜率」（|rel|<0.15%/根 視為水平）分類；突破＝最近 3 根收盤穿越『趨勢線投影值』且
突破當根量 ≥ 前 50 日均量 × 倍數；量測滿足價＝突破價 ± 型態高度（依方向）。

| key | 型態 | 上下緣斜率 / 突破 | 方向 |
|---|---|---|---|
| `darvas_box` | 矩形/箱型 | 上下皆水平（箱高 3~20%），突破箱頂 ×1.5 | 多 |
| `asc_triangle` | 上升三角 | 上緣水平、下緣抬升，突破上緣 ×1.4 | 多 |
| `desc_triangle` | 下降三角 | 上緣下壓、下緣水平，跌破下緣 ×1.4 | 空 |
| `sym_triangle` | 對稱三角 | 上緣下壓、下緣抬升（收斂），突破任一側 ×1.4 | 依突破側 |
| `wedge` | 楔形 | 上升楔(雙升收斂)→跌破下緣(空)；下降楔(雙降收斂)→突破上緣(多) ×1.4 | 依型 |
| `flag` | 旗形/三角旗 | 強勢旗桿(≥15%) + 小整理，順勢突破旗頂/旗底 ×1.4 | 依旗桿 |

回傳 `breakout` 物件多一個 `dir`（bull/bear）；頁面多「方向」欄（多↑紅／空↓綠）。
**限制**：趨勢線隨樞紐 / 窗口 / 斜率門檻敏感，假訊號較底部型態更多，務必看圖確認。

---

## 11. 頭部反轉突破 — 獨立頁 `/toppattern`

出處：技術形態學（頭部反轉，底部型態的**鏡像**：抓 swing high、**跌破頸線**、皆偏空）。
走 `GET /api/screen/pattern-breakout?group=top`（目錄 `?group=top`）。與底部、連續分屬三組。

共用機制與底部相同，方向相反：分形樞紐找 swing high、同段併點；跌破＝最近 3 根收盤『由 ≥頸線
轉為 <頸線』且突破當根量 ≥ 前 50 日均量 × 倍數；量測滿足價＝頸線 − 型態高度（向下）。

| key | 型態 | 判定重點（預設參數） | 方向 |
|---|---|---|---|
| `double_top` | M頭/雙重頂 | 兩頂相近（`tol 5%`）、間隔 8~90，中間頸線深度 ≥8%，跌破頸線 ×1.5 | 空 |
| `triple_top` | 三重頂 | 三頂相近、各間隔 6~60，下緣頸線深度 ≥8%，跌破 ×1.5 | 空 |
| `hs_top` | 頭肩頂 | 左肩–頭–右肩：頭明顯最高（>肩 ×1.02）、兩肩相近，跌破頸線 ×1.5 | 空 |
| `rounding_top` | 圓弧頂 | 寬頂倒 U：高點居中段、貼頂根數 ≥25%、右側回落，跌破左緣支撐 ×1.3 | 空 |

回傳 `breakout` 物件 `dir=bear`；型態標籤與滿足價皆綠（偏空）。
**限制**：同為啟發式初篩，務必點列看圖確認。

---

## 附錄：VPA 逐根價量訊號定義

用於個股頁「價量診斷」（[`vpa.py`](backend/app/strategies/vpa.py)）與 tag 7/8 的近20日計數（SQL 版門檻相同）。
以「**前 20 根**」的均量、均振幅為基準：

- `vr`（量能倍數）= 當日量 / 前20日均量
- `sr`（振幅倍數）= 當日振幅 / 前20日均振幅
- `pos`（收盤位置）= (收盤 − 最低) / (最高 − 最低)，0=最低、1=最高
- `up`/`down` = 收盤 > / < 昨收

| 訊號 | 階段 | 方向 | 判定 |
|---|---|---|---|
| **停損量** | 承接 | 偏多 | `down` 且 `vr≥2.0` 且 `sr≥1.5` 且 `pos≥0.45`（爆量寬振幅收上半＝賣壓被接走） |
| **承接量** | 承接 | 偏多 | `down` 且 `vr≥1.5` 且 `pos≥0.6`（高量下跌卻收高） |
| **測試無賣壓** | 測試 | 偏多 | `down` 且 `vr≤0.6` 且 `sr≤0.6`（下跌但量縮振幅小＝浮額洗清） |
| **無買氣** | 測試 | 偏空 | `up` 且 `vr≤0.6` 且 `sr≤0.6`（上漲卻量縮＝虛漲） |
| **量價背離** | 出貨 | 中性 | `vr≥1.5` 且 `sr≤0.6`（大量卻推不動＝高檔換手） |
| **買盤高潮** | 出貨 | 偏空 | 漲勢中 `up` 且 `vr≥2.0` 且 `sr≥1.5` 且 `pos≤0.5`（爆量寬振幅收下半＝追高被倒貨） |

> 近20日計數：`vpa_accum_20d` = 承接類（停損量/承接量/測試無賣壓）出現次數；
> `vpa_distrib_20d` = 出貨類（無買氣/量價背離/買盤高潮）出現次數。

---

## 9. 持股診斷評分 `diagnose`

持股診斷頁（`/portfolio`）對每檔持股的綜合體檢。程式：[`backend/app/strategies/diagnose.py`](backend/app/strategies/diagnose.py)。

**資料模型**：交易明細帳 `trade_log`（見 [`sql/trade_log.sql`](sql/trade_log.sql)，後端首次呼叫自動建立）為真實來源，
每列一筆買/賣（含日期、股數、價、手續費、證交稅）。未平倉持股與已實現損益由 [`backend/app/strategies/ledger.py`](backend/app/strategies/ledger.py)
的 **FIFO 引擎**推導：賣單依買進先進先出配對，買進手續費攤入成本、賣出手續費/稅於平倉時實現。
診斷對象＝各檔的未平倉部位（股數＝買−賣、成本＝剩餘買批加權均價）。

### 三面向分數（各有中性基準，加減後夾在範圍內）

**技術面（0–40，基準 20）**
| 項目 | 加減 |
|---|---|
| 趨勢範本 `trend_template` | +12 |
| 站上季線 `above_ma60` | +6 / 未站上 −6 |
| RS 評等 | `(rs−50)/50×10`，夾 −10…+10 |
| VCP 收縮 | +4 |
| 均線多頭 `ma_bull` | +2 |

**籌碼面（0–35，基準 17）**
| 項目 | 加減 |
|---|---|
| 主力承接 `mf_accumulate` | +10 |
| 主力出貨 `mf_distribute` | −12 |
| 法人20日 `inst_net_20d` | >0 +5 / <0 −5 |
| 大戶變化 `big1000_chg` | >0 +5 / <0 −5 |
| VPA 淨承接 `vpa_accum_20d − vpa_distrib_20d` | 夾 −5…+5 |

**基本面（0–25，基準 12）**
| 項目 | 加減 |
|---|---|
| ROE | ≥15 +6 / ≥8 +3 / <0 −4 |
| 營收 YoY | ≥10 +5 / >0 +2 / <0 −3 |
| 本益比 | 0<per≤20 +3 / >40 −2 |
| 殖利率 | ≥4 +2 |

**總分** = 技術 + 籌碼 + 基本面（0–100）。

### 評級 level（顏色依台股慣例：strong=紅偏多、reduce=綠偏空）
| 評級 | 顯示 | 判定（依序） |
|---|---|---|
| `reduce` | 🔴 減碼（綠） | `mf_distribute`，或總分<40，或（跌破季線 且（法人賣超 或 大戶減持）） |
| `strong` | 🟢 續抱（紅） | `trend_template`，或總分≥70，或（站上季線 且 主力承接 且 RS≥70） |
| `watch` | 🟡 觀察（橘） | 其餘 |

> 未實現損益：`未平倉股數×(現價−均成本)`；已實現：FIFO 平倉逐筆 `(賣價−買價)×股數 − 手續費 − 證交稅`；
> 支撐/壓力取自 `/levels` 偵測；關鍵訊號標籤由上述條件產生。績效：勝率、持有天數、報酬率由已實現明細計算。

---

## 維護須知

- 改判定條件時：**同步更新本文件、`mv_stock_snapshot.sql`、`filters.py`、`screen.py`（與 `vpa.py` 若涉及訊號）**，並重建 MV：
  `psql -U frank -d twstock -f stockselect/sql/mv_stock_snapshot.sql`
- 僅資料更新（非改結構）：`nightly.py` 每晚自動 `REFRESH MATERIALIZED VIEW CONCURRENTLY`，tag 判定隨最新資料更新，無需手動重建。
