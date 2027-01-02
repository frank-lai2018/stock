# Proposal: 後端 `app/` 分層

## Why

`stockselect/backend/app/` 有 71 個模組平放在同一層，API、流程、SQL 和選股規則混在一起。21 個 router 有 14 個直接查資料庫（192 處），另外 25 個模組也各自查（148 處），還有 5 處是 router 匯入另一個 router。改一個畫面或一句查詢之前，很難看出會影響誰。

前一個變更 `decouple-rules-version` 上線後，搬動策略檔案時只要比對結果相同並登記，就會沿用原本的規則版本。分數校準、模擬帳戶和回測報告都不會重新累積，可以開始整理。

## What Changes

`app/` 分成四個資料夾，對應 Java 的分層：

| 資料夾 | 相當於 Java 的 | 負責的事 |
|---|---|---|
| `routers/` | Controller | 收參數、檢查權限、回傳結果 |
| `services/` | Service | 流程，以及整合多種資料的計算 |
| `repositories/` | DAO | 讀寫資料庫，SQL 只放這裡 |
| `strategies/` | 純計算的領域邏輯 | 選股規則和交易模擬，不連資料庫、不上網 |

- 連線池、設定、登入驗證等共用檔案留在 `app/` 根目錄。
- router 裡的 SQL 和計算移到 `repositories/` 和 `services/`，router 不再互相呼叫。
- 把 1,050 行的 `decision_center.py` 拆成規則、每日流程、決策歷史和 SQL 四部分。
- 新增自動測試，擋下違反分層的程式，以及指向不存在檔案的 import。
- 新增比對工具 `compare_api.py`，用同一份資料比較新舊兩版的 API 回應、寫入結果和每晚排程。
- 分四組進行，每組通過比對後各自 commit。全部完成後一次上線，由使用者決定是否合併。

以下都維持不變：

- API 的網址、參數和回傳內容，前端不必修改。
- 資料庫結構、每晚排程、選股規則，以及已經累積的紀錄。

不包含：

- 300 多個 `research_lin*.py`，以及後端根目錄、專案根目錄的腳本。這些檔案只更新 import。
- 改寫 SQL、合併相似的查詢或調整效能。
- 更換框架或加入 ORM。

## Capabilities

### New Capabilities

無。

### Modified Capabilities

無。這次只調整程式結構，系統行為不變，所以在 `.openspec.yaml` 設定 `skip_specs: true`。

## Impact

- **程式**：`app/` 幾乎所有檔案。`app/` 以外有 88 個檔案匯入它（測試 50 個、後端腳本 30 個，其餘是專案根目錄、`agent/` 和 `ai_brook/`），都要更新路徑。
- **每晚排程**：`nightly.py` 直接載入 `app/` 的兩個模組，並執行十多支使用 `app/` 的腳本，必須和搬檔同時上線。
- **規則版本**：20 個規則檔案會改兩次，各需一次完整比對和登記，每次約 1.5 小時。
- **其他工作區**：上線前先不要改 `app/`；上線後要更新到最新的 master，有用到 `app/` 的新程式要改 import。
- **文件**：更新 `系統功能與排程流程.md`、`stockselect/README.md` 等 5 份文件和 4 個前端檔案註解裡的路徑，並加上分層說明。
- **套件與資料庫**：不增加套件，不需要資料庫遷移。
