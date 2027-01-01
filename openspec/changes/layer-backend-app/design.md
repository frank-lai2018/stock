# Design

## Context

動機見 proposal.md。這裡只列出影響做法的現況。

- **規則版本**：20 個規則檔案的內容和路徑會算成指紋，搬動或修改後要用 `compare_rules.py` 做完整比對並登記，每次約 1.5 小時、14 GB 記憶體。其中 19 個在 `app/`，另一個是 `backtest_decision_center.py`。
- **每晚排程**：`nightly.py` 一啟動就載入 `notification_calendar` 和 `pipeline_monitor`。這兩個模組不使用 PostgreSQL，所以資料庫故障時仍能記下失敗原因。
- **檔案位置**：13 個要搬的模組用「自己在第幾層」推算 `.local`、`research` 等資料夾。搬動後如果沒改，不會報錯，而是在新位置建立空的資料檔。LINE 的總開關和防重紀錄就存在 `.local`。
- **測試**：`stock`、`watchlist`、`active_etf`、`themes`、`drawings`、`drill`、`patterns`、`weekly` 這 8 個 router 沒有 API 測試。其他測試有 770 處用 `patch.object` 直接替換模組裡的函式。專案沒有 CI。
- **同時開發**：其他工作區也會合併到 master。

## Goals / Non-Goals

**Goals:**

- 看資料夾就知道程式負責什麼，並由自動測試維持。
- 每組 commit 都能獨立運作，出問題時能找出是哪一組造成的。
- 用同一份資料證明新舊兩版的回應、寫入結果和選股結果相同。

**Non-Goals:**

- 不改檔名、函式名稱和 SQL 內容。看到重複或可以加快的查詢只記錄，不在這次處理。
- 不改成類別或依賴注入。Python 的模組本身就只有一份，現有測試也是依模組替換函式。
- `tests/` 維持平放，`agent/` 的內部結構不動。

## Decisions

### 1. 依層分資料夾，import 只能往下

```
routers --> services --> repositories --> db.py --> PostgreSQL
   |            |
   |            +------> strategies (pure rules)
   +-------> repositories (simple reads)
```

| 程式所在 | 可以 import |
|---|---|
| `routers/` | services、repositories、strategies、`auth`、`schemas`、`config` |
| `services/` | services、repositories、strategies、`config`、`paths`、`rules_version` |
| `repositories/` | repositories、`db`、`config`、`paths` |
| `strategies/` | 只有 strategies |
| `auth.py` | repositories、`config` |
| `main.py` | 全部 |

只讀一份資料、不需要計算的 API，router 直接呼叫 repository，不另外寫一個只會轉呼叫的 service。

`app/` 裡面一律用相對 import，例如 `from ..services import growth`。`nightly.py` 和 `ai_brook` 的 `s1.py` 從專案根目錄載入 `stockselect.backend.app`，寫成 `from app.…` 會找不到模組，夜間排程就無法啟動。

考慮過依功能分資料夾，每個功能底下各有三層。但 `decision_center`、`swings` 等規則同時被很多功能使用，放在哪一個功能底下都不對，所以先依層分。

### 2. 檔案搬移對照表

檔名都不變。`services/` 只有成員多、彼此關係密切的兩群另開子資料夾。

| 位置 | 檔案 |
|---|---|
| `app/`（不搬，6 個） | `main` `config` `db` `schemas` `auth` `rules_version` |
| `strategies/`（22 個） | `breakout_rank` `consolidation` `decision_center` `diagnose` `execution` `ledger` `lin_bojin` `nison_charts` `patterns` `portfolio_sim` `price_action` `pullback_shadow` `review` `strategy_policy` `support_reclaim` `support_recovery` `swings` `target_track` `vpa` `w_bottom` `weekly_breakout` `weekly_resistance` |
| `services/decision/`（14 個） | `decision_calibration` `decision_combinations` `decision_digest` `decision_snapshots` `decision_themes` `entry_conditions` `factor_research` `growth_research` `holding_risk` `paper_account` `research_jobs` `research_results` `strategy_lab` `walk_forward` |
| `services/lin/`（11 個） | `deep_pullback` `lin_exits` `lin_familiar_watchlist` `lin_forward_board` `lin_new_watchlist` `lin_prediction_daily` `lin_predictions` `lin_screener` `lin_stream_replay` `lin_streams` `lin_weekly_warmup` |
| `services/`（15 個） | `broker_flow` `broker_tags` `brooks` `free_chip_filters` `growth` `growth_quality` `holder_data` `line_notify` `main_cost` `memory_fetch` `memory_quotes` `notification_calendar` `pipeline_health` `scan_cache` `wave_cost` |
| `repositories/`（3 個） | `filters` `main_cost_store` `pipeline_monitor` |

`auth.py` 留在根目錄，作用類似 Spring Security，所有 router 都會用到，建立帳號的指令 `python -m app.auth` 也不變。它的 SQL 移到 `repositories/users.py`。

### 3. 先一次搬完檔案，再分批拆內容

第一步只搬檔和改 import，內容不動，可以逐檔確認差異只有 import 和路徑。之後才分批拆開 router 和 service。

考慮過一邊搬一邊拆。這樣規則檔案會改很多次，每次都要重跑 1.5 小時的比對；git 也看不出檔案是搬過來的，出問題時很難追。

### 4. 不保留舊路徑

所有使用者一次改到新路徑，包括腳本、`agent/`、`ai_brook/` 和測試。

考慮過在舊位置留轉接檔。這樣會多出 65 個空殼，而且測試替換的是轉接檔裡的函式，真正執行的那份沒有被替換，測試通過也不代表正確。

### 5. 資料夾位置集中在 `app/paths.py`

新增 `BACKEND_DIR` 和 `LOCAL_DIR`，其他模組都從這裡取得，不再各自推算層數。這個檔案只用標準函式庫，並列入規則指紋的排除清單。搬檔前後列出所有位置常數，必須完全相同。

### 6. 同一個功能，三層用同樣的檔名

例如 `routers/watchlist.py` → `services/watchlist.py` → `repositories/watchlist.py`。router 只留下參數、格式檢查、權限和一次呼叫。

例外是今日決策頁：`services/decision/` 是資料夾，所以流程放在 `services/decision/decision_page.py`。它只供網頁使用，不和決策 8 的 `daily_decision.py` 放在一起，否則改畫面也會被當成規則變更。

`strategy_lab`、`broker_flow`、`pipeline_health` 和 `wave_cost` 也是一個 service 對一個同名的 repository。查詢很少或關係密切的模組則共用一個 repository：

| repository | 收錄的查詢來源 |
|---|---|
| `screen` | `screen`、`patterns`、`weekly`、`decision` 四個 router |
| `stock` | `stock` router，以及各功能共用的股票名稱、快照、K 線和最新行情日 |
| `market` | `market` router、`entry_conditions`，以及各功能共用的交易日 |
| `themes` | `themes` router、`decision_themes` |
| `memory_quotes` | `memory` router、`memory_quotes`、`memory_fetch` |
| `users` | `auth` |
| `decision_records` | `decision_snapshots`、`decision_digest`、`holding_risk`、`paper_account`，以及決策歷史 |
| `decision_rules` | 規則專用，見決策 8 |
| `lin` | `services/lin/` 的全部查詢 |
| `chips` | `free_chip_filters`、`holder_data` |
| `growth` | `growth`、`growth_quality` |
| `main_cost_store`（已有） | `main_cost` |
| `line_log` | `line_notify` 的本機 SQLite |

考慮過一張資料表一個 DAO。但 `price_daily` 有 30 個模組在查，欄位和區間各不相同，全部放在一起會變成另一個大雜燴。

### 7. SQL 原文照搬，交易範圍不變

- SQL 從哪裡搬就照原樣放，一句查詢對應一個函式。完全相同的查詢合併成一個函式，只是相似的不合併。
- `db.execute` 每次呼叫各自 commit，搬移後不合併也不拆開。三處跨多句 SQL 的交易（註冊帳號、主力成本、記憶體報價）整段放進同一個 repository 函式。
- 一律寫成 `db.query(...)`，測試和 `compare_rules.py` 才能替換。

### 8. `decision_center` 拆成四份

| 新位置 | 內容 | 列入規則版本 |
|---|---|---|
| `strategies/decision_center.py` | 常數、候選股與篩選條件、部位計算、`build_decision_response` | 是 |
| `services/decision/daily_decision.py` | 大盤狀態、全市場掃描、記錄訊號、結算、目前持股 | 是 |
| `repositories/decision_rules.py` | 每日流程、`decision_calibration` 和 `research_results` 的 SQL | 是 |
| `services/decision/decision_history.py` | 決策歷史頁的查詢 | 否 |

- 規則專用的 SQL 自成一個檔案。如果和網頁查詢放在一起，改一個畫面也會被當成規則變更，要重跑比對。
- 決策歷史只供網頁顯示，不影響選股，拆出後不再列入規則版本。其他原本列入的程式都繼續列入。
- `compare_rules.py` 改成依函式名稱找模組，才能同時執行拆檔前後的兩份程式。

### 9. service 用 `ServiceError` 回報錯誤

service 不使用 FastAPI。需要回報 404、409 等錯誤時，丟出帶有狀態碼和訊息的 `ServiceError`（放在 `services/errors.py`），由 `main.py` 統一轉成現在的 `{"detail": ...}` 格式，相當於 Spring 的 `@ControllerAdvice`。單純的參數格式檢查留在 router。

### 10. 用拋棄式資料庫比對新舊兩版

新增 `compare_api.py`，放在 `compare_rules.py` 旁邊，之後整理其他腳本時也能用：

1. 取出新舊兩個 commit，各放進一個暫存資料夾。
2. 在暫存資料夾開一個臨時的 PostgreSQL，只接受本機連線，使用另一個連接埠。從正式資料庫唯讀複製結構和近三年的資料，再分成兩個資料庫，一版用一個。帳號和登入紀錄不複製，改建測試帳號。
3. 兩版各用一份 `.local` 複本和自己的收件夾。每個 Python 程式啟動時先載入隔離設定，只能連到本機，也只能寫入自己的暫存資料夾。和正式環境一樣，後端用 `.venv` 的 Python，排程用系統的 Python。新程式可能還沒登記，所以和 `compare_rules.py` 一樣，兩版都使用舊版的規則代號。
4. 先比較兩版的 OpenAPI 文件。請求清單放在 `compare_api_requests.txt`，要涵蓋全部 131 個 API 操作，漏掉任何一個就停止。
5. 把測試資料倒回最新交易日盤後、還沒執行排程的狀態，再執行每晚排程會用到的腳本並比較輸出。排程先跑，後面的請求才查得到當天的決策。通知一律用 `--dry-run`。
6. 送出同樣的請求，逐欄比較狀態碼和內容。未登入、一般帳號和格式錯誤的請求由工具自動產生，不用列在清單。
7. 比較兩個資料庫，以及執行期間有變動的本機檔案（包含 SQLite）。
8. 不論成功或失敗，都關閉臨時伺服器並刪除暫存資料夾。

每次執行必然不同的欄位（例如時間和登入權杖）列在工具裡並寫明原因，其他欄位全部比較。

臨時資料庫用的是電腦上已安裝的 PostgreSQL 18，不需要在正式伺服器上建立任何東西。

2027-01-01 實測：拿同一個 commit 跟自己比，約 9 分鐘，9,300 項完全相同。在暫存的 git clone 改壞一個查詢和一個寫入操作，工具指出了兩處的位置和新舊值，其他項目沒有誤報。

考慮過的其他做法：

- **直接連正式資料庫，設為唯讀**：41 個寫入操作測不到，另有 12 個查詢會先執行 `CREATE TABLE IF NOT EXISTS`，在唯讀連線也會失敗。
- **只靠現有測試**：測試大多替換掉資料庫，SQL 搬錯或參數漏傳時不一定會失敗。

### 11. 用自動測試維持分層

新增 `tests/test_layers.py`，不連資料庫：

- import 方向符合決策 1。除了 `db.py` 本身，只有 `repositories/` 能使用 `db`、`sqlite3` 和 `psycopg2`。
- 整個專案裡每個 `app` 的 import 都找得到檔案和名稱，包括寫在函式裡的，以及 `patch("app.…")`、`-m app.…` 這類用字串指定的。找不到時列出新位置，方便其他工作區更新。
- `nightly.py` 啟動時載入的模組不會帶入 `config` 或 `db`。這一項會實際啟動一次，其他兩項只分析原始碼。

搬檔當下還沒拆完的地方列在例外清單。清單只能減少：例外已經不需要卻還留著時，測試也會失敗。四組都完成後清單是空的。

## Risks / Trade-offs

- [`nightly.py` 載入失敗，整晚的更新都不會執行] → 上線前用新版執行 `nightly.py --plan`，並在白天合併，留時間在 21:20 前修正或退版。
- [資料檔換了位置，LINE 總開關和防重紀錄失效] → 搬檔前後比較所有位置常數，必須完全相同（決策 5）。
- [寫在函式裡的 import 要執行到才會出錯] → 用原始碼檢查全部 import（決策 11）。
- [有些操作無法實際比對] → 5 個要連外部網站的操作只能確認失敗時的反應相同；啟動 Agent 和背景研究的 2 個操作不執行。這 7 個操作的程式照原樣搬，由現有測試把關。
- [比對只用近三年的資料] → 新舊兩版條件相同，仍能比出差異；規則計算另外由 `compare_rules.py` 用完整的回測期間比對。
- [其他工作區同時修改 `app/`] → 函式會換檔案，兩邊都改就很難合併，所以上線前其他工作區先不改 `app/`，每組 commit 前也檢查 master 有沒有新的修改。新程式若還用舊路徑，`test_layers.py` 會指出新位置。
- [一次上線的改動多，出問題時不容易看出原因] → 每組都先和前一組比對過，上線前再和正式環境比對一次。上線後有問題就整批退回，再用各組的 commit 找原因。
- [營收品質和因子研究的報告另外計算指紋，搬檔後會過期] → 這兩份報告目前就已經過期，所以畫面不變。如果上線前重跑過，`compare_api.py` 會顯示差異，屆時再決定登記或重跑。
- [檔案變多] → `app/` 從 92 個增加到約 125 個，但每個檔案只負責一件事。

## Migration Plan

全部在同一個工作分支進行，每組完成後 commit 一次：

| 組別 | 內容 | 規則完整比對 |
|---|---|---|
| 第 1、2 組 | 比對工具、搬檔、自動檢查 | 需要 |
| 第 3 組 | router 的 SQL 和計算移到 repository 與 service | 不需要，規則檔案沒有改 |
| 第 4 組 | service 的 SQL 移到 repository | 不需要 |
| 第 5 組 | 拆開 `decision_center` | 需要 |

每組 commit 前，以前一組的 commit 為舊版執行 `compare_api.py`；需要時再執行 `compare_rules.py` 並登記。

原本打算分四次上線，每次等一晚的夜間更新確認。2027-01-01 和使用者討論後改成一次上線：每組已經有完整比對，分次上線只是多等幾晚。

上線前，先完成 `decouple-rules-version` 的 6.3：確認 2027-01-04 夜間更新後紀錄正常累積。兩個變更分開確認，出問題時才知道是哪一個造成的。

上線步驟：

1. 把最新的 master 合併進來，重跑測試和 `compare_api.py`，以正式環境目前的 commit 為舊版。規則檔案在合併後有變動時，再執行 `compare_rules.py` 並登記。
2. 取得使用者同意。
3. 確認沒有正在執行的排程和背景研究，在白天合併。
4. 確認後端已載入新程式，規則版本、訊號日數和模擬帳戶起始日不變。
5. 下一次夜間更新後，確認排程全部成功。

退版時還原這次合併即可。資料庫和本機資料檔的格式沒有改過，舊程式的指紋也已登記，紀錄會照常延續。
