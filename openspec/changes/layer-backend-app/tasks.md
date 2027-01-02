# Tasks

程式路徑以 `stockselect/backend/` 為準，設計依據見 design.md 的決策編號。每組完成並通過比對後 commit 一次，全部做完再一次上線；合併到正式環境要先取得使用者同意。

## 1. 新舊兩版的比對工具

- [x] 1.1 新增 `compare_api.py`：取出新舊兩個 commit，建立臨時 PostgreSQL，唯讀複製正式資料庫的結構和近三年資料，並啟動兩個後端（決策 10）。驗證：正常結束和中途失敗後，都沒有留下程序和暫存資料夾；正式資料庫各資料表的寫入次數不變
- [x] 1.2 封鎖兩個後端的對外連線，`.local` 和收件夾都改用複本。驗證：測試確認只能連到本機；執行前後，正式環境的 `.local` 和收件夾內容相同
- [x] 1.3 建立請求清單，涵蓋 OpenAPI 的 131 個操作，包含不同參數、查無資料、格式錯誤和未登入。驗證：從清單拿掉任何一個操作，工具都會停止並指出缺少哪一個
- [x] 1.4 逐欄比較 OpenAPI 文件、回應、兩個資料庫和本機 SQLite，並列出明顯變慢的操作。驗證：同一個 commit 跟自己比完全相同；在暫存的 git clone 故意改壞一個查詢和一個寫入操作，工具都能指出位置和新舊值
- [x] 1.5 加入每晚排程的腳本：實際執行 `capture_daily_decisions.py`、模擬帳戶更新和會用到後端的 `nightly.py --only` 工作，寫入測試資料；發通知的腳本用 `--dry-run`，其他腳本用 `--offline` 或限制檔數。驗證：同一個 commit 跟自己比，輸出和寫入結果完全相同
- [x] 1.6 新增 `tests/test_compare_api.py`，並在 `stockselect/README.md` 說明用途、指令和耗時。驗證：測試通過，照文件的指令能成功執行一次

## 2. 搬移檔案

- [x] 2.1 新增 `app/paths.py`，13 個模組改從這裡取得資料夾位置（決策 5）。驗證：修改前後列出所有位置常數，完全相同
- [x] 2.2 依決策 2 的對照表搬移 65 個檔案，更新所有 import，以及 `nightly.py`、`app/research_jobs.py` 和測試裡用字串指定的模組路徑。驗證：git 把 65 個檔案都辨識為搬移，逐檔差異只有 import 和路徑；`python -m app.auth` 仍可執行
- [x] 2.3 更新 `research_results.py`、`growth_research.py`、`factor_research.py` 列出的檔案路徑，並把 `app/paths.py` 排除在規則指紋之外。驗證：規則指紋涵蓋的 20 個檔案和搬移前一一對應
- [x] 2.4 新增 `tests/test_layers.py` 和例外清單（決策 11），並讓 `tests/test_stock_paths.py` 也檢查新資料夾。驗證：測試通過；故意加入反向 import、不存在的 import 和多餘的例外時，各自都會失敗並說明原因
- [x] 2.5 更新 5 份文件和 4 個前端檔案註解裡的路徑（`ThemeView.vue` 提到的 `routers/themes.py` 這次沒有搬），在 `stockselect/README.md` 說明分層和新程式該放哪裡。研究紀錄只更新 1 份文件裡可執行的指令，其他維持原樣。驗證：文件提到的 `app/` 路徑都找得到檔案
- [x] 2.6 執行全部測試、`compare_api.py` 和 `nightly.py --plan`。驗證：測試沒有新增失敗，新舊兩版完全相同，排程計畫一致
  - 結果：2,243 個測試沒有新增失敗，68 種日期和選項的排程計畫相同。`compare_api.py` 比較 9,300 項，只有夜間記錄印出的指令不同，從 `-m app.paper_account` 變成新路徑，是搬移必然的差異。第一次比對發現首頁更新明細的步驟名稱會跟著檔案位置改變，已改成沿用原名稱並加上測試。
- [x] 2.7 commit 後執行 `compare_rules.py` 完整比對並登記。驗證：結果完全相同，版本仍是 `09ca2a54`，`tests/test_rules_version.py` 通過
  - 結果：2027-01-01 以 `f615e00` 為舊版做完整比對，耗時 82 分鐘。277,905 筆歷史掃描、11,118 筆歷史成交、滾動驗證、兩份歷史回測和 30 組每日決策完全相同。比對在暫存的 git clone 執行，登記內容和搬移放在同一個 commit。

## 3. router 的 SQL 和計算移出

每一項都包含：更新相關測試、從例外清單移除對應項目，並用 `compare_api.py` 確認相關 API 相同。

- [x] 3.1 新增 `ServiceError` 和 `main.py` 的統一處理（決策 9）。驗證：測試確認狀態碼和回應格式與 `HTTPException` 相同
- [x] 3.2 整理 `screen`、`patterns`、`weekly`，共用的附加欄位和篩選移到 service。驗證：三個 router 不再互相 import，相關 API 相同
- [x] 3.3 `auth.py` 的 SQL 移到 `repositories/users.py`（原本排在第 4 組；交易帳的資料表會用到帳號，所以提前）。驗證：帳號相關 API 和寫入結果相同，`python -m app.auth list-users` 在測試資料庫可執行
  - 結果：在臨時資料庫用新舊兩版執行建立帳號、重設密碼和列出帳號，包含帳號重複、格式錯誤和查無帳號，輸出和寫入結果相同。後兩個指令也加進 `compare_api.py` 的比對清單。
- [x] 3.4 整理 `stock`、`portfolio`、`watchlist`。驗證：五處 router 之間的 import 全部消失，相關 API 和寫入結果相同
- [x] 3.5 整理 `active_etf`、`themes`、`market`。驗證：相關 API 相同
- [x] 3.6 整理 `drawings`、`drill`。驗證：相關 API 和寫入結果相同
- [x] 3.7 整理 `decision`、`strategy_lab`、`memory`、`broker_flow`、`lin_streams`，並移除為了直接呼叫 API 函式而加的參數判斷。驗證：相關 API 和寫入結果相同，測試改為呼叫 service 或實際送出 API 請求
- [x] 3.8 更新 `系統功能與排程流程.md` 的程式對照表，並做整合驗證。驗證：例外清單沒有任何 router，規則指紋沒有改變，全部測試沒有新增失敗，`compare_api.py` 全部相同
  - 結果：2,244 個測試沒有新增失敗，原本失敗的 4 個決策頁測試修正後通過。`compare_api.py` 以 `0b3c1a9` 為舊版比較 9,299 項，9,298 項相同；兩版實際送出的 SQL 約 15,000 句，逐句比對只有空白寫法不同，也都沒有資料庫錯誤。
  - 唯一不同的是工具記錄「被擋下的連線」的檔案少了一個網址。兩版程式的輸出都顯示有連這個網址並被擋下；原因是下載程式的三個執行緒同時寫同一個紀錄檔，互相覆蓋。已修正 `compare_api.py` 並加上測試。第 4 組改用修正後的工具，同樣以 `0b3c1a9` 為舊版，把第 3、4 組一起再比一次。

## 4. service 的 SQL 移到 repository

每一項都包含：更新相關測試、從例外清單移除對應項目，並用 `compare_api.py` 確認結果相同。

- [x] 4.1 `services/decision/` 的 SQL 移到 `decision_records`、`strategy_lab` 和 `themes`，不含 `decision_calibration` 和 `research_results`。驗證：每日決策快照、策略研究室和模擬帳戶的結果相同
- [x] 4.2 `services/lin/` 的 SQL 移到 `repositories/lin.py`，包含本機 SQLite。驗證：強哥相關 API、`notify_lin_exits.py --dry-run` 和 `notify_lin_weekly.py --dry-run` 的結果相同
- [x] 4.3 籌碼、成本線、營收、記憶體報價、券商分點和資料健康的 SQL 移到各自的 repository。驗證：相關 API、`wave_cost_etl.py` 和 `update_main_cost.py --offline` 的結果相同
- [x] 4.4 `line_notify` 的本機 SQLite 移到 `repositories/line_log.py`。驗證：總開關和防重的測試通過，`nightly.py` 啟動時仍不會載入 `config` 或 `db`
- [x] 4.5 更新 `系統功能與排程流程.md` 的程式對照表，並做整合驗證。驗證：例外清單只剩 `decision_center`、`decision_calibration`、`research_results`，規則指紋沒有改變，全部測試沒有新增失敗，`compare_api.py` 全部相同
  - 結果：2,246 個測試沒有新增失敗，規則指紋沒有改變。`compare_api.py` 以 `0b3c1a9` 為舊版，把第 3、4 組一起比較 9,302 項，全部相同，第 3 組漏記網址的問題也沒有再發生。兩版各送出約 15,260 句 SQL，差異只有空白寫法，以及重設密碼時查帳號多讀幾個欄位；都沒有資料庫錯誤。

## 5. 拆開 `decision_center`

- [x] 5.1 `compare_rules.py` 改成依函式名稱找模組（決策 8）。驗證：`tests/test_compare_rules.py` 新增函式換檔案的情況並通過；同一個 commit 跟自己做快速比對，結果相同
  - 結果：新工具比對正式環境的舊資料夾結構和拆檔後的新結構，都找得到函式；同名函式出現兩次時會停止並列出檔案。
- [x] 5.2 規則用到的 SQL 移到 `repositories/decision_rules.py`，包含 `decision_calibration` 和 `research_results`。驗證：相關測試通過，快速比對相同
- [x] 5.3 每日流程移到 `services/decision/daily_decision.py`，決策歷史移到 `services/decision/decision_history.py`，並更新所有呼叫的地方。驗證：`strategies/` 完全沒有資料庫查詢，相關測試通過，快速比對相同
  - 結果：另外用假的資料庫把拆檔前後的函式各執行 3,831 種情況，包含資料表還沒建立、大盤資料不足這類臨時資料庫碰不到的情況。送出的 SQL、參數、寫入內容和回傳值都相同；只有參數不是數字時，新版會多讀一次最新日期才回報同樣的錯誤，API 會先擋掉這種參數。
- [x] 5.4 更新規則指紋的進入點。驗證：除了決策歷史，原本列入規則版本的函式都還在列入的檔案裡
  - 結果：逐一比對舊版 20 個規則檔案裡的函式、類別和常數，除了決策歷史，都還在現在列入的 22 個檔案裡。
- [x] 5.5 更新 `stockselect/策略實驗與驗證.md`、`stockselect/README.md` 和 `系統功能與排程流程.md`，並做整合驗證。驗證：例外清單是空的，全部測試沒有新增失敗，`compare_api.py` 全部相同，包含保存每日決策的寫入結果
  - 結果：2,248 個測試沒有新增失敗。`compare_api.py` 以第 4 組為舊版比較 9,301 項，全部相同，包含每日決策、訊號和結算的寫入結果；兩版實際送出的 SQL 也相同。
  - 另外補了兩項 `compare_api.py` 沒跑到的比較，都以正式環境的版本為舊版：從空的資料庫和空的 `.local` 開始建立，資料表和本機檔案的結構相同；LINE 日報和 Agent 沒有快照、自己重新掃描時，預覽內容相同（只有 Agent 的來源雜湊不同，它包含建立時間，每次都不一樣）。
- [x] 5.6 commit 後執行 `compare_rules.py` 完整比對並登記。驗證：結果完全相同，版本仍是 `09ca2a54`
  - 結果：2027-01-02 以 `f615e00` 為舊版做完整比對，耗時 75 分鐘。277,905 筆歷史掃描、11,118 筆歷史成交、滾動驗證、兩份歷史回測和 30 組每日決策完全相同，版本仍是 `09ca2a54`。比對在暫存的 git clone 執行，登記內容和拆檔放在同一個 commit。

## 6. 上線

- [ ] 6.1 確認 `decouple-rules-version` 的 6.3 已完成，合併最新的 master 後，以正式環境的 commit 為舊版重跑全部測試、`compare_api.py` 和 `nightly.py --plan`。驗證：測試沒有新增失敗，新舊兩版相同，規則版本仍是 `09ca2a54`
- [ ] 6.2 取得使用者同意後，在白天合併到正式環境。驗證：後端正常，規則版本、訊號日數、模擬帳戶起始日和 LINE 總開關都和合併前相同
- [ ] 6.3 下一次夜間更新後檢查。驗證：排程全部成功，訊號日數增加，模擬帳戶起始日不變

## Workflow follow-up

- 全部完成後封存這份變更。
- `research_lin*.py` 和根目錄腳本的整理另外規劃。
