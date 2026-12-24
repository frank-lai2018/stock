# 台股選股系統 — 起手骨架（Python + PostgreSQL/pgvector + RAG）

## 免費籌碼組合篩選（2026-12-18）

### 主力成本線（估計）

個股 K 線預設顯示主力成本。週、月線取最後交易日，還原圖按該日還原比例換算。決策中心以原始收盤價判斷接近（±5%）、站上、向上突破及高於 5 日前。後兩者需連續有估值。勾選條件不會改寫基準績效或 LINE 訊號。

以每日買超前 15 個分點的買超量，減賣超前 15 個分點的賣超量，參考 [CMoney 的主力進出與 FIFO 說明](https://www.cmoney.com.tw/M_Table.aspx?CMenuID=M668)。[CMoney 公開圖表](https://www.cmoney.tw/forum/stock/6672?s=main-force) 實測約 80 個交易日，可能晚數日。圖表以十日明細核對，停牌日排除。以 [nStock 分點排行](https://www.nstock.tw/6672?status=9) 補最新交易日，核對分點日期、合計、股票及收盤。隔日盤中若報價已跳日，另要求分點日期與指定日期相同，且參考價等於該日收盤。公開頁面無法保證完整歷史與更新時間。需要更早的區間可匯入既有官方分點 CSV，或評估 [FinLab 歷史分點](https://finlab.finance/data/broker-branch-flow) 的帳號權限、資料單位與授權。免費版台股資料最後交易日為 2023-12-29，無法覆蓋其後的缺口。

資料全部存在 PostgreSQL。主力成本為研究估值，無法辨識實際持股，未回填歷史績效。

| 資料表 | 內容 |
| --- | --- |
| `main_force_daily` | 經行情核價的各來源每日淨股數。同日多來源保留原值，計算只取一份，依序為官方 CSV、CMoney、nStock、舊快取。網站整張乘 1,000 轉股。 |
| `main_cost_daily` | 逐檔逐日採用來源、淨股數、剩餘股數、超賣股數、連續日數及每股估計成本。 |
| `main_cost_state` | 最新有效日期、手動追蹤、摘要及近 80 個交易日待補日期。 |

從零庫存起算。淨買超按全日成交金額除成交股數入帳，淨賣超先扣最早部位，超額不放空。未計現金股利、稅費。缺日、停牌、買超日均價異常或股數變動重新累積，連續滿 20 日且有餘額才顯示成本。當日淨額入庫成功仍可能沒有成本。缺日不填零，補回後依日期重算全部已存歷史。

週一至週五 21:20 的 nightly 在通知和分點排行後更新決策候選、自選及手動追蹤股。退出候選後的 14 天內，仍嘗試補回原本缺日。超過 5% 當日未更新、歷史來源大規模失敗、連續 5 次硬錯誤或來源拒絕時，批次回傳失敗。來源日期落後會保留已核對資料並繼續下一檔。舊資料不可通過當日條件。

於 `stockselect/backend` 執行。第一次寫入自動建表。舊 SQLite 只有在指定匯入時才會唯讀開啟。

```powershell
# 每日重試，包含補缺日
.\.venv\Scripts\python.exe update_main_cost.py
# 不連外，從 PostgreSQL 重建本次更新範圍
.\.venv\Scripts\python.exe update_main_cost.py --offline
# 重抓歷史並加入每晚追蹤
.\.venv\Scripts\python.exe update_main_cost.py --stocks 6672 --force
# 僅有舊檔時使用，按原始行情重新核價和計算
.\.venv\Scripts\python.exe update_main_cost.py --import-sqlite .local\main_cost.sqlite3
```

### 先收集個股分點排行（本機試抓）

在專案根目錄手動執行，先確認本機已更新當日行情。

```powershell
.\stockselect\backend\.venv\Scripts\python.exe fetch_broker_rankings.py 2330 6672 4979 3265 2383
```

此工具逐檔讀取 [nStock 公開個股分點頁](https://www.nstock.tw/2330?status=9) 的最新單日排行，不需 API Key。這是網頁資料，格式可能變動，未驗證歷史回補或大量自動抓取。限本機研究，請遵守[來源使用條款](https://www.nstock.tw/app/user-agreement)，勿轉載。未加入夜間排程。

使用股票代號、最新行情日、分點更新月日、收盤價與本機比對。買超和賣超各需 15 筆，另核對分點代號、名次、買賣張數與兩側合計。任一項異常就略過該檔並回報失敗。輸出至 `stockselect/backend/.local/broker_rankings/nstock/交易日/`，檔名包含股票代號和內容摘要，相同內容保留原取得時間。

排行含鉅額交易，單位為張，可能出現 0 張仍有均價。檢視 CSV 時請將分點代號當文字並保留大小寫。未上榜分點的交易量未知，不能據此計算全市場分點家數差。資料與下方官方完整日報隔離，不會啟動吃貨／倒貨篩選或計算持倉成本。

### 免費券商分點CSV與吃貨／倒貨判讀（2026-12-19）

今日決策中心的「組合與基本面」新增「主力吃貨跡象」及「避開主力倒貨」兩個組合條件，並提供可展開的「券商分點・免費官方CSV匯入」。免費官方來源是[上市買賣日報表](https://bsr.twse.com.tw/bshtm/bsWelcome.aspx)及[上櫃買賣日報表](https://www.tpex.org.tw/zh-tw/mainboard/trading/info/brokerBS.html)，兩者需逐檔驗證碼並主要提供當日資料。目前採人工下載後自動匯入分析，未接入全自動夜間下載。實測FinMind分點需Sponsor方案，其他公開網站遇到拒絕／空回應，未將其列為穩定免費API。

匯入共用市場資料須管理員登入，指定股票、資料日期、市場並選擇官方UTF-8／Big5完整CSV。會校驗已知日期／股票標頭、序號重複、數值、整表買賣股數相等，以及與行情成交股數的比例95%～105%。支援左右併排明細，保留分點代號大小寫並加總同分點不同成交價。檔案缺標頭日期時以管理員指定的日期登記，仍須通過行情成交量核對，不應任意改日期。

計算前15大淨買超股數合計減前15大淨賣超絕對股數合計，以及淨買超分點數減淨賣超分點數。差額正、家數差負標示「吃貨跡象」，反向標示「倒貨跡象」，其餘中性。這是明確定義的實驗訊號，非特定主力身分確認，未宣稱複製CMoney完整算法。未匯入或日期不同的股票不通過兩項條件，「缺資料」不會視為沒有倒貨。

原始CSV、SHA256、取得時間及版本存於已忽略的 `stockselect/backend/.local/broker_flow/`，重複匯入相同檔案重用原紀錄，修訂版本另存。只供目前選股，未將事後匯入資料用於歷史回測。完整欄位檢視及組合原因可查看日期與判讀。匯入後即重新查詢，無需重掃價量快取。

本機CLI也可執行 `stockselect/backend/.venv/Scripts/python.exe import_broker_flow.py 官方檔案.csv --stock 2330 --date 2026-12-18 --market twse`。後端讀取為 `GET /api/broker-flow/status`，寫入為需管理員權限的 `POST /api/broker-flow/import`。資料為市場資訊，不涉及交易帳或LINE通知。

今日決策中心可勾選投信積極布局（5日淨買超股數／5日成交股數≥3%）、外資近5日至少3日買超、外資與投信5日均淨買超、借券賣出餘額5日下降、當沖占比<40%、融資餘額5日增幅<10%、近4期千張比例增加且5張以下戶數減少、今日扣當沖量≥前20日扣當沖均量1.5倍。支持全部／任一符合，沿用主買點與部位限制，無額外加分。八項皆為未驗證研究條件，預設不勾選。

借券與融資5日變化比較當日與5交易日前，需6日完整資料，分母0不通過。有效量為成交股數減當沖成交股數，並非主力買盤。集保小戶為TDCC第1～2級（5張以下，含零股），五期完整分級、相鄰不超過10日、最新不超過14日，並以本次取得時點篩選。所有日資料以市場交易日對齊，缺漏或無效值不通過。

新增 `update_market_activity.py`，使用TWSE TWT93U／TWTB4U、TPEx margin/sbl／intraday/stat（Daily）取得全市場免費資料，寫入 `stock_market_activity`（單位為股）。nightly的 `market_activity` 工作在daily後執行，重抓近3交易日以納入當沖修訂。原始回應與取得時間存於已忽略的 `stockselect/backend/.local/market_activity/`。可用 `python update_market_activity.py --start 2026-11-09 --end 2026-12-18` 首次回補，連線沿用 `DATABASE_URL` 或 `--dsn`。資料表由更新程式建立，不需要修改原行情表。

新表為最新修訂版本。回補時保存的取得時間不冒充歷史公告時間，目前八項只接入即時組合查詢，尚未納入歷史回測。當沖占比為當沖成交股數／成交股數，當日資料可能延遲並於T+2前修訂，欠缺時顯示原因，不以0填補。

## 2026-10 決策與維運更新

- 今日決策中心「重新計算」會送出 `force=true`，跳過五分鐘記憶體快取與 nightly 已保存掃描，以目前資料庫重新掃描並更新快取。一般開頁、條件變更仍可使用快取；重新掃描不下載行情、不刷新物化視圖，也不改寫每日歷史。畫面顯示重新掃描中、完成時間與結果提示。

- 2026-10-31：今日決策中心新增「驗證與交易履歷」。可手動更新強哥／趨勢持有60日的連續模擬帳戶（只納入同版本且開盤前已保存的前向快照）、追加既有交易的策略版本／訊號／停損與出場原因，依FIFO買批歸因已實現損益，並以股票及日期診斷已保存的歷史選股條件。
- 官方處置、一般業季財報及月營收可在工作台手動同步，原始版本追加保存於 backend/.local/strategy_lab/audit.sqlite3，重跑同一來源內容不重複；觀測日與人工核對的實際公告時間分開，不回填虛構的歷史公告。處置期間附於候選股票，缺少完整交易限制資料時保持未知。週日 Windows 排程未變更，Agent 仍僅手動啟動。

- 今日決策中心 → 策略研究 →「同版本策略研究」可自訂「訊號起日／訊號截止日」，再按「重跑同版本研究」。起日預設 2024-07-01，截止日留空採最新可完整結算的訊號日；截止日只限制新訊號，出場仍使用後續行情結算至資料庫最新日。日期不可顛倒、無效或晚於台灣今天。後端以獨立程序執行 `backtest_decision_center.py --start ... --end ...`（未指定截止日則不帶 --end），100萬元、允許零股，不使用瀏覽器的臨時篩選。日期保存於工作狀態及報告的 `research_request`，頁面分別顯示指定期間、實際訊號期間及結算日，重新開啟會帶回已保存的日期。顯示各階段進度，完成後自動重新讀取；關閉頁面或 API reload 不會主動停止工作。跨分頁、命令列及 nightly Walk-forward 共用防重鎖，失敗或版本變動時保留原報告。狀態與日誌在 `stockselect/backend/.local/decision_research/`；開頁與「重新讀取」不會重跑，這個按鈕也不會發 LINE 或執行 Walk-forward。
- 今日決策與歷史 GET 只讀資料；修改畫面條件不再寫入訊號或執行結算。nightly 負責保存與結算，`settled_as_of` 讓同交易日已結算的 pending 直接略過。掃描依行情日及程式指紋保存，同日重跑可重用。
- 首頁「資料與夜間更新狀態」顯示資料日期、低頻資料當期涵蓋檔數、執行狀態、各步耗時與錯誤摘要。`/api/health` 為服務存活檢查，`/api/health/data` 為資料健康檢查（快取30秒、查詢只讀）。排程紀錄在 `stockselect/backend/.local/pipeline.sqlite3`，不依賴 PostgreSQL 可用性。
- 原始規則與 W 底測右底停止配置新部位，保留候選與歷史研究。其他策略標記「研究中」，尚無任何策略宣稱通過樣本外驗證。
- 今日決策可切換「模型基準」與「個人配置」。模型每天獨立使用100萬元淨值與現金、無持股、允許零股；不是連續投資組合。個人配置採交易帳持股及資金限制，nightly保存的個人快照使用當次預設資金設定，不等於券商真實餘額。兩者存在 `decision_capture`，相同資料日與版本不覆寫；歷史分頁並列比較。2026-10-24之前補建的紀錄標記歷史基準，不算真正前向紀錄。
- Walk-forward 預設訓練252交易日、隔離60日、測試63日；只從訓練期已結算至少10筆且正Sharpe的策略選擇，否則持有現金。每折獨立帳戶，期末估值並扣清倉成本；多頭／盤整／空頭僅依當日指數與均線分類。報告為歷史滾動驗證，仍有存活者偏差、推估公告日及歷史修訂限制。重工作排週日，當週成功後略過，讀取頁面不啟動研究。

部署或另一台機器第一次更新時，以維護帳號設定環境變數 `DATABASE_URL`，執行：

```powershell
cd stockselect/backend
python -m pip install -r requirements-test.txt
python prepare_decision_storage.py
python optimize_database.py --apply --rebuild
```

`prepare_decision_storage.py` 會依 backend/.env 的 API 角色授予新表 SELECT；API 本身無需建表權限。優化工具以 CONCURRENTLY 建索引，再把新快照建在旁表；新舊逐列比對相同才切換，保留原權限及舊快照供回復，差異或鎖逾時則保留原快照。量測報告在 backend/.local/database_optimization.json。不要在 nightly 正更新同一批資料時執行重建。

日常仍執行原本的 `nightly.py`。手動研究與修訂後重算尚未完成訊號：

```powershell
# 在 repo 根目錄：只執行滾動驗證，不發通知、不刷新快照
python nightly.py --only walkforward --skip-refresh
# 在 backend 目錄：重新掃描與重播 pending；既有決策快照保持原樣
python capture_daily_decisions.py --force
```

服務需重新載入新版程式；首次全市場研究要等週日或手動執行完成後，策略研究頁才會顯示同版本報告。既有舊版報告會標示過期，不拿來當新版結果。臨時休市公告可補進 backend/market_closures.json（含官方來源），健康 GET 只讀本機休市表，不在請求中抓網頁。

> 對應 [skill_gap_checklist.md](../skill_gap_checklist.md) 第 1～2 項、[stock_screener.md](../stock_screener.md) 第 0～3 期。
> 目的：**最小但正確**地把「抓資料 → 入庫 → RAG 報告」跑通。先求正確（還原價、point-in-time、發布時間），不求完整。

## 這個骨架有什麼
| 檔案 | 做什麼 | 對應 checklist |
|---|---|---|
| `schema.sql` | 建 PostgreSQL 表（含 pgvector） | #2 |
| `fetch_finmind.py` | FinMind 抓 2330 還原日K + 月營收 + 三大法人 → 入庫 | #1 Python |
| `rag_news.py` | 新聞文本 → embedding → pgvector 相似度檢索 → LLM 生成「為什麼選它」報告 | #2 RAG |
| `technical_signals.py` | 從 price_daily 算技術面訊號（均線排列/黃金叉/三線聚攏/帶量突破/量價/K棒型態） | 技術面選股 |

## 前置需求
1. **Python 3.10+**
2. **PostgreSQL 14+ 並安裝 pgvector 擴充**（`CREATE EXTENSION vector;` 要能成功）
3. **FinMind token**：到 https://finmindtrade.com 註冊取得（免費方案即可起步）
4. **OpenAI API key**：embeddings 用 `text-embedding-3-small`（之後可換 Claude/Voyage/本地模型）

## 安裝與設定
```bash
cd stock_screener_starter
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # 然後填入這台電腦的資料夾路徑 / 連線字串 / token；改完用 python stock_paths.py 檢查
```

## 執行順序
```bash
# 1) 建表（擇一）
psql "$DATABASE_URL" -f schema.sql
#    或者：python fetch_finmind.py 會在開頭自動套用 schema.sql

# 2) 抓資料入庫（預設 2330 台積電，近 2 年）
python fetch_finmind.py --stock 2330 --start 2024-01-01

# 3) 算技術面訊號（純 pandas；K棒型態需 TA-Lib，沒裝會自動略過）
python technical_signals.py                       # 掃所有股票，列出最新一天觸發的訊號
python technical_signals.py --stock 2330 --history  # 看單檔最近 20 天訊號

# 4) 跑 RAG（無新聞時會自動塞幾筆示範新聞）
python rag_news.py --stock 2330 --q "台積電最近的基本面與法人動向如何？"
```

> 註：`technical_signals.py` 目前只會掃你已抓進 `price_daily` 的股票（先只有 2330）。多抓幾檔（`fetch_finmind.py --stock XXXX`）後，它就會跨股掃描、列出當天觸發訊號的清單——這就是「技術面抓時機」那層的雛形。

## ⚠️ 誠實提醒（給學習用，非生產級）
- **FinMind 的方法名/欄位可能隨版本變動** —— 跑不動時對照官方文件 https://finmind.github.io/ 調整。
- **月營收的 `announce_date` 是近似值**（以次月 10 日估）；認真回測要用實際公告日，否則前視偏差。
- **新聞 `published_at` 一定要存**：回測檢索時只能用「當下已發布」的新聞，否則偷看未來。
- 這是**研究/原型**用的 Python 版；正式服務層你會用 Spring AI（見 [stock_screener.md](../stock_screener.md) 技術選型）。


---

# 📥 資料下載 SOP（CSV 落地版）

把全市場「股價」與「基本面」抓成 CSV，存到本機的資料根目錄。位置由根目錄 `.env` 的 `STOCK_DATA_DIR` 決定，沒設定就是 `H:\data`，以下也以它為例。這條線**不依賴 PostgreSQL**，純抓檔，之後要入庫或用 DuckDB/pandas 讀都行。

## 下載工具一覽
| 檔案 | 用途 | 來源 / 認證 |
|---|---|---|
| `fetch_stock_codes.py` | 全市場代碼+名稱+市場別+上市櫃日期 → Excel | TWSE ISIN，免認證 |
| `batch_download.py` | 批次抓**股價**（上市/上櫃自動分流、依上市日定起點）| TWSE/TPEx，免認證 |
| `download_twse_csv.py` / `download_tpex_csv.py` | 單檔股價下載器（上市 / 上櫃）| TWSE/TPEx，免認證 |
| `batch_fundamentals.py` | 批次抓 **FinMind 個股資料集**（10 種，見步驟 2）| FinMind，**需 token** |
| `fetch_fundamentals.py` | 單檔 FinMind 資料集下載器（`--datasets` 選）| FinMind，**需 token** |
| `fetch_index.py` | 大盤指數（TAIEX 加權報酬指數）| FinMind，**需 token** |
| `fetch_corp_actions.py` | 上市櫃官方**除權息／減資／面額變更／ETF 分割**參考價（全市場、按日期區間，每天 9 個請求）→ `CorpActions\corp_actions.csv` + `corp_action` 表；還原價的主要來源。另存持有人股數倍數 `share_ratio`（配股、減資、分割），主動 ETF 換算持股用；上市的配股／減資逐筆查詳細資料（2025 年起） | TWSE/TPEx，免認證 |
| `build_adjusted_price.py` | 用原始日K + 官方事件（FinMind 股利／減資只當後備）算**還原股價**（純本機運算）| 無（讀本機 CSV）|
| `update_prices.py` | **更新指定交易日**全市場股價，併入各股月檔（2 個請求）| TWSE/TPEx，免認證 |
| `update_month_prices.py` | **檢查/補齊指定月份**月檔，殘缺就整月重抓覆蓋 | TWSE/TPEx，免認證 |
| `load_to_db.py` | 讀 CSV **入庫 PostgreSQL**（正規化 + 算 available_date + upsert；支援 `--since` 增量，還原因子有變的股票自動整段重灌）| 本機 CSV → DB |
| `daily_update.py` | **每日一鍵**（6 步）：update_prices → fetch_corp_actions → build_adjusted_price → load_to_db --since → update_chips → fetch_price_index | 綜合（收盤後跑）|
| `update_chips.py` | **by-date 全市場**法人/融資/PER/**外資持股** 直接入庫 + 存原始快照（取代 FinMind 逐檔）| TWSE/TPEx，免認證 |
| `update_revenue.py` | **by-date 全市場**月營收 → `monthly_revenue`（官方 OpenAPI，正確營收月）| TWSE/TPEx OpenAPI，免認證 |
| `fetch_price_index.py` | **by-month**大盤(價格)/櫃買指數 → `market_index`（TWSE FMTQIK + TPEx tradingIndex）| TWSE/TPEx，免認證 |
| `update_fundamentals.py` | **低頻**財報/EPS/股利/減資更新：串 `fetch_fundamentals → load_to_db`（季/年跑；preset：quarterly/dividend/revenue/capreduction/all）| FinMind，**需 token** |
| `update_holderdist.py` | **by-date 全市場**集保戶股權分散（千張/400張大戶）→ `shareholding_dist`（每週）| TDCC opendata，免 token |
| `nightly.py` | **排程大腦**：每晚跑這一支，依當天日期自動判斷該跑哪些更新（狀態檔防重）| 綜合（每晚固定跑）|
| `stockselect/backend/capture_daily_decisions.py` | 刷新快照後保存今日突破／裸 K 候選，並結算到期觀察，累積分數區間勝率與期望 R | PostgreSQL 本機運算 |

> 需求：`pip install pandas lxml openpyxl`（下載器本身純標準庫，代碼清單 / 批次驅動 / 基本面 / 還原才需要這些）；入庫另需 `pip install psycopg2-binary`。

> **資料更新管道**：① 每日的價量與籌碼（股價/法人/融資/PER/外資持股/大盤·櫃買指數）走**證交所 by-date**（`daily_update.py`，快、免 token）；② 月營收走**官方 OpenAPI by-date**（`update_revenue.py`）；③ 集保股權分散走 **TDCC opendata by-date**（`update_holderdist.py`）；④ 低頻的財報/EPS/股利/減資走 **FinMind 逐檔**（`update_fundamentals.py`）。

> **🌙 日常操作＝每晚一條 `nightly.py`**（或設排程全自動）。它會自動幫「今天」跑 `daily_update`（含股價/籌碼/外資/指數）＋集保＋月營收＋刷新選股視圖；股利只在 **5~8 月週六/日**自動跑。**只有連續多天沒跑、資料出現斷洞時**，才需對漏掉的交易日各跑一次 `daily_update.py --date YYYY-MM-DD` 補洞（休市日跑了會自動跳過）。
> **FinMind 自動限流**：`fetch_fundamentals.py` 內建滑動視窗限流，預設**每小時最多 550 次**（帳號額度 600/hr，留 50 次緩衝），達上限自動暫停等視窗釋放，不會撞 402——可一行跑到底、無人值守（`--max-per-hour` 或環境變數 `FINMIND_MAX_PER_HOUR` 可調，0=不限）。用量寫在 `finmind_rate_state.json`，**跨行程共用**：nightly 連續起多支子行程（dividend、capreduction…）會共用同一份額度，不會各自重新計數而合計超額。`batch_/update_fundamentals` 皆沿用。

## 輸出結構
```
H:\data\
├─ <股號>\
│  ├─ <股號>_YYYYMM.csv            股價（每檔每月一個 CSV，原始價）
│  └─ <股號>_adj.csv               還原股價（build_adjusted_price.py 產出）
├─ <股號>.txt                      該檔「沒抓到資料」的月份清單（參考用）
├─ Index\TAIEX.csv                 大盤加權報酬指數
├─ Chips\<日期>\                   每日全市場籌碼/估值原始快照（update_chips.py 存，備份/稽核）
│  ├─ TWSE_T86.csv / TWSE_MI_MARGN.csv / TWSE_BWIBBU.csv     上市法人/融資/PER（Big5）
│  └─ TPEX_inst.json / TPEX_margin.json / TPEX_per_openapi.json  上櫃法人/融資/PER
├─ Holders\                        集保戶股權分散原始快照（update_holderdist.py --raw-root 存）
│  └─ tdcc_holderdist_YYYYMMDD.csv 每週一份（TDCC opendata 全市場）
└─ Fundamentals\<股號>\            FinMind 個股資料（不只基本面，含籌碼/估值）
   ├─ <股號>_revenue.csv           月營收（含 月增率% / 年增率%）
   ├─ <股號>_financials.csv        綜合損益表（EPS / 毛利率% / 營業利益率%）
   ├─ <股號>_balance.csv           資產負債表     ├─ <股號>_cashflow.csv   現金流量表
   ├─ <股號>_dividend.csv          股利政策       ├─ <股號>_per.csv        每日 PE/PB/殖利率
   ├─ <股號>_institutional.csv     三大法人淨額   ├─ <股號>_margin.csv     融資融券
   ├─ <股號>_shareholding.csv      外資持股 + 發行股數
   └─ <股號>_capreduction.csv      減資參考價（還原用）
```

## 標準流程

### 步驟 0：抓全市場代碼清單
```bash
python fetch_stock_codes.py --out 台股股票代碼NEW.xlsx            # 只含普通股（同舊行為）
python fetch_stock_codes.py --type all --out 台股股票代碼NEW.xlsx  # 普通股 + ETF（見下方 ETF 回補）
```
產出欄位：股票代碼、中文名稱、市場別、上市櫃日期、產業別、**證券類別**（stock/etf）。
`--type` 可選 `stock`(預設) / `etf` / `all`。ETF 用「分類標題列」辨識，穩定不靠猜 CFICode。

### 步驟 1：抓股價（免 token）
```bash
python batch_download.py --xlsx 台股股票代碼NEW.xlsx --limit 5     # 先小測
python batch_download.py --xlsx 台股股票代碼NEW.xlsx               # 全跑
```
- 每檔起抓月份 = `max(上市櫃日期月份, floor)`；floor：上市=`--start`(預設 2010-01)、上櫃=`--start-otc`(預設 1994-01)。
- 全市場很慢（~1900 檔），可中途停、重跑自動跳過已下載月份。

### 步驟 1.5：ETF 回補（一次性；每日之後自動接續）
ETF 的價量走現有「按日全市場」管線（TWSE MI_INDEX / TPEx EW 本就含 ETF），只需一次性把歷史補齊、
把 ETF 併入 `stock` 主檔。三大法人 / 融資 / 集保大戶也一併涵蓋；基本面（EPS/財報/營收）ETF 無此資料。
```bash
# ① 既有 DB 加欄位（區分 stock / etf）
psql -U frank -d twstock -c "ALTER TABLE stock ADD COLUMN IF NOT EXISTS security_type VARCHAR(8) DEFAULT 'stock';"

# ② 產出主檔(含ETF) + ETF 代碼清單
python fetch_stock_codes.py --type all --out 台股股票代碼NEW.xlsx
python fetch_stock_codes.py --type etf --out 台股ETF代碼.xlsx --codes-out etf_codes.txt

# ③ 回補歷史日K：依上市日、分市場自動分流（上市 floor 2010-01，與股票一致）
python batch_download.py --xlsx 台股ETF代碼.xlsx                 # 上櫃也要 2010-01 → 加 --start-otc 2010-01
#   先測水溫：python batch_download.py --xlsx 台股ETF代碼.xlsx --limit 3

# ④ 建還原價（ETF 暫無配息 → adj=原始價；配息還原見未來 Phase 3）
python build_adjusted_price.py --codes-file etf_codes.txt

# ⑤ 入庫（stock 主檔含 ETF + ETF 的 price_daily）
python load_to_db.py --xlsx 台股股票代碼NEW.xlsx --codes-file etf_codes.txt --tables stock,price_daily

# ⑥ 重建選股視圖（ETF 納入快照）
psql -U frank -d twstock -f stockselect\sql\mv_stock_snapshot.sql
```
- 之後**每日更新自動接續**：ETF 資料夾已存在，`nightly.py` / `update_prices.py` 預設模式就會更新；
  主檔用 `--type all` 版 xlsx，`daily_update` 的入庫也會含 ETF。
- 新工具旗標：`fetch_stock_codes --type/--codes-out`；`download_twse_csv / download_tpex_csv / build_adjusted_price / load_to_db --codes-file`。

### 步驟 2：抓 FinMind 個股資料（需 token）
10 個資料集（`--datasets` 選，預設全部）：`revenue, financials, balance, cashflow, dividend, institutional, margin, per, shareholding, capreduction`。
```bash
# 確認 token 被讀到：跑這行若沒出現「⚠️ 未提供 token」就 OK
python batch_fundamentals.py --xlsx 台股股票代碼NEW.xlsx --limit 3 --delay 6

# 建議先挑重點（省額度）
python batch_fundamentals.py --xlsx 台股股票代碼NEW.xlsx --datasets institutional,per,balance,dividend --delay 7

# 全部 10 個資料集（每檔 10 次 API，1970 檔≈19700 次，要分多時段跑）
python batch_fundamentals.py --xlsx 台股股票代碼NEW.xlsx --delay 7

# 之後更新
python batch_fundamentals.py --xlsx 台股股票代碼NEW.xlsx --delay 7 --refresh
```
- token：設環境變數 `FINMIND_TOKEN`（用 `setx` 設要開新終端機才生效），或 `--token 你的TOKEN`。
- 續抓是**資料集層級**：哪個 CSV 缺補哪個；撞到額度(402)自動退避，改天重跑會自動接續。
- **還原股價（`_adj`）不在這裡**：FinMind 的還原價是付費資料集，改用步驟 3 自己算。

### 步驟 2.5：抓大盤指數（需 token）
```bash
python fetch_index.py --start 2010-01-01        # → H:\data\Index\TAIEX.csv
```

### 步驟 3：算還原股價（免 token）
先抓上市櫃官方的除權息／減資／面額變更／ETF 分割參考價，再用步驟 1 的原始日K 算還原價（技術面/回測必用）：
```bash
python fetch_corp_actions.py --backfill                           # 第一次：官方表從最早可查日抓到今天（約 30 個區間請求＋270 筆上市詳細資料，約 16 分鐘）
python build_adjusted_price.py 2330                              # 單檔
python build_adjusted_price.py                                    # 掃 H:\data 下全部個股
```
- 產出 `<股號>_adj.csv`，含 `adj_open/high/low/close` 與 `cumfactor`；最新一天=原始價，往前調整。
- 事件來源以**官方表**為主（`H:\data\CorpActions\`：上市除權息 92/05 起、上櫃 96/12 起；減資上市 100 年、上櫃 102 年起；
  面額變更、ETF 分割／反分割），含季配息、ETF 配息、大比例配股、現增除權；步驟 2 的 FinMind `dividend.csv`／`capreduction.csv`
  只補官方表涵蓋範圍之外的日子（官方表範圍內一律只信官方，避免重複、也擋掉 FinMind 的錯誤資料）。
- 沒有事件的股票 `adj=原始`（因子=1）。成交量沒有還原（分割／配股前後的量能不可直接比）。

### 步驟 4：每日更新（收盤後跑，最省）
歷史抓完後，每天只要更新當天即可——用「當日全市場」端點，**2 個請求**更新整個市場：
```bash
python update_prices.py                       # 更新「今天」→ H:\data
python update_prices.py --date 2026-07-03     # 指定某交易日
```
- 只更新**已下載過**（有資料夾）的個股；`--all` 才會連新股/ETF 一起建檔。
- 上市走 TWSE MI_INDEX、上櫃走 TPEx（自動換算成 張/千元 對齊月檔）；當天那列**併入** `<股號>_YYYYMM.csv`，依日期去重排序，可重跑。
- 更新完記得重跑 `build_adjusted_price.py` 讓還原價含最新日。非交易日會自動略過。
- 若某月是在**月中**下載的（月檔只到當時、之後交易日缺漏），用 `python update_month_prices.py 2026-07` 逐檔比對「月檔最大日 vs 該月最後交易日」，殘缺就整月重抓覆蓋（先 `--dry-run` 看缺哪些）。

### 步驟 5：入庫（CSV → PostgreSQL）
把前面所有 CSV 讀進 PostgreSQL 供 SQL 選股/回測。**前四步純 CSV、不碰 DB，這步才用到資料庫。**

前置：先建 database 並套用**核心表** schema（`schema_rag.sql` 是新聞向量，需先裝 pgvector，等做 RAG 再跑）：
```bash
psql -U postgres -c "CREATE DATABASE twstock ENCODING 'UTF8';"
psql -U postgres -d twstock -f schema.sql
```
連線字串擇一：設環境變數 `DATABASE_URL`，或每次帶 `--dsn`。

**全量載入**（第一次；可重跑，靠 `ON CONFLICT DO UPDATE` upsert）：
```bash
python load_to_db.py --dry-run                       # 先不連 DB，只驗證讀檔/轉換（印各表列數+樣本）
python load_to_db.py --dsn "postgresql://postgres:pwd@localhost:5432/twstock"
python load_to_db.py --dsn "..." --codes 2330,5483   # 只灌指定幾檔（測試）
python load_to_db.py --dsn "..." --tables price_daily,monthly_revenue   # 只灌指定表
```
- 股價讀 `<股號>_adj.csv`（**還原檔**，不是原始月檔）→ 務必先跑完步驟 3；同一列同時存原始 OHLC、`volume`、`amount` 與還原 `adj_*` + `adj_factor`。
- 上櫃**成交量張→股、成交金額千元→元**（皆 ×1000）正規化；月營收/財報自動算 `available_date`（防前視）。

**增量載入**（每日同步，`--since`）：只 upsert 日期 >= 指定日的資料列，DB 寫入量大減。
```bash
python load_to_db.py --dsn "..." --since 2026-07-11
```
- 時序表依各自日期欄過濾（`price_daily`/`inst_trades`… 用 `trade_date`、`monthly_revenue` 用 `revenue_month`、財報用 `period_date`、`dividend` 用 `announce_date`）；維度表 `stock` 不受限、永遠全載（外鍵母表）。
- **`price_daily` 例外**：還原價是後復權，遇到新的除權息／減資／分割，事件日之前的還原價**全部**會變。`--since` 會先比對
  DB 與 CSV 在 since 之前的「列數＋還原因子加總」，不一致的股票整段重灌（沒有這道，舊列會停在舊因子，事件日斷一截——
  115/06 下旬到 09/27 的除權息就是這樣沒還原）。
- 仍會**讀完**所有 CSV，只是少 upsert：`--since` 省的是 DB 寫入不是讀檔；要更快可再加 `--codes` / `--tables` 縮範圍。

**每日一條龍**（收盤後）：上面步驟已包成一支 **`daily_update.py`**，跑一行即可：
```bash
python daily_update.py --dsn "postgresql://frank:pwd@localhost:5432/twstock"  # 股價+籌碼全更新
python daily_update.py --date 2026-07-11 --dsn "..."   # 指定交易日
python daily_update.py --date 2026-07-11 --dry-run     # 步驟 1~3 照做；入庫只驗證不寫 DB
python daily_update.py --skip-load                     # 只更新 CSV（不寫 DB；籌碼仍存快照）
python daily_update.py --skip-corp --dsn "..."         # 略過官方除權息/減資/分割（用上次抓到的＋FinMind 後備）
python daily_update.py --skip-chips --dsn "..."        # 略過法人/融資/PER/外資
python daily_update.py --skip-index --dsn "..."        # 略過大盤/櫃買指數
python daily_update.py --only 2330 5483 --dsn "..."    # 只跑幾檔股價（測試/補單檔）
```
它依序做（順序不可顛倒）：
1. `update_prices.run` 抓當天全市場股價 → 併入各股月檔，**回傳當天有更新的股號**；
2. `fetch_corp_actions.run` 抓官方**除權息／減資／面額變更／ETF 分割**（從上次抓到的日期往回 10 天到今天，9 個請求；失敗不中斷，當天改用 FinMind 後備、下次自動補）；
3. 只對「有更新的股」重算 `_adj.csv`（含最新日，效率比全掃高）；
4. `load_to_db --since <日>` 把當天股價 upsert 進 DB（預設只灌 `price_daily`）；**還原因子有變的股票自動整段重灌**；
5. `update_chips --date <日>` by-date 抓全市場**法人/融資/PER/外資持股** 直接入庫 + 存原始快照；
6. `fetch_price_index --start <當月>` 抓**大盤(價格)/櫃買指數**併入 CSV → 入庫 `market_index`（TWSE/TPEx）。
> ⚠️ 為什麼 1→2→3→4 不可顛倒：跳過第 3 步，`load_to_db` 讀不到當天的還原價，`price_daily` 就缺這一天；第 2 步要在第 3 步前，當天的除權息才用官方數字還原。非交易日第 1 步回空 → 自動跳過後續。
> 連線：設環境變數 `DATABASE_URL` 或帶 `--dsn`（`--dry-run` / `--skip-load` 不需要；此時 step 5/6 只存快照/CSV 不寫 DB）。
> 💡 **平常不用手動跑 daily_update**——它已包在 `nightly.py`（見步驟 7），每晚一條就好；`daily_update --date` 只在補歷史斷洞時用。

### 步驟 6：籌碼 / 估值 / 營收 / 財報的定期更新
`daily_update.py` 顧每日資料（股價 + 法人/融資/PER/外資 + 大盤/櫃買指數）。其餘低頻基本面依頻率各有工具：

**① 法人 / 融資 / PER（每日）— `update_chips.py`**
by-date 抓證交所/櫃買當日全市場，直接入庫 `inst_trades` / `margin_trading` / `valuation_daily`，並存原始快照到 `H:\data\Chips\<日期>\`。**已內含在 `daily_update.py` step 4**；要單獨跑或回補：
```bash
python update_chips.py --date 2026-07-09 --dsn "..."                 # 單日
python update_chips.py --start 2026-07-06 --end 2026-07-09 --dsn "..." # 回補區間（非交易日自動略過）
python update_chips.py --date 2026-07-09 --dry-run                    # 不寫 DB，只存快照+印筆數
```
- 單位已對齊 DB：法人=股、融資=張、PER=倍，**免換算**。只灌存在於 `stock` 表的代號（ETF 等自動過濾）。
- 上櫃 PER 走 OpenAPI（只回最新日）；回補舊日期時因日期不符會自動略過上櫃 PER（上市 PER 照抓）。

**② 月營收（每月）— `update_revenue.py`**
官方 OpenAPI 抓全市場（上市一般/金融 + 上櫃），直接 upsert `monthly_revenue`。
```bash
python update_revenue.py --dsn "..."            # 每月 11~15 號跑；間隔幾天再跑補晚申報者
python update_revenue.py --dsn "..." --dry-run  # 只印月份與筆數
```
- 用「資料年月」＝**真實營收月**（非 FinMind 的公告月）；當月營收單位仟元 → 自動 ×1000 對齊元。
- 各公司申報時間不一，單次通常涵蓋 ~1750 檔，晚申報者隔幾天重跑即補齊（upsert 可重複）。

**③ 財報 / EPS / 股利 / 減資（每季 / 每年 / 偶發）— `update_fundamentals.py`**
低頻資料沿用 FinMind 逐檔（成本可接受）；串「fetch → load」一鍵，**內建 550/hr 限流可一行跑到底**。
`--start` 之前的舊列會保留、只換掉新抓的區間（以前是整檔覆蓋：股利旺季跑完 1,511 檔 `dividend.csv` 只剩今年、季報 CSV 只剩近 6 季；DB 表是 upsert 不刪，歷史還在）：
```bash
# 季報季（2/5/8/11 月中）補最新季財報/EPS
python update_fundamentals.py --preset quarterly --start 2025-06-30 --dsn "..."
# 股利旺季（5~8 月）
python update_fundamentals.py --preset dividend --start 2026-01-01 --dsn "..."
# 減資（偶發；還原價已改用官方減資表，這裡只當後備＋更新 capital_reduction 表）
python update_fundamentals.py --preset capreduction --start 2010-01-01 --dsn "..."
python update_fundamentals.py --preset quarterly --codes 2330,2317 --start 2025-06-30 --dsn "..."  # 先測幾檔
python update_fundamentals.py --preset capreduction --codes-file remaining.txt --start 2010-01-01 --dsn "..."  # 用清單續跑
```
- `--start` 給近一年即可（只重抓/入庫近期）；需 `FINMIND_TOKEN`。preset：`quarterly`（財報+EPS）/ `dividend` / `revenue` / `capreduction`（減資）/ `all`。
- **限流**：全市場 ~1970 檔逐檔（1 檔 1 請求含全歷史），在 550/hr 下自動衝→睡→衝，約 3.5~4 小時無人值守跑完；不用再手動分時段。`--max-per-hour` 可調。
- **續跑**：`--codes-file 檔案`（每行一代碼）可只跑指定清單，用於中斷後接續。

**④ 集保戶股權分散（每週）— `update_holderdist.py`**
TDCC opendata 抓全市場「集保戶股權分散表」（免 token）→ `shareholding_dist`（持股分級 1~15；**千張大戶=level 15、400張大戶=level 12~15**）。TDCC 只回最新一週 → 每週跑一次累積。
```bash
python update_holderdist.py --dsn "..." --raw-root "H:\data\Holders"   # 抓本週入庫 + 存快照
python update_holderdist.py --dry-run                                  # 只印日期與筆數
```
查大戶持股比例：
```sql
SELECT stock_id, pct FROM shareholding_dist WHERE data_date='2026-07-03' AND level=15 ORDER BY pct DESC;      -- 千張
SELECT stock_id, sum(pct) FROM shareholding_dist WHERE data_date='2026-07-03' AND level>=12 GROUP BY stock_id; -- 400張
```
> 歷史回補：TDCC opendata 只有最新一週；FinMind 的 `TaiwanStockHoldingSharesPer` 是**付費層(backer/sponsor)限定**（免費 token 回 400），故免費無法補歷史。務實做法＝由 `nightly.py` 每晚存 `H:\data\Holders` 週快照，往後自建歷史。

**定期更新排程總表**
| 頻率 | 指令 | 更新內容 |
|---|---|---|
| 每交易日收盤 | `daily_update.py --dsn ...` | 股價 + 法人 + 融資 + PER |
| 每月 11~15 號 | `update_revenue.py --dsn ...` | 月營收（隔幾天再跑補晚申報） |
| 每週（TDCC 更新後）| `update_holderdist.py --dsn ... --raw-root H:\data\Holders` | 集保股權分散（大戶持股）|
| 2/5/8/11 月中 | `update_fundamentals.py --preset quarterly --start <近一年> --dsn ...` | 財報 / EPS |
| 股利旺季 5~8 月 | `update_fundamentals.py --preset dividend --start <年初> --dsn ...` | 股利 |
| 偶發 / 一次性 | `update_fundamentals.py --preset capreduction --start 2010-01-01 --dsn ...` | 減資 |

### 步驟 7：排程大腦（每晚一鍵，推薦）— `nightly.py`
不想自己記上表「哪天跑哪支」？**每晚固定跑 `nightly.py` 就好**，它依「今天日期」自動判斷該執行哪些工作：
```bash
python nightly.py --plan                 # 先看今天會跑哪些、為什麼（不執行）
python nightly.py --dsn "..."            # 實際執行（或設好 DATABASE_URL 後直接 python nightly.py）
python nightly.py --only quarterly --dsn "..."   # 強制單跑某工作（忽略排程/狀態檔）
python nightly.py --date 2026-08-15 --plan       # 模擬某天的排程決策


python nightly.py --dsn "postgresql://帳號:密碼@localhost:5432/twstock" #每晚跑的

```
它管理的工作與規則：

| 工作 | 何時跑 | 防重 |
|---|---|---|
| daily（股價+法人+融資+PER+外資+大盤/櫃買指數）| 每晚（呼叫 daily_update；非交易日自動跳過）| — |
| holderdist（集保股權分散/大戶）| 每晚檢查（TDCC 週資料，自動抓最新週 + 存快照）| idempotent，無新週則原地覆蓋 |
| revenue（月營收）| 每月 11~20 號 | 便宜，窗口內每晚跑以補晚申報 |
| quarterly（財報/EPS）| 4月(年報)、5/16、8/15、11/15 起 | 狀態檔記「本季已跑」，跨夜不重跑 |
| dividend（股利，重工作 ~3-4hr）| 5~8 月**只在週六/日**每週一次 | 狀態檔記「本週已跑」；平日一律略過 |
| capreduction（減資；還原價只當後備，主要用官方表）| 綁季報窗口，但**避開股利旺季 5~8 月** → 實際只在 **4 月、11 月**各跑一次 | 狀態檔記「本季已跑」，跨夜不重跑；5/8 月窗口讓給 dividend，避免兩支 ~4.5hr 重工作同晚（會拖到 ~9hr）。臨時要補：`python nightly.py --only capreduction` |
| etfnav（ETF 淨值/折溢價/規模）| 每晚固定（mis.twse 單一請求，便宜）| — |
| refresh | 以上跑完後刷新 `mv_stock_snapshot`（選股器同步最新）| `--skip-refresh` 可略過 |
| decision | refresh 成功後保存今日決策候選、結算 20 日觀察（自動執行）| 同日同策略同股票以主鍵去重 |
| line | 完整 nightly 保存決策後，發送「日線型態突破＋趨勢持有60日」LINE 摘要；必要資料失敗改發告警 | 使用 `LINE_TOKEN`、`LINE_USER_ID`；同日事件防重，休市略過正常日報。詳見 [LINE通知設定](LINE通知設定.md) |

- **狀態檔 `nightly_state.json`**（自動建立）：記錄 quarterly/dividend 這類 FinMind 逐檔的重工作「本季/本週已完成」，避免跨夜重跑；daily/revenue/holderdist 便宜則照窗口每晚跑。
- **重工作避開平日**：dividend 只在週六/日跑，平日 nightly 都是分鐘級（不會被 3-4 小時卡住）。
- 有工作失敗會以非 0 離開，方便排程器告警。
- **日常就一條**：`python nightly.py --dsn ...`（或設排程）。落後多天造成斷洞時，才對漏掉的交易日各跑 `daily_update.py --date`。

**設成每晚自動執行（Windows 工作排程器）**：先設環境變數（開新視窗才生效），再建排程：
```bat
setx DATABASE_URL "postgresql://frank:pwd@localhost:5432/twstock"
setx FINMIND_TOKEN "你的token"
schtasks /create /tn "twstock nightly" /tr "python <專案路徑>\nightly.py" /sc daily /st 20:00
```
設好環境變數後 `nightly.py` 免帶 `--dsn` 也會讀 `DATABASE_URL`；之後就完全不用管。

## 指定單檔 / 指定月份（臨時補抓）
月份用 `--start` / `--end`（`YYYY-MM`），**單月就兩個設一樣**：
```bash
# 上市
python download_twse_csv.py 2330 --start 2015-03 --end 2015-03      # 單檔單月
python download_twse_csv.py 2330 2317 1101 --start 2015-01 --end 2015-12   # 多檔區間
# 上櫃
python download_tpex_csv.py 5483 --start 2015-03 --end 2015-03

# 基本面（注意 FinMind 用 YYYY-MM-DD）
python fetch_fundamentals.py 2330 --start 2015-01-01
```
> 重抓某月 → 先刪掉該月 CSV 再跑（已存在會被跳過）。

## ⚠️ 下載相關提醒
- **TWSE 個股日成交端點只到 2010/01**；更早回傳空，屬資料源限制，非程式問題。
- **單位不同**：TWSE 股價成交股數=股、金額=元；TPEx=張、千元；FinMind 月營收=元、官方 OpenAPI 月營收=仟元（`update_revenue.py` 已 ×1000）。合併分析要換算。
- **月營收月份**：FinMind 的 `date` 欄是「公告月」（比真實營收月多一個月），`load_to_db.load_revenue` 已改用 `revenue_year`/`revenue_month` 欄組真實營收月；`update_revenue.py` 用官方「資料年月」亦為真實營收月。`available_date` = 次月 10 日。
- **回測防前視**：月營收次月 10 日才公告、財報 5/15・8/14・11/14・3/31 才公告；財報 FinMind 的 `date` 是期別日非公告日，回測請用 `available_date` 過濾。
- **技術面/回測一律用 `_adj.csv`（還原價）**，別用原始 `_YYYYMM.csv`，否則除權息日會被當成暴跌。
