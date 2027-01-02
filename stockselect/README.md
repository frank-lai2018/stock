# stockselect — 台股選股系統（Vue 3 + FastAPI）

> 建立日期：2026-07-13
> 資料來源：既有 PostgreSQL 資料庫 **`twstock`**（由上層 `stock_screener_starter` 的資料管線每日更新）。
> 本系統不重抓原始資料；資料更新交給上層的 `nightly.py`。除交易帳、自選股等使用者資料外，
> 今日決策中心會寫入 `decision_signal_log`，用來累積分數區間的前瞻校準結果。

---

## 記憶體報價

「市場與題材 → 記憶體報價」或 `/memory`。八類現貨與合約各自保存，台股連動使用既有收盤價、月營收與法人資料。管理員可在「報價管理」一鍵自動抓取免費報價、手動登錄或匯入 CSV；夜間工作 `memory` 依根目錄 `.env` 的 `MEMORY_AUTO_FETCH`（`all`／`api`／`web`／`off`）自動抓取線上免費報價並掃描 `MEMORY_INBOX_DIR`。首次啟用、跨機移轉及設定詳見[記憶體報價移機 SOP](../記憶體報價移機SOP.md)。

## 強哥直播研究

選單「強哥直播研究」或 `/lin-streams`。頁面讀取本機資料，按「同步最新直播」才讀取頻道近期 RSS。同步不啟動 Agent、不發通知，也不改變強哥正式策略、大盤限制與持倉。內附 2026/11/27 至 12/17 的 13 場標題，只有已核對的片段列在「影片證據」。[12/20 研究續篇](backend/research/lin_20261220.md)記錄 12/15 東捷資訊的單場代碼、更正後標題模擬，以及 12/17 匿名週線的比對與歷史檢驗。

- 「逐場標題」以同系列直播的股票標記為準。未收錄的日期不算撤標，RSS 只保留近期影片，間隔過久可能漏收。遇到未知股票名稱會略過該場並顯示警告。股票別名在 `backend/app/services/lin/lin_streams.py` 的 ALIASES。
- 「標記區間」比較缺席一場及連續兩場。從樣本第一場就出現的股票無法確定起點，該段不納入績效。重現後符合新增標記可另起一段。以節目日之後且晚於 RSS 發布時間的首次開盤模擬，買進遇一價鎖停或缺價略過，賣出遇鎖跌停或缺價順延。兩邊各計 0.1% 滑價，另扣來回 0.6%。只計結束的區間，每筆同權，不套用組合配置。兩組分母可能不同，無法反推會員交易或證實本人勝率。
- 「影片證據」讀取 `backend/research/lin_stream_events.json`，每則含場次 ID、片段秒數、股票、事件和核對說明。事後辨識的匿名圖要填 identified，另以 action 記回述操作日。兩者都不會提前觸發模擬。別名、編輯過的標題或後補資料可能影響歷史結果。
- 首見前五交易日只檢驗兩種假設。週 W 取前 52 根已完成週 K，左右各兩週確認低點，兩低點相隔 4 至 26 週、價差不超過 10%，中間高點至少高出較高低點 15%。近四個完成週收盤突破後維持站穩，當日最低觸及頸線且收盤收回。下降線採最近 60 根日 K 的最後兩個已確認高點，相隔至少五根且逐次降低，當日收盤由下往上穿越延伸線。這些研究參數源於案例探索，須另用未參與設計的期間驗證。

在 `stockselect/backend` 可執行下列命令。補登檔案格式參照 `research/lin_streams.json`，發布時間要含時區。依影片 ID 去重，保留首次收錄版本，後續差異列在 changed。同步資料存於 `.local/lin_streams.sqlite3`。橫向驗證獨立使用單季 EPS 正值、至少 60 根日 K、20 日均成交額至少兩千萬元的股票，不覆寫既有 CSV。

```powershell
.\.venv\Scripts\python.exe research/research_lin_streams.py sync
.\.venv\Scripts\python.exe research/research_lin_streams.py import research/lin_streams.json
.\.venv\Scripts\python.exe research/research_lin_streams.py scan 2026-12-02 2026-12-07 2026-12-08 --output .local/stream-study.csv
```

### 強哥三條件離線回測

[產業強度、營收成長與週線型態的檢驗](backend/research/lin_growth_20261220.md)比較兩種週線型態，以及各自加上產業、營收和兩者併用的效果。訓練期為 2017–2023 年，近期驗證從 2024 年開始，另用 2012–2016 年作較早對照。續篇[鎖定 AI 供應鏈與排除傳產的效果檢驗](backend/research/lin_ai_20261220.md)進一步拆解全市場四大互斥區塊（AI 電子、非 AI 電子、傳產、金融生技）、各 AI 次族群強弱與 2023 事前名單偏誤檢驗。在 `backend` 安裝 pandas、NumPy 並設定行情資料庫後，可用 `python -X utf8 research_lin_growth.py --refresh --earlier` 與 `python -X utf8 research_lin_ai.py --out research` 重算。不改正式決策與通知。

[裸 K、頸線與個股籌碼研究](backend/research/lin_barek_20261220.md)（[含對照圖的本機閱讀版](backend/research/lin_barek_20261220.html)）整理九場直播與三筆回述買進前一日的資料。這輪限電子及數位產業，分開檢驗止跌、收復舊低、量縮與籌碼條件。資料與重算指令列在文末。

### 強哥雙策略選股工具

「選股與型態 → 強哥雙策略」（`/lin-screener`）提供第十一輪收斂規則的 AI 硬體週線突破（含雙破季線空頭清倉＋15% 移動停利）與右側底部觀察，另列觀察中的研究基準（所有電子股，附先買順序與型態符合幾項），支援歷史日期、最近週四、符合／跳過原因、個股連結與 CSV 匯出。每週四晚上會用 LINE 發正式策略與研究基準兩套名單，並標明大盤能不能買。登入後同頁列出手上每一檔股票的賣出價；碰到賣出條件的當天晚上，LINE 會提醒隔天開盤賣。API 為 `/api/lin-screener`，CLI 為 `backend/lin_screen.py`。資料更新及操作詳見[使用說明](backend/LIN_SCREEN.md)。

「選股與型態 → 強哥研究總整理」（`/lin-overview`）顯示 `backend/research/` 裡最新的 `lin_overview_*.html`，點輪次可看各輪報告。唯讀端點是 `GET /api/lin-screener/reports/overview.html` 與 `/api/lin-screener/reports/{檔名}`，只開放 `lin_` 開頭的報告與 CSV 明細。

### Brooks 月選

「選股與型態 → Brooks 月選」（`/brooks`）顯示 Al Brooks 研究的主力策略 S1 現在能不能買、最早何時可以買、名單前 20 檔，以及 C1、E1、G1 的狀態。輸入總資金可以算出每檔股數，並下載 CSV。「每日短線」分頁列出三項短線選股當天的名單與實際紀錄，屬於短線參考，不是正式策略。頁面不需登入，只讀每晚算好的檔案。

- **每晚**　`nightly.py` 的 `brooks` 工作執行 `ai_brook/brooks_research/monthly.py`，寫 `backend/.local/brooks/latest.json`，API 為 `GET /api/brooks`。當晚 `daily` 失敗就略過。
- **每月**　最後一個交易日把名單存進 `ai_brook/brooks_research/goal80/forward/*.csv`，第一份是 2026-12-31。存過就不再更改；當晚沒跑，下一次執行會補存上個月底。不能買的月份也會存，標示為「只對照」。這些 CSV 有進版控，記得提交。
- **每天**　「每日短線」每晚存一份名單到 `backend/.local/brooks/short/日期.json`，第一份是 2026-12-28，做法在 `ai_brook/brooks_research/nk_daily.py`。存過不再更改，隔天開盤後才補跑的日子不存。大盤不允許的日子也存，標示為「只對照」。這些檔案只在執行更新的那台電腦，沒有進版控，也不在 `backup_db.py` 的備份範圍。當天法人資料沒到齊就沒有名單，`brooks` 工作會標成失敗，月選部分照常更新。
- **結果**　每份名單當成一籃，隔天開盤買，用 S1 的規則追蹤，列出整籃、前 10 檔與同期加權指數。
- **手動**　`python nightly.py --only brooks`，或在 `ai_brook/brooks_research` 執行 `python monthly.py --no-save`。

規則、成績與限制見 [I_Brooks_有效策略.md](../ai_brook/I_Brooks_有效策略.md)。測試為 `python -X utf8 -m unittest tests.test_brooks tests.test_brooks_short`。

## 1. 目標

把「散在各表的台股資料」變成一套**可互動選股**的網頁工具：

- **選股器**：用動能 / 基本面 / 估值 / 籌碼條件篩選，結果依分數排名。
- **個股集保週表**：集保總張數、股東人數、平均張數、400／千張以上張數與比例、各大戶級距人數，附同期收盤價、近 1／4／8 期變化（百分點）、連續增加期數與 Excel。差異／合計不當成分級重複計數。決策中心可勾選 `holder_concentration`（近四期千張比例淨增加、400 張以上不減），或按「週線買點＋趨勢＋籌碼」；需五期完整資料，新組合仍為未驗證。
- **營收成長品質（實驗）**：決策中心可勾選 `growth_quality`，或按「成長＋週線＋趨勢＋籌碼」。候選排序可選 RS（預設）或營收品質 → RS；切換排序在配置資金前生效，不增加技術決策分或升級等待買點。需18個連續月份，同月年增、三月合計年增、加速與趨勢持續性分開顯示；Excel附公式及推估可得日限制。「營收品質研究」比較排序／篩選與0050，組合交集不能借用此績效。
- **今日決策中心 v3**：盤後訊號採隔日開盤模擬成交，修正跳空停損與除權息價格座標；資料過期或動能大盤資料不足會阻擋新倉。預設仍是動能 20 日版，另有「整理突破」「週線突破」「支撐轉強」「W 底測右底」進場與「趨勢持有」出場實驗，合計 13 組對照。帳戶淨值與現金分開輸入（記在這台瀏覽器），限制產業、總持股與總停損風險；額度不足算不出股數時，交易計畫仍列出參考進場與停損。「等待確認」的訊號列出進場條件（觸發價、作廢價、期限，以及篩選條件的額外要求），可執行的型態突破寫出隔日開盤買、停損與出場；目前表格可下載 Excel，附條件與摘要、目前持股。頁內「決策追蹤」保留新舊版本，「策略研究」讀取同版本回測、0050 對照及飆股捕捉率。詳見 [策略實驗與驗證](策略實驗與驗證.md)；舊 `動能分析設計.md` 績效使用舊成交假設，不能代表新版。
- **突破決策**：把底部反轉與整理突破候選做五面向評分，列出參考停損、報酬風險比與淘汰原因。
- **週線突破（實驗）**：先看週線（站上往上的 30 週線、週收盤突破前 52 週最高週收盤、整理 ≥ 6 週），再用日線找進場點（回到壓力線～+5% 且轉強）；列出可進場、等回測、接近壓力三種狀態與追價上限。
- **支撐轉強／W 底測右底（實驗）**：兩份個案文件的規則。「支撐轉強」是強勢股放量黑 K 回測支撐、隔天紅 K 收復黑 K 半身；「W 底測右底」是強漲後回檔、縮量回測左底。已接進今日決策中心當實驗篩選條件：收盤成立就列可執行，隔天盤中漲過訊號 K 高點一檔才買（只限隔天，W 底開盤高於觸發價 2% 放棄），出場照模式（動能＝成交價下 8% 停損、20 日）。文件原本的出場（停損在訊號 K 低點、跌破 10 日線）回測虧損，沒有採用。`backtest_setups.py` 做文件規則、對照組與參數穩健性的全市場回測；結果見 [策略實驗與驗證](策略實驗與驗證.md)。
- **型態＋裸 K 決策**：波段型態與 EPS／營收／毛利成長先過濾，再用 OHLC 評估結構、位置、K 棒品質、後續確認與風險。
- **指定個股分析**：突破決策、裸 K 決策與週線突破皆可直接輸入股票代號，繞過全市場母體與流動性門檻檢查近期訊號。
- **決策中心族群篩選**：熱門族群可複選，記憶體、CCL／銅箔基板等有快捷按鈕；沿用既有市場題材與產業鏈成分，多選採聯集。在所選族群內重新排序與計算入選，保留全帳戶持股風險；清空回到全市場。可查看可執行、等待確認及全部候選，Excel 附族群條件與個股標籤。族群查詢只套用今日決策，不覆蓋全市場每日追蹤。
- **決策中心組合篩選**：先選主買點，再複選加強條件，預設「全部符合」，另可選「任一符合」。提供週線買點＋趨勢模板／整理突破、週線結構＋支撐轉強／W 底快捷組合；週線結構只認已收完且有效的突破，週線買點另需日線可執行。主策略決定進場與部位，加強條件不增加共識分數；有追價上限時取適用條件的較低上限，包含滑價核對。未通過原因另列，Excel 附組合與排除明細。新組合尚未回測，不沿用單一策略校準或覆寫其歷史。
- **預設策略**：動能股 / 價值成長 / 高息存股 / 籌碼強勢，一鍵套用。
- **個股頁**：還原 K 線圖 + 基本面 + 籌碼（法人/融資/大戶）+ 新聞。
- **自選股**：加入追蹤、批次看訊號。
- （後續）評分排名、回測、RAG「為什麼選它」報告。

---

## 2. 技術棧

| 層 | 選型 | 說明 |
|----|------|------|
| 前端 | **Vue 3 + Vite**（Composition API）| 開發快、生態成熟 |
| 前端 UI | **Element Plus** | 表格/表單/篩選元件完整，適合資料密集介面 |
| 圖表 | **KLineChart**（K 線）+ **ECharts**（一般圖）| 台股 K 線 + 均線/指標；籌碼柱狀圖用 ECharts |
| 狀態 | **Pinia** | 自選股、篩選條件 |
| 路由 | **Vue Router** | 頁面切換 |
| HTTP | **axios** | 打後端 API |
| 後端 | **FastAPI + uvicorn**（Python）| 輕量、自動 API 文件（/docs）、型別驗證 |
| DB 存取 | **psycopg2**（沿用上層）+ 連線池 | 市場資料以查詢為主；交易帳、自選股與決策校準表需寫入 |
| 驗證/序列化 | **Pydantic** | request/response schema |
| DB | **PostgreSQL `twstock`**（現成）| 15+ 張表；本系統讀取 |

> 為什麼 FastAPI：與你既有 Python 生態一致、自動生成 `/docs` 互動文件、Pydantic 型別安全、非同步友善。

---

## 3. 系統架構

```
┌────────────────┐   HTTP / JSON    ┌──────────────────┐   SQL         ┌──────────────────┐
│  Vue 3 (Vite)  │ ───────────────▶ │  FastAPI 後端     │ ───────────▶ │ PostgreSQL twstock│
│  選股器/個股頁 │ ◀─────────────── │  /api/*          │ ◀─────────── │ (nightly.py 更新) │
└────────────────┘                  └──────────────────┘              └──────────────────┘
        ▲                                                                        ▲
        │ Vite dev proxy /api → :8000                                            │
        └────────────────────────────────────────────────────────────────────────┘
                                                     資料更新獨立：上層 nightly.py 每晚寫 DB
```

- **前後端分離**：前端 :5173（Vite dev）、後端 :8000（uvicorn），dev 期用 Vite proxy 把 `/api` 轉到後端。
- **資料層解耦**：App 不負責抓資料；DB 由上層管線更新，App 永遠讀到最新。

---

## 4. 專案結構

```
stockselect/
├─ README.md                    ← 本檔
├─ backend/
│  ├─ requirements.txt          fastapi, uvicorn, psycopg2-binary, pydantic, python-dotenv
│  ├─ .env.example              DATABASE_URL=...
│  └─ app/
│     ├─ main.py                建立 FastAPI、掛 routers、CORS
│     ├─ config.py              讀 .env（DATABASE_URL）
│     ├─ db.py                  psycopg2 連線池 + 查詢輔助
│     ├─ auth.py                登入與權限，也是建立帳號的指令
│     ├─ paths.py               backend 和 .local 資料夾的位置
│     ├─ schemas.py             Pydantic：ScreenRequest / StockRow / ...
│     ├─ rules_version.py       規則版本對照（rules_versions.json）
│     ├─ routers/               API：screen.py、stock.py、watchlist.py ...
│     ├─ services/              流程；decision/ 是決策與研究，lin/ 是強哥相關
│     ├─ repositories/          SQL；filters.py 把篩選條件轉成參數化 SQL（白名單，防注入）
│     └─ strategies/            選股規則與交易模擬
├─ frontend/
│  ├─ package.json              vue, vue-router, pinia, axios, element-plus, klinecharts, echarts
│  ├─ vite.config.js            dev proxy /api → http://localhost:8000
│  ├─ index.html
│  └─ src/
│     ├─ main.js
│     ├─ App.vue
│     ├─ api/index.js           axios 實例 + 各 API 函式
│     ├─ router/index.js
│     ├─ stores/watchlist.js    Pinia
│     ├─ views/
│     │  ├─ ScreenerView.vue    選股器（左：條件面板；右：結果表）
│     │  ├─ StockDetailView.vue 個股（K 線 + 基本面 + 籌碼 + 新聞）
│     │  └─ WatchlistView.vue   自選股
│     └─ components/
│        ├─ FilterPanel.vue     動能/基本面/估值/籌碼 條件
│        ├─ ResultTable.vue     可排序結果表 + 加入自選
│        ├─ PriceChart.vue      KLineChart 還原 K 線 + 均線
│        └─ ChipPanel.vue       法人/融資/大戶 圖表
└─ sql/
   └─ mv_stock_snapshot.sql     選股特徵物化視圖（見 §6）
```

### 後端分層

`backend/app/` 分成四層，import 只能往下：

```
routers --> services --> repositories --> db.py --> PostgreSQL
   |            |
   |            +------> strategies
   +-------> repositories
```

| 資料夾 | 相當於 Java 的 | 放什麼 |
|---|---|---|
| `routers/` | Controller | API 的參數、權限和回傳 |
| `services/` | Service | 流程，以及整合多種資料的計算 |
| `repositories/` | DAO | 讀寫資料庫和本機 SQLite，SQL 只放這裡 |
| `strategies/` | 純計算的領域邏輯 | 選股規則和交易模擬，不連資料庫、不上網 |

新程式放哪裡：

- **檔名**：同一個功能在三層用同樣的檔名，例如 `routers/watchlist.py`、`services/watchlist.py`、`repositories/watchlist.py`。
- **新 API**：router 只收參數，流程寫在 service。只讀一份資料、不用計算時，router 可以直接呼叫 repository。參數和回傳內容的說明寫在 router，會顯示在 `/docs`。
- **回報錯誤**：service 丟出 `ServiceError(404, "查無此股")`，`main.py` 會轉成對應的狀態碼和 `{"detail": "查無此股"}`。
- **新查詢**：寫在 `repositories/`，一句 SQL 一個函式。
- **新選股規則**：寫在 `strategies/`。改到今日決策用的規則、每日流程（`services/decision/daily_decision.py`）或它的 SQL（`repositories/decision_rules.py`）時，還要登記規則版本，見[策略實驗與驗證](策略實驗與驗證.md)。
- **讀寫檔案**：資料夾位置從 `app/paths.py` 取得，不要用 `__file__` 推算。
- **import 寫法**：`app/` 裡面用相對路徑，例如 `from ..services import growth`，因為 `nightly.py` 是從專案根目錄載入。外面的腳本用 `from app.services import growth`。

`tests/test_layers.py` 會檢查 import 方向，寫錯時會列出檔案、行號和可以使用的資料夾。

---

## 5. 後端 API 設計

| Method | Path | 說明 | 主要來源表 |
|--------|------|------|-----------|
| GET | `/api/strategies` | 預設策略清單（動能/價值/高息/籌碼）| — |
| POST | `/api/screen` | 依條件篩選 + 排名，回傳股票清單 | `mv_stock_snapshot` |
| GET | `/api/screen/breakout-ranking` | 多方突破二次評分與風險檢查（`pattern` 只找一種型態；EPS、月季營收、毛利率連增過濾同裸 K；`stock_id` 指定個股、`stock_ids` 逗號分隔多檔） | `mv_stock_snapshot`, `price_daily`, `pattern_backtest`, `monthly_revenue`, `fundamentals_quarterly` |
| GET | `/api/screen/price-action` | 型態＋裸 K 決策（含 EPS、月季營收、毛利率連增過濾；`stock_id`／`stock_ids` 同上） | `mv_stock_snapshot`, `price_daily`, `monthly_revenue`, `fundamentals_quarterly` |
| GET | `/api/screen/weekly-breakout` | 週線突破（實驗）：週線趨勢＋週收盤突破 52 週壓力線，日線找進場點（`stock_id` 指定個股、`stock_ids` 逗號分隔多檔，不成立也列原因） | `mv_stock_snapshot`, `price_daily` |
| GET | `/api/screen/daily-decision` | 今日決策中心：策略共識、分數校準、持股產業限制、固定風險部位（`mode`=`momentum`／`trend_hold`／`classic`；動能類模式的 `gate`=`trend_template`／`breakout`／`consolidation`／`weekly`／`reclaim`／`w_bottom`） | 上述資料＋`trade_log`, `decision_signal_log`, `market_index` |
| GET | `/api/screen/daily-decision/history` | 決策歷史：依日期、股票、策略、結果篩選，追蹤目前／最終 R（`mode`、`gate` 同上，`gate` 決定「當時入選」依哪個篩選條件） | `decision_signal_log`, `price_daily`, `mv_stock_snapshot` |
| GET | `/api/stock/{id}` | 個股最新特徵快照 | `mv_stock_snapshot`, `stock` |
| GET | `/api/stock/{id}/prices?from&to&adj=1` | K 線 OHLC（還原）| `price_daily` |
| GET | `/api/stock/{id}/chips?days=60` | 法人/融資/大戶時序 | `inst_trades`,`margin_trading`,`shareholding_dist` |
| GET | `/api/stock/{id}/fundamentals` | 營收/EPS/財務比率 | `monthly_revenue`,`fundamentals_quarterly` |
| GET | `/api/stock/{id}/news?days=30` | 個股新聞 | `news` |
| GET/POST/DELETE | `/api/watchlist` | 自選股（存後端小表或前端 localStorage）| — |
| GET | `/api/watchlist/{cid}/price-action`、`/api/watchlist/{cid}/breakout` | 自選股分類的裸 K／突破決策檢視：同「指定個股分析」不套母體、流動性與基本面門檻，沒有訊號的也列（`decision=null`） | 同上兩支＋`watchlist_item` |

**`POST /api/screen` 範例**
```jsonc
// request
{
  "filters": {
    "ret_3m_min": 0.1, "above_ma60": true,
    "roe_min": 15, "rev_yoy_min": 10,
    "per_max": 20, "inst_net_20d_min": 0,
    "amt20_min": 20000000            // 流動性門檻（元）
  },
  "sort": "momentum_score", "limit": 50
}
// response
{ "count": 23, "as_of": "2026-07-09",
  "items": [ { "stock_id":"2451","name":"創見","industry":"半導體業",
               "ret_3m":0.42,"roe":31.0,"per":8.2,"inst_net_20d":1234000,
               "momentum_score":0.88 }, ... ] }
```

**安全**：`filters` 走**白名單**（`filters.py` 只允許已知欄位/運算子），一律**參數化查詢**。DB 帳號建議另開 App 專用角色：市場資料表只給 SELECT，僅對交易帳、自選股、畫線及 `decision_signal_log` 等 App 表給寫入權限。

### 整理後端時，和舊版比對

`compare_api.py` 用同一份資料執行新舊兩版，逐欄比較 API 回應、每晚排程的輸出、資料庫和本機檔案。只整理程式、不改功能時，結果應該完全相同。

先 commit 改動，再到 `stockselect/backend` 執行。`--base` 填正式環境目前的 commit，`python` 用執行每晚排程的那一個，不是 `.venv`：

```powershell
python compare_api.py --base <commit>
```

- 兩版都在暫存資料夾執行，用的是臨時的 PostgreSQL 和本機資料的複本。執行期間不能連到外部，也不能寫入其他資料夾。正式資料庫只會讀取，結束後暫存資料全部刪除。
- 有差異時會列出位置和新舊值。明顯變慢的 API 也會列出，但不算差異。
- 執行時間、登入權杖這類每次必然不同的內容不比較，其他欄位全部比較。
- 需要連到外部的功能（抓報價、同步直播、發 LINE）只比得到離線時的結果。執行 Agent 和研究回測的 API 只送出格式錯誤的請求，不會真的執行。
- 執行一次約 9 分鐘，暫存檔約需 6 GB。避開 21:20 的夜間更新。
- 新增或移除 API 時，要同時更新 `compare_api_requests.txt`。漏掉任何一個，`tests/test_compare_api.py` 就會失敗，工具也會停止。

改到列入規則版本的檔案時，還要用 `compare_rules.py` 比對歷史回測，見[策略實驗與驗證](策略實驗與驗證.md)。

---

## 6. 資料層：`mv_stock_snapshot`（地基）

選股系統的核心是一張「**每檔一列、最新交易日**」的特徵寬表（物化視圖），把 4 面向指標預算好，選股即 `SELECT … WHERE`。欄位（約 30+）：

- **動能**：`ret_1m/3m/6m/12m`、`ret_12_1`、`ma20/60`、`above_ma60`、`ma_bull`、`dist_52w_high`、`rs_6m`
- **基本面**：`roe`、`eps`、`gross_margin`、`net_margin`、`debt_ratio`、`rev_yoy`、`rev_mom`
- **估值**：`per`、`pbr`、`dividend_yield`
- **籌碼**：`inst_net_20d`、`foreign_ratio`、`margin_chg_20d`、`big1000_pct`（千張大戶，集保有資料後）
- **品質/濾網**：`amt20`（近20日均額）、`trading_days`、`close`、`as_of_date`

> ⚠️ **point-in-time 正確**：報酬一律用 `adj_close`；基本面用 `available_date` 防前視；排除上市不足/流動性過低者。詳見上層 [../動能分析設計.md](../動能分析設計.md)。
>
> 這張視圖是上層「動能分析」的擴充版（動能 + 基本面 + 籌碼 + 估值）。SQL 放在 `sql/mv_stock_snapshot.sql`，每晚由 `nightly.py` 更新完 DB 後 `REFRESH MATERIALIZED VIEW CONCURRENTLY`。

---

## 7. 啟動步驟

前置需求：Python 3.10+、Node.js 18+、可連線的 PostgreSQL `twstock`。
（路徑以專案根目錄 `stock_screener_starter\` 為基準；指令用 Windows CMD。）

### 步驟 0：建選股快照視圖（只需一次；資料表有大改時再重建）
```cmd
cd /d c:\Users\apple\Desktop\work_suggest\stock_screener_starter
psql -U frank -d twstock -f stockselect\sql\mv_stock_snapshot.sql
```
> 檔案含 `SET client_encoding='UTF8'`，Windows psql 直接跑即可。成功會印 `SELECT xxxx` + `CREATE INDEX`。
> 每晚資料更新後刷新：`psql -U frank -d twstock -c "REFRESH MATERIALIZED VIEW CONCURRENTLY mv_stock_snapshot;"`

### 步驟 1：後端（FastAPI）— 首次設定
```cmd
cd stockselect\backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
:: 打開 .env 填入 DATABASE_URL（建議用最小權限的 App 專用角色）
```

### 步驟 2：前端（Vue 3）— 首次設定
```cmd
cd stockselect\frontend
npm install
```

### 每次啟動（開兩個終端機，同時執行）

**終端機 A — 後端**
```cmd
cd /d c:\Users\apple\Desktop\work_suggest\stock_screener_starter\stockselect\backend
.venv\Scripts\activate
uvicorn app.main:app --reload --port 8000
```
→ API 文件 http://localhost:8000/docs ｜健康檢查 http://localhost:8000/api/health

**終端機 B — 前端**
```cmd
cd /d c:\Users\apple\Desktop\work_suggest\stock_screener_starter\stockselect\frontend
npm run dev
```
→ 開啟 **http://localhost:5173**（選股畫面）

> 前端 `vite.config.js` 已設 dev proxy：`/api` → `http://localhost:8000`，所以前端呼叫 `/api/...` 會自動轉到後端；**兩個都要開著**。

### 環境變數（backend/.env）
```
DATABASE_URL=postgresql://frank:密碼@localhost:5432/twstock   # 建議改用最小權限的 App 專用角色
CORS_ORIGINS=http://localhost:5173
```

### 常見問題
| 症狀 | 原因 / 解法 |
|------|------------|
| 前端「無法連到後端 /api」 | 後端沒開，或不在 :8000 → 確認終端機 A 的 uvicorn 有跑 |
| `/api/screen` 回 500、找不到 `mv_stock_snapshot` | 沒跑步驟 0 建視圖 |
| psql 中文亂碼 / BIG5 錯誤 | 用本專案 `.sql`（已含 `SET client_encoding='UTF8'`）；或先 `set PGCLIENTENCODING=UTF8` |
| 選股結果沒更新到最新交易日 | 資料更新後未刷新視圖 → 跑 `REFRESH MATERIALIZED VIEW CONCURRENTLY mv_stock_snapshot;` |

---

## 8. 開發路線圖

| 階段 | 內容 | 產出 |
|------|------|------|
| **Phase 0** ✅ | `mv_stock_snapshot` 物化視圖（動能+基本面+估值+籌碼）| 選股資料地基（已建）|
| **Phase 1** ✅ | 後端：FastAPI + 連線池 + `/api/screen`、`/api/strategies`、`/api/stock/{id}`(+prices/chips/fundamentals) | `/docs` 可測（已完成）|
| **Phase 2** ✅ | 前端：ScreenerView（策略按鈕 + 條件面板 + 結果表）+ 個股頁基本資訊 | 能在網頁選股（已完成）|
| **Phase 3** | 個股頁：KLineChart 還原 K 線 + 籌碼面板 | 個股全貌 |
| **Phase 4** | 預設策略、自選股、評分排名 | 完整選股工作流 |
| **Phase 5**（進階）| 回測、RAG「為什麼選它」報告（接 `news`）| 決策輔助 |

---

## 9. 與上層資料管線的關係

```
上層 stock_screener_starter/
   nightly.py（每晚）→ 更新 twstock（股價/法人/融資/PER/月營收/集保…）
        │
        └─(更新完) REFRESH MATERIALIZED VIEW mv_stock_snapshot
                        │
stockselect/ 後端讀 twstock + snapshot → 前端選股
```

- **本系統不抓資料、不寫業務資料**（除了自選股這種 App 狀態）。
- 資料正確性（還原價、防前視、單位）由上層管線保證，見 [../README.md](../README.md)。

---

## 10. 待確認 / 決策點

- **自選股存哪**：前端 localStorage（最簡）vs 後端新表（跨裝置）。
- **snapshot 更新頻率**：每晚 REFRESH（夠用）vs 盤中即時（本系統定位日/週選股，不需要）。
- **部署**：先本機開發；日後要不要包成 Docker / 對外服務再議。
- **權限**：建議建 PostgreSQL 最小權限角色；市場資料只讀，App 自有表才允許寫入。

## 11. 強漲回檔・縮量長下影提前觀察（2026-12-12）

強哥圖卡研究版更新為 `lin-bojin-cards-v5`。新分支 `pullback-shadow-v1` 獨立於原本的首次突破、回測、跳空、週線壓力與量縮收復支撐；原條件、分數與大盤配置限制保留。已有原策略結果時仍以原策略為主，新分支作為附加觀察；只有原本沒有訊號時補上 waiting。

### 固定研究條件

- 各掃描日 RS≥70、收盤站上往上的20日線；通知與提前觀察檢視另需最新可得單季 EPS>0、20日均額≥2千萬。
- 前10個交易日最高高點（同高取最近一次）的收盤，較該高點20個交易日前上漲至少20%；訊號低點較該高點回檔5%～25%，當日最高價仍低於該高點。
- 訊號棒下影≥振幅50%、實體絕對值≤40%、收盤在振幅上方30%，成交量≤訊號日前20日均量0.6倍。可接受小紅／小黑實體，不要求跌破原分支的前五日支撐。
- 訊號當日只標「等待隔日轉強」。僅下一個市場交易日收紅、實體≥振幅50%、收盤在振幅上方30%且高於訊號高點，才能標「隔日轉強觀察」。隔日僅盤中越過、收盤未過，或數天後才越過，都不補認。停牌／缺日不把復牌後第一根K視為隔日。
- 訊號高低點固定；轉強後至訊號後第3個交易日追蹤。低點觸及訊號低點、收盤回到訊號高點以下、趨勢／RS不符或逾期即終止；後續另有全新合格長下影時，可建立新的獨立觀察。
- RS採各掃描日當時值；跟蹤日可辨識先前K棒形態，但不回寫訊號日是否已通過RS。每日判斷只使用截至當日的資料。
- `pending` 和 `turned` 均為 waiting，不提供委託價、不配置部位、不通過「強哥可執行」組合條件。結構風險以當日收盤至訊號低點計算，超過8%保留提示；原買點、大盤60日線與帳戶限制照原流程。
- 量縮不直接解讀為惜售；處置、分盤撮合與交易限制仍須核對。

### 使用方式

在「今日決策中心」按「縮量長下影（提前觀察）」快捷鈕，或選強哥＋趨勢持有，再切到「縮量長下影」檢視。也可開啟：

`http://localhost:5173/daily-decision?gate=lin_bojin&view=pullback_shadow`

表格顯示訊號日、固定高低點、下影比例、量比、隔日狀態與結構風險；Excel、Agent研究事實及原日報文字也包含觀察資料。產生／預覽日報測試不會發送LINE。此次不新增自動下單或排程。

### 歷史形態驗證

預先固定樣本為1815、2317、2330、2383、2454、3017、3324、3443、4979、6442、6781、7717。以2026-01-01～2026-12-11本機歷史資料逐日重播：共2,698檔日、15次合格觀察，其中6次隔日轉強、9次未成立或失效。這是形態／流程驗證，並非交易回測或交易勝率；沒有為了讓7717通過而在驗證後調整門檻。

| 股票 | 訊號日 | 後續結果 |
| --- | --- | --- |
| 7717 萊德光電-KY | 2026-12-07 | 當日等待，12/08隔日轉強；高665／低600固定，12/11已到期。12/10原本的等待739頸線突破仍保留 |
| 2317 鴻海 | 2026-05-22 | 05/25（下一市場交易日）轉強；保留原等待型態 |
| 3017 奇鋐 | 2026-02-11 | 下一市場交易日02/23未轉強；不以02/26的後來突破補認 |

7717在12/07、12/08的結構風險分別為9.09%、13.67%，均顯示超過8%參考上限；兩日大盤也低於60日線，配置維持0。全部樣本比對原策略結果改變0次，新觀察分支配置0次。

在 `stockselect/backend/` 執行以下指令可唯讀重播並更新本機JSON報告與測試案例，不寫入行情、歷史訊號、交易帳或推播：

```powershell
.\.venv\Scripts\python.exe -X utf8 validate_pullback_shadow.py --from 2026-01-01 --to 2026-12-11 --export-fixtures
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -p "test_pullback_shadow.py" -v
```

完整結果：`backend/research/pullback_shadow_validation_v1.json`；獨立模組：`backend/app/strategies/pullback_shadow.py`。報告價格會換算至各觀察日原始價座標，RS依當日全市場股票400日視窗、63/126/252根價格重算，季報只採資料庫記錄的 `available_date` 以前資料。仍有目前資料庫證券分類、歷史可得日估計與固定樣本限制，沒有樣本外有效性結論。

### 強勢股深度回檔轉強 v1

在「強哥直播研究」展開「強勢股深度回檔轉強」，即可查看最新股票觀察清單與固定期間回測。唯讀端點 `GET /api/lin-streams/deep-pullback` 僅在展開或重新掃描時讀取行情。觀察名單顯示大盤狀態，不送入正式決策、推播或持倉。RS 快照若與行情日期不一致就停止掃描。

- 取最近 61 至 150 根還原日 K。訊號日 RS 至少 90、當日已可取得的最新一季 EPS 大於零，近 20 日均成交額至少 2,000 萬元。前日收盤比截至前日的 20 根最高價低 15% 至 35%。
- 最近兩根的最低價距既有支撐 3% 以內，今日收盤守住支撐並上漲。支撐來自前兩根之前已確認的日線前低、曾收盤突破的波段前高或已完成週線前低。日線轉折左右各看兩根，週線各一週，排除觸及當週。
- 今日需符合紅 K、下影占振幅至少 40%、量不超過此前五日均量的 80%、突破下降線其中一項。無須先站上月線。
- 對照組為強哥圖卡 v5 的正 EPS 日報。單獨與合併組共用既有組合引擎及 60 日大盤門檻。每組起始 100 萬，1 股為交易單位，每日最多新增 3 檔、同業 2 檔、總持股 10 檔，單筆風險預算 0.75%、總風險 4%。同日同股取原版，其餘依 RS、分數與均額排序。實驗訊號只在離線模擬轉接原版配置引擎，固定 50 分，次日最高成交價為訊號收盤價的 105%。
- 以隔日開盤模擬，每邊滑價 0.1%、來回成本 0.6%，8% 停損，收盤低於 50 日線後隔日開盤退出，最長 60 個交易日，跳空或鎖停依成交引擎處理。勝率限已平倉且扣成本後淨獲利的比例。淨值含期末持倉。歷史股票主檔可能有存續偏誤，直播例子參與了規則設計，不能用於推估本人的績效。
- 回測時僅在本機指數缺值時，以[證交所 2026 年 8 月資料](https://www.twse.com.tw/indicesReport/MI_5MINS_HIST?date=20260801&response=html)補 8 月 18 日收盤 45,308.68。資料庫不寫入。其他日期若缺當日指數，當日禁開新倉。

從 `stockselect/backend` 執行。回測重新計算歷史 RS，全市場掃描使用 5 個工作程序。輸出檔供研究頁顯示，變更區間時可另指定 `--out` 保留舊結果。

```powershell
.\.venv\Scripts\python.exe -B -X utf8 validate_deep_pullback.py --start 2017-01-01 --end 2026-12-11 --out research/deep_pullback_v1.json
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests -p "test_deep_pullback.py" -v
```
