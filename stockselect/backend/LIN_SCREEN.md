# 強哥雙策略選股工具

固定採用第七輪的 E1／E2 規則。網頁入口為 `/lin-screener`，導覽位於「選股與型態 → 強哥雙策略」。E1 是右側底部觀察名單，E2 是 AI 硬體週線突破模擬追蹤，訊號直接共用 `research_lin_forward.py` 的函式。

網頁可切換策略、日期及符合／跳過狀態，顯示跳過原因，點股票開啟個股頁，匯出目前篩選清單。E2 只在週四判斷，可一鍵查詢最近週四。大盤條件、資料日期與規則同頁顯示，同分依股票代號排序。

## 命令列

在 `backend` 使用已安裝後端依賴、pandas、NumPy 與 openpyxl 的 Python 環境執行。

```powershell
python -X utf8 lin_screen.py
python -X utf8 lin_screen.py --asof 2026-12-17 --output .local/lin_screen.csv
python -X utf8 lin_screen.py --output .local/lin_screen.json
python -X utf8 lin_screen.py --refresh --env-file <含DATABASE_URL的.env路徑> --output .local/lin_screen.json
```

預設讀取 `backend/.local/lin_forward` 快取。`--refresh` 唯讀查詢資料庫並重建快取，籌碼取自 `H:/data/Fundamentals` 與 `H:/data/Chips`。季線指數取自 `H:/data/Index/TWSE.csv`，不存在時使用研究備份，查詢日沒有指數便暫停 E2。

CSV 使用 UTF-8 BOM，旁邊另存 `.meta.json`，包含規則、大盤狀態及資料日期。空清單仍輸出欄名。JSON 缺值統一為 null。

## 網頁與 API

沿用專案啟動方式啟動後端與前端，開啟 `/lin-screener`。

- `GET /api/lin-screener` 查詢快取最新交易日。
- `GET /api/lin-screener?asof=2026-12-17` 查詢指定交易日。
- 無快取回傳 503，日期無行情或暖機資料不足回傳 422。

API 依行情、營收、籌碼、指數及題材檔案的修改時間與大小快取結果，資料更新後下次查詢重新計算。網頁「最新交易日」查詢目前快取，更新來源行情使用 `--refresh`。工具不改寫前瞻登錄紀錄。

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

歷史查詢先截斷行情與籌碼到訊號日，訊號不使用之後行情。AI 題材成員仍沿用現有清單，歷史查詢有事後偏誤，股票池亦有存續偏誤。兩套規則在 2017–2026 帳戶回測均落後 0050，前瞻樣本尚不足。

E1 穩健版開關列在 robust_ok 欄位，預設採原版第七輪規則。出場基準為隔日開盤模擬進場、停利停損各 20%、最長 60 個交易日，單邊滑價 0.1%、來回稅費 0.6%，跌停鎖死延後停損。第八輪另行研究。
