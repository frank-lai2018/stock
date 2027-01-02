# 記憶體報價移機 SOP

適用於另一台已能使用 StockSelect、已有自己的 PostgreSQL 台股資料庫，想單獨加裝或升級記憶體報價與免費自動抓價功能的電腦。全新電腦請先依 [系統移植 SOP](系統移植SOP.md) 建立基本環境。以下指令在 **PowerShell** 執行。

## 1　第一次安裝（或升級自動抓價），使用離線包

1. 把 `memory-transfer-20261229.zip` 複製到另一台並解壓縮。例如解壓到 `C:\memory-transfer`，裡面要能看到 `install_memory.py`、`memory.patch`、`memory.csv`、`memory-template.csv` 和本文件。請保留原檔，勿用 Excel 重新存檔。包內含匯出的正式報價與展望紀錄，沒有測試資料、密碼或整個 twstock。
2. 避開夜間工作，先關閉另一台 StockSelect 的前後端視窗。保留該機自己的兩個 `.env`、排程和資料目錄。既有工作如有未提交修改請先另存。建議先執行該機原有的 `run_backup.bat` 備份。
3. 到**另一台既有專案根目錄**執行以下指令。兩個路徑按該機實際位置改。使用專案後端的 Python，可沿用既有套件。

```powershell
Set-Location 'D:\stock\stock'
$kit = 'C:\memory-transfer'
$py = '.\stockselect\backend\.venv\Scripts\python.exe'
$tool = '.\stockselect\backend\memory_admin.py'
git status --short
& $py -X utf8 "$kit\install_memory.py" --check
```

看到「檢查通過」再安裝。安裝會套用程式、建立記憶體表與收件夾、在根目錄 `.env` 自動補齊 `MEMORY_INBOX_DIR` 與 `MEMORY_AUTO_FETCH=all`（若尚未設定）、匯入包內歷史報價並核對。

```powershell
& $py -X utf8 "$kit\install_memory.py"
python stock_paths.py
& $py -X utf8 $tool status
git status --short
```

**成功判準**　出現「核對通過」和「安裝完成」。`python stock_paths.py` 會列出這台電腦的 `MEMORY_INBOX_DIR` 路徑與 `MEMORY_AUTO_FETCH` 模式。工具不會提交 Git，也不會重設分支。請保留這些新增與修改的程式檔。

## 2　設定檔（`.env`）跨電腦路徑與自動抓價設定

專案根目錄的 `.env` 控制這台電腦的收件夾位置與自動抓價模式，換電腦只需調整根目錄 `.env`：

```ini
# 記憶體報價 CSV 收件夾。留空＝自動跟著這台電腦的 STOCK_DATA_DIR\MemoryInbox
MEMORY_INBOX_DIR=D:\data\MemoryInbox
# 記憶體免費報價自動抓取：all（方案1官方API＋方案2公開網頁）、api（僅官方API）、web（僅公開網頁）、off（關閉）
MEMORY_AUTO_FETCH=all
```

| 模式 | 包含來源 | 涵蓋規格與用途 |
|---|---|---|
| `all`（本機研究預設） | 方案 1 + 方案 2 全部啟用 | 一次涵蓋 DDR4、DDR5、SLC、MLC、TLC Wafer、eMMC 現貨，以及 DDR4 8Gb 月合約價與 HBM 長約展望 |
| `api`（方案 1） | `Silicon Analysts API` + `MemoryIndex Free API` | 純官方公開 JSON API：回補 DDR4 8Gb 月度合約／現貨、每日 DDR4/DDR5 現貨與 HBM 長約議價展望 |
| `web`（方案 2） | `DRAMeXchange` 首頁公開表 + `CFM 閃存市場` eMMC 頁 | 免登入公開網頁當期快照（9 項集邦現貨 ＋ 2 項 CFM eMMC 週報價），僅供本機個人研究累積歷史 |
| `off` | 不連網抓價 | 僅掃描 `MEMORY_INBOX_DIR` 內的本地標準 CSV |

**資料保護機制**：
- **防模擬雜訊**：`MemoryIndex` 免費端點只採用 `basis=reported` 且真實報價日推進的紀錄；`all` 模式下優先採用一手無延遲的集邦公開盤均價。
- **跨來源口徑隔離**：CFM（深圳通路口徑）與非 CFM 既有紀錄價差超過 25% 時（例如既有 `emmc_64` 截圖口徑與 CFM 口徑不同），預設自動隔離略過，避免不同來源混算導致假性暴跌。若要強制改用新口徑，可手動執行 `& $py -X utf8 $tool fetch --allow-source-switch` 或在網頁「報價管理 → 自動抓取」勾選允許跨口徑寫入。

若是分步手動安裝（不使用 `install_memory.py`），可在專案根目錄依序執行：

```powershell
git apply --check "$kit\memory.patch"
git apply "$kit\memory.patch"
& $py -X utf8 $tool init
& $py -X utf8 $tool preview "$kit\memory.csv"
& $py -X utf8 $tool import "$kit\memory.csv"
& $py -X utf8 $tool verify "$kit\memory.csv"
```

## 3　驗收、手動抓價與夜間排程

1. 用專案原本的 `start_dev.bat` 啟動，造訪 [記憶體報價](http://localhost:5173/memory) 或選「市場與題材 → 記憶體報價」。如使用正式靜態站，另在 `stockselect\frontend` 執行 `npm run build`，依該站原本流程部署 `dist` 並重啟後端。
2. 管理員登入後點右上角「**報價管理 → 自動抓取**」，可選擇 `all`、`api` 或 `web` 一鍵立即抓取更新；也可用指令預覽或直接抓取：

```powershell
# 只預覽線上可抓到的新報價，不寫入資料庫
& $py -X utf8 $tool fetch --mode all --dry-run
# 實際抓取並寫入資料庫
& $py -X utf8 $tool fetch --mode all
```

3. 原有「台股每日更新」執行 `nightly.py` 時會一併執行 `memory` 工作（先依 `.env` 的 `MEMORY_AUTO_FETCH` 自動抓價入庫，再掃描 `MEMORY_INBOX_DIR` 內的 CSV 並歸檔至 `done`）。單獨測試夜間排程：

```powershell
python nightly.py --only memory --plan
& $py -X utf8 $tool scan
Invoke-RestMethod 'http://localhost:8000/api/memory' | Select-Object today,setup,auto_fetch,missing
```

`setup` 應為空，`missing` 應為空陣列。兩台電腦若同時開啟 `MEMORY_AUTO_FETCH=all`，每晚都會各自自動累積免費報價；只有手動單筆登錄的私有筆記才需要按第 4 節匯出搬移。

## 4　往後追加歷史及標準 CSV

以後若要把一台電腦累積的所有歷史報價（含自動抓取與手動登錄）同步到另一台，在來源機專案根目錄匯出新檔，帶到目標機執行 `preview`、`import`、`verify` 即可（增量只新增缺漏紀錄，不覆蓋目標機既有資料）：

```powershell
$py = '.\stockselect\backend\.venv\Scripts\python.exe'
$tool = '.\stockselect\backend\memory_admin.py'
$file = Join-Path $env:USERPROFILE ("memory-" + (Get-Date -Format yyyyMMdd-HHmmss) + ".csv")
& $py -X utf8 $tool export $file
Write-Output $file
```

一般手動新增資料請使用管理畫面下載的空白範本，或包內 `memory-template.csv`（UTF-8）：

```csv
series,kind,quoted_on,published_at,usd,source,url,note
```

| 欄位 | 填寫方式 |
|---|---|
| series | DDR4 用 ddr4_8、ddr4_16。DDR5 用 ddr5_16。NOR 用 nor_128、nor_256。SLC 用 slc_1、slc_2。MLC 用 mlc_32、mlc_64。TLC 晶圓用 tlc_256、tlc_512。eMMC 用 emmc_32、emmc_64。HBM 用 hbm3e、hbm4。 |
| kind | spot 現貨、contract 已公布合約價、outlook 文字展望。 |
| quoted_on | 報價日 YYYY-MM-DD。展望填發布日，預估期間寫在 note。 |
| published_at | 台北時間 YYYY-MM-DD 或 YYYY-MM-DD HH:MM，不早於報價日，不接受未來時間。 |
| usd | 固定規格的美元均價，正數最多 6 位小數。展望留空。 |
| source、url、note | 來源必填。網址可空。展望必填說明。文字有逗號請用雙引號包住，避免換行或公式開頭。 |

## 5　問題處理與退回

- 程式差異無法套用時，檢查目標專案版本與本機未提交修改。離線包以 `dea19cc`（或已裝上一版 `9ad1f64`）為基準：`install_memory.py` 會自動偵測目標機是尚未安裝或已裝上一版並套用對應差異。勿用強制重設或整個目錄覆蓋。
- 同規格、類型、報價日、公布時間卻不同內容時，整份手動 CSV 不寫入。真有更正時用新的公布時間另存版本，頁面只取同日最新公布值。
- 網頁 404 請確認兩端使用更新後同一專案並重啟。出現未建表或權限不足時，檢查兩個 `.env` 和環境變數後重跑 `init`。
