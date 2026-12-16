# 選股系統移植 SOP（舊電腦 → 新電腦）

把整套 twstock 選股系統搬到新電腦，包括程式、資料庫、CSV 資料、夜間排程、LINE 通知和備份。資料庫的安裝與還原細節另見 [PostgreSQL安裝手冊.md](PostgreSQL安裝手冊.md)，本文件只標出在哪一步做。

整理日期：2026-12-16。舊電腦的路徑與版本是當天實際查到的。全部做完大約要半天，主要時間花在安裝軟體、還原資料庫和解壓 CSV。

---

## 0. 要搬哪些東西

| 項目 | 舊電腦位置 | 新電腦怎麼來 |
|---|---|---|
| 程式碼，含 git 紀錄、未提交的修改和本機檔 | `C:\Users\apple\Desktop\work_suggest\stock_screener_starter`（約 400 MB，不含 .venv 和 node_modules） | 整個資料夾複製過去（第 2.5 節） |
| 資料庫 `twstock` | `E:\backup\<日期>\twstock_*.dump`、`globals_*.sql` | 重裝 PostgreSQL 18 後還原（PostgreSQL 手冊） |
| CSV 資料 `H:\data` | `E:\backup\<日期>\data.zip`（解壓後 3.4 GB、40 萬個檔） | 解壓到新電腦的 `H:\data` |
| pgvector 擴充套件 | `H:\postgresql\PostgreSQL\18` 底下 | 從舊電腦複製（PostgreSQL 手冊第 1.2、3 節） |
| Python 3.13 和套件 | `D:\python\3.13.13` | 重新安裝（第 5 節） |
| backend 虛擬環境 `.venv` | `stockselect\backend\.venv` | 重建，不要複製 |
| Node.js 和前端套件 | Node v26.1.0、`stockselect\frontend\node_modules` | 重裝 Node，`npm ci` 重建 |
| Windows 使用者環境變數 | `FINMIND_TOKEN`、`LINE_TOKEN`、`LINE_USER_ID`、`OPENAI_API_KEY` | 手動重設（第 4.6 節） |
| rclone 的 Google Drive 授權 | `%APPDATA%\rclone\rclone.conf` | 複製過去，或重新 `rclone config` |
| Codex 登入，AI 研究用 | `%USERPROFILE%\.codex` | 新電腦重新 `codex login`，不要複製 |
| 排程「台股每日更新」 | Windows 工作排程器 | 重建（第 7 節） |

複製專案資料夾時會一起帶走這些不在 git 裡、但系統要用的本機檔：

| 檔案 | 用途 | 沒有會怎樣 |
|---|---|---|
| `run_nightly.bat` | 夜間排程執行的 BAT，含資料庫密碼 | 排程無法執行 |
| `run_backup.bat` | 備份 BAT，含資料庫密碼和絕對路徑 | 無法備份 |
| `stockselect\backend\.env` | 後端連線字串（frank 帳號） | 網頁後端連不到資料庫 |
| `台股股票代碼NEW.xlsx` | 每晚股價入庫時讀取上市櫃別 | 夜間股價入庫失敗 |
| `stockselect\backend\.local\` | 策略實驗室、LINE 防重複發送、夜間執行紀錄、休市快取 | 這些紀錄歸零，可能重發同一則 LINE |
| `agent\.local\` | AI 研究與追蹤歷史 | 研究歷史歸零 |
| `nightly_state.json` | 每週、每月工作的完成狀態 | 某些週、月工作會重跑一次 |

不用搬的：`.venv`、`node_modules`、`__pycache__`、`stockselect\frontend\dist`。`logs\`、`finmind_rate_state.json` 可搬可不搬。

---

## 1. 先決定新電腦的路徑

| 路徑 | 規則 |
|---|---|
| **`H:\data`** | **一定要有。** 23 支程式的預設資料路徑都寫死 `H:\data`，新電腦請準備一顆代號為 H 的磁碟（做法見下方） |
| `E:\backup` | 只寫在 `run_backup.bat`。沒有 E 碟就改 BAT 裡的路徑；備份最好放在和 H 碟不同的實體硬碟 |
| 專案資料夾 | 建議沿用 `C:\Users\<你的帳號>\Desktop\work_suggest\stock_screener_starter`。`run_nightly.bat`、`start_dev.bat` 會自動定位，不用改；`run_backup.bat` 和排程用的是絕對路徑，換了位置要改（第 4.4、7 節） |
| PostgreSQL 安裝目錄 | 不限。手冊建議沿用 `H:\postgresql\PostgreSQL\18` |

**準備 H 碟：**
- 新電腦有第二顆硬碟或分割區：開「磁碟管理」（`diskmgmt.msc`），在該分割區按右鍵，選「變更磁碟機代號及路徑」，改成 `H`。
- 只有一個 C 碟：在磁碟管理對 C 碟「壓縮磁碟區」，空出至少 30 GB，再建一個新磁碟區，代號設為 `H`。
- 不要用 `subst` 指令代替。它重開機就會消失，排程和 PostgreSQL 服務也看不到。

---

## 2. 舊電腦：搬家前準備

建議在切換當天、當晚夜間更新跑完後（約 22:30 之後）或假日做。這樣兩台電腦的資料只會在切換那一刻分開。

### 2.1 程式先 commit、push

```bat
cd /d C:\Users\apple\Desktop\work_suggest\stock_screener_starter
git status
```

工作區有未提交的修改就先 commit，再 `git push`，讓 GitHub 也有一份。之後整包複製資料夾時，未提交的修改也會一起帶走；這一步是多留一份保險。

### 2.2 做最後一份備份

雙擊 `run_backup.bat`。完成後記下產生的資料夾，例如 `E:\backup\20261220_2240`，裡面要有：
- `twstock_*.dump`
- `globals_*.sql`
- `data.zip`

### 2.3 打包 pgvector

照 [PostgreSQL安裝手冊.md](PostgreSQL安裝手冊.md) 第 1.2 節，打包到 `E:\backup\pgvector_pg18`。

### 2.4 停用舊電腦的排程

備份完立刻停用，避免舊電腦繼續寫入資料、兩台都發 LINE：

```bat
schtasks /change /tn "台股每日更新" /disable
```

新電腦萬一裝不起來，用 `/enable` 就能恢復舊電腦。

### 2.5 複製專案資料夾到隨身碟或外接硬碟

下面以隨身碟 `F:` 為例：

```bat
robocopy "C:\Users\apple\Desktop\work_suggest\stock_screener_starter" "F:\migrate\stock_screener_starter" /E /XD .venv node_modules __pycache__ dist /R:1 /W:1
```

`/E` 會連同 `.git` 和隱藏檔一起複製。

### 2.6 複製 rclone 設定

```bat
copy "%APPDATA%\rclone\rclone.conf" F:\migrate\
```

`rclone.conf` 裡有 Google Drive 的授權，要當成密碼保管。不想帶的話，新電腦可以重新執行 `rclone config` 授權。

### 2.7 抄下 Windows 環境變數

在 PowerShell 執行，把值記到密碼管理工具。不要貼到聊天、截圖或寫進文件：

```powershell
foreach ($n in 'FINMIND_TOKEN','LINE_TOKEN','LINE_USER_ID','OPENAI_API_KEY') { "$n=" + [Environment]::GetEnvironmentVariable($n, 'User') }
```

### 2.8 確認要帶走的東西

- [ ] `E:\backup\<日期>\`（三個檔）
- [ ] `E:\backup\pgvector_pg18\`
- [ ] `F:\migrate\stock_screener_starter\`
- [ ] `F:\migrate\rclone.conf`
- [ ] 環境變數的值（在密碼管理工具裡）

> 隨身碟裡有資料庫密碼（兩個 BAT 和 `.env`）和雲端授權，搬完要刪掉。

---

## 3. 新電腦：安裝基本軟體

### 3.1 Windows 設定

- [ ] 地區：繁體中文（台灣）。PostgreSQL 的定序會跟著它。
- [ ] 時區：`(UTC+08:00) 台北`。夜間流程用電腦的日期判斷「今天」。
- [ ] 磁碟代號：`H:` 已準備好（第 1 節）；需要的話也準備 `E:`。
- [ ] 電源：週一到週五 21:20 不能在睡眠狀態。排程雖然設了「喚醒電腦」，但要到「電源選項」→「變更進階電源設定」→「睡眠」→「允許喚醒計時器」設成「啟用」。

### 3.2 Git

安裝 Git for Windows（內含 Git Credential Manager，第一次 push 時會跳出 GitHub 登入）。設定和舊電腦相同的作者名稱與信箱：

```bat
git config --global user.name "和舊電腦相同"
git config --global user.email "和舊電腦相同"
```

### 3.3 Python 3.13（64 位元）

從 python.org 下載 3.13.x 安裝程式：
- 勾選 **Add python.exe to PATH**。
- 安裝位置不限，舊電腦是 `D:\python\3.13.13`。

接著關掉 Windows 內建的 python 捷徑，不然輸入 `python` 可能會開 Microsoft Store：
「設定」→「應用程式」→「進階應用程式設定」→「應用程式執行別名」，關閉 `python.exe` 和 `python3.exe`。

重開命令提示字元檢查：

```bat
python --version
where python
```

要看到 `Python 3.13.x`，而且 `where python` 的第一行是剛裝的那個 python。

### 3.4 Node.js

安裝 Node.js LTS。舊電腦是 v26.1.0，前端的 Vite 5 只要 18 以上就能跑。

```bat
node -v
npm -v
```

### 3.5 PostgreSQL 18 和 pgvector

照 [PostgreSQL安裝手冊.md](PostgreSQL安裝手冊.md) 第 2、3 節。

### 3.6 選用工具

- **7-Zip**：解壓 data.zip 較快。Windows 內建的 `tar` 也可以。
- **Codex**（桌面 App 或 CLI）：只有網頁上的 AI 研究要用。
- **VS Code** 等開發工具：依個人習慣。

---

## 4. 放回程式與資料

### 4.1 複製專案資料夾

```bat
robocopy "F:\migrate\stock_screener_starter" "C:\Users\<你的帳號>\Desktop\work_suggest\stock_screener_starter" /E /R:1 /W:1
cd /d C:\Users\<你的帳號>\Desktop\work_suggest\stock_screener_starter
git status
```

`git status` 應該和舊電腦最後的狀態一樣。

### 4.2 還原資料庫

照 [PostgreSQL安裝手冊.md](PostgreSQL安裝手冊.md) 第 4 節，做完第 4.5 節的驗證。

### 4.3 解壓 CSV 資料到 H:\data

```bat
mkdir H:\data
tar -xf "E:\backup\<日期>\data.zip" -C H:\data
```

用 7-Zip 的話是 `7z x "E:\backup\<日期>\data.zip" -oH:\data`。不要用 PowerShell 的 `Expand-Archive`，40 萬個檔會解很久。

解完 `H:\data` 底下要有：
- 各股代號資料夾
- `Fundamentals`、`Chips`、`ETF_HOLD`、`Holders`、`CorpActions`、`ETF_NAV`、`Index`

### 4.4 專案路徑或磁碟不同時，修改 run_backup.bat

用記事本打開 `run_backup.bat`，檢查三個地方：
- `cd /d C:\Users\apple\...`：改成新的專案路徑。
- `--rclone-bin "C:\Users\apple\...\rclone-v1.74.4-windows-amd64"`：改成新路徑。
- 所有 `E:\backup`（`mkdir` 那行和 `--out-dir`）：沒有 E 碟就改成新的備份位置。

`run_nightly.bat` 用相對路徑，不用改。**這個 BAT 請保持全英文**：cmd 在 `chcp 65001` 之後讀到中文，會把那一行拆成碎片當指令執行。

### 4.5 rclone 設定

```bat
mkdir "%APPDATA%\rclone"
copy F:\migrate\rclone.conf "%APPDATA%\rclone\"
rclone-v1.74.4-windows-amd64\rclone.exe lsd gdrive:twstock_backup
```

在專案資料夾執行最後一行，要列得出雲端的備份資料夾。沒有帶 `rclone.conf` 的話，改執行 `rclone-v1.74.4-windows-amd64\rclone.exe config`，重新授權 Google Drive；remote 名稱要取 `gdrive`。

### 4.6 設定 Windows 使用者環境變數

在 PowerShell 執行，值換成第 2.7 步抄下的內容：

```powershell
[Environment]::SetEnvironmentVariable('FINMIND_TOKEN', '值', 'User')
[Environment]::SetEnvironmentVariable('LINE_TOKEN', '值', 'User')
[Environment]::SetEnvironmentVariable('LINE_USER_ID', '值', 'User')
[Environment]::SetEnvironmentVariable('OPENAI_API_KEY', '值', 'User')   # 有用到再設
```

設完要**重開命令提示字元**才讀得到。`DATABASE_URL` 不用設成環境變數：夜間流程由 `run_nightly.bat` 設定，網頁後端讀 `stockselect\backend\.env`。

---

## 5. Python 套件與前端套件

### 5.1 系統 Python（夜間流程用）

```bat
cd /d <專案資料夾>
python -m pip install --upgrade pip
python -m pip install "pandas>=2.0" "psycopg2-binary>=2.9" "python-dotenv>=1.0" "requests>=2.31" "openpyxl>=3.1" "truststore>=0.10" lxml SQLAlchemy openai
python -c "import pandas, psycopg2, dotenv, requests, openpyxl, truststore, lxml; print('ok')"
```

選用套件：
- `FinMind`：只有舊工具 `fetch_finmind.py` 用，舊電腦也沒裝。
- `TA-Lib`：`technical_signals.py` 的 K 棒型態用；沒裝只會略過那幾種型態。

### 5.2 backend 虛擬環境

```bat
cd /d <專案資料夾>\stockselect\backend
python -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements-test.txt
.venv\Scripts\python -m unittest discover -s tests
```

`requirements-test.txt` 會連同 `requirements.txt` 一起裝，套件和舊電腦的 `.venv` 相同。最後一行的測試要全部通過（11/11 時是 317 項，數量會隨程式增加）。

### 5.3 前端

```bat
cd /d <專案資料夾>\stockselect\frontend
npm ci
```

`npm ci` 會照 `package-lock.json` 裝成和舊電腦相同的版本。

---

## 6. 啟動與驗證

### 6.1 夜間流程預覽

```bat
cd /d <專案資料夾>
python nightly.py --plan
```

這只會列出今天會跑哪些工作，不連資料庫，也不會執行。

### 6.2 網頁

雙擊 `start_dev.bat`，會開兩個視窗：
- 後端：http://localhost:8000/docs 要看得到 API 文件。
- 前端：http://localhost:5173 會自動打開。

用原本的帳號登入（帳號資料在資料庫裡，已經還原），接著檢查：
- [ ] 首頁、今日決策中心、個股頁 K 線都正常顯示。
- [ ] 資料健康面板的各表最新日期是備份當天。

### 6.3 LINE 通知

```bat
cd /d <專案資料夾>\stockselect\backend
python notify_daily_decision.py --check-config
python notify_daily_decision.py --test
```

第一行只檢查環境變數和本月額度，不發訊息；第二行會發一則「連線測試」到 LINE，收到就表示設定正確。

### 6.4 AI 研究（有用到才做）

安裝 Codex 後，在同一個 Windows 使用者下執行：

```bat
codex login
codex login status
```

要顯示 `Logged in using ChatGPT`。

### 6.5 備份

雙擊 `run_backup.bat` 跑一次，確認 `E:\backup` 多了新的日期資料夾，雲端也有上傳。不想等完整備份的話，可以先在命令列手動執行 BAT 裡的 `python backup_db.py ...` 那一行，加上 `--dry-run` 只預覽。

### 6.6 第一次夜間更新

二選一：
- 交易日晚上 21:00 之後，雙擊 `run_nightly.bat` 手動跑一次。
- 等第 7 節建好的排程自動執行。

隔天確認：
- [ ] `logs\nightly_YYYYMMDD.log` 最後一行的 `exit code` 是 0。
- [ ] 收到 LINE 日報。
- [ ] 資料健康面板的日期更新到最新交易日。

備份日到切換日之間缺的交易日，nightly 會自動補抓最近 14 天。缺口超過 14 天的話，依日期先後逐日手動補，最後一天再刷新：

```bat
python nightly.py --only daily --date 2026-12-01 --skip-refresh
python nightly.py --only daily --date 2026-12-02
```

---

## 7. 建立排程「台股每日更新」

用**系統管理員**身分開 PowerShell，把 `$root` 換成新的專案路徑後執行：

```powershell
$root      = 'C:\Users\<你的帳號>\Desktop\work_suggest\stock_screener_starter'
$action    = New-ScheduledTaskAction -Execute 'C:\Windows\System32\cmd.exe' -Argument "/d /c `"$root\run_nightly.bat`"" -WorkingDirectory $root
$trigger   = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At 21:20
$settings  = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Days 1) -WakeToRun
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Highest
Register-ScheduledTask -TaskName '台股每日更新' -Action $action -Trigger $trigger -Settings $settings -Principal $principal
Get-ScheduledTask -TaskName '台股每日更新' | Get-ScheduledTaskInfo
```

最後一行的 `NextRunTime` 要是下一個平日的 21:20。

說明：
- 設定和舊電腦相同：週一到週五 21:20 執行；上一次還沒結束就不啟動新的；最長執行 1 天；可喚醒電腦；以最高權限執行。
- `Interactive` 代表 21:20 時你的 Windows 帳號必須是登入狀態，鎖定畫面沒關係，登出就不會跑。
- 新電腦是筆電的話，在 `New-ScheduledTaskSettingsSet` 後面加上 `-AllowStartIfOnBatteries -DontStopIfGoingOnBatteries`，否則用電池時不會執行。
- 週日的重工作（型態回測、滾動驗證、5～8 月股利、4 月和 11 月減資）照原本的做法，在週日手動雙擊 `run_nightly.bat`。
- 舊電腦本來就沒有備份排程，新電腦一樣手動執行 `run_backup.bat`，建議每週一次。

---

## 8. 切換完成後

- [ ] 新電腦連續幾個交易日的 LINE 日報都正常、日誌的 `exit code` 都是 0。
- [ ] 刪掉隨身碟裡的 `F:\migrate`：裡面有密碼和雲端授權。
- [ ] 舊電腦保留一到兩週當退路，排程維持停用。確定不用了，再刪掉舊電腦上含密碼的檔案：`run_nightly.bat`、`run_backup.bat`、`stockselect\backend\.env`、`%APPDATA%\rclone\rclone.conf`。
- [ ] 要退回舊電腦的話：在新電腦停用排程，在舊電腦執行 `schtasks /change /tn "台股每日更新" /enable`。

---

## 9. 總檢查清單

| # | 項目 | 怎麼確認 |
|---|---|---|
| 1 | H 碟與 `H:\data` | 資料夾裡有各股代號、`Fundamentals` 等子資料夾 |
| 2 | PostgreSQL 18、pgvector、twstock | PostgreSQL 手冊第 4.5 節的查詢結果都對 |
| 3 | 系統 Python 套件 | 第 5.1 節最後一行印出 `ok` |
| 4 | backend `.venv` | 第 5.2 節的測試全部通過 |
| 5 | 前端 | `npm ci` 成功，http://localhost:5173 能登入 |
| 6 | 環境變數 | `notify_daily_decision.py --check-config` 成功 |
| 7 | LINE | `--test` 收到測試訊息 |
| 8 | rclone | `rclone lsd gdrive:twstock_backup` 列得出資料夾 |
| 9 | 排程 | `Get-ScheduledTaskInfo` 的下次執行時間正確 |
| 10 | 第一次夜間更新 | 日誌 `exit code 0`、收到 LINE 日報 |
| 11 | 舊電腦 | 排程已停用 |

---

## 10. 常見問題

| 狀況 | 處理 |
|---|---|
| 輸入 `python` 開啟了 Microsoft Store | 關閉「應用程式執行別名」裡的 python（第 3.3 節），重開命令提示字元 |
| 夜間更新報錯找不到 `H:\data\...` | H 碟代號沒設好，或 data.zip 解壓到別的地方（第 1、4.3 節） |
| 夜間股價入庫失敗，提到 xlsx | 專案根目錄少了 `台股股票代碼NEW.xlsx`。它在 git 之外，要從舊電腦複製 |
| 網頁後端顯示連不到資料庫 | 檢查 PostgreSQL 服務是否在跑，以及 `stockselect\backend\.env` 的 `DATABASE_URL`（frank 帳號沿用舊密碼） |
| 排程沒跑 | 21:20 時有沒有登入 Windows、電腦是否在睡眠且沒開喚醒計時器；查 `Get-ScheduledTaskInfo` 的 `LastTaskResult` |
| 沒收到 LINE | 環境變數要設在「使用者」層級，而且排程以同一個使用者執行；設完要重開命令列或重新登入 |
| 抓資料出現憑證錯誤 | 確認系統 Python 有裝 `truststore`，並讓 Windows Update 更新根憑證 |
| `npm ci` 失敗 | 確認 Node 版本 18 以上；刪掉 `node_modules` 再試 |
| `run_nightly.bat` 出現「不是內部或外部命令」 | BAT 裡有中文。保持全英文（第 4.4 節） |
| 資料庫還原相關問題 | 見 [PostgreSQL安裝手冊.md](PostgreSQL安裝手冊.md) 第 6 節 |
