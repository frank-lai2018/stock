# PostgreSQL 安裝手冊（新電腦｜選股系統 twstock）

這份手冊說明三件事：在新電腦安裝 PostgreSQL、裝好 pgvector 擴充套件、用 `backup_db.py` 的備份還原 `twstock` 資料庫。

整理日期：2026-12-16。舊電腦的設定是當天實際查到的。

---

## 0. 舊電腦現況：新電腦照這份裝

| 項目 | 舊電腦的值 | 新電腦 |
|---|---|---|
| 版本 | PostgreSQL 18.4（Windows x64，EDB 安裝程式） | **必須裝 18.x**，不可以裝 17 或更舊的版本 |
| 安裝目錄 | `H:\postgresql\PostgreSQL\18` | 建議相同 |
| 資料目錄 | `H:\postgresql\PostgreSQL\18\data`（約 9 GB） | 建議相同；H 碟至少留 25 GB 空間 |
| 連接埠 | 5432 | 相同（程式的連線字串都寫 5432） |
| Windows 服務 | `postgresql-x64-18`，自動啟動 | 安裝程式會自動建立 |
| 資料庫 | `twstock`，UTF8，定序 `Chinese (Traditional)_Taiwan.950`，約 8.8 GB | 由備份還原 |
| 擴充套件 | `vector` 0.8.4（pgvector）、`plpgsql` | **pgvector 要另外裝**，安裝程式不附 |
| 帳號 | `postgres`（超級使用者）、`frank`（程式用）、`managers`（群組，不能登入） | 由備份裡的 globals 檔還原 |
| 表格擁有者 | 51 張表：`frank` 23 張、`postgres` 28 張 | 還原時保留，**不要加 `--no-owner`** |
| 設定檔 | `postgresql.conf`、`pg_hba.conf` 都是安裝預設值（只允許本機連線，scram-sha-256 密碼驗證） | 不用改 |

> 沒有 H 碟就裝在預設的 `C:\Program Files\PostgreSQL\18`，下面指令裡的 `H:\postgresql\PostgreSQL\18` 跟著換掉即可。備份和 CSV 的位置由專案的 `.env` 決定，見 [系統移植SOP.md](系統移植SOP.md) 第 1、4.4 節。
>
> 為什麼一定要 18：備份是用 pg_dump 18 做的，舊版的 pg_restore 讀不了。小版號可以比舊電腦新，例如 18.6。

---

## 1. 搬家前：在舊電腦準備

### 1.1 做一份最新備份

雙擊專案根目錄的 `run_backup.bat`。它會帶 `--globals`，一次產生三個檔：

```
E:\backup\YYYYMMDD_HHMM\
  twstock_YYYYMMDD_HHMM.dump    ← 資料庫（pg_dump 壓縮格式）
  globals_YYYYMMDD_HHMM.sql     ← 帳號與密碼雜湊
  data.zip                      ← H:\data 的 CSV（不是資料庫，但系統要用）
```

目前最新的一份是 `E:\backup\20261213_1446`：dump 588 MB、data.zip 938 MB。

> 備份日之後的行情不用擔心：新電腦每晚的 nightly 會自動補抓最近 14 天缺漏的交易日。超過 14 天的缺口才需要手動補跑。

### 1.2 打包 pgvector 檔案

新電腦一樣裝 PostgreSQL 18 的話，直接複製舊電腦的檔案最省事。用 PowerShell 執行：

```powershell
$pg  = 'H:\postgresql\PostgreSQL\18'
$out = 'E:\backup\pgvector_pg18'
New-Item -ItemType Directory -Force "$out\lib", "$out\share\extension", "$out\include\server\extension" | Out-Null
Copy-Item "$pg\lib\vector.dll"                 "$out\lib\"
Copy-Item "$pg\share\extension\vector*"        "$out\share\extension\"      # vector.control 加上 39 個 .sql，共 40 個檔
Copy-Item "$pg\include\server\extension\vector" "$out\include\server\extension\" -Recurse   # 標頭檔，選用
```

### 1.3 把檔案帶到新電腦

把 `E:\backup\20261213_1446`（或你剛做好的那一份）和 `E:\backup\pgvector_pg18` 複製到新電腦。用隨身碟或外接硬碟都可以。

雲端那份也能抓：

```bat
rclone copy gdrive:twstock_backup/20261213_1446 E:\backup\20261213_1446 --progress
```

下面的步驟假設檔案放在新電腦的同一個位置（`E:\backup\...`）。放在別的地方，就把指令裡的路徑換掉。

---

## 2. 安裝 PostgreSQL 18

### 2.1 下載

到 EDB 的下載頁 <https://www.enterprisedb.com/downloads/postgres-postgresql-downloads>，選 **PostgreSQL 18.x、Windows x86-64**。

### 2.2 安裝程式各畫面

| 畫面 | 填法 |
|---|---|
| Installation Directory | `H:\postgresql\PostgreSQL\18` |
| Select Components | 勾 **PostgreSQL Server**、**pgAdmin 4**、**Command Line Tools**；**Stack Builder** 不用勾 |
| Data Directory | `H:\postgresql\PostgreSQL\18\data` |
| Password | 設一組 `postgres` 密碼先用。**第 4.1 步還原帳號後，它會被改成舊電腦的 postgres 密碼** |
| Port | `5432` |
| Advanced Options（Locale） | 選 `[Default locale]`。Windows 地區是繁體中文（台灣）時，就是 `Chinese (Traditional)_Taiwan.950`，和舊電腦一樣 |
| 結束畫面 | 取消勾選「Launch Stack Builder at exit」 |

### 2.3 確認服務在跑

```powershell
Get-Service postgresql-x64-18
```

`Status` 要是 `Running`。`StartType` 要是 `Automatic`；不是的話，到「服務」把它改成自動。

### 2.4 把指令工具加進 PATH

`psql`、`pg_dump`、`pg_restore` 都在 `bin` 資料夾裡，`backup_db.py` 也要在 PATH 找得到 `pg_dump`（或在 `.env` 設 `STOCK_PG_BIN`）。用**系統管理員**身分開 PowerShell 執行：

```powershell
$bin  = 'H:\postgresql\PostgreSQL\18\bin'
$path = [Environment]::GetEnvironmentVariable('Path', 'Machine')
if ($path -notlike "*$bin*") { [Environment]::SetEnvironmentVariable('Path', "$path;$bin", 'Machine') }
```

不要用 `setx` 改 PATH，太長會被截斷。改完**關掉所有命令列視窗再重開**，然後檢查：

```bat
psql --version
where psql
```

要看到 `psql (PostgreSQL) 18.x`，而且 `where psql` 的第一行是 `H:\postgresql\PostgreSQL\18\bin\psql.exe`。電腦上如果還有別的舊版 psql 排在前面，第 4.1 步會失敗。

### 2.5 測試登入

```bat
psql -U postgres -h localhost -c "SELECT version();"
```

輸入第 2.2 步設的密碼，看到 `PostgreSQL 18.x ...` 就成功了。

---

## 3. 安裝 pgvector（一定要在還原前完成）

備份裡有 `CREATE EXTENSION vector`，沒裝 pgvector 就還原，新聞 RAG 相關的表會建不起來。

### 方法 A（建議）：複製舊電腦的檔案

用**系統管理員**身分開命令提示字元：

```bat
set PG=H:\postgresql\PostgreSQL\18
set SRC=E:\backup\pgvector_pg18
copy "%SRC%\lib\vector.dll" "%PG%\lib\"
copy "%SRC%\share\extension\vector*" "%PG%\share\extension\"
xcopy "%SRC%\include\server\extension\vector" "%PG%\include\server\extension\vector\" /E /I /Y
```

### 方法 B：自己編譯（拿不到舊電腦的檔案時）

需要先裝 Visual Studio 2022 的「使用 C++ 的桌面開發」和 Git。用**系統管理員**身分開命令提示字元：

```bat
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
set "PGROOT=H:\postgresql\PostgreSQL\18"
cd /d %TEMP%
git clone --branch v0.8.4 https://github.com/pgvector/pgvector.git
cd pgvector
nmake /F Makefile.win
nmake /F Makefile.win install
```

### 確認裝好了

```bat
psql -U postgres -h localhost -c "SELECT name, default_version FROM pg_available_extensions WHERE name = 'vector';"
```

要看到 `vector | 0.8.4`。這一步只確認檔案到位，不用自己執行 `CREATE EXTENSION`，還原時會自動建立。

---

## 4. 從備份還原 twstock

先開一個命令提示字元，設好這次要用的變數。整個第 4 節都在這個視窗裡做：

```bat
set SNAP=E:\backup\20261213_1446
set STAMP=20261213_1446
set PGPASSWORD=第2.2步設的postgres密碼
```

### 4.1 還原帳號（frank、managers）

```bat
psql -U postgres -h localhost -d postgres -f "%SNAP%\globals_%STAMP%.sql"
```

- 會出現 `ERROR: role "postgres" already exists`，**可以忽略**。
- 這個檔會讓 `frank` 沿用舊密碼，所以 `stockselect\backend\.env` 的連線字串不用改。
- **它也會把 `postgres` 的密碼改成舊電腦的那一組**，也就是舊電腦 `.env`（舊版是 `run_nightly.bat`）裡 `DATABASE_URL` 用的那組。從下一步開始要換成舊密碼：

```bat
set PGPASSWORD=舊電腦的postgres密碼
psql -U postgres -h localhost -c "\du"
```

清單裡應該有 `frank`、`managers`、`postgres`。

> 這個檔要用 **psql 18** 執行，不能貼到 pgAdmin 裡跑。檔案開頭的 `\restrict` 是 psql 18 才認得的指令。出現 `invalid command \restrict`，代表用到了舊版 psql，請回頭檢查第 2.4 步。

### 4.2 建立空的資料庫

```bat
createdb -U postgres -h localhost -E UTF8 -T template0 twstock
```

想讓定序和舊電腦完全一樣，可以加上 `--locale="Chinese (Traditional)_Taiwan.950"`。加了之後報錯的話，就拿掉這個參數；它只影響文字排序，不影響系統運作。

### 4.3 還原資料

```bat
pg_restore -U postgres -h localhost -d twstock -j 4 --verbose "%SNAP%\twstock_%STAMP%.dump" 2> "%SNAP%\restore.log"
```

- **不要加 `--no-owner`。** frank 擁有的 23 張表要保留擁有者，後端程式才能正常建表和改表。
- `-j 4` 是用 4 個工作同時還原，較快。依硬碟速度大約 10～40 分鐘。
- 最後會刷新物化檢視 `mv_stock_snapshot`，這段會多等幾分鐘。

跑完後檢查日誌：

```bat
findstr /i "error" "%SNAP%\restore.log"
```

沒有輸出最好。若最後出現 `errors ignored on restore: N`，就打開 `restore.log`，找每一行 `error` 前後的內容，對照第 6 節處理。

### 4.4 更新統計資料

還原後先讓查詢規劃器重新取得統計，不然頭幾次掃描會很慢：

```bat
vacuumdb -U postgres -h localhost -d twstock --analyze-in-stages
```

### 4.5 驗證

```bat
psql -U postgres -h localhost -d twstock
```

進入 psql 後逐行執行：

```sql
SELECT extversion FROM pg_extension WHERE extname = 'vector';               -- 0.8.4
SELECT count(*) FROM pg_tables WHERE schemaname = 'public';                  -- 51（以備份當時為準）
SELECT tableowner, count(*) FROM pg_tables WHERE schemaname = 'public' GROUP BY 1;   -- frank 23、postgres 28
SELECT max(trade_date), count(*) FROM price_daily;                           -- 最後交易日 = 備份日或前一個交易日
SELECT max(as_of_date) FROM mv_stock_snapshot;                               -- 和上一行同一天
SELECT pg_size_pretty(pg_database_size('twstock'));                          -- 約 8～9 GB
\q
```

再用程式的帳號測一次。會要求輸入 frank 的密碼，也就是 `backend\.env` 裡 `DATABASE_URL` 的那一組：

```bat
psql -U frank -h localhost -d twstock -c "SELECT count(*) FROM stock;"
```

最後關掉這個命令提示字元，讓 `PGPASSWORD` 不要留在環境裡。

---

## 5. 收尾

- [ ] `Get-Service postgresql-x64-18` 是 `Running`、`Automatic`。
- [ ] `psql --version` 是 18.x，`pg_dump` 也找得到（備份要用）。
- [ ] 第 4.5 步的數字都對。
- [ ] 解壓 `data.zip` 到資料根目錄，也就是 `.env` 的 `STOCK_DATA_DIR`；下面以 `H:\data` 為例（夜間更新要用的 CSV，不在資料庫裡）。檔案有 40 萬個，用 PowerShell 的 `Expand-Archive` 會非常慢，請改用 Windows 內建的 tar 或 7-Zip：

  ```bat
  mkdir H:\data
  tar -xf "%SNAP%\data.zip" -C H:\data
  ```

  解完約 3.4 GB；`H:\data` 底下要有各股代號資料夾，以及 `Fundamentals`、`Chips`、`ETF_HOLD`、`Holders`、`CorpActions`、`ETF_NAV`、`Index`。
- [ ] 新電腦確認可以用之後，**停掉舊電腦的排程**，避免兩台都在晚上抓資料、重複發 LINE：

  ```bat
  schtasks /change /tn "台股每日更新" /disable
  ```

---

## 6. 常見問題

| 狀況 | 原因與處理 |
|---|---|
| `could not open extension control file ...\vector.control` | pgvector 沒裝好，或複製到別的 PostgreSQL 目錄。回到第 3 節，確認 `H:\postgresql\PostgreSQL\18\share\extension\vector.control` 存在 |
| `role "frank" does not exist` | 還原前沒先做第 4.1 步。先跑 globals，再 `dropdb twstock`、重做 4.2 和 4.3 |
| `invalid command \restrict` | 用到舊版 psql。改用完整路徑 `H:\postgresql\PostgreSQL\18\bin\psql.exe` 執行，或修正 PATH 順序 |
| 4.1 之後 postgres 登入失敗 | 密碼已經換成舊電腦的那一組，請用舊密碼。想改新密碼，在 psql 執行 `ALTER ROLE postgres PASSWORD '新密碼';`，並同步改根目錄 `.env` 的 `DATABASE_URL`（還在用舊版 BAT 的話，改 BAT 裡的連線字串） |
| `createdb` 報 locale 錯誤 | 拿掉 `--locale` 參數，改用安裝時的預設定序 |
| 還原到一半失敗，想重來 | `dropdb -U postgres -h localhost twstock`，從第 4.2 步重做。帳號已存在，不用重跑 4.1 |
| `pg_restore: error: unsupported version` | 新電腦裝的版本比 18 舊。移除後改裝 18.x |
| 服務起不來 | 看 `H:\postgresql\PostgreSQL\18\data\log\` 裡最新的日誌；常見原因是 5432 被別的程式占用，或資料目錄權限不對 |
| 頁面或掃描在還原後特別慢 | 漏了第 4.4 步。補跑 `vacuumdb ... --analyze-in-stages` |

---

## 附錄：指令總覽

```bat
:: 舊電腦：做備份（run_backup.bat）、打包 pgvector（第 1.2 節），複製到新電腦
:: 新電腦：安裝 PostgreSQL 18（第 2 節）、PATH 加入 H:\postgresql\PostgreSQL\18\bin

:: pgvector（系統管理員）
copy "E:\backup\pgvector_pg18\lib\vector.dll" "H:\postgresql\PostgreSQL\18\lib\"
copy "E:\backup\pgvector_pg18\share\extension\vector*" "H:\postgresql\PostgreSQL\18\share\extension\"

:: 還原
set SNAP=E:\backup\20261213_1446
set STAMP=20261213_1446
set PGPASSWORD=新安裝的postgres密碼
psql -U postgres -h localhost -d postgres -f "%SNAP%\globals_%STAMP%.sql"
set PGPASSWORD=舊電腦的postgres密碼
createdb -U postgres -h localhost -E UTF8 -T template0 twstock
pg_restore -U postgres -h localhost -d twstock -j 4 --verbose "%SNAP%\twstock_%STAMP%.dump" 2> "%SNAP%\restore.log"
vacuumdb -U postgres -h localhost -d twstock --analyze-in-stages
mkdir H:\data
tar -xf "%SNAP%\data.zip" -C H:\data
```
