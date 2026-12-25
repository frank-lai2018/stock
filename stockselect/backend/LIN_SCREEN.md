# 強哥雙策略選股工具

固定採用第十一輪收斂後的 E1／E2 規則，另列觀察中的研究基準 Q（版本 `lin-round11-v2`）。網頁入口為 `/lin-screener`，導覽位於「選股與型態 → 強哥雙策略」。E1 是右側底部觀察名單，E2 是 AI 硬體週線突破主力模擬追蹤（含「雙破季線空頭清倉＋收盤高點回落 15% 移動停利」），訊號直接共用 `research_lin_forward.py` 的函式。

研究基準（2026-12-25 起顯示）不看 AI 名單，所有電子股都可以入選，但型態四項至少要符合兩項；名單照先買順序排，並列出符合哪幾項。它和每晚登錄的 `q_log.csv` 用同一個函式（`research_lin_forward_q.week_list`）。前瞻紀錄從 2026-12-24 才開始，所以標「觀察中」。這份名單算不出來時只顯示警告，不影響 E1／E2。

每條規則有多可靠、哪些做法測過沒用，見[強哥選股邏輯總整理](research/lin_overview_20261225.md)。

「前 12 個完整週」不算整週休市的那一週。以前遇到農曆年整週休市，接下來 12 週會一檔突破都沒有（例如 2026-02-26 到 2026-05-14），2026-12-25 已修正網頁、每晚追蹤與 LINE 名單；之前登錄的前瞻紀錄沒有遇到這種週，不受影響。研究程式的預設算法不變，舊的回測數字才能重現。

網頁可切換策略、日期及符合／跳過狀態，顯示跳過原因，點股票開啟個股頁，匯出目前篩選清單。E2 與研究基準只在週四判斷新開倉，但每日皆於頂部大盤列顯示「空頭清倉防線（雙破季線）」狀態供既有部位檢查；亦可一鍵查詢最近週四。大盤條件、資料日期與規則同頁顯示，同分依股票代號排序。

## 每晚自動更新

每晚 `run_nightly.bat`（Windows 排程「台股每日更新」，週一至週五 21:20）跑完行情與 LINE 日報後，`nightly.py` 的 `lin_forward` 工作會自動執行 `research_lin_forward.py daily`：重建 `.local/lin_forward` 快取（網頁隨之更新）、登錄當日名單並對帳出場防線，約 1 分鐘。當晚行情更新（`daily`）失敗時會略過，避免以不完整行情寫入 append-only 前瞻紀錄。平常不需手動執行；補跑用 `python nightly.py --only lin_forward`。

雙策略紀錄寫完後，同一個工作會接著更新研究基準的前瞻紀錄（`research_lin_forward_q.py`，2026-12-23 起）。它只累積資料供日後比較，不影響本頁的 E1／E2 名單。

| 檔案（`research/lin_forward/`） | 內容 |
| --- | --- |
| `q_log.csv` | 每週四收盤後登錄的合格名單：電子九業週線突破、營收成長、控盤條件至少兩項，附層級與爆量；登錄後不改 |
| `q_weeks.csv` | 每個週四的篩選過程與大盤季線狀態；沒有合格股票的週也會留一列，用來分辨「沒訊號」和「沒執行」 |
| `q_eval.csv` | 每晚重算的逐筆對帳：15% 移動停利與三成後放寬（首次收盤淨賺三成起改 20%）各自的出場日與報酬 |
| `q_latest.md` | 給人看的報告：最近名單、十檔模擬帳戶對照現行引擎二與 0050 含息、兩種停利的差別 |

第一次登錄是 2026-12-24。每季看一次，滿 12 個月且至少 50 筆已出場才下結論。

## 週四晚上的 LINE 名單

每週四 `lin_forward` 更新完之後，nightly 會執行 `notify_lin_weekly.py`，用 LINE 發一則「強哥週四名單」：大盤現在能不能買、手上的要不要全賣、正式策略（E2）與研究基準兩套名單，內容和本頁同一份。它和每晚的型態突破、強哥圖卡版兩則日報分開，同一天只發一次。

- 行情或加權指數還沒更新到當天時不發名單，改發一則提醒；週四休市就不發。
- 只有完整的 nightly 會發；`--only`、`--skip-line`、`--skip-refresh` 或略過 `lin_forward` 時不發。
- 當天補發：在 `backend` 執行 `python notify_lin_weekly.py`。只看內容不發送：`python notify_lin_weekly.py --dry-run --date 2026-12-24`。

## 命令列

在 `backend` 使用已安裝後端依賴、pandas、NumPy 與 openpyxl 的 Python 環境執行。

```powershell
python -X utf8 lin_screen.py
python -X utf8 lin_screen.py --asof 2026-12-17 --output .local/lin_screen.csv
python -X utf8 lin_screen.py --output .local/lin_screen.json
python -X utf8 lin_screen.py --refresh --env-file <含DATABASE_URL的.env路徑> --output .local/lin_screen.json
```

預設讀取 `backend/.local/lin_forward` 快取。`--refresh` 唯讀查詢資料庫並重建快取，籌碼取自資料根目錄（根目錄 `.env` 的 `STOCK_DATA_DIR`）的 `Fundamentals` 與 `Chips`。季線指數取自同一處的 `Index/TWSE.csv`，不存在時使用研究備份，查詢日沒有指數便暫停 E2。

CSV 使用 UTF-8 BOM，旁邊另存 `.meta.json`，包含規則、大盤狀態及資料日期。空清單仍輸出欄名。JSON 缺值統一為 null。

## 網頁與 API

沿用專案啟動方式啟動後端與前端，開啟 `/lin-screener`。

- `GET /api/lin-screener` 查詢快取最新交易日。
- `GET /api/lin-screener?asof=2026-12-17` 查詢指定交易日。
- 無快取回傳 503，日期無行情或暖機資料不足回傳 422。

API 依行情、營收、籌碼、指數及題材檔案的修改時間與大小快取結果，資料更新後下次查詢重新計算。網頁「最新交易日」查詢目前快取（每晚 nightly 自動更新），臨時手動更新來源行情使用 `--refresh`。工具不改寫前瞻登錄紀錄。

若另一份專案佔用預設連接埠，可以在 backend 以 `python -m uvicorn app.main:app --host 127.0.0.1 --port 8001` 啟動，再在 frontend 執行下列命令。

```powershell
$env:STOCKSELECT_API_PROXY = 'http://127.0.0.1:8001'
npm run dev -- --host 127.0.0.1 --port 5174 --strictPort
```

## 驗證與限制

```powershell
python -X utf8 -m unittest discover -s tests -p "test*lin*.py"
```

前端在 `frontend` 執行 `npm ci` 與 `npm run build`。

歷史查詢先截斷行情與籌碼到訊號日，訊號不使用之後行情。AI 題材成員仍沿用現有清單，歷史查詢有事後偏誤，股票池亦有存續偏誤。該期待多少，以第 60、61 輪的中間值為準（500 組相近的數字，換五個星期幾，2017–2026 年）：引擎二每年約 19%、最大回檔約 29%，研究基準每年約 22%、最大回檔約 31%，同期 0050 含息每年約 21%、最大回檔約 34%；兩套都沒有把握贏 0050。引擎二採用第十一輪 `T_trail15` 出場防線時算出的年化 23.75%、最大回檔 −24.32% 是只用一組數字的樣本內結果，偏高，仍須持續累積前瞻樣本驗證。第十二輪穩健性檢驗（`research/lin_round12_20261221.md`）顯示：15% 移動停利相對固定停利的改善在非 AI 電子股同樣成立；但「贏 0050」依賴事後歸納的 AI 名單（全部電子股僅 19.52%）與少數倍數股（剔除前 5 檔僅 17.66%），較穩健的期待是回檔淺於 0050、報酬相近或略低。

E1 穩健版開關列在 robust_ok 欄位，維持觀察名單（出場基準為隔日開盤模擬進場、停利停損各 20%、最長 60 個交易日）。引擎二（AI 硬體週線突破）出場基準為：隔日開盤模擬進場、初始買價 −20% 硬停損、收盤自買進後最高收盤價回落 15% 隔日開盤移動停利、加權與等權科技雙破 60 日季線隔日開盤全數清倉；單邊滑價 0.1%、來回稅費 0.6%，跌停鎖死順延出場。
