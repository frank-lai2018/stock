# 記憶體報價移機 SOP

適用於另一台已能使用 StockSelect、已有自己的 PostgreSQL 台股資料庫，想單獨加裝記憶體報價的電腦。全新電腦請先依 [系統移植 SOP](系統移植SOP.md) 建立基本環境。以下指令在 **PowerShell** 執行。

## 1　第一次安裝，使用離線包

1. 把 `memory-transfer-20261229.zip` 複製到另一台並解壓縮。例如解壓到 `C:\memory-transfer`，裡面要能看到 `install_memory.py`、`memory.patch`、`memory.csv`、`memory-template.csv` 和本文件。 請保留原檔，勿用 Excel 重新存檔。包內為 2026-12-29 匯出的 4 筆截圖歷史現貨，沒有測試資料、密碼或整個 twstock。
2. 避開夜間工作，先關閉另一台 StockSelect 的前後端視窗。保留該機自己的兩個 .env、排程和資料目錄。既有工作如有未提交修改請先另存。建議先執行該機原有的 run_backup.bat 備份。
3. 到**另一台既有專案根目錄**執行以下指令。兩個路徑按該機實際位置改。使用專案後端的 Python，可沿用既有套件。

```powershell
Set-Location 'D:\stock\stock'
$kit = 'C:\memory-transfer'
$py = '.\stockselect\backend\.venv\Scripts\python.exe'
$tool = '.\stockselect\backend\memory_admin.py'
git status --short
& $py -X utf8 "$kit\install_memory.py" --check
```

看到「檢查通過」再安裝。安裝會套用程式、建立記憶體表與收件夾、比對後匯入及核對。任何步驟報錯就先依第 5 節處理。只需要程式與空表時，用下一節的分步方式，略過資料匯入。

```powershell
& $py -X utf8 "$kit\install_memory.py"
& $py -X utf8 $tool status
git status --short
```

**成功判準**　出現「核對通過」和「安裝完成」。原本沒有記憶體資料時應為 4 個版本，SHA256 與包內 README.txt 一致。若另一台已收錄其他報價，總數及摘要可不同，verify 會另核對每一筆來源報價。工具不會提交 Git，也不會重設分支。請保留這些新增與修改的程式檔。

## 2　已取得新版程式，或希望分步安裝

若是用上節的安裝工具，直接跳到第 3 節。若另一台已取得新版原始碼，不需要再套 patch。尚未取得程式時，可在專案根目錄先執行下列兩行，第一行通過後才執行第二行。

```powershell
git apply --check "$kit\memory.patch"
git apply "$kit\memory.patch"
```

確認專案根目錄 .env 的 DATABASE_URL 指向**該機**可建表的資料庫帳號，stockselect\backend\.env 的 DATABASE_URL 指向同一主機及資料庫的網站帳號。若 PowerShell 已設定 DATABASE_URL，會優先於根目錄設定。不要把來源電腦的設定檔覆蓋到目標機。網站帳號需保有原本讀取台股的權限。

```powershell
& $py -X utf8 $tool init
& $py -X utf8 $tool preview "$kit\memory.csv"
& $py -X utf8 $tool import "$kit\memory.csv"
& $py -X utf8 $tool verify "$kit\memory.csv"
```

- init 使用 stockselect/sql/memory_quote.sql 建立 public.memory_quote，從 backend/.env 讀網站帳號，授予該表 SELECT、INSERT。可重跑。根目錄 .env 的 STOCK_DATA_DIR 下會建立 MemoryInbox。需要自訂位置時，在根目錄 .env 加一行 MEMORY_INBOX_DIR=D:\自選位置\MemoryInbox，重新 init 並重啟網站。
- preview 只比對。new 是待新增筆數，skipped 是相同資料。import 只新增，保留來源登錄時間。verify 確認來源每筆報價內容與公布版本均存在。程式內的產品對照隨程式更新。
- 不需要還原整個資料庫，不需要重建選股檢視表，也不需複製 .venv、node_modules 或 .local。只需空表就只執行 init。

## 3　驗收與排程

1. 用專案原本的 start_dev.bat 啟動，造訪 [記憶體報價](http://localhost:5173/memory) 或選「市場與題材 → 記憶體報價」。如使用正式靜態站，另在 stockselect\frontend 執行 npm run build，依該站原本流程部署 dist 並重啟後端。
2. 以本次離線包為例，選「現貨價 → eMMC → 64GB」。應看到 2026-11-30 的 23.11 和 12-07 的 22.87 美元，較前次 -1.04%。另有 SLC 1Gb、TLC 512Gb 各一筆。都是歷史資料，其他規格及合約空白正常。圖表以當天回推，超出期間可拉長時間或查看下方紀錄。
3. 切換記憶體規格、勾選股價疊圖，再按個股「疊圖」。股價、月營收和法人使用目標機的 stock、price_daily、monthly_revenue、inst_trades。兩機更新進度不同，台股結果可以不同。收盤價顯示原始價，報酬採還原價，缺還原價用收盤。法人按市場最近 5 個交易日加總，各欄缺資料時留空。
4. 以下第一行只預覽排程。第二行會實際掃描標準 CSV，先確認收件夾沒有尚未準備好的檔案。原有「台股每日更新」執行 nightly.py 時會一併執行 memory。若該機排程只跑指定工作，請另納入 memory。沒有建立其他 Windows 工作，也不會自動從報價網站抓價。

```powershell
python nightly.py --only memory --plan
& $py -X utf8 $tool scan
Invoke-RestMethod 'http://localhost:8000/api/memory' | Select-Object today,setup,missing
```

setup 應為空，missing 應為空陣列。網頁管理員可在「報價管理」單筆登錄，或先檢查 CSV 再確認寫入。一般訪客可讀取頁面，請只放有權展示的資料。不要填入私人資訊或含權杖的網址。

## 4　往後追加歷史及標準 CSV

**兩台不會互相同步。** 建議指定一台負責登錄。以後只搬報價時，在來源機專案根目錄匯出新檔，將新檔帶到目標機，按第 2 節的 preview、import、verify 依序操作，路徑換成新檔即可。匯出目標不得已存在。不再套用舊包的程式。

```powershell
$py = '.\stockselect\backend\.venv\Scripts\python.exe'
$tool = '.\stockselect\backend\memory_admin.py'
$file = Join-Path $env:USERPROFILE ("memory-" + (Get-Date -Format yyyyMMdd-HHmmss) + ".csv")
& $py -X utf8 $tool export $file
Write-Output $file
```

移機備份多一欄 recorded_at，含所有版本，請使用指令匯入。一般新增資料請使用管理畫面下載的空白範本，或包內 memory-template.csv。檔案使用 UTF-8，欄名如下。

```csv
series,kind,quoted_on,published_at,usd,source,url,note
```

| 欄位 | 填寫方式 |
|---|---|
| series | DDR4 用 ddr4_8、ddr4_16。DDR5 用 ddr5_16。NOR 用 nor_128、nor_256。SLC 用 slc_1、slc_2。MLC 用 mlc_32、mlc_64。TLC 晶圓用 tlc_256、tlc_512。eMMC 用 emmc_32、emmc_64。HBM 用 hbm3e、hbm4。容量和速度以網頁規格為準。 |
| kind | spot 現貨、contract 已公布合約價、outlook 文字展望。 |
| quoted_on | 報價日 YYYY-MM-DD。展望填發布日，預估期間寫在 note。 |
| published_at | 台北時間 YYYY-MM-DD 或 YYYY-MM-DD HH:MM，不早於報價日，不接受未來時間。 |
| usd | 固定規格的美元均價，正數最多 6 位小數。展望留空。 |
| source、url、note | 來源必填。網址可空。展望必填說明。文字有逗號請用雙引號包住，避免換行或公式開頭。 |

夜間收件夾只放一般標準 CSV。整份寫完才放進去，每檔獨立交易，成功移至 done，失敗留在原處。輸入不含即時串流或付費網站爬取。現貨超過 7 天、合約超過 45 天標為待更新。週、月變動以各規格最新報價往前 7 天及一個月計，找基準日當天或之前 6 天內最近一筆，合約月變動容許 15 天。合約不算週變動。每週取最後一筆，連續滿 4 或 13 週才計算週均。疊圖依報價日對照，公布日另列，不能當成當日已知的回測訊號。

## 5　問題處理與退回

- 程式差異無法套用時，檢查目標專案版本與本機未提交修改。離線包以 dea19cc 為基準，前後版本不同要先合併差異。勿用強制重設或整個目錄覆蓋。已經有新版功能就直接用第 2 節的資料指令。
- 同規格、類型、報價日、公布時間卻不同內容時，整份檔案不寫入。先用 export 留存目標資料並核對兩方來源。真有更正時用新的公布時間另存版本，頁面只取同日最新公布值。若來源與目標均有獨立版本，請保留雙方原始備份。
- 網頁 404 請確認兩端使用更新後同一專案並重啟。出現未建表或權限不足時，檢查兩個 .env 和環境變數後重跑 init。缺台股欄位先確認該機的原有資料更新工作。
- 安裝期間若需退回程式，只有在這次確實套用 patch 且之後未修改相關程式時，先執行 git apply --reverse --check "$kit\memory.patch"，通過後再執行 git apply --reverse "$kit\memory.patch" 並重啟。原有報價表及收件夾保留，不影響舊版。不要刪除其他表或覆蓋整個 twstock。
