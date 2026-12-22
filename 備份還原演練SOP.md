# 備份還原演練 SOP（第二台電腦）

目的：確認**只靠備份檔**，就能在另一台電腦把 twstock 資料庫和 CSV 資料完整還原回來，並且和正式機一模一樣。

演練期間，舊電腦（正式機）照常運作，排程不用停。這份是演練版：真的要搬家請看 [系統移植SOP.md](系統移植SOP.md)，PostgreSQL 安裝細節請看 [PostgreSQL安裝手冊.md](PostgreSQL安裝手冊.md)。

**本次演練使用的備份：`E:\backup\20261222_2212`**
- 2026-12-22 22:12 製作，資料日 2026-12-22。
- 核對清單和 SHA256 已在 12/22 晚上預先產生，放在同一個資料夾。
- 已確認備份開始後正式機沒有新的寫入，所以這次可以做「逐表完全一致」的嚴格比對。

---

## 0. 演練規則與成功標準

**規則**
- **正式機**只做第 1 節的準備；不停排程，也不要在正式機上執行任何還原指令。
- **演練機**只做還原和驗證：
  - 不執行 `run_nightly.bat` 或 `nightly.py`。
  - 不設定 `LINE_TOKEN`、`LINE_USER_ID`。
  - 不建立排程。

  否則會和正式機重複抓資料、重複發 LINE。
- 備份檔裡有全部資料和帳號的密碼雜湊。演練機要像正式機一樣保管，結束後照第 7 節清理。

**成功標準：全部通過才算演練成功**

| # | 檢查項目 | 通過條件 |
|---|---|---|
| 1 | 檔案完整 | 5 個檔的 SHA256 全部 `OK` |
| 2 | dump 可讀 | `pg_restore --list` 成功；`TABLE DATA` 55 筆、`MATERIALIZED VIEW DATA` 2 筆 |
| 3 | 還原過程 | `restore.log` 裡沒有 error |
| 4 | 資料一致 | 演練機的核對清單和正式機用 `fc` 比對，結果是「FC: 找不到相異處」 |
| 5 | CSV 資料 | data.zip 有 408,493 個項目；`2330\2330_adj.csv` 最後一天是 2026-12-22 |
| 6 | 還原耗時 | 記下開始和結束時間，算出還原耗時（RTO） |
| 7 | 網頁（選做） | 能登入，頁面數字和正式機同一天一致 |

---

## 1. 正式機：準備

> 本次演練的 1.1～1.3 都已完成，直接從 1.4 開始。以後演練照全部步驟做。

### 1.1 做備份

雙擊 `run_backup.bat`，記下產生的資料夾，例如 `E:\backup\20261222_2212`。

### 1.2 產生核對清單：備份完立刻做

核對清單會列出每張表的筆數和最新日期，演練機還原後要拿來逐行比對。**一定要在備份完、正式機還沒有新寫入前產生**，也就是下一次 21:20 夜間更新之前，而且中間不要在網頁上操作。

核對用的 SQL 固定放在 `E:\backup\restore_manifest.sql`，內容見附錄 A。

```bat
set SNAP=E:\backup\20261222_2212
set STAMP=20261222_2212
copy E:\backup\restore_manifest.sql "%SNAP%\"
set PGPASSWORD=正式機的postgres密碼
psql -U postgres -h localhost -d twstock -X -q -A -F "," -P footer=off -f "%SNAP%\restore_manifest.sql" -o "%SNAP%\manifest_%STAMP%.csv"
```

產出的檔案第一行是 `table_name,row_count,date_column,max_date`，後面每張表一行；本次共 57 個表和物化檢視。

### 1.3 產生 SHA256 清單

演練機要用它確認檔案傳過去沒有損壞。在 PowerShell 執行：

```powershell
$snap = 'E:\backup\20261222_2212'
Get-ChildItem $snap -File | Where-Object Name -ne 'sha256.csv' |
  ForEach-Object { [pscustomobject]@{ File = $_.Name; Bytes = $_.Length; SHA256 = (Get-FileHash $_.FullName -Algorithm SHA256).Hash } } |
  Export-Csv "$snap\sha256.csv" -NoTypeInformation -Encoding UTF8
```

### 1.4 打包 pgvector

照 [PostgreSQL安裝手冊.md](PostgreSQL安裝手冊.md) 第 1.2 節，打包到 `E:\backup\pgvector_pg18`。

> 演練發現的缺口：pgvector 檔案不在備份裡。正式機整台壞掉時，就沒有地方可以複製，只能自己編譯。建議這次順便把它放上雲端，以後就能取回：
> ```bat
> rclone-v1.74.4-windows-amd64\rclone.exe copy E:\backup\pgvector_pg18 gdrive:twstock_backup/pgvector_pg18
> ```
> 在專案資料夾執行。

### 1.5 把檔案帶到演練機（二選一）

**A. 隨身碟**：複製整個 `E:\backup\20261222_2212` 和 `E:\backup\pgvector_pg18`。

**B. 從雲端取回**：模擬正式機整台壞掉的情況，比較接近真實災難。
1. 在正式機的專案資料夾，把 1.2、1.3 剛產生的小檔補傳上雲端。`copy` 只會上傳還沒傳過的檔案：

   ```bat
   rclone-v1.74.4-windows-amd64\rclone.exe copy E:\backup\20261222_2212 gdrive:twstock_backup/20261222_2212
   ```

2. 在演練機用瀏覽器打開 Google Drive，進入 `twstock_backup\20261222_2212`，下載整個資料夾。瀏覽器下載資料夾時會先打包成 zip，記得先解開。
3. pgvector 從雲端的 `twstock_backup\pgvector_pg18` 下載；如果沒有傳上雲端，就用隨身碟。

以下假設演練機的檔案放在 **`C:\drill\20261222_2212`** 和 **`C:\drill\pgvector_pg18`**。放在別處的話，把指令裡的路徑換掉。

---

## 2. 演練機：安裝 PostgreSQL 18 與 pgvector

照 [PostgreSQL安裝手冊.md](PostgreSQL安裝手冊.md) 第 2、3 節安裝。演練機和正式機有三點不同：
- 安裝目錄可以用預設的 `C:\Program Files\PostgreSQL\18`，不需要 H 碟。
- 硬碟至少留 20 GB：資料庫約 9 GB、備份檔 1.5 GB、CSV 3.4 GB。
- pgvector 複製到這個安裝目錄：

```bat
set PG=C:\Program Files\PostgreSQL\18
copy "C:\drill\pgvector_pg18\lib\vector.dll" "%PG%\lib\"
copy "C:\drill\pgvector_pg18\share\extension\vector*" "%PG%\share\extension\"
```

要用**系統管理員**身分執行，因為要寫入 Program Files。最後照手冊第 3 節確認看得到 `vector | 0.8.4`。

---

## 3. 還原前先檢查備份檔

### 3.1 SHA256

在 PowerShell 執行：

```powershell
$snap = 'C:\drill\20261222_2212'
Import-Csv "$snap\sha256.csv" | ForEach-Object {
  $f  = Join-Path $snap $_.File
  $ok = (Test-Path $f) -and ((Get-FileHash $f -Algorithm SHA256).Hash -eq $_.SHA256)
  '{0}  {1}' -f $(if ($ok) { 'OK' } else { 'NG' }), $_.File
}
```

5 行都要是 `OK`。出現 `NG` 就表示檔案傳輸損壞或不完整，重新複製或下載那個檔。

### 3.2 dump 目錄可以讀

接下來第 3、4、5 節都在同一個命令提示字元視窗裡做：

```bat
set SNAP=C:\drill\20261222_2212
set STAMP=20261222_2212
pg_restore --list "%SNAP%\twstock_%STAMP%.dump" > "%SNAP%\toc.txt"
find /c " TABLE DATA " "%SNAP%\toc.txt"
find /c "MATERIALIZED VIEW DATA" "%SNAP%\toc.txt"
```

`pg_restore` 要沒有報錯，兩個數字分別是 **55** 和 **2**。

### 3.3 data.zip 可以讀

```bat
tar -tf "%SNAP%\data.zip" | find /c /v ""
```

數字要是 **408493**。

---

## 4. 還原資料庫：要計時

```bat
echo 還原開始 %date% %time%
set PGPASSWORD=演練機安裝時設的postgres密碼
psql -U postgres -h localhost -d postgres -f "%SNAP%\globals_%STAMP%.sql"
```

- 會出現 `ERROR: role "postgres" already exists`，可以忽略。
- 這一步會把演練機的 `postgres` 和 `frank` 密碼改成正式機的那兩組。接著改用正式機密碼：

```bat
set PGPASSWORD=正式機的postgres密碼
createdb -U postgres -h localhost -E UTF8 -T template0 twstock
pg_restore -U postgres -h localhost -d twstock -j 4 --verbose "%SNAP%\twstock_%STAMP%.dump" 2> "%SNAP%\restore.log"
vacuumdb -U postgres -h localhost -d twstock --analyze-in-stages
echo 還原結束 %date% %time%
```

把兩個時間記到第 6 節的紀錄表。過程中有任何錯誤，對照 [PostgreSQL安裝手冊.md](PostgreSQL安裝手冊.md) 第 6 節。

---

## 5. 驗證還原結果

### 5.1 還原日誌

```bat
findstr /i "error" "%SNAP%\restore.log"
```

沒有輸出才算通過。

### 5.2 核對清單逐行比對

**這一步要在打開網頁之前做。** 一登入網頁就會新增一筆登入紀錄，`app_session` 的筆數就對不上了。

```bat
psql -U postgres -h localhost -d twstock -X -q -A -F "," -P footer=off -f "%SNAP%\restore_manifest.sql" -o "%SNAP%\manifest_restore.csv"
fc "%SNAP%\manifest_%STAMP%.csv" "%SNAP%\manifest_restore.csv"
```

看到 **「FC: 找不到相異處」**（英文版 Windows 是 `FC: no differences encountered`）就通過。

有差異時，`fc` 會用 `*****` 分隔，列出兩邊不同的那幾行和前後各一行。看是哪張表、差在筆數還是日期。表格缺資料通常是還原時有錯，回頭看 `restore.log` 裡那張表附近的訊息。這份清單在演練機第一次執行要幾分鐘，因為每張表都要從頭掃過一遍。

### 5.3 抽查

```bat
psql -U postgres -h localhost -d twstock
```

```sql
SELECT extversion FROM pg_extension WHERE extname = 'vector';                       -- 0.8.4
SELECT tableowner, count(*) FROM pg_tables WHERE schemaname = 'public' GROUP BY 1;  -- 有 frank 和 postgres 兩種擁有者
SELECT max(trade_date) FROM price_daily;                                            -- 2026-12-22
SELECT close FROM price_daily WHERE stock_id = '2330' AND trade_date = '2026-12-22';  -- 2145.0000
\q
```

### 5.4 解壓並抽查 CSV

演練機不跑夜間更新，所以解壓到任何資料夾都可以，不需要 H 碟：

```bat
mkdir C:\drill\data
tar -xf "%SNAP%\data.zip" -C C:\drill\data
powershell -NoProfile -Command "Get-Content C:\drill\data\2330\2330_adj.csv -Tail 1"
```

最後一行開頭要是 `2026-12-22,2165.0,2180.0,2135.0,2145.0`。也確認 `C:\drill\data` 底下有 `Fundamentals`、`Chips`、`ETF_HOLD`、`Holders`、`CorpActions`、`ETF_NAV`、`Index`。

### 5.5 網頁驗證（選做）

這一步可以順便驗證「GitHub 上的程式碼能不能跑起來」：

1. 取得程式：`git clone https://github.com/frank-lai2018/stock.git C:\drill\stock`。只會拿到已經 push 的版本，正式機上未提交的修改不會在裡面。
2. 把 `stockselect\backend\.env.example` 複製成 `.env`，`DATABASE_URL` 填 `postgresql://frank:<正式機的frank密碼>@localhost:5432/twstock`。
3. 照 [系統移植SOP.md](系統移植SOP.md) 第 3.3、3.4、5.2、5.3 節：裝好 Python 和 Node，建立 `.venv`，執行 `npm ci`。
4. 雙擊 `start_dev.bat`，用正式機的帳號登入。
5. 和正式機對照同一天的資料，例如個股頁台積電 12/22 收盤 2145、今日決策中心的資料日 12/22。

**不要**設定 LINE 環境變數、不要執行 `run_nightly.bat`、不要建排程。

---

## 6. 演練紀錄

複製下表，存成 `演練紀錄_YYYYMMDD.md`：

| 項目 | 結果 |
|---|---|
| 演練日期／演練機 | |
| 備份資料夾 | 20261222_2212 |
| 備份的資料日（RPO） | 2026-12-22 |
| 取得方式 | 隨身碟／雲端 |
| SHA256 | 5／5 OK |
| `pg_restore --list` | TABLE DATA 55、MATERIALIZED VIEW DATA 2 |
| 還原開始／結束（RTO） | 　～　，共　分鐘 |
| `restore.log` 錯誤 | |
| 核對清單 `fc` | 找不到相異處／有差異（哪些表） |
| data.zip | 408,493 項；2330 最後一天 2026-12-22 |
| 網頁驗證（選做） | |
| 發現的問題 | |
| 改善事項與負責人 | |

---

## 7. 清理

演練機之後不再使用的話：
- [ ] 刪掉還原的資料庫：`dropdb -U postgres -h localhost twstock`，或直接解除安裝 PostgreSQL。
- [ ] 刪掉 `C:\drill`：裡面有全部資料、備份檔和帳號雜湊。
- [ ] 做過 5.5 的話，刪掉 `C:\drill\stock\stockselect\backend\.env`，裡面有 frank 的密碼。
- [ ] 要保留這台 PostgreSQL，就把密碼改掉：`ALTER ROLE postgres PASSWORD '新密碼';`、`ALTER ROLE frank PASSWORD '新密碼';`。還原帳號時已經換成正式機的密碼了。
- [ ] 刪掉隨身碟上的備份檔。
- [ ] 關掉做演練的命令提示字元，讓 `PGPASSWORD` 不要留在環境裡。

正式機不需要做任何清理。

---

## 8. 常見問題

| 狀況 | 處理 |
|---|---|
| SHA256 出現 `NG` | 檔案傳輸不完整。重新複製；從雲端下載的話，確認瀏覽器下載完成、zip 有完整解開 |
| `pg_restore --list` 報錯 | dump 本身損壞。改用前一份備份（`E:\backup` 會保留最近 8 份），並檢查備份流程 |
| `fc` 只有 `app_session` 不同 | 比對前已經登入過網頁。只要其他表都一致，就算通過 |
| `fc` 有大量表不同 | 確認正式機的核對清單是不是在備份後才產生，中間又跑過夜間更新；不是的話，看 `restore.log` |
| `tar -tf` 數字不對 | data.zip 不完整，重新取得 |
| 安裝或還原出錯 | 見 [PostgreSQL安裝手冊.md](PostgreSQL安裝手冊.md) 第 6 節 |

---

## 9. 多久演練一次

- 每季一次，挑最新一份備份。
- 改過 `backup_db.py`、`run_backup.bat`，或升級 PostgreSQL 之後，各做一次。
- 換硬碟、換電腦之前一定做。

> 備份沒有還原過，就不能算是有備份。

---

## 附錄 A：restore_manifest.sql

固定放在 `E:\backup\restore_manifest.sql`。它會自動列出所有表和物化檢視，新增表也不用改。每張表只掃一次，同時算出筆數和第一個日期欄位的最大值：

```sql
-- restore_manifest.sql：逐表筆數與最新日期（正式機、演練機各跑一次，結果應完全相同）
-- 用法：psql -U postgres -h localhost -d twstock -X -q -A -F "," -P footer=off -f restore_manifest.sql -o manifest.csv
-- 每張表、物化檢視各掃一次（筆數與第一個日期欄位的最大值一起算）；資料庫約 9 GB 時要幾分鐘。
SET TimeZone = 'Asia/Taipei';
WITH t AS (
  SELECT c.relname AS tbl,
         (SELECT a.attname FROM pg_attribute a
           WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
             AND a.atttypid IN ('date'::regtype, 'timestamp'::regtype, 'timestamptz'::regtype)
           ORDER BY a.attnum LIMIT 1) AS dcol
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
  WHERE n.nspname = 'public' AND c.relkind IN ('r', 'm')
), q AS (
  SELECT tbl, dcol,
         query_to_xml(format('SELECT count(*) AS n, %s AS d FROM public.%I',
                             CASE WHEN dcol IS NULL THEN 'NULL::text' ELSE format('max(%I)::text', dcol) END, tbl),
                      false, true, '') AS x
  FROM t
)
SELECT tbl AS table_name,
       (xpath('/row/n/text()', x))[1]::text AS row_count,
       coalesce(dcol, '') AS date_column,
       coalesce((xpath('/row/d/text()', x))[1]::text, '') AS max_date
FROM q
ORDER BY tbl;
```

物化檢視 `mv_stock_snapshot` 的定義沒有用到當天日期，所以在演練機重新計算的結果，會和正式機備份當時相同，可以一起比對。

## 附錄 B：本次備份的檔案與 SHA256

萬一 `sha256.csv` 遺失，可以用這張表對照：

| 檔案 | 大小（bytes） | SHA256 |
|---|---:|---|
| `twstock_20261222_2212.dump` | 597,396,641 | `611F549D72E922E8CD27D044F2FAF5920FE25A158F96C0EACFDB906D92C25BB8` |
| `globals_20261222_2212.sql` | 1,150 | `7CE29F0C96093E066A6E1E0C3414DFEECC70142AEDB54110F356F75B2BD3C5AA` |
| `data.zip` | 942,277,693 | `A0392ED9A8A8F787D9F40C5C1A7DC511F0E3D0BED3D11F417A293A9732E456F8` |
| `manifest_20261222_2212.csv` | 2,598 | `3B5B9E7BC58A6F50EFCB9972930438B4A5C6E773990A9294552D3CBF9BB2988E` |
| `restore_manifest.sql` | 1,325 | `25B8F7969F7B6B0671F0D7ED37D23A01FB362FECDE4A5BD32803CE68DEE61DB6` |
